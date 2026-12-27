package cadence.replay

import cadence.rules.*
import org.json.JSONObject

/** For cad label: what the app would do with a command typed by the user. SaidKt < {"apps", "said"} per line. */
fun main() {
    for (line in System.`in`.bufferedReader(Charsets.UTF_8).lineSequence()) {
        val o = JSONObject(line)
        val names = o.getJSONObject("apps")
        val apps = names.keySet().map { name -> App(name, names.getJSONArray(name).map(Any::toString)) }
        val heard = Heard(o.getString("said").split(" ").filter(String::isNotEmpty), true)
        val step = Sentence(setOf("open_app", "go_back", "go_home", "scroll_down", "scroll_up", "stop"))
            .hear(listOf(heard, heard), apps).lastOrNull { it.answer.out == Out.ACT }
        println(JSONObject().put("action", step?.answer?.action).put("name", step?.answer?.app ?: step?.answer?.name))
    }
}
