package cadence.replay

import cadence.rules.*
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder

private const val PIECE = 320   // 20 ms, as in the app

/** What the app would do with what a speech model wrote, for the Lab: LiveKt apps.json action,action
 * One recording per line: {"id", "sound": raw 16 bit file, "events": [{"piece", "language", "type": commit|partial, "words"}]}
 * Same steps as Listener.kt. The times are those of the recording: the computing time is not in them. */
fun main(args: Array<String>) {
    val names = JSONObject(File(args[0]).readText())
    val apps = names.keySet().map { name -> App(name, names.getJSONArray(name).map(Any::toString)) }
    for (line in System.`in`.bufferedReader(Charsets.UTF_8).lineSequence()) {
        val o = JSONObject(line)
        val steps = live(File(o.getString("sound")).readBytes(), o.getJSONArray("events"), o.getInt("languages"), apps, args[1].split(",").toSet())
        println(JSONObject().put("id", o.get("id")).put("steps", JSONArray(steps)))
    }
}

private fun live(sound: ByteArray, events: JSONArray, languages: Int, apps: List<App>, actions: Set<String>): List<JSONObject> {
    val samples = ByteBuffer.wrap(sound).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer()
    val byPiece = (0 until events.length()).map { events.getJSONObject(it) }.groupBy { it.getInt("piece") }
    val hearing = Hearing(languages)
    val sentence = Sentence(actions)
    val steps = mutableListOf<JSONObject>()
    var wasPaused = List(languages) { false }
    var before = hearing.heard(0.0).map { it.words }
    for (piece in 0 until samples.limit() / PIECE) {
        val time = (piece + 1) * PIECE / 16000.0
        hearing.hear(FloatArray(PIECE) { samples[piece * PIECE + it] / 32768f })
        for (e in byPiece[piece].orEmpty()) {
            val text = hearing.texts[e.getInt("language")]
            val words = words(e.getJSONArray("words"))
            if (e.getString("type") == "commit") text.commit(words) else text.guess(words, time)
        }
        val heard = hearing.heard(time)
        val now = heard.map { it.words }
        val paused = heard.map { it.paused }
        if (now != before || paused != wasPaused) {
            for (step in sentence.hear(heard, apps)) {
                steps += JSONObject().put("at", time).put("out", step.answer.out.name).put("action", step.answer.action ?: step.answer.reason)
                    .put("name", step.answer.app ?: step.answer.name).put("language", step.language).put("paused", step.paused)
                if (step.answer.action == "stop") return steps
            }
            wasPaused = paused
        }
        if (hearing.isOver(time, sentence.kept)) { sentence.end(); hearing.clear() }
        before = hearing.texts.map { t -> t.words.map { it.text } }
    }
    return steps
}

private fun words(a: JSONArray) = (0 until a.length()).flatMap { i ->
    val word = a.getJSONObject(i)
    word.getString("text").split(" ", "\n").filter { it.isNotEmpty() }.map { Spoken(it, word.getDouble("start"), word.getDouble("end")) }
}
