package com.nepalpolice.field

import android.app.*
import android.content.Context
import android.content.Intent
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.AudioTrack
import android.media.MediaRecorder
import android.os.IBinder
import android.os.VibrationEffect
import android.os.Vibrator
import android.util.Log
import androidx.core.app.NotificationCompat
import okhttp3.*
import okio.ByteString
import okio.ByteString.Companion.toByteString
import org.json.JSONObject
import java.security.cert.X509Certificate
import java.util.concurrent.atomic.AtomicBoolean
import javax.net.ssl.HostnameVerifier
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManager
import javax.net.ssl.X509TrustManager

/**
 * Headless walkie-talkie engine. Runs as a foreground service so the radio keeps
 * working with the app closed / screen off:
 *   - holds a persistent WebSocket to the command server (self-signed cert OK),
 *   - plays every incoming transmission through an AudioTrack (so you HEAR the net),
 *   - on demand (hardware PTT key via PttKeyService) captures the mic with AudioRecord
 *     and streams raw 16 kHz PCM to the net (so you can TALK without opening the app).
 *
 * The in-app WebView keeps its own WebSocket; the server allows both as the same
 * officer. To avoid double audio, this service mutes playback while the app is in
 * the foreground (the WebView handles it then).
 */
class PttService : Service() {

    private val SR = 16000
    private var ws: WebSocket? = null
    private lateinit var client: OkHttpClient
    private var track: AudioTrack? = null

    private val transmitting = AtomicBoolean(false)
    private var recordThread: Thread? = null

    @Volatile var appForeground = false   // set by MainActivity; mutes playback when true
    @Volatile private var running = true

    override fun onCreate() {
        super.onCreate()
        client = trustAllClient()
        startForeground(NOTIF_ID, notif("Radio standby"))
        connect()
        instance = this
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int = START_STICKY

    // ---- WebSocket -----------------------------------------------------------
    private fun prefs() = getSharedPreferences("NP_PREFS", Context.MODE_PRIVATE)

    private fun connect() {
        val server = (prefs().getString("SERVER_URL", "") ?: "").trimEnd('/')
        val pid = prefs().getString("OFFICER_ID", "") ?: ""
        if (server.isEmpty() || pid.isEmpty()) { reconnectLater(); return }
        val wsUrl = server.replaceFirst("http", "ws") + "/ws/ptt?officer_id=" + pid
        val req = Request.Builder().url(wsUrl).build()
        ws = client.newWebSocket(req, object : WebSocketListener() {
            override fun onMessage(webSocket: WebSocket, text: String) = onCtrl(text)
            override fun onMessage(webSocket: WebSocket, bytes: ByteString) = onAudio(bytes)
            override fun onFailure(webSocket: WebSocket, t: Throwable, r: Response?) { reconnectLater() }
            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) { reconnectLater() }
        })
    }

    private fun reconnectLater() {
        if (!running) return
        ws = null
        android.os.Handler(mainLooper).postDelayed({ if (running && ws == null) connect() }, 3000)
    }

    private fun onCtrl(text: String) {
        try {
            val o = JSONObject(text)
            when (o.optString("type")) {
                "talk_start" -> updateNotif("🔊 ${o.optString("name")} on the radio")
                "talk_end", "floor_release" -> updateNotif("Radio standby")
                "busy" -> { if (transmitting.get()) { stopTransmit(); buzz() } }
            }
        } catch (_: Exception) {}
    }

    // ---- playback (hear the net) --------------------------------------------
    private fun onAudio(bytes: ByteString) {
        if (appForeground) return            // WebView is playing it; don't double up
        if (transmitting.get()) return       // half-duplex: not while we talk
        try {
            val t = track ?: newTrack().also { track = it; it.play() }
            val b = bytes.toByteArray()
            t.write(b, 0, b.size)
        } catch (e: Exception) { Log.e(TAG, "play: $e") }
    }

    private fun newTrack(): AudioTrack {
        val min = AudioTrack.getMinBufferSize(SR, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
        return AudioTrack(
            AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_VOICE_COMMUNICATION)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build(),
            AudioFormat.Builder().setSampleRate(SR).setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
                .setEncoding(AudioFormat.ENCODING_PCM_16BIT).build(),
            maxOf(min, SR), AudioTrack.MODE_STREAM, AudioManager.AUDIO_SESSION_ID_GENERATE
        )
    }

    // ---- transmit (talk) -----------------------------------------------------
    fun startTransmit() {
        if (!transmitting.compareAndSet(false, true)) return
        val w = ws
        if (w == null) { transmitting.set(false); return }
        w.send(JSONObject().put("type", "talk_start").toString())
        buzz(40)
        updateNotif("● Transmitting…")
        recordThread = Thread { recordLoop(w) }.also { it.start() }
    }

    fun stopTransmit() {
        if (!transmitting.compareAndSet(true, false)) return
        try { ws?.send(JSONObject().put("type", "talk_end").toString()) } catch (_: Exception) {}
        recordThread = null
        updateNotif("Radio standby")
    }

    fun isTransmitting() = transmitting.get()

    private fun recordLoop(w: WebSocket) {
        val min = AudioRecord.getMinBufferSize(SR, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val rec = try {
            AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, SR,
                AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, maxOf(min, SR))
        } catch (e: SecurityException) { transmitting.set(false); return }
        val buf = ByteArray(1280)   // 640 samples @16k ≈ 40 ms
        try {
            rec.startRecording()
            while (transmitting.get()) {
                val n = rec.read(buf, 0, buf.size)
                if (n > 0) {
                    val frame = if (n == buf.size) buf else buf.copyOf(n)
                    try { w.send(frame.toByteString()) } catch (e: Exception) { break }
                }
            }
        } catch (e: Exception) {
            Log.e(TAG, "record: $e")
        } finally {
            try { rec.stop() } catch (_: Exception) {}
            rec.release()
        }
    }

    private fun buzz(ms: Long = 30) {
        try {
            val v = getSystemService(Context.VIBRATOR_SERVICE) as Vibrator
            if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.O)
                v.vibrate(VibrationEffect.createOneShot(ms, VibrationEffect.DEFAULT_AMPLITUDE))
            else @Suppress("DEPRECATION") v.vibrate(ms)
        } catch (_: Exception) {}
    }

    // ---- foreground notification --------------------------------------------
    private fun notif(text: String): Notification {
        val ch = "ptt_channel"
        if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.O) {
            val c = NotificationChannel(ch, "Radio", NotificationManager.IMPORTANCE_LOW)
            getSystemService(NotificationManager::class.java).createNotificationChannel(c)
        }
        val tap = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        return NotificationCompat.Builder(this, ch)
            .setContentTitle("Nepal Police Radio").setContentText(text)
            .setSmallIcon(android.R.drawable.ic_btn_speak_now).setOngoing(true)
            .setContentIntent(tap).build()
    }

    private fun updateNotif(text: String) {
        try { getSystemService(NotificationManager::class.java).notify(NOTIF_ID, notif(text)) } catch (_: Exception) {}
    }

    private fun trustAllClient(): OkHttpClient {
        return try {
            val tm = arrayOf<TrustManager>(object : X509TrustManager {
                override fun checkClientTrusted(c: Array<out X509Certificate>?, a: String?) {}
                override fun checkServerTrusted(c: Array<out X509Certificate>?, a: String?) {}
                override fun getAcceptedIssuers() = arrayOf<X509Certificate>()
            })
            val ssl = SSLContext.getInstance("TLS").apply { init(null, tm, java.security.SecureRandom()) }
            OkHttpClient.Builder()
                .sslSocketFactory(ssl.socketFactory, tm[0] as X509TrustManager)
                .hostnameVerifier(HostnameVerifier { _, _ -> true })
                .pingInterval(20, java.util.concurrent.TimeUnit.SECONDS)
                .build()
        } catch (e: Exception) { OkHttpClient() }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        super.onDestroy()
        running = false
        stopTransmit()
        try { ws?.close(1000, "bye") } catch (_: Exception) {}
        try { track?.release() } catch (_: Exception) {}
        if (instance === this) instance = null
    }

    companion object {
        private const val TAG = "PttService"
        private const val NOTIF_ID = 207
        @Volatile var instance: PttService? = null
    }
}
