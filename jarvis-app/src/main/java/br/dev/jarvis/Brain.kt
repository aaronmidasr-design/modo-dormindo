package br.dev.jarvis

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/** Configurações salvas. */
object Cfg {
    private fun sp(c: Context) = c.getSharedPreferences("jarvis", Context.MODE_PRIVATE)

    fun pc(c: Context): String = sp(c).getString("pc", "") ?: ""
    fun chave(c: Context): String = sp(c).getString("chave", "") ?: ""
    fun pocketUrl(c: Context): String = sp(c).getString("pocket", "http://127.0.0.1:8080") ?: ""
    fun pocketChave(c: Context): String = sp(c).getString("pocket_chave", "") ?: ""
    fun verTela(c: Context) = sp(c).getBoolean("tela", true)
    fun falar(c: Context) = sp(c).getBoolean("falar", true)

    fun salvar(c: Context, pc: String, chave: String, pocket: String, pocketChave: String) =
        sp(c).edit().putString("pc", pc).putString("chave", chave)
            .putString("pocket", pocket).putString("pocket_chave", pocketChave).apply()

    fun setVerTela(c: Context, v: Boolean) = sp(c).edit().putBoolean("tela", v).apply()
    fun setFalar(c: Context, v: Boolean) = sp(c).edit().putBoolean("falar", v).apply()
}

/** Resposta + de onde ela veio. */
data class Resposta(val texto: String, val origem: String)

/**
 * Manda a mensagem pro Jarvis do PC. Se o PC não responder,
 * tenta o Qwen do PocketPal no próprio celular (sem ver a tela).
 */
object Brain {
    private val historicoLocal = mutableListOf<Pair<String, String>>() // (role, texto) pro PocketPal

    fun perguntar(c: Context, texto: String, limpar: Boolean = false): Resposta {
        if (limpar) historicoLocal.clear()
        val erroPc: String = try {
            if (Cfg.pc(c).isBlank()) throw RuntimeException("PC não configurado")
            return Resposta(perguntarPc(c, texto, limpar), "PC")
        } catch (t: Throwable) {
            t.message ?: t.javaClass.simpleName
        }
        return try {
            Resposta(perguntarPocket(c, texto), "celular")
        } catch (t: Throwable) {
            throw RuntimeException("PC: $erroPc\nCelular: ${t.message ?: t.javaClass.simpleName}")
        }
    }

    fun ping(c: Context): String {
        val con = abrir(urlPc(c, "/ping"), "GET", 4_000, 8_000)
        con.setRequestProperty("X-Chave", Cfg.chave(c))
        val (code, body) = ler(con)
        if (code == 401) throw RuntimeException("chave errada")
        if (code != 200) throw RuntimeException("HTTP $code")
        return JSONObject(body).optString("modelo", "?")
    }

    private fun urlPc(c: Context, path: String): String {
        var base = Cfg.pc(c).trim().removePrefix("http://").trimEnd('/')
        if (!base.contains(":")) base += ":8765"
        return "http://$base$path"
    }

    private fun perguntarPc(c: Context, texto: String, limpar: Boolean): String {
        val body = JSONObject()
            .put("texto", texto)
            .put("tela", Cfg.verTela(c))
            .put("limpar", limpar)
            .toString().toByteArray(Charsets.UTF_8)
        val con = abrir(urlPc(c, "/chat"), "POST", 4_000, 300_000)
        con.setRequestProperty("X-Chave", Cfg.chave(c))
        enviar(con, body)
        val (code, resp) = ler(con)
        val json = try { JSONObject(resp) } catch (_: Throwable) { JSONObject() }
        if (code != 200) throw RuntimeException(json.optString("erro", "HTTP $code"))
        return json.getString("resposta")
    }

    private fun perguntarPocket(c: Context, texto: String): String {
        historicoLocal.add("user" to texto)
        val msgs = JSONArray().put(JSONObject().put("role", "system").put("content",
            "Você é o JARVIS, assistente pessoal. Responda em português do Brasil, curto e direto, " +
                "sem markdown. Agora você está rodando no celular e não consegue ver a tela do PC."))
        historicoLocal.takeLast(8).forEach { (r, t) -> msgs.put(JSONObject().put("role", r).put("content", t)) }

        val body = JSONObject().put("model", "local").put("messages", msgs)
            .put("max_tokens", 400).put("stream", false)
            .toString().toByteArray(Charsets.UTF_8)
        val base = Cfg.pocketUrl(c).trimEnd('/').removeSuffix("/v1")
        val con = abrir("$base/v1/chat/completions", "POST", 3_000, 180_000)
        val k = Cfg.pocketChave(c)
        if (k.isNotBlank()) con.setRequestProperty("Authorization", "Bearer $k")
        enviar(con, body)
        val (code, resp) = ler(con)
        if (code != 200) {
            historicoLocal.removeAt(historicoLocal.lastIndex)
            throw RuntimeException("PocketPal HTTP $code")
        }
        val out = JSONObject(resp).getJSONArray("choices").getJSONObject(0)
            .getJSONObject("message").optString("content")
            .replace(Regex("(?s)<think>.*?</think>"), "").trim()
        historicoLocal.add("assistant" to out)
        return out
    }

    private fun abrir(url: String, metodo: String, connect: Int, read: Int): HttpURLConnection {
        val con = URL(url).openConnection() as HttpURLConnection
        con.requestMethod = metodo
        con.connectTimeout = connect
        con.readTimeout = read
        return con
    }

    private fun enviar(con: HttpURLConnection, body: ByteArray) {
        con.doOutput = true
        con.setRequestProperty("Content-Type", "application/json")
        con.setFixedLengthStreamingMode(body.size)
        con.outputStream.use { it.write(body) }
    }

    private fun ler(con: HttpURLConnection): Pair<Int, String> {
        try {
            val code = con.responseCode
            val s = (if (code in 200..299) con.inputStream else con.errorStream)
            return code to (s?.bufferedReader()?.use { it.readText() } ?: "")
        } finally {
            con.disconnect()
        }
    }
}
