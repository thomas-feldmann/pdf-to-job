package io.github.thomas_feldmann.pdftojob

import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI
import java.net.URLEncoder
import java.time.Instant
import java.time.ZoneId
import java.util.Base64
import org.json.JSONArray
import org.json.JSONObject

// Asks two public job sites, like pdftojob/sources.py. No Android classes here.

data class Ad(
    val key: String, val title: String, val company: String = "", val location: String = "", val url: String = "",
    val posted: String = "", val text: String = "", val remote: Boolean = false,
)

/** Returns the body of a web page, or throws an IOException. */
typealias Getter = (url: String, headers: Map<String, String>) -> String

private const val AGENCY = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc"
private val AgencyKey = mapOf("X-API-Key" to "jobboerse-jobsuche") // Not a secret: everybody uses this one.
private const val ARBEITNOW_PAGES = 4
private const val MAX_BYTES = 20_000_000

fun download(url: String, headers: Map<String, String>): String {
    val connection = URI(url).toURL().openConnection() as HttpURLConnection
    try {
        connection.connectTimeout = 15_000
        connection.readTimeout = 30_000
        connection.setRequestProperty("User-Agent", "pdf-to-job (personal job search tool)")
        connection.setRequestProperty("Accept", "application/json")
        headers.forEach(connection::setRequestProperty)
        if (connection.responseCode >= 400) throw IOException("error ${connection.responseCode}")
        return connection.inputStream.use { readLimited(it, MAX_BYTES) ?: throw IOException("answer is too large") }.decodeToString()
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

/** The newest hits of the Federal Employment Agency for a job title. A full text costs one more request, see needsText. */
fun agency(search: String, wanted: (String) -> Boolean, needsText: (key: String) -> Boolean, get: Getter, pause: () -> Unit) = sequence {
    val hits = JSONObject(get("$AGENCY/v6/jobs?was=${encode(search)}&size=50&page=1&angebotsart=1", AgencyKey)).list("ergebnisliste")
    for (hit in hits) {
        val number = hit.getString("referenznummer")
        val key = "arbeitsagentur:online:$number"
        val title = hit.text("stellenangebotsTitel").ifEmpty { hit.text("hauptberuf") }
        var text = ""
        if (wanted(title) && needsText(key)) {
            pause()
            try {
                val detail = Base64.getEncoder().encodeToString(number.toByteArray())
                text = plain(JSONObject(get("$AGENCY/v4/jobdetails/$detail", AgencyKey)).text("stellenangebotsBeschreibung"))
            } catch (e: IOException) {
                // Some ads vanish between list and detail. The others are still useful.
            }
        }
        val places = hit.list("stellenlokationen").map { it.optJSONObject("adresse")?.text("ort") ?: "" }.filter { it.isNotEmpty() }
        val page = "https://www.arbeitsagentur.de/jobsuche/jobdetail/${encode(number).replace("+", "%20").replace("%2F", "/")}"
        yield(Ad(
            key, cleanName(title), hit.text("firma").ifEmpty { "Unknown employer" }, places.distinct().joinToString("; "),
            hit.text("externeURL").ifEmpty { page }, hit.text("datumErsteVeroeffentlichung").take(10), text, isRemote(title),
        ))
    }
}

/** The newest ads of arbeitnow.com. Only ads with a wanted title are kept, because it covers all professions. */
fun arbeitnow(wanted: (String) -> Boolean, get: Getter, pause: () -> Unit) = sequence {
    for (page in 1..ARBEITNOW_PAGES) {
        if (page > 1) pause()
        val data = JSONObject(get("https://www.arbeitnow.com/api/job-board-api?page=$page", emptyMap()))
        val ads = data.getJSONArray("data")
        for (j in List(ads.length()) { ads.getJSONObject(it) }) {
            val title = j.getString("title")
            if (!wanted(title)) continue
            val location = j.text("location")
            val posted = j.optLong("created_at")
            yield(Ad(
                "arbeitnow:online:${j.getString("slug")}", cleanName(title), j.text("company_name").ifEmpty { "online" }, location, j.text("url"),
                if (posted == 0L) "" else Instant.ofEpochSecond(posted).atZone(ZoneId.systemDefault()).toLocalDate().toString(),
                plain(j.text("description")), j.optBoolean("remote") || isRemote("$title $location"),
            ))
        }
        if (data.optJSONObject("links")?.text("next").isNullOrEmpty()) break
    }
}

private val Remote = anyCase("(?<![$W])(remote|home ?office)(?![$W])")

private fun isRemote(text: String) = Remote.containsMatchIn(text)

private fun cleanName(title: String) = plain(title).ifEmpty { "Untitled" }

/** Encodes like Python, so that both programs send the same address. */
private fun encode(text: String) = URLEncoder.encode(text, "UTF-8").replace("*", "%2A").replace("%7E", "~")

private fun JSONObject.list(key: String): List<JSONObject> = if (isNull(key)) emptyList() else getJSONArray(key).objects()

internal fun JSONObject.text(key: String): String = if (isNull(key)) "" else optString(key)

internal fun JSONArray.objects(): List<JSONObject> = List(length()) { getJSONObject(it) }
