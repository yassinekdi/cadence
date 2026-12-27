package cadence.phone

import android.content.Context
import cadence.rules.Hearing
import cadence.rules.Spoken
import org.json.JSONArray
import java.io.File

/** TinyASR: one session per language, both fed with the same audio. All calls from one thread. */
class Tiny(context: Context) {
    private val models: List<Long>
    private var sessions = emptyList<Long>()
    var hearing = Hearing(LANGUAGES.size); private set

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
        hearing = Hearing(LANGUAGES.size)
    }

    fun stop() { sessions.forEach(::close); sessions = emptyList() }

    /** [time]: seconds of audio so far, this piece included. True if a text changed. */
    fun feed(audio: FloatArray, time: Double): Boolean {
        var changed = false
        hearing.hear(audio)
        sessions.forEachIndexed { i, session ->
            val text = hearing.texts[i]
            val before = text.words.map { it.text }
            val events = JSONArray(String(push(session, audio), Charsets.UTF_8))
            for (e in 0 until events.length()) {
                val event = events.getJSONObject(e)
                when (event.getString("type")) {
                    "commit" -> text.commit(words(event.getJSONArray("words")))
                    "partial" -> text.guess(words(event.getJSONArray("open")) + words(event.getJSONArray("tail")), time)
                }
            }
            changed = changed || before != text.words.map { it.text }
        }
        return changed
    }

    private fun words(a: JSONArray) = (0 until a.length()).flatMap { i ->
        val word = a.getJSONObject(i)
        word.getString("text").split(" ", "\n").filter { it.isNotEmpty() }.map { Spoken(it, word.getDouble("start"), word.getDouble("end")) }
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
