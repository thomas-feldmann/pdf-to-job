import contextlib
import http.client
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from jobscout import cli, config, db, demo, rating, sources, web

ROOT = Path(__file__).parent.parent


def ad(**change):
    return {"title": "Linux Administrator", "text": "", "location": "", "remote": 0,
            "salary_from": None, "salary_to": None, "currency": None, **change}


class RatingTest(unittest.TestCase):
    rules = demo.RULES

    def test_good_ad_gets_more_stars_than_distant_one(self):
        text = "Debian, Docker"
        self.assertEqual(rating.rate(ad(location="Sampleton", text=text), self.rules)[0], 4)
        self.assertEqual(rating.rate(ad(location="Elsewhere", text=text), self.rules)[0], 3)

    def test_negated_exclusion_does_not_count(self):
        self.assertGreater(rating.rate(ad(text="There is no night shift."), self.rules)[0], 0)
        self.assertEqual(rating.rate(ad(text="Includes night shift."), self.rules)[0], 0)

    def test_whole_words_only(self):
        self.assertIsNone(rating.find(["intern"], "International support"))
        self.assertEqual(rating.find(["C++"], "C++ developer"), "C++")

    def test_title_needs_a_wanted_word(self):
        self.assertEqual(rating.rate(ad(title="Baker", text="Linux"), self.rules)[0], 0)

    def test_salary_in_other_currency_is_ignored(self):
        low = {"salary_from": 20000, "salary_to": 30000, "remote": 1}
        self.assertLess(rating.rate(ad(**low, currency="EUR"), self.rules)[0],
                        rating.rate(ad(**low, currency="USD"), self.rules)[0])


class SourceTest(unittest.TestCase):
    def read(self, kind, answers, wanted=lambda t: True):
        calls = []

        def get(url):
            calls.append(url)
            return answers[len(calls) - 1]
        with mock.patch.object(sources.time, "sleep"):
            return sources.read({"type": kind, "board": "acme", "name": "Acme"}, wanted, get), calls

    def test_greenhouse(self):
        jobs, _ = self.read("greenhouse", [{"jobs": [{
            "id": 7, "title": "Support &amp; Ops", "location": {"name": "Remote, Germany"},
            "absolute_url": "https://example.com/7", "updated_at": "2026-01-02T03:04:05Z",
            "content": "&lt;p&gt;Hello&lt;/p&gt;&lt;ul&gt;&lt;li&gt;One&lt;/li&gt;&lt;/ul&gt;"}]}])
        self.assertEqual(jobs[0]["key"], "greenhouse:acme:7")
        self.assertEqual((jobs[0]["title"], jobs[0]["posted"], jobs[0]["remote"]), ("Support & Ops", "2026-01-02", 1))
        self.assertEqual(jobs[0]["text"], "Hello\n\n- One")

    def test_lever_hourly_pay_is_not_a_yearly_salary(self):
        base = {"text": "Support", "categories": {"location": "Berlin"}}
        jobs, calls = self.read("lever-eu", [[
            {"id": "a", **base, "salaryRange": {"min": 20, "max": 30, "currency": "EUR", "interval": "per-hour-wage"}},
            {"id": "b", **base, "salaryRange": {"min": 50000, "max": 60000, "currency": "EUR", "interval": "per-year-salary"}}]])
        self.assertIn("api.eu.lever.co", calls[0])
        self.assertEqual([j["salary_from"] for j in jobs], [None, 50000])

    def test_ashby(self):
        jobs, _ = self.read("ashby", [{"jobs": [{"id": "x", "title": "Support", "isRemote": True}]}])
        self.assertEqual((jobs[0]["remote"], jobs[0]["location"]), (1, ""))

    def test_smartrecruiters_pages_and_reads_only_wanted_texts(self):
        first = {"totalFound": 2, "content": [{"id": "1", "name": "Linux Admin", "location": {"city": "Bonn", "country": "de"}}]}
        text = {"jobAd": {"sections": {"a": {"text": "<p>Full text</p>"}}}}
        second = {"totalFound": 2, "content": [{"id": "2", "name": "Artist"}]}
        jobs, calls = self.read("smartrecruiters", [first, text, second], lambda t: "Linux" in t)
        self.assertEqual([j["text"] for j in jobs], ["Full text", ""])
        self.assertEqual((jobs[0]["location"], len(calls)), ("Bonn, DE", 3))


class DatabaseTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "t.db"

    def test_search_survives_special_characters(self):
        demo.fill(self.path)
        with db.connect(self.path) as con:
            for words in ('"', 'AND OR', "c++ (", "*", "title:x"):
                db.search(con, words)
            self.assertEqual(len(db.search(con, "linux admin")), 2)

    def test_closed_ads_vanish_but_applications_stay(self):
        demo.fill(self.path)
        with db.connect(self.path) as con:
            self.assertEqual(db.close_missing(con, "demo", set()), len(demo.JOBS))
            self.assertEqual({r["status"] for r in db.search(con)}, {"applied", "saved"})

    def test_failed_board_keeps_its_ads(self):
        cfg = {"rating": demo.RULES, "sources": [{"type": "ashby", "board": "acme"}]}
        job = sources.job("ashby", "acme", "Acme", 1, "Linux Admin")
        with db.connect(self.path) as con, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()), mock.patch.object(cli.time, "sleep"):
            with mock.patch.object(sources, "read", return_value=[job]):
                self.assertEqual(cli.fetch(con, cfg), 0)
            with mock.patch.object(sources, "read", side_effect=OSError("down")):
                self.assertEqual(cli.fetch(con, cfg), 1)
            self.assertEqual(len(db.search(con)), 1)


class ConfigTest(unittest.TestCase):
    def test_example_is_valid(self):
        self.assertTrue(config.load(ROOT / "config.example.toml")["sources"])

    def test_board_name_cannot_change_the_url(self):
        with self.assertRaises(config.ConfigError):
            config.check({"sources": [{"type": "ashby", "board": "../other?x="}]})


class WebTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "t.db"
        demo.fill(path)
        self.server = web.make_server(path, port=0)
        thread = threading.Thread(target=self.server.serve_forever)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, body=None, kind="application/json"):
        con = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        try:
            con.request(method, path, body, {"Content-Type": kind} if body is not None else {})
            answer = con.getresponse()
            return answer.status, answer.read()
        finally:
            con.close()

    def test_change_and_read_back(self):
        change = json.dumps({"status": "interview", "own_stars": 5, "note": "Monday"})
        self.assertEqual(self.call("POST", "/api/jobs/2", change)[0], 200)
        job = json.loads(self.call("GET", "/api/jobs/2")[1])
        self.assertEqual((job["status"], job["shown_stars"], job["note"]), ("interview", 5, "Monday"))
        self.call("POST", "/api/jobs/2", '{"own_stars": null}')
        job = json.loads(self.call("GET", "/api/jobs/2")[1])
        self.assertEqual((job["own_stars"], job["note"]), (None, "Monday"))

    def test_bad_requests(self):
        for body in ('{"status": "boss"}', '{"own_stars": 9}', '{"own_stars": true}', "[]", "{"):
            self.assertEqual(self.call("POST", "/api/jobs/1", body)[0], 400, body)
        self.assertEqual(self.call("POST", "/api/jobs/1", "{}", "text/plain")[0], 400)
        for path in ("/api/jobs?stars=x", "/api/jobs?status=x", "/api/jobs/abc"):
            self.assertEqual(self.call("GET", path)[0], 400, path)
        for path in ("/../config.toml", "/jobs.db", "/api/jobs/999"):
            self.assertEqual(self.call("GET", path)[0], 404, path)


if __name__ == "__main__":
    unittest.main()
