package cadence.rules

internal fun words(s: String) = s.split(" ").toSet()
internal fun phrases(vararg s: String) = s.map { it.split(" ") }

internal fun act(action: String) = Answer(Out.ACT, action)
internal fun prepare(action: String, needs: String) = Answer(Out.PREPARE, action, needs)
internal fun cannot(reason: String, name: String? = null) = Answer(Out.CANNOT, reason = reason, name = name)

/** The words of one language that the common rules need. */
internal class Vocabulary(
    val verbs: Set<String>,
    val yes: Set<String>,
    /** A yes only if nothing follows, because "go back" and "call Marie" are other commands (D68). */
    val yesAlone: List<List<String>>,
    /** The same, when "Send?" or "Call?" is on screen. */
    val send: Set<String>,
    val call: Set<String>,
    val no: Set<String>,
    /** "no, sorry, Telegram" */
    val afterNo: Set<String>,
    val fillers: Set<String>,
    val links: Set<String>,
    val openers: Set<String>,
    val polite: List<List<String>>,
    /** What "no, [name]" repeats, for each action it can correct. */
    val repeat: Map<String, String>,
    val appWords: Set<String>,
    val elementWords: Set<String>,
    val notAName: Set<String>,
    /** "à", "to" */
    val to: Set<String>,
    /** Between a verb and its name: "appuie sur", "go to" */
    val on: Set<String>,
    val message: Set<String>,
    val mail: Set<String>,
    /** "envoie ça", "send it": what is already written */
    val written: Set<String>,
    val beforeText: List<List<String>>,
    val undoWords: Set<String>,
    val all: Set<String>,
    val durations: Durations,
)

private val ELIDED = Regex("^l['’]", RegexOption.IGNORE_CASE)
private val RISKY = words("envoyer appeler payer acheter supprimer send call pay buy delete")

/** The rules of docs/design/actions.md that are the same in every language.
 * [state] holds all the words so far, so everything is read again each time. */
internal abstract class Reader(protected val state: State, protected val v: Vocabulary) {
    protected val said = state.words.map(::Word).filter { it.key !in v.fillers }
    private val waiting = state.history.lastOrNull()?.takeIf { it.waiting }

    /** One command, without corrections and politeness. Never empty. */
    protected abstract fun action(w: List<Word>, pause: Boolean): Answer?

    /** Everything until the pause is text, even "and" or "no". */
    protected abstract fun isText(w: List<Word>): Boolean

    /** The timer in these words: what is said about its duration. Null if there is none. */
    protected abstract fun timerWords(w: List<Word>): List<Word>?

    /** An answer, and where the words after it start. */
    private class Found(val answer: Answer, val next: Int)

    fun decide(): Answer {
        if (said.isEmpty()) return WAIT
        // Only as the first word: later, the question on screen may come from this very sentence
        if (waiting != null && said.size == 1 && state.pause == 0.0 && said[0].key in v.yes) return act("confirm")
        if (waiting != null && state.pause > 0 && yesAlone(withoutPolite(said).map { it.key })) return act("confirm")

        var start = 0
        var last: String? = state.history.lastOrNull()?.action
        for (end in 1..said.size) {
            val found = read(start, end, last, false)
            if (end == said.size && state.pause == 0.0) return found?.answer ?: WAIT
            if (found == null || !finished(found.answer)) continue
            if (found.answer.out == Out.CANNOT || found.answer.action == "stop") return WAIT
            start = found.next
            last = found.answer.action
        }
        // A silence only completes what the words had not triggered yet
        return read(start, said.size, last, true)?.answer ?: WAIT
    }

    /** After these answers, the next words are something else. The others are still growing. */
    private fun finished(a: Answer) = a.out != Out.PREPARE || a.needs == "confirmation"

    private fun yesAlone(keys: List<String>) = keys in v.yesAlone
        || keys.size == 1 && keys[0] in v.send && waiting?.action in setOf("send_message", "tap")
        || keys.size == 1 && keys[0] in v.call && waiting?.action in setOf("call", "tap")

    private fun read(start: Int, end: Int, last: String?, pause: Boolean): Found? {
        var from = start
        // "retour [à l'accueil]", "go back [home]": back has already run, but these are not leftovers
        if (start in 1..<end && last == "go_back")
            command(said.subList(start, end), pause)?.takeIf { it.action == "go_home" }?.let { return Found(it, end) }
        if (from < end && (from > 0 || said[from].key in v.yes) && said[from].key !in v.verbs && said[from].key !in v.no) {
            // Leftovers of the previous command ("la lampe [de poche]") last until "et" or "non"
            while (from < end && said[from].key !in v.links && said[from].key !in v.no) from++
        }
        while (from < end && said[from].key in v.openers) from++
        if (from == end) return null
        if (said[from].key in v.no) return no(from, end, last, pause)?.let { Found(it, end) }

        val w = said.subList(from, end)
        // "ouvre Google et cherche": the second verb ends the first command, unless the words are a text
        if (!isText(w)) {
            val link = (1 until w.size - 1).firstOrNull { w[it].key in v.links && w[it + 1].key in v.verbs }
            if (link != null) return command(w.subList(0, link), true)
                ?.takeIf { pause || it.out != Out.CANNOT } // never before the pause, and then the second command does not run
                ?.let { Found(it, from + link) }
        }
        return command(w, pause)?.let { Found(it, end) }
    }

    /** "non": a correction if something follows, otherwise undo or cancel. */
    private fun no(from: Int, end: Int, last: String?, pause: Boolean): Answer? {
        val rest = said.subList(from + 1, end).dropWhile { it.key in v.afterNo || it.key in v.no }
        if (rest.isNotEmpty() && last != null) {
            val fixed = if (rest[0].key in v.verbs) command(rest, pause) else v.repeat[last]?.takeIf {
                last != "set_timer" || v.durations.isNumber(rest[0])
            }?.let { command(it.split(" ").map(::Word) + rest, pause) }
            if (fixed != null && fixed.out != Out.CANNOT) {
                val replaces = fixed.action !in setOf("undo", "stop", "cancel") && (fixed.out == Out.ACT || fixed.needs == "confirmation")
                return fixed.copy(replacesLast = replaces)
            }
        }
        if (rest.isNotEmpty() && rest[0].key in v.verbs && last == null) return command(rest, pause)
        if (!pause) return null
        if (waiting != null) return act("cancel")
        return if (last != null && withoutPolite(rest).isEmpty()) act("undo") else null
    }

    private fun command(words: List<Word>, pause: Boolean): Answer? {
        val no = if (isText(words)) -1 else words.indexOfLast { it.key in v.no }
        if (no > 0) { // corrected before anything ran: "ouvre Whats... non, Telegram"
            val rest = words.drop(no + 1).dropWhile { it.key in v.afterNo }
            if (rest.isEmpty()) return null
            if (rest[0].key in v.verbs) return command(rest, pause)
            val before = words.subList(0, no)
            val timer = timerWords(before)
            if (timer != null) return timer(rest, pause, v.durations.lastUnit(timer))
            return command(before.take(1) + before.drop(1).takeWhile { it.key in v.on } + rest, pause)
        }
        val w = if (pause) withoutPolite(words) else words
        if (w.isEmpty()) return null
        return timerWords(w)?.let { timer(it, pause) } ?: action(w, pause)
    }

    private fun timer(w: List<Word>, pause: Boolean, defaultUnit: Int? = null): Answer {
        val seconds = v.durations.seconds(w, defaultUnit) ?: return prepare("set_timer", "duration")
        return (if (pause) act("set_timer") else prepare("set_timer", "end")).copy(seconds = seconds)
    }

    protected fun undo(rest: List<Word>, pause: Boolean): Answer? = when {
        rest.firstOrNull()?.key in v.all -> act("undo").copy(all = true)
        !pause || rest.any { it.key !in v.undoWords } -> null
        waiting != null -> act("cancel")
        else -> act("undo")
    }

    /** [sure]: "ouvre" is always about an app, "va dans" is not ("va dans le jardin"). */
    protected fun open(rest: List<Word>, pause: Boolean, sure: Boolean): Answer? {
        val named = name(rest, v.appWords)
        val spoken = raw(named).replace(ELIDED, "")   // "l'appareil photo"
        val heard = joined(spoken)
        if (heard.isEmpty()) return null
        val exact = state.apps.firstOrNull { heard in it.sounds }
        val longer = state.apps.any { app -> app.sounds.any { it != heard && it.startsWith(heard) } }
        return when {
            exact != null && (pause || !longer) -> act("open_app").copy(app = exact.name)
            !pause || exact != null || named.size > 4 -> null
            else -> closest(spoken, sure)
                ?.let { act("open_app").copy(app = it.name, heard = raw(named).takeUnless { _ -> it.isShortFor(spoken) }) }
                ?: if (sure) cannot("app_not_found", raw(named)) else null
        }
    }

    /** The app whose name is close to what was heard, if no other one is (D78). Never used for contacts. */
    private fun closest(spoken: String, sure: Boolean): App? {
        val scores = state.apps.map { it to it.likeness(spoken) }.sortedByDescending { it.second }
        val best = scores.firstOrNull() ?: return null
        val clear = scores.size == 1 || best.second - scores[1].second >= 0.15
        return best.first.takeIf { clear && best.second >= if (sure) 0.65 else 0.85 }
    }

    /** "ferme", "ferme Signal": Android can't close another app, so back to the home screen (D77). "ferme la porte" is not for us. */
    protected fun close(rest: List<Word>, pause: Boolean): Answer? {
        if (!pause) return null
        val named = name(rest, v.appWords)
        val about = named.isEmpty() || named.all { it.key in v.written || it.key in v.notAName }
        return if (about || joined(raw(named)).let { heard -> state.apps.any { heard in it.sounds } }) act("go_home") else null
    }

    /** [sure]: clearly about the screen, so a missing element is worth saying. */
    protected fun tap(rest: List<Word>, pause: Boolean, sure: Boolean): Answer? {
        val named = name(rest.dropWhile { it.key in v.on }, v.elementWords)
        val heard = named.flatMap { sounds(it.raw) }.dropWhile { it in v.elementWords }
        if (heard.isEmpty() || named[0].key in v.notAName && rest[0].key !in v.on) return null
        fun matching(elements: List<Element>) = elements.map { it to sounds(it.text) }
            .filter { (_, s) -> s.windowed(heard.size).any { it == heard } }
        val found = matching(state.screen.elements.filter { it.type != "text" }).ifEmpty { matching(state.screen.elements) }
        val same = found.isNotEmpty() && found.all { it.second == found[0].second }
        val element = when {
            same -> found[0].first
            !pause -> return null
            else -> (found.firstOrNull { it.second == heard } ?: found.singleOrNull { it.second.take(heard.size) == heard })?.first
        }
        if (element != null) return tapOn(element)
        return if (found.isEmpty() && sure && named.size <= 5) cannot("element_not_found", raw(named)) else null
    }

    /** Buttons that send, call, pay or delete need a yes. */
    private fun tapOn(e: Element) =
        (if (pieces(e.text).firstOrNull() in RISKY) prepare("tap", "confirmation") else act("tap")).copy(element = e.id)

    protected fun type(rest: List<Word>, pause: Boolean): Answer? {
        // "écris un message à Paul" is a message
        if (rest.size >= 3 && rest[1].key in v.message && rest[2].key in v.to) return send(rest, pause)
        if (rest.isEmpty() || rest[0].key in v.notAName && rest[0].key in setOf("moi", "nous", "me", "us")) return null
        if (state.screen.elements.none { it.type == "input" }) return if (pause) cannot("no_text_field") else null
        return (if (pause) act("type_text") else prepare("type_text", "end")).copy(text = raw(rest))
    }

    protected fun search(rest: List<Word>, pause: Boolean): Answer? =
        if (rest.isEmpty()) null else (if (pause) act("search") else prepare("search", "end")).copy(text = raw(rest))

    protected fun call(rest: List<Word>, pause: Boolean): Answer? {
        val named = name(rest, v.to)
        if (named.isEmpty() || named[0].key in v.notAName) return null
        val found = contacts(named)
        return when {
            "contacts" !in state.refused && found.size == 1 && found[0].phone != null ->
                prepare("call", "confirmation").copy(contact = found[0].name)
            !pause || named.size > 4 -> null
            else -> problem("call", found, raw(named))
        }
    }

    /** Several contacts, none, or one that can't be reached. */
    private fun problem(action: String, found: List<Contact>, name: String) = when {
        "contacts" in state.refused -> cannot("permission_missing", "contacts")
        found.isEmpty() -> cannot("contact_not_found", name)
        found.size > 1 -> prepare(action, "contact").copy(choices = found.map { it.name })
        else -> cannot("no_number", found[0].name)
    }

    protected fun contacts(named: List<Word>): List<Contact> {
        val heard = named.flatMap { sounds(it.raw) }
        val full = state.contacts.filter { sounds(it.name) == heard }
        return full.ifEmpty { state.contacts.filter { c -> heard.size == 1 && heard[0] in sounds(c.name) } }
    }

    protected fun send(rest: List<Word>, pause: Boolean): Answer? {
        val written = state.screen.elements.firstOrNull { pieces(it.text).firstOrNull() in setOf("envoyer", "send") }
            ?.takeIf { state.screen.elements.any { e -> e.type == "input" && e.text.isNotBlank() } }
        val message = rest.take(3).indexOfFirst { it.key in v.message }
        val after = if (message < 0) emptyList() else rest.drop(message + 1)
        // "envoie", "envoie ça", "envoie le message": what is already written (D51)
        val justSent = waiting == null && state.history.lastOrNull()?.action == "send_message"
        if (written != null && !justSent && after.isEmpty() && rest.all { it.key in v.written || it.key in v.message })
            return if (pause) tapOn(written) else null
        if (message < 0) return if (pause && rest.take(3).any { it.key in v.mail }) cannot("unsupported") else null

        val to = after.dropWhile { it.key in v.to }
        val noContact = prepare("send_message", "contact")
        if (to.isEmpty() || after[0].key !in v.to) return noContact
        val size = (minOf(3, to.size) downTo 1).firstOrNull { contacts(to.take(it)).isNotEmpty() }
        val found = size?.let { contacts(to.take(it)) } ?: emptyList()
        if ("contacts" in state.refused || found.size != 1 || found[0].phone == null) {
            val end = (1..to.size).firstOrNull { i -> i == to.size || v.beforeText.any { startsWith(to.drop(i), it) } }!!
            return if (pause) problem("send_message", found, raw(to.take(end))) else noContact
        }
        val told = text(to.drop(size!!))
        val needs = if (told.isEmpty()) "text" else if (pause) "confirmation" else "end"
        return prepare("send_message", needs).copy(contact = found[0].name, text = told)
    }

    /** The text of a message, without "pour dire". Empty while "pour dire" is not finished. */
    private fun text(w: List<Word>): String {
        val intro = v.beforeText.firstOrNull { startsWith(w, it) }
        if (intro != null) return raw(w.drop(intro.size))
        val unfinished = v.beforeText.any { it.size > w.size && it.take(w.size) == w.map { x -> x.key } }
        return if (unfinished) "" else raw(w)
    }

    protected fun startsWith(w: List<Word>, start: List<String>) = w.take(start.size).map { it.key } == start

    /** Without the words before the name, such as "l'application". */
    private fun name(w: List<Word>, before: Set<String>) = w.dropWhile { p -> pieces(p.raw).all { it in before } }

    private fun withoutPolite(w: List<Word>) =
        v.polite.firstOrNull { w.takeLast(it.size).map { x -> x.key } == it }?.let { w.dropLast(it.size) } ?: w

    private fun raw(w: List<Word>) = w.joinToString(" ") { it.raw }
}

internal val WAIT = Answer(Out.WAIT)
