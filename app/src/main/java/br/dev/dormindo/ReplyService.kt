package br.dev.dormindo

import android.app.Notification
import android.app.RemoteInput
import android.content.Intent
import android.os.Bundle
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log

/**
 * Fica ouvindo as notificações. Quando chega mensagem do WhatsApp e o modo
 * está ativado, usa o botão "Responder" da própria notificação para mandar
 * a mensagem automática. Cada conversa recebe só UMA resposta por ativação.
 */
class ReplyService : NotificationListenerService() {

    private val whatsappPackages = setOf("com.whatsapp", "com.whatsapp.w4b")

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
        // Ignora a notificação-resumo ("5 mensagens de 3 conversas")
        if (n.flags and Notification.FLAG_GROUP_SUMMARY != 0) return

        val extras = n.extras
        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString() ?: return
        val convTitle = extras.getCharSequence(Notification.EXTRA_CONVERSATION_TITLE)?.toString()
        val isGroup = extras.getBoolean(Notification.EXTRA_IS_GROUP_CONVERSATION, false) ||
            convTitle != null

        if (isGroup && !Prefs.replyGroups(this)) return

        // Identifica a conversa (nome do grupo ou do contato)
        val chat = (convTitle ?: title).trim()
        if (chat.isEmpty() || chat.equals("WhatsApp", ignoreCase = true)) return
        if (!Prefs.isAllowed(this, chat)) return
        if (Prefs.alreadyReplied(this, chat)) return

        // Procura o botão "Responder" da notificação
        val action = n.actions?.firstOrNull { a ->
            a.remoteInputs?.any { it.allowFreeFormInput } == true
        } ?: return

        val inputs: Array<RemoteInput> = action.remoteInputs
        val msg = Prefs.message(this)

        val results = Bundle()
        inputs.forEach { results.putCharSequence(it.resultKey, msg) }
        val fillIn = Intent()
        RemoteInput.addResultsToIntent(inputs, fillIn, results)

        action.actionIntent.send(this, 0, fillIn)
        Prefs.markReplied(this, chat)
        Log.i("Dormindo", "Respondido: $chat")
    }
}
