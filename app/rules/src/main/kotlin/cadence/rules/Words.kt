package cadence.rules

import java.text.Normalizer

private val ACCENTS = Regex("\\p{M}+")
private val DOUBLE = Regex("(.)\\1")
private val SILENT_END = Regex("(er|ez|e)$")

/** One heard word: [raw] goes into texts and names, [key] is compared with the rules (no capital, accent or punctuation). */
class Word(heard: String) {
    val raw = heard.trim('.', ',', '!', '?', ';', ':', '…', '"')
    val key = plain(raw)
}

fun plain(s: String) = Normalizer.normalize(s.lowercase().replace('’', '\''), Normalizer.Form.NFD).replace(ACCENTS, "").replace("œ", "oe")

/** Cuts "l'écran" or "vingt-cinq" into pieces. */
fun pieces(s: String) = plain(s).split(Regex("[^a-z0-9+]+")).filter { it.isNotEmpty() }

/** Same result for words that sound the same: "Telegram" and "télégramme", "Maps" and "map", "Marie" and "Mary". */
fun sound(piece: String): String {
    val s = piece.replace("ph", "f").replace(DOUBLE, "$1")
    val one = if (s.length > 3) s.removeSuffix("s") else s
    val short = if (one.length > 3) one.replace(SILENT_END, "") else one
    return short.replace(Regex("y$"), "i").replace(Regex("ian$"), "ien")
}

fun sounds(s: String) = pieces(s).map(::sound)

/** As one word, because "WhatsApp" may be heard as "whats app". */
internal fun joined(s: String) = sound(pieces(s).joinToString(""))

/** Roughly how it is pronounced: "Gmail" and "Jimmy" get close, "Yahoo" and "Yaou" the same. */
internal fun likenessKey(s: String): String {
    var key = pieces(s).joinToString("")
    for ((from, to) in LIKE) key = key.replace(from, to)
    return key.replace(DOUBLE, "$1")
}
private val LIKE = listOf("ph" to "f", "ou" to "u", "oo" to "u", "w" to "u", "y" to "i", "qu" to "k", "c" to "k", "ge" to "je",
    "gi" to "ji", "gm" to "jim", "jm" to "jim", "h" to "")

/** The same, for French ears: "Gmail", "Jmel" and "jumelle" get close. */
internal fun frenchLikenessKey(key: String) = key.replace("ai", "e")

/** 1 minus the share of letters to change, add or remove. */
internal fun alike(a: String, b: String): Double {
    if (a.isEmpty() || b.isEmpty()) return 0.0
    var row = IntArray(b.length + 1) { it }
    for (i in 1..a.length) {
        val next = IntArray(b.length + 1)
        next[0] = i
        for (j in 1..b.length) next[j] = minOf(row[j] + 1, next[j - 1] + 1, row[j - 1] + if (a[i - 1] == b[j - 1]) 0 else 1)
        row = next
    }
    return 1 - row[b.length].toDouble() / maxOf(a.length, b.length)
}
