package io.github.thomas_feldmann.pdftojob

import java.io.File
import java.io.IOException
import kotlinx.coroutines.runBlocking
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Rule as TestRule
import org.junit.Test
import org.junit.rules.TemporaryFolder

/** The answers in tests/shared/phone_cases.json come from the Python program. */
class SharedCasesTest {
    @get:TestRule val folder = TemporaryFolder()
    private val cases = JSONObject(File("../../tests/shared/phone_cases.json").readText())

    private fun each(group: String, check: (JSONObject) -> Unit) = cases.getJSONArray(group).objects().also { assertTrue(it.isNotEmpty()) }.forEach(check)

    private fun wishes(o: JSONObject) = Wishes(o.getString("title"), o.strings("titles"), o.strings("skills"), o.strings("near"))

    private fun ad(o: JSONObject) = Ad(
        o.text("key"), o.getString("title"), o.text("company"), o.getString("location"), o.text("url"), o.text("posted"), o.getString("text"), o.getInt("remote") == 1,
    )

    private fun lines(page: JSONObject) = page.getJSONArray("lines").objects().map {
        Line(it.getDouble("left"), it.getDouble("top"), it.getDouble("right"), it.getDouble("bottom"), it.getString("text"))
    }

    @Test fun cvs() = each("cvs") {
        assertEquals(it.getString("name"), Wishes(it.getString("title"), it.strings("titles"), it.strings("skills"), it.strings("near")), parseCv(it.getString("text")))
    }

    @Test fun queries() {
        val queries = cases.getJSONObject("queries")
        assertTrue(queries.length() > 0)
        for (title in queries.keys()) {
            val expected = queries.getJSONObject(title)
            assertEquals(Sites.map { it.type }.toSet(), expected.keys().asSequence().toSet())
            for (site in Sites) assertEquals("$title at ${site.type}", expected.getString(site.type), query(site, title))
        }
    }

    @Test fun layouts() = each("layouts") { case ->
        val pages = case.getJSONArray("pages").objects().map { Page(it.getDouble("width"), lines(it)) }
        assertEquals(case.getString("name"), case.getString("text"), readColumns(pages))
    }

    @Test fun html() = each("html") { assertEquals(it.getString("text"), plain(it.getString("html"))) }

    @Test fun ratings() = each("ratings") {
        val rating = Rules(wishes(it.getJSONObject("wish"))).rate(ad(it.getJSONObject("job")))
        assertEquals(it.getJSONObject("job").getString("title"), it.getInt("stars") to it.strings("reasons"), rating.stars to rating.reasons)
    }

    @Test fun places() = each("places") {
        assertEquals(it.toString(), it.getBoolean("open"), isOpen(it.getString("location"), it.getString("country")))
    }

    private val search = cases.getJSONObject("search")
    private val answers = search.getJSONObject("answers")
    private val country = search.getString("country")
    private fun answer(url: String) = if (answers.has(url)) answers.get(url).toString() else throw IOException("404")

    @Test fun search() {
        val words = Rule(search.strings("wanted"), 1.0)
        val found = search.getJSONObject("found")
        assertEquals(Sites.map { it.type }.toSet(), found.keys().asSequence().toSet())
        for (site in Sites) {
            val ads = readSite(site, search.getString("title"), country, { words.find(it) != null }, ::answer) {}.toList()
            assertEquals(site.name, found.getJSONArray(site.type).objects().map(::ad), ads)
        }
        val sites = cases.getJSONObject("sites")
        for (code in sites.keys()) assertEquals(sites.strings(code), sitesFor(code).map { it.type })
    }

    @Test fun lettersBecomeLines() {
        fun word(text: String, x: Double, y: Double) = text.mapIndexed { i, c -> Glyph(c.toString(), x + 5 * i, y, 5.0, 10.0) }
        val found = toLines(word("World", 88.0, 50.1) + word("Hello", 60.0, 50.0) + word("2019", 300.0, 50.0) + word("Below", 60.0, 62.0))
        assertEquals(listOf("Hello World", "2019", "Below"), found.map { it.text })
    }

    @Test fun refreshKeepsWhatTheUserDid() = runBlocking {
        var siteWorks = true
        var gone = false
        val file = File(folder.root, "jobs.json")
        val get: Getter = { url ->
            if ("himalayas" in url && !siteWorks) throw IOException("off")
            if (gone && "himalayas" !in url) (if (Regex("rss|feed|feina") in url) "<rss></rss>" else if ("jobicy" in url) "{}" else "[]") else answer(url)
        }
        var jobs = LocalJobs(file, get) {}
        jobs.setWishes(Wishes(search.getString("title"), listOf("Linux Administrator"), listOf("Docker"), emptyList(), country))
        assertEquals(emptyList<String>(), jobs.search(byUser = true))
        val first = jobs.jobs("", 0, "")
        assertEquals(9, first.size)
        assertEquals(emptyList<Job>(), jobs.unseen(0))
        val noted = jobs.jobs("night shift", 0, "").single()
        val other = first.first { it.site == "GermanTechJobs" }
        jobs.change(noted.id, "note", "Call on Monday")
        jobs.change(noted.id, "own_stars", 5)
        jobs.change(first.first { it.company == "Paper & Boat" }.id, "status", "applied")

        jobs = LocalJobs(file, get) {} // The app was restarted.
        jobs.search()
        assertEquals(country, jobs.wishes()?.country)
        assertEquals(first.map { it.id }.toSet(), jobs.jobs("", 0, "").map { it.id }.toSet())
        assertEquals("Call on Monday" to 5, jobs.details(noted.id).let { it.note to it.ownStars })
        assertEquals(1, jobs.jobs("", 0, "applied").size)

        siteWorks = false
        gone = true
        assertEquals(listOf("Himalayas did not answer"), jobs.search())
        assertEquals("ads of a failing site and touched ones stay", 5, jobs.jobs("", 0, "").size)
        assertNull(jobs.jobs("", 0, "").find { it.id == other.id })
        siteWorks = true
        gone = false
        jobs.search()
        assertEquals("an ad that comes back is not new", emptyList<Job>(), jobs.unseen(0))
        assertEquals(9, jobs.jobs("", 0, "").size)

        jobs.deleteAll()
        assertNull(jobs.wishes())
        assertEquals(emptyList<File>(), folder.root.listFiles()!!.toList())
    }

    @Test fun adsOfVersion11Disappear() = runBlocking {
        val file = File(folder.root, "jobs.json")
        val old = JSONObject().put("id", 1).put("key", "arbeitnow:online:x").put("title", "Linux Administrator").put("remote", true).put("stars", 3)
            .put("reasons", org.json.JSONArray()).put("status", "new").put("note", "")
        val wishes = JSONObject().put("title", search.getString("title")).put("titles", org.json.JSONArray()).put("skills", org.json.JSONArray()).put("near", org.json.JSONArray())
        file.writeText(JSONObject().put("seen", 1).put("ids", JSONObject().put("arbeitnow:online:x", 1)).put("ads", org.json.JSONArray().put(old)).put("wishes", wishes).toString())
        val jobs = LocalJobs(file, { if (Regex("rss|feed|feina") in it) "<rss></rss>" else if ("remoteok" in it || "nomads" in it) "[]" else "{}" }) {}
        assertEquals("", jobs.wishes()?.country)
        assertEquals(1, jobs.jobs("", 0, "").size)
        assertEquals(emptyList<String>(), jobs.search())
        assertEquals(0, jobs.jobs("", 0, "").size)
    }
}
