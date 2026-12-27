package cadence.replay

import cadence.rules.*
import org.json.JSONObject
import java.io.File

/** What the rules would run today on the sessions saved by the app (D74), given the texts that the phone heard:
 *  java -cp "app/replay/build/install/replay/lib/\*" cadence.replay.SessionsKt session.jsonl... */
fun main(files: Array<String>) {
    for (file in files) {
        val lines = File(file).readLines().map(::JSONObject)
        val names = lines[0].getJSONObject("apps")
        val apps = names.keySet().map { name -> App(name, names.getJSONArray(name).map(Any::toString)) }
        val sentence = Sentence(setOf("open_app", "go_back", "go_home", "scroll_down", "scroll_up", "stop"))
        println("## ${File(file).nameWithoutExtension}")
        val events = lines.filter { it.getString("type") in setOf("text", "over") }
        for ((i, event) in events.withIndex()) {
            if (event.getString("type") == "over") { sentence.end(); continue }
            val at = event.getDouble("at")
            val next = events.getOrNull(i + 1)?.getDouble("at") ?: (at + 1)
            for (paused in listOf(false, true)) {
                if (paused && next - at < Sentence.PAUSE) continue
                val heard = listOf("fr", "en").map { Heard(event.getString(it).split(" ").filter(String::isNotEmpty), paused) }
                for (step in sentence.hear(heard, apps)) {
                    val said = heard[step.language].words.take(step.words).takeLast(4).joinToString(" ")
                    println("  $at ${step.answer.action ?: step.answer.reason} ${step.answer.app ?: step.answer.name ?: ""}   <- $said")
                }
            }
        }
    }
}
