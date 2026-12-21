package io.github.thomas_feldmann.pdftojob

// Rates an ad from 0 to 5 stars and says why. The same rules as in pdftojob/rating.py and cvimport.rules().

class Rule(val words: List<String>, val points: Double) {
    private val patterns = words.map { it to anyCase("(?<![$W])${Regex.escape(it)}(?![$W])") }

    /** Returns the first word that occurs in the text as a whole word, or null. */
    fun find(text: String): String? = patterns.firstOrNull { it.second.containsMatchIn(text) }?.first
}

class Rating(val stars: Int, val reasons: List<String>)

private const val PLACE_POINTS = 0.5
private const val FAR_LIMIT = 3

/** The rating rules that fit the wishes. */
class Rules(wishes: Wishes) {
    private val title: List<Rule>
    private val text: List<Rule>
    private val near = Rule(wishes.near, PLACE_POINTS)

    init {
        val (exact, loose) = titleWords(wishes.title)
        val others = wishes.titles.filter { it.isNotEmpty() && it != wishes.title }
        title = listOfNotNull(Rule(exact, 3.0), loose?.let { Rule(listOf(it), 2.0) }, Rule(others, 1.0).takeIf { others.isNotEmpty() })
        val skills = LinkedHashMap<String, Rule>()
        for (skill in wishes.skills) { // "Linux (Debian, Ubuntu)" counts once, for any of its names.
            val names = skill.split('(', ')', ',', ';', '/').map { it.stripped() }.filter { it.size > 1 }
            if (names.isNotEmpty()) skills[names[0].lowercase()] = Rule(names, 0.25)
        }
        text = skills.values.toList()
    }

    fun isWanted(adTitle: String) = title.any { it.find(adTitle) != null }

    fun rate(ad: Ad): Rating {
        var points = 0.0
        val reasons = mutableListOf<String>()
        fun add(more: Double, why: String) {
            points += more
            reasons += "+${if (more % 1 == 0.0) more.toInt() else more} $why"
        }
        for (rule in title) rule.find(ad.title)?.let { add(rule.points, "title: $it") }
        if (reasons.isEmpty()) return Rating(0, listOf("no wanted word in the title"))
        val both = ad.title + " " + ad.text
        for (rule in text) rule.find(both)?.let { add(rule.points, "text: $it") }
        var limit = 5
        val place = near.find(ad.location)
        if (place != null) {
            add(PLACE_POINTS, "close by: $place")
        } else if (ad.remote) {
            add(PLACE_POINTS, "remote")
        } else if (near.words.isNotEmpty()) {
            limit = FAR_LIMIT
            reasons += "too far away: at most $limit stars"
        }
        return Rating((points + 0.5).toInt().coerceIn(0, limit), reasons)
    }
}

// German job titles and their English words, so that ads in English fit, too. Female forms end in "in". As in pdftojob/cvimport.py.
private val EnglishPhrases = mapOf(
    "fachinformatiker für systemintegration" to "System Administrator",
    "fachinformatiker für anwendungsentwicklung" to "Software Developer",
)
private val EnglishWords = mapOf(
    "systemadministrator" to "System Administrator", "netzwerkadministrator" to "Network Administrator",
    "datenbankadministrator" to "Database Administrator", "softwareentwickler" to "Software Developer",
    "webentwickler" to "Web Developer", "anwendungsentwickler" to "Application Developer", "entwickler" to "Developer",
    "systemingenieur" to "Systems Engineer", "softwareingenieur" to "Software Engineer", "ingenieur" to "Engineer",
    "netzwerktechniker" to "Network Technician", "servicetechniker" to "Service Technician", "systemtechniker" to "Systems Technician",
    "techniker" to "Technician", "berater" to "Consultant", "projektleiter" to "Project Manager", "teamleiter" to "Team Lead",
    "systemarchitekt" to "Systems Architect", "architekt" to "Architect", "datenanalyst" to "Data Analyst",
    "supportmitarbeiter" to "Support Specialist", "kundenberater" to "Customer Advisor", "fachinformatiker" to "IT Specialist",
    "informatiker" to "Computer Scientist", "buchhalter" to "Accountant", "verkäufer" to "Sales Assistant", "koch" to "Cook",
    "lehrer" to "Teacher", "elektriker" to "Electrician", "mechaniker" to "Mechanic", "krankenpfleger" to "Nurse",
    "pflegefachkraft" to "Nurse", "grafiker" to "Graphic Designer", "sachbearbeiter" to "Clerk",
)

/** The English words for a German job title, such as "Linux System Administrator", or "" if there are none. */
fun englishTitle(title: String): String {
    EnglishPhrases[title.lowercase()]?.let { return it }
    var changed = false
    val words = title.split(' ').filter { it.isNotEmpty() }.map { word ->
        val lower = word.lowercase()
        val it = lower.startsWith("it-")
        val base = if (it) lower.drop(3) else lower
        val english = EnglishWords[base] ?: if (base.endsWith("in")) EnglishWords[base.dropLast(2)] else null
        if (english != null) {
            changed = true
            (if (it) "IT " else "") + english
        } else word
    }
    return if (changed) words.joinToString(" ") else ""
}

/** Spellings of the whole title, its English words, and its last words as a weaker sign. */
private fun titleWords(title: String): Pair<List<String>, String?> {
    val english = englishTitle(title)
    val exact = (listOf(title, title.replace("-", " "), anyCase("(?<![$W])IT (?=[$W])").replace(title, "IT-")) +
        listOfNotNull(english.ifEmpty { null })).distinct()
    val parts = title.split(Regex("[$S-]+"))
    val loose = if (parts.size > 1 && parts.last().size >= 12) parts.last() else if (parts.size > 2) parts.takeLast(2).joinToString(" ") else ""
    return exact to loose.takeIf { it.isNotEmpty() && it !in exact }
}
