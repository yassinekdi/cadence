package cadence.phone

import android.content.Context
import org.json.JSONObject
import java.io.*
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/** What is on screen. [secret]: a password field is, so nothing may be saved (D32). */
class OnScreen(val app: String?, val secret: Boolean)

/** Saves one listening session, if the user agreed (D74): name.wav with all the sound, name.jsonl with what was heard and
 * done. Both are named .part until they are complete. Called from the listening thread. */
class Saver(folder: File, private val look: () -> OnScreen?) {
    private val name = System.currentTimeMillis().toString()
    private val sound = File(folder.apply { mkdirs(); makeRoom(this, LIMIT) }, "$name.wav")
    private val events = File(folder, "$name.jsonl")
    private val soundOut = BufferedOutputStream(FileOutputStream(part(sound))).apply { write(ByteArray(44)) }
    private val eventsOut = part(events).bufferedWriter()
    private var bytes = 0
    private var unreadable = 0
    @Volatile private var screen = OnScreen(null, true)
    /** Part of the current sentence was said on a secret screen: its text may come later, and is not saved either. */
    private var secretSentence = false
    private val watch = Executors.newSingleThreadScheduledExecutor().apply {
        scheduleWithFixedDelay({ update() }, 300, 300, TimeUnit.MILLISECONDS)
    }

    /** The screen can't be read for a moment while an app opens. If that lasts, it may be secret. */
    private fun update() {
        val seen = runCatching(look).getOrNull()
        unreadable = if (seen == null) unreadable + 1 else 0
        if (seen != null) screen = seen else if (unreadable > 3) screen = OnScreen(null, true)
    }
    init { update() }

    private fun part(file: File) = File(file.path + ".part")

    /** Silence replaces what must not be saved, so that the times stay right. */
    fun hear(audio: FloatArray) {
        val secret = screen.secret
        if (secret) secretSentence = true
        val piece = ByteBuffer.allocate(audio.size * 2).order(ByteOrder.LITTLE_ENDIAN)
        for (a in audio) piece.putShort(if (secret) 0 else (a * 32767).toInt().coerceIn(-32768, 32767).toShort())
        soundOut.write(piece.array())
        bytes += audio.size * 2
    }

    /** [always]: holds nothing the user said. */
    fun write(event: JSONObject, always: Boolean = false) {
        if ((screen.secret || secretSentence) && !always) return
        eventsOut.write("${event.put("app", screen.app)}\n")
    }

    /** The next words are another sentence. */
    fun sentenceOver() { secretSentence = false }

    fun close() {
        watch.shutdownNow()
        soundOut.close()
        eventsOut.close()
        RandomAccessFile(part(sound), "rw").use {
            it.write(ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN).put("RIFF".toByteArray()).putInt(36 + bytes)
                .put("WAVEfmt ".toByteArray()).putInt(16).putShort(1).putShort(1).putInt(16000).putInt(32000).putShort(2).putShort(16)
                .put("data".toByteArray()).putInt(bytes).array())
        }
        part(sound).renameTo(sound)
        part(events).renameTo(events)   // last: its name says that both are complete
    }

    companion object {
        /** About 4 hours of listening. */
        const val LIMIT = 500_000_000L

        /** Deletes the oldest sessions, copied or not, until the folder is under the limit. Names start with the time. */
        fun makeRoom(folder: File, limit: Long) {
            val sessions = folder.listFiles().orEmpty().groupBy { it.name.substringBefore('.') }.toSortedMap()
            var size = sessions.values.flatten().sumOf { it.length() }
            for (files in sessions.values) {
                if (size <= limit) return
                size -= files.sumOf { it.length() }
                files.forEach { it.delete() }
            }
        }

        private fun settings(context: Context) = context.getSharedPreferences("settings", Context.MODE_PRIVATE)
        fun agreed(context: Context) = BuildConfig.COLLECT && settings(context).getBoolean("collect", false)
        fun agree(context: Context, yes: Boolean) = settings(context).edit().putBoolean("collect", yes).apply()
    }
}
