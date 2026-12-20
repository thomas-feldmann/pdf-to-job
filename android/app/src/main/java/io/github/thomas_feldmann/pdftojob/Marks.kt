package io.github.thomas_feldmann.pdftojob

// Which words of an ad fit the CV. The same rules as in pdftojob/static/app.js and base.js.

/** One line of "Why this rating?": the points, the word that brought them and the text behind it. */
data class Reason(val points: String, val word: String, val rest: String) {
    /** Only words that brought points are marked. */
    val good get() = word.isNotEmpty() && !points.startsWith("-")
}

private val Points = Regex("([+-][0-9.]+) (.*)")
private val LostSpace = Regex("(?m)^[ \\u00A0](?=[^$S])")
private val Found = Regex("(title|text|close by): (.*)")
private val Places = mapOf("title" to "in the title", "text" to "in the ad", "close by" to "is close by")

fun reason(line: String): Reason {
    val (points, rest) = Points.matchEntire(line)?.destructured ?: return Reason("", "", line)
    val (where, word) = Found.matchEntire(rest)?.destructured ?: return Reason(points, "", rest)
    return Reason(points, word, Places.getValue(where))
}

/** The words that brought points in the title or the text. */
fun hits(reasons: List<String>): List<String> = reasons.map(::reason).filter { it.good && it.rest != Places["close by"] }.map { it.word }.distinct()

/** Some job sites put a lost space at the start of a line. */
fun tidy(text: String) = text.replace(LostSpace, "")

/** The places of these words in a text, only as whole words. */
fun marks(text: String, words: List<String>): List<IntRange> {
    if (words.isEmpty()) return emptyList()
    val any = words.sortedByDescending { it.length }.joinToString("|") { Regex.escape(it) }
    return anyCase("(?<![$W])(?:$any)(?![$W])").findAll(text).map { it.range }.toList()
}
