package br.dev.jarvis

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import kotlin.concurrent.thread

/**
 * Lê as mensagens que chegam no WhatsApp (só conversas individuais, nunca grupos),
 * classifica a seriedade e avisa: notificação, voz e/ou cartão na janela do PC.
 */
class WhatsAppService : NotificationListenerService() {

    private val pacotes = setOf("com.whatsapp", "com.whatsapp.w4b")
    private val vistos = LinkedHashMap<String, Long>()

    @Volatile private var conectado = false

    override fun onListenerConnected() {
        criarCanais(this)
        conectado = true
        thread(name = "jarvis-pedidos") { buscarPedidos() }
        // aprende o número de quem já tem notificação aberta agora
        try {
            activeNotifications?.filter { it.packageName in pacotes }?.forEach { sbn ->
                val ex = sbn.notification.extras
                if (ex.getBoolean(Notification.EXTRA_IS_GROUP_CONVERSATION, false) ||
                    ex.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE) != null) return@forEach
                val nome = ex.getCharSequence(Notification.EXTRA_TITLE)?.toString()?.trim() ?: return@forEach
                WhatsStore.numeroDaNotificacao(sbn.notification, sbn.tag)?.let { WhatsStore.aprenderNumero(this, nome, it) }
            }
        } catch (_: Throwable) {}
    }

    override fun onListenerDisconnected() {
        conectado = false
    }

    override fun onDestroy() {
        conectado = false
        super.onDestroy()
    }

    /** Fica conferindo se o PC pediu pra mandar alguma mensagem ("Jarvis, manda pro Fulano..."). */
    private fun buscarPedidos() {
        while (conectado) {
            try {
                if (Cfg.pc(this).isNotBlank()) {
                    val r = Brain.pedidosWhats(this)
                    r.optJSONObject("config")?.let { WhatsStore.aplicarDoPc(this, it) }
                    r.optJSONObject("contatos")?.let { cs ->
                        cs.keys().forEach { WhatsStore.aprenderNumero(this, it, cs.getString(it)) }
                    }
                    val arr = r.optJSONArray("pedidos")
                    if (arr != null) for (i in 0 until arr.length()) executarPedido(arr.getJSONObject(i))
                }
            } catch (_: Throwable) {}
            Thread.sleep(3000)
        }
    }

    private fun executarPedido(p: org.json.JSONObject) {
        if (p.optString("tipo") == "tela") {            // o PC quer ver a tela do celular
            val r = org.json.JSONObject().put("id", p.optString("id"))
            val (img, erro) = TelaService.capturarAgora()
            if (img != null) r.put("estado", "ok").put("imagem", img) else r.put("estado", "erro").put("erro", erro)
            try { Brain.resultadoWhats(this, r) } catch (_: Throwable) {}
            return
        }
        val id = p.optString("id")
        val contato = p.optString("contato")
        val texto = p.optString("texto")
        val r = org.json.JSONObject().put("id", id)
        val direto = WhatsStore.contatoComResposta(contato)
        if (direto != null && WhatsStore.responder(this, direto, texto)) {
            r.put("estado", "enviado").put("nome", direto)
        } else {
            val semPermissao = Build.VERSION.SDK_INT >= 23 &&
                checkSelfPermission(android.Manifest.permission.READ_CONTACTS) != android.content.pm.PackageManager.PERMISSION_GRANTED
            val achados = WhatsStore.buscar(this, contato, !semPermissao)
            when {
                achados.isEmpty() && semPermissao -> r.put("estado", "erro").put("erro",
                    "Ainda não sei o número do $contato. Quando ele te mandar uma mensagem no WhatsApp eu aprendo. " +
                    "Ou abre 💬 no app do celular e toca em “Permitir contatos”.")
                achados.isEmpty() -> r.put("estado", "erro").put("erro",
                    "Ainda não sei o número do $contato no WhatsApp. Quando ele te mandar uma mensagem eu aprendo sozinho.")
                else -> r.put("estado", "sem_conversa").put("numero", achados[0].numero).put("nome", achados[0].nome)
            }
        }
        try { Brain.resultadoWhats(this, r) } catch (_: Throwable) {}
    }

    override fun onNotificationRemoved(sbn: StatusBarNotification) {
        // a notificação sumiu (você leu no WhatsApp): o botão de resposta dela não vale mais
        if (sbn.packageName in pacotes) {
            sbn.notification.extras.getCharSequence(Notification.EXTRA_TITLE)?.toString()?.let {
                WhatsStore.esquecerAcao(it.trim())
            }
        }
    }

    override fun onNotificationPosted(sbn: StatusBarNotification) {
        try { tratar(sbn) } catch (_: Throwable) {}
    }

    private fun tratar(sbn: StatusBarNotification) {
        if (sbn.packageName !in pacotes) return
        val n = sbn.notification
        if (n.flags and Notification.FLAG_GROUP_SUMMARY != 0) return
        val ex = n.extras

        // nunca grupos
        val tituloConversa = ex.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE)?.toString()
        if (ex.getBoolean(Notification.EXTRA_IS_GROUP_CONVERSATION, false) || tituloConversa != null) return

        val contato = ex.getCharSequence(Notification.EXTRA_TITLE)?.toString()?.trim() ?: return
        if (contato.isEmpty() || contato.equals("WhatsApp", true)) return
        if (sbn.tag?.contains("@g.us") == true || (Build.VERSION.SDK_INT >= 26 && n.shortcutId?.contains("@g.us") == true)) return
        WhatsStore.numeroDaNotificacao(n, sbn.tag)?.let { WhatsStore.aprenderNumero(this, contato, it) }

        // guarda o botão "Responder" pra poder responder por voz depois
        n.actions?.firstOrNull { a -> a.remoteInputs?.any { it.allowFreeFormInput } == true }?.let {
            WhatsStore.guardarAcao(contato, it)
        }
        if (!WhatsStore.ativo(this)) return

        val (texto, minha) = ultimaMensagem(ex)
        if (texto.isBlank() || minha) return
        if (texto.matches(Regex("\\d+ (novas )?mensage(m|ns).*", RegexOption.IGNORE_CASE))) return

        val chave = "$contato|$texto"
        val agora = System.currentTimeMillis()
        synchronized(vistos) {
            if ((vistos[chave] ?: 0L) > agora - 10 * 60_000) return   // já avisou essa
            vistos[chave] = agora
            while (vistos.size > 300) vistos.remove(vistos.keys.first())
        }

        val m = MsgWhats(contato, texto, agora)
        WhatsStore.adicionar(this, m)
        thread(name = "jarvis-whats") { classificarEAvisar(m) }
    }

    /** Última mensagem da conversa e se fui eu que mandei. */
    private fun ultimaMensagem(ex: Bundle): Pair<String, Boolean> {
        @Suppress("DEPRECATION")
        val arr = ex.getParcelableArray(Notification.EXTRA_MESSAGES)
        val ult = arr?.lastOrNull() as? Bundle
        if (ult != null) {
            val t = ult.getCharSequence("text")?.toString()?.trim() ?: ""
            var remetente = ult.getCharSequence("sender")?.toString()
            if (remetente == null && Build.VERSION.SDK_INT >= 28) {
                @Suppress("DEPRECATION")
                remetente = (ult.get("sender_person") as? android.app.Person)?.name?.toString()
            }
            return t to (remetente == null)
        }
        val t = (ex.getCharSequence(Notification.EXTRA_BIG_TEXT) ?: ex.getCharSequence(Notification.EXTRA_TEXT))
            ?.toString()?.trim() ?: ""
        return t to false
    }

    private fun classificarEAvisar(m: MsgWhats) {
        var nivel: String
        var resumo = ""
        try {
            if (Cfg.pc(this).isBlank()) throw RuntimeException()
            val r = Brain.classificar(this, m.contato, m.texto)
            nivel = r.first; resumo = r.second
        } catch (_: Throwable) {
            nivel = porPalavras(m.texto)
        }
        m.nivel = nivel
        m.resumo = resumo
        WhatsStore.salvar(this)

        val sempre = WhatsStore.ehSempreLer(this, m.contato)
        val ordem = listOf("urgente", "importante", "normal", "baixo")
        val avisa = sempre || ordem.indexOf(nivel) <= ordem.indexOf(WhatsStore.avisarDesde(this))

        if (avisa) notificar(m, sempre)
        // leitura em voz alta: SÓ pelo PC. Com o PC desligado, o celular não lê nada.
        val fala = when {
            sempre -> "${m.contato} disse: ${m.texto}"
            nivel == "urgente" && WhatsStore.falarUrgentes(this) -> "Mensagem urgente de ${m.contato}: ${m.texto}"
            else -> null
        }
        val mostrarNoPc = avisa && WhatsStore.avisarNoPc(this)
        if (Cfg.pc(this).isNotBlank()) {      // toda mensagem vai pra lista do PC
            try { Brain.avisarPc(this, m, fala, mostrarNoPc) } catch (_: Throwable) {}
        }
    }

    private fun porPalavras(t: String): String {
        val u = Regex("(urgente|urg[eê]ncia|emerg[eê]ncia|socorro|acidente|hospital|pol[ií]cia|morreu|faleceu|me liga|" +
            "liga (pra mim|agora|aqui)|atende|preso|assalt|machuc|sangr|inc[eê]ndio|desaparec)", RegexOption.IGNORE_CASE)
        val i = Regex("(pix|pagamento|pagar|boleto|dinheiro|d[ií]vida|reuni[aã]o|prova|trabalho|entrevista|hor[aá]rio|" +
            "amanh[aã]|hoje|prazo|contrato|documento|consulta|m[eé]dico|preciso|importante|\\?$)", RegexOption.IGNORE_CASE)
        return when {
            u.containsMatchIn(t) -> "urgente"
            i.containsMatchIn(t) -> "importante"
            t.length <= 12 -> "baixo"
            else -> "normal"
        }
    }

    private fun notificar(m: MsgWhats, sempre: Boolean) {
        val canal = when (m.nivel) { "urgente" -> CANAL_URGENTE; "importante" -> CANAL_IMPORTANTE; else -> CANAL_NORMAL }
        val abrir = Intent(this, WhatsAppActivity::class.java).putExtra("contato", m.contato)
        val pi = PendingIntent.getActivity(this, m.contato.hashCode(), abrir,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val voz = Intent(this, WhatsAppActivity::class.java).putExtra("contato", m.contato).putExtra("voz", true)
        val piVoz = PendingIntent.getActivity(this, m.contato.hashCode() + 1, voz,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val emoji = when (m.nivel) { "urgente" -> "🔴"; "importante" -> "🟡"; "normal" -> "⚪"; else -> "·" }
        val b = construtor(canal)
            .setSmallIcon(R.drawable.ic_jarvis)
            .setContentTitle("$emoji ${m.contato} · ${m.nivel}")
            .setContentText(m.resumo.ifBlank { m.texto })
            .setStyle(Notification.BigTextStyle().bigText(
                (if (m.resumo.isNotBlank()) "${m.resumo}\n\n" else "") + "“${m.texto}”"))
            .setContentIntent(pi)
            .setAutoCancel(true)
            .addAction(Notification.Action.Builder(null, "🎤 Responder por voz", piVoz).build())
        if (sempre) b.setSubText("contato que o Jarvis sempre lê")
        val nm = getSystemService(NotificationManager::class.java)
        try { nm.notify(m.contato.hashCode(), b.build()) } catch (_: SecurityException) {}
    }

    @Suppress("DEPRECATION")
    private fun construtor(canal: String) =
        if (Build.VERSION.SDK_INT >= 26) Notification.Builder(this, canal) else Notification.Builder(this)

    companion object {
        const val CANAL_URGENTE = "whats_urgente"
        const val CANAL_IMPORTANTE = "whats_importante"
        const val CANAL_NORMAL = "whats_normal"

        fun criarCanais(c: Context) {
            if (Build.VERSION.SDK_INT < 26) return
            val nm = c.getSystemService(NotificationManager::class.java)
            nm.createNotificationChannel(NotificationChannel(CANAL_URGENTE, "WhatsApp — urgente",
                NotificationManager.IMPORTANCE_HIGH).apply { description = "Mensagens que o Jarvis achou urgentes" })
            nm.createNotificationChannel(NotificationChannel(CANAL_IMPORTANTE, "WhatsApp — importante",
                NotificationManager.IMPORTANCE_DEFAULT))
            nm.createNotificationChannel(NotificationChannel(CANAL_NORMAL, "WhatsApp — normal",
                NotificationManager.IMPORTANCE_LOW))
        }
    }
}
