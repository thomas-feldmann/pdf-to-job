"""Writes the country lists of the apps and tests/shared/phone_cases.json: what the phone apps must answer when they work without a server.

The apps read a CV, find ads and rate them with the same rules as this program. They are written in Kotlin and Swift,
so each of them is tested against these answers. Run this file after a change of the rules: python3 tests/make_phone_cases.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from pdftojob import config, countries, cvimport, rating, sources  # noqa: E402

CVS = {
    "english": """Robin Example
Linux System Administrator
robin@example.org | +49 221 555 0123 | https://example.org

EXPERIENCE
Linux System Administrator (m/f/d)\tsince 03/2021
Northwind Hosting, Exampleville
- Runs 40 Debian servers
- Plans backups
  and tests them
IT Support Specialist 2018 - 02/2021
Lighthouse Software
• First contact for 200 colleagues
Parental leave 2017 - 2018

EDUCATION
IT Specialist 2014 - 2017
Sampleton College

SKILLS
Systems: Linux (Debian, Ubuntu), Windows Server
Docker; Ansible, Bash
Docker

LANGUAGES
German, English
""",
    "german": """Lebenslauf
Kim Muster-Beispiel
Fachinformatikerin für Systemintegration

BERUFSERFAHRUNG
01/2020 – heute
IT-Systemadministratorin bei Beispiel GmbH
Musterstadt
- Betreuung von 80 Arbeitsplätzen
- VMware, Veeam und Active Directory
Juli 2016 – Dezember 2019
Servicetechniker/-in (m/w/d)
Papierboot AG | Köln
Arbeitssuchend 05/2016 - 06/2016

AUSBILDUNG
2013 - 2016 Ausbildung zur Fachinformatikerin
Berufskolleg Musterstadt

KENNTNISSE
Betriebssysteme: Debian, Windows 11
Fähigkeiten
PowerShell, Git
SPRACHKENNTNISSE
Deutsch, Englisch
""",
    "sidebar": "Alex Sample\nDevOps Engineer\nExperience\n2022 - present DevOps Engineer at Paper Boat Games\nBuild pipelines in 2023 with 5 people.\n"
               "Career History\nDeveloper, Quartz Analytics | Jan 2019 - Dec 2021\n\n\f\nAlex\nSkills\nPython • Kubernetes • Terraform\nInterests\nMusic, Hiking",
    # Headings with their first line, as in "Kenntnisse: Linux, Debian". Inside an entry such a line stays text.
    "inline_headings": """Max Beispiel - Lebenslauf

Linux Systemadministrator

Kenntnisse: Linux, Debian, Ubuntu, Bash,
Ansible, Git

Berufserfahrung:
2018 - 2025 Systemadministrator, Beispiel GmbH, Berlin
Tools: Puppet, Nagios
Skills: Perl, Cobol
2015 - 2018 Techniker, Muster AG

Ausbildung: Fachinformatiker für Systemintegration

Sprachen: Deutsch, Englisch
Technical skills: Docker; Proxmox
""",
    # Skills in groups, in four layouts, with a quote, broken words and attachments after them.
    "grouped_skills": "Kim Muster\n# Kenntnisse\nBetriebssysteme\nLinux | Debian\nWindows\nStorage\nRAID | LVM\nNetzwerk\nVPN | SSH\nFernwartung\n"
                      "Skills\nOperating systems: Linux, Windows\nStorage: RAID, Hyper-\nV\nKenntnisse\nServer | Docker, Docker Compose\n"
                      "Netzwerk | VPN, DNS\nAus eigenen Projekten nginx, Git\nSkills\nSystems | Linux | Windows\nStorage | RAID | LVM\n"
                      "Own projects nginx | Git\n„A quote from a letter.“\nA t t a c h m e n t s\nReference letter",
    # A year at the end of a line is no postal code of the word below it.
    "year_at_line_end": "Kim Muster\nSupport seit 2025\nAdresse\nMusterweg 1\n12345 Musterstadt\nExperience\nTechnician 2020 - 2025",
    "plain_skills": "Skills\nPython | Java | Go\nDocker | Kubernetes | Helm\nLinux\nWindows, macOS",
    "without_jobs": "Jo Nobody\nCook\nI like to cook and I am looking for a job in a kitchen.\nSkills\nCooking, Baking",
    "empty": "",
}


def page(width, height, *lines):
    return {"width": width, "height": height, "lines": [dict(zip(("left", "top", "right", "bottom", "text"), x)) for x in lines]}


LAYOUTS = {
    "one_column": [page(600, 800, (50, 40, 200, 55, "Robin Example"), (50, 100, 250, 112, "Administrator"), (430, 101, 550, 111, "2019 - 2021"),
                        (50, 80, 120, 92, "Experience"))],
    "two_columns": [page(600, 800, *[(40, 50 + 20 * n, 170, 62 + 20 * n, f"Side {n}") for n in range(8)],
                         *[(220, 45 + 18 * n, 560, 57 + 18 * n, f"Main line {n}") for n in range(12)]),
                    page(600, 800, (40, 50, 170, 62, "Second page"), (220, 50, 500, 62, "beside it"))],
    "dates_beside_jobs": [page(600, 800, *[(40, 50 + 40 * n, 130, 62 + 40 * n, f"{2010 + n} - {2011 + n}") for n in range(8)],
                               *[(220, 50 + 40 * n, 560, 62 + 40 * n, f"Job {n}") for n in range(8)])],
}

HTML = ["<p>Hello&nbsp;<b>world</b></p><ul><li>One</li><li>Two &amp; three</li></ul>", "&lt;p&gt;Twice &amp;amp; escaped&lt;/p&gt;",
        "a<br/>b<br>\n\n\nc", "<script>bad()</script>Text<style>x{}</style> end", "Gr&uuml;&szlig;e &#8211; 5 &lt; 6", "", "  spaces \t and\r\nlines  "]

JOB = {"title": "", "text": "", "location": "", "remote": 0, "salary_from": None, "salary_to": None, "currency": None}
WISH = {"title": "Linux System Administrator", "titles": ["IT Support Specialist", "Linux System Administrator"],
        "skills": ["Linux (Debian, Ubuntu)", "Docker", "C++", "R"], "near": ["Köln", "Bonn"]}
RATINGS = [(WISH, {**JOB, **job}) for job in (
    {"title": "Linux System Administrator (m/w/d)", "text": "Debian, Docker and C++.", "location": "Köln"},
    {"title": "Linux System Administrator", "text": "Docker", "location": "Hamburg"},
    {"title": "System Administrator Windows", "text": "no Linux", "location": "", "remote": 1},
    {"title": "IT Support Specialist", "text": "", "location": "50667 Köln, Deutschland"},
    {"title": "Linuxadministrator", "text": "Linux", "location": "Bonn"},
    {"title": "Cook", "text": "Linux Docker", "location": "Köln"})] + [
    ({"title": "IT Systemadministrator", "titles": [], "skills": [], "near": []},
     {**JOB, "title": "IT-Systemadministrator", "location": "Berlin"}),
    ({"title": "Fachinformatiker-Systemintegration", "titles": ["IT-Techniker"], "skills": [], "near": ["Düsseldorf"]},
     {**JOB, "title": "Fachinformatiker Systemintegration", "location": "DÜSSELDORF"}),
    ({"title": "Cook", "titles": [], "skills": ["Baking"], "near": ["Bonn"]}, {**JOB, "title": "COOK", "text": "baking", "location": "Bonn"}),
    # German titles also fit ads in English.
    ({"title": "Linux Systemadministratorin", "titles": [], "skills": [], "near": []},
     {**JOB, "title": "Senior Linux System Administrator", "location": "Remote", "remote": 1}),
    ({"title": "Fachinformatiker für Systemintegration", "titles": [], "skills": [], "near": []},
     {**JOB, "title": "System Administrator (Windows)", "location": ""})]

def himalaya(number, title, **more):
    page = f"https://himalayas.app/companies/acme/jobs/{number}"
    return {"title": title, "companyName": "Acme", "guid": page, "applicationLink": page + "?utm_source=api", "locationRestrictions": [],
            "description": "<p>Debian &amp; Docker</p>", "pubDate": 1797638400, "expiryDate": 4102444800, **more}


TITLE, WORDS, COUNTRY = "Linux Administrator & mehr", ["Linux Administrator"], "DE"
SEARCH = "Linux+Administrator+%26+mehr"
ITEM = "<item><title>{}</title><link>{}</link><pubDate>{}</pubDate><description>{}</description></item>"
ANSWERS = {
    f"https://himalayas.app/jobs/api/search?q={SEARCH}&country=DE&page=1": {"totalCount": 21, "jobs": [
        himalaya("linux-1", "Linux Administrator (m/w/d)", locationRestrictions=["Germany", "Austria"]),
        himalaya("linux-2", "Linux Administrator", locationRestrictions=list("ABCDEFG"), companyName="Yamaha&amp;#x9;"), himalaya("linux-3", "Linux Administrator old", expiryDate=1),
        himalaya("cook", "Cook")]},
    f"https://himalayas.app/jobs/api/search?q={SEARCH}&country=DE&page=2": {"totalCount": 21, "jobs": [himalaya("linux-4", "Linux Administrator II", companyName=None)]},
    f"https://jobicy.com/api/jobs?count=100&tag={SEARCH}&geo=germany": {"success": True, "jobs": [
        {"id": 7, "url": "https://jobicy.com/jobs/7-linux", "jobTitle": "Linux Administrator &#8211; Night", "companyName": "Paper &amp; Boat", "jobGeo": "Europe,  USA",
         "jobDescription": "<p>Docker</p>", "pubDate": "2026-12-18T10:00:00+00:00", "expiryDate": "2099-01-01T00:00:00+00:00"},
        {"id": 8, "url": "https://jobicy.com/jobs/8-linux", "jobTitle": "Linux Administrator", "expiryDate": "2026-01-01T00:00:00+00:00"}]},
    "https://remoteok.com/api": [{"legal": "Please link back"}, {
        "id": "11", "position": "Linux Administrator", "company": "Quartz", "location": "Worldwide", "date": "2026-12-17T00:00:01+00:00",
        "description": "Night shift", "url": "https://remoteOK.com/remote-jobs/11"}, {
        "id": "12", "position": "Linux Administrator", "company": "Quartz", "location": "US Only", "date": "2026-12-17T00:00:01+00:00",
        "description": "", "url": "https://remoteOK.com/remote-jobs/12"}],
    "https://www.workingnomads.com/api/exposed_jobs/": [
        {"url": "https://www.workingnomads.com/job/go/2104337/", "title": "Linux Administrator", "company_name": "Nomad", "location": "the US, the EU",
         "pub_date": "2026-12-17T04:16:56-05:00", "description": "<h1>About</h1>Debian"},
        {"url": "https://www.workingnomads.com/job/go/1/", "title": "Cook", "location": ""}],
    f"https://jobsearch.api.jobtechdev.se/search?q={SEARCH}&limit=100": {"hits": [
        {"id": "31", "webpage_url": "https://arbetsformedlingen.se/platsbanken/annonser/31", "headline": "Linux Administrator", "employer": {"name": "Kommun"},
         "workplace_address": {"municipality": "Malmö", "country": "Sverige"}, "publication_date": "2026-12-16T00:00:00", "description": {"text": "Docker"}},
        {"id": "32", "webpage_url": "https://arbetsformedlingen.se/platsbanken/annonser/32", "headline": "Linux Administrator remote", "employer": None,
         "workplace_address": None, "description": None}]},
    "https://germantechjobs.de/rss": "<rss><channel><title>x</title>" + "".join(ITEM.format(*row) for row in (
        ("<![CDATA[Linux Administrator (m/w/d)\n @ Beispiel [IT] GmbH & Co. KG [50.000 - 80.000 €]]]>", "https://germantechjobs.de/jobs/Beispiel-Linux?utm_source=our_rss_feed&amp;utm_medium=our_rss_feed",
         "Sat, 19 Dec 2026 18:44:27 GMT", "<![CDATA[<b>Technologies:</b><ul><li>Docker</li></ul>]]>"),
        ("<![CDATA[Linux Administrator]]>", "https://germantechjobs.de/jobs/no-company", "", ""),
        ("<![CDATA[Cook @ Kitchen [? - ? €]]]>", "https://germantechjobs.de/jobs/cook", "", ""))) + "</channel></rss>",
    **{f"https://{host}/rss": "<rss><channel>" + ITEM.format(f"Linux Administrator 80% @ Acme [{pay}]", f"https://{host}/jobs/Acme-Linux?utm_source=our_rss_feed",
                                                            "Sat, 19 Dec 2026 18:44:27 GMT", "<![CDATA[Docker]]>") + "</channel></rss>"
       for host, pay in (("swissdevjobs.ch", "CHF 115'000 - 130'000"), ("devitjobs.uk", "£35,000 - 60,000"), ("devitjobs.com", "$49,920 - 62,400"),
                         ("devitjobs.fr", "40\u202f000 - 57\u202f000 €"), ("devitjobs.nl", "€33.732 - 43.732"))},
    "https://feinaactiva.gencat.cat/api/offers/offers-xml": "<ofertes><feinaactiva>"
        "<ad><id>FA1</id><url>https://feinaactiva.gencat.cat/search/offers/detail/FA1</url><title>LINUX ADMINISTRATOR (H/D)</title><content>Tasques d&apos;un equip\nDocker</content>"
        "<company>Sol &amp; Mar, SL</company><experience></experience><requirements>català</requirements><studies/><contract>Indefinit</contract><workingHours></workingHours>"
        "<date>05/11/2026</date><salaryMin>1500</salaryMin><city>SANT QUIRZE DEL VALLÈS</city><region>BARCELONA</region></ad>"
        "<ad><id>FA2</id><url>https://feinaactiva.gencat.cat/search/offers/detail/FA2</url><title>Cook</title><content></content><company></company><date></date><city></city></ad>"
        "</feinaactiva></ofertes>",
    "https://berlinstartupjobs.com/feed/": "<rss><channel>" + ITEM.format(
        "Linux Administrator (f/m/d) // Start &amp; Up &#8211; Berlin", "https://berlinstartupjobs.com/engineering/linux-start-up/", "Tue, 5 Jan 2027 13:00:52 +0000",
        "<![CDATA[<p>Debian</p>]]>") + "</channel></rss>",
    "https://berlinstartupjobs.com/feed/?paged=2": "<rss><channel></channel></rss>",
    "https://berlinstartupjobs.com/feed/?paged=3": "<rss><channel></channel></rss>",
}
PLACES = ["", "Worldwide", "Anywhere", "US Only", "USA", "Contact us", "Europe", "EMEA, LATAM", "Germany, Austria", "Anywhere in PT, MT in the United States",
          "Latin America (excluding Costa Rica), Kenya", "the US, the EU, the UK", "Papua New Guinea", "APAC"]


def answer(url, parse=None):
    if url not in ANSWERS:
        raise OSError("404")
    return parse(ANSWERS[url].encode()) if parse else ANSWERS[url]


def layout_text(pages):
    xml = ""
    for p in pages:
        xml += f'<page width="{p["width"]}" height="{p["height"]}">'
        for x in p["lines"]:
            xml += (f'<line xMin="{x["left"]}" yMin="{x["top"]}" xMax="{x["right"]}" yMax="{x["bottom"]}">'
                    f'<word a="">{x["text"]}</word></line>')
        xml += "</page>"
    return cvimport.read_columns(xml)


def read_cv(text):
    found = cvimport.parse(text)
    return {"title": found["title"], "titles": found["titles"], "skills": found["skills"], "near": found["near"]}


def rate(wish, job):
    rules = cvimport.rules(config.check({})["rating"], wish["title"], wish["titles"], wish["skills"], wish["near"])
    stars, reasons = rating.rate(job, rules)
    return {"wish": wish, "job": job, "stars": stars, "reasons": reasons}


def make():
    sources.time = type("NoPause", (), {"sleep": staticmethod(lambda seconds: None)})
    wanted = lambda text: bool(rating.find(WORDS, text))  # noqa: E731
    found = {}
    for source in sources.site_searches(TITLE, COUNTRY) + [s for s in sources.site_searches(TITLE) if sources.ONLY_IN.get(s["type"], COUNTRY) != COUNTRY]:
        ads = sources.read({**source, "board": "online"}, wanted, answer)
        found[source["type"]] = [{k: ad[k] for k in ("key", "title", "company", "location", "url", "posted", "text", "remote")} for ad in ads]
    return {
        "cvs": [{"name": n, "text": t, **read_cv(t)} for n, t in CVS.items()],
        "layouts": [{"name": n, "pages": p, "text": layout_text(p)} for n, p in LAYOUTS.items()],
        "html": [{"html": h, "text": sources.plain(h)} for h in HTML],
        "ratings": [rate(*case) for case in RATINGS],
        "places": [{"location": p, "country": c, "open": countries.is_open(p, c)} for p in PLACES for c in ("", "DE", "US", "GB", "CR", "CH", "IN", "PG")],
        "sites": {c: [s["type"] for s in sources.site_searches(TITLE, c)] for c in ("", "DE", "SE", "US", "CH", "ES")},
        # What each site is asked for: Himalayas and Jobicy get the English words of a German title.
        "queries": {t: {s["type"]: s.get("search", "") for s in sources.site_searches(t)} for t in (TITLE, "Linux Systemadministratorin", "Koch")},
        "search": {"title": TITLE, "wanted": WORDS, "country": COUNTRY, "answers": ANSWERS, "found": found},
    }


def table(start, row, end, more):
    rows = [f'{row}"{code}", "{name}", "{countries.OF_REGION[code]}", "{countries.JOBICY.get(code, "")}"),' for code, name in countries.CHOICES]
    return "\n".join([f"// Written by tests/make_phone_cases.py from pdftojob/countries.py. Do not change it here.\n{start}", *rows, end, *more, ""])


def words(values, opening, closing):
    return opening + ", ".join(f'"{v}"' for v in values) + closing


def files():
    swift = lambda data: "[" + ", ".join(f'"{k}": {words(v, "[", "]")}' for k, v in data.items()) + "]"  # noqa: E731
    kotlin = lambda data: "mapOf(" + ", ".join(f'"{k}" to {words(v, "listOf(", ")")}' for k, v in data.items()) + ")"  # noqa: E731
    return {
        ROOT / "shared" / "phone_cases.json": json.dumps(make(), ensure_ascii=False, indent=1) + "\n",
        ROOT.parent / "android/app/src/main/java/io/github/thomas_feldmann/pdftojob/Countries.kt": table(
            "package io.github.thomas_feldmann.pdftojob\n\nclass Country(val code: String, val name: String, val region: String, val jobicy: String)\n\nval Countries = listOf(",
            "    Country(", ")", [f"internal val MoreNames = {kotlin(countries.MORE_NAMES)}", f"internal val MoreRegions = {kotlin(countries.MORE_REGIONS)}",
                                  f"internal val EuCountries = {words(countries.EU, 'setOf(', ')')}"]),
        ROOT.parent / "ios/PDFtoJob/Core/Countries.swift": table(
            "struct Country: Sendable {\n    let code, name, region, jobicy: String\n    init(_ code: String, _ name: String, _ region: String, _ jobicy: String) {\n"
            "        (self.code, self.name, self.region, self.jobicy) = (code, name, region, jobicy)\n    }\n}\n\nlet countries: [Country] = [",
            "    Country(", "]", [f"let moreNames: [String: [String]] = {swift(countries.MORE_NAMES)}", f"let moreRegions: [String: [String]] = {swift(countries.MORE_REGIONS)}",
                                  f"let euCountries: Set<String> = {words(countries.EU, '[', ']')}"]),
    }


if __name__ == "__main__":
    for file, text in files().items():
        file.write_text(text, encoding="utf-8")
        print(file)
