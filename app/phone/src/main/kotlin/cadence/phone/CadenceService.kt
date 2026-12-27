package cadence.phone

import android.Manifest.permission.RECORD_AUDIO
import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.GestureDescription
import android.content.*
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.graphics.Path
import android.util.Log
import android.view.WindowManager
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
    /** Kept here: Android forgets a listener that nobody holds. */
    private val changed = SharedPreferences.OnSharedPreferenceChangeListener { _, key -> if (key == Language.KEY) listener?.load() }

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
        Language.settings(this).registerOnSharedPreferenceChangeListener(changed)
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

    /** As a finger would do it, so that it works in every app. Away from the bubble, which would catch the finger. */
    private fun scroll(down: Boolean) {
        val screen = getSystemService(WindowManager::class.java).maximumWindowMetrics.bounds
        val x = screen.width() * if (display?.onTheLeft == true) 0.7f else 0.3f
        val low = screen.height() * 0.7f; val high = screen.height() * 0.3f
        val path = Path().apply { moveTo(x, if (down) low else high); lineTo(x, if (down) high else low) }
        dispatchGesture(GestureDescription.Builder().addStroke(GestureDescription.StrokeDescription(path, 0, 250)).build(), null, null)
    }

    /** On the listening thread. "stop" is handled by the listener. */
    private fun run(step: Step) {
        val answer = step.answer
        when (answer.action) {
            "open_app" -> try { apps.open(answer.app!!) } catch (e: Exception) { Log.e("Cadence", "Could not open the app", e) }
            "go_back" -> performGlobalAction(GLOBAL_ACTION_BACK)
            "go_home" -> performGlobalAction(GLOBAL_ACTION_HOME)
            "scroll_down" -> scroll(down = true)
            "scroll_up" -> scroll(down = false)
        }
        val line = when {
            answer.reason == "app_not_found" -> Language.texts(this).getString(R.string.app_not_found, answer.name)
            answer.heard != null -> "${answer.heard} → ${answer.app}"   // corrected (D96)
            else -> return
        }
        mainExecutor.execute { display?.say(line) }
    }

    override fun onUnbind(intent: Intent?): Boolean {
        on = false
        if (display != null) { unregisterReceiver(screenOff); unregisterReceiver(play) }
        Language.settings(this).unregisterOnSharedPreferenceChangeListener(changed)
        listener?.close(); display?.remove(); listener = null; display = null
        return super.onUnbind(intent)
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent) {}
    override fun onInterrupt() {}

    companion object { @Volatile var on = false; private set }
}
