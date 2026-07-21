package com.wafindor.app.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.PowerManager
import android.os.SystemClock
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.lifecycle.LifecycleService
import androidx.lifecycle.lifecycleScope
import com.wafindor.app.MainActivity
import com.wafindor.app.R
import com.wafindor.app.net.ApiClient
import com.wafindor.app.net.PositionIn
import com.wafindor.app.net.ReadingIn
import com.wafindor.app.net.SessionCreate
import com.wafindor.app.net.StepIn
import com.wafindor.app.net.Uploader
import com.wafindor.app.net.WafindorApi
import com.wafindor.app.pdr.PdrEngine
import com.wafindor.app.pdr.PdrStep
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull

/**
 * Foreground service that reads accelerometer, gyroscope and magnetometer at
 * ~50 Hz, runs PDR on the phone and streams everything to the backend.
 *
 * Runs as a foreground service so Android doesn't kill it when the screen
 * turns off, and holds a partial wake lock so the CPU keeps processing sensor
 * events. Sensor callbacks run on their own thread, never on the UI thread.
 */
class SensorService : LifecycleService(), SensorEventListener {

    private lateinit var sensorManager: SensorManager
    private var sensorThread: HandlerThread? = null
    private var wakeLock: PowerManager.WakeLock? = null

    private var api: WafindorApi? = null
    private var uploader: Uploader? = null
    private var sessionId: Int? = null
    private val engine = PdrEngine()

    // event.timestamp is nanoseconds since boot, the backend wants unix ms
    private var bootToEpochMs = 0L
    private var lastUiHeadingUpdate = 0L

    override fun onCreate() {
        super.onCreate()
        sensorManager = getSystemService(Context.SENSOR_SERVICE) as SensorManager
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        super.onStartCommand(intent, flags, startId)
        when (intent?.action) {
            ACTION_START -> start(
                url = intent.getStringExtra(EXTRA_URL).orEmpty(),
                key = intent.getStringExtra(EXTRA_KEY).orEmpty(),
                name = intent.getStringExtra(EXTRA_NAME),
                k = intent.getDoubleExtra(EXTRA_K, 0.48),
            )
            ACTION_STOP -> stop()
        }
        // if android kills us we don't want a half-configured restart
        return START_NOT_STICKY
    }

    private fun start(url: String, key: String, name: String?, k: Double) {
        if (sessionId != null || RecordingState.state.value.status == Status.STARTING) return
        goForeground()
        RecordingState.reset(Status.STARTING)
        engine.reset()
        engine.stepLength.k = k

        val client = ApiClient.create(url, key)
        api = client
        lifecycleScope.launch {
            val session = try {
                client.startSession(SessionCreate(name?.ifBlank { null }))
            } catch (e: Exception) {
                Log.w(TAG, "could not start session", e)
                fail("Could not start session: ${e.message}")
                return@launch
            }
            sessionId = session.id
            val up = Uploader(client, session.id, onStatus = { s -> RecordingState.update { it.copy(upload = s) } })
            uploader = up

            bootToEpochMs = System.currentTimeMillis() - SystemClock.elapsedRealtime()
            up.addPosition(PositionIn(ts = System.currentTimeMillis(), x = 0.0, y = 0.0))
            up.start(lifecycleScope)

            if (!registerSensors()) {
                fail("This phone is missing a required sensor")
                return@launch
            }
            acquireWakeLock()
            RecordingState.update {
                it.copy(status = Status.RECORDING, sessionId = session.id, path = listOf(0f to 0f))
            }
            updateNotification()
        }
    }

    private fun stop() {
        val id = sessionId
        if (id == null) {
            shutdown()
            return
        }
        RecordingState.update { it.copy(status = Status.STOPPING) }
        sensorManager.unregisterListener(this)
        lifecycleScope.launch {
            // finish uploading even if the UI goes away meanwhile
            withContext(NonCancellable) {
                val drained = withTimeoutOrNull(20_000) { uploader?.drain() } ?: false
                try {
                    api?.stopSession(id)
                } catch (e: Exception) {
                    Log.w(TAG, "stop session failed", e)
                }
                RecordingState.update {
                    it.copy(
                        status = Status.IDLE,
                        error = if (drained) null else "Some data could not be uploaded",
                    )
                }
                shutdown()
            }
        }
    }

    private fun fail(message: String) {
        RecordingState.update { it.copy(status = Status.ERROR, error = message) }
        shutdown()
    }

    private fun shutdown() {
        sensorManager.unregisterListener(this)
        sensorThread?.quitSafely()
        sensorThread = null
        wakeLock?.takeIf { it.isHeld }?.release()
        wakeLock = null
        sessionId = null
        uploader = null
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    private fun registerSensors(): Boolean {
        val acc = sensorManager.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
        val gyro = sensorManager.getDefaultSensor(Sensor.TYPE_GYROSCOPE)
        val mag = sensorManager.getDefaultSensor(Sensor.TYPE_MAGNETIC_FIELD)
        if (acc == null || gyro == null || mag == null) return false

        val thread = HandlerThread("sensors").also { it.start() }
        sensorThread = thread
        val handler = Handler(thread.looper)
        for (s in listOf(acc, gyro, mag)) {
            sensorManager.registerListener(this, s, SAMPLING_PERIOD_US, handler)
        }
        return true
    }

    // runs on the "sensors" thread
    override fun onSensorChanged(event: SensorEvent) {
        val up = uploader ?: return
        val ts = bootToEpochMs + event.timestamp / 1_000_000
        val x = event.values[0].toDouble()
        val y = event.values[1].toDouble()
        val z = event.values[2].toDouble()
        when (event.sensor.type) {
            Sensor.TYPE_ACCELEROMETER -> {
                up.addReading(ReadingIn("acc", ts, x, y, z))
                engine.onAcc(ts, x, y, z)?.let { onStep(up, it) }
            }
            Sensor.TYPE_GYROSCOPE -> {
                up.addReading(ReadingIn("gyro", ts, x, y, z))
                engine.onGyro(ts, x, y, z)
            }
            Sensor.TYPE_MAGNETIC_FIELD -> {
                up.addReading(ReadingIn("mag", ts, x, y, z))
                engine.onMag(x, y, z)
            }
        }
        // the compass arrow doesn't need 50 updates per second
        if (ts - lastUiHeadingUpdate > 100) {
            lastUiHeadingUpdate = ts
            val deg = Math.toDegrees(engine.heading)
            RecordingState.update { it.copy(headingDeg = deg) }
        }
    }

    private fun onStep(up: Uploader, s: PdrStep) {
        up.addStep(
            StepIn(s.index, s.ts, s.lengthM, s.headingRad),
            PositionIn(ts = s.ts, x = s.x, y = s.y, headingRad = s.headingRad, stepIndex = s.index),
        )
        RecordingState.update {
            it.copy(steps = s.index + 1, distanceM = engine.distanceM, path = it.path + (s.x.toFloat() to s.y.toFloat()))
        }
        if (s.index % 10 == 0) updateNotification()
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {
        if (sensor?.type == Sensor.TYPE_MAGNETIC_FIELD && accuracy <= SensorManager.SENSOR_STATUS_ACCURACY_LOW) {
            Log.i(TAG, "magnetometer needs calibration (figure-8 motion)")
        }
    }

    private fun acquireWakeLock() {
        val pm = getSystemService(Context.POWER_SERVICE) as PowerManager
        wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "wafindor:recording").apply {
            setReferenceCounted(false)
            acquire(4 * 60 * 60 * 1000L) // safety net, recordings longer than 4h are not expected
        }
    }

    private fun goForeground() {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        nm.createNotificationChannel(
            NotificationChannel(CHANNEL_ID, getString(R.string.channel_name), NotificationManager.IMPORTANCE_LOW),
        )
        val type = if (Build.VERSION.SDK_INT >= 34) ServiceInfo.FOREGROUND_SERVICE_TYPE_HEALTH else 0
        ServiceCompat.startForeground(this, NOTIFICATION_ID, buildNotification(), type)
    }

    private fun updateNotification() {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        nm.notify(NOTIFICATION_ID, buildNotification())
    }

    private fun buildNotification(): Notification {
        val s = RecordingState.state.value
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE,
        )
        val stop = PendingIntent.getService(
            this, 1, Intent(this, SensorService::class.java).setAction(ACTION_STOP), PendingIntent.FLAG_IMMUTABLE,
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(getString(R.string.recording))
            .setContentText(getString(R.string.notification_text, s.steps, s.distanceM))
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(open)
            .addAction(0, getString(R.string.stop), stop)
            .build()
    }

    override fun onDestroy() {
        sensorManager.unregisterListener(this)
        sensorThread?.quitSafely()
        wakeLock?.takeIf { it.isHeld }?.release()
        super.onDestroy()
    }

    companion object {
        private const val TAG = "SensorService"
        private const val CHANNEL_ID = "recording"
        private const val NOTIFICATION_ID = 1
        private const val SAMPLING_PERIOD_US = 20_000 // 50 Hz

        const val ACTION_START = "com.wafindor.app.START"
        const val ACTION_STOP = "com.wafindor.app.STOP"
        const val EXTRA_URL = "url"
        const val EXTRA_KEY = "key"
        const val EXTRA_NAME = "name"
        const val EXTRA_K = "k"

        fun start(context: Context, url: String, key: String, name: String?, k: Double) {
            val i = Intent(context, SensorService::class.java)
                .setAction(ACTION_START)
                .putExtra(EXTRA_URL, url)
                .putExtra(EXTRA_KEY, key)
                .putExtra(EXTRA_NAME, name)
                .putExtra(EXTRA_K, k)
            context.startForegroundService(i)
        }

        fun stop(context: Context) {
            context.startService(Intent(context, SensorService::class.java).setAction(ACTION_STOP))
        }
    }
}
