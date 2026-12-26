package cadence.rules

// Verbs, with the spellings speech recognition gives to words that sound the same
private val OPEN = words("open launch start")
private val TAP = words("tap press click")
private val TOUCH = words("touch hit select") // also common in other sentences
private val TYPE = words("type write")
private val CALL = words("call phone ring dial")
private val TURN = words("turn switch")
private val UP = words("increase raise boost")
private val DOWN = words("lower reduce decrease")
private val TIMER = words("set start create make add")
private val UNSUPPORTED = words("order book buy reserve translate play")
private val OTHER = words("stop undo cancel go back home scroll search look send text set volume")

private val LINKS = words("and then")
private val ARTICLES = words("the a an my")
private val SOUND = words("volume sound")
private val MESSAGE = words("message text sms")
private val PHONE_THINGS = words("wifi wi-fi bluetooth gps brightness alarm")
private val FOR = words("for four")
private val TO = words("to two too")

private val VOCABULARY = Vocabulary(
    verbs = OPEN + "close" + TAP + TOUCH + TYPE + CALL + TURN + UP + DOWN + UNSUPPORTED + OTHER,
    yes = words("yes yeah yep"),
    yesAlone = phrases("go", "go ahead"),
    send = words("send"),
    call = CALL,
    no = words("no know nope"),
    afterNo = words("sorry wait actually i mean"),
    fillers = words("um uh er erm hmm"),
    links = LINKS,
    openers = words("ok okay so now please") + LINKS,
    polite = phrases("please", "thanks", "thank you"),
    repeat = mapOf("open_app" to "open", "call" to "call", "tap" to "tap on", "set_timer" to "set a timer for"),
    appWords = ARTICLES + words("app application up"),
    elementWords = ARTICLES + words("button icon tab"),
    notAName = words("me us you it him her them that this back off"),
    to = TO,
    on = words("on to into"),
    message = MESSAGE,
    mail = words("mail email e-mail"),
    written = words("the it this that"),
    beforeText = phrases("saying that", "saying", "to say that", "to say", "that says", "that"),
    undoWords = words("that it this the last action"),
    all = words("everything all"),
    durations = ENGLISH_DURATIONS,
)

internal val ENGLISH_VERBS = VOCABULARY.verbs

internal class English(state: State) : Reader(state, VOCABULARY) {
    override fun isText(w: List<Word>) = w[0].key in TYPE || w[0].key == "search" || w[0].key == "text"
        || w[0].key == "look" && w.getOrNull(1)?.key in FOR + "up" || w[0].key == "send" && w.take(5).any { it.key in MESSAGE }

    override fun action(w: List<Word>, pause: Boolean): Answer? {
        val rest = w.drop(1)
        val next = rest.firstOrNull()?.key
        return when (val verb = w[0].key) {
            "stop" -> act("stop")
            "undo", "cancel" -> undo(rest, pause)
            "back" -> if (w.size == 1) act("go_back") else null
            "home" -> if (w.size == 1) act("go_home") else null
            "go" -> go(rest, pause)
            "scroll" -> when (w.last().key) {
                "down", "bottom" -> act("scroll_down")
                "up", "top" -> act("scroll_up")
                else -> null
            }
            in TURN -> turn(rest, pause)
            in UP, in DOWN -> when {
                rest.take(3).any { it.key in SOUND } -> act(if (verb in UP) "volume_up" else "volume_down")
                pause && rest.any { it.key in PHONE_THINGS } -> cannot("unsupported")
                else -> null
            }
            "volume" -> if (next in setOf("up", "down")) act("volume_$next") else null
            "close" -> close(rest, pause)
            in OPEN -> open(rest, pause, sure = verb != "start")
            in TAP -> tap(rest, pause, sure = true)
            in TOUCH -> tap(rest, pause, sure = next == "on")
            in TYPE -> type(rest, pause)
            "search" -> search(rest, next in FOR, pause)
            "look" -> if (next in FOR + "up") search(rest, true, pause) else null
            in CALL -> call(rest, pause)
            "send" -> send(contactLast(rest), pause)
            "text" -> { // "text Paul I'm late"
                val size = (2 downTo 1).firstOrNull { rest.size >= it && contacts(rest.take(it)).isNotEmpty() }
                if (size == null) null else send(A_MESSAGE_TO + rest, pause)
            }
            in UNSUPPORTED -> if (pause && rest.size in 1..6) cannot("unsupported") else null
            else -> null
        }
    }

    /** "set a timer for ten minutes" or "set a ten minute timer" */
    override fun timerWords(w: List<Word>): List<Word>? {
        val i = w.take(8).indexOfFirst { it.key == "timer" || it.key == "timers" }
        if (i < 0 || i > 0 && w[0].key !in TIMER) return null
        val before = w.subList(minOf(1, i), i)
        if (!before.all { it.key in ARTICLES || it.key == "me" || v.durations.knows(it) }) return null
        return if (v.durations.seconds(before) != null) before else w.drop(i + 1)
    }

    private fun go(rest: List<Word>, pause: Boolean): Answer? = when {
        rest.isEmpty() -> null
        rest[0].key == "back" && rest.size == 1 -> act("go_back")
        rest.last().key == "home" && rest.dropLast(1).all { it.key in ARTICLES + TO } -> act("go_home")
        rest[0].key in setOf("to", "into") -> open(rest.drop(1), pause, sure = false)
        else -> null
    }

    /** "turn" is for the volume or the flashlight, with "up" or "on" before or after its name. */
    private fun turn(rest: List<Word>, pause: Boolean): Answer? {
        val keys = rest.take(8).map { it.key }
        val sound = keys.any { it in SOUND } || keys.firstOrNull() == "it"
        val light = keys.any { it in setOf("flashlight", "flashlights", "flash-light", "torch") }
            || keys.zipWithNext().any { it == "flash" to "light" }
        return when {
            sound && "up" in keys -> act("volume_up")
            sound && "down" in keys -> act("volume_down")
            light && "on" in keys -> act("flashlight_on")
            light && "off" in keys -> act("flashlight_off")
            pause && ("on" in keys || "off" in keys) && keys.any { it in PHONE_THINGS } -> cannot("unsupported")
            else -> null
        }
    }

    private fun search(rest: List<Word>, small: Boolean, pause: Boolean): Answer? {
        val text = if (small) rest.drop(1) else rest
        return if (small && text.isEmpty()) prepare("search", "text").copy(text = "") else search(text, pause)
    }

    /** "send Paul a message" -> "a message to Paul" */
    private fun contactLast(rest: List<Word>): List<Word> {
        val a = rest.take(3).indexOfFirst { it.key == "a" }
        if (a < 1 || rest.getOrNull(a + 1)?.key !in MESSAGE || contacts(rest.take(a)).isEmpty()) return rest
        return A_MESSAGE_TO + rest.take(a) + rest.drop(a + 2)
    }

    private companion object { val A_MESSAGE_TO = listOf("a", "message", "to").map(::Word) }
}
