package cadence.rules

/** One language's text for the current sentence. [paused]: a silence follows the last word. */
data class Heard(val words: List<String>, val paused: Boolean)

/** An answer to run, triggered by the [words]-th word of language number [language], or by the silence after it. */
data class Step(val answer: Answer, val language: Int, val words: Int, val paused: Boolean)

/** Follows one sentence while its words arrive and change, and says what to run.
 * [supported]: the actions the app can run. The others are ignored. */
class Sentence(private val supported: Set<String>) {
    /** The actions of the sentences before, oldest first. */
    private val history = ArrayDeque<PastAction>()
    private var ran = emptyList<Step>()
    /** The first language that triggers an action keeps the sentence (D72). */
    var kept: Int? = null
        private set

    /** [texts]: one per language, always in the same order. Returns only what has not run yet. */
    fun hear(texts: List<Heard>, apps: List<App>): List<Step> {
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
    }

    /** Everything this text triggers. The rules want the words one at a time, then the silence. */
    private fun read(language: Int, heard: Heard, apps: List<App>): List<Step> {
        val steps = mutableListOf<Step>()
        fun ask(count: Int, paused: Boolean) {
            val past = history + steps.filter { it.answer.out == Out.ACT }.map { PastAction(it.answer.action!!, false) }
            val answer = decide(State(heard.words.take(count), if (paused) PAUSE else 0.0, Screen("", emptyList()), past, apps,
                emptyList(), emptySet()))
            if (answer.out == Out.ACT && answer.action in supported || answer.reason == "app_not_found")
                steps += Step(answer, language, count, paused)
        }
        if (heard.words.size > MAX_WORDS) return steps
        for (count in 1..heard.words.size) ask(count, false)
        if (heard.paused && heard.words.isNotEmpty()) ask(heard.words.size, true)
        return steps
    }

    private fun acts(steps: List<Step>) = steps.count { it.answer.out == Out.ACT }

    private fun sameAs(a: Answer, b: Answer) = a.out == b.out && a.action == b.action && a.app == b.app && a.name == b.name

    companion object {
        const val PAUSE = 0.5
        /** Longer than any command: people talking. Reading it again at each change would only slow the phone down. */
        const val MAX_WORDS = 40
    }
}
