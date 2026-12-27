package cadence.rules

/** A word written by speech recognition, with its times in seconds. */
class Spoken(val text: String, val start: Double, val end: Double)

/** The words of the current sentence in one language. Those in [open] can still change. */
class Text {
    var done = emptyList<Spoken>(); private set
    var open = emptyList<Spoken>(); private set
    /** Audio time of the last sign of speech. */
    var spoke = 0.0; private set
    /** Words that start before this time belong to a sentence that is over, even if they still change. */
    private var from = 0.0
    val words get() = (done + open).filter { it.start >= from }

    /** These words are final. */
    fun commit(words: List<Spoken>) { done += words; open = emptyList() }

    /** These words follow the final ones, and can still change. */
    fun guess(words: List<Spoken>, time: Double) {
        open = words
        if (words.isNotEmpty()) spoke = time
    }

    fun clear() {
        from = spoke   // not the end of the last word: its times still move when it changes
        done = emptyList()
    }
}

/** What is heard in each language, and where the pauses are. Used by the app and by the Lab, so that both do the same. */
class Hearing(languages: Int) {
    val texts = List(languages) { Text() }
    private val level = Level()

    fun hear(audio: FloatArray) = level.hear(audio)

    /** TinyASR may write only every 0.64 s while someone talks, so 0.5 s without a new text is a pause only if it got quieter. */
    fun heard(time: Double) = texts.map { t ->
        val still = time - t.spoke
        Heard(t.words.map { it.text }, still >= LONG_PAUSE || still >= Sentence.PAUSE && level.quiet)
    }

    /** Over once the words are final, or after a long silence: TinyASR can keep misheard words open (D73).
     * Only the language that acted ([kept]) has to be final: the other may keep changing its own idea of the words. */
    fun isOver(time: Double, kept: Int?): Boolean {
        val awaited = kept?.let { listOf(texts[it]) } ?: texts
        val over = awaited.all { it.open.isEmpty() } || texts.all { time - it.spoke >= SILENCE }
        return heard(time).all { it.paused } && over && texts.any { it.words.isNotEmpty() }
    }

    fun clear() = texts.forEach { it.clear() }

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

    companion object {
        /** Seconds without a new text that are a pause even with noise around. */
        const val LONG_PAUSE = 0.8
        /** Seconds of silence after which the sentence is over, whatever happens (D73). */
        const val SILENCE = 2.0
    }
}
