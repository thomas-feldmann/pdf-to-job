package io.github.thomas_feldmann.pdftojob

import java.io.IOException
import java.net.URLDecoder
import java.time.Instant
import java.time.ZoneId
import javax.xml.parsers.DocumentBuilderFactory
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject
import org.w3c.dom.Element
import org.xml.sax.InputSource

// Reads the job boards of single companies, like pdftojob/boards.py and the readers in pdftojob/sources.py. No Android classes here.

/** A company whose job board is read. type and board are the same as in the configuration of the Python program. */
data class Company(val type: String, val board: String, val name: String) {
    /** All ads of this board have keys that start like this. */
    val prefix get() = "$type:$board:"
}

/** What a board answered: the name of the company if the board knows it, the number of its ads, and those with a wanted title. */
/** fit is the number of ads that fit the job title, or null if the first request did not show all titles. */
class BoardAds(val name: String, val total: Int, val ads: List<Ad>, val fit: Int? = ads.size)

/** How many ads a company has, and how many of them fit the job title (null: not known yet). */
data class BoardCount(val total: Int, val fit: Int?)

class WebPage(val address: String, val text: String)

/** Sends a JSON text to an address and returns the answer. */
typealias Poster = (url: String, body: String) -> String

private const val MAX_PAGE = 5_000_000
private const val WORKDAY_MAX = 1000

private val NotACompany = setOf("www", "api", "app", "apply", "careers", "jobs", "help", "docs", "resources", "support", "blog",
    "assets", "static", "cdn", "embed", "oneclick-ui", "v1", "j", "robots.txt", "favicon.ico")
private val Address = Regex("(?i)https?://([^/?#]*)([^?#]*)(?:\\?([^#]*))?.*", RegexOption.DOT_MATCHES_ALL)
private val BoardName = Regex("[A-Za-z0-9._-]+")
private val WorkdayName = Regex("[A-Za-z0-9_-]+\\.wd[0-9]+/[A-Za-z0-9._-]+")

/** The job board that an address belongs to, or null. The name is still missing. */
fun detectBoard(address: String): Company? {
    val (server, rawPath, query) = Address.matchEntire(address.trim())?.destructured ?: return null
    val host = server.substringAfterLast('@').substringBefore(':').lowercase()
    var path = decode(rawPath).split('/').filter { it.isNotEmpty() }
    val sub = host.substringBefore('.')
    var first = path.firstOrNull() ?: ""
    val (type, board) = when {
        host.endsWith("greenhouse.io") -> {
            if (host.startsWith("boards-api.") && path.size > 2) first = path[2]
            "greenhouse" to (query.split('&').firstOrNull { it.startsWith("for=") && it.length > 4 }?.let { decode(it.drop(4)) } ?: first)
        }
        host == "jobs.lever.co" -> "lever" to first
        host == "jobs.eu.lever.co" -> "lever-eu" to first
        host == "jobs.ashbyhq.com" -> "ashby" to first
        host == "careers.smartrecruiters.com" || host == "jobs.smartrecruiters.com" ->
            "smartrecruiters" to if (path.size > 2 && path[0] == "oneclick-ui" && path[1] == "company") path[2] else first
        host == "apply.workable.com" -> "workable" to first
        host.endsWith(".workable.com") -> "workable" to sub
        host.endsWith(".recruitee.com") -> "recruitee" to sub
        Regex("[^.]+\\.jobs\\.personio\\.(de|com)").matches(host) -> "personio" to sub
        Regex("[^.]+\\.wd[0-9]+\\.myworkdayjobs\\.com").matches(host) -> {
            if (path.take(2) == listOf("wday", "cxs")) path = path.drop(3)
            else if (Regex("[a-z]{2}-[A-Z]{2}").matches(first)) path = path.drop(1)
            "workday" to host.removeSuffix(".myworkdayjobs.com") + "/" + (path.firstOrNull() ?: "")
        }
        host.endsWith(".teamtailor.com") -> "teamtailor" to sub
        host.endsWith(".career.softgarden.de") -> "softgarden" to sub
        host.endsWith(".bamboohr.com") -> "bamboohr" to sub
        else -> return null
    }
    // The name becomes part of an address, so allow only harmless characters.
    val isValid = (if (type == "workday") WorkdayName else BoardName).matches(board) && ".." !in board
    return if (isValid && board.lowercase() !in NotACompany && sub != "www") Company(type, board, board) else null
}

private fun decode(text: String) = try {
    URLDecoder.decode(text.replace("+", "%2B"), "UTF-8")
} catch (e: IllegalArgumentException) {
    text
}

private val Link = Regex("(?:https?:)?//[^\\s\"'<>\\\\]+")

/** The board that a careers page links to most often, or null. */
fun detectInPage(page: String): Company? = Link.findAll(unescape(page).replace("\\/", "/"))
    .mapNotNull { detectBoard(if (it.value.startsWith("http")) it.value else "https:" + it.value) }
    .groupingBy { it }.eachCount().maxByOrNull { it.value }?.key

/** Finds the board for the address of a careers page and tries it out. Throws an ApiError that the user can read. */
fun lookUp(address: String, get: Getter, post: Poster, page: (String) -> WebPage, search: String = "", wanted: (String) -> Boolean = { false }): Pair<Company, BoardAds> {
    val typed = address.trim()
    val url = when {
        typed.startsWith("http://", true) -> "https" + typed.drop(4)
        Regex("(?i)[a-z][a-z0-9+.-]*://.*").matches(typed) -> typed
        else -> "https://$typed"
    }
    if (!url.startsWith("https://", true) || '.' !in url) throw ApiError("Please enter the address of a careers page, for example jobs.lever.co/company.")
    val found = detectBoard(url) ?: try {
        page(url).let { detectBoard(it.address) ?: detectInPage(it.text) }
    } catch (e: IOException) {
        throw ApiError("This page could not be read. Please check the address.")
    } ?: throw ApiError("No supported job board was found on this page. Open one of the company's ads and use its address.")
    val first = try {
        readBoard(found, search, get, post, {}, quick = true, wanted = wanted)
    } catch (e: IOException) {
        throw ApiError("The job board of ${found.board} did not answer.")
    } catch (e: JSONException) {
        throw ApiError("The job board of ${found.board} sent an answer that this app does not understand.")
    }
    return found.copy(name = first.name.ifBlank { found.board }) to first
}

/** Reads the ads of one company. With quick, only the first request is sent, to learn the name and the number of ads. */
fun readBoard(
    company: Company, search: String, get: Getter, post: Poster, pause: () -> Unit, quick: Boolean = false, wanted: (String) -> Boolean,
): BoardAds {
    val reader = Reader(company, get, post, pause, quick, wanted)
    return when (company.type) {
        "greenhouse" -> reader.greenhouse()
        "lever" -> reader.lever("api.lever.co")
        "lever-eu" -> reader.lever("api.eu.lever.co")
        "ashby" -> reader.ashby()
        "smartrecruiters" -> reader.smartrecruiters()
        "personio" -> reader.personio()
        "recruitee" -> reader.recruitee()
        "workable" -> reader.workable()
        "workday" -> reader.workday(search)
        "bamboohr" -> reader.bamboohr()
        "softgarden" -> reader.softgarden()
        "teamtailor" -> reader.teamtailor()
        else -> throw IOException("unknown job board")
    }
}

private class Reader(
    val company: Company, val get: Getter, val post: Poster, val pause: () -> Unit, val quick: Boolean, val wanted: (String) -> Boolean,
) {
    private val board = company.board

    private fun ad(number: String, title: String, location: String, url: String, posted: String, text: String, remote: Boolean) =
        Ad(company.prefix + number, plain(title).ifEmpty { "Untitled" }, company.name, location, url, posted.take(10), text, remote)

    fun greenhouse(): BoardAds {
        val jobs = JSONObject(get("https://boards-api.greenhouse.io/v1/boards/$board/jobs?content=true")).getJSONArray("jobs").objects()
        return BoardAds(jobs.firstOrNull()?.text("company_name").orEmpty(), jobs.size, jobs.filter { wanted(plain(it.text("title"))) }.map { j ->
            val location = j.optJSONObject("location")?.text("name").orEmpty()
            ad(j.text("id"), j.text("title"), location, j.text("absolute_url"), j.text("updated_at"), plain(j.text("content")), isRemote(j.text("title") + " " + location))
        })
    }

    fun lever(host: String): BoardAds {
        val jobs = JSONArray(get("https://$host/v0/postings/$board?mode=json")).objects()
        return BoardAds("", jobs.size, jobs.filter { wanted(plain(it.text("text"))) }.map { j ->
            val location = j.optJSONObject("categories")?.text("location").orEmpty()
            val parts = listOf(j.text("descriptionPlain")) + j.list("lists").map { it.text("text") + "\n" + plain(it.text("content")) } + j.text("additionalPlain")
            val created = j.optLong("createdAt")
            val day = if (created == 0L) "" else Instant.ofEpochMilli(created).atZone(ZoneId.systemDefault()).toLocalDate().toString()
            ad(j.text("id"), j.text("text"), location, j.text("hostedUrl"), day, parts.join(), j.text("workplaceType") == "remote" || isRemote(j.text("text") + " " + location))
        })
    }

    fun ashby(): BoardAds {
        val jobs = JSONObject(get("https://api.ashbyhq.com/posting-api/job-board/$board")).getJSONArray("jobs").objects()
        return BoardAds("", jobs.size, jobs.filter { wanted(plain(it.text("title"))) }.map { j ->
            val text = j.text("descriptionPlain").ifEmpty { plain(j.text("descriptionHtml")) }.stripped()
            ad(j.text("id"), j.text("title"), j.text("location"), j.text("jobUrl"), j.text("publishedAt"), text,
                j.optBoolean("isRemote") || isRemote(j.text("title") + " " + j.text("location")))
        })
    }

    fun smartrecruiters(): BoardAds {
        val base = "https://api.smartrecruiters.com/v1/companies/$board/postings"
        val ads = mutableListOf<Ad>()
        var offset = 0
        var name = ""
        while (true) {
            val page = JSONObject(get("$base?limit=100&offset=$offset"))
            val jobs = page.getJSONArray("content").objects()
            val total = page.optInt("totalFound")
            if (name.isEmpty()) name = jobs.firstOrNull()?.optJSONObject("company")?.text("name").orEmpty()
            if (quick) return BoardAds(name, total, ads, jobs.count { wanted(plain(it.text("name"))) }.takeIf { jobs.size >= total })
            for (j in jobs.filter { wanted(plain(it.text("name"))) }) { // The full text costs one request per ad.
                pause()
                val sections = JSONObject(get("$base/${j.text("id")}")).optJSONObject("jobAd")?.optJSONObject("sections") ?: JSONObject()
                // The order inside a JSON object is lost, so use the one of the website.
                val names = listOf("companyDescription", "jobDescription", "qualifications", "additionalInformation")
                val where = j.optJSONObject("location") ?: JSONObject()
                ads += ad(j.text("id"), j.text("name"), listOf(where.text("city"), where.text("country").uppercase()).filter { it.isNotEmpty() }.joinToString(", "),
                    "https://jobs.smartrecruiters.com/$board/${j.text("id")}", j.text("releasedDate"),
                    names.map { plain(sections.optJSONObject(it)?.text("text").orEmpty()) }.join(), where.optBoolean("remote") || isRemote(j.text("name")))
            }
            offset += jobs.size
            if (jobs.isEmpty() || offset >= total) return BoardAds(name, total, ads)
            pause()
        }
    }

    fun personio(): BoardAds {
        val url = "https://$board.jobs.personio.de/xml"
        val all = positions(get(url))
        fun texts(p: Element) = p.child("jobDescriptions")?.children("jobDescription").orEmpty()
        // Ads written only in English have no text in the default feed.
        val english = if (quick || all.all { texts(it).isNotEmpty() }) emptyMap() else {
            pause()
            positions(get("$url?language=en")).associateBy { it.value("id") }
        }
        val ads = all.map { p -> if (texts(p).isEmpty()) english[p.value("id")] ?: p else p }.filter { wanted(plain(it.value("name"))) }.map { p ->
            val offices = listOf(p.value("office")) + p.child("additionalOffices")?.children("office").orEmpty().map { it.textContent.trim() }
            val location = offices.filter { it.isNotEmpty() }.distinct().joinToString("; ")
            ad(p.value("id"), p.value("name"), location, "https://$board.jobs.personio.de/job/${p.value("id")}", p.value("createdAt"),
                texts(p).joinToString("\n\n") { plain(it.value("name")) + "\n" + plain(it.value("value")) }, isRemote(p.value("name") + " " + location))
        }
        return BoardAds(all.firstOrNull()?.value("subcompany").orEmpty(), all.size, ads)
    }

    fun recruitee(): BoardAds {
        val jobs = JSONObject(get("https://$board.recruitee.com/api/offers/")).getJSONArray("offers").objects()
        return BoardAds(jobs.firstOrNull()?.text("company_name").orEmpty(), jobs.size, jobs.filter { wanted(plain(it.text("title"))) }.map { j ->
            val location = j.list("locations").map { place(it.text("city"), it.text("country")) }.filter { it.isNotEmpty() }.distinct().joinToString("; ")
                .ifEmpty { j.text("location") }
            ad(j.text("id"), j.text("title"), location, j.text("careers_url"), j.text("published_at"),
                listOf(plain(j.text("description")), plain(j.text("requirements"))).join(), j.optBoolean("remote") || isRemote(j.text("title") + " " + location))
        })
    }

    fun workable(): BoardAds {
        val data = JSONObject(get("https://apply.workable.com/api/v1/widget/accounts/$board?details=true"))
        val jobs = data.getJSONArray("jobs").objects().groupBy { it.text("shortcode") } // A job in several cities comes several times.
        return BoardAds(data.text("name"), jobs.size, jobs.values.filter { wanted(plain(it[0].text("title"))) }.map { same ->
            val j = same[0]
            val location = same.map { place(it.text("city"), it.text("country")) }.filter { it.isNotEmpty() }.distinct().joinToString("; ")
            ad(j.text("shortcode"), j.text("title"), location, j.text("url"), j.text("published_on"), plain(j.text("description")),
                j.optBoolean("telecommuting") || isRemote(j.text("title") + " " + location))
        })
    }

    /** Workday boards can be very large, so only ads for the job title are asked for. */
    fun workday(search: String): BoardAds {
        val (host, site) = board.split('/')
        val web = "https://$host.myworkdayjobs.com"
        val base = "$web/wday/cxs/${host.substringBefore('.')}/$site"
        val ads = mutableListOf<Ad>()
        var offset = 0
        var total = -1
        while (true) {
            val body = JSONObject().put("appliedFacets", JSONObject()).put("limit", 20).put("offset", offset).put("searchText", search)
            val page = JSONObject(post("$base/jobs", body.toString()))
            if (total < 0) total = page.getInt("total") // Later pages say 0.
            val jobs = page.getJSONArray("jobPostings").objects()
            if (quick) return BoardAds(host.substringBefore('.'), total, ads, jobs.count { wanted(plain(it.text("title"))) }.takeIf { jobs.size >= total })
            for (j in jobs.filter { it.text("externalPath").isNotEmpty() && wanted(plain(it.text("title"))) }) {
                pause()
                val path = j.text("externalPath")
                val info = JSONObject(get(base + path)).getJSONObject("jobPostingInfo")
                val more = if (info.isNull("additionalLocations")) emptyList() else info.strings("additionalLocations")
                val location = (listOf(info.text("location")) + more).filter { it.isNotEmpty() }.joinToString("; ").ifEmpty { j.text("locationsText") }
                ads += ad(path.substringAfterLast('/').substringAfterLast('_'), j.text("title"), location, "$web/$site$path", info.text("startDate"),
                    plain(info.text("jobDescription")), isRemote(j.text("title") + " " + location + " " + info.text("remoteType").ifEmpty { j.text("remoteType") }))
            }
            offset += jobs.size
            if (jobs.isEmpty() || offset >= minOf(total, WORKDAY_MAX)) return BoardAds(host.substringBefore('.'), total, ads)
            pause()
        }
    }

    fun bamboohr(): BoardAds {
        val jobs = JSONObject(get("https://$board.bamboohr.com/careers/list")).list("result")
        return BoardAds(company.name, jobs.size, jobs.filter { wanted(plain(it.text("jobOpeningName"))) }.map { j ->
            val loc = j.optJSONObject("location") ?: JSONObject()
            var where = place(loc.text("city"), loc.text("state"), loc.text("addressCountry").ifEmpty { loc.text("country") })
            if (where.isEmpty() && (j.optBoolean("isRemote") || loc.optBoolean("isRemote"))) where = "Remote"
            var text = ""
            if (!quick) try {
                val result = JSONObject(get("https://$board.bamboohr.com/careers/${j.text("id")}/detail")).optJSONObject("result")
                text = plain((result?.optJSONObject("jobOpening")?.text("description") ?: result?.text("description")).orEmpty())
            } catch (e: Exception) {}
            ad(j.text("id"), j.text("jobOpeningName"), where, "https://$board.bamboohr.com/careers/${j.text("id")}",
                j.text("datePosted"), text, j.optBoolean("isRemote") || isRemote(j.text("jobOpeningName") + " " + where))
        })
    }

    fun softgarden(): BoardAds {
        val items = JSONObject(get("https://$board.career.softgarden.de/jobs.feed.json")).list("dataFeedElement").mapNotNull { it.optJSONObject("item") }
        return BoardAds(items.firstOrNull()?.optJSONObject("hiringOrganization")?.text("name").orEmpty(), items.size,
            items.filter { wanted(plain(it.text("title"))) }.map { j ->
                val locObj = j.optJSONObject("jobLocation")
                    ?: j.optJSONArray("jobLocation")?.let { if (it.length() > 0) it.getJSONObject(0) else null }
                    ?: JSONObject()
                val a = locObj.optJSONObject("address") ?: JSONObject()
                val where = place(a.text("addressLocality"), a.text("addressRegion"), a.text("addressCountry"))
                val url = j.text("url").ifEmpty { j.text("@id") }
                val number = j.optJSONObject("identifier")?.text("value").orEmpty().ifEmpty { url.substringAfter("/jobs/").substringBefore("/") }
                ad(number, j.text("title"), where, url, j.text("datePosted"), plain(j.text("description")), isRemote(j.text("title") + " " + where))
            })
    }

    fun teamtailor(): BoardAds {
        val feed = JSONObject(get("https://$board.teamtailor.com/jobs.json"))
        val items = feed.list("items")
        return BoardAds(feed.text("title"), items.size, items.filter { wanted(plain(it.text("title"))) }.map { j ->
            val jp = j.optJSONObject("_jobposting") ?: JSONObject()
            val loc = jp.optJSONArray("jobLocation")?.let { if (it.length() > 0) it.getJSONObject(0) else null } ?: jp.optJSONObject("jobLocation")
            val a = loc?.optJSONObject("address") ?: JSONObject()
            val where = place(a.text("addressLocality"), a.text("addressRegion"), a.text("addressCountry"))
            val text = plain(jp.text("description").ifEmpty { j.text("content_html") })
            ad(j.text("id"), j.text("title"), where, j.text("url"),
                j.text("date_published").ifEmpty { jp.text("datePosted") }, text, isRemote(j.text("title") + " " + where))
        })
    }
}

private fun place(vararg parts: String) = parts.map { it.trim() }.filter { it.isNotEmpty() }.distinct().joinToString(", ")

private fun List<String>.join() = map { it.stripped() }.filter { it.isNotEmpty() }.joinToString("\n\n")

private fun positions(xml: String): List<Element> {
    if ("<!DOCTYPE" in xml.take(2000)) throw IOException("no job feed") // A feed needs none, and entities in it could fill the memory.
    val root = try {
        DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(InputSource(xml.reader())).documentElement
    } catch (e: org.xml.sax.SAXException) {
        throw IOException("no job feed")
    }
    val found = root.getElementsByTagName("position")
    return List(found.length) { found.item(it) as Element }
}

private fun Element.children(name: String) = List(childNodes.length) { childNodes.item(it) }.filterIsInstance<Element>().filter { it.tagName == name }

private fun Element.child(name: String) = children(name).firstOrNull()

private fun Element.value(name: String) = child(name)?.textContent?.trim().orEmpty()

/** Sends a JSON text, as the career pages of Workday do. */
fun upload(url: String, body: String): String = request(url, "application/json", MAX_BYTES) {
    it.doOutput = true
    it.setRequestProperty("Content-Type", "application/json")
    it.outputStream.use { stream -> stream.write(body.encodeToByteArray()) }
}.text

/** Reads a careers page. Its address can change on the way. */
fun downloadPage(url: String): WebPage = request(url, "text/html", MAX_PAGE) {}
