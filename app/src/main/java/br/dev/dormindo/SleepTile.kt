package br.dev.dormindo

import android.service.quicksettings.Tile
import android.service.quicksettings.TileService

/** Botão "Dormindo" na barra de configurações rápidas (puxa a barra de cima). */
class SleepTile : TileService() {

    override fun onStartListening() = refresh()

    override fun onClick() {
        Prefs.toggle(this)
        refresh()
    }

    private fun refresh() {
        val tile = qsTile ?: return
        val on = Prefs.isOn(this)
        tile.state = if (on) Tile.STATE_ACTIVE else Tile.STATE_INACTIVE
        tile.label = "Dormindo"
        tile.updateTile()
    }
}
