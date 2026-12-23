package io.github.thomas_feldmann.pdftojob

import java.io.File
import java.io.IOException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job as Task
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject

// Finds and keeps ads without a server, like OnlineHandler.search() in pdftojob/online.py. No Android classes here.

private const val MAX_IDS = 3000
private const val MAX_COMPANIES = 50

private data class Saved(
    val id: Long, val ad: Ad, val rating: Rating, val status: String = "new", val ownStars: Int? = null, val note: String = "",
) {
    val stars get() = ownStars ?: rating.stars
    val touched get() = status != "new" || ownStars != null || note.isNotEmpty()
    fun summary() = Job(id, ad.title, ad.company, ad.location, stars, status, closed = false, places = 1, site = siteName(ad.key))
}

/** A job site or a company. The keys of its ads start with the prefix. */
private class Place(val name: String, val prefix: String, val read: () -> Sequence<Ad>)

/** Everything that is stored. The user knows all ads up to the number seen. ids also remembers ads that are gone, so that they are not new again when they come back. */
private data class Data(
    val wishes: Wishes? = null, val companies: List<Company> = emptyList(), val ids: Map<String, Long> = emptyMap(), val ads: List<Saved> = emptyList(), val seen: Long = 0,
    val counts: Map<String, BoardCount> = emptyMap(), // By company prefix
) {
    val newest get() = ids.values.maxOrNull() ?: 0
}

class LocalJobs(
    private val file: File, private val get: Getter = ::download, private val post: Poster = ::upload, private val page: (String) -> WebPage = ::downloadPage,
    private val pause: () -> Unit = { Thread.sleep(500) },
) : Backend {
    override val local = true
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val lock = Mutex() // Protects data
    private val searching = Mutex()
    private var data: Data? = null
    private var task: Task? = null
    @Volatile private var state = FetchState(false, 0, 0, emptyList())

    suspend fun wishes(): Wishes? = read { it.wishes }

    /** Saves the wishes. The next search uses them. */
    suspend fun setWishes(wishes: Wishes) {
        stop()
        // Other wishes let other ads through, so the numbers of fitting ads are old now.
        update { it.copy(wishes = wishes, counts = if (it.wishes == wishes) it.counts else it.counts.mapValues { (_, c) -> c.copy(fit = null) }) }
    }

    suspend fun companies(): List<Company> = read { it.companies }

    /** How many ads each company had at the last look, by company prefix. */
    suspend fun counts(): Map<String, BoardCount> = read { it.counts }

    /** Adds the company with this careers page. Returns it and the number of its ads. The next search reads them. */
    suspend fun addCompany(address: String): Pair<Company, Int> {
        val wishes = read { it.wishes }
        val rules = wishes?.let { Rules(it) }
        val (company, first) = withContext(Dispatchers.IO) { lookUp(address, get, post, page, wishes?.title.orEmpty(), rules?.let { it::isWanted } ?: { false }) }
        val known = companies()
        if (known.any { it.prefix == company.prefix }) throw ApiError("${company.name} is already in your list.")
        if (known.size >= MAX_COMPANIES) throw ApiError("The app can read at most $MAX_COMPANIES companies.")
        stop()
        val count = BoardCount(first.total, if (rules == null) null else first.fit)
        update { it.copy(companies = it.companies + company, counts = it.counts + (company.prefix to count)) }
        return company to first.total
    }

    /** Ads with a status, a note or an own rating stay. */
    suspend fun removeCompany(company: Company) {
        stop()
        update { data -> data.copy(companies = data.companies - company, counts = data.counts - company.prefix, ads = data.ads.filter { it.touched || !it.ad.key.startsWith(company.prefix) }) }
    }

    suspend fun deleteAll() {
        stop()
        withContext(Dispatchers.IO) {
            lock.withLock {
                file.delete()
                data = Data()
            }
        }
    }

    private fun stop() {
        task?.cancel()
        task = null
        state = FetchState(false, 0, 0, emptyList())
    }

    override suspend fun jobs(search: String, stars: Int, status: String): List<Job> = read { data ->
        val words = search.lowercase().parts()
        data.ads.filter { it.stars >= stars && if (status.isEmpty()) it.status != "hidden" else it.status == status }
            .filter { x -> words.isEmpty() || "${x.ad.title} ${x.ad.company} ${x.ad.location} ${x.ad.text}".lowercase().let { text -> words.all { it in text } } }
            .sortedWith(compareByDescending<Saved> { it.stars }.thenByDescending { it.ad.posted }.thenBy { it.id })
            .map { it.summary() }
    }

    override suspend fun details(id: Long): Details = read { data ->
        val x = data.ads.find { it.id == id } ?: throw ApiError("This ad is no longer there.")
        val facts = listOf(
            x.ad.company, x.ad.location, if (x.ad.remote && !x.ad.location.contains("remote", true)) "remote" else "",
            if (x.ad.posted.isEmpty()) "" else "posted ${x.ad.posted}",
        ).filter { it.isNotBlank() }.joinToString(", ")
        Details(x.summary(), facts, x.ad.url, x.ad.text, x.rating.reasons, x.ownStars, x.note, emptyList())
    }

    override suspend fun change(id: Long, field: String, value: Any?) = update { data ->
        data.copy(ads = data.ads.map {
            if (it.id != id) it else when (field) {
                "status" -> it.copy(status = value as String)
                "own_stars" -> it.copy(ownStars = value as Int?)
                else -> it.copy(note = value as String)
            }
        })
    }

    override suspend fun startFetch(): FetchState {
        if (task?.isActive != true) {
            state = FetchState(true, 0, 0, emptyList())
            task = scope.launch {
                try {
                    search(byUser = true)
                } catch (e: ApiError) {
                    state = FetchState(false, 0, 0, listOf(e.message ?: ""))
                }
            }
        }
        return state
    }

    override suspend fun fetchState(): FetchState = state.let { if (task?.isActive == true) it.copy(running = true) else it }

    override fun cvPage(id: Long): String? = null

    /** New ads that were not found by a search of the user and not reported yet. */
    suspend fun unseen(stars: Int): List<Job> {
        val seen = read { it.seen }
        return jobs("", stars, "new").filter { it.id > seen }
    }

    suspend fun markSeen() = update { it.copy(seen = it.newest) }

    /** Asks the job sites and the job boards of the companies, and returns what went wrong. One failing site does not stop the others. */
    suspend fun search(byUser: Boolean = false): List<String> = withContext(Dispatchers.IO) {
        searching.withLock {
            val wishes = read { it.wishes } ?: return@withLock emptyList()
            val rules = Rules(wishes)
            val companies = read { it.companies }
            val counts = mutableMapOf<String, BoardCount>()
            val broad = Place("Online search", "adzuna:") { readBroadSearch(wishes, post) }
            val sites = listOf(broad) + sitesFor(wishes.country).map { site ->
                Place(site.name, site.type + ":") { readSite(site, wishes.title, wishes.country, rules::isWanted, get, pause) }
            } + companies.map { company ->
                val wait = { ensureActive(); pause() } // A large board needs many requests.
                Place(company.name, company.prefix) { wait(); readBoard(company, wishes.title, get, post, wait, wanted = rules::isWanted).also { counts[company.prefix] = BoardCount(it.total, it.ads.size) }.ads.asSequence() }
            }
            val found = LinkedHashMap<String, Ad>()
            val failed = mutableListOf<String>()
            val errors = mutableListOf<String>()
            var done = 0
            state = FetchState(true, 0, sites.size, emptyList())
            for (site in sites) {
                try {
                    for (ad in site.read()) {
                        ensureActive()
                        found.putIfAbsent(ad.key, ad)
                    }
                } catch (e: IOException) {
                    failed += site.prefix
                    errors += "${site.name} did not answer"
                } catch (e: JSONException) {
                    failed += site.prefix
                    errors += "${site.name} sent an answer that this app does not understand"
                }
                ensureActive()
                done++
                state = FetchState(true, done - errors.size, sites.size, errors.toList())
            }
            update { data ->
                if (data.wishes != wishes || data.companies != companies) data // Changed or deleted during the search
                else merge(data, rules, found, failed).let { if (byUser) it.copy(seen = it.newest) else it }.let { it.copy(counts = it.counts + counts) }
            }
            state = FetchState(false, sites.size - errors.size, sites.size, errors.toList())
            errors
        }
    }

    private fun merge(data: Data, rules: Rules, found: Map<String, Ad>, failed: List<String>): Data {
        val ids = LinkedHashMap(data.ids)
        val old = data.ads.associateBy { it.ad.key }
        // The text of a known ad is not loaded again.
        val fresh = found.values.map { ad ->
            val before = old[ad.key]
            val full = if (ad.text.isEmpty() && before != null) ad.copy(text = before.ad.text) else ad
            before?.copy(ad = full, rating = rules.rate(full)) ?: Saved(0, full, rules.rate(full))
        }
        val gone = data.ads.filter { it.ad.key !in found }.map { it.copy(rating = rules.rate(it.ad)) }
            .filter { x -> x.touched || failed.any { x.ad.key.startsWith(it) } }
        var next = data.newest + 1
        val ads = (fresh + gone).filter { it.rating.stars > 0 || it.touched }.map {
            val id = ids.remove(it.ad.key) ?: next++
            ids[it.ad.key] = id // At the end, because the oldest ones are forgotten first
            it.copy(id = id)
        }
        val keep = ids.entries.drop((ids.size - MAX_IDS).coerceAtLeast(0)).associate { it.key to it.value }
        return data.copy(ids = keep, ads = ads)
    }

    private suspend fun <T> read(use: (Data) -> T): T = withContext(Dispatchers.IO) { use(lock.withLock { load() }) }

    private suspend fun update(change: (Data) -> Data) = withContext(Dispatchers.IO) {
        lock.withLock {
            val new = change(load())
            // Write a second file first, so that a crash never leaves half of the data.
            val draft = File(file.path + ".new")
            try {
                draft.writeText(write(new).toString())
                if (!draft.renameTo(file)) throw IOException()
            } catch (e: IOException) {
                throw ApiError("Cannot save on this phone. Is the storage full?")
            }
            data = new
        }
    }

    private fun load(): Data = data ?: try {
        if (file.exists()) parse(JSONObject(file.readText())) else Data()
    } catch (e: IOException) {
        throw ApiError("Cannot read the stored ads.")
    } catch (e: JSONException) {
        Data() // Damaged. The next search starts again.
    }.also { data = it }
}

private fun write(data: Data) = JSONObject().put("seen", data.seen)
    .put("counts", JSONObject(data.counts.mapValues { (_, c) -> JSONObject().put("total", c.total).put("fit", c.fit ?: JSONObject.NULL) })).put("companies", JSONArray(data.companies.map { JSONObject().put("type", it.type).put("board", it.board).put("name", it.name) })).put("ids", JSONObject(data.ids)).put("ads", JSONArray(data.ads.map {
    JSONObject().put("id", it.id).put("key", it.ad.key).put("title", it.ad.title).put("company", it.ad.company).put("location", it.ad.location)
        .put("url", it.ad.url).put("posted", it.ad.posted).put("text", it.ad.text).put("remote", it.ad.remote).put("stars", it.rating.stars)
        .put("reasons", JSONArray(it.rating.reasons)).put("status", it.status).put("own_stars", it.ownStars).put("note", it.note)
})).apply {
    data.wishes?.let {
        put("wishes", JSONObject().put("title", it.title).put("titles", JSONArray(it.titles)).put("skills", JSONArray(it.skills)).put("near", JSONArray(it.near)).put("country", it.country))
    }
}

private fun parse(o: JSONObject): Data {
    val ids = o.getJSONObject("ids")
    return Data(
        o.optJSONObject("wishes")?.let { Wishes(it.getString("title"), it.strings("titles"), it.strings("skills"), it.strings("near"), it.text("country")) },
        o.optJSONArray("companies")?.objects().orEmpty().map { Company(it.getString("type"), it.getString("board"), it.getString("name")) },
        // The order inside a JSON object is lost, but the numbers grow with time.
        ids.keys().asSequence().map { it to ids.getLong(it) }.sortedBy { it.second }.toMap(),
        o.getJSONArray("ads").objects().map {
            val ad = Ad(
                it.getString("key"), it.text("title"), it.text("company"), it.text("location"), it.text("url"), it.text("posted"), it.text("text"),
                it.optBoolean("remote"),
            )
            Saved(it.getLong("id"), ad, Rating(it.getInt("stars"), it.strings("reasons")), it.text("status"),
                if (it.isNull("own_stars")) null else it.getInt("own_stars"), it.text("note"))
        },
        o.getLong("seen"),
        o.optJSONObject("counts")?.let { c ->
            c.keys().asSequence().associateWith { c.getJSONObject(it).let { x -> BoardCount(x.getInt("total"), if (x.isNull("fit")) null else x.getInt("fit")) } }
        }.orEmpty(),
    )
}

internal fun JSONObject.strings(key: String): List<String> = getJSONArray(key).let { a -> List(a.length()) { a.getString(it) } }
