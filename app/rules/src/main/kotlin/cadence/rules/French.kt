package cadence.rules

private fun words(s: String) = s.split(" ").toSet()

// Verbs, with the spellings speech recognition gives to words that sound the same
private val OPEN = words("ouvre ouvres ouvrez ouvrent lance lances lancez demarre")
private val GO = words("va vas retourne retournes reviens revient affiche")
private val TAP = words("appuie appuies appui appuis appuyez appuyer clique cliques clic cliquez touche selectionne")
private val TYPE = words("ecris ecrit ecrits ecrivez tape tapes")
private val SEARCH = words("cherche cherches cherchez recherche recherches")
private val CALL = words("appelle appelles appel appels appelez telephone")
private val SEND = words("envoie envoies envoi envois envoyez")
private val UP = words("monte montes montez remonte remontes remontez augmente augmentes augmentez")
private val DOWN = words("baisse baisses baissez diminue diminues diminuez reduis")
private val SCROLL_DOWN = words("descends descend descendez redescends redescend")
private val LIGHT_ON = words("allume allumes allumez active actives")
private val LIGHT_OFF = words("eteins eteint eteignez coupe coupes desactive desactives")
private val TIMER = words("mets met mettez mais lance lances demarre programme regle fais fait cree ajoute")
private val UNSUPPORTED = words("commande commandez reserve reserves reservez achete achetes traduis traduit")
private val OTHER = words("stop stoppe annule annules annulez retour accueil defile fais fait mets met minuteur")
private val VERBS = OPEN + GO + TAP + TYPE + SEARCH + CALL + SEND + UP + DOWN + SCROLL_DOWN + LIGHT_ON + LIGHT_OFF + UNSUPPORTED + OTHER

private val FILLERS = words("euh heu hum hein ben bah")
private val LINKS = words("et puis ensuite")
private val OPENERS = words("ok bon alors maintenant") + LINKS
private val ARTICLES = words("l le la les un une mon ma mes")
private val APP_WORDS = ARTICLES + words("application appli app")
private val ELEMENT_WORDS = ARTICLES + words("bouton icone onglet option")
private val AFTER_NO = words("pardon plutot enfin")
private val YES = words("oui ouais vas-y")
private val SOUND = words("son sont sons volume")
private val LAMP = words("lampe lampes lampe-torche torche flash")
private val VAGUE = words("un peu petit encore plus tout en")
private val MESSAGE = words("message messages sms texto")
private val PHONE_THINGS = words("wifi wi-fi bluetooth gps son luminosite alarme")
private val NOT_A_NAME = words("moi nous toi ca pas plus")
private val POLITE = listOf("s'il te plait", "s'il vous plait", "stp", "merci").map { it.split(" ") }
private val BEFORE_TEXT = listOf("pour lui dire que", "pour dire que", "pour lui dire", "pour dire", "en disant que", "en disant",
    "disant que", "disant", "qui dit", "que").map { it.split(" ") }
private val RISKY = words("envoyer appeler payer acheter supprimer send call pay delete")

/** What "non, [name]" repeats, for each action it can correct. */
private val REPEAT = mapOf("open_app" to "ouvre", "call" to "appelle", "tap" to "appuie sur", "set_timer" to "mets un minuteur de")

private fun act(action: String) = Answer(Out.ACT, action)
private fun prepare(action: String, needs: String) = Answer(Out.PREPARE, action, needs)
private fun cannot(reason: String, name: String? = null) = Answer(Out.CANNOT, reason = reason, name = name)

/** The French rules of docs/design/actions.md. [state] holds all the words so far, so everything is read again each time. */
class French(private val state: State) {
    private val said = state.words.map(::Word).filter { it.key !in FILLERS }
    private val waiting = state.history.lastOrNull()?.takeIf { it.waiting }

    /** An answer, and where the words after it start. */
    private class Found(val answer: Answer, val next: Int)

    fun decide(): Answer {
        if (said.isEmpty()) return WAIT
        // Only as the first word: later, the question on screen may come from this very sentence
        if (said.size == 1 && state.pause == 0.0 && saysYes(said[0].key)) return act("confirm")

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

    private fun saysYes(key: String) = waiting != null && (key in YES
        || key in SEND && waiting.action in setOf("send_message", "tap") || key in CALL && waiting.action in setOf("call", "tap"))

    private fun read(start: Int, end: Int, last: String?, pause: Boolean): Found? {
        var from = start
        if (from < end && (from > 0 || said[from].key in YES) && said[from].key !in VERBS && said[from].key != "non") {
            // Leftovers of the previous command ("la lampe [de poche]") last until "et" or "non"
            while (from < end && said[from].key !in LINKS && said[from].key != "non") from++
        }
        while (from < end && said[from].key in OPENERS) from++
        if (from == end) return null
        if (said[from].key == "non") return no(from, end, last, pause)?.let { Found(it, end) }

        val w = said.subList(from, end)
        // "ouvre Google et cherche": the second verb ends the first command, unless the words are a text
        if (!isText(w)) {
            val link = (1 until w.size - 1).firstOrNull { w[it].key in LINKS && w[it + 1].key in VERBS }
            if (link != null) return command(w.subList(0, link), true)?.let { Found(it, from + link) }
        }
        return command(w, pause)?.let { Found(it, end) }
    }

    private fun isText(w: List<Word>) = w[0].key in TYPE || w[0].key in SEARCH || w[0].key in SEND && w.take(4).any { it.key in MESSAGE }

    /** "non": a correction if something follows, otherwise undo or cancel. */
    private fun no(from: Int, end: Int, last: String?, pause: Boolean): Answer? {
        val rest = said.subList(from + 1, end).dropWhile { it.key in AFTER_NO || it.key == "non" }
        if (rest.isNotEmpty() && last != null) {
            val fixed = if (rest[0].key in VERBS) command(rest, pause) else REPEAT[last]?.takeIf {
                last != "set_timer" || isNumber(pieces(rest[0].raw).firstOrNull() ?: "")
            }?.let { command(it.split(" ").map(::Word) + rest, pause) }
            if (fixed != null && fixed.out != Out.CANNOT) {
                val replaces = fixed.action !in setOf("undo", "stop", "cancel") && (fixed.out == Out.ACT || fixed.needs == "confirmation")
                return fixed.copy(replacesLast = replaces)
            }
        }
        if (rest.isNotEmpty() && rest[0].key in VERBS && last == null) return command(rest, pause)
        if (!pause) return null
        if (waiting != null) return act("cancel")
        return if (last != null && withoutPolite(rest).isEmpty()) act("undo") else null
    }

    private fun command(words: List<Word>, pause: Boolean): Answer? {
        val text = isText(words)
        val no = if (text) -1 else words.indexOfLast { it.key == "non" }
        if (no > 0) { // corrected before anything ran: "ouvre Whats... non, Telegram"
            val rest = words.drop(no + 1).dropWhile { it.key in AFTER_NO }
            if (rest.isEmpty()) return null
            if (rest[0].key in VERBS) return command(rest, pause)
            return again(words.subList(0, no), rest, pause)
        }
        val w = if (pause) withoutPolite(words) else words
        if (w.isEmpty()) return null
        val verb = w[0].key
        val rest = w.drop(1)
        return timer(w, pause) ?: goSomewhere(w) ?: when (verb) {
            "stop", "stoppe" -> act("stop")
            "annule", "annules", "annulez" -> undo(rest, pause)
            in SCROLL_DOWN -> act("scroll_down")
            in UP, in DOWN -> volume(verb in UP, rest, pause)
            in LIGHT_ON, in LIGHT_OFF -> light(verb in LIGHT_ON, rest, pause)
            in OPEN -> open(rest, pause, sure = true)
            in GO -> if (verb == "affiche") open(rest, pause, sure = false)
                else if (rest.firstOrNull()?.key in setOf("dans", "sur")) open(rest.drop(1), pause, sure = false) else null
            in TAP -> tap(rest, pause)
            in TYPE -> if (verb.startsWith("tape") && rest.firstOrNull()?.key == "sur") tap(rest, pause) else type(w, pause)
            in SEARCH -> search(rest, pause)
            in CALL -> call(rest, pause)
            in SEND -> send(rest, pause)
            in UNSUPPORTED -> if (pause && rest.size in 1..6) cannot("unsupported") else null
            else -> null
        }
    }

    /** The same command with another end: "mets un minuteur de dix... non, quinze minutes". */
    private fun again(before: List<Word>, rest: List<Word>, pause: Boolean): Answer? {
        val timer = timerWord(before)
        if (timer != null) return duration(rest, pause, lastUnit(before.drop(timer + 1)))
        val sur = if (before[0].key in TAP + GO) before.take(2) else before.take(1)
        return command(sur + rest, pause)
    }

    private fun timerWord(w: List<Word>): Int? {
        val i = w.take(4).indexOfFirst { it.key in setOf("minuteur", "minuteurs", "minuterie", "timer") }
        return i.takeIf {
            i == 0 || i > 0 && w[0].key in TIMER && w.subList(1, i).all { it.key in ARTICLES || it.key == "moi" }
                && (w[0].key != "mais" || w[1].key == "un") // "mais le minuteur est cassé"
        }
    }

    private fun timer(w: List<Word>, pause: Boolean) = timerWord(w)?.let { duration(w.drop(it + 1), pause) }

    private fun duration(w: List<Word>, pause: Boolean, defaultUnit: Int? = null): Answer {
        val seconds = durationSeconds(w, defaultUnit) ?: return prepare("set_timer", "duration")
        return (if (pause) act("set_timer") else prepare("set_timer", "end")).copy(seconds = seconds)
    }

    /** Back, home and scrolling: the last word decides. */
    private fun goSomewhere(w: List<Word>): Answer? {
        val first = w[0].key
        val before = w.dropLast(1).map { it.key }
        val heard = w.last().key
        val going = first in GO || first == "retour"
        val scrolling = first in setOf("fais", "fait", "faites") && before.getOrNull(1)?.startsWith("defil") == true || first == "defile"
        val home = heard.removePrefix("d'").removePrefix("l'") in setOf("accueil", "acceuil")
        val up = first in UP && before.drop(1).all { it in VAGUE }
        return when {
            home && w.size <= 6 && (going || before.all { it in ARTICLES || it in setOf("a", "ecran", "l'ecran", "page") }) -> act("go_home")
            first == "retour" && w.size == 1 -> act("go_back")
            heard == "arriere" && (first in GO || first == "en") && w.size <= 4 -> act("go_back")
            heard == "bas" && (scrolling || first in GO && "en" in before) -> act("scroll_down")
            heard == "haut" && (scrolling || up || first in GO && "en" in before) -> act("scroll_up")
            else -> null
        }
    }

    private fun undo(rest: List<Word>, pause: Boolean): Answer? = when {
        rest.firstOrNull()?.key == "tout" -> act("undo").copy(all = true)
        !pause || rest.any { it.key !in setOf("ca", "cela", "la", "derniere", "action") } -> null
        waiting != null -> act("cancel")
        else -> act("undo")
    }

    private fun volume(up: Boolean, rest: List<Word>, pause: Boolean): Answer? = when {
        rest.take(5).any { it.key in SOUND } -> act(if (up) "volume_up" else "volume_down")
        pause && rest.any { it.key in PHONE_THINGS } -> cannot("unsupported")
        pause && up && said.none { it.key.startsWith("augment") } && rest.all { it.key in VAGUE } -> act("scroll_up")
        else -> null
    }

    private fun light(on: Boolean, rest: List<Word>, pause: Boolean): Answer? = when {
        rest.take(3).any { it.key.removePrefix("l'") in LAMP } -> act(if (on) "flashlight_on" else "flashlight_off")
        pause && rest.any { it.key in PHONE_THINGS } -> cannot("unsupported")
        else -> null
    }

    /** [sure]: "ouvre" is always about an app, "va dans" is not ("va dans le jardin"). */
    private fun open(rest: List<Word>, pause: Boolean, sure: Boolean): Answer? {
        val named = name(rest, APP_WORDS)
        val heard = joined(raw(named))
        if (heard.isEmpty()) return null
        val names = state.apps.flatMap { app -> (app.also + app.name).map { app to joined(it) } }
        val exact = names.firstOrNull { it.second == heard }?.first
        val longer = names.any { it.second != heard && it.second.startsWith(heard) }
        return when {
            exact != null && (pause || !longer) -> act("open_app").copy(app = exact.name)
            pause && exact == null && sure && named.size <= 4 -> cannot("app_not_found", raw(named))
            else -> null
        }
    }

    /** As one word, because "WhatsApp" may be heard as "whats app". */
    private fun joined(s: String) = sound(pieces(s).joinToString(""))

    private fun tap(rest: List<Word>, pause: Boolean): Answer? {
        val named = name(rest.dropWhile { it.key == "sur" }, ELEMENT_WORDS)
        val heard = named.flatMap { sounds(it.raw) }.dropWhile { it in ELEMENT_WORDS }
        if (heard.isEmpty() || named[0].key in NOT_A_NAME && rest[0].key != "sur") return null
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
        return if (found.isEmpty() && rest[0].key == "sur" && named.size <= 5) cannot("element_not_found", raw(named)) else null
    }

    /** Buttons that send, call, pay or delete need a yes. */
    private fun tapOn(e: Element) =
        (if (pieces(e.text).firstOrNull() in RISKY) prepare("tap", "confirmation") else act("tap")).copy(element = e.id)

    private fun type(w: List<Word>, pause: Boolean): Answer? {
        val rest = w.drop(1)
        // "écris un message à Paul" is a message
        if (rest.size >= 3 && rest[1].key in MESSAGE && rest[2].key == "a") return send(rest, pause)
        if (rest.isEmpty() || rest[0].key in setOf("moi", "nous")) return null
        if (state.screen.elements.none { it.type == "input" }) return if (pause) cannot("no_text_field") else null
        return (if (pause) act("type_text") else prepare("type_text", "end")).copy(text = raw(rest))
    }

    private fun search(rest: List<Word>, pause: Boolean): Answer? {
        if (rest.isEmpty() || rest[0].key == "pas") return null
        return (if (pause) act("search") else prepare("search", "end")).copy(text = raw(rest))
    }

    private fun call(rest: List<Word>, pause: Boolean): Answer? {
        val named = name(rest, setOf("a"))
        if (named.isEmpty() || named[0].key in NOT_A_NAME) return null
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

    private fun contacts(named: List<Word>): List<Contact> {
        val heard = named.flatMap { sounds(it.raw) }
        val full = state.contacts.filter { sounds(it.name) == heard }
        return full.ifEmpty { state.contacts.filter { c -> heard.size == 1 && heard[0] in sounds(c.name) } }
    }

    private fun send(rest: List<Word>, pause: Boolean): Answer? {
        val written = state.screen.elements.firstOrNull { pieces(it.text).firstOrNull() in setOf("envoyer", "send") }
            ?.takeIf { state.screen.elements.any { e -> e.type == "input" && e.text.isNotBlank() } }
        val message = rest.take(3).indexOfFirst { it.key in MESSAGE }
        val after = if (message < 0) emptyList() else rest.drop(message + 1)
        // "envoie", "envoie ça", "envoie le message": what is already written (D51)
        val justSent = waiting == null && state.history.lastOrNull()?.action == "send_message"
        if (written != null && !justSent && after.isEmpty() && rest.all { it.key in setOf("le", "ce", "ca") || it.key in MESSAGE })
            return if (pause) tapOn(written) else null
        if (message < 0) return if (pause && rest.take(3).any { it.key in setOf("mail", "email", "e-mail") }) cannot("unsupported") else null

        val to = after.dropWhile { it.key == "a" }
        val noContact = prepare("send_message", "contact")
        if (to.isEmpty() || after[0].key != "a") return noContact
        val size = (minOf(3, to.size) downTo 1).firstOrNull { contacts(to.take(it)).isNotEmpty() }
        val found = size?.let { contacts(to.take(it)) } ?: emptyList()
        if ("contacts" in state.refused || found.size != 1 || found[0].phone == null) {
            val end = (1..to.size).firstOrNull { i -> i == to.size || BEFORE_TEXT.any { startsWith(to.drop(i), it) } }!!
            return if (pause) problem("send_message", found, raw(to.take(end))) else noContact
        }
        val told = text(to.drop(size!!))
        val needs = if (told.isEmpty()) "text" else if (pause) "confirmation" else "end"
        return prepare("send_message", needs).copy(contact = found[0].name, text = told)
    }

    /** The text of a message, without "pour dire". Empty while "pour dire" is not finished. */
    private fun text(w: List<Word>): String {
        val intro = BEFORE_TEXT.firstOrNull { startsWith(w, it) }
        if (intro != null) return raw(w.drop(intro.size))
        val unfinished = BEFORE_TEXT.any { it.size > w.size && it.take(w.size) == w.map { x -> x.key } }
        return if (unfinished) "" else raw(w)
    }

    private fun startsWith(w: List<Word>, start: List<String>) = w.take(start.size).map { it.key } == start

    /** Without the words before the name, such as "l'application". */
    private fun name(w: List<Word>, before: Set<String>) = w.dropWhile { p -> pieces(p.raw).all { it in before } }

    private fun withoutPolite(w: List<Word>) =
        POLITE.firstOrNull { w.takeLast(it.size).map { x -> x.key } == it }?.let { w.dropLast(it.size) } ?: w

    private fun raw(w: List<Word>) = w.joinToString(" ") { it.raw }

    private companion object { val WAIT = Answer(Out.WAIT) }
}
