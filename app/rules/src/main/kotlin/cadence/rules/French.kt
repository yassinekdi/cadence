package cadence.rules

// Verbs, with the spellings speech recognition gives to words that sound the same
private val OPEN = words("ouvre ouvres ouvrez ouvrent lance lances lancez demarre")
private val CLOSE = words("ferme fermes fermez fermer")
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

private val LINKS = words("et puis ensuite")
private val ARTICLES = words("l le la les un une mon ma mes")
private val SOUND = words("son sont sons volume")
private val LAMP = words("lampe lampes lampe-torche torche flash")
private val VAGUE = words("un peu petit encore plus tout en")
private val MESSAGE = words("message messages sms texto")
private val PHONE_THINGS = words("wifi wi-fi bluetooth gps son luminosite alarme")

private val VOCABULARY = Vocabulary(
    verbs = OPEN + CLOSE + GO + TAP + TYPE + SEARCH + CALL + SEND + UP + DOWN + SCROLL_DOWN + LIGHT_ON + LIGHT_OFF + UNSUPPORTED + OTHER,
    yes = words("oui ouais vas-y"),
    yesAlone = phrases("vas y"),
    send = SEND,
    call = CALL,
    no = words("non"),
    afterNo = words("pardon plutot enfin"),
    fillers = words("euh heu hum hein ben bah"),
    links = LINKS,
    openers = words("ok bon alors maintenant") + LINKS,
    polite = phrases("s'il te plait", "s'il vous plait", "stp", "merci"),
    repeat = mapOf("open_app" to "ouvre", "call" to "appelle", "tap" to "appuie sur", "set_timer" to "mets un minuteur de"),
    appWords = ARTICLES + words("application appli app"),
    elementWords = ARTICLES + words("bouton icone onglet option"),
    notAName = words("moi nous toi ca pas plus"),
    to = words("a"),
    on = words("sur dans"),
    message = MESSAGE,
    mail = words("mail email e-mail"),
    written = words("le ce ca"),
    beforeText = phrases("pour lui dire que", "pour dire que", "pour lui dire", "pour dire", "en disant que", "en disant",
        "disant que", "disant", "qui dit", "que"),
    undoWords = words("ca cela la derniere action"),
    all = words("tout"),
    durations = FRENCH_DURATIONS,
)

internal val FRENCH_VERBS = VOCABULARY.verbs

internal class French(state: State) : Reader(state, VOCABULARY) {
    override fun isText(w: List<Word>) = w[0].key in TYPE || w[0].key in SEARCH || w[0].key in SEND && w.take(4).any { it.key in MESSAGE }

    override fun action(w: List<Word>, pause: Boolean): Answer? {
        val verb = w[0].key
        val rest = w.drop(1)
        return goSomewhere(w) ?: when (verb) {
            "stop", "stoppe" -> act("stop")
            "annule", "annules", "annulez" -> undo(rest, pause)
            in SCROLL_DOWN -> act("scroll_down")
            in UP, in DOWN -> volume(verb in UP, rest, pause)
            in LIGHT_ON, in LIGHT_OFF -> light(verb in LIGHT_ON, rest, pause)
            in OPEN -> open(rest, pause, sure = true)
            in CLOSE -> close(rest, pause)
            in GO -> if (verb == "affiche") open(rest, pause, sure = false)
                else if (rest.firstOrNull()?.key in setOf("dans", "sur")) open(rest.drop(1), pause, sure = false) else null
            in TAP -> tap(rest, pause, sure = rest.firstOrNull()?.key == "sur")
            in TYPE -> if (verb.startsWith("tape") && rest.firstOrNull()?.key == "sur") tap(rest, pause, sure = true) else type(rest, pause)
            in SEARCH -> if (rest.firstOrNull()?.key == "pas") null else search(rest, pause)
            in CALL -> call(rest, pause)
            in SEND -> send(rest, pause)
            in UNSUPPORTED -> if (pause && rest.size in 1..6) cannot("unsupported") else null
            else -> null
        }
    }

    override fun timerWords(w: List<Word>): List<Word>? {
        val i = w.take(4).indexOfFirst { it.key in setOf("minuteur", "minuteurs", "minuterie", "timer") }
        val ok = i == 0 || i > 0 && w[0].key in TIMER && w.subList(1, i).all { it.key in ARTICLES || it.key == "moi" }
            && (w[0].key != "mais" || w[1].key == "un") // "mais le minuteur est cassé"
        return if (ok) w.drop(i + 1) else null
    }

    /** Back, home and scrolling: the last word decides. */
    private fun goSomewhere(w: List<Word>): Answer? {
        val first = w[0].key
        val before = w.dropLast(1).map { it.key }
        val heard = w.last().key
        val going = first in GO || first == "retour"
        val scrolling = first in setOf("fais", "fait", "faites") && before.getOrNull(1)?.startsWith("defil") == true || first == "defile"
        val home = heard.removePrefix("d'").removePrefix("l'") in setOf("accueil", "acceuil", "accueille", "accueilles")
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
}
