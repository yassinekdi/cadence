package cadence.replay

import cadence.rules.*
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** For cad phone: in each sentence of a session saved by the app (D74), how many commands were started, and how many run with
 * today's rules on the texts that the phone heard, with the actions. "stop" counts in both. For cad only, never shown:  TriesKt session.jsonl... */
fun main(files: Array<String>) {
    for (file in files) {
        val lines = File(file).readLines().filter(String::isNotBlank).map(::JSONObject)
        val names = lines[0].getJSONObject("apps")
        val apps = names.keySet().map { name -> App(name, names.getJSONArray(name).map(Any::toString)) }
        val sentence = Sentence(setOf("open_app", "go_back", "go_home", "scroll_down", "scroll_up", "stop"))
        val found = JSONArray()
        var runs = 0
        val did = JSONArray()
        fun over() { found.put(JSONObject().put("tries", sentence.tries).put("runs", runs)); runs = 0; sentence.end() }
        val events = lines.filter { it.getString("type") in setOf("text", "over") }
        for ((i, event) in events.withIndex()) {
            if (event.getString("type") == "over") { over(); continue }
            val at = event.getDouble("at")
            val next = events.getOrNull(i + 1)?.getDouble("at") ?: (at + 1)
            for (paused in listOf(false, true)) {
                if (paused && next - at < Sentence.PAUSE) continue
                val heard = listOf("fr", "en").map { Heard(event.getString(it).split(" ").filter(String::isNotEmpty), paused) }
                for (step in sentence.hear(heard, apps)) if (step.answer.out == Out.ACT) {
                    runs++
                    did.put(JSONObject().put("action", step.answer.action).put("name", step.answer.app ?: step.answer.name))
                }
            }
        }
        over()   // what follows the last "over", like the sentence that "stop" ends
        println(JSONObject().put("session", File(file).nameWithoutExtension).put("sentences", found).put("did", did))
    }
}
