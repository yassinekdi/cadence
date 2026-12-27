package cadence.rules

/** One language's text for the current sentence. [paused]: a silence follows the last word. */
data class Heard(val words: List<String>, val paused: Boolean)

/** An answer to run, triggered by the [words]-th word of language number [language], or by the silence after it. */
data class Step(val answer: Answer, val language: Int, val words: Int, val paused: Boolean)

/** Follows what is said between two silences while its words arrive and change, and says what to run.
 * [supported]: the actions the app can run. The others are ignored. */
class Sentence(private val supported: Set<String>) {
    /** The actions of the sentences before, oldest first. */
    private val history = ArrayDeque<PastAction>()
    private var ran = emptyList<Step>()
    /** The first language that triggers an action keeps the sentence (D72). */
    var kept: Int? = null
        private set
    /** What each finished part gave, so that a long talk is not read again at each word. */
    private val known = HashMap<Triple<List<String>, Boolean, List<PastAction>>, List<Step>>()
    /** How many commands were started, understood or not. */
    var tries = 0
        private set

    /** [texts]: one per language, always in the same order. Returns only what has not run yet. */
    fun hear(texts: List<Heard>, apps: List<App>): List<Step> {
        tries = maxOf(tries, texts.maxOf { t -> parts(t.words).count { startsCommand(t.words[it.first]) } })
        val read = texts.indices.filter { kept == null || it == kept }.map { read(it, texts[it], apps) }
        // An app that is not found in one language may only be a command misheard by the other
        val now = read.firstOrNull { it.any { s -> s.answer.out == Out.ACT } } ?: read.firstOrNull { it.isNotEmpty() } ?: return emptyList()
        if (now.any { it.answer.out == Out.ACT }) kept = now[0].language

        // A changed word changes what should have run (D70). What disappeared is not undone
        var from = 0
        val new = now.filter { step ->
            val same = (from until ran.size).firstOrNull { sameAs(ran[it].answer, step.answer) }
            if (same != null) from = same + 1
            same == null
        }
        // "Spotify" became "Spotif" after it opened: the command disappeared, there is nothing to say
        if (new.all { it.answer.out == Out.CANNOT } && acts(now) < acts(ran)) return emptyList()
        if (new.isNotEmpty()) ran = now
        return new
    }

    /** The words are cleared: the next ones start another sentence (D71). */
    fun end() {
        ran.filter { it.answer.out == Out.ACT }.forEach { history.addLast(PastAction(it.answer.action!!, false)) }
        while (history.size > 5) history.removeFirst()
        ran = emptyList()
        kept = null
        known.clear()
        tries = 0
    }

    /** Everything this text triggers, part by part. */
    private fun read(language: Int, heard: Heard, apps: List<App>): List<Step> {
        val steps = mutableListOf<Step>()
        for (part in parts(heard.words)) {
            val words = heard.words.slice(part)
            val paused = heard.paused || part.last < heard.words.lastIndex
            val past = history + steps.filter { it.answer.out == Out.ACT }.map { PastAction(it.answer.action!!, false) }
            steps += known.getOrPut(Triple(words, paused, past)) { readPart(language, words, paused, past, apps) }
                .map { it.copy(words = it.words + part.first) }
        }
        return steps
    }

    /** The rules want the words one at a time, then the silence. */
    private fun readPart(language: Int, words: List<String>, paused: Boolean, before: List<PastAction>, apps: List<App>): List<Step> {
        val steps = mutableListOf<Step>()
        fun ask(count: Int, paused: Boolean) {
            val past = before + steps.filter { it.answer.out == Out.ACT }.map { PastAction(it.answer.action!!, false) }
            val answer = decide(State(words.take(count), if (paused) PAUSE else 0.0, Screen("", emptyList()), past, apps,
                emptyList(), emptySet()))
            if (answer.out == Out.ACT && answer.action in supported || answer.reason == "app_not_found")
                steps += Step(answer, language, count, paused)
        }
        for (count in 1..words.size) {
            // "stop" always stops, whatever was said before it (D77)
            if (Word(words[count - 1]).key in STOP) return steps + Step(act("stop"), language, count, false)
            if (count <= MAX_WORDS) ask(count, false)
        }
        if (paused && words.size <= MAX_WORDS) ask(words.size, true)
        return steps
    }

    /** Cut where a command starts after a full stop or a comma: "Il pleut, ouvre Drive." (D77, D82). "Ouvre. Maps" stays in one piece. */
    private fun parts(words: List<String>): List<IntRange> {
        val starts = words.indices.filter { it == 0 || words[it - 1].last() in ".!?," && startsCommand(words[it]) }
        return starts.mapIndexed { i, start -> start until (starts.getOrNull(i + 1) ?: words.size) }
    }

    private fun startsCommand(word: String) = Word(word).key.let { it in FRENCH_VERBS || it in ENGLISH_VERBS }

    private fun acts(steps: List<Step>) = steps.count { it.answer.out == Out.ACT }

    private fun sameAs(a: Answer, b: Answer) = a.out == b.out && a.action == b.action && a.app == b.app && a.name == b.name

    companion object {
        const val PAUSE = 0.5
        private val STOP = setOf("stop", "stoppe")
        /** Longer than any command: people talking. */
        const val MAX_WORDS = 40
    }
}
