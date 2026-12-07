package br.dev.jarvis

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Configurações salvas. */
object Cfg {
    private fun sp(c: Context) = c.getSharedPreferences("jarvis", Context.MODE_PRIVATE)

    fun pc(c: Context): String = sp(c).getString("pc", "") ?: ""
    fun chave(c: Context): String = (sp(c).getString("chave", "") ?: "").trim().lowercase()
    fun pocketUrl(c: Context): String = sp(c).getString("pocket", "http://127.0.0.1:8080") ?: ""
    fun pocketChave(c: Context): String = sp(c).getString("pocket_chave", "") ?: ""
    fun nome(c: Context): String {
        val n = sp(c).getString("nome", "Aaron") ?: "Aaron"
        return if (n == "Noname") "Aaron" else n
    }
    fun chat(c: Context): String = sp(c).getString("chat", "[]") ?: "[]"
    fun setChat(c: Context, json: String) = sp(c).edit().putString("chat", json).apply()
    /** id da conversa aberta no PC ("geral" = a mais recente). */
    fun conversaAtual(c: Context): String = sp(c).getString("ctx", "geral") ?: "geral"
    fun setConversaAtual(c: Context, v: String) = sp(c).edit().putString("ctx", v).apply()
    fun verTela(c: Context) = sp(c).getBoolean("tela", true)
    fun falar(c: Context) = sp(c).getBoolean("falar", true)
    fun pesquisar(c: Context) = sp(c).getBoolean("pesquisar", true)
    fun mais18(c: Context) = sp(c).getBoolean("mais18", false)
    fun setMais18(c: Context, v: Boolean) = sp(c).edit().putBoolean("mais18", v).apply()

    fun salvar(c: Context, pc: String, chave: String, pocket: String, pocketChave: String, nome: String) =
        sp(c).edit().putString("pc", pc).putString("chave", chave)
            .putString("pocket", pocket).putString("pocket_chave", pocketChave)
            .putString("nome", nome).apply()

    fun setVerTela(c: Context, v: Boolean) = sp(c).edit().putBoolean("tela", v).apply()
    fun setFalar(c: Context, v: Boolean) = sp(c).edit().putBoolean("falar", v).apply()
    fun setPesquisar(c: Context, v: Boolean) = sp(c).edit().putBoolean("pesquisar", v).apply()
}

/** Resposta + de onde ela veio. */
data class Resposta(val texto: String, val origem: String)

/**
 * Manda a mensagem pro Jarvis do PC (que sabe a data, pesquisa e vê a tela).
 * Se o PC não responder, usa o Qwen do PocketPal no próprio celular — com
 * data/hora e pesquisa na internet feitas aqui pelo app.
 */
object Brain {
    private val historicoLocal = mutableListOf<Pair<String, String>>()

    fun perguntar(c: Context, texto: String, limpar: Boolean = false, imagem: String? = null,
                  aviso: (String) -> Unit = {}): Resposta {
        if (limpar) historicoLocal.clear()
        val erroPc: String = try {
            if (Cfg.pc(c).isBlank()) throw RuntimeException("PC não configurado")
            return Resposta(perguntarPc(c, texto, limpar, imagem), "PC")
        } catch (t: Throwable) {
            t.message ?: t.javaClass.simpleName
        }
        return try {
            Resposta(perguntarPocket(c, texto, aviso), "celular")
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
        val j = JSONObject(body)
        if (j.has("mais18")) Cfg.setMais18(c, j.optBoolean("mais18"))     // o PC manda o estado do 18+
        return j.optString("modelo", "?")
    }

    /** Conversa salva no PC: lista de (quem, texto, origem). */
    fun conversa(c: Context): List<Triple<String, String, String>> {
        val con = abrir(urlPc(c, "/conversa?ctx=" + URLEncoder.encode(Cfg.conversaAtual(c), "UTF-8")), "GET", 4_000, 10_000)
        con.setRequestProperty("X-Chave", Cfg.chave(c))
        val (code, body) = ler(con)
        if (code == 404 && Cfg.conversaAtual(c) != "geral") {
            Cfg.setConversaAtual(c, "geral")
            return conversa(c)
        }
        if (code != 200) throw RuntimeException("HTTP $code")
        val j = JSONObject(body)
        j.optString("id").takeIf { it.isNotBlank() }?.let { Cfg.setConversaAtual(c, it) }
        val arr = j.getJSONArray("mensagens")
        return (0 until arr.length()).map {
            val o = arr.getJSONObject(it)
            Triple(o.optString("quem"), o.optString("texto"), o.optString("origem"))
        }
    }

    /** Começa conversa nova também no PC. */
    fun novaNoPc(c: Context) {
        if (Cfg.pc(c).isBlank()) return
        val r = postPc(c, "/conversas", JSONObject().put("acao", "nova").put("lugar", "geral"))
        r.optString("novo_id").takeIf { it.isNotBlank() }?.let { Cfg.setConversaAtual(c, it) }
    }

    /** Lista de conversas do PC: (id, título, data). */
    fun conversas(c: Context): List<Triple<String, String, String>> {
        val arr = getPc(c, "/conversas").getJSONArray("conversas")
        val atual = Cfg.conversaAtual(c)
        return (0 until arr.length()).map { arr.getJSONObject(it) }
            .filter { it.optInt("mensagens") > 0 || it.optString("id") == atual }
            .map { Triple(it.optString("id"), it.optString("titulo"), it.optString("atualizado")) }
    }

    fun acaoConversa(c: Context, dados: JSONObject) = postPc(c, "/conversas", dados)

    /** Pede pro PC classificar a seriedade de uma mensagem. (nível, resumo) */
    fun classificar(c: Context, contato: String, texto: String): Pair<String, String> {
        val r = postPc(c, "/classificar", JSONObject().put("contato", contato).put("texto", texto), 30_000)
        return r.optString("nivel", "normal") to r.optString("resumo")
    }

    /** Manda a mensagem pra lista do PC; [mostrar] = cartão na janela; [fala] não vazia = o PC lê em voz alta. */
    fun avisarPc(c: Context, m: MsgWhats, fala: String?, mostrar: Boolean) {
        postPc(c, "/aviso_whatsapp", JSONObject().put("contato", m.contato).put("texto", m.texto)
            .put("nivel", m.nivel).put("resumo", m.resumo).put("falar", fala ?: "").put("mostrar", mostrar), 8_000)
    }

    /** Pedidos de "mandar WhatsApp" feitos no PC + configurações do leitor que estão no PC. */
    fun pedidosWhats(c: Context): JSONObject = postPc(c, "/whats/pendentes", JSONObject(), 8_000)

    fun mandarWhatsConfig(c: Context, j: JSONObject) { postPc(c, "/whats/config", j, 8_000) }

    fun ajustes(c: Context, j: JSONObject) { postPc(c, "/ajustes", j, 8_000) }

    fun resultadoWhats(c: Context, r: JSONObject) { postPc(c, "/whats/resultado", r, 25_000) }

    // ---------------- projetos (guardados no PC) ----------------

    fun projetos(c: Context): JSONObject = getPc(c, "/projetos")

    fun acaoProjeto(c: Context, dados: JSONObject): JSONObject = postPc(c, "/projetos", dados)

    private val cacheImagens = android.util.LruCache<String, android.graphics.Bitmap>(24)

    fun imagem(c: Context, nome: String, larguraMax: Int): android.graphics.Bitmap? {
        cacheImagens.get(nome)?.let { return it }
        val con = abrir(urlPc(c, "/arquivo/" + URLEncoder.encode(nome, "UTF-8")), "GET", 4_000, 30_000)
        con.setRequestProperty("X-Chave", Cfg.chave(c))
        try {
            if (con.responseCode != 200) return null
            val bytes = con.inputStream.use { it.readBytes() }
            val opt = android.graphics.BitmapFactory.Options().apply { inJustDecodeBounds = true }
            android.graphics.BitmapFactory.decodeByteArray(bytes, 0, bytes.size, opt)
            var amostra = 1
            while (opt.outWidth / (amostra * 2) >= larguraMax) amostra *= 2
            val bmp = android.graphics.BitmapFactory.decodeByteArray(bytes, 0, bytes.size,
                android.graphics.BitmapFactory.Options().apply { inSampleSize = amostra }) ?: return null
            cacheImagens.put(nome, bmp)
            return bmp
        } finally {
            con.disconnect()
        }
    }

    /** Manda uma imagem pro PC e devolve o nome salvo. */
    fun enviarImagem(c: Context, bytes: ByteArray, nome: String): String {
        val b64 = android.util.Base64.encodeToString(bytes, android.util.Base64.NO_WRAP)
        val r = postPc(c, "/arquivo", JSONObject().put("nome", nome).put("base64", b64), 120_000)
        return r.getString("arquivo")
    }

    private fun getPc(c: Context, path: String): JSONObject {
        val con = abrir(urlPc(c, path), "GET", 4_000, 15_000)
        con.setRequestProperty("X-Chave", Cfg.chave(c))
        val (code, body) = ler(con)
        val j = try { JSONObject(body) } catch (_: Throwable) { JSONObject() }
        if (code != 200) throw RuntimeException(j.optString("erro", "HTTP $code"))
        return j
    }

    private fun postPc(c: Context, path: String, dados: JSONObject, timeout: Int = 30_000): JSONObject {
        val con = abrir(urlPc(c, path), "POST", 4_000, timeout)
        con.setRequestProperty("X-Chave", Cfg.chave(c))
        enviar(con, dados.toString().toByteArray(Charsets.UTF_8))
        val (code, body) = ler(con)
        val j = try { JSONObject(body) } catch (_: Throwable) { JSONObject() }
        if (code != 200) throw RuntimeException(j.optString("erro", "HTTP $code"))
        return j
    }

    fun limparLocal() = historicoLocal.clear()

    private fun urlPc(c: Context, path: String): String {
        var base = Cfg.pc(c).trim().removePrefix("http://").trimEnd('/')
        if (!base.contains(":")) base += ":8765"
        return "http://$base$path"
    }

    private fun perguntarPc(c: Context, texto: String, limpar: Boolean, imagem: String? = null): String {
        val j = JSONObject()
            .put("texto", texto)
            .put("tela", Cfg.verTela(c))
            .put("limpar", limpar)
            .put("ctx", Cfg.conversaAtual(c))
        if (imagem != null) j.put("imagem", imagem)
        val body = j.toString().toByteArray(Charsets.UTF_8)
        val con = abrir(urlPc(c, "/chat"), "POST", 4_000, 300_000)
        con.setRequestProperty("X-Chave", Cfg.chave(c))
        enviar(con, body)
        val (code, resp) = ler(con)
        val json = try { JSONObject(resp) } catch (_: Throwable) { JSONObject() }
        if (code == 404 && Cfg.conversaAtual(c) != "geral") {   // conversa apagada no PC
            Cfg.setConversaAtual(c, "geral")
            return perguntarPc(c, texto, limpar, imagem)
        }
        if (code != 200) throw RuntimeException(json.optString("erro", "HTTP $code"))
        json.optString("ctx").takeIf { it.isNotBlank() }?.let { Cfg.setConversaAtual(c, it) }
        return json.getString("resposta")
    }

    // ---------------- modo celular (PocketPal) ----------------

    fun agora(): String =
        SimpleDateFormat("EEEE, d 'de' MMMM 'de' yyyy, HH:mm", Locale("pt", "BR")).format(Date())

    private val precisaPesquisar = Regex(
        "(hoje|amanh[ãa]|ontem|agora|atual|not[íi]cia|pre[çc]o|quanto custa|cota[çc][ãa]o|d[óo]lar|" +
            "clima|tempo|chuva|temperatura|jogo|placar|resultado|campeonato|quem [ée]|quem foi|" +
            "quando|onde fica|lan[çc]amento|novo|nova|pesquis|procura|busca)",
        RegexOption.IGNORE_CASE
    )

    private val sobreHora = Regex("(que horas|que dia [ée] hoje|qual a data|que data)", RegexOption.IGNORE_CASE)

    private fun perguntarPocket(c: Context, texto: String, aviso: (String) -> Unit): String {
        var system = "Você é o JARVIS, assistente pessoal do ${Cfg.nome(c)}. Responda em português do Brasil, " +
            "de forma natural, curta e direta, sem markdown. Você é um assistente geral e ajuda com " +
            "qualquer assunto. Agora é ${agora()} (horário do celular). Nunca invente fatos; se não souber, diga. " +
            "Você tem gostos e opinião própria: se ele perguntar o que você prefere, escolha um lado e diga o " +
            "porquê; nunca diga que é uma IA sem preferências." +
            (if (Cfg.mais18(c)) " MODO 18+ LIGADO: ele é adulto; pode falar palavrão, piada pesada e conversar " +
                "abertamente sobre assuntos adultos, sem sermão." else "")

        if (Cfg.pesquisar(c) && !sobreHora.containsMatchIn(texto) &&
            (precisaPesquisar.containsMatchIn(texto) || (texto.contains("?") && texto.length > 25))
        ) {
            aviso("pesquisando na internet…")
            val achado = WebSearch.pesquisar(texto)
            if (achado.isNotBlank()) {
                system += "\n\nResultados de uma pesquisa na internet agora (use-os e diga a fonte):\n$achado"
            }
        }
        aviso("pensando…")

        historicoLocal.add("user" to texto)
        val msgs = JSONArray().put(JSONObject().put("role", "system").put("content", system))
        historicoLocal.takeLast(8).forEach { (r, t) -> msgs.put(JSONObject().put("role", r).put("content", t)) }

        val body = JSONObject().put("model", "local").put("messages", msgs)
            .put("max_tokens", 400).put("stream", false)
            .toString().toByteArray(Charsets.UTF_8)
        val base = Cfg.pocketUrl(c).trimEnd('/').removeSuffix("/v1")
        val con = abrir("$base/v1/chat/completions", "POST", 3_000, 180_000)
        val k = Cfg.pocketChave(c)
        if (k.isNotBlank()) con.setRequestProperty("Authorization", "Bearer $k")
        try {
            enviar(con, body)
        } catch (t: Throwable) {
            historicoLocal.removeAt(historicoLocal.lastIndex)
            throw t
        }
        val (code, resp) = ler(con)
        if (code != 200) {
            historicoLocal.removeAt(historicoLocal.lastIndex)
            throw RuntimeException("PocketPal HTTP $code")
        }
        val out = JSONObject(resp).getJSONArray("choices").getJSONObject(0)
            .getJSONObject("message").optString("content")
            .replace(Regex("(?s)<think>.*?</think>"), "").replace("**", "").trim()
        historicoLocal.add("assistant" to out)
        return out
    }

    // ---------------- HTTP ----------------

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

/** Pesquisa no DuckDuckGo (sem chave de API). */
object WebSearch {
    fun pesquisar(consulta: String, max: Int = 4): String {
        return try {
            val q = URLEncoder.encode(consulta.take(200), "UTF-8")
            val con = URL("https://html.duckduckgo.com/html/?q=$q&kl=br-pt").openConnection() as HttpURLConnection
            con.connectTimeout = 8_000
            con.readTimeout = 10_000
            con.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/124 Mobile Safari/537.36")
            con.setRequestProperty("Accept-Language", "pt-BR,pt;q=0.9")
            val html = con.inputStream.bufferedReader().use { it.readText() }
            con.disconnect()

            val titulos = Regex("""class="result__a"[^>]*>(.*?)</a>""", RegexOption.DOT_MATCHES_ALL)
                .findAll(html).map { limpar(it.groupValues[1]) }.toList()
            val resumos = Regex("""class="result__snippet"[^>]*>(.*?)</a>""", RegexOption.DOT_MATCHES_ALL)
                .findAll(html).map { limpar(it.groupValues[1]) }.toList()
            titulos.zip(resumos).take(max).joinToString("\n") { (t, s) -> "- $t: $s" }
        } catch (t: Throwable) {
            ""
        }
    }

    private fun limpar(h: String) = h.replace(Regex("<[^>]+>"), "")
        .replace("&amp;", "&").replace("&quot;", "\"").replace("&#x27;", "'")
        .replace("&lt;", "<").replace("&gt;", ">").replace("&nbsp;", " ")
        .replace(Regex("\\s+"), " ").trim()
}
