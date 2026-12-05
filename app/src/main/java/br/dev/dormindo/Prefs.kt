package br.dev.dormindo

import android.content.ComponentName
import android.content.Context
import android.provider.Settings
import android.service.quicksettings.TileService

/** Guarda as configurações do app (ligado/desligado, mensagem, etc). */
object Prefs {
    private const val FILE = "dormindo"
    private const val KEY_ON = "on"
    private const val KEY_MSG = "msg"
    private const val KEY_GROUPS = "groups"
    private const val KEY_REPLIED = "replied"
    private const val KEY_COUNT = "count"

    const val DEFAULT_MSG = "Oi! Tô dormindo agora 😴 Te respondo assim que acordar."

    private fun sp(c: Context) = c.getSharedPreferences(FILE, Context.MODE_PRIVATE)

    fun isOn(c: Context) = sp(c).getBoolean(KEY_ON, false)

    fun setOn(c: Context, on: Boolean) {
        val e = sp(c).edit().putBoolean(KEY_ON, on)
        // Ao ativar, zera a lista de quem já recebeu resposta
        if (on) e.putStringSet(KEY_REPLIED, emptySet()).putInt(KEY_COUNT, 0)
        e.apply()
        // Atualiza o botão da barra de notificações
        TileService.requestListeningState(c, ComponentName(c, SleepTile::class.java))
    }

    fun toggle(c: Context) = setOn(c, !isOn(c))

    fun message(c: Context): String = sp(c).getString(KEY_MSG, DEFAULT_MSG) ?: DEFAULT_MSG
    fun setMessage(c: Context, m: String) = sp(c).edit().putString(KEY_MSG, m).apply()

    fun replyGroups(c: Context) = sp(c).getBoolean(KEY_GROUPS, false)
    fun setReplyGroups(c: Context, v: Boolean) = sp(c).edit().putBoolean(KEY_GROUPS, v).apply()

    fun alreadyReplied(c: Context, chat: String) =
        sp(c).getStringSet(KEY_REPLIED, emptySet())!!.contains(chat)

    fun markReplied(c: Context, chat: String) {
        val set = HashSet(sp(c).getStringSet(KEY_REPLIED, emptySet())!!)
        set.add(chat)
        sp(c).edit()
            .putStringSet(KEY_REPLIED, set)
            .putInt(KEY_COUNT, sp(c).getInt(KEY_COUNT, 0) + 1)
            .apply()
    }

    fun repliedCount(c: Context) = sp(c).getInt(KEY_COUNT, 0)

    /** O usuário já liberou o acesso às notificações? */
    fun hasNotificationAccess(c: Context): Boolean {
        val flat = Settings.Secure.getString(c.contentResolver, "enabled_notification_listeners") ?: return false
        return flat.split(":").any { ComponentName.unflattenFromString(it)?.packageName == c.packageName }
    }
}
