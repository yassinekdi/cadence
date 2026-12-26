package cadence.rules

import kotlin.test.*

class SentenceTest {
    private val apps = listOf(App("Maps", listOf("Google Maps")), App("Google", emptyList()), App("Messages", emptyList()),
        App("Telegram", emptyList()), App("Chrome", emptyList()), App("Appareil photo", listOf("Camera")))
    private val sentence = Sentence(setOf("open_app", "go_back", "go_home", "stop"))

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
