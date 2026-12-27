package cadence.rules

/** What the rules know after each word or pause. Same content as docs/design/data-format.md. */
data class State(
    val words: List<String>,
    /** Silence since the last word, in seconds. 0 when a word was just heard. */
    val pause: Double,
    val screen: Screen,
    /** The last few actions, oldest first. */
    val history: List<PastAction>,
    val apps: List<App>,
    val contacts: List<Contact>,
    /** Permissions the user refused, such as "contacts". */
    val refused: Set<String>,
)

data class Screen(val app: String, val elements: List<Element>)
data class Element(val id: Int, val type: String, val text: String)
data class App(val name: String, val also: List<String>) {
    // Kept, because every word is compared with every app
    internal val sounds by lazy { (also + name).map(::joined) }
    private val likenessKeys by lazy { (also + name).map(::likenessKey) }
    private val firstWord by lazy { likenessKey(name.split(' ', '\u00a0').first()) }

    /** "Yahoo" for "Yahoo Mail": short, but not misheard. */
    internal fun isShortFor(heard: String) = joined(heard) == joined(name.split(' ', '\u00a0').first())

    /** From 0 to 1: how close [heard] is to one of the names, or to the first word of the name ("Yahoo" for "Yahoo Mail"). */
    internal fun likeness(heard: String): Double {
        val key = likenessKey(heard)
        fun closest(of: (String) -> String) = of(key).let { k -> maxOf(likenessKeys.maxOf { alike(k, of(it)) }, 0.99 * alike(k, of(firstWord))) }
        return maxOf(closest { it }, closest(::frenchLikenessKey))
    }
}
data class Contact(val name: String, val phone: String?)
/** [waiting]: "Call?" or "Send?" is on screen. */
data class PastAction(val action: String, val waiting: Boolean)

enum class Out { WAIT, PREPARE, ACT, CANNOT }

/** One answer. Only the fields that apply are set. */
data class Answer(
    val out: Out,
    val action: String? = null,
    val needs: String? = null,
    val reason: String? = null,
    val name: String? = null,
    val app: String? = null,
    val contact: String? = null,
    val choices: List<String>? = null,
    val text: String? = null,
    val element: Int? = null,
    val seconds: Int? = null,
    val all: Boolean = false,
    val replacesLast: Boolean = false,
    /** What was heard, when the name of the app was corrected (D96). */
    val heard: String? = null,
)

/** Called after each word or pause, with all the words heard so far. The language is not given: a command
 * starts with a word of its own language, so the other language has nothing to say about it. */
fun decide(state: State): Answer = French(state).decide().takeIf { it != WAIT } ?: English(state).decide()
