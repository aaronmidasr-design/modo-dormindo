package br.dev.dormindo

import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.os.Bundle
import android.provider.Settings
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

class MainActivity : Activity() {

    private lateinit var bigButton: Button
    private lateinit var status: TextView
    private lateinit var msgInput: EditText
    private lateinit var onlyInput: EditText
    private lateinit var urlInput: EditText
    private lateinit var keyInput: EditText
    private lateinit var promptInput: EditText
    private lateinit var aiStatus: TextView
    private lateinit var accessButton: Button

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(24), dp(40), dp(24), dp(24))
            setBackgroundColor(Color.parseColor("#0F1424"))
        }

        root.addView(TextView(this).apply {
            text = "🌙 Modo Dormindo"
            textSize = 26f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(Color.WHITE)
        })

        root.addView(TextView(this).apply {
            text = "Responde automático no WhatsApp enquanto você dorme. Modo simples: uma resposta fixa por contato. Modo IA: o Qwen responde cada mensagem."
            textSize = 14f
            setTextColor(Color.parseColor("#AAB3CC"))
            setPadding(0, dp(6), 0, dp(20))
        })

        accessButton = Button(this).apply {
            text = "1º passo: liberar acesso às notificações"
            setOnClickListener {
                startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
            }
        }
        root.addView(accessButton)

        root.addView(label("Mensagem automática (no modo IA, é usada se a IA falhar):"))
        msgInput = EditText(this).apply {
            setText(Prefs.message(this@MainActivity))
            setTextColor(Color.WHITE)
            setHintTextColor(Color.GRAY)
            hint = Prefs.DEFAULT_MSG
            minLines = 3
            gravity = Gravity.TOP
        }
        root.addView(msgInput)

        root.addView(label("Responder só para (separe por vírgula, vazio = todo mundo):"))
        onlyInput = EditText(this).apply {
            setText(Prefs.onlyContacts(this@MainActivity))
            setTextColor(Color.WHITE)
            setHintTextColor(Color.GRAY)
            hint = "Todo mundo"
            setSingleLine()
        }
        root.addView(onlyInput)

        root.addView(CheckBox(this).apply {
            text = "Responder grupos também"
            setTextColor(Color.WHITE)
            isChecked = Prefs.replyGroups(this@MainActivity)
            setOnCheckedChangeListener { _, v -> Prefs.setReplyGroups(this@MainActivity, v) }
        })

        // ---------- IA ----------
        root.addView(TextView(this).apply {
            text = "🤖 IA (Qwen no PocketPal)"
            textSize = 18f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(Color.WHITE)
            setPadding(0, dp(24), 0, dp(4))
        })
        root.addView(CheckBox(this).apply {
            text = "Responder com IA (responde cada mensagem)"
            setTextColor(Color.WHITE)
            isChecked = Prefs.aiMode(this@MainActivity)
            setOnCheckedChangeListener { _, v -> Prefs.setAiMode(this@MainActivity, v) }
        })
        root.addView(CheckBox(this).apply {
            text = "Pesquisar na internet quando for pergunta"
            setTextColor(Color.WHITE)
            isChecked = Prefs.webSearch(this@MainActivity)
            setOnCheckedChangeListener { _, v -> Prefs.setWebSearch(this@MainActivity, v) }
        })
        root.addView(label("Endereço do PocketPal:"))
        urlInput = field(Prefs.aiUrl(this), "http://127.0.0.1:8080")
        root.addView(urlInput)
        root.addView(label("Chave da API (a mesma do PocketPal):"))
        keyInput = field(Prefs.aiKey(this), "opcional")
        root.addView(keyInput)
        root.addView(label("Instruções pra IA:"))
        promptInput = field(Prefs.aiPrompt(this), Prefs.DEFAULT_PROMPT, multi = true)
        root.addView(promptInput)
        root.addView(Button(this).apply {
            text = "Testar conexão com a IA"
            setOnClickListener {
                saveMessage()
                aiStatus.text = "Testando..."
                Thread {
                    val r = try { "✅ " + Ai.test(this@MainActivity) } catch (t: Throwable) {
                        "❌ ${t.message ?: t.javaClass.simpleName}\nO PocketPal está aberto, com o modelo carregado e o servidor ligado?"
                    }
                    runOnUiThread { aiStatus.text = r }
                }.start()
            }
        })
        aiStatus = TextView(this).apply {
            textSize = 14f
            setTextColor(Color.parseColor("#AAB3CC"))
        }
        root.addView(aiStatus)

        bigButton = Button(this).apply {
            textSize = 22f
            setTextColor(Color.WHITE)
            setTypeface(typeface, Typeface.BOLD)
            setOnClickListener {
                saveMessage()
                Prefs.toggle(this@MainActivity)
                refresh()
            }
        }
        root.addView(bigButton, LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, dp(110)
        ).apply { topMargin = dp(24) })

        status = TextView(this).apply {
            textSize = 15f
            setTextColor(Color.parseColor("#AAB3CC"))
            gravity = Gravity.CENTER
            setPadding(0, dp(14), 0, dp(14))
        }
        root.addView(status)

        root.addView(TextView(this).apply {
            text = "Dica: puxe a barra de cima, toque no lápis ✏️ e arraste o botão \"Dormindo\" pras configurações rápidas. Aí dá pra ligar/desligar sem abrir o app."
            textSize = 13f
            setTextColor(Color.parseColor("#7C86A3"))
        })

        setContentView(ScrollView(this).apply {
            setBackgroundColor(Color.parseColor("#0F1424"))
            addView(root)
        })
    }

    private fun label(t: String) = TextView(this).apply {
        text = t
        textSize = 15f
        setTextColor(Color.WHITE)
        setPadding(0, dp(20), 0, dp(4))
    }

    private fun field(value: String, hintText: String, multi: Boolean = false) = EditText(this).apply {
        setText(value)
        setTextColor(Color.WHITE)
        setHintTextColor(Color.GRAY)
        hint = hintText
        if (multi) { minLines = 3; gravity = Gravity.TOP } else setSingleLine()
    }

    private fun saveMessage() {
        val m = msgInput.text.toString().trim()
        Prefs.setMessage(this, m.ifEmpty { Prefs.DEFAULT_MSG })
        Prefs.setOnlyContacts(this, onlyInput.text.toString().trim())
        Prefs.setAiUrl(this, urlInput.text.toString().trim().ifEmpty { "http://127.0.0.1:8080" })
        Prefs.setAiKey(this, keyInput.text.toString().trim())
        Prefs.setAiPrompt(this, promptInput.text.toString().trim().ifEmpty { Prefs.DEFAULT_PROMPT })
    }

    private fun refresh() {
        val on = Prefs.isOn(this)
        val bg = GradientDrawable().apply {
            cornerRadius = dp(20).toFloat()
            setColor(Color.parseColor(if (on) "#D64545" else "#2E9E5B"))
        }
        bigButton.background = bg
        bigButton.text = if (on) "DESATIVAR" else "ATIVAR"

        val access = Prefs.hasNotificationAccess(this)
        accessButton.visibility = if (access) View.GONE else View.VISIBLE

        status.text = when {
            !access -> "⚠️ Sem acesso às notificações: o app ainda não consegue responder."
            on -> "😴 Ativado — ${Prefs.repliedCount(this)} resposta(s) enviada(s)"
            else -> "Desativado"
        }
    }

    override fun onResume() {
        super.onResume()
        refresh()
    }

    override fun onPause() {
        super.onPause()
        saveMessage()
    }
}
