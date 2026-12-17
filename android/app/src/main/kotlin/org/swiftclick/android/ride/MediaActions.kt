package org.swiftclick.android.ride

import android.content.Context
import android.media.AudioManager
import android.os.SystemClock
import android.view.KeyEvent

/** The phone's media: volume and the playing app (Spotify, YouTube…), no permission needed. */
class MediaActions(context: Context) {
    private val audio = context.getSystemService(AudioManager::class.java)

    fun run(action: String): Boolean {
        when (action) {
            "volume_up" -> audio.adjustStreamVolume(AudioManager.STREAM_MUSIC, AudioManager.ADJUST_RAISE, 0)
            "volume_down" -> audio.adjustStreamVolume(AudioManager.STREAM_MUSIC, AudioManager.ADJUST_LOWER, 0)
            "volume_mute" -> audio.adjustStreamVolume(AudioManager.STREAM_MUSIC, AudioManager.ADJUST_TOGGLE_MUTE, 0)
            "media_play_pause" -> key(KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE)
            "media_next" -> key(KeyEvent.KEYCODE_MEDIA_NEXT)
            "media_previous" -> key(KeyEvent.KEYCODE_MEDIA_PREVIOUS)
            else -> return false
        }
        return true
    }

    private fun key(code: Int) {
        val now = SystemClock.uptimeMillis()
        audio.dispatchMediaKeyEvent(KeyEvent(now, now, KeyEvent.ACTION_DOWN, code, 0))
        audio.dispatchMediaKeyEvent(KeyEvent(now, now, KeyEvent.ACTION_UP, code, 0))
    }
}
