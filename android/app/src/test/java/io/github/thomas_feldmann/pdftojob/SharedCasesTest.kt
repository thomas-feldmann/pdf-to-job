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
        assertEquals(it.getString("name"), Wishes(it.getString("title"), it.strings("titles"), it.strings("skills"), emptyList()), parseCv(it.getString("text")))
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

    private val search = cases.getJSONObject("search")
    private val answers = search.getJSONObject("answers")
    private fun answer(url: String) = if (answers.has(url)) answers.getJSONObject(url).toString() else throw IOException("404")

    @Test fun search() {
        val words = Rule(search.strings("wanted"), 1.0)
        val wanted = { title: String -> words.find(title) != null }
        val get: Getter = { url, _ -> answer(url) }
        assertEquals(search.getJSONArray("agency").objects().map(::ad), agency(search.getString("title"), wanted, { true }, get) {}.toList())
        assertEquals(search.getJSONArray("arbeitnow").objects().map(::ad), arbeitnow(wanted, get) {}.toList())
    }

    @Test fun lettersBecomeLines() {
        fun word(text: String, x: Double, y: Double) = text.mapIndexed { i, c -> Glyph(c.toString(), x + 5 * i, y, 5.0, 10.0) }
        val found = toLines(word("World", 88.0, 50.1) + word("Hello", 60.0, 50.0) + word("2019", 300.0, 50.0) + word("Below", 60.0, 62.0))
        assertEquals(listOf("Hello World", "2019", "Below"), found.map { it.text })
    }

    @Test fun refreshKeepsWhatTheUserDid() = runBlocking {
        var agencyWorks = true
        var gone = false
        val asked = mutableListOf<String>()
        val file = File(folder.root, "jobs.json")
        val get: Getter = { url, _ ->
            asked += url
            if ("arbeitsagentur" in url && !agencyWorks) throw IOException("off")
            if (gone && "page=1" in url) "{\"data\": [], \"ergebnisliste\": []}" else answer(url)
        }
        var jobs = LocalJobs(file, get) {}
        jobs.setWishes(Wishes(search.getString("title"), listOf("Linux Administrator"), listOf("Docker"), emptyList()))
        assertEquals(emptyList<String>(), jobs.search(byUser = true))
        val first = jobs.jobs("", 0, "")
        assertEquals(3, first.size)
        assertEquals(emptyList<Job>(), jobs.unseen(0))
        val agencyAd = jobs.jobs("debian", 0, "").single()
        val other = jobs.jobs("home office", 0, "").single()
        jobs.change(agencyAd.id, "note", "Call on Monday")
        jobs.change(agencyAd.id, "own_stars", 5)
        jobs.change(first.first { it.company == "Paper Boat" }.id, "status", "applied")

        jobs = LocalJobs(file, get) {} // The app was restarted.
        asked.clear()
        jobs.search()
        assertEquals(first.map { it.id }.toSet(), jobs.jobs("", 0, "").map { it.id }.toSet())
        assertTrue("known texts are not loaded again", asked.none { "MTAwMDAtMS1T" in it })
        assertEquals("Call on Monday" to 5, jobs.details(agencyAd.id).let { it.note to it.ownStars })
        assertEquals(1, jobs.jobs("", 0, "applied").size)

        agencyWorks = false
        gone = true
        assertEquals(1, jobs.search().size)
        assertEquals("ads of a failing site stay", 3, jobs.jobs("", 0, "").size)
        agencyWorks = true
        assertEquals(emptyList<String>(), jobs.search())
        assertNull(jobs.jobs("", 0, "").find { it.id == other.id })
        assertEquals(2, jobs.jobs("", 0, "").size)
        gone = false
        jobs.search()
        assertEquals("an ad that comes back is not new", emptyList<Job>(), jobs.unseen(0))
        assertEquals(3, jobs.jobs("", 0, "").size)

        jobs.deleteAll()
        assertNull(jobs.wishes())
        assertEquals(emptyList<File>(), folder.root.listFiles()!!.toList())
    }
}
