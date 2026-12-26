package cadence.replay

import cadence.rules.*
import org.json.JSONArray
import org.json.JSONObject

/** Reads one state per line, writes one answer per line, in the format of docs/design/data-format.md. */
fun main() {
    val input = System.`in`.bufferedReader(Charsets.UTF_8)
    val output = System.out.bufferedWriter(Charsets.UTF_8)
    for (line in input.lineSequence()) {
        output.write(toJson(decide(toState(JSONObject(line)))).toString())
        output.newLine()
        output.flush()
    }
}

private fun JSONArray.objects() = (0 until length()).map { getJSONObject(it) }
private fun JSONArray?.strings() = this?.let { a -> (0 until a.length()).map { a.getString(it) } } ?: emptyList()

private fun toState(o: JSONObject): State {
    val screen = o.getJSONObject("screen")
    return State(
        words = o.getJSONArray("words").strings(),
        pause = o.getDouble("pause"),
        screen = Screen(screen.getString("app"), screen.getJSONArray("elements").objects().map {
            Element(it.getInt("id"), it.getString("type"), it.getString("text"))
        }),
        history = o.getJSONArray("history").objects().map {
            PastAction(it.getString("action"), it.optString("status") == "waiting")
        },
        apps = o.getJSONArray("apps").objects().map { App(it.getString("name"), it.optJSONArray("also").strings()) },
        contacts = o.getJSONArray("contacts").objects().map {
            Contact(it.getString("name"), if (it.isNull("phone")) null else it.getString("phone"))
        },
        refused = o.getJSONArray("refused").strings().toSet(),
    )
}

/** JSONObject leaves out the keys whose value is null. */
private fun toJson(a: Answer) = JSONObject()
    .put("out", a.out.name)
    .put("action", a.action)
    .put("needs", a.needs)
    .put("reason", a.reason)
    .put("name", a.name)
    .put("app", a.app)
    .put("contact", a.contact)
    .put("choices", a.choices?.let { JSONArray(it) })
    .put("text", a.text)
    .put("element", a.element)
    .put("seconds", a.seconds)
    .put("all", if (a.all) true else null)
    .put("replaces_last", if (a.replacesLast) true else null)
