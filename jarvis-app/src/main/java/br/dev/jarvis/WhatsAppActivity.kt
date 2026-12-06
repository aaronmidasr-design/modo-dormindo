package br.dev.jarvis

import android.Manifest
import android.app.Activity
import android.content.ComponentName
import android.content.Intent
import android.content.res.ColorStateList
import android.content.res.Configuration
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.Gravity
import android.view.View
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Switch
import android.widget.TextView
import android.widget.Toast
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/** Mensagens do WhatsApp que o Jarvis leu + configurações do leitor + responder por voz. */
class WhatsAppActivity : Activity() {

    private lateinit var T: Tema
    private lateinit var lista: LinearLayout
    private lateinit var envio: EnvioWhats
    private val atualizar: () -> Unit = { runOnUiThread { desenharLista() } }

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private fun redondo(cor: Int, raio: Int, borda: Int? = null) = GradientDrawable().apply {
        cornerRadius = dp(raio).toFloat(); setColor(cor); if (borda != null) setStroke(dp(1), borda)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        T = Tema((resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES)
        @Suppress("DEPRECATION")
        run {
            window.statusBarColor = T.bg; window.navigationBarColor = T.bg
            if (!T.escuro && Build.VERSION.SDK_INT >= 23) window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
        }
        envio = EnvioWhats(this, T.escuro)
        WhatsAppService.criarCanais(this)
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) !=
            android.content.pm.PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), 70)
        }

        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(T.bg) }
        val topo = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL; setPadding(dp(8), dp(10), dp(12), dp(6))
        }
        topo.addView(TextView(this).apply {
            text = "←"; textSize = 22f; setTextColor(T.texto); gravity = Gravity.CENTER; setOnClickListener { finish() }
        }, LinearLayout.LayoutParams(dp(44), dp(44)))
        topo.addView(TextView(this).apply {
            text = "WhatsApp"; textSize = 18f; setTypeface(Typeface.DEFAULT, Typeface.BOLD); setTextColor(T.texto)
        }, LinearLayout.LayoutParams(0, -2, 1f))
        topo.addView(TextView(this).apply {
            text = "✉ Nova mensagem"; textSize = 13f; setTextColor(T.botaoTxt)
            background = redondo(T.botao, 18); setPadding(dp(14), dp(8), dp(14), dp(8))
            setOnClickListener { envio.iniciar(null, null) }
        })
        root.addView(topo)

        lista = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(16), 0, dp(16), dp(40)) }
        root.addView(ScrollView(this).apply { addView(lista) }, LinearLayout.LayoutParams(-1, 0, 1f))
        setContentView(root)

        intent?.getStringExtra("contato")?.let { c ->
            if (intent.getBooleanExtra("voz", false)) envio.iniciar(c, null)
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        intent.getStringExtra("contato")?.let { c -> if (intent.getBooleanExtra("voz", false)) envio.iniciar(c, null) }
    }

    override fun onResume() {
        super.onResume()
        WhatsStore.ouvintes.add(atualizar)
        desenharLista()
    }

    override fun onPause() {
        WhatsStore.ouvintes.remove(atualizar)
        super.onPause()
    }

    override fun onDestroy() {
        envio.fechar()
        super.onDestroy()
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        @Suppress("DEPRECATION")
        super.onActivityResult(requestCode, resultCode, data)
        envio.resultado(requestCode, resultCode, data)
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        envio.permissao(requestCode, grantResults.isNotEmpty() && grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED)
        if (requestCode == 71) desenharLista()
    }

    private fun temAcesso(): Boolean {
        val s = Settings.Secure.getString(contentResolver, "enabled_notification_listeners") ?: return false
        return s.split(":").any { ComponentName.unflattenFromString(it)?.packageName == packageName }
    }

    // ---------------- tela ----------------

    private fun desenharLista() {
        lista.removeAllViews()

        if (!temAcesso()) {
            val c = cartao(T.erro)
            c.addView(txt("Falta uma permissão", T.texto, 16f, true))
            c.addView(txt("Pra ler as mensagens, o Jarvis precisa do acesso às notificações. Se aparecer " +
                "“configuração restrita”: Configurações › Apps › Jarvis › ⋮ › Permitir configurações restritas, e tente de novo.",
                T.fraco, 14f).apply { setPadding(0, dp(4), 0, dp(10)) })
            c.addView(botao("Liberar acesso às notificações", true) {
                startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)) })
        }

        // ---- configurações
        val cfg = cartao()
        cfg.addView(chave("Ler mensagens do WhatsApp", WhatsStore.ativo(this)) { WhatsStore.setAtivo(this, it) })
        cfg.addView(txt("Me avisar a partir de", T.fraco, 12f).apply { setPadding(0, dp(10), 0, dp(6)) })
        val niveis = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        for ((rot, v) in listOf("🔴 Urgente" to "urgente", "🟡 Importante" to "importante", "⚪ Todas" to "normal")) {
            val sel = WhatsStore.avisarDesde(this) == v
            niveis.addView(TextView(this).apply {
                text = rot; textSize = 13f; setTextColor(if (sel) T.botaoTxt else T.texto)
                background = redondo(if (sel) T.botao else T.painel, 16, if (sel) null else T.borda)
                setPadding(dp(12), dp(7), dp(12), dp(7))
                setOnClickListener { WhatsStore.setAvisarDesde(this@WhatsAppActivity, v); desenharLista() }
            }, LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(6) })
        }
        cfg.addView(niveis)
        cfg.addView(chave("Ler as urgentes em voz alta no PC", WhatsStore.falarUrgentes(this)) { WhatsStore.setFalarUrgentes(this, it) })
        cfg.addView(chave("Avisar também na janela do PC", WhatsStore.avisarNoPc(this)) { WhatsStore.setAvisarNoPc(this, it) })

        cfg.addView(txt("Contatos que ele SEMPRE lê em voz alta (no PC)", T.fraco, 12f).apply { setPadding(0, dp(12), 0, dp(2)) })
        cfg.addView(txt("Nome como está salvo no WhatsApp ou número. Separe por vírgula.", T.fraco, 11f))
        val campo = EditText(this).apply {
            setText(WhatsStore.sempreLer(this@WhatsAppActivity)); hint = "ex.: Passa Fome, Mãe, 51999998888"
            setTextColor(T.texto); setHintTextColor(T.fraco); textSize = 15f
        }
        cfg.addView(campo)
        cfg.addView(botao("Salvar contatos", false) {
            WhatsStore.setSempreLer(this, campo.text.toString().trim())
            Toast.makeText(this, "Salvo ✓", Toast.LENGTH_SHORT).show()
        })
        cfg.addView(txt("🔊 A leitura em voz alta é sempre no PC. Com o PC desligado, o celular não lê nada (só notifica).",
            T.fraco, 12f).apply { setPadding(0, dp(10), 0, 0) })
        cfg.addView(txt("🚫 Grupos são sempre ignorados: ele não lê nem responde.", T.fraco, 12f).apply { setPadding(0, dp(6), 0, 0) })
        if (Build.VERSION.SDK_INT >= 23 &&
            checkSelfPermission(Manifest.permission.READ_CONTACTS) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            cfg.addView(txt("Pra mandar mensagem pelo PC pra quem não te escreveu agora, o Jarvis precisa ver seus contatos.",
                T.fraco, 12f).apply { setPadding(0, dp(12), 0, dp(6)) })
            cfg.addView(botao("Permitir contatos", true) {
                requestPermissions(arrayOf(Manifest.permission.READ_CONTACTS), 71) })
        }

        // ---- mensagens
        val msgs = WhatsStore.mensagens(this)
        val cab = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        cab.addView(txt("MENSAGENS RECEBIDAS", T.fraco, 12f), LinearLayout.LayoutParams(0, -2, 1f))
        if (msgs.isNotEmpty()) cab.addView(txt("limpar", T.fraco, 12f).apply {
            setPadding(dp(8), dp(6), 0, dp(6)); setOnClickListener { WhatsStore.limpar(this@WhatsAppActivity) } })
        lista.addView(cab, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(20) })
        if (msgs.isEmpty()) lista.addView(txt("Nenhuma ainda. Quando chegar mensagem no WhatsApp ela aparece aqui.", T.fraco, 14f)
            .apply { setPadding(0, dp(10), 0, 0) })

        val fmt = SimpleDateFormat("dd/MM HH:mm", Locale("pt", "BR"))
        for (m in msgs.take(80)) {
            val cor = when (m.nivel) { "urgente" -> T.gravando; "importante" -> T.alerta; "baixo" -> T.borda; else -> T.fraco }
            val c = cartao(if (m.nivel == "urgente") T.gravando else null)
            val l1 = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
            l1.addView(txt("●", cor, 14f).apply { setPadding(0, 0, dp(8), 0) })
            l1.addView(txt(m.contato, T.texto, 15f, true), LinearLayout.LayoutParams(0, -2, 1f))
            l1.addView(txt("${m.nivel}  ·  ${fmt.format(Date(m.hora))}", T.fraco, 11f))
            c.addView(l1)
            if (m.resumo.isNotBlank()) c.addView(txt(m.resumo, T.fraco, 13f).apply { setPadding(0, dp(4), 0, 0) })
            c.addView(txt("“${m.texto}”", T.texto, 15f).apply { setPadding(0, dp(4), 0, dp(8)) })
            val bts = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
            bts.addView(botao("🎤 Responder", true) { envio.iniciar(m.contato, null) },
                LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(8) })
            bts.addView(botao("✎ Digitar", false) { envio.confirmar(m.contato, "") })
            c.addView(bts)
        }
    }

    // ---------------- pedaços ----------------

    private fun cartao(borda: Int? = null): LinearLayout {
        val c = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = redondo(T.painel, 16, borda ?: T.borda)
            setPadding(dp(16), dp(12), dp(16), dp(14))
        }
        lista.addView(c, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(10) })
        return c
    }

    private fun txt(t: String, cor: Int, tam: Float, negrito: Boolean = false) = TextView(this).apply {
        text = t; setTextColor(cor); textSize = tam
        if (negrito) setTypeface(Typeface.DEFAULT, Typeface.BOLD)
    }

    private fun botao(t: String, cheio: Boolean, acao: () -> Unit) = TextView(this).apply {
        text = t; textSize = 14f
        setTextColor(if (cheio) T.botaoTxt else T.texto)
        background = redondo(if (cheio) T.botao else T.painel, 18, if (cheio) null else T.borda)
        setPadding(dp(14), dp(8), dp(14), dp(8))
        setOnClickListener { acao() }
    }

    @Suppress("DEPRECATION")
    private fun chave(t: String, v: Boolean, mudou: (Boolean) -> Unit) = Switch(this).apply {
        text = t; textSize = 15f; setTextColor(T.texto); isChecked = v
        thumbTintList = ColorStateList(arrayOf(intArrayOf(android.R.attr.state_checked), intArrayOf()), intArrayOf(T.ok, T.fraco))
        trackTintList = ColorStateList(arrayOf(intArrayOf(android.R.attr.state_checked), intArrayOf()), intArrayOf(T.ok, T.borda))
        setPadding(0, dp(6), 0, dp(6))
        setOnCheckedChangeListener { _, b -> mudou(b) }
    }
}
