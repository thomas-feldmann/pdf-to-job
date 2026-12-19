"""Writes tests/shared/phone_cases.json: what the phone apps must answer when they work without a server.

The apps read a CV, find ads and rate them with the same rules as this program. They are written in Kotlin and Swift,
so each of them is tested against these answers. Run this file after a change of the rules: python3 tests/make_phone_cases.py"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from pdftojob import config, cvimport, rating, sources  # noqa: E402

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
    ({"title": "Cook", "titles": [], "skills": ["Baking"], "near": ["Bonn"]}, {**JOB, "title": "COOK", "text": "baking", "location": "Bonn"})]

AGENCY = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc"
ANSWERS = {
    f"{AGENCY}/v6/jobs?was=Linux+Administrator+%26+mehr&size=50&page=1&angebotsart=1": {"ergebnisliste": [
        {"referenznummer": "10000-1-S", "stellenangebotsTitel": "Linux Administrator (m/w/d)", "firma": "Beispiel GmbH",
         "stellenlokationen": [{"adresse": {"ort": "Köln"}}, {"adresse": {"ort": "Köln"}}, {"adresse": {"ort": "Bonn"}}],
         "datumErsteVeroeffentlichung": "2026-12-01"},
        {"referenznummer": "10000-2/S", "hauptberuf": "Koch/Köchin", "externeURL": "https://example.com/cook"},
        {"referenznummer": "10000-3-S", "stellenangebotsTitel": "Linux Administrator Home Office", "stellenlokationen": [{}]}]},
    f"{AGENCY}/v4/jobdetails/MTAwMDAtMS1T": {"stellenangebotsBeschreibung": "Debian<br>und Docker"},
    "https://www.arbeitnow.com/api/job-board-api?page=1": {"links": {"next": "2"}, "data": [
        {"slug": "linux-1", "title": "Linux Administrator", "company_name": "Paper Boat", "location": "Berlin", "remote": True,
         "url": "https://www.arbeitnow.com/jobs/linux-1", "created_at": 1797681600, "description": "<p>Docker</p>"},
        {"slug": "cook-1", "title": "Cook", "company_name": "Kitchen", "location": "Bonn", "description": "x"}]},
    "https://www.arbeitnow.com/api/job-board-api?page=2": {"links": {}, "data": []},
}


def answer(url, headers=None):
    if url not in ANSWERS:
        raise OSError("404")  # Like an ad that has vanished
    return ANSWERS[url]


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
    return {"title": found["title"], "titles": found["titles"], "skills": found["skills"]}


def rate(wish, job):
    rules = cvimport.rules(config.check({})["rating"], wish["title"], wish["titles"], wish["skills"], wish["near"])
    stars, reasons = rating.rate(job, rules)
    return {"wish": wish, "job": job, "stars": stars, "reasons": reasons}


def make():
    sources.time = type("NoPause", (), {"sleep": staticmethod(lambda seconds: None)})
    title = "Linux Administrator & mehr"
    words = ["Linux Administrator"]
    wanted = lambda text: bool(rating.find(words, text))  # noqa: E731
    return {
        "cvs": [{"name": n, "text": t, **read_cv(t)} for n, t in CVS.items()],
        "layouts": [{"name": n, "pages": p, "text": layout_text(p)} for n, p in LAYOUTS.items()],
        "html": [{"html": h, "text": sources.plain(h)} for h in HTML],
        "ratings": [rate(*case) for case in RATINGS],
        "search": {"title": title, "wanted": words, "answers": ANSWERS,
                   "agency": list(sources.arbeitsagentur("online", "", wanted, answer, title, pages=1)),
                   "arbeitnow": list(sources.arbeitnow("online", "", wanted, answer))},
    }


FILE = ROOT / "shared" / "phone_cases.json"


def text():
    return json.dumps(make(), ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    FILE.write_text(text(), encoding="utf-8")
    print(FILE)
