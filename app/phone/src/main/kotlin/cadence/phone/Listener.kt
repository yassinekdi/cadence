package cadence.phone

import android.annotation.SuppressLint
import android.content.Context
import android.media.*
import android.os.SystemClock
import android.util.Log
import cadence.rules.*
import org.json.JSONObject
import java.io.File
import java.util.concurrent.Executors
import kotlin.math.min

/** Microphone, then TinyASR, then the rules, on one thread. [run] runs a step, [look] tells what is on screen,
 * [ended] is told when listening stops. */
class Listener(private val context: Context, private val apps: Apps, private val run: (Step) -> Unit,
    private val look: () -> OnScreen?, private val ended: () -> Unit) {
    private val worker = Executors.newSingleThreadExecutor()
    private var loaded: Tiny? = null
    private val tiny get() = loaded!!
    private val files = context.getExternalFilesDir(null)
    /** Null when nothing may be saved (D74). */
    private var saver: Saver? = null
    @Volatile private var listening = false
    @Volatile private var ending = ""

    init { load(); worker.execute { apps.load() } }

    /** Loads the chosen language, if it is not already. After the current listening, never during. */
    fun load() = worker.execute {
        val language = Language.chosen(context)
        if (loaded?.language != language) {
            loaded?.unload()   // first: both at once would take twice the memory
            loaded = null
            loaded = Tiny(context, language)
        }
    }

    /** [recording]: a WAV file to hear instead of the microphone, for tests. */
    fun start(recording: File? = null) {
        listening = true
        ending = "sound ended"
        // Opened now, so that nothing said while the models load is lost
        val source = if (recording == null) Microphone() else Recording(recording)
        worker.execute {
            // A test recording is always saved, apart from what the user says
            saver = if (recording != null) Saver(File(files, "test"), look) else if (Saver.agreed(context)) Saver(File(files, "collected"), look) else null
            try { listen(source) } catch (e: Exception) { Log.e("Cadence", "Listening failed", e) }
            source.close()
            saver?.close()
            saver = null
            listening = false
            ended()
            apps.load()   // ready for next time, with any new app
        }
    }

    /** [why]: for the log. */
    fun stop(why: String) { ending = why; listening = false }
    fun close() { stop("service off"); worker.shutdown() }

    /** A step that ran. Times in ms since the phone started. [waited]: ms of silence that it needed. */
    private class Ran(val step: Step, val waited: Double, val recognized: Double, val decided: Double, val acted: Double)

    private fun listen(source: Source) {
        val sentence = Sentence(setOf("open_app", "go_back", "go_home", "scroll_down", "scroll_up", "stop"))
        val piece = FloatArray(PIECE)
        val ran = mutableListOf<Ran>()
        var samples = 0L
        var lastCommand = 0.0
        /** When the audio started. The smallest value is the right one: the others include waiting. */
        var origin = Double.MAX_VALUE
        var wasPaused = listOf(false)
        var tries = 0
        /** Computing time since the last text, to know what makes the phone late. */
        var speechMs = 0.0
        tiny.start()
        write("start", "language" to tiny.language, "apps" to JSONObject(apps.list.associate { it.name to it.also }))
        try {
            while (listening && source.read(piece)) {
                samples += PIECE
                val time = samples / 16000.0
                saver?.hear(piece)
                origin = min(origin, now() - time * 1000)
                val before = now()
                val changed = tiny.feed(piece, time)
                speechMs += now() - before
                val heard = tiny.hearing.heard(time)
                val paused = heard.map { it.paused }
                if (changed || paused != wasPaused) {
                    val recognized = now()
                    val steps = sentence.hear(heard, apps.list)
                    val decided = now()
                    if (changed) {
                        write("text", "at" to time, "late_ms" to recognized - origin - time * 1000, "speech_ms" to speechMs,
                            "rules_ms" to decided - recognized, *texts(heard[0].words))
                        speechMs = 0.0
                    }
                    if (sentence.tries > tries) lastCommand = time   // a missed command also counts (D79)
                    tries = sentence.tries
                    for (step in steps) {
                        run(step)
                        val waited = if (step.paused) (time - tiny.hearing.texts[step.language].spoke) * 1000 else 0.0
                        ran += Ran(step, waited, recognized, decided, now())
                        if (step.answer.out == Out.ACT) lastCommand = time
                        if (step.answer.action == "stop") { ending = "stop said"; return }
                    }
                    wasPaused = paused
                }
                if (tiny.hearing.isOver(time, sentence.kept)) {
                    report(ran, origin)
                    write("over", "at" to time)
                    saver?.sentenceOver()
                    sentence.end()
                    tries = 0
                    tiny.hearing.clear()
                }
                // Not in the middle of a sentence, unless the talk goes on (D79)
                if (time - lastCommand > if (paused.all { it }) QUIET else QUIET + 10) { ending = "no command"; return }
            }
        } finally {
            report(ran, origin)
            write("end", "why" to ending)
            tiny.stop()
        }
    }

    /** Written at the end of the sentence, because the times of the words are only right once they are final. */
    private fun report(ran: MutableList<Ran>, origin: Double) {
        for (r in ran) {
            val s = r.step
            val spoken = tiny.hearing.texts[s.language].words.getOrNull(s.words - 1)?.let { origin + it.end * 1000 }
            write("step", "answer" to (s.answer.action ?: s.answer.reason), "name" to (s.answer.app ?: s.answer.name), "heard" to s.answer.heard,
                "language" to tiny.language, "at_pause" to s.paused, "waited_ms" to r.waited,
                "word_to_text_ms" to spoken?.let { r.recognized - it }, "text_to_decision_ms" to r.decided - r.recognized,
                "decision_to_action_ms" to r.acted - r.decided, "total_ms" to spoken?.let { r.acted - it })
        }
        ran.clear()
    }

    /** Both languages, as in the sessions saved before D95. The one that is not used stays empty. */
    private fun texts(words: List<String>) = Tiny.LANGUAGES.map { it to if (it == tiny.language) words.joinToString(" ") else "" }.toTypedArray()

    private fun now() = SystemClock.elapsedRealtimeNanos() / 1e6

    private fun write(type: String, vararg values: Pair<String, Any?>) {
        val line = JSONObject().put("type", type)
        for ((name, value) in values) line.put(name, if (value is Double) Math.round(value * 100) / 100.0 else value ?: JSONObject.NULL)
        saver?.write(line, always = type in setOf("start", "over", "end"))
    }

    private interface Source { fun read(piece: FloatArray): Boolean; fun close() }

    @SuppressLint("MissingPermission")   // the service checks it before starting
    private class Microphone : Source {
        val record = AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION, 16000, AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_FLOAT, 16000 * 4 * 10).apply { startRecording() }   // 10 s, in case the phone is late
        override fun read(piece: FloatArray) = record.read(piece, 0, piece.size, AudioRecord.READ_BLOCKING) == piece.size
        override fun close() = record.release()
    }

    /** Played at normal speed, then 3 s of silence. */
    private class Recording(file: File) : Source {
        val bytes = file.readBytes()
        val size = (bytes.size - 44) / 2
        var position = 0
        var start = 0L
        override fun read(piece: FloatArray): Boolean {
            if (start == 0L) start = SystemClock.elapsedRealtime()
            if (position >= size + 3 * 16000) return false
            for (i in piece.indices) {
                val at = 44 + 2 * (position + i)
                piece[i] = if (at + 1 < bytes.size) ((bytes[at + 1].toInt() shl 8) or (bytes[at].toInt() and 255)) / 32768f else 0f
            }
            position += piece.size
            SystemClock.sleep((start + position / 16 - SystemClock.elapsedRealtime()).coerceAtLeast(0))
            return true
        }
        override fun close() {}
    }

    companion object {
        const val PIECE = 320   // 20 ms
        /** Seconds without a command before listening stops (D26). */
        const val QUIET = 15.0
    }
}
