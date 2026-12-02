package lk.trd.smartpos.scanner

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.ColorStateList
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.util.Size
import android.view.WindowManager
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.camera.core.Camera
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageAnalysis
import androidx.camera.core.ImageProxy
import androidx.camera.core.Preview
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.core.content.ContextCompat
import com.google.mlkit.vision.barcode.BarcodeScannerOptions
import com.google.mlkit.vision.barcode.BarcodeScanning
import com.google.mlkit.vision.barcode.common.Barcode
import com.google.mlkit.vision.common.InputImage
import lk.trd.smartpos.scanner.databinding.ActivityScanBinding
import org.json.JSONObject
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

/** Camera screen. EXTRA_PAIR = true: scan the POS pairing QR. Otherwise scan product barcodes. */
class ScanActivity : AppCompatActivity(), PosConnection.Listener {

    companion object {
        const val EXTRA_PAIR = "pair"
    }

    private lateinit var b: ActivityScanBinding
    private lateinit var executor: ExecutorService
    private var camera: Camera? = null
    private var torchOn = false
    private var pairMode = false
    private var finished = false
    private var lastWarn = 0L

    private val scanner by lazy {
        val formats = if (pairMode) intArrayOf(Barcode.FORMAT_QR_CODE) else intArrayOf(
            Barcode.FORMAT_EAN_13, Barcode.FORMAT_EAN_8, Barcode.FORMAT_UPC_A, Barcode.FORMAT_UPC_E,
            Barcode.FORMAT_CODE_128, Barcode.FORMAT_CODE_39, Barcode.FORMAT_QR_CODE
        )
        val first = formats[0]
        val rest = formats.drop(1).toIntArray()
        BarcodeScanning.getClient(BarcodeScannerOptions.Builder().setBarcodeFormats(first, *rest).build())
    }

    private val permission = registerForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        if (ok) startCamera() else showPermissionDenied()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        b = ActivityScanBinding.inflate(layoutInflater)
        setContentView(b.root)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        PosConnection.init(this)
        pairMode = intent.getBooleanExtra(EXTRA_PAIR, false)
        executor = Executors.newSingleThreadExecutor()

        b.tvHint.text = if (pairMode) "Scan the QR code shown on the POS" else "Point the camera at a barcode"
        b.btnClose.setOnClickListener { finish() }
        b.btnTorch.setOnClickListener { toggleTorch() }
        if (pairMode) {
            b.tvLast.text = "Pair with POS"
            b.tvResult.text = "POS: Scanners page → QR code"
        }

        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            startCamera()
        } else {
            permission.launch(Manifest.permission.CAMERA)
        }
    }

    override fun onStart() {
        super.onStart()
        PosConnection.addListener(this)
        renderConnection()
    }

    override fun onStop() {
        PosConnection.removeListener(this)
        super.onStop()
    }

    override fun onDestroy() {
        executor.shutdown()
        try { scanner.close() } catch (e: Exception) { /* ignore */ }
        super.onDestroy()
    }

    // ------------------------------------------------------------- camera
    private fun startCamera() {
        val future = ProcessCameraProvider.getInstance(this)
        future.addListener({
            try {
                val provider = future.get()
                val preview = Preview.Builder().build().also { it.setSurfaceProvider(b.previewView.surfaceProvider) }
                @Suppress("DEPRECATION")
                val analysis = ImageAnalysis.Builder()
                    .setTargetResolution(Size(1280, 720))
                    .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                    .build()
                analysis.setAnalyzer(executor) { proxy -> analyze(proxy) }
                provider.unbindAll()
                camera = provider.bindToLifecycle(this, CameraSelector.DEFAULT_BACK_CAMERA, preview, analysis)
                if (camera?.cameraInfo?.hasFlashUnit() != true) {
                    b.btnTorch.isEnabled = false
                    b.btnTorch.text = "No flash"
                }
            } catch (e: Exception) {
                Toast.makeText(this, "Camera error: ${e.message}", Toast.LENGTH_LONG).show()
            }
        }, ContextCompat.getMainExecutor(this))
    }

    @androidx.annotation.OptIn(androidx.camera.core.ExperimentalGetImage::class)
    private fun analyze(proxy: ImageProxy) {
        val media = proxy.image
        if (media == null || finished) {
            proxy.close()
            return
        }
        val input = InputImage.fromMediaImage(media, proxy.imageInfo.rotationDegrees)
        scanner.process(input)
            .addOnSuccessListener { codes ->
                codes.firstOrNull { !it.rawValue.isNullOrBlank() }?.rawValue?.let { onCode(it) }
            }
            .addOnCompleteListener { proxy.close() }
    }

    private fun toggleTorch() {
        val cam = camera ?: return
        torchOn = !torchOn
        cam.cameraControl.enableTorch(torchOn)
        b.btnTorch.text = if (torchOn) "Flash: ON" else "Flash: OFF"
    }

    private fun showPermissionDenied() {
        b.tvHint.text = "Camera permission is required to scan"
        b.btnTorch.text = "Open settings"
        b.btnTorch.setOnClickListener {
            startActivity(
                Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null))
            )
        }
    }

    // --------------------------------------------------------------- codes
    private fun onCode(raw: String) {
        if (finished) return
        if (pairMode) handlePairing(raw) else handleProduct(raw)
    }

    private fun handlePairing(raw: String) {
        try {
            val j = JSONObject(raw)
            require(j.optString("app") == "TRD-POS")
            val host = j.getString("host")
            val port = j.getInt("port")
            val token = j.getString("token")
            finished = true
            vibrateShort(120)
            PosConnection.pair(host, port, token)
            Toast.makeText(this, "Paired with POS at $host", Toast.LENGTH_LONG).show()
            finish()
        } catch (e: Exception) {
            val now = System.currentTimeMillis()
            if (now - lastWarn > 2500) {
                lastWarn = now
                b.tvResult.text = "That is not a TRD POS pairing QR code"
            }
        }
    }

    private fun handleProduct(code: String) {
        when (PosConnection.submit(code, fromCamera = true)) {
            PosConnection.Submit.SENT -> {
                vibrateShort()
                b.tvLast.text = code
                b.tvResult.text = "Sent to POS …"
            }
            PosConnection.Submit.NOT_CONNECTED -> {
                b.tvLast.text = code
                b.tvResult.text = "Not connected - reconnecting. This scan was NOT sent."
            }
            else -> Unit   // duplicate or empty: ignore silently
        }
    }

    // ------------------------------------------------------------ listener
    private fun renderConnection() {
        val state = PosConnection.state
        val color = when (state) {
            PosConnection.State.CONNECTED -> R.color.green
            PosConnection.State.CONNECTING -> R.color.orange
            PosConnection.State.DISCONNECTED -> R.color.red
        }
        b.dot.backgroundTintList = ColorStateList.valueOf(ContextCompat.getColor(this, color))
        b.tvConn.text = PosConnection.message
    }

    override fun onState(state: PosConnection.State, message: String) = renderConnection()

    override fun onResult(barcode: String, found: Boolean, name: String, price: Double, message: String) {
        if (pairMode) return
        if (found) {
            b.tvResult.text = "✓ $name  •  ${"%,.2f".format(price)}  •  $message"
        } else {
            vibrateShort(250)
            b.tvResult.text = "✗ Product not found in POS"
        }
    }
}
