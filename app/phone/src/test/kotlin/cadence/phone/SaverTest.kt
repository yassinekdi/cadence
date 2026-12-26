package cadence.phone

import java.io.File
import kotlin.io.path.createTempDirectory
import kotlin.test.*

class SaverTest {
    private val folder = createTempDirectory().toFile()
    private fun file(name: String) = File(folder, name).writeBytes(ByteArray(100))
    private fun left() = folder.list()!!.sorted()

    @AfterTest fun clean() { folder.deleteRecursively() }

    @Test fun `the oldest sessions go first, both files together`() {
        listOf("1002.wav", "1002.jsonl", "1001.wav", "1001.jsonl", "1003.wav.part").forEach(::file)
        Saver.makeRoom(folder, 350)
        assertEquals(listOf("1002.jsonl", "1002.wav", "1003.wav.part"), left())
    }
    @Test fun `nothing goes under the limit`() {
        listOf("1001.wav", "1001.jsonl").forEach(::file)
        Saver.makeRoom(folder, 200)
        assertEquals(2, left().size)
    }
}
