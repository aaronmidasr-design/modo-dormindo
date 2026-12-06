package br.dev.jarvis

import android.graphics.Color

/** Cores no estilo do app do Claude. */
class Tema(escuro: Boolean) {
    val bg = cor(if (escuro) "#262624" else "#FAF9F5")
    val painel = cor(if (escuro) "#30302E" else "#FFFFFF")
    val bolha = cor(if (escuro) "#141413" else "#F0EEE6")
    val borda = cor(if (escuro) "#3E3E38" else "#E3E0D5")
    val texto = cor(if (escuro) "#FAF9F5" else "#141413")
    val fraco = cor(if (escuro) "#A6A39A" else "#73726C")
    val chipOn = cor(if (escuro) "#3B3B36" else "#F0EEE6")
    val botao = cor(if (escuro) "#FAF9F5" else "#141413")
    val botaoTxt = cor(if (escuro) "#262624" else "#FAF9F5")
    val ok = cor(if (escuro) "#7DBE8A" else "#3F8F55")
    val alerta = cor(if (escuro) "#E0B860" else "#A77B12")
    val erro = cor(if (escuro) "#E5715E" else "#C4452D")
    val gravando = cor("#E5484D")
    val link = cor("#4FA3F7")
    val escuro = escuro

    companion object { fun cor(h: String) = Color.parseColor(h) }
}

