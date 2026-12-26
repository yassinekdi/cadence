package cadence.rules

private val NUMBERS = mapOf(
    "un" to 1, "une" to 1, "deux" to 2, "trois" to 3, "quatre" to 4, "cinq" to 5, "six" to 6, "sept" to 7, "huit" to 8,
    "neuf" to 9, "dix" to 10, "onze" to 11, "douze" to 12, "treize" to 13, "quatorze" to 14, "quinze" to 15, "seize" to 16,
    "vingt" to 20, "vingts" to 20, "trente" to 30, "quarante" to 40, "cinquante" to 50, "soixante" to 60, "cent" to 100,
)
private val UNITS = mapOf(
    "heure" to 3600, "heures" to 3600, "h" to 3600, "minute" to 60, "minutes" to 60, "min" to 60, "mn" to 60,
    "seconde" to 1, "secondes" to 1, "sec" to 1, "s" to 1,
)

fun isNumber(piece: String) = piece in NUMBERS || piece.firstOrNull()?.isDigit() == true

/** "deux heures quinze" -> 8100 seconds. Null while there is no number with a unit. [defaultUnit] is used for a number alone. */
fun durationSeconds(words: List<Word>, defaultUnit: Int? = null): Int? {
    // "1h30" -> 1 h 30
    val p = words.flatMap { pieces(it.raw) }.flatMap { Regex("\\d+|[a-z]+").findAll(it).map { m -> m.value } }
    var total = 0
    var number: Int? = null
    var unit: Int? = null
    var i = 0
    while (i < p.size) {
        val w = p[i]
        val value = w.toIntOrNull() ?: NUMBERS[w]
        when {
            value != null -> number = number.let {
                when {
                    it == null -> value
                    it == 4 && value == 20 -> 80
                    value == 100 -> it * 100
                    else -> it + value
                }
            }
            w in UNITS && number != null -> { unit = UNITS.getValue(w); total += number * unit; number = null }
            w.startsWith("quart") -> { // "un quart d'heure", "trois quarts d'heure", "une heure et quart"
                if (unit != null) { total += unit / 4; number = null }
                else if ("heure" in p.drop(i + 1).take(2)) { total += (number ?: 1) * 900; number = null; unit = 60; i = p.indexOf("heure") }
            }
            w.startsWith("demi") -> { // "une demi-heure", "une heure et demie"
                if (unit != null) total += unit / 2
                else if (p.getOrNull(i + 1) == "heure") { total += 1800; number = null; unit = 60; i++ }
            }
        }
        i++
    }
    if (number != null) total += number * (when (unit) { 3600 -> 60; 60 -> 1; null -> defaultUnit; else -> null } ?: 0)
    return total.takeIf { it > 0 }
}

/** The last unit said, for "dix minutes, non, quinze". */
fun lastUnit(words: List<Word>) = words.flatMap { pieces(it.raw) }.mapNotNull { UNITS[it] }.lastOrNull()
