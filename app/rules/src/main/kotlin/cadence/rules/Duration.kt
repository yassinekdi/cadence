package cadence.rules

/** Durations in one language. */
internal class Durations(
    private val numbers: Map<String, Int>,
    private val units: Map<String, Int>,
    private val quarter: Set<String>,
    private val half: Set<String>,
    /** Between a fraction and its unit: "half [an] hour" */
    private val between: Set<String>,
) {
    /** "1h30" -> 1 h 30, "vingt-cinq" -> vingt cinq */
    private fun cut(w: Word) = pieces(w.raw).flatMap { Regex("\\d+|[a-z]+").findAll(it).map { m -> m.value } }

    private fun value(piece: String) = piece.toIntOrNull() ?: numbers[piece]

    fun isNumber(w: Word) = cut(w).firstOrNull()?.let { value(it) != null || it in quarter || it in half } == true
    fun knows(w: Word) = cut(w).all { value(it) != null || it in units || it in quarter || it in half }

    /** The last unit said, for "dix minutes, non, quinze". */
    fun lastUnit(words: List<Word>) = words.flatMap(::cut).mapNotNull { units[it] }.lastOrNull()

    /** "deux heures quinze" -> 8100. Null while there is no number with a unit. [defaultUnit] is used for a number alone. */
    fun seconds(words: List<Word>, defaultUnit: Int? = null): Int? {
        val p = words.flatMap(::cut)
        var total = 0.0
        var number: Double? = null
        var unit: Int? = null
        var i = 0
        while (i < p.size) {
            val w = p[i]
            val value = value(w)
            val part = if (w in quarter) 0.25 else if (w in half) 0.5 else null
            when {
                value != null -> number = when {
                    number == null -> value.toDouble()
                    number == 4.0 && value == 20 && "quatre" in numbers -> 80.0
                    value == 100 -> number * 100
                    else -> number + value
                }
                w in units -> {
                    val said = number ?: if (p.getOrNull(i - 1) in setOf("a", "an")) 1.0 else null // "an hour"
                    if (said != null) { unit = units.getValue(w); total += said * unit; number = null }
                }
                part != null -> {
                    // "un quart d'heure", "half an hour", "three quarters of an hour"
                    val u = (i + 1 until p.size).firstOrNull { p[it] !in between }?.takeIf { p[it] in units }
                    if (u != null) {
                        unit = units.getValue(p[u])
                        // "two and a half hours", but "une demi-heure"
                        total += if (number != null && "and" in p.subList(maxOf(0, i - 2), i)) (number + part) * unit else (number ?: 1.0) * part * unit
                        if (unit == 3600) unit = 60 // "half an hour ten" is half an hour and ten seconds at most
                        number = null
                        i = u
                    } else if (unit != null) { total += unit * part; number = null } // "une heure et demie"
                }
            }
            i++
        }
        if (number != null) total += number * (when (unit) { 3600 -> 60; 60 -> 1; null -> defaultUnit; else -> null } ?: 0)
        return total.toInt().takeIf { it > 0 }
    }
}

internal val FRENCH_DURATIONS = Durations(
    numbers = mapOf("un" to 1, "une" to 1, "deux" to 2, "trois" to 3, "quatre" to 4, "cinq" to 5, "six" to 6, "sept" to 7,
        "huit" to 8, "neuf" to 9, "dix" to 10, "onze" to 11, "douze" to 12, "treize" to 13, "quatorze" to 14, "quinze" to 15,
        "seize" to 16, "vingt" to 20, "vingts" to 20, "trente" to 30, "quarante" to 40, "cinquante" to 50, "soixante" to 60, "cent" to 100),
    units = mapOf("heure" to 3600, "heures" to 3600, "h" to 3600, "minute" to 60, "minutes" to 60, "min" to 60, "mn" to 60,
        "seconde" to 1, "secondes" to 1, "sec" to 1, "s" to 1),
    quarter = words("quart quarts"),
    half = words("demi demie"),
    between = words("d de"),
)

internal val ENGLISH_DURATIONS = Durations(
    numbers = mapOf("one" to 1, "two" to 2, "three" to 3, "four" to 4, "five" to 5, "six" to 6, "seven" to 7, "eight" to 8, "nine" to 9,
        "ten" to 10, "eleven" to 11, "twelve" to 12, "thirteen" to 13, "fourteen" to 14, "fifteen" to 15, "sixteen" to 16,
        "seventeen" to 17, "eighteen" to 18, "nineteen" to 19, "twenty" to 20, "thirty" to 30, "forty" to 40, "fifty" to 50,
        "sixty" to 60, "seventy" to 70, "eighty" to 80, "ninety" to 90, "hundred" to 100),
    units = mapOf("hour" to 3600, "hours" to 3600, "h" to 3600, "minute" to 60, "minutes" to 60, "min" to 60, "mins" to 60,
        "second" to 1, "seconds" to 1, "sec" to 1, "s" to 1),
    quarter = words("quarter quarters"),
    half = words("half"),
    between = words("of a an"),
)
