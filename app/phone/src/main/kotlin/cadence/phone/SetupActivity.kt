package cadence.phone

import android.Manifest.permission.RECORD_AUDIO
import android.app.Activity
import android.content.Intent
import android.content.pm.PackageManager.PERMISSION_GRANTED
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.view.Gravity
import android.widget.*

/** The permissions, each with its button, and the commands (D34). */
class SetupActivity : Activity() {
    private var asked = false

    override fun onCreate(state: Bundle?) { super.onCreate(state); actionBar?.hide() }
    override fun onResume() { super.onResume(); show() }
    override fun onRequestPermissionsResult(code: Int, names: Array<String>, results: IntArray) = show()

    private fun show() {
        val space = (24 * resources.displayMetrics.density).toInt()
        val page = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(space, space * 3, space, space) }
        page.addView(text(R.string.app_name, 32f))
        page.addView(row(R.string.microphone, checkSelfPermission(RECORD_AUDIO) == PERMISSION_GRANTED) {
            // After two refusals Android no longer asks: only its settings can allow it
            if (asked && !shouldShowRequestPermissionRationale(RECORD_AUDIO))
                startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null)))
            else requestPermissions(arrayOf(RECORD_AUDIO), 0)
            asked = true
        })
        page.addView(row(R.string.accessibility, CadenceService.on) { startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)) })
        if (BuildConfig.COLLECT) {
            page.addView(Switch(this).apply {
                setText(R.string.improve)
                setTextAppearance(android.R.style.TextAppearance_DeviceDefault_Large)
                textSize = 20f
                setPadding(0, space * 2, 0, space / 2)
                isChecked = Saver.agreed(context)
                setOnCheckedChangeListener { _, on -> Saver.agree(context, on) }
            })
            page.addView(text(R.string.improve_how, 16f))
        }
        page.addView(text(R.string.how, 20f).apply { setPadding(0, space * 2, 0, space / 2) })
        page.addView(text(R.string.commands, 24f))
        setContentView(ScrollView(this).apply { addView(page) })
    }

    private fun text(id: Int, size: Float) = TextView(this).apply {
        setTextAppearance(android.R.style.TextAppearance_DeviceDefault_Large)   // the darkest text
        setText(id)
        textSize = size
    }

    private fun row(name: Int, allowed: Boolean, ask: () -> Unit) = LinearLayout(this).apply {
        gravity = Gravity.CENTER_VERTICAL
        minimumHeight = (72 * resources.displayMetrics.density).toInt()
        addView(text(name, 20f), LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
        addView(if (allowed) text(R.string.allowed, 18f) else Button(context).apply { setText(R.string.allow); textSize = 18f; setOnClickListener { ask() } })
    }
}
