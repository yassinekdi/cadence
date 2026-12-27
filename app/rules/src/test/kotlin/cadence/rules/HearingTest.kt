package cadence.rules

import kotlin.test.*

class HearingTest {
    private fun words(vararg w: String, at: Double = 0.0) = w.map { Spoken(it, at, at + 0.2) }

    @Test fun `half a second without text is a pause only if it got quieter`() {
        val h = Hearing(1)
        repeat(50) { h.hear(FloatArray(320) { 0.5f }) }
        h.texts[0].guess(words("ouvre"), 1.0)
        assertFalse(h.heard(1.6)[0].paused)
        assertTrue(h.heard(1.9)[0].paused)
        repeat(30) { h.hear(FloatArray(320)) }
        assertTrue(h.heard(1.6)[0].paused)
    }

    @Test fun `over when final, or after 2 s, and only the language that acted has to be final`() {
        val h = Hearing(2)
        h.texts[0].guess(words("retour"), 1.0); h.texts[0].commit(words("retour"))
        h.texts[1].guess(words("return"), 1.0)
        assertFalse(h.isOver(2.0, null))
        assertTrue(h.isOver(2.0, 0))
        assertTrue(h.isOver(3.0, null))
    }

    @Test fun `words of a sentence that is over do not come back`() {
        val h = Hearing(1)
        h.texts[0].guess(words("retour"), 1.0)
        h.clear()
        assertEquals(emptyList(), h.heard(1.1)[0].words)
        h.texts[0].guess(words("retour") + words("accueil", at = 1.5), 2.0)
        assertEquals(listOf("accueil"), h.heard(2.1)[0].words)
    }
}
