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
