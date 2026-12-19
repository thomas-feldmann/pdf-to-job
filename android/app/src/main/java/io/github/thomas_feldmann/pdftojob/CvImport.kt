package io.github.thomas_feldmann.pdftojob

// Reads a CV with plain rules, without AI. The same rules as in pdftojob/cvimport.py. No Android classes here.

const val MAX_PAGES = 12

/** A letter of a PDF page. x and y are the left end of its base line, counted from the top left corner of the page. */
data class Glyph(val text: String, val x: Double, val y: Double, val width: Double, val size: Double)

data class Line(val left: Double, val top: Double, val right: Double, val bottom: Double, val text: String) {
    val middle get() = (top + bottom) / 2
}

data class Page(val width: Double, val lines: List<Line>)

data class Wishes(val title: String, val titles: List<String>, val skills: List<String>, val near: List<String>, val country: String = "")

private val Headings = mapOf(
    "experience" to "(?:work |professional |relevant )?experience|employment(?: history)?|career(?: history)?|work history" +
        "|berufserfahrung(?:en)?|(?:beruflicher )?werdegang|berufspraxis|berufliche stationen",
    "education" to "education(?: and training)?|(?:schul- und )?(?:berufs)?ausbildung|bildungsweg|bildung|studium|schulbildung",
    "projects" to "(?:own |personal |eigene |private )?(?:projects|projekte?)",
    "skills" to "(?:technical |key |core |it |professional )?skills|(?:it-|edv-|fach)?kenntnisse|f[äa]higkeiten|kompetenzen|technologies" +
        "|kenntnisse und f[äa]higkeiten",
    "languages" to "languages?|sprach(?:en|kenntnisse)",
    "interests" to "(?:hobbies|interests)(?: (?:and|&) (?:hobbies|interests))?|hobbys?|interessen|hobbys und interessen",
    "summary" to "summary|(?:about me|profile|profil)|(?:ü|u)ber mich|kurzprofil|personal statement",
    "contact" to "contact(?: details)?|kontakt(?:daten)?|pers(?:ö|o)nliche daten|personal details",
    "courses" to "certifi(?:cates|cations)|courses|zertifikate|weiterbildung(?:en)?",
).mapValues { Regex(it.value) }

private const val MONTH = "(?:[$D]{1,2}[./]|(?:jan|feb|m[aä]r|apr|ma[iy]|jun|jul|aug|sep|o[ck]t|nov|de[cz])[a-zä]*\\.?[$S]+)"
private const val DAY = "(?:[$D]{1,2}\\.)?$MONTH?(?:19|20)[$D][$D]"
private const val NOW = "today|present|now|current|heute|jetzt|aktuell|laufend"
private val Period = anyCase(
    "(?<![$W.])(?:(?:since|seit|ab)[$S]+$DAY|$DAY[$S]*(?:[-–—]|to|bis|until)[$S]*(?:$DAY|$NOW)" +
        "|(?<![$D]\\.)$MONTH?(?:19|20)[$D][$D])(?![$W])",
)
private val Ongoing = anyCase("(?<![$W])(?:since|seit|$NOW)(?![$W])")
private val Bullet = Regex("^[$S]*[-•*▪●‣–·›»][$S]+")
private val NoJob = anyCase("(?<![$W])(?:projekte?|projects?|elternzeit|parental leave|arbeitssuchend|job search|sabbatical|auszeit)(?![$W])")
private val Extra = anyCase("[$S]*[(\\[](?:[a-z*]{1,3}[$S]*[/|][$S]*){1,3}[a-z*]{1,3}[)\\]]")
private val Name = Regex("(?:[\\p{L}\\p{Nl}\\p{No}][$W.'’-]*[$S]+){1,3}[\\p{L}\\p{Nl}\\p{No}][$W'’-]+")
private val NoName = anyCase("lebenslauf|curriculum|vitae|resume")
private val Label = Regex("^[^,:(]{2,40}:[$S]+")
private val Separator = Regex("[,;•|·●▪](?![^(]*\\))")
private val LineEnd = Regex("\\r\\n|[\\n\\r\\u000B\\f\\u001C-\\u001E\\u0085\\u2028\\u2029]")
private val NoLetters = Regex("[^$W]+")

/** A scan has no text that could be read. */
fun hasText(text: String) = NoLetters.replace(text, "").size >= 40

/** Puts the letters of a page together to lines. A wide gap ends a line, because another column may start there. */
fun toLines(glyphs: List<Glyph>): List<Line> {
    val rows = mutableListOf<MutableList<Glyph>>()
    for (glyph in glyphs.filter { it.text.isNotBlank() }.sortedBy { it.y }) {
        // Two columns can have rows at almost the same height, so look at the nearest rows only.
        val row = rows.takeLast(4).lastOrNull { kotlin.math.abs(it.last().y - glyph.y) < 0.2 * minOf(it.last().size, glyph.size) }
        if (row == null) rows.add(mutableListOf(glyph)) else row.add(glyph)
    }
    val lines = mutableListOf<Line>()
    for (row in rows) {
        var part = mutableListOf<Glyph>()
        val text = StringBuilder()
        fun finish() {
            if (part.isEmpty()) return
            lines += Line(part.first().x, part.minOf { it.y - 0.8 * it.size }, part.maxOf { it.x + it.width }, part.maxOf { it.y + 0.2 * it.size }, text.toString().oneLine())
            part = mutableListOf()
            text.clear()
        }
        var end = 0.0
        for (glyph in row.sortedBy { it.x }) {
            val gap = glyph.x - end
            if (part.isNotEmpty() && gap > glyph.size) finish()
            else if (part.isNotEmpty() && gap > 0.1 * glyph.size) text.append(' ')
            end = if (part.isEmpty()) glyph.x + glyph.width else maxOf(end, glyph.x + glyph.width)
            part.add(glyph)
            text.append(glyph.text)
        }
        finish()
    }
    return lines
}

/** Puts the lines of all pages in reading order. Many CVs have a sidebar, which is read on its own. */
fun readColumns(pages: List<Page>): String {
    val main = mutableListOf<String>()
    val side = mutableListOf<String>()
    for (page in pages) {
        val at = findGutter(page.lines, page.width)
        if (at == null) {
            main += rows(page.lines)
            continue
        }
        val (left, right) = page.lines.partition { it.left < at }
        main += rows(if (at > page.width / 2) left else right)
        side += rows(if (at > page.width / 2) right else left)
    }
    return main.joinToString("\n") + if (side.isEmpty()) "" else "\n\u000C\n" + side.joinToString("\n")
}

/** Returns the x position of the empty strip between two columns, or null. */
private fun findGutter(lines: List<Line>, width: Double): Double? {
    var length = 0
    var at: Double? = null
    var start: Int? = null
    val steps = (width * 0.2).toInt() until (width * 0.8).toInt()
    for (x in steps.toList() + null) {
        if (x != null && lines.count { it.left < x && x < it.right } <= lines.size / 40) {
            start = start ?: x
        } else if (start != null) {
            val end = (x ?: steps.last) - 1
            if (end - start >= length) {
                length = end - start
                at = (start + end) / 2.0
            }
            start = null
        }
    }
    if (at == null || length < 5) return null
    val (left, right) = lines.partition { it.left < at }
    for (side in listOf(left, right)) {
        // A column of dates belongs to the jobs beside it and must not be read on its own.
        if (side.size < 6 || side.count { Period.containsMatchIn(it.text) && it.text.size < 30 } > side.size * 0.3) return null
    }
    return at
}

/** Joins what stands side by side, such as a job title on the left and its period on the right. */
private fun rows(lines: List<Line>): List<String> {
    val found = mutableListOf<MutableList<Line>>()
    for (line in lines.sortedBy { it.middle }) {
        val row = found.lastOrNull()
        if (row != null && row[0].top < line.middle && line.middle < row[0].bottom && row.all { line.left >= it.right || line.right <= it.left }) row.add(line)
        else found.add(mutableListOf(line))
    }
    return found.map { row -> row.sortedBy { it.left }.joinToString(" | ") { it.text } }
}

private class Section(val kind: String) {
    val lines = mutableListOf<String>()
}

/** What stands before the first heading of a column has the kind "top". */
private fun splitSections(text: String): List<Section> {
    val parts = mutableListOf(Section("top"))
    for (raw in text.replace("\n\u000C\n", "\n\u0000\n").split(LineEnd)) {
        if (raw == "\u0000") {
            parts += Section("top")
            continue
        }
        val line = raw.oneLine()
        val bare = line.trim(' ', ':', '•', '|').lowercase()
        val kind = Headings.entries.firstOrNull { it.value.matches(bare) }?.key
        if (kind != null) parts += Section(kind) else parts.last().lines += line
    }
    return parts
}

private fun isShort(line: String) = line.isNotEmpty() && line.size <= 90 && !Bullet.containsMatchIn(line)

private class Entry(val title: String, val period: String)

/** Splits a section into entries. Each one is recognised by its period, such as "2019 - 2021". */
private fun entries(lines: List<String>): List<Entry> {
    // A year inside a sentence is no period: what is left beside it must be short.
    val starts = lines.mapIndexedNotNull { i, line ->
        val hit = Period.find(line)
        if (hit != null && !Bullet.containsMatchIn(line) && line.size - hit.value.size <= 60) i to hit else null
    }
    val titleAbove = starts.isNotEmpty() && !Period.containsMatchIn(lines.firstOrNull { it.isNotEmpty() } ?: "")

    class Start(val head: Int, val period: String, val at: Int, val rest: String)
    val begin = mutableListOf<Start>()
    for ((i, hit) in starts) {
        val line = lines[i]
        val rest = Regex("\\([$S]*\\)").replace(line.substring(0, hit.range.first) + " " + line.substring(hit.range.last + 1), "")
            .trim(' ', '|', ',', ';', ':', '–', '—', '-')
        var head = i
        if (rest.isEmpty() && titleAbove) {
            while (head > 0 && i - head < 2 && isShort(lines[head - 1]) && (begin.isEmpty() || head - 1 > begin.last().at)) head--
        }
        begin += Start(head, hit.value, i, rest)
    }
    return begin.mapIndexed { n, it ->
        val end = begin.getOrNull(n + 1)?.head ?: lines.size
        val below = if (it.at + 1 < end) lines.subList(it.at + 1, end) else emptyList()
        val body = listOf(it.rest) + lines.subList(it.head, it.at) + below
        Entry((body.firstOrNull { x -> x.isNotEmpty() } ?: "").cut(300), it.period)
    }
}

/** Splits lists such as "Systems: Linux (Debian, Ubuntu), Windows" into their items. */
private fun items(lines: List<String>): List<String> {
    val found = LinkedHashMap<String, String>()
    for (line in lines) {
        for (raw in Label.replace(Bullet.replace(line, ""), "").split(Separator)) {
            val part = raw.trim(' ', '.', '-', '–')
            if (part.size in 2..60 && part.parts().size <= 7) found.putIfAbsent(part.lowercase(), part)
        }
    }
    return found.values.take(80)
}

/** Finds the job titles and skills of a CV. It is a draft that the user checks. */
fun parseCv(text: String): Wishes {
    val parts = splitSections(text)
    val top = parts.filter { it.kind == "top" }.flatMap { it.lines }.flatMap { it.split(" | ") }.filter { it.isNotEmpty() }
    val name = top.take(12).firstOrNull { Name.matches(it) && !NoName.containsMatchIn(it) }
    val after = if (name == null) top else top.drop(top.indexOf(name) + 1)
    val headline = after.take(2).firstOrNull { isShort(it) && "@" !in it && !Regex("[$D]{3}").containsMatchIn(it) } ?: ""
    val jobs = parts.filter { it.kind == "experience" }.flatMap { entries(it.lines).take(60) }
    val skills = parts.filter { it.kind == "skills" }.flatMap { items(it.lines) }
    val titles = jobs.map { cleanTitle(it.title) }.filter { it.isNotEmpty() }.distinct().filter { !NoJob.containsMatchIn(it) }
    val now = jobs.firstOrNull { Ongoing.containsMatchIn(it.period) && !NoJob.containsMatchIn(it.title) }?.let { cleanTitle(it.title) } ?: ""
    return Wishes(now.ifEmpty { titles.firstOrNull() ?: cleanTitle(headline) }, titles.take(20), skills, emptyList())
}

private val LastBrackets = Regex("[$S]*\\([^()]*\\)[$S]*$")
private val AfterTitle = Regex("[$S]+(?:at|bei|@)[$S]+|[$S]*[|,][$S]*|[$S]+[–—-][$S]+")
private val Ending = Regex("/(?:-?in|frau|r)(?![$W])")

private fun cleanTitle(title: String): String =
    Ending.replace(LastBrackets.replace(Extra.replace(title, ""), "").split(AfterTitle, 2)[0], "").stripped().cut(100)
