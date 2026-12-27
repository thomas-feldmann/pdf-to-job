package io.github.thomas_feldmann.pdftojob

import java.io.File
import java.io.IOException
import kotlinx.coroutines.runBlocking
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Rule as TestRule
import org.junit.Test
import org.junit.rules.TemporaryFolder

/** The answers in tests/shared/board_cases.json come from the Python program. */
class CompanyBoardsTest {
    @get:TestRule val folder = TemporaryFolder()
    private val cases = JSONObject(File("../../tests/shared/board_cases.json").readText())
    private val answers = cases.getJSONObject("answers")
    private val title = cases.getString("title")
    private val words = Rule(cases.strings("wanted"), 1.0)
    private val get: Getter = { if (answers.has(it)) answers.get(it).toString() else throw IOException("404 $it") }
    private val post: Poster = { url, body ->
        val sent = JSONObject(body)
        if (url == BROAD_SEARCH) """{"jobs": []}""" else {
            assertEquals(setOf("appliedFacets", "limit", "offset", "searchText"), sent.keys().asSequence().toSet())
            get("$url ${sent.getInt("offset")}")
        }
    }

    @Test fun broadSearchSendsOnlyTitleAndCountry() {
        var sent = JSONObject()
        val wishes = Wishes("Nurse", listOf("Carer"), listOf("Wound care"), listOf("Bonn"), "DE")
        val ads = readBroadSearch(wishes) { url, body ->
            assertEquals(BROAD_SEARCH, url)
            sent = JSONObject(body)
            """{"jobs": [{"key": "adzuna:1", "title": "Nurse", "company": "Example", "location": "Bonn", "url": "https://example.com", "posted": "2026-12-01", "text": "Text", "remote": 0}, {"key": "jobicy:2", "title": "Nurse"}]}"""
        }.toList()
        assertEquals(listOf("adzuna:1"), ads.map { it.key })
        assertEquals("Adzuna", siteName(ads[0].key)) // Adzuna asks for this credit.
        assertEquals("Nurse", sent.getString("title"))
        assertEquals("DE", sent.getString("country"))
        for (key in listOf("titles", "skills", "near")) assertEquals(key, 0, sent.getJSONArray(key).length())
    }

    private fun found(o: JSONObject) = o.optJSONObject("found")?.let { it.getString("type") to it.getString("board") }

    @Test fun addresses() = cases.getJSONArray("addresses").objects().forEach {
        assertEquals(it.getString("address"), found(it), detectBoard(it.getString("address"))?.let { c -> c.type to c.board })
    }

    @Test fun pages() = cases.getJSONArray("pages").objects().forEach {
        assertEquals(it.getString("page"), found(it), detectInPage(it.getString("page"))?.let { c -> c.type to c.board })
    }

    @Test fun boards() = cases.getJSONArray("boards").objects().forEach { b ->
        val board = Company(b.getString("type"), b.getString("board"), b.getString("name"))
        val ads = b.getJSONArray("ads").objects().map {
            Ad(it.text("key"), it.getString("title"), it.text("company"), it.getString("location"), it.text("url"), it.text("posted"), it.getString("text"), it.getInt("remote") == 1)
        }
        assertEquals(board.type, ads, readBoard(board, title, get, post, {}) { words.find(it) != null }.ads)
        val quick = readBoard(board, title, get, post, {}, quick = true) { false }
        assertEquals(board.type, board.name, quick.name.ifEmpty { board.board })
        assertTrue(board.type, quick.total > 0)
        // The first look counts the ads that fit, if it sees all titles.
        val counted = readBoard(board, title, get, post, {}, quick = true) { words.find(it) != null }
        if (counted.fit != null) assertEquals(board.type, ads.size, counted.fit)
    }

    @Test fun companiesOnThePhone() = runBlocking {
        var works = true
        val file = File(folder.root, "jobs.json")
        val page = "https://example.com/careers"
        fun phone() = LocalJobs(file, { url ->
            if (answers.has(url)) { if (works) get(url) else throw IOException("off") }
            else if (Regex("rss|feed|feina") in url) "<rss></rss>" else if ("remoteok" in url || "nomads" in url) "[]" else "{}"
        }, post, { if (it == page) WebPage(page, "<a href='https://jobs.ashbyhq.com/Acme/b-1'>Job</a>") else throw IOException("404") }) {}
        var jobs = phone()
        jobs.setWishes(Wishes(title, emptyList(), listOf("Docker"), emptyList(), "DE"))
        assertEquals("Acme Ltd" to 2, jobs.addCompany(" http://apply.workable.com/acme/ ").let { it.first.name to it.second })
        assertEquals("ashby", jobs.addCompany("example.com/careers").first.type)
        for (bad in listOf("", "nonsense", "ftp://example.com", "example.com/nothing", "https://jobs.lever.co/unknown", page))
            assertThrows(bad, ApiError::class.java) { runBlocking { jobs.addCompany(bad) } }

        jobs = phone() // The app was restarted.
        assertEquals(listOf("workable", "ashby"), jobs.companies().map { it.type })
        assertEquals(2, jobs.counts().getValue("workable:acme:").total)
        assertTrue(jobs.counts().getValue("workable:acme:").fit != null)
        assertEquals(emptyList<String>(), jobs.search())
        val first = jobs.jobs("", 0, "")
        assertEquals(4, first.size)
        assertEquals(listOf(""), first.map { it.site }.distinct())
        val noted = first.first { it.company == "Acme" }
        jobs.change(noted.id, "note", "Call")

        works = false
        assertEquals(listOf("Acme Ltd did not answer", "Acme did not answer"), jobs.search())
        assertEquals("ads of a board that does not answer stay", 4, jobs.jobs("", 0, "").size)
        jobs.companies().forEach { jobs.removeCompany(it) }
        assertEquals("only touched ads stay", listOf(noted.id), jobs.jobs("", 0, "").map { it.id })
        assertEquals(emptyList<String>(), jobs.search())
        assertEquals(1, jobs.jobs("", 0, "").size)
    }
}
