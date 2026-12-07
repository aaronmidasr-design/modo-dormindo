package br.dev.jarvis

import android.accessibilityservice.AccessibilityService
import android.content.Intent
import android.graphics.Bitmap
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.util.Base64
import android.view.Display
import android.view.accessibility.AccessibilityEvent
import java.io.ByteArrayOutputStream
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * "Jarvis vê a tela": tira um print da tela do celular SÓ quando você pede
 * (pelo PC: "o que tem na tela do meu celular?" ou pelo bloco "Jarvis: ver tela" nas configurações rápidas).
 * O print vai direto pro seu PC e não fica salvo no celular.
 */
class TelaService : AccessibilityService() {

    companion object {
        @Volatile var instancia: TelaService? = null

        fun ligado() = instancia != null

        /** Pra quem está numa thread de fundo: espera o print (base64 JPEG) ou devolve o erro. */
        fun capturarAgora(timeoutS: Long = 6): Pair<String?, String?> {
            val s = instancia ?: return null to
                "O “Jarvis vê a tela” está desligado no celular. Ativa em Configurações > Acessibilidade > Jarvis."
            if (Build.VERSION.SDK_INT < 30) return null to "Ver a tela precisa do Android 11 ou mais novo."
            var res: Pair<String?, String?> = null to "o celular não respondeu"
            val fim = CountDownLatch(1)
            Handler(Looper.getMainLooper()).post { s.capturar { img, erro -> res = img to erro; fim.countDown() } }
            fim.await(timeoutS, TimeUnit.SECONDS)
            return res
        }
    }

    override fun onServiceConnected() {
        instancia = this
        Pedidos.ligar(this, "tela")      // atende o PC mesmo se o leitor de WhatsApp estiver desligado
    }

    override fun onUnbind(intent: Intent?): Boolean {
        instancia = null
        Pedidos.desligar("tela")
        return super.onUnbind(intent)
    }

    override fun onDestroy() {
        instancia = null
        Pedidos.desligar("tela")
        super.onDestroy()
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {}
    override fun onInterrupt() {}

    fun capturar(cb: (String?, String?) -> Unit) {
        if (Build.VERSION.SDK_INT < 30) { cb(null, "Ver a tela precisa do Android 11 ou mais novo."); return }
        takeScreenshot(Display.DEFAULT_DISPLAY, mainExecutor, object : TakeScreenshotCallback {
            override fun onSuccess(r: ScreenshotResult) {
                Thread {
                    try {
                        val hb = r.hardwareBuffer
                        val hw = Bitmap.wrapHardwareBuffer(hb, r.colorSpace)
                        val bmp = hw?.copy(Bitmap.Config.ARGB_8888, false)
                        hb.close()
                        if (bmp == null) { cb(null, "não consegui ler o print"); return@Thread }
                        val larg = 720
                        val menor = if (bmp.width > larg)
                            Bitmap.createScaledBitmap(bmp, larg, bmp.height * larg / bmp.width, true) else bmp
                        val out = ByteArrayOutputStream()
                        menor.compress(Bitmap.CompressFormat.JPEG, 72, out)
                        cb(Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP), null)
                    } catch (t: Throwable) {
                        cb(null, "erro no print: ${t.message}")
                    }
                }.start()
            }

            override fun onFailure(code: Int) {
                cb(null, "o Android não deixou tirar o print agora (código $code)")
            }
        })
    }

    /** Bloco das configurações rápidas: fecha a cortina, tira o print e abre o chat com ele anexado. */
    fun perguntarSobreTela() {
        if (Build.VERSION.SDK_INT >= 31) performGlobalAction(GLOBAL_ACTION_DISMISS_NOTIFICATION_SHADE)
        Handler(Looper.getMainLooper()).postDelayed({
            capturar { img, erro ->
                val i = Intent(this, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                if (img != null) {
                    val f = File(cacheDir, "print_tela.txt")
                    f.writeText(img)
                    i.putExtra("print", f.absolutePath)
                } else {
                    i.putExtra("print_erro", erro)
                }
                Handler(Looper.getMainLooper()).post { startActivity(i) }
            }
        }, 700)
    }
}
