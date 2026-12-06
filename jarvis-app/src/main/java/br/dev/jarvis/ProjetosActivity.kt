package br.dev.jarvis

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.content.res.Configuration
import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.HorizontalScrollView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import org.json.JSONArray
import org.json.JSONObject

/**
 * Aba Projetos (os dados ficam no PC):
 * lista de projetos → página do projeto (logo, informações, resumo) →
 * botões das partes → conteúdo da parte (status, progresso, resumo, imagens, textos, notícias, links).
 */
class ProjetosActivity : Activity() {

    private lateinit var T: Tema
    private lateinit var corpo: LinearLayout
    private lateinit var scroll: ScrollView
    private lateinit var tituloTopo: TextView
    private val ui = Handler(Looper.getMainLooper())

    private var projetos = JSONArray()
    private var statusValidos = listOf("Ideia", "Planejando", "Em andamento", "Pausado", "Concluído")
    private var projetoAberto: String? = null
    private var parteAberta: String? = null
    private var pendenteImagem: Pair<String, String>? = null   // (projeto, parte) esperando a foto

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    private fun redondo(cor: Int, raio: Int, borda: Int? = null) = GradientDrawable().apply {
        cornerRadius = dp(raio).toFloat(); setColor(cor); if (borda != null) setStroke(dp(1), borda)
    }
    private fun dialogTema() = if (T.escuro) android.R.style.Theme_DeviceDefault_Dialog_Alert
                               else android.R.style.Theme_DeviceDefault_Light_Dialog_Alert

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        T = Tema((resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK) ==
            Configuration.UI_MODE_NIGHT_YES)
        @Suppress("DEPRECATION")
        run {
            window.statusBarColor = T.bg
            window.navigationBarColor = T.bg
            if (!T.escuro && Build.VERSION.SDK_INT >= 23) {
                var f = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR
                if (Build.VERSION.SDK_INT >= 26) f = f or View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR
                window.decorView.systemUiVisibility = f
            }
        }
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(T.bg) }
        val topo = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(8), dp(10), dp(12), dp(6))
        }
        topo.addView(TextView(this).apply {
            text = "←"; textSize = 22f; setTextColor(T.texto); gravity = Gravity.CENTER
            setOnClickListener { voltar() }
        }, LinearLayout.LayoutParams(dp(44), dp(44)))
        tituloTopo = TextView(this).apply {
            text = "Projetos"; textSize = 18f; setTypeface(Typeface.DEFAULT, Typeface.BOLD); setTextColor(T.texto)
        }
        topo.addView(tituloTopo, LinearLayout.LayoutParams(0, -2, 1f))
        topo.addView(TextView(this).apply {
            text = "⟳"; textSize = 20f; setTextColor(T.fraco); gravity = Gravity.CENTER
            setOnClickListener { carregar() }
        }, LinearLayout.LayoutParams(dp(44), dp(44)))
        root.addView(topo)

        corpo = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(4), dp(16), dp(40))
        }
        scroll = ScrollView(this).apply { addView(corpo) }
        root.addView(scroll, LinearLayout.LayoutParams(-1, 0, 1f))
        setContentView(root)
        carregar()
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() = voltar()

    private fun voltar() {
        when {
            projetoAberto != null -> { projetoAberto = null; parteAberta = null; desenhar() }
            else -> finish()
        }
    }

    // ---------------- dados ----------------

    private fun carregar(depois: (() -> Unit)? = null) {
        if (corpo.childCount == 0) mostrarCarregando()
        Thread {
            try {
                val r = Brain.projetos(this)
                ui.post {
                    projetos = r.optJSONArray("projetos") ?: JSONArray()
                    r.optJSONArray("status")?.let { a -> statusValidos = (0 until a.length()).map { a.getString(it) } }
                    desenhar()
                    depois?.invoke()
                }
            } catch (t: Throwable) {
                ui.post { erroConexao(t.message ?: "erro") }
            }
        }.start()
    }

    /** Manda uma ação pro PC e recarrega. */
    private fun acao(dados: JSONObject, depois: ((JSONObject) -> Unit)? = null) {
        Thread {
            try {
                val r = Brain.acaoProjeto(this, dados)
                ui.post {
                    projetos = r.optJSONArray("projetos") ?: projetos
                    val y = scroll.scrollY
                    desenhar()
                    scroll.post { scroll.scrollTo(0, y) }
                    depois?.invoke(r)
                }
            } catch (t: Throwable) {
                ui.post { Toast.makeText(this, "Não deu: ${t.message}", Toast.LENGTH_LONG).show() }
            }
        }.start()
    }

    private fun projeto(id: String?): JSONObject? =
        (0 until projetos.length()).map { projetos.getJSONObject(it) }.firstOrNull { it.optString("id") == id }

    // ---------------- telas ----------------

    private fun desenhar() {
        corpo.removeAllViews()
        val p = projeto(projetoAberto)
        if (p == null) { projetoAberto = null; telaLista() } else telaProjeto(p)
    }

    private fun mostrarCarregando() {
        corpo.removeAllViews()
        corpo.addView(ProgressBar(this), LinearLayout.LayoutParams(-2, -2).apply {
            gravity = Gravity.CENTER_HORIZONTAL; topMargin = dp(120)
        })
    }

    private fun erroConexao(msg: String) {
        corpo.removeAllViews()
        corpo.addView(texto("Os projetos ficam guardados no PC.\nAbra o Jarvis no PC e confira o endereço e a chave no ⋯ da tela de conversa.\n\n($msg)",
            T.fraco, 15f).apply { gravity = Gravity.CENTER; setPadding(0, dp(100), 0, 0) })
        corpo.addView(pilula("Tentar de novo", T.botao, T.botaoTxt) { carregar() }, LinearLayout.LayoutParams(-2, -2).apply {
            gravity = Gravity.CENTER_HORIZONTAL; topMargin = dp(16)
        })
    }

    private fun telaLista() {
        tituloTopo.text = "Projetos"
        if (projetos.length() == 0) {
            corpo.addView(texto("📁", T.texto, 40f).apply { gravity = Gravity.CENTER; setPadding(0, dp(90), 0, 0) })
            corpo.addView(texto("Nenhum projeto ainda", T.texto, 22f).apply { gravity = Gravity.CENTER; typeface = Typeface.SERIF })
        }
        for (i in 0 until projetos.length()) {
            val p = projetos.getJSONObject(i)
            val card = cartao()
            val linha = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
            linha.addView(logo(p, 56), LinearLayout.LayoutParams(dp(56), dp(56)).apply { marginEnd = dp(14) })
            val col = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
            col.addView(texto(p.optString("nome"), T.texto, 16f, true))
            val partes = p.optJSONArray("partes") ?: JSONArray()
            val nomes = (0 until partes.length()).joinToString(" · ") { partes.getJSONObject(it).optString("nome") }
            col.addView(texto("${p.optString("status", "Ideia")}  ·  ${if (nomes.isBlank()) "sem partes" else nomes}", T.fraco, 12f))
            val resumo = p.optString("resumo").replace(Regex("\\s+"), " ")
            if (resumo.isNotBlank()) col.addView(texto(resumo.take(150) + if (resumo.length > 150) "…" else "", T.texto, 14f).apply {
                setPadding(0, dp(6), 0, 0)
            })
            linha.addView(col, LinearLayout.LayoutParams(0, -2, 1f))
            card.addView(linha)
            card.setOnClickListener {
                projetoAberto = p.optString("id")
                val ps = p.optJSONArray("partes")
                parteAberta = if (ps != null && ps.length() > 0) ps.getJSONObject(0).optString("id") else null
                desenhar(); scroll.scrollTo(0, 0)
            }
        }
        corpo.addView(pilula("＋  Novo projeto", T.botao, T.botaoTxt) {
            pedirTexto("Novo projeto", "") { nome ->
                acao(JSONObject().put("acao", "criar_projeto").put("nome", nome)) { r ->
                    projetoAberto = r.optString("novo_id"); parteAberta = null; desenhar()
                }
            }
        }, LinearLayout.LayoutParams(-2, -2).apply { gravity = Gravity.CENTER_HORIZONTAL; topMargin = dp(18) })
    }

    private fun telaProjeto(p: JSONObject) {
        val pid = p.optString("id")
        tituloTopo.text = "Projetos"
        // logo + nome
        val cab = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        cab.addView(logo(p, 72).apply { setOnClickListener { escolherImagem(pid, "__logo__") } },
            LinearLayout.LayoutParams(dp(72), dp(72)))
        val nomes = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(14), 0, 0, 0) }
        nomes.addView(texto(p.optString("nome"), T.texto, 26f).apply { typeface = Typeface.SERIF })
        nomes.addView(linhaAcoes(listOf(
            "✎ renomear" to { pedirTexto("Renomear projeto", p.optString("nome")) { acao(JSONObject().put("acao", "renomear_projeto").put("id", pid).put("nome", it)) } },
            "🖼 logo" to { escolherImagem(pid, "__logo__") },
            "🗑 apagar" to { confirmar("Apagar o projeto “${p.optString("nome")}” com tudo dentro?") {
                acao(JSONObject().put("acao", "apagar_projeto").put("id", pid)) { projetoAberto = null; desenhar() } } }
        )))
        cab.addView(nomes, LinearLayout.LayoutParams(0, -2, 1f))
        corpo.addView(cab, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(8) })

        // status + resumo
        val st = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        st.addView(pilulaStatus(p.optString("status", "Ideia")) { s ->
            acao(JSONObject().put("acao", "editar_projeto").put("id", pid).put("status", s)) })
        st.addView(View(this), LinearLayout.LayoutParams(0, 1, 1f))
        st.addView(link("✎ resumo") {
            pedirTexto("Resumo do projeto", p.optString("resumo"), multi = true) {
                acao(JSONObject().put("acao", "editar_projeto").put("id", pid).put("resumo", it)) } })
        corpo.addView(st, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(16) })
        if (p.optString("resumo").isNotBlank()) corpo.addView(texto(p.optString("resumo"), T.texto, 15f).apply {
            setPadding(0, dp(10), 0, 0); setLineSpacing(0f, 1.15f) })

        // informações
        val cabInfo = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        cabInfo.addView(texto("INFORMAÇÕES", T.fraco, 12f), LinearLayout.LayoutParams(0, -2, 1f))
        cabInfo.addView(link("✎ editar") { editarInfo(p) })
        corpo.addView(cabInfo, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(22) })
        val info = p.optJSONArray("info") ?: JSONArray()
        if (info.length() > 0) {
            val c = cartao()
            for (i in 0 until info.length()) {
                val it = info.getJSONObject(i)
                c.addView(texto(it.optString("rotulo"), T.fraco, 12f).apply { setPadding(0, if (i == 0) 0 else dp(8), 0, 0) })
                val v = it.optString("valor")
                val ehLink = v.startsWith("http") || Regex("^[\\w.-]+\\.(app|com|br|dev|io|net|org)(/.*)?$").matches(v)
                c.addView(texto(v, if (ehLink) T.link else T.texto, 15f).apply {
                    if (ehLink) setOnClickListener { abrirUrl(if (v.startsWith("http")) v else "https://$v") }
                })
            }
        }

        // partes
        corpo.addView(texto("PARTES", T.fraco, 12f), LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(22) })
        val partes = p.optJSONArray("partes") ?: JSONArray()
        val faixa = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, dp(8), 0, 0) }
        if (parteAberta == null && partes.length() > 0) parteAberta = partes.getJSONObject(0).optString("id")
        for (i in 0 until partes.length()) {
            val x = partes.getJSONObject(i)
            val sel = x.optString("id") == parteAberta
            faixa.addView(pilula(x.optString("nome"), if (sel) T.botao else T.painel, if (sel) T.botaoTxt else T.texto) {
                parteAberta = x.optString("id"); desenhar()
            }, LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(8) })
        }
        faixa.addView(pilula("＋ Nova parte", T.bg, T.fraco) {
            pedirTexto("Nova parte do projeto", "") { nome ->
                acao(JSONObject().put("acao", "criar_parte").put("id", pid).put("nome", nome)) { r ->
                    parteAberta = r.optString("novo_id"); desenhar() }
            }
        })
        corpo.addView(HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false; addView(faixa) })

        val x = (0 until partes.length()).map { partes.getJSONObject(it) }.firstOrNull { it.optString("id") == parteAberta }
        if (x != null) telaParte(pid, x)
    }

    private fun telaParte(pid: String, x: JSONObject) {
        val xid = x.optString("id")
        corpo.addView(View(this).apply { setBackgroundColor(T.borda) }, LinearLayout.LayoutParams(-1, dp(1)).apply {
            topMargin = dp(18); bottomMargin = dp(14) })
        val cab = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        cab.addView(texto(x.optString("nome"), T.texto, 24f).apply { typeface = Typeface.SERIF }, LinearLayout.LayoutParams(0, -2, 1f))
        cab.addView(link("✎") { pedirTexto("Renomear parte", x.optString("nome")) {
            acao(JSONObject().put("acao", "renomear_parte").put("id", pid).put("parte", xid).put("nome", it)) } })
        cab.addView(link("🗑") { confirmar("Apagar a parte “${x.optString("nome")}”?") {
            acao(JSONObject().put("acao", "apagar_parte").put("id", pid).put("parte", xid)) { parteAberta = null; desenhar() } } })
        corpo.addView(cab)

        // status + progresso
        val st = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        st.addView(pilulaStatus(x.optString("status", "Ideia")) { s ->
            acao(JSONObject().put("acao", "editar_parte").put("id", pid).put("parte", xid).put("status", s)) })
        val prog = if (x.isNull("progresso") || !x.has("progresso")) null else x.optInt("progresso")
        val barra = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal).apply {
            max = 100; progress = prog ?: 0
            progressTintList = android.content.res.ColorStateList.valueOf(T.ok)
            progressBackgroundTintList = android.content.res.ColorStateList.valueOf(T.borda)
        }
        st.addView(barra, LinearLayout.LayoutParams(0, dp(8), 1f).apply { marginStart = dp(12); marginEnd = dp(8) })
        st.addView(link(if (prog != null) "$prog%" else "progresso") {
            pedirTexto("Progresso (0 a 100)", prog?.toString() ?: "", numero = true) {
                acao(JSONObject().put("acao", "editar_parte").put("id", pid).put("parte", xid).put("progresso", it)) }
        })
        corpo.addView(st, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(10) })

        // resumo
        val c = cartao()
        val topoR = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        topoR.addView(texto("Resumo · como está indo", T.fraco, 12f), LinearLayout.LayoutParams(0, -2, 1f))
        topoR.addView(link("✎ editar") { pedirTexto("Resumo — ${x.optString("nome")}", x.optString("resumo"), multi = true) {
            acao(JSONObject().put("acao", "editar_parte").put("id", pid).put("parte", xid).put("resumo", it)) } })
        c.addView(topoR)
        val resumo = x.optString("resumo")
        c.addView(texto(if (resumo.isBlank()) "Sem resumo ainda." else resumo, if (resumo.isBlank()) T.fraco else T.texto, 15f).apply {
            setPadding(0, dp(6), 0, 0); setLineSpacing(0f, 1.15f) })

        // blocos
        val blocos = x.optJSONArray("blocos") ?: JSONArray()
        for (i in 0 until blocos.length()) bloco(pid, xid, blocos.getJSONObject(i))

        // adicionar
        corpo.addView(texto("Adicionar", T.fraco, 12f), LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(18) })
        val add = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; setPadding(0, dp(8), 0, 0) }
        for ((rot, tipo) in listOf("＋ Texto" to "texto", "＋ Imagem" to "imagem", "＋ Notícia" to "noticia", "＋ Link" to "link")) {
            add.addView(pilula(rot, T.painel, T.texto) { adicionarBloco(pid, xid, tipo) },
                LinearLayout.LayoutParams(-2, -2).apply { marginEnd = dp(8) })
        }
        corpo.addView(HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false; addView(add) })
    }

    private fun bloco(pid: String, xid: String, b: JSONObject) {
        val tipo = b.optString("tipo")
        val c = cartao()
        val topo = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
        var rot = mapOf("imagem" to "🖼  Imagem", "texto" to "📝  Texto", "noticia" to "📰  Notícia", "link" to "🔗  Link")[tipo] ?: tipo
        if (tipo == "noticia") listOf(b.optString("fonte"), b.optString("data")).filter { it.isNotBlank() }
            .takeIf { it.isNotEmpty() }?.let { rot += "  ·  " + it.joinToString("  ·  ") }
        topo.addView(texto(rot, T.fraco, 12f), LinearLayout.LayoutParams(0, -2, 1f))
        topo.addView(link("⋯") { opcoesBloco(pid, xid, b) })
        c.addView(topo)
        if (b.optString("titulo").isNotBlank()) c.addView(texto(b.optString("titulo"), T.texto, 16f, true).apply {
            setPadding(0, dp(4), 0, dp(4)) })
        if (tipo == "imagem" && b.optString("arquivo").isNotBlank()) {
            val img = ImageView(this).apply {
                adjustViewBounds = true
                scaleType = ImageView.ScaleType.FIT_CENTER
                setBackgroundColor(T.bg)
                minimumHeight = dp(120)
            }
            c.addView(img, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(4); bottomMargin = dp(4) })
            val nome = b.optString("arquivo")
            Thread {
                val bmp: Bitmap? = try { Brain.imagem(this, nome, resources.displayMetrics.widthPixels) } catch (_: Throwable) { null }
                ui.post { if (bmp != null) img.setImageBitmap(bmp) else img.minimumHeight = 0 }
            }.start()
            img.setOnClickListener { verImagem(nome, b.optString("titulo")) }
        }
        if (b.optString("texto").isNotBlank()) c.addView(texto(b.optString("texto"),
            if (tipo == "link") T.fraco else T.texto, 15f).apply { setLineSpacing(0f, 1.15f) })
        if (b.optString("url").isNotBlank() && tipo in listOf("noticia", "link")) {
            c.addView(texto(if (tipo == "noticia") "Abrir notícia ↗" else b.optString("url") + "  ↗", T.link, 14f).apply {
                setPadding(0, dp(8), 0, 0); setOnClickListener { abrirUrl(b.optString("url")) } })
        }
    }

    private fun opcoesBloco(pid: String, xid: String, b: JSONObject) {
        val base = { a: String -> JSONObject().put("acao", a).put("id", pid).put("parte", xid).put("bloco", b.optString("id")) }
        AlertDialog.Builder(this, dialogTema())
            .setTitle(b.optString("titulo").ifBlank { "Bloco" })
            .setItems(arrayOf("Editar", "Mover pra cima", "Mover pra baixo", "Apagar")) { _, i ->
                when (i) {
                    0 -> formulario("Editar", camposBloco(b.optString("tipo"), b)) { vals ->
                        val d = base("editar_bloco"); vals.forEach { (k, v) -> d.put(k, v) }; acao(d) }
                    1 -> acao(base("mover_bloco").put("direcao", "cima"))
                    2 -> acao(base("mover_bloco").put("direcao", "baixo"))
                    3 -> confirmar("Apagar “${b.optString("titulo").ifBlank { "este bloco" }}”?") { acao(base("apagar_bloco")) }
                }
            }.show()
    }

    private fun camposBloco(tipo: String, b: JSONObject? = null): List<Triple<String, String, String>> {
        fun v(k: String, padrao: String = "") = b?.optString(k)?.takeIf { it.isNotBlank() } ?: padrao
        return when (tipo) {
            "noticia" -> listOf(Triple("titulo", "Título", v("titulo")), Triple("fonte", "Fonte", v("fonte")),
                Triple("data", "Data", v("data")), Triple("url", "Link", v("url")), Triple("texto", "Resumo", v("texto")))
            "link" -> listOf(Triple("titulo", "Nome", v("titulo")), Triple("url", "Endereço (https://...)", v("url")),
                Triple("texto", "Observação", v("texto")))
            else -> listOf(Triple("titulo", "Título", v("titulo")), Triple("texto", "Texto", v("texto")))
        }
    }

    private fun adicionarBloco(pid: String, xid: String, tipo: String) {
        if (tipo == "imagem") { escolherImagem(pid, xid); return }
        formulario(mapOf("texto" to "Novo texto", "noticia" to "Nova notícia", "link" to "Novo link")[tipo] ?: "Novo",
            camposBloco(tipo)) { vals ->
            if (vals.values.all { it.isBlank() }) return@formulario
            val d = JSONObject().put("acao", "add_bloco").put("id", pid).put("parte", xid).put("tipo", tipo)
            vals.forEach { (k, v) -> d.put(k, v) }
            acao(d)
        }
    }

    private fun editarInfo(p: JSONObject) {
        val info = p.optJSONArray("info") ?: JSONArray()
        val atual = (0 until info.length()).joinToString("\n") {
            val o = info.getJSONObject(it); "${o.optString("rotulo")}: ${o.optString("valor")}" }
        pedirTexto("Informações (uma por linha: Nome: valor)", atual, multi = true) { txt ->
            val arr = JSONArray()
            txt.lines().filter { it.isNotBlank() }.forEach { l ->
                val i = l.indexOf(':')
                arr.put(if (i > 0) JSONObject().put("rotulo", l.substring(0, i).trim()).put("valor", l.substring(i + 1).trim())
                        else JSONObject().put("rotulo", "").put("valor", l.trim()))
            }
            acao(JSONObject().put("acao", "editar_projeto").put("id", p.optString("id")).put("info", arr))
        }
    }

    // ---------------- imagens ----------------

    private fun escolherImagem(pid: String, xid: String) {
        pendenteImagem = pid to xid
        val i = Intent(Intent.ACTION_GET_CONTENT).apply { type = "image/*" }
        @Suppress("DEPRECATION")
        startActivityForResult(Intent.createChooser(i, "Escolher imagem"), 77)
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        @Suppress("DEPRECATION")
        super.onActivityResult(requestCode, resultCode, data)
        val uri: Uri = data?.data ?: return
        val (pid, xid) = pendenteImagem ?: return
        if (requestCode != 77 || resultCode != RESULT_OK) return
        Toast.makeText(this, "Enviando imagem pro PC…", Toast.LENGTH_SHORT).show()
        Thread {
            try {
                val bytes = reduzir(uri)
                val nome = Brain.enviarImagem(this, bytes, "foto.jpg")
                ui.post {
                    if (xid == "__logo__") {
                        acao(JSONObject().put("acao", "editar_projeto").put("id", pid).put("logo", nome))
                    } else {
                        pedirTexto("Título da imagem", "") { titulo ->
                            acao(JSONObject().put("acao", "add_bloco").put("id", pid).put("parte", xid)
                                .put("tipo", "imagem").put("arquivo", nome).put("titulo", titulo))
                        }
                    }
                }
            } catch (t: Throwable) {
                ui.post { Toast.makeText(this, "Não consegui enviar: ${t.message}", Toast.LENGTH_LONG).show() }
            }
        }.start()
    }

    /** Diminui a foto (máx. 1600 px) pra não mandar arquivo gigante. */
    private fun reduzir(uri: Uri): ByteArray {
        val bytes = contentResolver.openInputStream(uri)!!.use { it.readBytes() }
        val o = android.graphics.BitmapFactory.Options().apply { inJustDecodeBounds = true }
        android.graphics.BitmapFactory.decodeByteArray(bytes, 0, bytes.size, o)
        var amostra = 1
        while (maxOf(o.outWidth, o.outHeight) / (amostra * 2) >= 1600) amostra *= 2
        val bmp = android.graphics.BitmapFactory.decodeByteArray(bytes, 0, bytes.size,
            android.graphics.BitmapFactory.Options().apply { inSampleSize = amostra }) ?: return bytes
        val out = java.io.ByteArrayOutputStream()
        bmp.compress(Bitmap.CompressFormat.JPEG, 85, out)
        return out.toByteArray()
    }

    private fun verImagem(nome: String, titulo: String) {
        val img = ImageView(this).apply { adjustViewBounds = true; setBackgroundColor(Color.BLACK) }
        Thread {
            val bmp = try { Brain.imagem(this, nome, 4000) } catch (_: Throwable) { null }
            ui.post { bmp?.let { img.setImageBitmap(it) } }
        }.start()
        AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_NoActionBar_Fullscreen)
            .setView(FrameLayout(this).apply {
                setBackgroundColor(Color.BLACK)
                addView(ScrollView(this@ProjetosActivity).apply {
                    addView(HorizontalScrollView(this@ProjetosActivity).apply { addView(img) })
                })
            })
            .setTitle(titulo.ifBlank { "Imagem" })
            .setPositiveButton("Fechar", null)
            .show()
    }

    // ---------------- pedaços de interface ----------------

    private fun texto(t: String, cor: Int, tam: Float, negrito: Boolean = false) = TextView(this).apply {
        text = t; setTextColor(cor); textSize = tam
        if (negrito) setTypeface(Typeface.DEFAULT, Typeface.BOLD)
        setTextIsSelectable(false)
    }

    private fun cartao(): LinearLayout {
        val c = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = redondo(T.painel, 16, T.borda)
            setPadding(dp(16), dp(12), dp(16), dp(14))
        }
        corpo.addView(c, LinearLayout.LayoutParams(-1, -2).apply { topMargin = dp(10) })
        return c
    }

    private fun pilula(t: String, fundo: Int, cor: Int, acao: () -> Unit) = TextView(this).apply {
        text = t; textSize = 14f; setTextColor(cor)
        background = redondo(fundo, 18, if (fundo == T.bg || fundo == T.painel) T.borda else null)
        setPadding(dp(14), dp(8), dp(14), dp(8))
        setOnClickListener { acao() }
    }

    private fun pilulaStatus(st: String, aoEscolher: (String) -> Unit): TextView {
        val cor = when (st) { "Em andamento", "Concluído" -> T.ok; "Pausado" -> T.erro; else -> T.fraco }
        return pilula("● $st", T.painel, cor) {
            AlertDialog.Builder(this, dialogTema()).setTitle("Status")
                .setItems(statusValidos.toTypedArray()) { _, i -> aoEscolher(statusValidos[i]) }.show()
        }
    }

    private fun link(t: String, acao: () -> Unit) = TextView(this).apply {
        text = t; textSize = 13f; setTextColor(T.fraco)
        setPadding(dp(10), dp(6), dp(4), dp(6))
        setOnClickListener { acao() }
    }

    private fun linhaAcoes(itens: List<Pair<String, () -> Unit>>) = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
        itens.forEach { (t, a) -> addView(link(t, a).apply { setPadding(0, dp(4), dp(14), dp(4)) }) }
    }

    private fun logo(p: JSONObject, tam: Int): View {
        val nome = p.optString("logo")
        val caixa = FrameLayout(this).apply {
            background = redondo(T.painel, tam / 4, T.borda)
            clipToOutline = true
        }
        val inicial = texto(p.optString("nome").take(1).uppercase(), T.fraco, tam / 2.6f, true).apply { gravity = Gravity.CENTER }
        caixa.addView(inicial, FrameLayout.LayoutParams(-1, -1))
        if (nome.isNotBlank()) {
            val img = ImageView(this).apply { scaleType = ImageView.ScaleType.CENTER_CROP }
            caixa.addView(img, FrameLayout.LayoutParams(-1, -1))
            Thread {
                val bmp = try { Brain.imagem(this, nome, dp(tam) * 2) } catch (_: Throwable) { null }
                ui.post { if (bmp != null) { img.setImageBitmap(bmp); inicial.visibility = View.GONE } }
            }.start()
        }
        return caixa
    }

    private fun abrirUrl(u: String) {
        try { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(u))) } catch (_: Throwable) {}
    }

    private fun pedirTexto(titulo: String, valor: String, multi: Boolean = false, numero: Boolean = false,
                           ok: (String) -> Unit) {
        val campo = EditText(this).apply {
            setText(valor)
            if (multi) { minLines = 4; maxLines = 14; gravity = Gravity.TOP
                inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_CAP_SENTENCES
            } else if (numero) inputType = InputType.TYPE_CLASS_NUMBER
            else setSingleLine()
        }
        AlertDialog.Builder(this, dialogTema()).setTitle(titulo)
            .setView(FrameLayout(this).apply { setPadding(dp(20), dp(8), dp(20), 0); addView(campo) })
            .setPositiveButton("Salvar") { _, _ ->
                val t = campo.text.toString().trim()
                if (t.isNotEmpty() || multi || numero) ok(t)
            }
            .setNegativeButton("Cancelar", null).show()
    }

    private fun formulario(titulo: String, campos: List<Triple<String, String, String>>, ok: (Map<String, String>) -> Unit) {
        val box = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(20), dp(4), dp(20), 0) }
        val edits = campos.map { (chave, rotulo, valor) ->
            box.addView(TextView(this).apply { text = rotulo; textSize = 12f; setPadding(0, dp(10), 0, 0) })
            chave to EditText(this).apply {
                setText(valor)
                if (chave == "texto") { minLines = 3; maxLines = 10; gravity = Gravity.TOP } else setSingleLine()
            }.also { box.addView(it) }
        }
        AlertDialog.Builder(this, dialogTema()).setTitle(titulo)
            .setView(ScrollView(this).apply { addView(box) })
            .setPositiveButton("Salvar") { _, _ -> ok(edits.associate { (k, e) -> k to e.text.toString().trim() }) }
            .setNegativeButton("Cancelar", null).show()
    }

    private fun confirmar(msg: String, ok: () -> Unit) {
        AlertDialog.Builder(this, dialogTema()).setMessage(msg)
            .setPositiveButton("Apagar") { _, _ -> ok() }
            .setNegativeButton("Cancelar", null).show()
    }
}
