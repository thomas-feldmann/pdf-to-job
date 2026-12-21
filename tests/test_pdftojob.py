import contextlib
import http.client
import io
import json
import re
import os
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from pdftojob import boards, collect, config, cv, cvimport, db, demo, notify, online, rating, sources, web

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


    def test_job_sites(self):
        """What the readers make of the answers is in tests/shared/phone_cases.json. Here are the parts that the phones do not have."""
        ad = {"title": "Admin", "companyName": "Acme", "guid": "https://himalayas.app/companies/a/jobs/b", "applicationLink": "https://himalayas.app/x?utm_source=api",
              "minSalary": 50000, "maxSalary": 60000, "currency": "USD", "salaryPeriod": "annual"}
        source = {"type": "himalayas", "board": "admin", "search": "Admin", "country": "DE"}
        job, = sources.read(source, get=lambda url: {"jobs": [ad, {**ad, "expiryDate": 1}], "totalCount": 2})  # The second one is over.
        self.assertEqual((job["salary_to"], job["currency"], job["url"]), (60000, "USD", ad["applicationLink"]))
        feed = sources.parse_xml("<rss><item><title>Admin @ A [B] GmbH [50.000 - 80.000 €]</title><link>https://germantechjobs.de/jobs/x?utm=1</link></item></rss>".encode())
        job, = sources.read({"type": "germantechjobs", "board": "newest"}, get=lambda url, parse: feed)
        self.assertEqual((job["company"], job["salary_from"], job["salary_to"], job["key"]), ("A [B] GmbH", 50000, 80000, "germantechjobs:newest:x"))
        for kind, pay, expected in (("swissdevjobs", "CHF 115'000 - 130'000", (115000, 130000, "CHF")), ("devitjobs-uk", "£35,000 - 60,000", (35000, 60000, "GBP")),
                                    ("devitjobs-us", "$49,920.50 - 62,400", (49920, 62400, "USD")), ("devitjobs-fr", "40\u202f000 - 57\u202f000 €", (40000, 57000, "EUR")),
                                    ("devitjobs-nl", "€33.732 - 33.732", (33732, 33732, "EUR")), ("germantechjobs", "? - ? €", (None, None, None))):
            feed = sources.parse_xml(f"<rss><item><title>Admin @ A [{pay}]</title><link>https://a.example/jobs/x</link></item></rss>".encode())
            job, = sources.read({"type": kind, "board": "newest"}, get=lambda url, parse: feed)
            self.assertEqual((job["salary_from"], job["salary_to"], job["currency"]), expected, kind)
        for bad in ({"type": "himalayas", "board": "x"}, {**source, "country": "Germany"}, {"type": "lever", "board": "x", "country": "DE"},
                    {"type": "remoteok", "board": "x", "search": "Admin"}):
            with self.assertRaises(config.ConfigError, msg=bad):
                config.check({"sources": [bad]})

    def test_missing_ads_of_job_sites_stay_for_some_days(self):
        with tempfile.TemporaryDirectory() as folder, db.connect(Path(folder) / "jobs.db") as con:
            for key, day in (("remoteok:newest:1", "2026-01-01"), ("remoteok:newest:2", db.today())):
                db.save_job(con, {"key": key, "source": "remoteok:newest", "title": "x", "company": "y"})
                con.execute("update jobs set last_seen=? where key=?", (day, key))
            self.assertEqual(db.close_old(con, "remoteok:newest"), 1)


CV_EN = """Alex Example
Support specialist
alex@example.com  +49 170 1234567

WORK EXPERIENCE
Technical Support Engineer  2021 - present
Harbour Systems, Sampleton
• Linux servers and backup
• Guides for the help centre
Service Desk Assistant  03/2018 – 12/2020
Maple Supplies
EDUCATION
IT specialist 2015 to 2018
Skills
Systems: Linux (Debian, Ubuntu), Windows, Docker
Languages
English, German
"""
CV_DE = """Lebenslauf
Alex Beispiel
Berufserfahrung
seit 04/2019
IT-Systemadministrator (m/w/d)
Beispiel GmbH, Bonn
- Betreuung der Server
2012 - 2019
Servicetechniker
Muster AG
Kenntnisse
Linux
Proxmox
"""


class ImportTest(unittest.TestCase):
    def test_english(self):
        d = cvimport.parse(CV_EN)
        self.assertEqual((d["cv"]["name"], d["cv"]["headline"], d["title"]), ("Alex Example", "Support specialist", "Technical Support Engineer"))
        self.assertEqual(d["titles"], ["Technical Support Engineer", "Service Desk Assistant"])
        self.assertEqual(d["skills"], ["Linux (Debian, Ubuntu)", "Windows", "Docker"])
        first = d["cv"]["sections"][0]["entries"][0]
        self.assertEqual((first["place"], first["period"]), ("Harbour Systems, Sampleton", "2021 - present"))
        self.assertEqual(first["text"], "- Linux servers and backup\n- Guides for the help centre")
        self.assertIn("+49 170 1234567", d["cv"]["contact"])
        cv.check(d["cv"])

    def test_german(self):
        d = cvimport.parse(CV_DE)
        self.assertEqual((d["cv"]["name"], d["title"], d["titles"]), ("Alex Beispiel", "IT-Systemadministrator", ["IT-Systemadministrator", "Servicetechniker"]))
        self.assertEqual(d["cv"]["sections"][0]["entries"][1]["place"], "Muster AG")

    def test_own_projects_are_no_job_title(self):
        d = cvimport.parse("Experience\nOwn projects  since 2025\nSupport Engineer (2nd Level)  2017 - 2025\nAcme\nExperience\nTechnician 2015 - 2016")
        self.assertEqual((d["title"], d["titles"], len(d["cv"]["sections"])), ("Support Engineer", ["Support Engineer", "Technician"], 1))

    def test_sidebar_is_read_on_its_own(self):
        def line(x, y, text, width=100):
            return f'<line xMin="{x}" yMin="{y}" xMax="{x + width}" yMax="{y + 10}"><word xMin="0">{text}</word></line>'
        side = ["Skills", "Linux", "Docker", "Languages", "English", "German"]
        main = ["Alex Example", "Experience", "Support Engineer", "Acme", "• Linux &amp; more", "that goes on", "Education"]
        page = '<page width="600.0" height="800.0">' + "".join(line(20, 50 + 20 * i, t) for i, t in enumerate(side)) + "".join(
            line(200, 50 + 20 * i, t, 250) for i, t in enumerate(main)) + line(480, 90, "seit 2020", 80)
        d = cvimport.parse(cvimport.read_columns(page))
        entry = d["cv"]["sections"][0]["entries"][0]
        self.assertEqual((d["cv"]["name"], d["title"], d["skills"]), ("Alex Example", "Support Engineer", ["Linux", "Docker"]))
        self.assertEqual((entry["place"], entry["period"], entry["text"]), ("Acme", "seit 2020", "- Linux & more that goes on"))
        dates = "".join(line(20, 50 + 20 * i, f"201{i} - 201{i + 1}", 60) + line(200, 50 + 20 * i, f"Job {i}") for i in range(8))
        self.assertIn("2011 - 2012 | Job 1", cvimport.read_columns('<page width="600" height="800">' + dates))

    def test_skills_keep_their_groups(self):
        layouts = {
            "lines": "Skills\nOperating systems\nLinux | Debian\nWindows\nStorage\nRAID | LVM\nNetworking\nVPN | SSH\nRemote support",
            "labels": "Skills\nOperating systems: Linux, Debian, Windows\nStorage: RAID, LVM\nNetworking: VPN, SSH, Remote support",
            "table": "Skills\nOperating systems | Linux, Debian, Windows\nStorage | RAID, LVM\nNetworking | VPN, SSH, Remote support",
            "rows": "Skills\nOperating systems | Linux | Debian | Windows\nStorage | RAID | LVM\nNetworking | VPN | SSH | Remote support",
        }
        groups = [["Operating systems", ["Linux", "Debian", "Windows"]], ["Storage", ["RAID", "LVM"]], ["Networking", ["VPN", "SSH", "Remote support"]]]
        for name, text in layouts.items():
            d = cvimport.parse(text)
            self.assertEqual(d["skill_groups"], groups, name)
            self.assertEqual(d["skills"], [x for _, found in groups for x in found], name)
            self.assertEqual(cv.check(d["cv"])["lists"][0]["items"][3], {"text": "RAID", "show": True, "group": "Storage"}, name)

    def test_plain_skills_get_no_groups(self):
        for text in ("Skills\nPython | Java | Go\nDocker | Kubernetes | Helm", "Skills\nLinux\nWindows, macOS", "Skills\nPython, Java\nDocker, Git"):
            self.assertEqual([g for g, _ in cvimport.parse(text)["skill_groups"]], [""], text)

    def test_languages_interests_and_attachments(self):
        d = cvimport.parse("Languages\nGerman | native speaker\nEnglish | C1\nInterests\nHomelab, open source, Linux-\nDistributionen\n"
                           "A t t a c h m e n t s\nReference letter\nFurther certificates on request")
        lists = {x["heading"]: [i["text"] for i in x["items"]] for x in d["cv"]["lists"]}
        self.assertEqual(lists, {"Languages": ["German (native speaker)", "English (C1)"],
                                 "Interests": ["Homelab", "open source", "Linux-Distributionen"]})

    def test_strange_text_does_not_break_it(self):
        for text in ("", "x", "\f\f2020", "Experience\n2020 - 2021", "Skills\n((,,", "Experience\n" + "2020 - 2021\n" * 300):
            cv.check(cvimport.parse(text)["cv"])
        with self.assertRaises(cvimport.ImportFailed):
            cvimport.pdf_text(b"<html>")

    def test_same_title_comes_first(self):
        old = {"exclude_title": ["intern"], "title": [{"words": ["old"], "points": 2}, {"words": ["senior"], "points": -1}]}
        rules = cvimport.rules(old, "IT-Systemadministrator", ["Servicetechniker"], ["Linux (Debian, Ubuntu)", "Docker"], [])
        config.check({"rating": rules})
        stars = [rating.rate(ad(title=t, text="Debian and Docker"), rules)[0] for t in
                 ("IT Systemadministrator (m/w/d)", "Systemadministrator", "Servicetechniker", "Baker", "Senior intern")]
        self.assertEqual(stars, [5, 3, 2, 0, 0])
        self.assertNotIn({"words": ["old"], "points": 2}, rules["title"])
        self.assertIn({"words": ["senior"], "points": -1}, rules["title"])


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
                contextlib.redirect_stderr(io.StringIO()), mock.patch.object(collect.time, "sleep"):
            with mock.patch.object(sources, "read", return_value=[job]):
                self.assertEqual(collect.fetch(con, cfg), 0)
            with mock.patch.object(sources, "read", side_effect=OSError("down")):
                self.assertEqual(collect.fetch(con, cfg), 1)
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
            self.assertEqual(db.default_path(), Path("/somewhere/pdf-to-job/jobs.db"))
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
        with mock.patch.object(sources, "read", return_value=jobs), mock.patch.object(collect.time, "sleep"), \
                mock.patch.object(notify, "secret", return_value=""), mock.patch.object(notify, "send_discord", send), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(collect.fetch(con, self.cfg), int(fail))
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

    def test_cv_for_one_ad_leaves_the_general_one_alone(self):
        def get(query=""):
            return json.loads(self.call("GET", "/api/cv" + query)[1])

        def post(**data):
            return self.call("POST", "/api/cv", json.dumps(data))[0]
        first = get("?job=2")
        self.assertEqual((first["adapted"], first["cv"], first["ad"]["company"]), (False, get()["cv"], "Bluebird Storage"))
        self.assertIn("Linux", first["ad"]["words"])
        changed = {**first["cv"], "headline": "Storage support"}
        self.assertEqual(post(job=2, cv=changed), 200)
        self.assertEqual((get("?job=2")["cv"]["headline"], get()["cv"]["headline"]), ("Storage support", demo.CV["headline"]))
        self.assertTrue(json.loads(self.call("GET", "/api/jobs/2")[1])["has_cv"])
        self.assertEqual(post(job=2, cv=None), 200)
        self.assertFalse(get("?job=2")["adapted"])
        photo = "data:image/jpeg;base64," + "A" * 400_000
        self.assertEqual(post(job=None, cv={**changed, "photo": photo}), 200)
        self.assertEqual(get()["cv"]["photo"], photo)
        for bad in (None, {"photo": "https://example.com/x.png"}, {"style": {"color": "red"}}, {"style": {"size": 99}},
                    {"sections": [{"entries": ["x"]}]}, {"name": 5}):
            self.assertEqual(post(job=None, cv=bad), 400, bad)
        self.assertEqual((post(job=999, cv=changed), self.call("GET", "/api/cv?job=x")[0]), (400, 400))

    def test_upload_changes_rules_and_sources(self):
        status, answer = self.call("POST", "/api/cv/read", json.dumps({"text": CV_DE}))
        draft = json.loads(answer)
        self.assertEqual((status, draft["title"], draft["near"]), (200, "IT-Systemadministrator", demo.RULES["near"]))
        self.assertEqual(json.loads(self.call("GET", "/api/cv")[1])["cv"]["name"], demo.CV["name"])  # Only a draft
        use = {"cv": draft["cv"], "title": draft["title"], "titles": draft["titles"], "skills": draft["skills"], "near": []}
        for _ in range(2):
            self.assertEqual(self.call("POST", "/api/cv/use", json.dumps(use))[0], 200)
        cfg = config.load(self.config)
        self.assertEqual(cfg["sources"], [])  # The example of the template is gone, nothing is added.
        for country, kinds in (("DE", 6), ("US", 5), ("", 13)):  # A new search replaces the old one.
            self.assertEqual(self.call("POST", "/api/cv/use", json.dumps({**use, "search": True, "country": country}))[0], 200)
            found = config.load(self.config)["sources"]
            self.assertEqual((len(found), found[0]["search"], found[0].get("country", "")), (kinds, "IT System Administrator", country))  # Himalayas gets the English title
        self.assertEqual((cfg["rating"]["exclude_text"], cfg["notify"]), (demo.RULES["exclude_text"], {"discord_webhook_file": "hidden-name"}))
        self.assertEqual(json.loads(self.call("GET", "/api/cv")[1])["cv"]["name"], "Alex Beispiel")
        for path, bad in (("read", {"pdf": "!!"}), ("read", {"pdf": "PGh0bWw+"}), ("read", {}), ("use", {**use, "title": ""}), ("use", {**use, "country": "XX"}), ("use", {**use, "country": ["DE"]}), ("use", {**use, "skills": "x"})):
            self.assertEqual(self.call("POST", "/api/cv/" + path, json.dumps(bad))[0], 400, bad)

    def test_fetch_in_the_background(self):
        with mock.patch.object(collect, "fetch", side_effect=lambda con, cfg, folder, report, error: report("ok")):
            self.assertEqual(self.call("POST", "/api/fetch", "{}")[0], 200)
            for _ in range(200):
                state = json.loads(self.call("GET", "/api/fetch")[1])
                if not state["running"]:
                    break
                time.sleep(0.01)
        self.assertEqual((state["running"], state["done"], state["errors"]), (False, 1, []))

    def test_suggested_designs_are_valid(self):
        script = (Path(web.__file__).parent / "static" / "cv.js").read_text()
        found = re.findall(r'\{ layout: "(\w+)", color: "(#\w+)", font: "(\w+)", size: ([\d.]+), margin: (\d+) \}', script)
        self.assertEqual((len(found), {f[0] for f in found}), (8, set(cv.LAYOUTS)))
        for layout, color, font, size, margin in found:
            cv.check({**demo.CV, "style": {"layout": layout, "color": color, "font": font, "size": float(size), "margin": int(margin)}})

    def test_cv_keeps_only_known_fields(self):
        clean = cv.check({"name": "A", "evil": 1, "lists": [{"heading": "S", "items": [{"text": "x", "show": False, "y": 2}]}]})
        self.assertNotIn("evil", clean)
        self.assertEqual(clean["lists"][0]["items"], [{"text": "x", "show": False}])
        self.assertEqual(cv.check(clean), clean)
        self.assertEqual(cv.check(cv.EMPTY), cv.EMPTY)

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


class RemovedSourcesTest(unittest.TestCase):
    def test_old_files_still_work(self):
        kept = {"type": "lever", "board": "acme"}
        cfg = config.check({"sources": [{"type": "arbeitsagentur", "board": "x", "search": "Admin"}, kept, {"type": "arbeitnow", "board": "newest"}]})
        self.assertEqual(cfg["sources"], [kept])
        self.assertFalse(set(config.REMOVED) & (set(sources.READERS) | set(config.SOURCE_TYPES)))


class OnlineTest(unittest.TestCase):
    """The public test page: it must work without a database and must not keep anything."""

    def start(self, **more):
        server = online.make_server(port=0, names=["jobs.example"], **more)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_port

    def call(self, port, method, path, body=None, host="localhost"):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request(method, path, body and json.dumps(body), {"Host": host, "Content-Type": "application/json"})
        answer = c.getresponse()
        data = answer.read()
        c.close()
        return answer, data

    def test_pages(self):
        port = self.start(links={"privacy": "../privacy.html"})
        for path in ("/", "/online.js", "/app/", "/app/cv?job=1", "/app/cv.js", "/icon.svg"):
            self.assertEqual(self.call(port, "GET", path)[0].status, 200, path)
        answer, data = self.call(port, "GET", "/api/start", host="jobs.example")
        self.assertEqual(json.loads(data), {"cv": cv.EMPTY, "links": {"privacy": "../privacy.html"}})
        self.assertIn("frame-ancestors 'self'", answer.headers["Content-Security-Policy"])
        self.assertEqual(self.call(port, "GET", "/", host="evil.example")[0].status, 403)
        for path in ("/api/jobs", "/api/settings", "/api/cv"):  # Nothing of the normal interface
            self.assertEqual(self.call(port, "GET", path)[0].status, 404, path)
            self.assertEqual(self.call(port, "POST", path, {"x": 1})[0].status, 404, path)

    def test_reading_also_with_a_second_process(self):
        reader = self.start()
        for port in (reader, self.start(reader=f"http://127.0.0.1:{reader}")):
            answer, data = self.call(port, "POST", "/api/cv/read", {"text": CV_DE})
            self.assertEqual((answer.status, json.loads(data)["title"]), (200, "IT-Systemadministrator"))
            answer, data = self.call(port, "POST", "/api/cv/read", {"pdf": "PGh0bWw+"})
            self.assertEqual((answer.status, json.loads(data)["error"]), (400, "this is not a PDF file"))

    def test_search_keeps_no_title(self):
        asked = []

        def get(url, **more):
            asked.append(url)
            if "himalayas" in url:
                return {"totalCount": 1, "jobs": [{"title": "Linux Admin", "companyName": "Acme", "guid": "https://himalayas.app/companies/acme/jobs/1",
                                                   "applicationLink": "https://himalayas.app/companies/acme/jobs/1?utm_source=api", "description": "Docker"}]}
            if "jobicy" in url:
                raise OSError("down")
            return sources.parse_xml(b"<rss/>") if url.endswith("/rss") else []
        port = self.start()
        wishes = {"title": "Linux Admin", "titles": [], "skills": ["Docker"], "near": [], "country": "US"}
        with mock.patch.object(sources, "get_data", get), mock.patch.object(online.OnlineHandler, "cache", online.Cache()) as cache:
            for _ in range(2):
                found = json.loads(self.call(port, "POST", "/api/search", wishes)[1])
            self.assertEqual([(j["title"], j["site"], j["shown_stars"]) for j in found["jobs"]], [("Linux Admin", "Himalayas", 4)])
            self.assertEqual((found["errors"], "Docker" in found["words"]), (["Jobicy did not answer (OSError)"], True))
            self.assertEqual(sum("Linux" in u for u in asked), 4)  # Asked again, because searches are not kept
            self.assertEqual(sorted(cache.found), ["https://devitjobs.com/rss", "https://remoteok.com/api", "https://www.workingnomads.com/api/exposed_jobs/"])
            self.assertEqual(len(asked), 7)
        for bad in ({"title": ""}, {"country": "XX"}):
            self.assertEqual(self.call(port, "POST", "/api/search", {**wishes, **bad})[0].status, 400)

    def test_daily_counts(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "counts.json"
            port = self.start(counts=str(file))
            self.call(port, "POST", "/api/cv/read", {"text": CV_DE})
            self.call(port, "POST", "/api/cv/read", {"pdf": "PGh0bWw+"})
            with mock.patch.object(online.OnlineHandler, "search", lambda *_: {"jobs": []}):
                self.call(port, "POST", "/api/search", {"x": 1})
            self.assertEqual(list(json.loads(file.read_text()).values()), [{"read": 1, "failed": 1, "searches": 1}])
            before = file.read_bytes()
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            c.request("POST", "/api/cv/read", json.dumps({"text": CV_DE}), {"Host": "localhost", "Content-Type": "application/json", "X-Test": "1"})
            self.assertEqual(c.getresponse().status, 200)
            c.close()
            self.assertEqual(file.read_bytes(), before)  # Own tests are not counted.
            file.write_text("broken")
            with mock.patch("sys.stderr", new_callable=io.StringIO):
                self.assertEqual(self.call(port, "POST", "/api/cv/read", {"text": CV_DE})[0].status, 200)

    def test_errors_do_not_quote_the_cv(self):
        port = self.start()
        with mock.patch.object(online, "CHILD", [sys.executable, "-c", "raise SystemExit('Alex Beispiel')"]), \
                mock.patch("sys.stderr", new_callable=io.StringIO) as log:
            answer, data = self.call(port, "POST", "/api/cv/read", {"text": CV_DE})
        self.assertEqual((answer.status, "Beispiel" in log.getvalue()), (500, False))
        self.assertIn("RuntimeError", log.getvalue())

    def test_slow_uploads_do_not_block_others(self):
        port = self.start()
        slow = [socket.create_connection(("127.0.0.1", port)) for _ in range(6)]
        for c in slow:
            self.addCleanup(c.close)
            c.sendall(b"POST /api/cv/read HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: 1000000\r\n\r\n{")
        self.assertEqual(self.call(port, "POST", "/api/cv/read", {"text": CV_DE})[0].status, 200)

    def test_slow_upload_is_cut_off_and_frees_its_memory(self):
        handler = online.OnlineHandler.__new__(online.OnlineHandler)
        handler.memory, handler.rfile = online.Memory(100), io.BufferedReader(io.BytesIO(b"x" * 90))
        with mock.patch.object(online.time, "monotonic", side_effect=[0, 1000]), self.assertRaises(web.BadRequest):
            handler.receive(90)
        handler.rfile = io.BufferedReader(io.BytesIO(b"x" * 200))
        with self.assertRaises(online.Busy):
            handler.receive(200)

    def test_prepared_files_are_stopped(self):
        port = self.start()
        with mock.patch.object(online, "CHILD", [sys.executable, "-c", "while True: pass"]), mock.patch.object(online, "CHILD_TIME", 1):
            answer, data = self.call(port, "POST", "/api/cv/read", {"text": CV_DE})
        self.assertEqual((answer.status, json.loads(data)["error"]), (400, "reading this CV took too long"))
        for body in (b"[" + b"{}," * 300_000 + b"0]", b"[" * 200_000):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            c.request("POST", "/api/cv/read", body, {"Host": "localhost", "Content-Type": "application/json"})
            self.assertEqual(c.getresponse().status, 400)
            c.close()
        self.assertEqual(online.OnlineHandler.memory.free, online.MAX_WAITING)

    def test_very_long_words_and_wide_pages_are_read_quickly(self):
        start = time.monotonic()
        for text in ("a" * 200_000, "a." * 100_000, "a@" + "a-" * 100_000, "1" * 200_000, "Skills\n" + "a-\n" * 66_000, "www." * 50_000):
            cvimport.parse(text)
        self.assertIsNone(cvimport.find_gutter([(0, 0, 5, 5, "x")] * 50, 1e8))
        self.assertLess(time.monotonic() - start, 10)

    def test_many_spellings_of_a_skill(self):
        found = online.short([{"words": [f"a{i}" for i in range(5000)], "points": 1}] + [{"words": ["b"], "points": 1}] * 1000)
        self.assertEqual((len(found[0]["words"]), sum(len(r["words"]) for r in found)), (10, online.MAX_NAMES))
        with self.assertRaises(web.BadRequest):
            web.check_wishes({"title": "Admin", "titles": [], "skills": ["x" * 301], "near": []})



class PhoneCases(unittest.TestCase):
    def test_very_narrow_gap_is_no_gutter(self):
        lines = [(0, 0, 130, 10, "a"), (130, 0, 600, 10, "b")]
        self.assertIsNone(cvimport.find_gutter(lines, 600))

    def test_cases_for_the_phone_apps_are_current(self):
        sys.path.insert(0, str(Path(__file__).parent))
        import make_phone_cases
        with mock.patch.object(sources, "time", sources.time):
            for file, text in make_phone_cases.files().items():
                self.assertEqual(file.read_text(encoding="utf-8"), text, "run python3 tests/make_phone_cases.py and change both apps")

    def test_board_cases_for_the_phone_apps_are_current(self):
        sys.path.insert(0, str(Path(__file__).parent))
        import make_board_cases
        self.assertEqual(make_board_cases.FILE.read_text(encoding="utf-8"), make_board_cases.text(), "run python3 tests/make_board_cases.py and change both apps")


if __name__ == "__main__":
    unittest.main()
