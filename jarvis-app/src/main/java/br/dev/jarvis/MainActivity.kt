package br.dev.jarvis

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.inputmethod.InputMethodManager
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import java.util.Calendar
import java.util.Locale

class MainActivity : Activity() {

    private lateinit var T: Tema
    private lateinit var lista: LinearLayout
    private lateinit var scroll: ScrollView
    private lateinit var input: EditText
    private lateinit var status: TextView
    private lateinit var btnEnviar: TextView
    private lateinit var btnMic: TextView
    private lateinit var chipVoz: TextView
    private lateinit var chipTela: TextView
    private lateinit var chipWeb: TextView
    private var inicial: View? = null
    private val mensagens = mutableListOf<Triple<String, String, String>>() // quem, texto, origem
    private var tts: TextToSpeech? = null
    private var ttsOk = false
    private var ocupado = false
    private var limparNaProxima = false
    private val ui = Handler(Looper.getMainLooper())
    private lateinit var envio: EnvioWhats

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private fun dpf(v: Int) = v * resources.displayMetrics.density

    private fun redondo(cor: Int, raio: Int, borda: Int? = null) = GradientDrawable().apply {
        cornerRadius = dpf(raio)
        setColor(cor)
        if (borda != null) setStroke(dp(1), borda)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val noturno = (resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) ==
            Configuration.UI_MODE_NIGHT_YES
        T = Tema(noturno)
        pintarBarras()

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(T.bg)
        }
        root.addView(topo())

        lista = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(4), dp(16), dp(16))
        }
        scroll = ScrollView(this).apply {
            isFillViewport = true
            addView(lista)
        }
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        root.addView(compositor())

        setContentView(root)
        envio = EnvioWhats(this, T.escuro)
        carregarLocal()
        redesenharTudo()

        tts = TextToSpeech(this) { st ->
            ttsOk = st == TextToSpeech.SUCCESS
            if (ttsOk) tts?.language = Locale("pt", "BR")
        }

        if (Cfg.pc(this).isBlank()) abrirConfig()
        receberPrint(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        receberPrint(intent)
    }

    // print da tela vindo do bloco "Jarvis: ver tela"
    private var printAnexado: String? = null

    private fun receberPrint(i: Intent?) {
        i ?: return
        i.getStringExtra("print_erro")?.let {
            respostaJarvis("Não consegui ver a tela: $it")
            i.removeExtra("print_erro")
        }
        val caminho = i.getStringExtra("print") ?: return
        i.removeExtra("print")
        val f = java.io.File(caminho)
        printAnexado = try { f.readText() } catch (_: Throwable) { null }
        f.delete()
        if (printAnexado != null) {
            respostaJarvis("📱 Peguei o print da tela. O que tu quer saber dele?")
            input.hint = "Pergunta sobre o print…"
            input.requestFocus()
        }
    }

    override fun onResume() {
        super.onResume()
        if (Cfg.pc(this).isNotBlank() && !ocupado) testarConexao()
    }

    // ---------------- conversa salva ----------------

    private fun carregarLocal() {
        mensagens.clear()
        try {
            val arr = org.json.JSONArray(Cfg.chat(this))
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                mensagens.add(Triple(o.optString("quem"), o.optString("texto"), o.optString("origem")))
            }
        } catch (_: Throwable) {}
    }

    private fun salvarLocal() {
        val arr = org.json.JSONArray()
        mensagens.takeLast(300).forEach { (q, t, o) ->
            arr.put(org.json.JSONObject().put("quem", q).put("texto", t).put("origem", o))
        }
        Cfg.setChat(this, arr.toString())
    }

    private fun redesenharTudo() {
        lista.removeAllViews()
        inicial = null
        if (mensagens.isEmpty()) {
            mostrarTelaInicial()
            return
        }
        for ((q, t, o) in mensagens) {
            if (q == "voce") minhaMensagem(t, o) else respostaJarvis(t)
        }
        rolarPraBaixo()
    }

    /** Puxa a conversa do PC (a mesma da janela do Jarvis). */
    private fun sincronizar() {
        Thread {
            val doPc = (try { Brain.conversa(this) } catch (_: Throwable) { null }) ?: return@Thread
            ui.post {
                if (ocupado) return@post
                if (doPc.isEmpty() && mensagens.any { it.third == "offline" }) return@post
                if (doPc != mensagens.toList()) {
                    mensagens.clear()
                    mensagens.addAll(doPc)
                    salvarLocal()
                    redesenharTudo()
                }
            }
        }.start()
    }

    @Suppress("DEPRECATION")
    private fun pintarBarras() {
        window.statusBarColor = T.bg
        window.navigationBarColor = T.bg
        if (!T.escuro && Build.VERSION.SDK_INT >= 23) {
            var f = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
            if (Build.VERSION.SDK_INT >= 26) f = f or View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
            window.decorView.systemUiVisibility = f
        }
    }

    // ---------------- montagem ----------------

    private fun topo(): View {
        val barra = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(16), dp(12), dp(8), dp(8))
        }
        barra.addView(ImageView(this).apply { setImageResource(R.drawable.ic_jarvis) },
            LinearLayout.LayoutParams(dp(28), dp(28)))
        val nomes = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(10), 0, 0, 0)
        }
        nomes.addView(TextView(this).apply {
            text = "Jarvis"
            textSize = 18f
            setTypeface(Typeface.DEFAULT, Typeface.BOLD)
            setTextColor(T.texto)
        })
        status = TextView(this).apply {
            textSize = 12f
            setTextColor(T.fraco)
            text = "● conectando…"
            setOnClickListener { explicarConexao() }
        }
        nomes.addView(status)
        barra.addView(nomes, LinearLayout.LayoutParams(0, -2, 1f))
        barra.addView(botaoTopo("💬") { startActivity(Intent(this, WhatsAppActivity::class.java)) })
        barra.addView(botaoTopo("📁") { startActivity(Intent(this, ProjetosActivity::class.java)) })
        barra.addView(botaoTopo("☰") { mostrarConversas() })
        barra.addView(botaoTopo("＋") { limparConversa() })
        barra.addView(botaoTopo("⋯") { abrirConfig() })
        return barra
    }

    private fun botaoTopo(t: String, acao: () -> Unit) = TextView(this).apply {
        text = t
        textSize = if (t == "📁" || t == "💬") 17f else 20f
        gravity = Gravity.CENTER
        setTextColor(T.texto)
        layoutParams = LinearLayout.LayoutParams(dp(40), dp(44))
        background = redondo(Color.TRANSPARENT, 22)
        setOnClickListener { acao() }
    }

    private fun compositor(): View {
        val base = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(4), dp(12), dp(8))
        }
        val caixa = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = redondo(T.painel, 24, T.borda)
            setPadding(dp(14), dp(8), dp(10), dp(10))
            elevation = dpf(1)
        }
        input = EditText(this).apply {
            hint = "Fale com o Jarvis…"
            setHintTextColor(T.fraco)
            setTextColor(T.texto)
            textSize = 16f
            background = null
            setPadding(dp(4), dp(8), dp(4), dp(8))
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES or
                InputType.TYPE_TEXT_FLAG_MULTI_LINE
            maxLines = 6
        }
        caixa.addView(input)

        val linha = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        val chips = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        chipVoz = chip { Cfg.setFalar(this, !Cfg.falar(this)); if (!Cfg.falar(this)) tts?.stop(); pintarChips() }
        chipTela = chip { Cfg.setVerTela(this, !Cfg.verTela(this)); pintarChips() }
        chipWeb = chip { Cfg.setPesquisar(this, !Cfg.pesquisar(this)); pintarChips() }
        chip18 = chip {
            val novo = !Cfg.mais18(this)
            Cfg.setMais18(this, novo); pintarChips()
            Thread { try { Brain.ajustes(this, org.json.JSONObject().put("mais18", novo)) } catch (_: Throwable) {} }.start()
        }
        chips.addView(chipVoz); chips.addView(chipTela); chips.addView(chipWeb); chips.addView(chip18)
        val rolagemChips = android.widget.HorizontalScrollView(this).apply {
            isHorizontalScrollBarEnabled = false
            addView(chips)
        }
        linha.addView(rolagemChips, LinearLayout.LayoutParams(0, -2, 1f))

        btnMic = TextView(this).apply {
            text = "🎤"
            textSize = 17f
            gravity = Gravity.CENTER
            background = redondo(Color.TRANSPARENT, 20)
            setOnClickListener { ouvir() }
        }
        linha.addView(btnMic, LinearLayout.LayoutParams(dp(40), dp(40)).apply { marginEnd = dp(4) })
        btnEnviar = TextView(this).apply {
            text = "↑"
            textSize = 19f
            setTypeface(Typeface.DEFAULT, Typeface.BOLD)
            gravity = Gravity.CENTER
            setTextColor(T.botaoTxt)
            background = redondo(T.botao, 20)
            setOnClickListener { enviar(input.text.toString()) }
        }
        linha.addView(btnEnviar, LinearLayout.LayoutParams(dp(40), dp(40)))
        caixa.addView(linha)
        pintarChips()

        base.addView(caixa)
        base.addView(TextView(this).apply {
            text = "O Jarvis pode errar. Confira informações importantes."
            textSize = 11f
            setTextColor(T.fraco)
            gravity = Gravity.CENTER
            setPadding(0, dp(6), 0, 0)
        })
        return base
    }

    private fun chip(acao: () -> Unit) = TextView(this).apply {
        textSize = 12f
        setPadding(dp(10), dp(5), dp(10), dp(5))
        layoutParams = LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(6) }
        setOnClickListener { acao() }
    }

    private lateinit var chip18: TextView

    private fun pintarChips() {
        fun p(v: TextView, texto: String, on: Boolean) {
            v.text = texto
            v.setTextColor(if (on) T.texto else T.fraco)
            v.background = redondo(if (on) T.chipOn else T.painel, 14, T.borda)
        }
        p(chipVoz, if (Cfg.falar(this)) "🔊 Voz" else "🔇 Voz", Cfg.falar(this))
        p(chipTela, "👁 Tela do PC", Cfg.verTela(this))
        p(chipWeb, "🌐 Pesquisa", Cfg.pesquisar(this))
        p(chip18, if (Cfg.mais18(this)) "🔞 18+ ligado" else "🔞 18+", Cfg.mais18(this))
    }

    private fun mostrarTelaInicial() {
        val h = Calendar.getInstance().get(Calendar.HOUR_OF_DAY)
        val saud = when (h) { in 5..11 -> "Bom dia"; in 12..17 -> "Boa tarde"; else -> "Boa noite" }
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
        }
        box.addView(ImageView(this).apply { setImageResource(R.drawable.ic_jarvis) },
            LinearLayout.LayoutParams(dp(64), dp(64)))
        box.addView(TextView(this).apply {
            text = "$saud, ${Cfg.nome(this@MainActivity)}"
            textSize = 26f
            typeface = Typeface.SERIF
            setTextColor(T.texto)
            gravity = Gravity.CENTER
            setPadding(0, dp(16), 0, dp(6))
        })
        box.addView(TextView(this).apply {
            text = "Pergunte qualquer coisa, peça pra pesquisar\nou pra olhar a tela do PC."
            textSize = 14f
            setTextColor(T.fraco)
            gravity = Gravity.CENTER
        })
        val wrap = FrameLayout(this)
        wrap.addView(box, FrameLayout.LayoutParams(-1, -2, Gravity.CENTER))
        lista.addView(wrap, LinearLayout.LayoutParams(-1, -1).apply { topMargin = dp(100) })
        inicial = wrap
    }

    // ---------------- mensagens ----------------

    private fun sairDaTelaInicial() {
        inicial?.let { lista.removeView(it) }
        inicial = null
    }

    private fun minhaMensagem(texto: String, origem: String = "celular") {
        sairDaTelaInicial()
        val rotulo = when (origem) {
            "pc" -> "💻 no PC"; "voz" -> "🎤 por voz no PC"; "offline" -> "sem PC (Qwen do celular)"; else -> null
        }
        if (rotulo != null) {
            lista.addView(TextView(this).apply {
                text = rotulo; textSize = 11f; setTextColor(T.fraco)
            }, LinearLayout.LayoutParams(-2, -2).apply { gravity = Gravity.END; topMargin = dp(14) })
        }
        val tv = TextView(this).apply {
            text = texto
            textSize = 16f
            setTextColor(T.texto)
            setTextIsSelectable(true)
            background = redondo(T.bolha, 20)
            setPadding(dp(16), dp(10), dp(16), dp(10))
            maxWidth = (resources.displayMetrics.widthPixels * 0.78).toInt()
        }
        lista.addView(tv, LinearLayout.LayoutParams(-2, -2).apply {
            gravity = Gravity.END
            topMargin = dp(16)
        })
        rolarPraBaixo()
    }

    private fun respostaJarvis(texto: String, fraco: Boolean = false): TextView {
        sairDaTelaInicial()
        val linha = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        linha.addView(ImageView(this).apply { setImageResource(R.drawable.ic_jarvis) },
            LinearLayout.LayoutParams(dp(24), dp(24)).apply { topMargin = dp(2) })
        val tv = TextView(this).apply {
            text = texto
            textSize = 16f
            setLineSpacing(0f, 1.15f)
            setTextColor(if (fraco) T.fraco else T.texto)
            setTextIsSelectable(true)
            setPadding(dp(12), 0, 0, 0)
        }
        linha.addView(tv, LinearLayout.LayoutParams(0, -2, 1f))
        lista.addView(linha, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(18) })
        rolarPraBaixo()
        return tv
    }

    private fun rolarPraBaixo() = scroll.post { scroll.fullScroll(View.FOCUS_DOWN) }

    // ---------------- ações ----------------

    private fun enviar(textoBruto: String) {
        val texto = textoBruto.trim()
        if (texto.isEmpty() || ocupado) return
        input.setText("")
        (getSystemService(INPUT_METHOD_SERVICE) as InputMethodManager).hideSoftInputFromWindow(input.windowToken, 0)
        tts?.stop()
        minhaMensagem(texto)

        // "Jarvis, manda mensagem pro Fulano ..." → fluxo de mandar WhatsApp
        EnvioWhats.entender(texto)?.let { (quem, msg) ->
            val r = when {
                quem.isBlank() -> "Beleza. Pra quem?"
                msg == null -> "Beleza, o que você quer mandar pro $quem?"
                else -> "Confere o texto pro $quem antes de eu mandar."
            }
            respostaJarvis(r)
            envio.iniciar(quem.ifBlank { null }, msg)
            return
        }

        val resp = respostaJarvis("pensando", fraco = true)
        val anim = animarPontos(resp, "pensando")
        setOcupado(true)
        val limpar = limparNaProxima
        limparNaProxima = false
        val imagem = printAnexado
        printAnexado = null
        if (imagem != null) input.hint = "Fale com o Jarvis…"

        Thread {
            val res = try {
                Brain.perguntar(this, texto, limpar, imagem) { aviso ->
                    ui.post { anim.base = aviso.trimEnd('…') }
                }
            } catch (t: Throwable) {
                ui.post {
                    anim.parar()
                    resp.text = "Não consegui falar com o Jarvis.\n${t.message}"
                    resp.setTextColor(T.erro)
                }
                null
            }
            ui.post {
                setOcupado(false)
                if (res != null) {
                    anim.parar()
                    resp.text = res.texto
                    resp.setTextColor(T.texto)
                    statusConectado(res.origem == "PC")
                    val org = if (res.origem == "PC") "celular" else "offline"
                    mensagens.add(Triple("voce", texto, org))
                    mensagens.add(Triple("jarvis", res.texto, org))
                    salvarLocal()
                    if (Cfg.falar(this) && ttsOk) tts?.speak(res.texto, TextToSpeech.QUEUE_FLUSH, null, "r")
                }
                rolarPraBaixo()
            }
        }.start()
    }

    /** "pensando." → "pensando.." → "pensando..." */
    private inner class Pontos(val tv: TextView, var base: String) : Runnable {
        private var n = 0
        private var ativo = true
        override fun run() {
            if (!ativo) return
            n = (n + 1) % 4
            tv.text = base + ".".repeat(n)
            ui.postDelayed(this, 400)
        }
        fun parar() { ativo = false; ui.removeCallbacks(this) }
    }

    private fun animarPontos(tv: TextView, base: String) = Pontos(tv, base).also { ui.post(it) }

    private fun statusConectado(pc: Boolean) {
        if (pc) {
            status.text = "● conectado ao PC"
            status.setTextColor(T.ok)
        } else {
            status.text = "● PC fora — toque pra ver o motivo"
            status.setTextColor(T.alerta)
        }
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
        if (envio.resultado(requestCode, resultCode, data)) return
        if (requestCode == 42 && resultCode == RESULT_OK) {
            val fala = data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()
            if (!fala.isNullOrBlank()) enviar(fala)
        }
    }

    /** Lista de conversas (igual à barra lateral do PC). */
    private fun mostrarConversas() {
        if (ocupado) return
        Thread {
            val lista = try { Brain.conversas(this) } catch (t: Throwable) { null }
            ui.post {
                if (lista == null) {
                    Toast.makeText(this, "Precisa do PC conectado pra ver as conversas", Toast.LENGTH_LONG).show()
                    return@post
                }
                val nomes = (listOf("＋  Nova conversa") + lista.map { it.second }).toTypedArray()
                val atual = Cfg.conversaAtual(this)
                AlertDialog.Builder(this, if (T.escuro) android.R.style.Theme_DeviceDefault_Dialog_Alert
                                          else android.R.style.Theme_DeviceDefault_Light_Dialog_Alert)
                    .setTitle("Conversas")
                    .setItems(nomes) { _, i ->
                        if (i == 0) limparConversa()
                        else abrirConversa(lista[i - 1].first)
                    }
                    .setNegativeButton("Fechar", null)
                    .show()
                    .also { d ->
                        lista.indexOfFirst { it.first == atual }.takeIf { it >= 0 }?.let { idx ->
                            d.listView?.setItemChecked(idx + 1, true)
                        }
                        d.listView?.setOnItemLongClickListener { _, _, pos, _ ->
                            if (pos == 0) return@setOnItemLongClickListener false
                            d.dismiss()
                            opcoesConversa(lista[pos - 1].first, lista[pos - 1].second)
                            true
                        }
                    }
            }
        }.start()
    }

    private fun opcoesConversa(id: String, titulo: String) {
        AlertDialog.Builder(this, if (T.escuro) android.R.style.Theme_DeviceDefault_Dialog_Alert
                                  else android.R.style.Theme_DeviceDefault_Light_Dialog_Alert)
            .setTitle(titulo)
            .setItems(arrayOf("Renomear", "Apagar")) { _, i ->
                if (i == 0) {
                    val campo = EditText(this).apply { setText(titulo) }
                    AlertDialog.Builder(this).setTitle("Renomear").setView(campo)
                        .setPositiveButton("Salvar") { _, _ ->
                            Thread {
                                try {
                                    Brain.acaoConversa(this, org.json.JSONObject().put("acao", "renomear")
                                        .put("id", id).put("titulo", campo.text.toString()))
                                } catch (_: Throwable) {}
                            }.start()
                        }.setNegativeButton("Cancelar", null).show()
                } else {
                    AlertDialog.Builder(this).setTitle("Apagar “$titulo”?")
                        .setPositiveButton("Apagar") { _, _ ->
                            Thread {
                                try {
                                    Brain.acaoConversa(this, org.json.JSONObject().put("acao", "apagar").put("id", id))
                                } catch (_: Throwable) {}
                                if (Cfg.conversaAtual(this) == id) {
                                    Cfg.setConversaAtual(this, "geral")
                                    ui.post { mensagens.clear(); salvarLocal(); redesenharTudo(); sincronizar() }
                                }
                            }.start()
                        }.setNegativeButton("Cancelar", null).show()
                }
            }.show()
    }

    private fun abrirConversa(id: String) {
        tts?.stop()
        Cfg.setConversaAtual(this, id)
        mensagens.clear()
        salvarLocal()
        Brain.limparLocal()
        redesenharTudo()
        sincronizar()
    }

    private fun limparConversa() {
        if (ocupado) return
        tts?.stop()
        mensagens.clear()
        salvarLocal()
        Brain.limparLocal()
        redesenharTudo()
        Thread {
            try { Brain.novaNoPc(this) } catch (_: Throwable) { ui.post { limparNaProxima = true } }
        }.start()
    }

    private var motivoPcFora = ""

    private fun testarConexao() {
        status.text = "● conectando…"
        status.setTextColor(T.fraco)
        Thread {
            val ok = try { Brain.ping(this); true } catch (t: Throwable) {
                motivoPcFora = t.message ?: t.javaClass.simpleName; false }
            ui.post { statusConectado(ok); pintarChips() }
            if (ok) sincronizar()
        }.start()
    }

    /** Toque no status "PC fora" → explica o motivo e o que fazer. */
    private fun explicarConexao() {
        val endereco = Cfg.pc(this).ifBlank { "(não configurado)" }
        val dicas = when {
            Cfg.pc(this).isBlank() -> "Coloque o endereço e a chave que aparecem na barra lateral do Jarvis no PC (⋯ › Configurações)."
            motivoPcFora.contains("chave", true) -> "A chave está diferente da que aparece no PC. Confira no ⋯."
            motivoPcFora.contains("timed out", true) || motivoPcFora.contains("timeout", true) ||
                motivoPcFora.contains("failed to connect", true) || motivoPcFora.contains("unreachable", true) ->
                "• O Jarvis está aberto no PC?\n• Celular e PC no mesmo Wi-Fi (sem VPN no celular)?\n" +
                    "• O endereço mudou? Confira na barra lateral do Jarvis no PC.\n" +
                    "• Firewall do Windows: libere o Python (python e pythonw) em “Redes privadas”."
            else -> "Confira se o Jarvis está aberto no PC e se o endereço e a chave batem."
        }
        AlertDialog.Builder(this, if (T.escuro) android.R.style.Theme_DeviceDefault_Dialog_Alert
                                  else android.R.style.Theme_DeviceDefault_Light_Dialog_Alert)
            .setTitle("Conexão com o PC")
            .setMessage("Endereço: $endereco\n\nErro: ${motivoPcFora.ifBlank { "—" }}\n\n$dicas")
            .setPositiveButton("Tentar de novo") { _, _ -> testarConexao() }
            .setNeutralButton("Configurações") { _, _ -> abrirConfig() }
            .setNegativeButton("Fechar", null)
            .show()
    }

    private fun abrirConfig() {
        val box = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(22), dp(8), dp(22), 0)
        }
        fun campo(rotulo: String, valor: String, dica: String): EditText {
            box.addView(TextView(this).apply {
                text = rotulo; textSize = 13f; setPadding(0, dp(12), 0, 0)
            })
            return EditText(this).apply {
                setText(valor); hint = dica; setSingleLine()
                if (rotulo.contains("chave", true) || rotulo.contains("Endereço")) {
                    // sem maiúscula automática nem corretor (senão a chave muda sozinha)
                    inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD or
                        InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
                }
            }.also { box.addView(it) }
        }
        val nome = campo("Como o Jarvis te chama", Cfg.nome(this), "Aaron")
        val pc = campo("Endereço do PC (aparece na janela do Jarvis)", Cfg.pc(this), "192.168.0.10:8765")
        val chave = campo("Chave do PC", Cfg.chave(this), "ex: a1b2c3d4")
        val pocket = campo("Reserva: endereço do PocketPal", Cfg.pocketUrl(this), "http://127.0.0.1:8080")
        val pocketChave = campo("Reserva: chave do PocketPal", Cfg.pocketChave(this), "opcional")

        AlertDialog.Builder(this, if (T.escuro) android.R.style.Theme_DeviceDefault_Dialog_Alert
                                  else android.R.style.Theme_DeviceDefault_Light_Dialog_Alert)
            .setTitle("Configurações")
            .setView(ScrollView(this).apply { addView(box) })
            .setPositiveButton("Salvar") { _, _ ->
                Cfg.salvar(this, pc.text.toString().trim(), chave.text.toString().trim(),
                    pocket.text.toString().trim().ifEmpty { "http://127.0.0.1:8080" },
                    pocketChave.text.toString().trim(),
                    nome.text.toString().trim().ifEmpty { "Aaron" })
                testarConexao()
                if (mensagens.isEmpty()) redesenharTudo()
            }
            .setNegativeButton("Cancelar", null)
            .setNeutralButton(if (TelaService.ligado()) "📱 Ver tela: ligado" else "📱 Ativar ver tela") { _, _ ->
                android.widget.Toast.makeText(this,
                    "Toque em “Jarvis vê a tela” e ative. Se estiver cinza: Config. do app Jarvis › ⋮ › Permitir configurações restritas.",
                    android.widget.Toast.LENGTH_LONG).show()
                startActivity(Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS))
            }
            .show()
    }

    private fun setOcupado(v: Boolean) {
        ocupado = v
        btnEnviar.alpha = if (v) 0.35f else 1f
        btnMic.alpha = if (v) 0.35f else 1f
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        envio.permissao(requestCode, grantResults.isNotEmpty() &&
            grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED)
    }

    override fun onDestroy() {
        envio.fechar()
        tts?.shutdown()
        super.onDestroy()
    }
}
