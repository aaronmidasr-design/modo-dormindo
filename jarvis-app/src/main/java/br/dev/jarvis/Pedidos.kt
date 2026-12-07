package br.dev.jarvis

import android.content.Context
import android.os.Build
import kotlin.concurrent.thread

/**
 * Busca no PC, a cada 3 s, os pedidos pro celular (mandar WhatsApp, tirar print da tela).
 * Roda enquanto o leitor de WhatsApp OU o "Jarvis vê a tela" estiver ligado.
 */
object Pedidos {
    private val donos = java.util.Collections.synchronizedSet(mutableSetOf<String>())
    @Volatile private var rodando = false

    @Synchronized
    fun ligar(c: Context, quem: String) {
        donos.add(quem)
        if (rodando) return
        rodando = true
        val app = c.applicationContext
        thread(name = "jarvis-pedidos") {
            try { loop(app) } finally { rodando = false }
        }
    }

    fun desligar(quem: String) { donos.remove(quem) }

    private fun loop(c: Context) {
        while (donos.isNotEmpty()) {
            try {
                if (Cfg.pc(c).isNotBlank()) {
                    val r = Brain.pedidosWhats(c)
                    r.optJSONObject("config")?.let { WhatsStore.aplicarDoPc(c, it) }
                    r.optJSONObject("contatos")?.let { cs ->
                        cs.keys().forEach { WhatsStore.aprenderNumero(c, it, cs.getString(it)) }
                    }
                    val arr = r.optJSONArray("pedidos")
                    if (arr != null) for (i in 0 until arr.length()) executarPedido(c, arr.getJSONObject(i))
                }
            } catch (_: Throwable) {}
            Thread.sleep(3000)
        }
    }

    private fun executarPedido(c: Context, p: org.json.JSONObject) {
        if (p.optString("tipo") == "tela") {            // o PC quer ver a tela do celular
            val r = org.json.JSONObject().put("id", p.optString("id"))
            val (img, erro) = TelaService.capturarAgora()
            if (img != null) r.put("estado", "ok").put("imagem", img) else r.put("estado", "erro").put("erro", erro)
            try { Brain.resultadoWhats(c, r) } catch (_: Throwable) {}
            return
        }
        val id = p.optString("id")
        val contato = p.optString("contato")
        val texto = p.optString("texto")
        val r = org.json.JSONObject().put("id", id)
        val direto = WhatsStore.contatoComResposta(contato)
        if (direto != null && WhatsStore.responder(c, direto, texto)) {
            r.put("estado", "enviado").put("nome", direto)
        } else {
            val semPermissao = Build.VERSION.SDK_INT >= 23 &&
                c.checkSelfPermission(android.Manifest.permission.READ_CONTACTS) != android.content.pm.PackageManager.PERMISSION_GRANTED
            val achados = WhatsStore.buscar(c, contato, !semPermissao)
            when {
                achados.isEmpty() && semPermissao -> r.put("estado", "erro").put("erro",
                    "Ainda não sei o número do $contato. Quando ele te mandar uma mensagem no WhatsApp eu aprendo. " +
                    "Ou abre 💬 no app do celular e toca em “Permitir contatos”.")
                achados.isEmpty() -> r.put("estado", "erro").put("erro",
                    "Ainda não sei o número do $contato no WhatsApp. Quando ele te mandar uma mensagem eu aprendo sozinho.")
                else -> r.put("estado", "sem_conversa").put("numero", achados[0].numero).put("nome", achados[0].nome)
            }
        }
        try { Brain.resultadoWhats(c, r) } catch (_: Throwable) {}
    }

}
