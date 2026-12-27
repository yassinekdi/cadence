package cadence.phone

import android.content.Context
import cadence.rules.Heard
import cadence.rules.Sentence
import org.json.JSONArray
import java.io.File

/** TinyASR: one session per language, both fed with the same audio. All calls from one thread. */
class Tiny(context: Context) {
    class Word(val text: String, val start: Double, val end: Double)

    /** The words of the current sentence. Those in [open] can still change. */
    class Text {
        var done = emptyList<Word>()
        var open = emptyList<Word>()
        /** Audio time of the last sign of speech. */
        var spoke = 0.0
        /** Words that start before this time belong to a sentence that is over, even if they still change. */
        private var from = 0.0
        val words get() = (done + open).filter { it.start >= from }

        fun clear() {
            from = spoke   // not the end of the last word: its times still move when it changes
            done = emptyList()
        }
    }

    private val models: List<Long>
    private var sessions = emptyList<Long>()
    private var level = Level()
    var texts = LANGUAGES.map { Text() }; private set

    init {
        val threads = pin()
        // TinyASR reads real files, not files inside the app package
        val files = listOf("fr-de.tzf", "en-ru-uk.tzf", "silero_vad.onnx").map { name ->
            File(context.filesDir, name).also { file ->
                val size = context.assets.openFd(name).use { it.length }
                if (file.length() != size) context.assets.open(name).use { from -> file.outputStream().use { from.copyTo(it) } }
            }.path
        }
        models = LANGUAGES.indices.map { load(files[it], files[2], threads.coerceAtLeast(1)) }
    }

    fun start() {
        sessions = LANGUAGES.indices.map { open(models[it], LANGUAGES[it]) }
        texts = LANGUAGES.map { Text() }
        level = Level()
    }

    fun stop() { sessions.forEach(::close); sessions = emptyList() }

    /** [time]: seconds of audio so far, this piece included. True if a text changed. */
    fun feed(audio: FloatArray, time: Double): Boolean {
        var changed = false
        level.hear(audio)
        sessions.forEachIndexed { i, session ->
            val text = texts[i]
            val before = text.words.map { it.text }
            val events = JSONArray(String(push(session, audio), Charsets.UTF_8))
            for (e in 0 until events.length()) {
                val event = events.getJSONObject(e)
                when (event.getString("type")) {
                    "commit" -> { text.done += words(event.getJSONArray("words")); text.open = emptyList() }
                    "partial" -> {
                        text.open = words(event.getJSONArray("open")) + words(event.getJSONArray("tail"))
                        if (text.open.isNotEmpty()) text.spoke = time
                    }
                }
            }
            changed = changed || before != text.words.map { it.text }
        }
        return changed
    }

    /** TinyASR writes every 0.64 s while someone talks (D81), so 0.5 s without a new text is a pause only if it got quieter. */
    fun heard(time: Double) = texts.map { t ->
        val still = time - t.spoke
        Heard(t.words.map { it.text }, still >= LONG_PAUSE || still >= Sentence.PAUSE && level.quiet)
    }

    /** Compares the last 0.3 s with the loudest sound of the last seconds. */
    private class Level {
        private var now = 0f
        private var loudest = 0f
        val quiet get() = now < loudest / 16   // 12 dB
        fun hear(audio: FloatArray) {
            var power = 0f
            for (a in audio) power += a * a
            now += (power / audio.size - now) * 0.12f      // 20 ms pieces: mostly the last 0.3 s
            loudest = maxOf(loudest * 0.995f, now)         // halves in about 3 s
        }
    }

    private fun words(a: JSONArray) = (0 until a.length()).flatMap { i ->
        val word = a.getJSONObject(i)
        word.getString("text").split(" ", "\n").filter { it.isNotEmpty() }.map { Word(it, word.getDouble("start"), word.getDouble("end")) }
    }

    companion object {
        val LANGUAGES = listOf("fr", "en")
        /** Seconds without a new text that are a pause even with noise around. */
        const val LONG_PAUSE = 0.8
        init { System.loadLibrary("tiny") }
        @JvmStatic private external fun pin(): Int
        @JvmStatic private external fun load(model: String, vad: String, threads: Int): Long
        @JvmStatic private external fun open(models: Long, language: String): Long
        @JvmStatic private external fun push(session: Long, audio: FloatArray): ByteArray
        @JvmStatic private external fun close(session: Long)
    }
}
