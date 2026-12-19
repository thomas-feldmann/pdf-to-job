package io.github.thomas_feldmann.pdftojob

// HTML to readable plain text, like plain() in pdftojob/sources.py. No Android classes here.

private val Hidden = Regex("<(script|style)(?![$W]).*?</\\1>", setOf(RegexOption.IGNORE_CASE, RegexOption.DOT_MATCHES_ALL))
private val Item = anyCase("<li[^>]*>")
private val Break = anyCase("<(br|/p|/div|/h[$D]|/ul|/ol)(?![$W])[^>]*>")
private val Tag = Regex("<[^>]+>")
private val Blanks = Regex("[ \\t\\r\\f\\u000B]+")
private val EmptyLines = Regex(" ?\\n(?:[$S]*\\n)+")

fun plain(html: String): String {
    var text = Hidden.replace(unescape(html), " ")
    text = Item.replace(text, "\n- ")
    text = Break.replace(text, "\n")
    text = unescape(Tag.replace(text, " ")).replace('\u00A0', ' ')
    return EmptyLines.replace(Blanks.replace(text, " "), "\n\n").stripped()
}

private val Reference = Regex("&(#[0-9]+;?|#[xX][0-9a-fA-F]+;?|[^\\t\\n\\f <&#;]{1,32};?)")

/** These names also work without a semicolon. The first ones stand for the characters from 160 on. */
private val OldNames = ("nbsp iexcl cent pound curren yen brvbar sect uml copy ordf laquo not shy reg macr deg plusmn sup2 sup3 acute micro para " +
    "middot cedil sup1 ordm raquo frac14 frac12 frac34 iquest Agrave Aacute Acirc Atilde Auml Aring AElig Ccedil Egrave Eacute Ecirc Euml " +
    "Igrave Iacute Icirc Iuml ETH Ntilde Ograve Oacute Ocirc Otilde Ouml times Oslash Ugrave Uacute Ucirc Uuml Yacute THORN szlig agrave " +
    "aacute acirc atilde auml aring aelig ccedil egrave eacute ecirc euml igrave iacute icirc iuml eth ntilde ograve oacute ocirc otilde " +
    "ouml divide oslash ugrave uacute ucirc uuml yacute thorn yuml").split(" ").mapIndexed { i, name -> name to (160 + i).toChar().toString() }.toMap() +
    mapOf("amp" to "&", "lt" to "<", "gt" to ">", "quot" to "\"", "AMP" to "&", "LT" to "<", "GT" to ">", "QUOT" to "\"", "COPY" to "©", "REG" to "®")

private val Names = mapOf(
    "apos" to "'", "ndash" to "–", "mdash" to "—", "lsquo" to "‘", "rsquo" to "’", "sbquo" to "‚", "ldquo" to "“", "rdquo" to "”", "bdquo" to "„",
    "lsaquo" to "‹", "rsaquo" to "›", "bull" to "•", "hellip" to "…", "euro" to "€", "trade" to "™", "dagger" to "†", "Dagger" to "‡",
    "permil" to "‰", "prime" to "′", "Prime" to "″", "oline" to "‾", "frasl" to "⁄", "minus" to "−", "lowast" to "∗", "ensp" to "\u2002",
    "emsp" to "\u2003", "thinsp" to "\u2009", "zwnj" to "\u200C", "zwj" to "\u200D", "lrm" to "\u200E", "rlm" to "\u200F", "larr" to "←",
    "uarr" to "↑", "rarr" to "→", "darr" to "↓", "harr" to "↔", "rArr" to "⇒", "lArr" to "⇐", "hArr" to "⇔", "le" to "≤", "ge" to "≥", "ne" to "≠",
    "asymp" to "≈", "equiv" to "≡", "infin" to "∞", "radic" to "√", "sum" to "∑", "check" to "✓", "starf" to "★", "star" to "☆", "loz" to "◊",
    "OElig" to "Œ", "oelig" to "œ", "Scaron" to "Š", "scaron" to "š", "Yuml" to "Ÿ", "fnof" to "ƒ", "circ" to "ˆ", "tilde" to "˜",
    "Zcaron" to "Ž", "zcaron" to "ž", "Ccaron" to "Č", "ccaron" to "č", "Cacute" to "Ć", "cacute" to "ć", "Lstrok" to "Ł", "lstrok" to "ł",
    "Alpha" to "Α", "alpha" to "α", "beta" to "β", "gamma" to "γ", "Delta" to "Δ", "delta" to "δ", "lambda" to "λ", "mu" to "μ", "pi" to "π",
    "Sigma" to "Σ", "sigma" to "σ", "Omega" to "Ω", "omega" to "ω",
    "comma" to ",", "period" to ".", "colon" to ":", "semi" to ";", "excl" to "!", "quest" to "?", "lpar" to "(", "rpar" to ")", "lsqb" to "[",
    "rsqb" to "]", "sol" to "/", "bsol" to "\\", "num" to "#", "percnt" to "%", "plus" to "+", "equals" to "=", "ast" to "*", "commat" to "@",
    "lowbar" to "_", "hyphen" to "‐", "dash" to "‐", "dollar" to "$", "verbar" to "|", "grave" to "`", "Tab" to "\t", "NewLine" to "\n",
)

/** The characters 128 to 159 as old Windows pages mean them. */
private const val WINDOWS = "€\u0081‚ƒ„…†‡ˆ‰Š‹Œ\u008DŽ\u008F\u0090‘’“”•–—˜™š›œ\u009DžŸ"

internal fun unescape(text: String): String = if ('&' !in text) text else Reference.replace(text) { hit ->
    val name = hit.groupValues[1]
    if (name[0] == '#') {
        val digits = name.substring(1).trimEnd(';')
        number(if (digits[0] in "xX") digits.substring(1).toIntOrNull(16) else digits.toIntOrNull())
    } else {
        val bare = name.removeSuffix(";")
        (if (name.endsWith(';')) OldNames[bare] ?: Names[bare] else null)
            ?: (minOf(name.length, 8) downTo 2).firstNotNullOfOrNull { n -> OldNames[name.take(n)]?.plus(name.drop(n)) }
            ?: hit.value
    }
}

private fun number(code: Int?): String = when (code) {
    null, 0, in 0xD800..0xDFFF -> "\uFFFD"
    in 0x80..0x9F -> WINDOWS[code - 0x80].toString()
    in 1..8, 0xB, in 0xE..0x1F, 0x7F, in 0xFDD0..0xFDEF -> ""
    else -> if (code > 0x10FFFF) "\uFFFD" else if (code and 0xFFFE == 0xFFFE) "" else String(Character.toChars(code))
}
