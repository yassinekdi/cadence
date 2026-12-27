package cadence.rules

import kotlin.test.*

class SentenceTest {
    private val apps = listOf(App("Maps", listOf("Google Maps")), App("Google", emptyList()), App("Messages", emptyList()),
        App("Telegram", emptyList()), App("Chrome", emptyList()), App("Appareil photo", listOf("Camera")),
        App("Gmail", emptyList()), App("Yahoo\u00a0Mail", emptyList()), App("Drive", emptyList()))
    private val sentence = Sentence(setOf("open_app", "go_back", "go_home", "scroll_down", "scroll_up", "stop"))

    /** What runs when this is heard: "app" for an app, "?name" when it is not found, otherwise the action. */
    private fun hear(fr: String, en: String = "", paused: Boolean = false) = sentence.hear(listOf(fr, en).map {
        Heard(it.split(" ").filter(String::isNotEmpty), paused) }, apps).map { it.answer.app ?: it.answer.name?.let { n -> "?$n" } ?: it.answer.action }

    @Test fun `runs once, as soon as it is clear`() {
        assertEquals(emptyList(), hear("Ouvre"))
        assertEquals(listOf("Maps"), hear("Ouvre Maps."))
        assertEquals(emptyList(), hear("Ouvre Maps s'il te plaît."))
        assertEquals(emptyList(), hear("Ouvre Maps s'il te plaît.", paused = true))
    }
    @Test fun `several words at once`() = assertEquals(listOf("Maps"), hear("Ouvre Maps et"))
    @Test fun `a new sentence is read afresh`() {
        assertEquals(listOf("Drive"), hear("Il fait beau. Ouvre Drive."))
        assertEquals(listOf("go_back"), hear("Il fait beau. Ouvre Drive. Oui, je crois. Retour."))
        assertEquals(emptyList(), hear("Il fait beau. Ouvre Drive. Oui, je crois. Retour. Ah."))
    }
    @Test fun `a command after a comma`() = assertEquals(listOf("Drive"), hear("Donc 24 heures, Ouvre Drive."))
    @Test fun `scrolling`() {
        assertEquals(listOf("scroll_down"), hear("Descends."))
        assertEquals(listOf("scroll_down"), hear("Descends. Descends."))
        sentence.end()
        assertEquals(emptyList(), hear("Remonte"))
        assertEquals(listOf("scroll_up"), hear("Remonte", paused = true))
        sentence.end()
        assertEquals(listOf("scroll_down"), hear("", "Scroll down."))
    }
    @Test fun `a full stop inside a command does not cut it`() = assertEquals(listOf("Maps"), hear("Ouvre. Maps"))
    @Test fun `stop always stops`() {
        assertEquals(listOf("stop"), hear("Ferme stop"))
        sentence.end()
        assertEquals(listOf("stop"), hear("${"bla ".repeat(60)}stop"))
    }
    @Test fun `close goes home, but not for a door`() {
        assertEquals(emptyList(), hear("Ferme"))
        assertEquals(listOf("go_home"), hear("Ferme", paused = true))
        sentence.end()
        assertEquals(listOf("go_home"), hear("Ferme Telegram", paused = true))
        sentence.end()
        assertEquals(emptyList(), hear("Ferme la porte", paused = true))
    }
    @Test fun `close names, only at the silence`() {
        for ((heard, app) in listOf("Yahou" to "Yahoo\u00a0Mail", "Yahoo" to "Yahoo\u00a0Mail", "J-mail" to "Gmail", "Jimmy" to "Gmail", "GML" to "Gmail")) {
            assertEquals(emptyList(), hear("Ouvre $heard"))
            assertEquals(listOf(app), hear("Ouvre $heard", paused = true))
            sentence.end()
        }
        assertEquals(listOf("?fenêtre"), hear("Ouvre la fenêtre", paused = true))
    }
    @Test fun `a corrected name says what was heard`() {
        fun heard(fr: String) = sentence.hear(listOf(Heard(fr.split(" "), true)), apps).map { it.answer.app to it.answer.heard }.also { sentence.end() }
        assertEquals(listOf("Gmail" to "J-mail"), heard("Ouvre J-mail."))
        assertEquals(listOf("Gmail" to "jumelle"), heard("Ouvre jumelle."))
        assertEquals(listOf("Gmail" to "Jmel"), heard("Ouvre Jmel."))
        assertEquals(listOf("Yahoo\u00a0Mail" to "Yahou"), heard("Ouvre Yahou."))
        assertEquals(listOf("Gmail" to null), heard("Ouvre Gmail."))
        assertEquals(listOf("Yahoo\u00a0Mail" to null), heard("Ouvre Yahoo."))
        assertEquals(emptyList(), heard("Va dans jumelle."))
        assertEquals(emptyList(), heard("Il a une jumelle."))
    }
    @Test fun `missed commands are counted, talk is not`() {
        hear("Il pleut. Ouvre machin.")
        assertEquals(1, sentence.tries)
        hear("Il pleut. Ouvre machin. Oui.")
        assertEquals(1, sentence.tries)
    }
    @Test fun `an article before the name`() = assertEquals(listOf("Appareil photo"), hear("Ouvre l'appareil photo."))
    @Test fun `two commands`() = assertEquals(listOf("Chrome", "go_back"), hear("Ouvre Chrome et retour"))
    @Test fun `a word that changes opens the other app`() {
        assertEquals(listOf("Maps"), hear("Ouvre Maps."))
        assertEquals(listOf("Messages"), hear("Ouvre Messages."))
        assertEquals(listOf("Maps"), hear("Ouvre Maps."))
    }
    @Test fun `a command that disappears is not undone, nor run again`() {
        assertEquals(listOf("Maps"), hear("Ouvre Maps."))
        assertEquals(emptyList(), hear("Ouvre ma"))
        assertEquals(emptyList(), hear("Ouvre Maps."))
    }
    @Test fun `no message when an opened app's name gets worse`() {
        assertEquals(listOf("Telegram"), hear("Ouvre Telegram"))
        assertEquals(emptyList(), hear("Ouvre Télécran", paused = true))
    }
    @Test fun `the start of a longer name waits for the silence`() {
        assertEquals(emptyList(), hear("Ouvre Google"))
        assertEquals(listOf("Google"), hear("Ouvre Google", paused = true))
        assertEquals(listOf("Maps"), hear("Ouvre Google Maps"))
    }
    @Test fun `both languages write the same command`() {
        assertEquals(listOf("Chrome"), hear("", "Open Chrome."))
        assertEquals(emptyList(), hear("Open Chrome.", "Open Chrome."))
        sentence.end()
        assertEquals(listOf("Chrome"), hear("", "Open Chrome."))
    }
    @Test fun `an action wins over a name not found in the other language`() =
        assertEquals(listOf("Telegram"), hear("Ouvre télé graphe", "Open Telegram", paused = true))
    @Test fun `not found only at the silence`() {
        assertEquals(emptyList(), hear("Ouvre Spotify"))
        assertEquals(listOf("?Spotify"), hear("Ouvre Spotify", paused = true))
    }
    @Test fun `back, then home`() {
        assertEquals(listOf("go_back"), hear("Retour"))
        assertEquals(listOf("go_home"), hear("Retour à l'accueil."))
        sentence.end()
        assertEquals(listOf("go_back"), hear("", "Go back"))
        assertEquals(listOf("go_home"), hear("", "Go back home"))
    }
    @Test fun `other actions and talk are ignored`() {
        assertEquals(emptyList(), hear("Appelle Marie", paused = true))
        assertEquals(emptyList(), hear("Il fait beau aujourd'hui", paused = true))
    }
}
