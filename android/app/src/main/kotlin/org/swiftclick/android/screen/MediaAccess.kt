package org.swiftclick.android.screen

import android.content.ComponentName
import android.content.Context
import android.media.session.MediaController
import android.media.session.MediaSessionManager
import android.media.session.PlaybackState
import android.os.SystemClock
import android.provider.Settings
import android.service.notification.NotificationListenerService

/**
 * Notification access, needed by Android to see the media sessions of other apps (YouTube, Netflix…):
 * Swift Click only uses it to seek the video playing; it does not read notifications.
 */
class MediaAccess : NotificationListenerService() {
    companion object {
        const val SEEK_MS = 10_000L

        fun granted(context: Context): Boolean {
            val me = ComponentName(context, MediaAccess::class.java).flattenToString()
            val list = Settings.Secure.getString(context.contentResolver, "enabled_notification_listeners") ?: return false
            return list.split(':').any { it.equals(me, ignoreCase = true) }
        }

        private fun playing(context: Context): MediaController? {
            val sessions = context.getSystemService(MediaSessionManager::class.java)
                .getActiveSessions(ComponentName(context, MediaAccess::class.java))
            return sessions.firstOrNull { it.playbackState?.state == PlaybackState.STATE_PLAYING }
                ?: sessions.firstOrNull { it.playbackState != null }
        }

        /** Move the playing video back or forward by ten seconds; throws with the reason when it cannot. */
        fun seek(context: Context, forward: Boolean) {
            if (!granted(context)) throw IllegalStateException("Allow video seek in Settings first")
            val controller = playing(context) ?: throw IllegalStateException("No video or music playing")
            val state = controller.playbackState ?: throw IllegalStateException("No video or music playing")
            val canSeek = state.actions and PlaybackState.ACTION_SEEK_TO != 0L
            if (canSeek) {
                // The position moves on between updates while the video plays.
                val elapsed = if (state.state == PlaybackState.STATE_PLAYING) ((SystemClock.elapsedRealtime() - state.lastPositionUpdateTime) * state.playbackSpeed).toLong() else 0L
                val now = state.position + elapsed
                val duration = controller.metadata?.getLong(android.media.MediaMetadata.METADATA_KEY_DURATION)?.takeIf { it > 0 } ?: Long.MAX_VALUE
                controller.transportControls.seekTo((now + if (forward) SEEK_MS else -SEEK_MS).coerceIn(0, duration))
            } else if (forward && state.actions and PlaybackState.ACTION_FAST_FORWARD != 0L) {
                controller.transportControls.fastForward()
            } else if (!forward && state.actions and PlaybackState.ACTION_REWIND != 0L) {
                controller.transportControls.rewind()
            } else {
                throw IllegalStateException("This app does not let others seek its video")
            }
        }
    }
}
