package lk.trd.smartpos.scanner

import android.content.Context
import android.content.SharedPreferences
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import java.util.UUID
import java.util.concurrent.TimeUnit

/**
 * One shared WebSocket connection to the TRD Smart POS server running on the Windows PC.
 * - authenticates with the pairing token from the QR code
 * - reconnects automatically (Wi-Fi drop, PC restart) with a growing delay
 * - protects against duplicate scans
 */
object PosConnection {

    enum class State { DISCONNECTED, CONNECTING, CONNECTED }
    enum class Submit { SENT, DUPLICATE, NOT_CONNECTED, EMPTY }

    interface Listener {
        fun onState(state: State, message: String)
        fun onResult(barcode: String, found: Boolean, name: String, price: Double, message: String)
    }

    private val main = Handler(Looper.getMainLooper())
    private val client = OkHttpClient.Builder()
        .pingInterval(15, TimeUnit.SECONDS)
        .connectTimeout(5, TimeUnit.SECONDS)
        .build()
    private val listeners = mutableSetOf<Listener>()
    private var prefs: SharedPreferences? = null

    private var socket: WebSocket? = null
    private var generation = 0
    private var wantConnected = false
    private var retryDelay = 1500L
    private var lastCode = ""
    private var lastSeen = 0L

    var state = State.DISCONNECTED
        private set
    var message = "Not connected"
        private set
    var host = ""
        private set
    var port = 0
        private set
    private var token = ""
    private var deviceId = ""

    val isPaired: Boolean get() = host.isNotEmpty() && token.isNotEmpty()
    val wantsConnection: Boolean get() = wantConnected

    private val retryRunnable = Runnable {
        if (wantConnected && state != State.CONNECTED) connect()
    }

    fun init(context: Context) {
        if (prefs != null) return
        val p = context.applicationContext.getSharedPreferences("trd_scanner", Context.MODE_PRIVATE)
        prefs = p
        ScanHistory.init(context)
        host = p.getString("host", "") ?: ""
        port = p.getInt("port", 0)
        token = p.getString("token", "") ?: ""
        deviceId = p.getString("device_id", null) ?: UUID.randomUUID().toString().also {
            p.edit().putString("device_id", it).apply()
        }
        if (isPaired && p.getBoolean("auto", true)) connect()
    }

    fun addListener(l: Listener) { listeners.add(l) }
    fun removeListener(l: Listener) { listeners.remove(l) }

    private fun setState(s: State, msg: String) {
        state = s
        message = msg
        listeners.toList().forEach { it.onState(s, msg) }
    }

    /** Called after scanning the pairing QR code. */
    fun pair(newHost: String, newPort: Int, newToken: String) {
        host = newHost
        port = newPort
        token = newToken
        prefs?.edit()?.putString("host", host)?.putInt("port", port)?.putString("token", token)?.apply()
        connect()
    }

    fun connect() {
        if (!isPaired) {
            setState(State.DISCONNECTED, "Not paired yet")
            return
        }
        wantConnected = true
        prefs?.edit()?.putBoolean("auto", true)?.apply()
        main.removeCallbacks(retryRunnable)
        socket?.cancel()
        generation++
        val gen = generation
        setState(State.CONNECTING, "Connecting to $host:$port …")
        val request = try {
            Request.Builder().url("http://$host:$port/").build()   // okhttp upgrades to ws via newWebSocket
        } catch (e: IllegalArgumentException) {
            setState(State.DISCONNECTED, "Invalid server address")
            wantConnected = false
            return
        }
        socket = client.newWebSocket(request, object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                val auth = JSONObject()
                    .put("type", "auth")
                    .put("token", token)
                    .put("device_id", deviceId)
                    .put("name", Build.MODEL ?: "Android phone")
                webSocket.send(auth.toString())
            }

            override fun onMessage(webSocket: WebSocket, text: String) {
                main.post { if (gen == generation) handle(webSocket, text) }
            }

            override fun onClosing(webSocket: WebSocket, code: Int, reason: String) {
                webSocket.close(1000, null)
                main.post {
                    if (gen == generation && code in 4001..4003) {
                        wantConnected = false      // POS rejected / replaced / disconnected us on purpose
                        prefs?.edit()?.putBoolean("auto", false)?.apply()
                    }
                }
            }

            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) {
                main.post { if (gen == generation) lost("Disconnected from POS") }
            }

            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) {
                main.post {
                    if (gen == generation) lost("Cannot reach the POS (check Wi-Fi)")
                }
            }
        })
    }

    private fun handle(ws: WebSocket, text: String) {
        val j = try { JSONObject(text) } catch (e: Exception) { return }
        when (j.optString("type")) {
            "auth_ok" -> {
                retryDelay = 1500L
                setState(State.CONNECTED, "Connected to ${j.optString("pos", "TRD Smart POS")}")
            }
            "auth_failed" -> {
                wantConnected = false
                prefs?.edit()?.putBoolean("auto", false)?.apply()
                generation++
                ws.close(1000, null)
                socket = null
                setState(State.DISCONNECTED, "Pairing rejected - scan the QR code again")
            }
            "result" -> {
                val code = j.optString("barcode")
                val found = j.optBoolean("found")
                val name = j.optString("name")
                val price = j.optDouble("price", 0.0)
                val msg = j.optString("message")
                val detail = if (found) "$name  •  ${"%,.2f".format(price)}  •  $msg" else "Product not found"
                ScanHistory.setResult(code, detail)
                listeners.toList().forEach { it.onResult(code, found, name, price, msg) }
            }
        }
    }

    private fun lost(msg: String) {
        socket = null
        if (wantConnected) {
            setState(State.CONNECTING, "$msg - reconnecting …")
            main.removeCallbacks(retryRunnable)
            main.postDelayed(retryRunnable, retryDelay)
            retryDelay = minOf(retryDelay * 2, 8000L)
        } else {
            setState(State.DISCONNECTED, msg)
        }
    }

    fun disconnect() {
        wantConnected = false
        prefs?.edit()?.putBoolean("auto", false)?.apply()
        generation++
        main.removeCallbacks(retryRunnable)
        socket?.close(1000, "bye")
        socket = null
        setState(State.DISCONNECTED, "Disconnected")
    }

    /** Sends a barcode to the POS. Camera scans are protected against duplicates for 2.5 s. */
    fun submit(raw: String, fromCamera: Boolean): Submit {
        val code = raw.trim()
        if (code.isEmpty()) return Submit.EMPTY
        val now = SystemClock.elapsedRealtime()
        val window = if (fromCamera) 2500L else 800L
        val duplicate = code == lastCode && now - lastSeen < window
        lastCode = code
        lastSeen = now
        if (duplicate) return Submit.DUPLICATE
        val ws = socket
        val payload = JSONObject().put("type", "scan").put("barcode", code)
            .put("source", if (fromCamera) "camera" else "manual").toString()
        if (state != State.CONNECTED || ws == null || !ws.send(payload)) {
            ScanHistory.add(code, "Not sent - offline")
            return Submit.NOT_CONNECTED
        }
        ScanHistory.add(code, "Sent")
        return Submit.SENT
    }
}
