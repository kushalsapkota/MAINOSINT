package com.nepalpolice.field

import android.accessibilityservice.AccessibilityService
import android.view.KeyEvent
import android.view.accessibility.AccessibilityEvent

/**
 * Catches a hardware key globally — even with the screen off or the app closed —
 * and uses it as the push-to-talk key, like a real radio's PTT button.
 *
 * Android only delivers global hardware key events to an AccessibilityService that
 * requests key-event filtering (see res/xml/ptt_accessibility.xml). We use
 * VOLUME_UP: press = transmit, release = stop, and we consume the event so it
 * doesn't change the volume while this service is enabled.
 */
class PttKeyService : AccessibilityService() {

    private val pttKey = KeyEvent.KEYCODE_VOLUME_UP
    private var down = false

    override fun onKeyEvent(event: KeyEvent): Boolean {
        if (event.keyCode != pttKey) return false
        val svc = PttService.instance ?: return false   // not logged in / radio off → leave key alone
        when (event.action) {
            KeyEvent.ACTION_DOWN -> {
                if (!down) { down = true; svc.startTransmit() }
                return true   // consume: don't change volume
            }
            KeyEvent.ACTION_UP -> {
                if (down) { down = false; svc.stopTransmit() }
                return true
            }
        }
        return true
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {}
    override fun onInterrupt() {
        if (down) { down = false; PttService.instance?.stopTransmit() }
    }
}
