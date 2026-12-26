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
    }

    fun stop() { sessions.forEach(::close); sessions = emptyList() }

    /** [time]: seconds of audio so far, this piece included. True if a text changed. */
    fun feed(audio: FloatArray, time: Double): Boolean {
        var changed = false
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

    fun heard(time: Double) = texts.map { t -> Heard(t.words.map { it.text }, time - t.spoke >= Sentence.PAUSE) }

    private fun words(a: JSONArray) = (0 until a.length()).flatMap { i ->
        val word = a.getJSONObject(i)
        word.getString("text").split(" ", "\n").filter { it.isNotEmpty() }.map { Word(it, word.getDouble("start"), word.getDouble("end")) }
    }

    companion object {
        val LANGUAGES = listOf("fr", "en")
        init { System.loadLibrary("tiny") }
        @JvmStatic private external fun pin(): Int
        @JvmStatic private external fun load(model: String, vad: String, threads: Int): Long
        @JvmStatic private external fun open(models: Long, language: String): Long
        @JvmStatic private external fun push(session: Long, audio: FloatArray): ByteArray
        @JvmStatic private external fun close(session: Long)
    }
}
