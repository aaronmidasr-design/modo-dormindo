package br.dev.jarvis

import android.app.Notification
import android.app.RemoteInput
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.ContactsContract
import org.json.JSONArray
import org.json.JSONObject
import java.text.Normalizer

/** Uma mensagem recebida no WhatsApp. */
data class MsgWhats(
    val contato: String,
    val texto: String,
    val hora: Long,
    var nivel: String = "…",
    var resumo: String = ""
)

/**
 * Guarda as mensagens recebidas, as configurações do "leitor de WhatsApp"
 * e os botões de resposta das notificações (pra responder sem abrir o WhatsApp).
 */
object WhatsStore {
    private fun sp(c: Context) = c.getSharedPreferences("whats", Context.MODE_PRIVATE)

    // ---------- configurações (sincronizadas com a página WhatsApp do PC) ----------
    fun ativo(c: Context) = sp(c).getBoolean("ativo", true)
    fun setAtivo(c: Context, v: Boolean) { sp(c).edit().putBoolean("ativo", v).apply(); mudou(c) }

    /** A partir de qual nível ele avisa: "urgente", "importante" ou "normal". */
    fun avisarDesde(c: Context): String = sp(c).getString("desde", "importante") ?: "importante"
    fun setAvisarDesde(c: Context, v: String) { sp(c).edit().putString("desde", v).apply(); mudou(c) }

    fun falarUrgentes(c: Context) = sp(c).getBoolean("falar_urgentes", true)
    fun setFalarUrgentes(c: Context, v: Boolean) { sp(c).edit().putBoolean("falar_urgentes", v).apply(); mudou(c) }

    fun avisarNoPc(c: Context) = sp(c).getBoolean("avisar_pc", true)
    fun setAvisarNoPc(c: Context, v: Boolean) { sp(c).edit().putBoolean("avisar_pc", v).apply(); mudou(c) }

    /** Contatos (nomes ou números) que ele SEMPRE lê em voz alta. */
    fun sempreLer(c: Context): String = sp(c).getString("sempre", "") ?: ""
    fun setSempreLer(c: Context, v: String) { sp(c).edit().putString("sempre", v).apply(); mudou(c) }

    private fun configJson(c: Context) = JSONObject()
        .put("ativo", ativo(c)).put("desde", avisarDesde(c)).put("falar_urgentes", falarUrgentes(c))
        .put("avisar_pc", avisarNoPc(c)).put("sempre", sempreLer(c)).put("atualizado", sp(c).getLong("cfg_quando", 0L))

    /** Mudou aqui no celular: marca a hora e manda pro PC. */
    private fun mudou(c: Context) {
        sp(c).edit().putLong("cfg_quando", System.currentTimeMillis()).apply()
        if (Cfg.pc(c).isBlank()) return
        val j = configJson(c)
        Thread { try { Brain.mandarWhatsConfig(c, j) } catch (_: Throwable) {} }.start()
    }

    /** Veio do PC: aplica se for mais nova do que a daqui. */
    fun aplicarDoPc(c: Context, j: JSONObject) {
        val quando = j.optLong("atualizado", 0L)
        val local = sp(c).getLong("cfg_quando", 0L)
        if (quando <= local) {
            // a daqui é mais nova e o PC ainda não sabe (ex.: mudou com o PC desligado): manda
            if (local > quando) Thread { try { Brain.mandarWhatsConfig(c, configJson(c)) } catch (_: Throwable) {} }.start()
            return
        }
        sp(c).edit()
            .putBoolean("ativo", j.optBoolean("ativo", true))
            .putString("desde", j.optString("desde", "importante"))
            .putBoolean("falar_urgentes", j.optBoolean("falar_urgentes", true))
            .putBoolean("avisar_pc", j.optBoolean("avisar_pc", true))
            .putString("sempre", j.optString("sempre", ""))
            .putLong("cfg_quando", quando)
            .apply()
        ouvintes.toList().forEach { runCatching { it() } }
    }

    fun ehSempreLer(c: Context, contato: String): Boolean =
        sempreLer(c).split(",", "\n").map { it.trim() }.filter { it.isNotEmpty() }.any { combina(it, contato) }

    // ---------- comparação de nomes / números ----------
    fun norm(t: String) = Normalizer.normalize(t, Normalizer.Form.NFD)
        .replace(Regex("\\p{M}+"), "").lowercase().filter { it.isLetterOrDigit() }

    fun digitos(t: String) = t.filter { it.isDigit() }

    /** "Passa Fome" combina com "passa fome 🍔"; "51999998888" combina com "+55 51 99999-8888". */
    fun combina(procura: String, contato: String): Boolean {
        val d = digitos(procura)
        if (d.length >= 8) {
            val dc = digitos(contato)
            return dc.length >= 8 && (dc.endsWith(d.takeLast(8)) || d.endsWith(dc.takeLast(8)))
        }
        val p = norm(procura)
        return p.isNotEmpty() && norm(contato).contains(p)
    }

    // ---------- mensagens ----------
    private val lista = mutableListOf<MsgWhats>()
    private var carregado = false
    val ouvintes = mutableListOf<() -> Unit>()

    @Synchronized
    fun mensagens(c: Context): List<MsgWhats> {
        carregar(c)
        return lista.toList()
    }

    @Synchronized
    private fun carregar(c: Context) {
        if (carregado) return
        carregado = true
        try {
            val arr = JSONArray(sp(c).getString("msgs", "[]"))
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                lista.add(MsgWhats(o.optString("contato"), o.optString("texto"), o.optLong("hora"),
                    o.optString("nivel", "normal"), o.optString("resumo")))
            }
        } catch (_: Throwable) {}
    }

    @Synchronized
    fun adicionar(c: Context, m: MsgWhats) {
        carregar(c)
        lista.add(0, m)
        while (lista.size > 150) lista.removeAt(lista.lastIndex)
        salvar(c)
    }

    @Synchronized
    fun salvar(c: Context) {
        val arr = JSONArray()
        lista.forEach {
            arr.put(JSONObject().put("contato", it.contato).put("texto", it.texto).put("hora", it.hora)
                .put("nivel", it.nivel).put("resumo", it.resumo))
        }
        sp(c).edit().putString("msgs", arr.toString()).apply()
        ouvintes.toList().forEach { runCatching { it() } }
    }

    @Synchronized
    fun limpar(c: Context) {
        carregar(c); lista.clear(); salvar(c)
    }

    // ---------- responder ----------
    /** Botão "Responder" mais recente de cada conversa (só existe enquanto a notificação existe). */
    private val acoes = mutableMapOf<String, Notification.Action>()

    @Synchronized
    fun guardarAcao(contato: String, a: Notification.Action) { acoes[contato] = a }

    @Synchronized
    fun esquecerAcao(contato: String) { acoes.remove(contato) }

    /** Nome exato do contato que tem botão de resposta e combina com o que foi falado. */
    @Synchronized
    fun contatoComResposta(procura: String): String? =
        acoes.keys.firstOrNull { norm(it) == norm(procura) } ?: acoes.keys.firstOrNull { combina(procura, it) }

    /** Contatos que mandaram mensagem recentemente (pra sugerir). */
    fun contatosRecentes(c: Context) = mensagens(c).map { it.contato }.distinct()

    /** Responde direto pela notificação. Devolve false se não tiver botão de resposta pra esse contato. */
    @Synchronized
    fun responder(c: Context, contato: String, texto: String): Boolean {
        val a = acoes[contato] ?: return false
        val inputs: Array<RemoteInput> = a.remoteInputs ?: return false
        val res = Bundle()
        inputs.forEach { res.putCharSequence(it.resultKey, texto) }
        val fill = Intent()
        RemoteInput.addResultsToIntent(inputs, fill, res)
        return try {
            a.actionIntent.send(c, 0, fill)
            true
        } catch (_: Throwable) {
            acoes.remove(contato)
            false
        }
    }

    // ---------- mandar pra qualquer contato ----------
    data class Contato(val nome: String, val numero: String)

    // ---------- números aprendidos pelo próprio WhatsApp ----------
    // A notificação do WhatsApp traz o "endereço" da conversa: 5551999998888@s.whatsapp.net pra pessoa
    // e ...@g.us pra grupo. Assim o Jarvis aprende o número de quem te manda mensagem, mesmo sem estar
    // salvo nos Contatos do celular, e nunca confunde com grupo.
    private val JID = Regex("(\\d{8,15})@s\\.whatsapp\\.net")

    fun numeroDaNotificacao(n: Notification, tag: String?): String? {
        val fontes = mutableListOf<String?>(tag)
        if (android.os.Build.VERSION.SDK_INT >= 26) fontes.add(n.shortcutId)
        try {
            n.extras.getParcelableArray(Notification.EXTRA_MESSAGES)?.forEach { b ->
                (b as? Bundle)?.let { fontes.add(it.toString()) }
            }
        } catch (_: Throwable) {}
        for (f in fontes) {
            if (f == null || f.contains("@g.us")) continue
            JID.find(f)?.let { return it.groupValues[1] }
        }
        return null
    }

    @Synchronized
    fun aprenderNumero(c: Context, nome: String, numero: String) {
        val o = try { JSONObject(sp(c).getString("numeros", "{}")!!) } catch (_: Throwable) { JSONObject() }
        if (o.optString(nome) == numero) return
        o.put(nome, numero)
        sp(c).edit().putString("numeros", o.toString()).apply()
    }

    fun numerosAprendidos(c: Context): List<Contato> {
        val o = try { JSONObject(sp(c).getString("numeros", "{}")!!) } catch (_: Throwable) { JSONObject() }
        return o.keys().asSequence().map { Contato(it, o.getString(it)) }.toList()
    }

    /** Procura primeiro em quem já te mandou mensagem no WhatsApp, depois nos Contatos do celular. */
    fun buscar(c: Context, nome: String, comAgenda: Boolean): List<Contato> {
        val doWhats = numerosAprendidos(c).filter { combina(nome, it.nome) || combina(nome, it.numero) }
        val daAgenda = if (comAgenda) buscarNaAgenda(c, nome) else emptyList()
        return (doWhats + daAgenda).distinctBy { digitos(it.numero).takeLast(9) }
            .sortedBy { if (norm(it.nome) == norm(nome)) 0 else 1 }
    }

    /** Procura na agenda do celular (precisa da permissão de contatos). */
    fun buscarNaAgenda(c: Context, nome: String): List<Contato> {
        val achados = mutableListOf<Contato>()
        try {
            c.contentResolver.query(
                ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
                arrayOf(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER),
                null, null, null
            )?.use { cur ->
                while (cur.moveToNext()) {
                    val n = cur.getString(0) ?: continue
                    val num = cur.getString(1) ?: continue
                    if (combina(nome, n) || combina(nome, num)) achados.add(Contato(n, num))
                }
            }
        } catch (_: SecurityException) {}
        // nome exato primeiro, sem números repetidos
        return achados.distinctBy { digitos(it.numero).takeLast(9) }
            .sortedBy { if (norm(it.nome) == norm(nome)) 0 else 1 }
    }

    /** Abre a conversa no WhatsApp com o texto já escrito (aí é só tocar em enviar). */
    fun abrirNoWhatsApp(c: Context, numero: String, texto: String): Boolean {
        var d = digitos(numero)
        if (d.startsWith("0")) d = d.trimStart('0')
        if (d.length in 10..11) d = "55$d"          // número brasileiro sem o código do país
        val uri = Uri.parse("https://api.whatsapp.com/send?phone=$d&text=" + Uri.encode(texto))
        for (pkg in listOf("com.whatsapp", "com.whatsapp.w4b")) {
            try {
                c.startActivity(Intent(Intent.ACTION_VIEW, uri).setPackage(pkg).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                return true
            } catch (_: Throwable) {}
        }
        return false
    }
}
