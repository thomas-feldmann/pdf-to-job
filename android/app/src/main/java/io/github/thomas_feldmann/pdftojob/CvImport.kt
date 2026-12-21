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
    "attachments" to "anlagen?|anh(?:ä|a)nge?|attachments?|enclosures?",
).mapValues { Regex(it.value) }

private const val MONTH = "(?:[$D]{1,2}[./]|(?:jan|feb|m[aä]r|apr|ma[iy]|jun|jul|aug|sep|o[ck]t|nov|de[cz])[a-zä]*\\.?[$S]+)"
private const val DAY = "(?:[$D]{1,2}\\.)?$MONTH?(?:19|20)[$D][$D]"
private const val NOW = "today|present|now|current|heute|jetzt|aktuell|laufend"
private val Period = anyCase(
    "(?<![$W.])(?:(?:since|seit|ab)[$S]+$DAY|$DAY[$S]*(?:[-–—]|to|bis|until)[$S]*(?:$DAY|$NOW)" +
        "|(?<![$D]\\.)$MONTH?(?:19|20)[$D][$D])(?![$W])",
)
private val Ongoing = anyCase("(?<![$W])(?:since|seit|$NOW)(?![$W])")
private val Bullet = Regex("^[$S]*[-+•*▪●‣–·›»][$S]+")
private val NoJob = anyCase("(?<![$W])(?:projekte?|projects?|elternzeit|parental leave|arbeitssuchend|job search|sabbatical|auszeit)(?![$W])")
private val Extra = anyCase("[$S]*[(\\[](?:[a-z*]{1,3}[$S]*[/|][$S]*){1,3}[a-z*]{1,3}[)\\]]")
private val Name = Regex("(?:[\\p{L}\\p{Nl}\\p{No}][$W.'’-]*[$S]+){1,3}[\\p{L}\\p{Nl}\\p{No}][$W'’-]+")
private val NoName = anyCase("lebenslauf|curriculum|vitae|resume")
private val Inline = Regex("^(\\p{L}[^:•|]{1,38}?) ?: +(\\S.*)$")
private val Group = Regex("^(\\p{L}[^:•|,;()]{1,38}?)[$S]*:(?:[$S]+(.*))?$")
private val AnySeparator = Regex("[,;•|·●▪]")
private val Level = anyCase(
    "(?:muttersprache|native(?: speaker)?|mother tongue|flie(?:ß|ss)end|fluent|business fluent|verhandlungssicher" +
        "|sehr gut|gut|good|grundkenntnisse|basic|basics|[abc][12](?:[$S]*[-/][$S]*[abc][12])?)(?:[$S]*\\(.*\\))?",
)
// Words that name a group of skills. A row such as "Storage | RAID | LVM" starts with a group only if it is one of these.
private val Category = anyCase(
    "(?:[$W]*(?:systeme?|systems?)|betriebssysteme|operating systems|storage|speicher|server[$W]*|netzw[$W]*|network[$W]*" +
        "|support|cloud|devops|virtuali[sz][$W]*|datenbank[$W]*|databases?|programmier[$W]*|programming|(?:programming )?languages" +
        "|sprachen|frameworks?|tools?|werkzeuge|software|hardware|security|sicherheit|it-sicherheit|office|methoden|methods" +
        "|monitoring|automati[sz][$W]*|web|frontend|backend|mobile|testing|tests?|design|management|soft skills|sonstiges|other" +
        "|weitere|more|(?:aus |from )?(?:eigenen |own |private |privaten )?projekten?|(?:from )?(?:own |personal )?projects)",
)
private val TableCell = Regex("^([^,;|()]{2,40}?)[$S]+\\|[$S]+([^|]*[,;][^|]*)$")
private val Quotes = "„“\"'»«"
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
    var blank = true // Was the line before empty?
    var inline = false // Did the current section start with "Heading: text"?
    for (raw in text.replace("\n\u000C\n", "\n\u0000\n").split(LineEnd)) {
        if (raw == "\u0000") {
            parts += Section("top")
            blank = true; inline = false
            continue
        }
        val line = raw.oneLine()
        var bare = line.trim(' ', ':', '•', '|', '#').lowercase()
        if (bare.parts().size >= 4 && bare.parts().all { it.size <= 3 }) bare = bare.replace(" ", "") // "A t t a c h m e n t s"
        val kind = Headings.entries.firstOrNull { it.value.matches(bare) }?.key
        // "Kenntnisse: Linux, Debian" is a heading with its first line. Inside an entry such a line stays text,
        // so it only counts after an empty line, at the top or after another such line.
        val label = if (kind == null && (blank || inline || parts.last().kind == "top")) Inline.matchEntire(line) else null
        val labelKind = label?.let { found -> Headings.entries.firstOrNull { it.value.matches(found.groupValues[1].lowercase()) }?.key }
        when {
            kind != null -> { parts += Section(kind); inline = false }
            labelKind != null -> { parts += Section(labelKind).apply { lines += label.groupValues[2] }; inline = true }
            else -> parts.last().lines += line
        }
        blank = line.isEmpty()
    }
    return parts
}

private fun isShort(line: String) = line.isNotEmpty() && line.size <= 90 && !Bullet.containsMatchIn(line)

private class Entry(val title: String, val period: String, val place: String = "")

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
        val body = (listOf(it.rest) + lines.subList(it.head, it.at) + below).filter { x -> x.isNotEmpty() }
        val place = body.getOrNull(1)?.takeIf { x -> isShort(x) && !x.endsWith(".") }.orEmpty()
        Entry((body.firstOrNull() ?: "").cut(300), it.period, place.cut(300))
    }
}

/** Joins words that were split at the end of a line, such as "Linux-" and "Distributionen". */
private fun joinBroken(lines: List<String>): List<String> {
    val found = mutableListOf<String>()
    for (line in lines) {
        val first = line.firstOrNull()
        if (found.isNotEmpty() && Regex("\\p{L}-$").containsMatchIn(found.last()) && first != null && first.isLetter()) {
            found[found.size - 1] = found.last().dropLast(1) + (if (first.isUpperCase()) "-" else "") + line
        } else {
            found += line
        }
    }
    return found
}

/** Pairs of group and line. Groups are "Systems: Linux, Windows" or a short line above a line with several items. As grouped() in cvimport.py. */
private fun grouped(raw: List<String>): List<Pair<String, String>> {
    val lines = joinBroken(raw.filter { it.isNotBlank() }).map { Bullet.replace(it, "").trim() }
    // A table with the group in the first cell: "Storage | RAID, LVM, iSCSI"
    if (lines.count { TableCell.matches(it) } >= 2) {
        val found = mutableListOf<Pair<String, String>>()
        for (line in lines) {
            val hit = TableCell.matchEntire(line)
            val first = line.split(",")[0].parts()
            found += when {
                hit != null && hit.groupValues[1].parts().size <= 4 -> hit.groupValues[1].trim() to hit.groupValues[2]
                // The cells ran together: "Own projects nginx, Git"
                hit == null && "|" !in line && first.size >= 3 -> first.dropLast(1).joinToString(" ") to first.last() + line.substring(line.split(",")[0].length)
                else -> (found.lastOrNull()?.first ?: "") to line
            }
        }
        return found
    }
    // Rows of single cells: "Storage | RAID / mdadm | LVM", the first cell naming the group.
    val rows = lines.map { it.split(" | ") }
    val named = rows.count { it.size >= 3 && Category.matches(it[0].trim()) }
    val aboveList = (0 until lines.size - 1).any { !AnySeparator.containsMatchIn(lines[it]) && AnySeparator.containsMatchIn(lines[it + 1]) }
    if (named >= 2 && !aboveList) {
        val found = mutableListOf<Pair<String, String>>()
        var group = ""
        for (whole in rows) {
            var row = whole
            val first = row[0].parts()
            if (Category.matches(row[0].trim()) && row.size >= 2) {
                group = row[0].trim(); row = row.drop(1)
            } else if (first.size >= 2 && Category.matches(first.dropLast(1).joinToString(" "))) { // "Own projects nginx | Git"
                group = first.dropLast(1).joinToString(" "); row = listOf(first.last()) + row.drop(1)
            }
            found += row.map { group to it }
        }
        return found
    }
    // One short line above a list can be an item that stands alone. Only a pattern that repeats shows groups.
    val alone = (0 until lines.size - 1).filter {
        val x = lines[it]
        !AnySeparator.containsMatchIn(x) && x.parts().size <= 4 && !Level.matches(x) &&
            AnySeparator.containsMatchIn(lines[it + 1]) && !Group.matches(lines[it + 1])
    }.toSet().takeIf { it.size >= 2 } ?: emptySet()
    val found = mutableListOf<Pair<String, String>>()
    var group = ""
    for ((i, line) in lines.withIndex()) {
        val cells = line.split(" | ")
        if (cells.size >= 2 && cells.all { Category.matches(it.trim()) }) continue // Headings of a grid with several columns
        val label = Group.matchEntire(line)
        when {
            label != null -> {
                group = label.groupValues[1].trim()
                if (label.groupValues[2].isNotEmpty()) found += group to label.groupValues[2]
            }
            i in alone -> group = line
            else -> found += group to line
        }
    }
    return found
}

/** Splits lists such as "Systems: Linux (Debian, Ubuntu), Windows" into their items. */
private fun items(lines: List<String>): List<String> {
    val found = LinkedHashMap<String, String>()
    for ((_, line) in grouped(lines)) {
        for (raw in line.split(Separator)) {
            val part = raw.trim(' ', '.', '-', '–')
            if (part.size in 2..60 && part.parts().size <= 7) found.putIfAbsent(part.lowercase(), part)
        }
    }
    return found.values.take(80)
}

/** A quote from a reference letter ends a short list. */
private fun beforeQuote(lines: List<String>) = lines.indexOfFirst { it.isNotEmpty() && it[0] in Quotes }.let { if (it < 0) lines else lines.take(it) }

/** Finds the job titles and skills of a CV. It is a draft that the user checks. */
fun parseCv(text: String): Wishes {
    val parts = splitSections(text)
    val top = parts.filter { it.kind == "top" }.flatMap { it.lines }.flatMap { it.split(" | ") }.filter { it.isNotEmpty() }
    val name = top.take(12).firstOrNull { Name.matches(it) && !NoName.containsMatchIn(it) }
    val after = if (name == null) top else top.drop(top.indexOf(name) + 1)
    val headline = after.take(2).firstOrNull { isShort(it) && "@" !in it && !Regex("[$D]{3}").containsMatchIn(it) } ?: ""
    val jobs = parts.filter { it.kind == "experience" }.flatMap { entries(it.lines).take(60) }
    val skills = parts.filter { it.kind == "skills" }.flatMap { items(beforeQuote(it.lines)) }
    val titles = jobs.map { cleanTitle(it.title) }.filter { it.isNotEmpty() }.distinct().filter { !NoJob.containsMatchIn(it) }
    val now = jobs.firstOrNull { Ongoing.containsMatchIn(it.period) && !NoJob.containsMatchIn(it.title) }?.let { cleanTitle(it.title) } ?: ""
    val about = (top + parts.filter { it.kind == "contact" }.flatMap { it.lines }).joinToString("\n")
    val current = jobs.firstOrNull { Ongoing.containsMatchIn(it.period) && !NoJob.containsMatchIn(it.title) } ?: jobs.firstOrNull()
    return Wishes(now.ifEmpty { titles.firstOrNull() ?: cleanTitle(headline) }, titles.take(20), skills, nearPlace(about, current))
}

private val Town = Regex("(?<![$D-])[$D]{4,5}[ \\t]+([A-ZÄÖÜ][a-zäöüß]+(?:[ -][A-ZÄÖÜ][a-zäöüß]+)?)(?![$W-])")
private val PlaceName = Regex("[A-ZÄÖÜ][a-zäöüß]+(?:[ -](?:am |an der |im |bei )?[A-ZÄÖÜ][a-zäöüß]+){0,2}")
private val NotAPlace = anyCase("(?<![$W])(?:gmbh|ag|inc|ltd|llc|kg|se|corp|group|remote|home ?office|hosting|software|systems?|solutions?)(?![$W])")
private val PlaceSeparator = Regex("[$S]*[,|][$S]*")

/** A place the person can reach: the town of the address, else the place of the current job. A draft to check. As near_place() in pdftojob/cvimport.py. */
private fun nearPlace(about: String, job: Entry?): List<String> {
    Town.find(about)?.let { return listOf(it.groupValues[1]) }
    if (job == null) return emptyList()
    // "Admin, Example Ltd, Berlin" names the place in the title line, else it stands in the line below.
    for (parts in listOf(job.title.split(PlaceSeparator).drop(2), job.place.split(PlaceSeparator))) {
        val place = parts.lastOrNull().orEmpty()
        if (PlaceName.matches(place) && !NotAPlace.containsMatchIn(place)) return listOf(place)
    }
    return emptyList()
}

private val LastBrackets = Regex("[$S]*\\([^()]*\\)[$S]*$")
private val AfterTitle = Regex("[$S]+(?:at|bei|@)[$S]+|[$S]*[|,][$S]*|[$S]+[–—-][$S]+")
private val Ending = Regex("/(?:-?in|frau|r)(?![$W])")

private fun cleanTitle(title: String): String =
    Ending.replace(LastBrackets.replace(Extra.replace(title, ""), "").split(AfterTitle, 2)[0], "").stripped().cut(100)
