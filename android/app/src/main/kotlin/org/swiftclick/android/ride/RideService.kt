package org.swiftclick.android.ride

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.wifi.WifiManager
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.launch
import org.swiftclick.android.MainActivity
import org.swiftclick.android.R
import org.swiftclick.android.SwiftClickApp

/**
 * Keeps a ride going with the screen off: a foreground service with its notification, a Wi-Fi
 * lock for the riding app's connection and a CPU lock for the controllers' timings.
 */
class RideService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private var wifiLock: WifiManager.WifiLock? = null
    private var wakeLock: PowerManager.WakeLock? = null
    private var watcher: Job? = null
    private var lastStart = 0
    /** What the notification says, and whether the session it was for is over. */
    private var shown: String? = null
    private var over = false

    private val session get() = (application as SwiftClickApp).session

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        channel()
        lastStart = startId
        if (intent == null && !session.active.value) {
            // Android closed the app during a ride and only brings the service back: say so rather than
            // start again on its own, with nobody watching the controller.
            ended()
            stopSelf()
            return START_NOT_STICKY
        }
        if (intent?.action == ACTION_STOP) {
            session.stopSession()
            // The watcher closes the service once the controllers are let go.
            if (watcher == null) stopSelf()
            return START_NOT_STICKY
        }
        if (intent?.action == ACTION_CAPTURE) {
            // Android only hands the screen to a service already in the foreground for it.
            ServiceCompat.startForeground(this, NOTIFICATION_ID, notification(shown ?: session.tr("Screen capture allowed")),
                ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE or ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
            if (!session.active.value) {
                // The session ended while Android was asking: nothing may film without one.
                if (watcher == null) stopSelf()
                return START_NOT_STICKY
            }
            val data = androidx.core.content.IntentCompat.getParcelableExtra(intent, EXTRA_DATA, Intent::class.java)
            val code = intent.getIntExtra(EXTRA_CODE, 0)
            if (data != null) runCatching {
                session.recorder.begin(getSystemService(android.media.projection.MediaProjectionManager::class.java).getMediaProjection(code, data) ?: throw IllegalStateException("Screen capture refused"))
            }.onFailure { session.event(it.message ?: it.javaClass.simpleName) }
            return START_STICKY
        }
        ServiceCompat.startForeground(this, NOTIFICATION_ID, notification(session.tr("Starting…")),
            ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE)
        over = false
        getSystemService(NotificationManager::class.java).cancel(ENDED_ID)
        if (wifiLock == null) {
            wifiLock = getSystemService(WifiManager::class.java)
                .createWifiLock(wifiMode(), "SwiftClick:ride").apply { setReferenceCounted(false); acquire() }
            wakeLock = getSystemService(PowerManager::class.java)
                .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "SwiftClick:ride").apply { setReferenceCounted(false); acquire(MAX_RIDE_MS) }
        }
        if (watcher == null) {
            watcher = scope.launch {
                // Android may freeze the app as soon as the service ends: it stays until the controllers are let go,
                // so a Di2 shifts again.
                launch {
                    session.stopping.first { it }
                    delay(MAX_STOP_MS)
                    if (session.stopping.value) stopSelf()
                }
                val open = combine(session.active, session.stopping) { active, stopping -> if (stopping) null else active }
                combine(open, session.click.status, session.di2.status, session.recorder.recording, ticker()) { active, click, di2, recording, _ ->
                    if (active == null) session.tr("Disconnecting…") else if (!active) null else listOfNotNull(
                        if (recording) session.tr("Recording…") else null,
                        if (click.running) session.tr(if (click.connected) "Click connected" else "Click: searching") else null,
                        if (di2.running) session.tr(if (di2.connected) "Di2 connected" else "Di2: searching") else null,
                        if (session.hub.connectedApps().isNotEmpty()) session.hub.appName() else session.tr("Waiting for the riding app"),
                    ).joinToString(" · ")
                }.distinctUntilChanged().collect { text ->
                    // Only on a change: posted again, a notification swiped away would come back.
                    shown = text
                    over = text == null
                    // By number: a session started meanwhile keeps the service.
                    if (text == null) stopSelf(lastStart)
                    else getSystemService(NotificationManager::class.java).notify(NOTIFICATION_ID, notification(text))
                }
            }
        }
        return START_STICKY
    }

    /** The low latency mode works with the screen on only; the older one, gone since Android 14, also with it off. */
    @Suppress("DEPRECATION")
    private fun wifiMode() = if (Build.VERSION.SDK_INT >= 34) WifiManager.WIFI_MODE_FULL_LOW_LATENCY else WifiManager.WIFI_MODE_FULL_HIGH_PERF

    /** Connected apps are read from the hub: look again every few seconds. */
    private fun ticker() = flow {
        while (true) {
            session.rememberApps(session.hub.connectedApps())
            emit(Unit)
            delay(3000)
        }
    }

    private fun channel() {
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(CHANNEL, session.tr("Ride session"), NotificationManager.IMPORTANCE_LOW))
        manager.createNotificationChannel(NotificationChannel(ENDED_CHANNEL, session.tr("Session ended"), NotificationManager.IMPORTANCE_DEFAULT))
    }

    private fun openApp() = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)

    private fun ended() {
        val text = session.tr("Android closed Swift Click during the ride. Open it and start riding again.")
        getSystemService(NotificationManager::class.java).notify(ENDED_ID, NotificationCompat.Builder(this, ENDED_CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(session.tr("Session ended"))
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setContentIntent(openApp())
            .setAutoCancel(true)
            .build())
    }

    private fun notification(text: String): Notification {
        val stop = PendingIntent.getService(this, 1, Intent(this, RideService::class.java).setAction(ACTION_STOP), PendingIntent.FLAG_IMMUTABLE)
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle("Swift Click")
            .setContentText(text)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(openApp())
            .addAction(0, session.tr("Stop the session"), stop)
            .build()
    }

    override fun onDestroy() {
        scope.cancel()
        wifiLock?.let { if (it.isHeld) it.release() }
        wakeLock?.let { if (it.isHeld) it.release() }
        if (session.active.value && !over) session.stopSession()
        super.onDestroy()
    }

    companion object {
        private const val CHANNEL = "ride"
        private const val ENDED_CHANNEL = "ended"
        /** Longer than any ride: Android drops the lock if the service is somehow left behind. */
        private const val MAX_RIDE_MS = 8 * 60 * 60 * 1000L
        /** Longer than the slowest clean exit (a Click V2 to find again). */
        private const val MAX_STOP_MS = 40_000L
        private const val NOTIFICATION_ID = 1
        private const val ENDED_ID = 2
        private const val ACTION_STOP = "org.swiftclick.android.STOP"

        private const val ACTION_CAPTURE = "org.swiftclick.android.CAPTURE"
        private const val EXTRA_CODE = "code"
        private const val EXTRA_DATA = "data"

        /** Hand the rider's screen capture consent to the running session. */
        fun capture(context: Context, code: Int, data: Intent) = ContextCompat.startForegroundService(context,
            Intent(context, RideService::class.java).setAction(ACTION_CAPTURE).putExtra(EXTRA_CODE, code).putExtra(EXTRA_DATA, data))

        fun start(context: Context) = ContextCompat.startForegroundService(context, Intent(context, RideService::class.java))
    }
}
