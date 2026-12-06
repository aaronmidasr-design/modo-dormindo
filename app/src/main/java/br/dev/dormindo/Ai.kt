package br.dev.dormindo

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

/** Uma mensagem da conversa. fromMe = foi você (ou o app) que mandou. */
data class Msg(val fromMe: Boolean, val text: String)

/** Conversa com o modelo carregado no PocketPal (servidor local compatível com OpenAI). */
object Ai {

    fun reply(c: Context, chat: String, history: List<Msg>): String? {
        val messages = JSONArray()
        var system = Prefs.aiPrompt(c) + "\nVocê está conversando com: $chat."

        val lastQuestion = history.lastOrNull { !it.fromMe }?.text ?: return null
        if (Prefs.webSearch(c) && looksLikeQuestion(lastQuestion)) {
            val found = WebSearch.search(lastQuestion)
            if (found.isNotBlank()) {
                system += "\n\nResultados de uma pesquisa na internet sobre a última mensagem " +
                    "(use só se ajudar, e seja breve):\n$found"
            }
        }
        messages.put(JSONObject().put("role", "system").put("content", system))
        history.takeLast(6).forEach {
            messages.put(JSONObject()
                .put("role", if (it.fromMe) "assistant" else "user")
                .put("content", it.text))
        }
        return chat(c, messages, maxTokens = 160)
    }

    /** Teste rápido usado pelo botão "Testar conexão". */
    fun test(c: Context): String {
        val msgs = JSONArray().put(JSONObject().put("role", "user").put("content", "Diga só: funcionando!"))
        return chat(c, msgs, maxTokens = 20) ?: "(resposta vazia)"
    }

    private fun looksLikeQuestion(t: String) = t.contains("?") && t.length >= 12

    private fun chat(c: Context, messages: JSONArray, maxTokens: Int): String? {
        val body = JSONObject()
            .put("model", "local")
            .put("messages", messages)
            .put("max_tokens", maxTokens)
            .put("temperature", 0.7)
            .put("stream", false)
            .toString().toByteArray(Charsets.UTF_8)

        val base = Prefs.aiUrl(c).trimEnd('/')
        val url = URL(if (base.endsWith("/v1")) "$base/chat/completions" else "$base/v1/chat/completions")
        val con = url.openConnection() as HttpURLConnection
        try {
            con.requestMethod = "POST"
            con.connectTimeout = 5_000
            con.readTimeout = 120_000
            con.doOutput = true
            con.setRequestProperty("Content-Type", "application/json")
            con.setFixedLengthStreamingMode(body.size) // PocketPal exige Content-Length
            val key = Prefs.aiKey(c)
            if (key.isNotBlank()) con.setRequestProperty("Authorization", "Bearer $key")
            con.outputStream.use { it.write(body) }

            val code = con.responseCode
            val stream = if (code in 200..299) con.inputStream else con.errorStream
            val text = stream?.bufferedReader()?.use { it.readText() } ?: ""
            if (code !in 200..299) throw RuntimeException("HTTP $code: ${text.take(200)}")

            val content = JSONObject(text).getJSONArray("choices")
                .getJSONObject(0).getJSONObject("message").optString("content")
            return clean(content)
        } finally {
            con.disconnect()
        }
    }

    /** Tira blocos de "pensamento" (Qwen3) e espaços sobrando. */
    private fun clean(s: String): String? {
        val out = s.replace(Regex("(?s)<think>.*?</think>"), "")
            .replace(Regex("(?s)^.*</think>"), "")
            .trim()
        return out.ifBlank { null }
    }
}

/** Pesquisa simples no DuckDuckGo (sem chave de API). */
object WebSearch {
    fun search(query: String, max: Int = 3): String {
        return try {
            val q = URLEncoder.encode(query.take(200), "UTF-8")
            val con = URL("https://html.duckduckgo.com/html/?q=$q").openConnection() as HttpURLConnection
            con.connectTimeout = 8_000
            con.readTimeout = 10_000
            con.setRequestProperty("User-Agent", "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36")
            val html = con.inputStream.bufferedReader().use { it.readText() }
            con.disconnect()

            val titles = Regex("""class="result__a"[^>]*>(.*?)</a>""", RegexOption.DOT_MATCHES_ALL)
                .findAll(html).map { strip(it.groupValues[1]) }.toList()
            val snippets = Regex("""class="result__snippet"[^>]*>(.*?)</a>""", RegexOption.DOT_MATCHES_ALL)
                .findAll(html).map { strip(it.groupValues[1]) }.toList()

            titles.zip(snippets).take(max)
                .joinToString("\n") { (t, s) -> "- $t: $s" }
        } catch (t: Throwable) {
            ""
        }
    }

    private fun strip(h: String) = h.replace(Regex("<[^>]+>"), "")
        .replace("&amp;", "&").replace("&quot;", "\"").replace("&#x27;", "'")
        .replace("&lt;", "<").replace("&gt;", ">").replace("&nbsp;", " ")
        .replace(Regex("\\s+"), " ").trim()
}
