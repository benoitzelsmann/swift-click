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

    private val session get() = (application as SwiftClickApp).session

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            session.stopSession()
            stopSelf()
            return START_NOT_STICKY
        }
        channel()
        if (intent?.action == ACTION_CAPTURE) {
            // Android only hands the screen to a service already in the foreground for it.
            ServiceCompat.startForeground(this, NOTIFICATION_ID, notification(session.tr("Screen capture allowed")),
                ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE or ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PROJECTION)
            val data = androidx.core.content.IntentCompat.getParcelableExtra(intent, EXTRA_DATA, Intent::class.java)
            val code = intent.getIntExtra(EXTRA_CODE, 0)
            if (data != null) runCatching {
                session.recorder.begin(getSystemService(android.media.projection.MediaProjectionManager::class.java).getMediaProjection(code, data) ?: throw IllegalStateException("Screen capture refused"))
            }.onFailure { session.event(it.message ?: it.javaClass.simpleName) }
            return START_STICKY
        }
        ServiceCompat.startForeground(this, NOTIFICATION_ID, notification(session.tr("Starting…")),
            ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE)
        if (wifiLock == null) {
            wifiLock = getSystemService(WifiManager::class.java)
                .createWifiLock(WifiManager.WIFI_MODE_FULL_LOW_LATENCY, "SwiftClick:ride").apply { setReferenceCounted(false); acquire() }
            wakeLock = getSystemService(PowerManager::class.java)
                .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "SwiftClick:ride").apply { setReferenceCounted(false); acquire(MAX_RIDE_MS) }
        }
        if (watcher == null) {
            watcher = scope.launch {
                combine(session.active, session.click.status, session.di2.status, ticker()) { active, click, di2, _ ->
                    if (!active) null else listOfNotNull(
                        if (click.running) session.tr(if (click.connected) "Click connected" else "Click: searching") else null,
                        if (di2.running) session.tr(if (di2.connected) "Di2 connected" else "Di2: searching") else null,
                        if (session.hub.connectedApps().isNotEmpty()) session.hub.appName() else session.tr("Waiting for the riding app"),
                    ).joinToString(" · ")
                }.collect { text ->
                    if (text == null) stopSelf()
                    else getSystemService(NotificationManager::class.java).notify(NOTIFICATION_ID, notification(text))
                }
            }
        }
        return START_STICKY
    }

    /** Connected apps are read from the hub: look again every few seconds. */
    private fun ticker() = flow {
        while (true) {
            emit(Unit)
            delay(3000)
        }
    }

    private fun channel() {
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(CHANNEL, session.tr("Ride session"), NotificationManager.IMPORTANCE_LOW))
    }

    private fun notification(text: String): Notification {
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val stop = PendingIntent.getService(this, 1, Intent(this, RideService::class.java).setAction(ACTION_STOP), PendingIntent.FLAG_IMMUTABLE)
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle("Swift Click")
            .setContentText(text)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(open)
            .addAction(0, session.tr("Stop the session"), stop)
            .build()
    }

    override fun onDestroy() {
        scope.cancel()
        wifiLock?.let { if (it.isHeld) it.release() }
        wakeLock?.let { if (it.isHeld) it.release() }
        if (session.active.value) session.stopSession()
        super.onDestroy()
    }

    companion object {
        private const val CHANNEL = "ride"
        /** Longer than any ride: Android drops the lock if the service is somehow left behind. */
        private const val MAX_RIDE_MS = 8 * 60 * 60 * 1000L
        private const val NOTIFICATION_ID = 1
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
