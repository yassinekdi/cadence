package cadence.phone

import android.content.Context
import android.graphics.*
import android.graphics.drawable.GradientDrawable
import android.os.Handler
import android.os.Looper
import android.view.*
import android.view.WindowManager.LayoutParams.*
import android.widget.ImageView
import android.widget.TextView

/** All that Cadence shows (D69): the bubble, the glow and one short line. Main thread only. */
class Display(private val context: Context, tapped: () -> Unit) {
    private val windows = context.getSystemService(WindowManager::class.java)
    private val main = Handler(Looper.getMainLooper())
    private val settings = context.getSharedPreferences("settings", Context.MODE_PRIVATE)
    private val accent = context.getColor(R.color.accent)
    private fun dp(n: Int) = (n * context.resources.displayMetrics.density).toInt()
    private fun shape(color: Int, radius: Int) = GradientDrawable().apply { setColor(color); cornerRadius = dp(radius).toFloat() }

    private val bubble = ImageView(context).apply {
        setImageResource(R.drawable.mic)
        setPadding(dp(14), dp(14), dp(14), dp(14))
        setOnClickListener { tapped() }
        setOnTouchListener(Drag())
    }
    private val glow = Glow(context, accent, dp(28).toFloat())
    private val line = TextView(context).apply {
        textSize = 20f
        setTextColor(Color.WHITE)
        background = shape(Color.argb(230, 32, 32, 36), 24)
        setPadding(dp(20), dp(12), dp(20), dp(12))
        maxLines = 1
        visibility = View.GONE
    }

    init {
        add(glow, WindowManager.LayoutParams.MATCH_PARENT, MATCH_PARENT, Gravity.CENTER, FLAG_NOT_TOUCHABLE or FLAG_LAYOUT_NO_LIMITS)
        add(line, WRAP_CONTENT, WRAP_CONTENT, Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL, FLAG_NOT_TOUCHABLE, y = dp(96))
        add(bubble, dp(56), dp(56), Gravity.END or Gravity.CENTER_VERTICAL, 0,
            x = settings.getInt("bubble_x", dp(8)), y = settings.getInt("bubble_y", dp(80)))
        listening(false)
    }

    private fun add(view: View, width: Int, height: Int, where: Int, flags: Int, x: Int = 0, y: Int = 0) =
        windows.addView(view, WindowManager.LayoutParams(width, height, x, y, TYPE_ACCESSIBILITY_OVERLAY, flags or FLAG_NOT_FOCUSABLE,
            PixelFormat.TRANSLUCENT).apply { gravity = where; layoutInDisplayCutoutMode = LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS
            if (view === glow) fitInsetsTypes = 0 })

    val onTheLeft get() = (bubble.layoutParams as WindowManager.LayoutParams).x > windows.currentWindowMetrics.bounds.width() / 2

    fun listening(on: Boolean) {
        bubble.background = shape(if (on) accent else Color.argb(170, 60, 60, 66), 28)
        bubble.contentDescription = context.getString(if (on) R.string.stop else R.string.start)
        glow.animate().alpha(if (on) 1f else 0f).setDuration(200).start()
        if (on) line.visibility = View.GONE
    }

    fun say(text: String) {
        line.text = text
        line.visibility = View.VISIBLE
        main.removeCallbacksAndMessages(null)
        main.postDelayed({ line.visibility = View.GONE }, 3000)
    }

    fun remove() { main.removeCallbacksAndMessages(null); listOf(glow, line, bubble).forEach(windows::removeView) }

    /** The bubble follows the finger (D80). A touch that hardly moves is a tap. */
    private inner class Drag : View.OnTouchListener {
        private val slop = ViewConfiguration.get(context).scaledTouchSlop
        private var fromX = 0f; private var fromY = 0f; private var startX = 0; private var startY = 0
        private var moving = false

        override fun onTouch(view: View, event: MotionEvent): Boolean {
            val place = view.layoutParams as WindowManager.LayoutParams
            when (event.actionMasked) {
                MotionEvent.ACTION_DOWN -> { fromX = event.rawX; fromY = event.rawY; startX = place.x; startY = place.y; moving = false }
                MotionEvent.ACTION_MOVE -> {
                    val x = event.rawX - fromX; val y = event.rawY - fromY
                    moving = moving || kotlin.math.hypot(x, y) > slop
                    if (moving) {
                        val screen = windows.currentWindowMetrics.bounds
                        val edge = (screen.height() - view.height) / 2 - dp(48)   // clear of the system bars
                        place.x = (startX - x.toInt()).coerceIn(0, screen.width() - view.width)   // counted from the right
                        place.y = (startY + y.toInt()).coerceIn(-edge, edge)
                        windows.updateViewLayout(view, place)
                    }
                }
                MotionEvent.ACTION_UP -> if (moving) settings.edit().putInt("bubble_x", place.x).putInt("bubble_y", place.y).apply() else view.performClick()
            }
            return true
        }
    }

    /** A soft light along the four edges of the screen. */
    private class Glow(context: Context, color: Int, private val size: Float) : View(context) {
        private val from = Color.argb(130, Color.red(color), Color.green(color), Color.blue(color))
        private val paint = Paint()
        override fun onDraw(canvas: Canvas) {
            val w = width.toFloat(); val h = height.toFloat()
            fun edge(x: Float, y: Float, toX: Float, toY: Float, area: RectF) {
                paint.shader = LinearGradient(x, y, toX, toY, from, Color.TRANSPARENT, Shader.TileMode.CLAMP)
                canvas.drawRect(area, paint)
            }
            edge(0f, 0f, size, 0f, RectF(0f, 0f, size, h))
            edge(w, 0f, w - size, 0f, RectF(w - size, 0f, w, h))
            edge(0f, 0f, 0f, size, RectF(0f, 0f, w, size))
            edge(0f, h, 0f, h - size, RectF(0f, h - size, w, h))
        }
    }
}
