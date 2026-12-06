package br.dev.jarvis

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.text.InputType
import android.view.Gravity
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import java.util.Locale

/**
 * "Jarvis, quero mandar uma mensagem pro Fulano" → pergunta o que mandar → mostra o texto → você confirma.
 * - Se o Fulano te mandou mensagem há pouco, responde direto pela notificação.
 * - Senão, acha o número na agenda e abre o WhatsApp com o texto pronto (é só tocar em enviar).
 * Nunca manda pra grupos.
 */
class EnvioWhats(private val a: Activity, private val escuro: Boolean) {

    private var tts: TextToSpeech? = null
    private var ttsOk = false
    private var nome: String? = null
    private var depoisDaPermissao: (() -> Unit)? = null

    init {
        tts = TextToSpeech(a) { st ->
            ttsOk = st == TextToSpeech.SUCCESS
            if (ttsOk) tts?.language = Locale("pt", "BR")
        }
    }

    fun fechar() { tts?.shutdown() }

    private fun tema() = if (escuro) android.R.style.Theme_DeviceDefault_Dialog_Alert
                         else android.R.style.Theme_DeviceDefault_Light_Dialog_Alert

    /** Começa o fluxo. Qualquer parte pode vir vazia: ele pergunta. */
    fun iniciar(contato: String?, texto: String?) {
        nome = contato?.trim()?.trimEnd('.', ',', '!', '?')?.takeIf { it.isNotBlank() }
        when {
            nome == null -> perguntar("Pra quem você quer mandar?", PEDIR_NOME)
            texto.isNullOrBlank() -> perguntar("O que você quer mandar pro $nome?", PEDIR_TEXTO)
            else -> confirmar(nome!!, texto)
        }
    }

    /** Fala a pergunta e abre o microfone logo depois. */
    private fun perguntar(pergunta: String, codigo: Int) {
        val abrir = {
            a.runOnUiThread {
                val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                    putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                    putExtra(RecognizerIntent.EXTRA_LANGUAGE, "pt-BR")
                    putExtra(RecognizerIntent.EXTRA_PROMPT, pergunta)
                }
                try {
                    @Suppress("DEPRECATION")
                    a.startActivityForResult(i, codigo)
                } catch (_: Throwable) {
                    Toast.makeText(a, "Reconhecimento de voz não disponível", Toast.LENGTH_LONG).show()
                }
            }
        }
        if (ttsOk && Cfg.falar(a)) {
            tts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
                override fun onStart(id: String?) {}
                override fun onDone(id: String?) { if (id == "pergunta") abrir() }
                @Deprecated("Deprecated in Java")
                override fun onError(id: String?) { if (id == "pergunta") abrir() }
            })
            tts?.speak(pergunta, TextToSpeech.QUEUE_FLUSH, null, "pergunta")
        } else abrir()
    }

    /** A activity repassa o resultado do microfone pra cá. Devolve true se era nosso. */
    fun resultado(requestCode: Int, resultCode: Int, data: Intent?): Boolean {
        if (requestCode != PEDIR_NOME && requestCode != PEDIR_TEXTO) return false
        if (resultCode != Activity.RESULT_OK) return true
        val fala = data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()?.trim()
        if (fala.isNullOrBlank()) return true
        if (requestCode == PEDIR_NOME) {
            nome = fala
            perguntar("O que você quer mandar pro $fala?", PEDIR_TEXTO)
        } else {
            confirmar(nome ?: return true, fala)
        }
        return true
    }

    /** Mostra pra quem e o texto (dá pra corrigir) antes de mandar. */
    fun confirmar(contato: String, texto: String) {
        val comResposta = WhatsStore.contatoComResposta(contato)
        val box = LinearLayout(a).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(22), dp(6), dp(22), 0) }
        box.addView(TextView(a).apply {
            text = if (comResposta != null) "Para: $comResposta  ·  vai direto pela notificação"
                   else "Para: $contato  ·  abre o WhatsApp com o texto pronto"
            textSize = 13f
        })
        val campo = EditText(a).apply {
            setText(texto); minLines = 2; maxLines = 8; gravity = Gravity.TOP
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
        }
        box.addView(campo)
        AlertDialog.Builder(a, tema())
            .setTitle("Mandar mensagem?")
            .setView(box)
            .setPositiveButton("Enviar") { _, _ -> enviar(contato, campo.text.toString().trim()) }
            .setNeutralButton("🎤 Falar de novo") { _, _ -> nome = contato; perguntar("O que você quer mandar pro $contato?", PEDIR_TEXTO) }
            .setNegativeButton("Cancelar", null)
            .show()
    }

    private fun enviar(contato: String, texto: String) {
        if (texto.isBlank()) return
        val direto = WhatsStore.contatoComResposta(contato)
        if (direto != null && WhatsStore.responder(a, direto, texto)) {
            avisar("Mandei pro $direto ✓")
            return
        }
        // não tem conversa aberta: procura em quem já te mandou mensagem no WhatsApp
        val doWhats = WhatsStore.buscar(a, contato, false)
        if (doWhats.size == 1) { abrir(doWhats[0], texto); return }
        comPermissaoDeContatos {
            val achados = WhatsStore.buscar(a, contato, true)
            when {
                achados.isEmpty() -> avisar("Ainda não sei o número do $contato no WhatsApp. Quando ele te mandar uma mensagem eu aprendo sozinho.")
                achados.size == 1 -> abrir(achados[0], texto)
                else -> AlertDialog.Builder(a, tema()).setTitle("Qual $contato?")
                    .setItems(achados.take(8).map { "${it.nome}  ·  ${it.numero}" }.toTypedArray()) { _, i ->
                        abrir(achados[i], texto) }
                    .setNegativeButton("Cancelar", null).show()
            }
        }
    }

    private fun abrir(c: WhatsStore.Contato, texto: String) {
        if (WhatsStore.abrirNoWhatsApp(a, c.numero, texto)) {
            Toast.makeText(a, "Abri a conversa com ${c.nome}. É só tocar em enviar ➤", Toast.LENGTH_LONG).show()
        } else avisar("Não consegui abrir o WhatsApp.")
    }

    private fun comPermissaoDeContatos(acao: () -> Unit) {
        if (Build.VERSION.SDK_INT < 23 ||
            a.checkSelfPermission(Manifest.permission.READ_CONTACTS) == PackageManager.PERMISSION_GRANTED) {
            acao(); return
        }
        depoisDaPermissao = acao
        a.requestPermissions(arrayOf(Manifest.permission.READ_CONTACTS), PERMISSAO_CONTATOS)
    }

    /** A activity repassa o resultado das permissões pra cá. */
    fun permissao(requestCode: Int, ok: Boolean) {
        if (requestCode != PERMISSAO_CONTATOS) return
        val acao = depoisDaPermissao
        depoisDaPermissao = null
        if (ok) acao?.invoke() else avisar("Sem acesso aos contatos não consigo achar o número.")
    }

    private fun avisar(t: String) {
        Toast.makeText(a, t, Toast.LENGTH_LONG).show()
        if (ttsOk && Cfg.falar(a)) tts?.speak(t.replace("✓", ""), TextToSpeech.QUEUE_FLUSH, null, "aviso")
    }

    private fun dp(v: Int) = (v * a.resources.displayMetrics.density).toInt()

    companion object {
        const val PEDIR_NOME = 61
        const val PEDIR_TEXTO = 62
        const val PERMISSAO_CONTATOS = 63

        private val CMD = Regex(
            "^(?:jarvis[,!]?\\s+)?(?:eu\\s+)?(?:quero\\s+|queria\\s+|pode\\s+|consegue\\s+)?" +
                "(?:mandar|manda|mande|enviar|envia|envie|responder|responde|responda|escrever|escreve)" +
                "(?:\\s+uma)?(?:\\s+(?:mensagem|msg|zap|whats|whatsapp))?" +
                "\\s+(?:pro|pra|para o|para a|para|ao|à|pro contato|pra contato)\\s+(.+)$",
            RegexOption.IGNORE_CASE)

        /**
         * Reconhece pedidos tipo:
         *  "quero mandar uma mensagem pro Passa Fome"           → (Passa Fome, null)
         *  "manda pro Passa Fome que eu chego em 10 minutos"    → (Passa Fome, "eu chego em 10 minutos")
         *  "responde pra Ana: já tô indo"                       → (Ana, "já tô indo")
         */
        private val CMD2 = Regex(
            "^(?:jarvis[,!]?\\s+)?(?:eu\\s+)?(?:quero\\s+|pode\\s+)?(?:mandar|manda|mande|enviar|envia|envie)" +
                "\\s+(?:um\\s+|uma\\s+)?(.+?)\\s+(?:pro|pra|para o|para a|para|ao|à)\\s+(.+)$",
            RegexOption.IGNORE_CASE)

        private val CMD_SO = Regex(
            "^(?:jarvis[,!]?\\s+)?(?:eu\\s+)?(?:quero\\s+|queria\\s+)?(?:mandar|enviar|escrever)\\s+(?:uma\\s+)?" +
                "(?:mensagem|msg|zap|whats|whatsapp)(?:\\s+no\\s+(?:zap|whats|whatsapp))?$", RegexOption.IGNORE_CASE)

        private val SUFIXO = Regex("\\s+(?:no|pelo|via|por)\\s+(?:zap|zapzap|whats|whatsapp|wpp|whatsap)\\b", RegexOption.IGNORE_CASE)

        private fun limpar(c: String) = c.replace(SUFIXO, "").trim(' ', '.', ',', '!', '?', '"')

        fun entender(frase: String): Pair<String, String?>? =
            entender0(frase)?.let { limpar(it.first) to it.second }

        private fun entender0(frase: String): Pair<String, String?>? {
            val f = frase.trim().trimEnd('.', '!')
            if (CMD_SO.matches(f)) return "" to null          // "quero mandar uma mensagem" → pergunta pra quem
            val m = CMD.find(f)
            if (m == null) {
                // "manda um oi pro João"
                val m2 = CMD2.find(f) ?: return null
                val txt = m2.groupValues[1].trim()
                if (Regex("^(mensagem|msg|zap|whats|whatsapp)$", RegexOption.IGNORE_CASE).matches(txt)) return null
                return m2.groupValues[2].trim() to txt
            }
            val resto = m.groupValues[1].trim()
            val sep = Regex("\\s*[:\\-–]\\s+|\\s+(?:dizendo|falando|perguntando|pedindo|avisando|escrevendo|escrito|com a mensagem|com o texto|a mensagem|que)\\s+", RegexOption.IGNORE_CASE).find(resto)
            return if (sep != null) {
                val txt = resto.substring(sep.range.last + 1).trim()
                    .replace(Regex("^que\\s+", RegexOption.IGNORE_CASE), "")
                resto.substring(0, sep.range.first).trim() to txt.ifBlank { null }
            } else resto.trimEnd('?') to null
        }
    }
}
