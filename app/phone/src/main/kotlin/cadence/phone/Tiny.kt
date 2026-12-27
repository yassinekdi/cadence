package cadence.phone

import android.content.Context
import cadence.rules.Hearing
import cadence.rules.Spoken
import org.json.JSONArray
import java.io.File

/** TinyASR in one language: two models at once are too slow (D95). All calls from one thread. */
class Tiny(context: Context, val language: String) {
    private val model: Long
    private var session = 0L
    var hearing = Hearing(1); private set

    init {
        val threads = pin()
        // TinyASR reads real files, not files inside the app package
        val files = listOf(FILES.getValue(language), "silero_vad.onnx").map { name ->
            File(context.filesDir, name).also { file ->
                val size = context.assets.openFd(name).use { it.length }
                if (file.length() != size) context.assets.open(name).use { from -> file.outputStream().use { from.copyTo(it) } }
            }.path
        }
        model = load(files[0], files[1], threads.coerceAtLeast(1))
    }

    fun start() {
        session = open(model, language)
        hearing = Hearing(1)
    }

    fun stop() { if (session != 0L) close(session); session = 0L }

    /** Frees the memory. Nothing can be called after. */
    fun unload() { stop(); unload(model) }

    /** [time]: seconds of audio so far, this piece included. True if a text changed. */
    fun feed(audio: FloatArray, time: Double): Boolean {
        hearing.hear(audio)
        val text = hearing.texts[0]
        val before = text.words.map { it.text }
        val events = JSONArray(String(push(session, audio), Charsets.UTF_8))
        for (e in 0 until events.length()) {
            val event = events.getJSONObject(e)
            when (event.getString("type")) {
                "commit" -> text.commit(words(event.getJSONArray("words")))
                "partial" -> text.guess(words(event.getJSONArray("open")) + words(event.getJSONArray("tail")), time)
            }
        }
        return before != text.words.map { it.text }
    }

    private fun words(a: JSONArray) = (0 until a.length()).flatMap { i ->
        val word = a.getJSONObject(i)
        word.getString("text").split(" ", "\n").filter { it.isNotEmpty() }.map { Spoken(it, word.getDouble("start"), word.getDouble("end")) }
    }

    companion object {
        private val FILES = mapOf("fr" to "fr-de.tzf", "en" to "en-ru-uk.tzf")
        val LANGUAGES = FILES.keys.toList()
        init { System.loadLibrary("tiny") }
        @JvmStatic private external fun pin(): Int
        @JvmStatic private external fun load(model: String, vad: String, threads: Int): Long
        @JvmStatic private external fun unload(model: Long)
        @JvmStatic private external fun open(models: Long, language: String): Long
        @JvmStatic private external fun push(session: Long, audio: FloatArray): ByteArray
        @JvmStatic private external fun close(session: Long)
    }
}
