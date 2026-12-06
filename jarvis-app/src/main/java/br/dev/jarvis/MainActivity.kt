package br.dev.jarvis

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.inputmethod.EditorInfo
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import java.util.Locale

class MainActivity : Activity() {

    private val bg = Color.parseColor("#0B1220")
    private val ciano = Color.parseColor("#27D3F5")

    private lateinit var lista: LinearLayout
    private lateinit var scroll: ScrollView
    private lateinit var input: EditText
    private lateinit var status: TextView
    private lateinit var btnEnviar: Button
    private lateinit var btnMic: Button
    private var tts: TextToSpeech? = null
    private var ttsOk = false
    private var ocupado = false
    private var limparNaProxima = false

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.statusBarColor = bg

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(bg)
        }

        // ---- topo ----
        val topo = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(16), dp(14), dp(8), dp(6))
        }
        val titulos = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
        titulos.addView(TextView(this).apply {
            text = "J.A.R.V.I.S."
            textSize = 22f
            letterSpacing = 0.15f
            setTypeface(Typeface.MONOSPACE, Typeface.BOLD)
            setTextColor(ciano)
        })
        status = TextView(this).apply {
            textSize = 12f
            setTextColor(Color.parseColor("#7C8BA8"))
            text = "toque em ⚙ pra conectar no PC"
        }
        titulos.addView(status)
        topo.addView(titulos, LinearLayout.LayoutParams(0, -2, 1f))
        topo.addView(iconBtn("🧹") { limparConversa() })
        topo.addView(iconBtn("⚙") { abrirConfig() })
        root.addView(topo)

        // ---- opções rápidas ----
        val opcoes = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            setPadding(dp(12), 0, dp(12), dp(4))
        }
        opcoes.addView(check("Ver tela do PC", Cfg.verTela(this)) { Cfg.setVerTela(this, it) })
        opcoes.addView(check("Falar respostas", Cfg.falar(this)) {
            Cfg.setFalar(this, it); if (!it) tts?.stop()
        })
        root.addView(opcoes)

        // ---- mensagens ----
        lista = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(8), dp(12), dp(8))
        }
        scroll = ScrollView(this).apply { addView(lista) }
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))

        // ---- barra de digitar ----
        val barra = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(8), dp(6), dp(8), dp(10))
        }
        btnMic = roundBtn("🎤") { ouvir() }
        barra.addView(btnMic)
        input = EditText(this).apply {
            hint = "Fale com o Jarvis..."
            setHintTextColor(Color.parseColor("#5B6987"))
            setTextColor(Color.WHITE)
            background = GradientDrawable().apply {
                cornerRadius = dp(22).toFloat(); setColor(Color.parseColor("#16213A"))
            }
            setPadding(dp(16), dp(10), dp(16), dp(10))
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES or
                InputType.TYPE_TEXT_FLAG_MULTI_LINE
            maxLines = 4
            imeOptions = EditorInfo.IME_ACTION_SEND
        }
        barra.addView(input, LinearLayout.LayoutParams(0, -2, 1f).apply {
            marginStart = dp(6); marginEnd = dp(6)
        })
        btnEnviar = roundBtn("➤") { enviar(input.text.toString()) }
        barra.addView(btnEnviar)
        root.addView(barra)

        setContentView(root)

        tts = TextToSpeech(this) { st ->
            ttsOk = st == TextToSpeech.SUCCESS
            if (ttsOk) tts?.language = Locale("pt", "BR")
        }

        bolha("Olá! Sou o Jarvis. Configure o endereço do PC no ⚙ e pode falar comigo pelo 🎤 ou digitando.", false)
        if (Cfg.pc(this).isBlank()) abrirConfig() else testarConexao()
    }

    // ---------------- ações ----------------

    private fun enviar(textoBruto: String) {
        val texto = textoBruto.trim()
        if (texto.isEmpty() || ocupado) return
        input.setText("")
        tts?.stop()
        bolha(texto, true)
        val pensando = bolha("pensando…", false)
        setOcupado(true)
        val limpar = limparNaProxima
        limparNaProxima = false

        Thread {
            val res = try {
                Brain.perguntar(this, texto, limpar)
            } catch (t: Throwable) {
                null.also { runOnUiThread { pensando.text = "⚠️ Não consegui falar com o Jarvis.\n${t.message}" } }
            }
            runOnUiThread {
                setOcupado(false)
                if (res != null) {
                    pensando.text = res.texto
                    status.text = if (res.origem == "PC") "🟢 conectado ao PC" else "🟡 PC fora — usando o Qwen do celular"
                    if (Cfg.falar(this) && ttsOk) tts?.speak(res.texto, TextToSpeech.QUEUE_FLUSH, null, "r")
                }
                rolarPraBaixo()
            }
        }.start()
    }

    private fun ouvir() {
        if (ocupado) return
        tts?.stop()
        val i = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, "pt-BR")
            putExtra(RecognizerIntent.EXTRA_PROMPT, "Fale com o Jarvis")
        }
        try {
            @Suppress("DEPRECATION")
            startActivityForResult(i, 42)
        } catch (_: Throwable) {
            Toast.makeText(this, "Reconhecimento de voz não disponível (instale o app Google)", Toast.LENGTH_LONG).show()
        }
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        @Suppress("DEPRECATION")
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == 42 && resultCode == RESULT_OK) {
            val fala = data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()
            if (!fala.isNullOrBlank()) enviar(fala)
        }
    }

    private fun limparConversa() {
        lista.removeAllViews()
        limparNaProxima = true
        bolha("Conversa nova. O que manda?", false)
    }

    private fun testarConexao() {
        status.text = "conectando…"
        Thread {
            val txt = try { "🟢 conectado ao PC (${Brain.ping(this)})" } catch (t: Throwable) {
                "🔴 PC offline (${t.message}) — vou usar o Qwen do celular"
            }
            runOnUiThread { status.text = txt }
        }.start()
    }

    private fun abrirConfig() {
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(8), dp(20), 0)
        }
        fun campo(rotulo: String, valor: String, dica: String): EditText {
            box.addView(TextView(this).apply { text = rotulo; setPadding(0, dp(10), 0, 0) })
            return EditText(this).apply { setText(valor); hint = dica; setSingleLine() }.also { box.addView(it) }
        }
        val pc = campo("Endereço do PC (aparece quando abre o Jarvis no PC)", Cfg.pc(this), "192.168.0.10:8765")
        val chave = campo("Chave do PC", Cfg.chave(this), "ex: a1b2c3d4")
        val pocket = campo("Reserva: endereço do PocketPal", Cfg.pocketUrl(this), "http://127.0.0.1:8080")
        val pocketChave = campo("Reserva: chave do PocketPal", Cfg.pocketChave(this), "opcional")

        AlertDialog.Builder(this)
            .setTitle("Conexão")
            .setView(ScrollView(this).apply { addView(box) })
            .setPositiveButton("Salvar") { _, _ ->
                Cfg.salvar(this, pc.text.toString().trim(), chave.text.toString().trim(),
                    pocket.text.toString().trim().ifEmpty { "http://127.0.0.1:8080" },
                    pocketChave.text.toString().trim())
                testarConexao()
            }
            .setNegativeButton("Cancelar", null)
            .show()
    }

    // ---------------- visual ----------------

    private fun bolha(texto: String, minha: Boolean): TextView {
        val tv = TextView(this).apply {
            text = texto
            textSize = 16f
            setTextColor(if (minha) Color.parseColor("#06131A") else Color.parseColor("#E6F1FF"))
            setPadding(dp(14), dp(10), dp(14), dp(10))
            setTextIsSelectable(true)
            background = GradientDrawable().apply {
                cornerRadius = dp(18).toFloat()
                setColor(if (minha) ciano else Color.parseColor("#16213A"))
                if (!minha) setStroke(dp(1), Color.parseColor("#1F4E66"))
            }
        }
        val lp = LinearLayout.LayoutParams(-2, -2).apply {
            topMargin = dp(6)
            gravity = if (minha) Gravity.END else Gravity.START
            if (minha) marginStart = dp(48) else marginEnd = dp(48)
        }
        lista.addView(tv, lp)
        rolarPraBaixo()
        return tv
    }

    private fun rolarPraBaixo() = scroll.post { scroll.fullScroll(View.FOCUS_DOWN) }

    private fun setOcupado(v: Boolean) {
        ocupado = v
        btnEnviar.alpha = if (v) 0.4f else 1f
        btnMic.alpha = if (v) 0.4f else 1f
    }

    private fun roundBtn(t: String, onClick: () -> Unit) = Button(this).apply {
        text = t
        textSize = 18f
        setTextColor(bg)
        background = GradientDrawable().apply { shape = GradientDrawable.OVAL; setColor(ciano) }
        layoutParams = LinearLayout.LayoutParams(dp(48), dp(48))
        setPadding(0, 0, 0, 0)
        setOnClickListener { onClick() }
    }

    private fun iconBtn(t: String, onClick: () -> Unit) = Button(this).apply {
        text = t
        textSize = 18f
        setBackgroundColor(Color.TRANSPARENT)
        setTextColor(ciano)
        layoutParams = LinearLayout.LayoutParams(dp(48), dp(48))
        setOnClickListener { onClick() }
    }

    private fun check(t: String, v: Boolean, on: (Boolean) -> Unit) = CheckBox(this).apply {
        text = t
        isChecked = v
        setTextColor(Color.parseColor("#AFC2E0"))
        textSize = 13f
        setOnCheckedChangeListener { _, b -> on(b) }
    }

    override fun onDestroy() {
        tts?.shutdown()
        super.onDestroy()
    }
}
