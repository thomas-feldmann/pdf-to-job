package io.github.thomas_feldmann.pdftojob

import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI
import java.net.URLEncoder
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject

class ApiError(message: String) : Exception(message)

data class Job(
    val id: Long, val title: String, val company: String, val location: String, val stars: Int,
    val status: String, val closed: Boolean, val places: Int,
)

data class Details(
    val job: Job, val facts: String, val url: String, val text: String, val reasons: List<String>,
    val ownStars: Int?, val note: String, val others: List<Pair<Long, String>>,
)

data class FetchState(val running: Boolean, val done: Int, val total: Int, val errors: List<String>)

/** Talks to the JSON interface of a PDF-to-Job server. Nothing is stored on the phone except its address. */
class Api(private val server: String) {
    suspend fun jobs(search: String, stars: Int, status: String): List<Job> {
        val query = "q=${URLEncoder.encode(search, "UTF-8")}&stars=$stars&status=$status"
        return request("/api/jobs?$query") { JSONArray(it).objects().map(::job) }
    }

    suspend fun details(id: Long): Details = request("/api/jobs/$id") { body ->
        val o = JSONObject(body)
        val salary = listOf("salary_from", "salary_to").filter { !o.isNull(it) && o.getLong(it) > 0 }
            .map { "%,d".format(java.util.Locale.ENGLISH, o.getLong(it)) }.distinct().joinToString(" to ")
        val facts = listOf(
            o.text("company"), o.text("location"),
            if (o.optInt("remote") == 1 && !o.text("location").contains("remote", true)) "remote" else "",
            if (salary.isEmpty()) "" else "$salary ${o.text("currency")}",
            if (o.text("posted").isEmpty()) "" else "posted ${o.text("posted")}",
        ).filter { it.isNotBlank() }.joinToString(" · ")
        Details(
            job(o), facts, o.text("url"), o.text("text"), o.text("reasons").lines().filter { it.isNotBlank() },
            if (o.isNull("own_stars")) null else o.getInt("own_stars"), o.text("note"),
            o.getJSONArray("others").objects().map { it.getLong("id") to it.text("location").ifEmpty { it.text("title") } },
        )
    }

    suspend fun change(id: Long, field: String, value: Any?) {
        request("/api/jobs/$id", JSONObject().put(field, value ?: JSONObject.NULL)) { }
    }

    suspend fun startFetch(): FetchState = request("/api/fetch", JSONObject(), ::fetchState)

    suspend fun fetchState(): FetchState = request("/api/fetch", null, ::fetchState)

    private fun fetchState(body: String): FetchState {
        val o = JSONObject(body)
        val errors = o.getJSONArray("errors")
        return FetchState(o.getBoolean("running"), o.getInt("done"), o.getInt("total"), List(errors.length()) { errors.getString(it) })
    }

    private fun job(o: JSONObject) = Job(
        o.getLong("id"), o.text("title"), o.text("company"), o.text("location"), o.getInt("shown_stars").coerceIn(0, 5),
        o.text("status"), o.optInt("closed") == 1, o.optInt("places", 1),
    )

    private suspend fun <T> request(path: String, body: JSONObject? = null, read: (String) -> T): T = withContext(Dispatchers.IO) {
        val (code, answer) = try {
            val connection = URI(server + path).toURL().openConnection() as HttpURLConnection
            try {
                connection.connectTimeout = 8_000
                connection.readTimeout = 30_000
                if (body != null) {
                    connection.requestMethod = "POST"
                    connection.doOutput = true
                    connection.setRequestProperty("Content-Type", "application/json")
                    connection.outputStream.use { it.write(body.toString().toByteArray()) }
                }
                val code = connection.responseCode
                val stream = if (code < 400) connection.inputStream else connection.errorStream
                code to (stream?.use { it.readBytes().decodeToString() } ?: "")
            } finally {
                connection.disconnect()
            }
        } catch (e: IOException) {
            throw ApiError("Cannot reach $server. Is the server running, and is the phone in the same network?")
        }
        try {
            if (code >= 400) throw ApiError(JSONObject(answer).getString("error"))
            read(answer)
        } catch (e: JSONException) {
            throw ApiError("$server did not answer like a PDF-to-Job server.")
        }
    }
}

/** Returns a clean address such as http://192.168.1.5:8080, or null if the input is not an address. */
fun cleanAddress(input: String): String? {
    val text = input.trim().trimEnd('/')
    val full = if ("://" in text) text else "http://$text"
    return try {
        val uri = URI(full)
        full.takeIf { uri.scheme.lowercase() in listOf("http", "https") && !uri.host.isNullOrEmpty() && uri.userInfo == null && uri.query == null }
    } catch (e: java.net.URISyntaxException) {
        null
    }
}

private fun JSONObject.text(key: String): String = if (isNull(key)) "" else optString(key)

private fun JSONArray.objects(): List<JSONObject> = List(length()) { getJSONObject(it) }
