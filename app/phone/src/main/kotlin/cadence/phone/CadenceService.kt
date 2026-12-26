package cadence.phone

import android.Manifest.permission.RECORD_AUDIO
import android.accessibilityservice.AccessibilityService
import android.content.*
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.util.Log
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import cadence.rules.*
import java.io.File

/** Shows the bubble above every app, listens when it is tapped, and runs the commands. */
class CadenceService : AccessibilityService() {
    private var display: Display? = null
    private var listener: Listener? = null
    private lateinit var apps: Apps
    private var listening = false

    private val screenOff = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) { listener?.stop("locked") }   // never while locked (D32)
    }
    /** Tests: hears a file of the app's folder instead of the microphone. Only adb can send this (DUMP permission). */
    private val play = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) { if (!listening) start(File(getExternalFilesDir(null), i.getStringExtra("file")!!)) }
    }

    override fun onServiceConnected() {
        on = true
        apps = Apps(this)
        listener = Listener(this, apps, ::run, ::look) { mainExecutor.execute { listening = false; display?.listening(false) } }
        display = Display(this) { if (listening) listener?.stop("tapped") else start() }
        registerReceiver(screenOff, IntentFilter(Intent.ACTION_SCREEN_OFF))
        registerReceiver(play, IntentFilter("cadence.PLAY"), "android.permission.DUMP", null, RECEIVER_EXPORTED)
    }

    private fun start(recording: File? = null) {
        if (recording == null && checkSelfPermission(RECORD_AUDIO) != PERMISSION_GRANTED) {
            startActivity(Intent(this, SetupActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
            return
        }
        listening = true
        display?.listening(true)
        listener?.start(recording)
    }

    /** Null when the screen can't be read. */
    private fun look(): OnScreen? {
        val root = rootInActiveWindow ?: return null
        fun secret(n: AccessibilityNodeInfo): Boolean = n.isPassword || (0 until n.childCount).any { i -> n.getChild(i)?.let(::secret) == true }
        return OnScreen(root.packageName?.toString(), secret(root))
    }

    /** On the listening thread. "stop" is handled by the listener. */
    private fun run(step: Step) {
        val answer = step.answer
        when (answer.action) {
            "open_app" -> try { apps.open(answer.app!!) } catch (e: Exception) { Log.e("Cadence", "Could not open the app", e) }
            "go_back" -> performGlobalAction(GLOBAL_ACTION_BACK)
            "go_home" -> performGlobalAction(GLOBAL_ACTION_HOME)
        }
        if (answer.reason == "app_not_found") {
            val french = Tiny.LANGUAGES[step.language] == "fr"
            mainExecutor.execute { display?.say((if (french) "Application introuvable : " else "App not found: ") + answer.name) }
        }
    }

    override fun onUnbind(intent: Intent?): Boolean {
        on = false
        if (display != null) { unregisterReceiver(screenOff); unregisterReceiver(play) }
        listener?.close(); display?.remove(); listener = null; display = null
        return super.onUnbind(intent)
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent) {}
    override fun onInterrupt() {}

    companion object { @Volatile var on = false; private set }
}
