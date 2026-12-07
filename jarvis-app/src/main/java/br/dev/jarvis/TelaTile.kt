package br.dev.jarvis

import android.app.PendingIntent
import android.content.Intent
import android.os.Build
import android.provider.Settings
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService

/** Bloco "Jarvis: ver tela" nas configurações rápidas (puxa a cortina de cima). */
class TelaTile : TileService() {
    override fun onStartListening() {
        qsTile?.apply {
            state = if (TelaService.ligado()) Tile.STATE_INACTIVE else Tile.STATE_UNAVAILABLE
            label = "Jarvis: ver tela"
            updateTile()
        }
    }

    override fun onClick() {
        val s = TelaService.instancia
        if (s != null) {
            s.perguntarSobreTela()
            return
        }
        val i = Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (Build.VERSION.SDK_INT >= 34) {
            startActivityAndCollapse(PendingIntent.getActivity(this, 0, i, PendingIntent.FLAG_IMMUTABLE))
        } else {
            @Suppress("DEPRECATION")
            startActivityAndCollapse(i)
        }
    }
}
