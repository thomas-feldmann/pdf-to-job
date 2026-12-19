import contextlib
import http.client
import io
import json
import os
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from jobscout import boards, cli, config, db, demo, notify, rating, sources, web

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

        def get(url, *args, **more):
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

    def test_personio(self):
        feed = sources.parse_xml(b"""<?xml version="1.0"?><workzag-jobs><position><id>5</id><subcompany>Acme GmbH</subcompany>
            <office>Bonn</office><additionalOffices><office>Remote</office></additionalOffices><name>Support &amp; IT</name>
            <jobDescriptions><jobDescription><name>Tasks</name><value><![CDATA[<ul><li>Linux</li></ul>]]></value>
            </jobDescription></jobDescriptions><createdAt>2026-11-23T15:11:08+00:00</createdAt><salaryInformation>
            <min>2076.00</min><max>4660.00</max><currencyCode>EUR</currencyCode><type>monthly</type></salaryInformation>
            </position></workzag-jobs>""")
        job = self.read("personio", [feed])[0][0]
        self.assertEqual((job["title"], job["location"], job["remote"], job["posted"]), ("Support & IT", "Bonn; Remote", 1, "2026-11-23"))
        self.assertEqual((job["text"], job["salary_from"]), ("Tasks\n- Linux", None))
        bare = sources.parse_xml(b"<a><position><id>5</id><name>Support</name><jobDescriptions/></position></a>")
        jobs, calls = self.read("personio", [bare, feed])
        self.assertEqual((jobs[0]["text"], calls[1][-12:]), ("Tasks\n- Linux", "?language=en"))
        with self.assertRaises(ValueError):
            sources.parse_xml(b"<!DOCTYPE html><html></html>")

    def test_recruitee(self):
        job = self.read("recruitee", [{"offers": [{
            "id": 1, "title": "Admin", "locations": [{"city": "Bonn", "country": "Germany"}], "description": "<p>A</p>",
            "requirements": "<p>B</p>", "published_at": "2026-12-17 11:48:52 UTC",
            "salary": {"min": "50000", "max": 60000, "period": "year", "currency": "EUR"}}]}])[0][0]
        self.assertEqual((job["location"], job["text"], job["salary_from"]), ("Bonn, Germany", "A\n\nB", 50000))

    def test_workable_joins_the_places_of_one_job(self):
        base = {"shortcode": "X", "title": "Admin", "country": "Germany"}
        jobs, _ = self.read("workable", [{"name": "Acme", "jobs": [{**base, "city": "Bonn"}, {**base, "city": "Ulm"}]}])
        self.assertEqual([j["location"] for j in jobs], ["Bonn, Germany; Ulm, Germany"])

    def test_workday_pages_and_reads_only_wanted_texts(self):
        def page(total, title, path):
            return {"total": total, "jobPostings": [{"title": title, "externalPath": path, "locationsText": "2 Locations"}]}
        info = {"jobPostingInfo": {"jobDescription": "<p>Text</p>", "location": "Bonn", "additionalLocations": ["Ulm"],
                                   "startDate": "2026-12-16"}}
        calls = []
        answers = [page(2, "Linux Admin", "/job/Bonn/Linux-Admin_R1"), info, page(0, "Artist", "/job/Ulm/Artist_R2")]
        with mock.patch.object(sources.time, "sleep"):
            jobs = sources.read({"type": "workday", "board": "acme.wd3/Jobs", "search": "x"}, lambda t: "Linux" in t,
                                lambda url, body=None: calls.append((url, body)) or answers[len(calls) - 1])
        self.assertEqual([j["key"] for j in jobs], ["workday:acme.wd3/Jobs:R1", "workday:acme.wd3/Jobs:R2"])
        self.assertEqual((jobs[0]["location"], jobs[0]["text"], jobs[1]["text"]), ("Bonn; Ulm", "Text", ""))
        self.assertEqual((calls[0][1]["searchText"], calls[2][1]["offset"]), ("x", 1))
        with self.assertRaises(ValueError):
            sources.read({"type": "workday", "board": "acme.wd3/Jobs"}, get=lambda *a: page(5000, "A", "/job/A_1"))


class BoardsTest(unittest.TestCase):
    def test_addresses(self):
        for url, kind, board in (
                ("https://job-boards.greenhouse.io/acme/jobs/123", "greenhouse", "acme"),
                ("https://boards.greenhouse.io/embed/job_board/js?for=acme", "greenhouse", "acme"),
                ("https://jobs.eu.lever.co/acme/1-2", "lever-eu", "acme"),
                ("https://jobs.ashbyhq.com/Acme", "ashby", "Acme"),
                ("https://careers.smartrecruiters.com/Acme1/x", "smartrecruiters", "Acme1"),
                ("https://acme.jobs.personio.com/job/5?language=de", "personio", "acme"),
                ("https://acme.recruitee.com/o/admin", "recruitee", "acme"),
                ("https://apply.workable.com/acme/j/ABC", "workable", "acme"),
                ("https://acme.wd3.myworkdayjobs.com/de-DE/Jobs/job/Bonn/A_1", "workday", "acme.wd3/Jobs")):
            self.assertEqual(boards.detect(url), {"type": kind, "board": board}, url)
        for url in ("https://example.com/jobs", "https://apply.workable.com/j/ABC", "https://www.recruitee.com/",
                    "https://boards.greenhouse.io.example.com/acme", "nonsense", "https://jobs.lever.co/"):
            self.assertIsNone(boards.detect(url), url)

    def test_careers_page_with_a_link(self):
        page = '<script>{"u":"https:\\/\\/jobs.lever.co\\/acme\\/1"}</script><a href="https://jobs.lever.co/acme">Jobs</a>'
        found = boards.look_up("example.com/jobs", lambda url: [], lambda url: (url, page))
        self.assertEqual((found["type"], found["board"], found["has_ads"]), ("lever", "acme", False))
        with self.assertRaises(boards.NotFound):
            boards.look_up("example.com", None, lambda url: (url, "<p>Nothing</p>"))

    def test_home_network_is_refused(self):
        for url in ("http://127.0.0.1:8080/", "http://192.168.1.1/", "http://[::1]/", "file:///etc/passwd", "ftp://example.com/"):
            with self.assertRaises(boards.NotFound, msg=url):
                boards.read_page(url)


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

    def test_same_job_in_several_places_comes_once(self):
        demo.fill(self.path)
        with db.connect(self.path) as con:
            hit, = db.search(con, "hosting engineer web")
            self.assertEqual((hit["location"], hit["places"]), ("Sampleton", 3))
            self.assertEqual(len(db.other_places(con, hit["id"])), 2)
            db.update_mine(con, hit["id"], status="hidden")
            self.assertEqual(db.search(con, "hosting engineer web"), [])
            db.update_mine(con, hit["id"], status="saved")
            hit, = db.search(con, "hosting engineer web")
            self.assertEqual((hit["status"], hit["places"]), ("saved", 3))

    def test_group_key(self):
        key = db.group_key("Acme", "Admin (m/w/d) - Bonn", "Bonn, Germany")
        self.assertEqual(key, db.group_key("ACME", "Admin", "Ulm"))
        self.assertNotEqual(key, db.group_key("Acme", "Admin (Linux)", "Bonn"))

    def test_database_of_version_0_1_is_upgraded(self):
        demo.fill(self.path)
        con = sqlite3.connect(self.path)
        con.executescript("alter table jobs drop column group_key; alter table jobs drop column notified; drop table boards")
        con.close()
        with db.connect(self.path) as con:
            self.assertEqual(con.execute("select count(*) from jobs where group_key='' or notified=0").fetchone()[0], 0)
            self.assertEqual(db.search(con, status="applied")[0]["title"], "Linux System Administrator")
            self.assertTrue(db.is_known(con, "demo"))

    def test_default_path(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder), \
                mock.patch.dict(os.environ, {"XDG_DATA_HOME": "/somewhere"}):
            self.assertEqual(db.default_path(), Path("/somewhere/job-scout/jobs.db"))
            Path("jobs.db").touch()
            self.assertEqual(db.default_path(), Path("jobs.db"))


class NotifyTest(unittest.TestCase):
    cfg = {"rating": demo.RULES, "sources": [{"type": "ashby", "board": "acme"}],
           "notify": {"min_stars": 3, "discord_webhook_file": "hook"}}

    def fetch(self, con, *titles, fail=False):
        jobs = [sources.job("ashby", "acme", "Acme", f"{t}{i}", t, remote=1, text="Linux backup", location=f"City {i}")
                for i, t in enumerate(titles)]
        sent = []

        def send(url, text):
            if fail:
                raise notify.NotifyError("down")
            sent.append(text)
        with mock.patch.object(sources, "read", return_value=jobs), mock.patch.object(cli.time, "sleep"), \
                mock.patch.object(notify, "secret", return_value=""), mock.patch.object(notify, "send_discord", send), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.fetch(con, self.cfg), int(fail))
        return sent

    def test_only_new_good_ads_and_only_once(self):
        with tempfile.TemporaryDirectory() as folder, db.connect(Path(folder) / "t.db") as con:
            first = ["Linux Admin"]
            self.assertEqual(self.fetch(con, *first), [])  # Starting point
            more = [*first, "Storage Admin", "Storage Admin", "Baker"]
            self.assertEqual(self.fetch(con, *more, fail=True), [])
            text, = self.fetch(con, *more)  # The failed message comes again.
            self.assertIn("1 new job ad for you", text)
            self.assertIn("and 1 more", text)
            self.assertNotIn("Baker", text)
            self.assertEqual(self.fetch(con, *more), [])

    def test_discord_text_is_short_and_escaped(self):
        job = {"title": "*Admin* @everyone " + "x" * 100, "company": "A", "location": "", "stars": 4, "places": 1,
               "url": "https://example.com/1"}
        text = notify.discord_text([job] * 40)
        self.assertLess(len(text), 2000)
        self.assertIn(r"\*Admin\* \@everyone", text)
        self.assertRegex(text, r"and \d+ more$")

    def test_webhook_address_is_checked_and_never_shown(self):
        with self.assertRaises(notify.NotifyError) as e:
            notify.send_discord("https://example.com/api/webhooks/1/secret", "x")
        self.assertNotIn("secret", str(e.exception))


class ConfigTest(unittest.TestCase):
    def test_example_is_valid(self):
        self.assertTrue(config.load(ROOT / "config.example.toml")["sources"])

    def test_board_name_cannot_change_the_url(self):
        with self.assertRaises(config.ConfigError):
            config.check({"sources": [{"type": "ashby", "board": "../other?x="}]})

    def test_bad_settings(self):
        for bad in ({"sources": [{"type": "workday", "board": "acme"}]}, {"rating": {"near": "Bonn"}},
                    {"rating": {"title": [{"words": ["a"], "points": True}]}}, {"notify": {"min_stars": 9}},
                    {"notify": {"smtp_host": "mail.example.com"}}, {"rating": {"min_salary": float("nan")}}):
            with self.assertRaises(config.ConfigError, msg=bad):
                config.check(bad)

    def test_save_and_load_give_the_same(self):
        cfg = config.load(ROOT / "config.example.toml")
        cfg["rating"]["near"] = ['Quote " and \\ and ü', "line\nbreak\x7f"]
        cfg["own key"] = {"a": [1, 2.5], "b": True}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.toml"
            path.write_text("# by hand\n")
            config.save(path, cfg)
            config.save(path, cfg)
            self.assertEqual(config.load(path), cfg)
            self.assertEqual((Path(folder) / "config.toml.bak").read_text(), "# by hand\n")


class WebTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "t.db"
        demo.fill(path)
        self.config = Path(folder.name) / "config.toml"
        config.save(self.config, {"rating": demo.RULES, "notify": {"discord_webhook_file": "hidden-name"}})
        self.server = web.make_server(path, port=0, config_path=self.config, names=["jobs.lan"])
        thread = threading.Thread(target=self.server.serve_forever)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, body=None, kind="application/json", host=None):
        con = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        try:
            con.request(method, path, body, {**({"Content-Type": kind} if body is not None else {}),
                                              **({"Host": host} if host else {})})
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

    def test_settings(self):
        answer = self.call("GET", "/api/settings")[1]
        self.assertNotIn(b"hidden-name", answer)
        rules = {**json.loads(answer)["rating"], "title": [{"words": ["Marketing"], "points": 5}]}
        self.assertEqual(self.call("POST", "/api/settings", json.dumps({"rating": rules, "min_stars": 2}))[0], 200)
        self.assertEqual(config.load(self.config)["notify"], {"discord_webhook_file": "hidden-name", "min_stars": 2})
        best = json.loads(self.call("GET", "/api/jobs?stars=5")[1])
        self.assertEqual([j["title"] for j in best], ["Marketing Manager"])
        before = self.config.read_bytes()
        for bad in ('{"notify": {"smtp_host": "x"}}', '{"sources": [{"type": "ashby", "board": "../x"}]}', '{"rating": []}',
                    '{"sources": 5}', '{"min_stars": 0}'):
            self.assertEqual(self.call("POST", "/api/settings", bad)[0], 400, bad)
        self.assertEqual(self.config.read_bytes(), before)

    def test_foreign_host_names_are_refused(self):
        for host, code in (("evil.example", 403), ("jobs.lan:8080", 200), ("localhost:1", 200), ("192.168.1.5:80", 200), ("[::1]:80", 200)):
            self.assertEqual(self.call("GET", "/api/jobs", host=host)[0], code, host)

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
