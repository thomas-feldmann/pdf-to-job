package io.github.thomas_feldmann.pdftojob

// Android, the Java VM of the tests and Python disagree about \w, \s, \d and \b. These classes mean the same everywhere.
// They stand inside square brackets.
internal const val W = "\\p{L}\\p{N}_"
internal const val S = "\\t\\n\\u000B\\f\\r\\u001C-\\u0020\\u0085\\p{Z}"
internal const val D = "\\p{Nd}"
private val Space = Regex("[$S]+")

internal fun anyCase(pattern: String) = Regex(pattern, RegexOption.IGNORE_CASE)

/** The words of a text without the space between them. */
internal fun String.parts(): List<String> = split(Space).filter { it.isNotEmpty() }

internal fun String.oneLine() = parts().joinToString(" ")

private fun isSpace(c: Char) = c.isWhitespace() || c == '\u0085' || Character.isSpaceChar(c)

internal fun String.stripped() = trim(::isSpace)

/** The length in characters. An emoji counts once. */
internal val String.size get() = codePointCount(0, length)

internal fun String.cut(most: Int) = if (size <= most) this else substring(0, offsetByCodePoints(0, most))

/** "1 ad" or "3 ads" */
internal fun count(number: Int, one: String, many: String) = "$number ${if (number == 1) one else many}"
