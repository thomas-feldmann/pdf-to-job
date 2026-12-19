"""Writes tests/shared/board_cases.json: what the phone apps must find on the job boards of companies.

Both apps read these boards themselves when they work without a server. Run this file after a change of the readers:
python3 tests/make_board_cases.py"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from pdftojob import boards, sources  # noqa: E402

FILE = ROOT / "shared" / "board_cases.json"
TITLE, WORDS = "Linux Administrator", ["Linux Administrator"]
ADDRESSES = [
    "https://job-boards.greenhouse.io/acme/jobs/123", "https://boards.greenhouse.io/embed/job_board/js?for=acme&b=1", "https://boards-api.greenhouse.io/v1/boards/acme/jobs",
    "https://jobs.lever.co/acme/1-2?lever-source=x", "https://jobs.eu.lever.co/acme", "https://jobs.ashbyhq.com/Acme#top", "https://jobs.ashbyhq.com/Acme%20Games",
    "https://careers.smartrecruiters.com/Acme1/x", "https://jobs.smartrecruiters.com/oneclick-ui/company/Acme1/publication/1",
    "https://acme.jobs.personio.com/job/5?language=de", "https://ACME.jobs.personio.de", "https://acme.recruitee.com/o/admin",
    "https://apply.workable.com/acme/j/ABC", "https://acme.workable.com/", "https://acme.wd3.myworkdayjobs.com/de-DE/Jobs/job/Bonn/A_1",
    "https://acme.wd3.myworkdayjobs.com/wday/cxs/acme/Jobs/jobs", "https://acme.wd3.myworkdayjobs.com/", "  https://jobs.lever.co:443/acme  ",
    "https://example.com/jobs", "https://apply.workable.com/j/ABC", "https://www.recruitee.com/", "https://boards.greenhouse.io.example.com/acme",
    "nonsense", "https://jobs.lever.co/", "https://jobs.lever.co/..", "https://jobs.lever.co/a%2Fb"]
PAGES = [
    '<script>{"u":"https:\\/\\/jobs.lever.co\\/acme\\/1"}</script><a href="https://jobs.lever.co/acme">Jobs</a>',
    '<a href="//acme.recruitee.com/o/1">1</a><a href="https://jobs.ashbyhq.com/Quartz">2</a><a href="https://jobs.ashbyhq.com/Quartz/5">3</a>',
    '<iframe src="https://boards.greenhouse.io/embed/job_board?for=acme&amp;b=https%3A%2F%2Fexample.com"></iframe>',
    '<a href="https://www.workable.com/">Made with</a><p>No jobs</p>', ""]
NIGHT = "Linux Administrator (m/w/d) Night"


def personio(*ads):
    return "<?xml version='1.0' encoding='UTF-8'?><workzag-jobs>" + "".join(ads) + "</workzag-jobs>"


def position(number, name, *texts, more=""):
    texts = "".join(f"<jobDescription><name>{n}</name><value><![CDATA[{t}]]></value></jobDescription>" for n, t in texts)
    return (f"<position><id>{number}</id><subcompany>Paper &amp; Boat GmbH</subcompany><office>Köln</office>{more}<name>{name}</name>"
            f"<jobDescriptions>{texts}</jobDescriptions><createdAt>2026-12-01T08:00:00+00:00</createdAt></position>")


SMART = "https://api.smartrecruiters.com/v1/companies/Acme1/postings"
DAY = "https://acme.wd3.myworkdayjobs.com/wday/cxs/acme/Jobs"
ANSWERS = {
    "https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true": {"jobs": [
        {"id": 4567890123, "title": NIGHT, "location": {"name": "Köln (Remote)"}, "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/4567890123",
         "updated_at": "2026-12-18T10:00:00-05:00", "content": "&lt;p&gt;Debian &amp;amp; Docker&lt;/p&gt;"},
        {"id": 2, "title": "Linux Administrator", "location": None, "absolute_url": None, "updated_at": None, "content": None},
        {"id": 3, "title": "Cook"}]},
    "https://api.lever.co/v0/postings/acme?mode=json": [
        {"id": "a-1", "text": "Linux Administrator", "categories": {"location": "Ghent"}, "hostedUrl": "https://jobs.lever.co/acme/a-1", "createdAt": 1797681600000,
         "descriptionPlain": " Night shift \n", "lists": [{"text": "You", "content": "<li>Docker</li><li>Bash</li>"}], "additionalPlain": "", "workplaceType": "remote"},
        {"id": "a-2", "text": "Cook"}],
    "https://api.eu.lever.co/v0/postings/acme?mode=json": [{"id": "e-1", "text": "Linux Administrator", "categories": None, "hostedUrl": None, "createdAt": None}],
    "https://api.ashbyhq.com/posting-api/job-board/Acme": {"jobs": [
        {"id": "b-1", "title": "Linux Administrator", "location": "Helsinki", "jobUrl": "https://jobs.ashbyhq.com/Acme/b-1", "publishedAt": "2026-12-10T00:00:00.000+00:00",
         "isRemote": True, "descriptionPlain": "Docker\n"},
        {"id": "b-2", "title": "Linux Administrator", "location": None, "isRemote": None, "descriptionHtml": "<p>Only HTML</p>"}]},
    f"{SMART}?limit=100&offset=0": {"totalFound": 3, "content": [
        {"id": "71", "name": "Linux Administrator", "location": {"city": "Warsaw", "country": "pl", "remote": True}, "releasedDate": "2026-12-09T10:00:00.000Z"},
        {"id": "72", "name": "Cook", "location": {"city": "Warsaw", "country": "pl"}}]},
    f"{SMART}?limit=100&offset=2": {"totalFound": 3, "content": [{"id": "73", "name": NIGHT, "location": None, "releasedDate": None}]},
    f"{SMART}/71": {"jobAd": {"sections": {"jobDescription": {"title": "Job", "text": "<p>Docker</p>"}, "qualifications": {"text": "<p>Bash</p>"}, "videos": {"urls": []}}}},
    f"{SMART}/73": {"jobAd": None},
    "https://acme.jobs.personio.de/xml": personio(
        position(11, "Linux Administrator &amp; Support", ("Aufgaben", "<ul><li>Docker</li></ul>"), ("Profil", "Bash"),
                 more="<additionalOffices><office>Bonn</office><office>Köln</office></additionalOffices>"),
        position(12, "Linux Administrator"), position(13, "Cook", ("Aufgaben", "x"))),
    "https://acme.jobs.personio.de/xml?language=en": personio(position(12, "Linux Administrator (Home Office)", ("Tasks", "Night shift"))),
    "https://acme.recruitee.com/api/offers/": {"offers": [
        {"id": 21, "title": "Linux Administrator", "company_name": "Acme Games", "locations": [{"city": "Warsaw", "country": "Poland"}, {"city": "Warsaw", "country": "Poland"}, {"city": None, "country": "Spain"}],
         "careers_url": "https://acme.recruitee.com/o/linux", "published_at": "2026-12-08 10:00:00 UTC", "description": "<p>Docker</p>", "requirements": "<p>Bash</p>", "remote": False},
        {"id": 22, "title": "Linux Administrator", "company_name": "Acme Games", "locations": [], "location": "Remote job", "description": None, "requirements": None}]},
    "https://apply.workable.com/api/v1/widget/accounts/acme?details=true": {"name": "Acme Ltd", "jobs": [
        {"shortcode": "W1", "title": "Linux Administrator", "city": "Oxford", "country": "United Kingdom", "url": "https://apply.workable.com/j/W1", "published_on": "2026-12-07",
         "description": "<p>Docker</p>", "telecommuting": False},
        {"shortcode": "W1", "title": "Linux Administrator", "city": "Leeds", "country": "United Kingdom"},
        {"shortcode": "W2", "title": "Linux Administrator", "city": "", "country": "", "url": None, "telecommuting": True}]},
    f"{DAY}/jobs 0": {"total": 22, "jobPostings": [
        {"title": "Linux Administrator", "externalPath": "/job/Bonn/Linux-Administrator_R-1", "locationsText": "2 Locations"}, {"title": "Without a page"},
        {"title": "Cook", "externalPath": "/job/Bonn/Cook_R-2", "locationsText": "Bonn"}]},
    f"{DAY}/jobs 3": {"total": 0, "jobPostings": [{"title": "Linux Administrator", "externalPath": "/job/Linux_R-3", "locationsText": "Ulm", "remoteType": "Remote"}]},
    f"{DAY}/jobs 4": {"total": 0, "jobPostings": []},
    f"{DAY}/job/Bonn/Linux-Administrator_R-1": {"jobPostingInfo": {"jobDescription": "<p>Docker</p>", "startDate": "2026-12-06", "location": "Bonn", "additionalLocations": ["Ulm"]}},
    f"{DAY}/job/Linux_R-3": {"jobPostingInfo": {"jobDescription": None}},
}
BOARDS = [("greenhouse", "acme"), ("lever", "acme"), ("lever-eu", "acme"), ("ashby", "Acme"), ("smartrecruiters", "Acme1"), ("personio", "acme"),
          ("recruitee", "acme"), ("workable", "acme"), ("workday", "acme.wd3/Jobs")]


def answer(url, body=None, parse=None):
    if body:  # Only Workday is asked with a body.
        assert body == {"appliedFacets": {}, "limit": 20, "offset": body["offset"], "searchText": TITLE}, body
        url += f" {body['offset']}"
    if url not in ANSWERS:
        raise OSError("404 " + url)
    return parse(ANSWERS[url].encode()) if parse else ANSWERS[url]


def make():
    wanted = lambda title: bool(re.search("|".join(WORDS), title, re.I))  # noqa: E731
    found, pause = [], sources.time
    sources.time = type("NoPause", (), {"sleep": staticmethod(lambda seconds: None)})
    try:
        for kind, board in BOARDS:
            source = {"type": kind, "board": board, **({"search": TITLE} if kind == "workday" else {})}
            ads = list(sources.read(source, wanted, answer))
            name = next(iter(sources.ads(source, lambda title: False, answer)))["company"]
            found.append({"type": kind, "board": board, "name": name, "ads": [
                {k: ad[k] for k in ("key", "title", "company", "location", "url", "posted", "text", "remote")} for ad in ads if wanted(ad["title"])]})
    finally:
        sources.time = pause
    return {"addresses": [{"address": a, "found": boards.detect(a)} for a in ADDRESSES],
            "pages": [{"page": p, "found": boards.detect_in_page(p)} for p in PAGES],
            "title": TITLE, "wanted": WORDS, "answers": ANSWERS, "boards": found}


def text():
    return json.dumps(make(), ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    FILE.write_text(text(), encoding="utf-8")
    print(FILE)
