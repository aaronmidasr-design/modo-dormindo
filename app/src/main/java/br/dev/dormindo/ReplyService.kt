package br.dev.dormindo

import android.app.Notification
import android.app.Person
import android.app.RemoteInput
import android.content.Intent
import android.os.Build
import android.os.Bundle
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log
import java.util.Collections
import kotlin.concurrent.thread

/**
 * Fica ouvindo as notificações. Quando chega mensagem do WhatsApp e o modo
 * está ativado, usa o botão "Responder" da própria notificação.
 *
 * - Modo simples: manda a mensagem fixa, UMA vez por contato por ativação.
 * - Modo IA: pede a resposta pro Qwen no PocketPal e responde cada mensagem
 *   (com um intervalo mínimo por contato). Se a IA falhar, manda a mensagem fixa.
 */
class ReplyService : NotificationListenerService() {

    private val whatsappPackages = setOf("com.whatsapp", "com.whatsapp.w4b")

    private val busy = Collections.synchronizedSet(HashSet<String>())
    private val lastSeen = Collections.synchronizedMap(HashMap<String, String>())
    private val lastSent = Collections.synchronizedMap(HashMap<String, String>())
    private val lastTime = Collections.synchronizedMap(HashMap<String, Long>())

    override fun onNotificationPosted(sbn: StatusBarNotification) {
        try {
            handle(sbn)
        } catch (t: Throwable) {
            Log.e("Dormindo", "Erro ao responder", t)
        }
    }

    private fun handle(sbn: StatusBarNotification) {
        if (!Prefs.isOn(this)) return
        if (sbn.packageName !in whatsappPackages) return

        val n = sbn.notification
        if (n.flags and Notification.FLAG_GROUP_SUMMARY != 0) return

        val extras = n.extras
        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString() ?: return
        val convTitle = extras.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE)?.toString()
        val isGroup = extras.getBoolean(Notification.EXTRA_IS_GROUP_CONVERSATION, false) ||
            convTitle != null
        if (isGroup && !Prefs.replyGroups(this)) return

        val chat = (convTitle ?: title).trim()
        if (chat.isEmpty() || chat.equals("WhatsApp", ignoreCase = true)) return
        if (!Prefs.isAllowed(this, chat)) return

        val action = n.actions?.firstOrNull { a ->
            a.remoteInputs?.any { it.allowFreeFormInput } == true
        } ?: return

        if (!Prefs.aiMode(this)) {
            if (Prefs.alreadyReplied(this, chat)) return
            send(action, Prefs.message(this))
            Prefs.markReplied(this, chat)
            return
        }

        // ---- Modo IA ----
        val history = readHistory(extras, title)
        val last = history.lastOrNull() ?: return
        if (last.fromMe) return                              // última msg foi sua/do app
        if (last.text == lastSent[chat]) return              // é a resposta que o app mandou
        if (last.text == lastSeen[chat]) return              // já tratou essa mensagem
        lastSeen[chat] = last.text

        val now = System.currentTimeMillis()
        if (now - (lastTime[chat] ?: 0L) < 15_000) return    // no máximo 1 resposta a cada 15 s
        if (!busy.add(chat)) return                          // já está gerando uma resposta

        thread(name = "dormindo-ai") {
            try {
                val reply = try {
                    Ai.reply(this, chat, history)
                } catch (t: Throwable) {
                    Log.w("Dormindo", "IA falhou, usando mensagem fixa", t)
                    null
                } ?: Prefs.message(this)

                lastSent[chat] = reply
                lastTime[chat] = System.currentTimeMillis()
                send(action, reply)
                Prefs.markReplied(this, chat)
            } catch (t: Throwable) {
                Log.e("Dormindo", "Erro ao enviar", t)
            } finally {
                busy.remove(chat)
            }
        }
    }

    /** Lê as últimas mensagens da conversa que o WhatsApp coloca na notificação. */
    private fun readHistory(extras: Bundle, title: String): List<Msg> {
        @Suppress("DEPRECATION")
        val arr = extras.getParcelableArray(Notification.EXTRA_MESSAGES)
        val list = arr?.mapNotNull { p ->
            val b = p as? Bundle ?: return@mapNotNull null
            val text = b.getCharSequence("text")?.toString()?.trim()
            if (text.isNullOrEmpty()) return@mapNotNull null
            var sender = b.getCharSequence("sender")?.toString()
            if (sender == null && Build.VERSION.SDK_INT >= 28) {
                @Suppress("DEPRECATION")
                sender = (b.get("sender_person") as? Person)?.name?.toString()
            }
            Msg(fromMe = sender == null, text = text)
        }.orEmpty()

        if (list.isNotEmpty()) return list

        // Plano B: só o texto da notificação
        val text = extras.getCharSequence(Notification.EXTRA_TEXT)?.toString()?.trim()
        return if (text.isNullOrEmpty()) emptyList() else listOf(Msg(false, text))
    }

    private fun send(action: Notification.Action, msg: String) {
        val inputs: Array<RemoteInput> = action.remoteInputs
        val results = Bundle()
        inputs.forEach { results.putCharSequence(it.resultKey, msg) }
        val fillIn = Intent()
        RemoteInput.addResultsToIntent(inputs, fillIn, results)
        action.actionIntent.send(this, 0, fillIn)
        Log.i("Dormindo", "Respondido")
    }
}
