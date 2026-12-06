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
    private const val KEY_ONLY = "only"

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

    /** Nomes separados por vírgula. Vazio = responde todo mundo. */
    fun onlyContacts(c: Context): String = sp(c).getString(KEY_ONLY, "Passa Fome") ?: ""
    fun setOnlyContacts(c: Context, v: String) = sp(c).edit().putString(KEY_ONLY, v).apply()

    private fun norm(t: String) = java.text.Normalizer.normalize(t, java.text.Normalizer.Form.NFD)
        .replace(Regex("\\p{M}+"), "")
        .lowercase()
        .filter { it.isLetterOrDigit() }

    /** O contato está na lista? (ignora maiúsculas, acentos, espaços e emojis) */
    fun isAllowed(c: Context, chat: String): Boolean {
        val names = onlyContacts(c).split(",").map { norm(it) }.filter { it.isNotEmpty() }
        if (names.isEmpty()) return true
        val n = norm(chat)
        return names.any { n.contains(it) }
    }

    // ---- IA (PocketPal) ----
    const val DEFAULT_PROMPT = "Você está respondendo mensagens de WhatsApp no lugar do dono deste " +
        "celular, que está dormindo agora. Responda em português do Brasil, curto (1 ou 2 frases), " +
        "informal e simpático. Deixe claro que é uma resposta automática e que ele responde quando " +
        "acordar. Nunca marque compromissos, não prometa nada e não invente informações sobre ele."

    fun aiMode(c: Context) = sp(c).getBoolean("ai", false)
    fun setAiMode(c: Context, v: Boolean) = sp(c).edit().putBoolean("ai", v).apply()
    fun aiUrl(c: Context): String = sp(c).getString("ai_url", "http://127.0.0.1:8080") ?: ""
    fun setAiUrl(c: Context, v: String) = sp(c).edit().putString("ai_url", v).apply()
    fun aiKey(c: Context): String = sp(c).getString("ai_key", "") ?: ""
    fun setAiKey(c: Context, v: String) = sp(c).edit().putString("ai_key", v).apply()
    fun aiPrompt(c: Context): String = sp(c).getString("ai_prompt", DEFAULT_PROMPT) ?: DEFAULT_PROMPT
    fun setAiPrompt(c: Context, v: String) = sp(c).edit().putString("ai_prompt", v).apply()
    fun webSearch(c: Context) = sp(c).getBoolean("web", true)
    fun setWebSearch(c: Context, v: Boolean) = sp(c).edit().putBoolean("web", v).apply()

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
