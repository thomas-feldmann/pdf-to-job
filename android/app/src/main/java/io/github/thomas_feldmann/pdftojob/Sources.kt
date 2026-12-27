package io.github.thomas_feldmann.pdftojob

import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI
import java.net.URLEncoder
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneOffset
import org.json.JSONArray
import org.json.JSONObject

// Asks public job sites, like pdftojob/sources.py. No Android classes here.

data class Ad(
    val key: String, val title: String, val company: String = "", val location: String = "", val url: String = "",
    val posted: String = "", val text: String = "", val remote: Boolean = false,
)

internal const val BROAD_SEARCH = "https://feldmann-thomas.de/pdf-to-job/api/search"

/**
 * Asks the public PDF-to-Job server for the broad search. It returns Adzuna, whose key stays on the server, so a CV outside of remote tech also finds jobs.
 * Only the job title and the country leave the phone, as PRIVACY says. The phone rates the ads itself, so the server needs no skills, places or earlier titles.
 */
internal fun readBroadSearch(wishes: Wishes, post: Poster): Sequence<Ad> = sequence {
    val body = JSONObject()
        .put("title", wishes.title).put("titles", JSONArray()).put("skills", JSONArray()).put("near", JSONArray()).put("country", wishes.country)
    for (j in JSONObject(post(BROAD_SEARCH, body.toString())).list("jobs")) {
        val key = j.text("key")
        if (!key.startsWith("adzuna:")) continue // The phone already reads the remote boards itself.
        yield(Ad(key, j.text("title"), j.text("company"), j.text("location"), j.text("url"), j.text("posted"), plain(j.text("text")), j.optInt("remote") == 1))
    }
}

/** Returns the body of a web page, or throws an IOException. */
typealias Getter = (url: String) -> String

internal const val MAX_BYTES = 20_000_000
private const val HIMALAYAS_PAGES = 3
private const val BERLIN_PAGES = 3

fun download(url: String): String = request(url, "application/json, text/xml;q=0.9, */*;q=0.1", MAX_BYTES) {}.text

internal fun request(url: String, accept: String, limit: Int, send: (HttpURLConnection) -> Unit): WebPage {
    val connection = try {
        URI(url).toURL().openConnection() as HttpURLConnection
    } catch (e: Exception) { // A typed address can be wrong in many ways.
        throw IOException("invalid address")
    }
    try {
        connection.connectTimeout = 15_000
        connection.readTimeout = 30_000
        connection.setRequestProperty("User-Agent", "pdf-to-job (personal job search tool)")
        connection.setRequestProperty("Accept", accept)
        send(connection)
        if (connection.responseCode >= 400) throw IOException("error ${connection.responseCode}")
        val data = connection.inputStream.use { readLimited(it, limit) ?: throw IOException("answer is too large") }
        return WebPage(connection.url.toString(), data.decodeToString())
    } catch (e: OutOfMemoryError) { // The largest feed has 14 MB.
        throw IOException("answer is too large")
    } finally {
        connection.disconnect()
    }
}

/** Reads everything, or returns null if it is more than the limit. */
fun readLimited(stream: java.io.InputStream, limit: Int): ByteArray? {
    val found = java.io.ByteArrayOutputStream()
    val part = ByteArray(64 * 1024)
    while (true) {
        val count = stream.read(part)
        if (count < 0) return found.toByteArray()
        if (found.size() + count > limit) return null
        found.write(part, 0, count)
    }
}

/** A job site. type is the name in the configuration of the Python program. Without search it gives its newest ads. */
class Site(val type: String, val name: String, val onlyIn: String = "")

val Sites = listOf(
    Site("himalayas", "Himalayas"), Site("jobicy", "Jobicy"), Site("remoteok", "Remote OK"), Site("workingnomads", "Working Nomads"),
    Site("arbetsformedlingen", "Arbetsförmedlingen", "SE"), Site("germantechjobs", "GermanTechJobs", "DE"), Site("berlinstartupjobs", "Berlin Startup Jobs", "DE"),
    Site("swissdevjobs", "SwissDevJobs", "CH"), Site("devitjobs-uk", "DevITjobs UK", "GB"), Site("devitjobs-us", "DevITjobs US", "US"),
    Site("devitjobs-fr", "DevITjobs FR", "FR"), Site("devitjobs-nl", "DevITjobs NL", "NL"), Site("feinaactiva", "Feina Activa", "ES"),
)

/** Sites that list ads in English. They get the English words of a German title. */
private val EnglishSites = setOf("himalayas", "jobicy")

/** What a site is asked for: the title, or for some sites its English words. Sites without a search get "". As site_searches() in pdftojob/sources.py. */
fun query(site: Site, title: String): String = when (site.type) {
    in EnglishSites -> englishTitle(title).ifEmpty { title }
    "arbetsformedlingen" -> title
    else -> ""
}

/** The sites that have jobs for a country. Without a country these are all. */
fun sitesFor(country: String) = Sites.filter { country.isEmpty() || it.onlyIn.isEmpty() || it.onlyIn == country }

/** The name of the site that must be shown with an ad. */
fun siteName(key: String) = if (key.startsWith("adzuna:")) "Adzuna" else Sites.find { key.startsWith(it.type + ":") }?.name ?: ""

/** Can somebody in this country take a remote job with this location? The same rules as is_open() in pdftojob/countries.py. */
fun isOpen(location: String, code: String): Boolean {
    val country = Countries.find { it.code == code }
    if (country == null || location.isBlank()) return true
    fun has(words: List<String>, text: String) = words.any { Regex("(?<![$W])${Regex.escape(it)}(?![$W])").containsMatchIn(text) }
    val without = Regex("\\((?:excluding|except|not) ([^)]*)\\)").findAll(location).map { it.groupValues[1] }
    if (without.any { has(listOf(country.name), it) }) return false
    val names = listOf(country.name, country.region) + MoreNames[code].orEmpty() + MoreRegions[country.region].orEmpty() +
        if (code in EuCountries) listOf("EU", "European Union") else emptyList()
    return has(names, location) || ("Anywhere in" !in location && has(listOf("Worldwide", "Anywhere", "Global"), location))
}

/** Reads the ads with a wanted title from one site. */
fun readSite(site: Site, search: String, country: String, wanted: (String) -> Boolean, get: Getter, pause: () -> Unit): Sequence<Ad> = when (site.type) {
    "himalayas" -> himalayas(query(site, search), country, wanted, get, pause)
    "jobicy" -> jobicy(query(site, search), country, wanted, get)
    "remoteok" -> newest("remoteok", "https://remoteok.com/api", "position", "company", "date", country, wanted, get)
    "workingnomads" -> newest("workingnomads", "https://www.workingnomads.com/api/exposed_jobs/", "title", "company_name", "pub_date", country, wanted, get)
    "arbetsformedlingen" -> arbetsformedlingen(search, wanted, get)
    "berlinstartupjobs" -> berlinStartupJobs(wanted, get, pause)
    "feinaactiva" -> feinaActiva(wanted, get)
    else -> techJobs(site.type, wanted, get)
}

private fun siteAd(
    type: String, number: String, title: String, company: String, location: String, url: String, day: String, text: String, remote: Boolean = true,
) = Ad("$type:online:$number", title, company.ifEmpty { "Unknown employer" }, "Remote: ${location.ifEmpty { "Worldwide" }}", url, day.take(10), plain(text), remote)

private fun isOver(day: String) = day.isNotEmpty() && day.take(10) < LocalDate.now().toString()

private fun JSONObject.day(key: String) = optLong(key).let { if (it == 0L) "" else Instant.ofEpochSecond(it).atZone(ZoneOffset.UTC).toLocalDate().toString() }

private fun himalayas(search: String, country: String, wanted: (String) -> Boolean, get: Getter, pause: () -> Unit) = sequence {
    for (page in 1..HIMALAYAS_PAGES) {
        if (page > 1) pause()
        val data = JSONObject(get("https://himalayas.app/jobs/api/search?q=${encode(search)}${if (country.isEmpty()) "" else "&country=$country"}&page=$page"))
        val jobs = data.list("jobs")
        for (j in jobs) {
            if (!wanted(j.getString("title")) || isOver(j.day("expiryDate"))) continue
            val places = if (j.isNull("locationRestrictions")) emptyList() else j.strings("locationRestrictions")
            yield(siteAd(
                "himalayas", j.getString("guid").substringAfterLast("/companies/"), cleanName(j.getString("title")), plain(j.text("companyName")),
                if (places.size < 7) places.joinToString(", ") else "${places.size} countries", j.getString("applicationLink"), j.day("pubDate"), j.text("description"),
            ))
        }
        if (jobs.isEmpty() || page * 20 >= data.optInt("totalCount")) break
    }
}

private fun jobicy(search: String, country: String, wanted: (String) -> Boolean, get: Getter) = sequence {
    val place = Countries.find { it.code == country }?.jobicy.orEmpty().ifEmpty { "anywhere" }
    for (j in JSONObject(get("https://jobicy.com/api/jobs?count=100&tag=${encode(search)}${if (country.isEmpty()) "" else "&geo=$place"}")).list("jobs")) {
        val title = plain(j.getString("jobTitle"))
        if (!wanted(title) || isOver(j.text("expiryDate"))) continue
        val places = j.text("jobGeo").split(",").map { it.trim() }.filter { it.isNotEmpty() }.distinct().joinToString(", ")
        yield(siteAd("jobicy", j.text("id"), title, plain(j.text("companyName")), places, j.getString("url"), j.text("pubDate"), j.text("jobDescription")))
    }
}

/** Remote OK and Working Nomads give their newest ads for all countries. Jobs for other countries do not count as remote. */
private fun newest(
    type: String, address: String, titleKey: String, companyKey: String, dayKey: String, country: String, wanted: (String) -> Boolean, get: Getter,
) = sequence {
    for (j in JSONArray(get(address)).objects()) {
        val title = plain(j.text(titleKey))
        if (title.isEmpty() || !wanted(title)) continue // The first entry of Remote OK contains only the terms.
        val url = j.getString("url")
        val location = plain(j.text("location"))
        yield(siteAd(type, url.trim('/').substringAfterLast('/').takeIf { !j.has("id") } ?: j.text("id"), title, plain(j.text(companyKey)), location, url,
            j.text(dayKey), j.text("description"), isOpen(location, country)))
    }
}

private fun arbetsformedlingen(search: String, wanted: (String) -> Boolean, get: Getter) = sequence {
    for (j in JSONObject(get("https://jobsearch.api.jobtechdev.se/search?q=${encode(search)}&limit=100")).list("hits")) {
        val title = plain(j.text("headline"))
        if (!wanted(title)) continue
        val address = j.optJSONObject("workplace_address") ?: JSONObject()
        yield(Ad(
            "arbetsformedlingen:online:${j.text("id")}", title, j.optJSONObject("employer")?.text("name").orEmpty().ifEmpty { "Unknown employer" },
            listOf(address.text("municipality"), address.text("country").ifEmpty { "Sverige" }).filter { it.isNotBlank() }.distinct().joinToString(", "),
            j.getString("webpage_url"), j.text("publication_date").take(10), plain(j.optJSONObject("description")?.text("text").orEmpty()), isRemote(title),
        ))
    }
}

private val FeedTitle = Regex("\\s*(.+?)\\s+@ (.+) \\[([^\\[\\]]*)]\\s*", RegexOption.DOT_MATCHES_ALL)

/** IT job sites of one family with the same feed: address and place. */
private val TechSites = mapOf(
    "germantechjobs" to ("germantechjobs.de" to "Germany"), "swissdevjobs" to ("swissdevjobs.ch" to "Switzerland"), "devitjobs-uk" to ("devitjobs.uk" to "United Kingdom"),
    "devitjobs-us" to ("devitjobs.com" to "United States"), "devitjobs-fr" to ("devitjobs.fr" to "France"), "devitjobs-nl" to ("devitjobs.nl" to "Netherlands"),
)

private fun techJobs(type: String, wanted: (String) -> Boolean, get: Getter) = sequence {
    val (host, country) = TechSites.getValue(type)
    for (item in feed(get("https://$host/rss"))) {
        val (name, company) = FeedTitle.matchEntire(item("title"))?.destructured ?: continue
        val title = plain(name)
        if (!wanted(title)) continue
        val link = item("link")
        yield(Ad("$type:online:${link.substringBefore("?").substringAfterLast('/')}", title, plain(company), country, link,
            feedDay(item("pubDate")), plain(item("description")), isRemote(title)))
    }
}

private fun feinaActiva(wanted: (String) -> Boolean, get: Getter) = sequence {
    for (ad in feed(get("https://feinaactiva.gencat.cat/api/offers/offers-xml"), "ad")) {
        val title = plain(ad("title"))
        if (!wanted(title)) continue
        val text = listOf("content", "experience", "requirements", "studies", "contract", "workingHours").map { plain(ad(it)) }.filter { it.isNotEmpty() }
        val city = Regex("\\p{L}+").replace(ad("city")) { it.value.lowercase().replaceFirstChar(Char::titlecase) }
        yield(Ad("feinaactiva:online:${ad("id")}", title, plain(ad("company")).ifEmpty { "Unknown employer" },
            listOf(city, "Catalonia, Spain").filter { it.isNotEmpty() }.joinToString(", "), ad("url"), ad("date").split("/").reversed().joinToString("-"),
            text.joinToString("\n\n"), isRemote(title)))
    }
}

private fun berlinStartupJobs(wanted: (String) -> Boolean, get: Getter, pause: () -> Unit) = sequence {
    for (page in 1..BERLIN_PAGES) {
        if (page > 1) pause()
        for (item in feed(get("https://berlinstartupjobs.com/feed/" + if (page > 1) "?paged=$page" else ""))) {
            val both = plain(item("title"))
            val title = both.substringBeforeLast(" // ", "")
            if (title.isEmpty() || !wanted(title)) continue
            val link = item("link")
            yield(Ad("berlinstartupjobs:online:${link.trim('/').substringAfterLast('/')}", title, both.substringAfterLast(" // "), "Berlin", link,
                feedDay(item("pubDate")), plain(item("description")), isRemote(title)))
        }
    }
}

/** The entries of an RSS feed or of a similar XML file. Each of them gives the text of a field. */
private fun feed(xml: String, entry: String = "item"): Sequence<(String) -> String> {
    if (listOf("<rss", "<ofertes").none { it in xml.take(500) }) throw IOException("no feed")
    return generateSequence(xml.indexOf("<$entry>")) { xml.indexOf("<$entry>", it + 1) }.takeWhile { it >= 0 }.map { start ->
        val end = xml.indexOf("</$entry>", start).let { if (it < 0) xml.length else it }
        val field = { name: String ->
            val from = xml.indexOf("<$name>", start)
            val to = if (from < 0) -1 else xml.indexOf("</$name>", from)
            if (to < 0 || to > end) "" else xml.substring(from + name.length + 2, to).trim().let {
                if (it.startsWith("<![CDATA[")) it.removePrefix("<![CDATA[").removeSuffix("]]>") else it.replace("&amp;", "&")
            }
        }
        field
    }
}

private val Months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")

/** The day of "Sat, 19 Dec 2026 18:44:27 GMT". */
private fun feedDay(text: String): String {
    val (day, month, year) = Regex("([0-9]{1,2}) ([A-Z][a-z]{2}) ([0-9]{4})").find(text)?.destructured ?: return ""
    return if (month in Months) "$year-${"%02d".format(Months.indexOf(month) + 1)}-${day.padStart(2, '0')}" else ""
}

private val Remote = anyCase("(?<![$W])(remote|home ?office)(?![$W])")

internal fun isRemote(text: String) = Remote.containsMatchIn(text)

private fun cleanName(title: String) = plain(title).ifEmpty { "Untitled" }

/** Encodes like Python, so that both programs send the same address. */
private fun encode(text: String) = URLEncoder.encode(text, "UTF-8").replace("*", "%2A").replace("%7E", "~")

internal fun JSONObject.list(key: String): List<JSONObject> = if (isNull(key)) emptyList() else getJSONArray(key).objects()

internal fun JSONObject.text(key: String): String = if (isNull(key)) "" else optString(key)

internal fun JSONArray.objects(): List<JSONObject> = List(length()) { getJSONObject(it) }
