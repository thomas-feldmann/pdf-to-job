"""Read job ads from the public job feeds of eight applicant tracking systems and thirteen job sites.

Only feeds that need no login are used, and no HTML pages are scraped. The terms of the job sites were read on
19 December 2026, see "Job sites" in the README. Every ad links to its page there and names the site. Workday does not
document its feed officially: it is the one that its own career pages use."""
import datetime
import functools
import gzip
import html
import io
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from . import cvimport
from .config import SEARCHES
from .countries import JOBICY, is_open

USER_AGENT = "pdf-to-job (personal job search tool)"
PAUSE = 0.5
MAX_BYTES = 60_000_000
WORKDAY_MAX = 1000
HIMALAYAS_PAGES = 3
# Job sites for all companies. They show only a part of their ads, so a missing ad may still be open.
SITES = {"himalayas": "Himalayas", "jobicy": "Jobicy", "remoteok": "Remote OK", "workingnomads": "Working Nomads",
         "arbetsformedlingen": "Arbetsförmedlingen", "germantechjobs": "GermanTechJobs", "berlinstartupjobs": "Berlin Startup Jobs",
         "swissdevjobs": "SwissDevJobs", "devitjobs-uk": "DevITjobs UK", "devitjobs-us": "DevITjobs US", "devitjobs-fr": "DevITjobs FR",
         "devitjobs-nl": "DevITjobs NL", "feinaactiva": "Feina Activa", "adzuna": "Adzuna"}
ENGLISH_SITES = ("himalayas", "jobicy")
ONLY_IN = {"arbetsformedlingen": "SE", "germantechjobs": "DE", "berlinstartupjobs": "DE", "swissdevjobs": "CH", "devitjobs-uk": "GB",
           "devitjobs-us": "US", "devitjobs-fr": "FR", "devitjobs-nl": "NL", "feinaactiva": "ES"}
# IT job sites of one family with the same feed: address, place and currency.
TECH_SITES = {"germantechjobs": ("germantechjobs.de", "Germany", "EUR"), "swissdevjobs": ("swissdevjobs.ch", "Switzerland", "CHF"),
              "devitjobs-uk": ("devitjobs.uk", "United Kingdom", "GBP"), "devitjobs-us": ("devitjobs.com", "United States", "USD"),
              "devitjobs-fr": ("devitjobs.fr", "France", "EUR"), "devitjobs-nl": ("devitjobs.nl", "Netherlands", "EUR")}
BERLIN_PAGES = 3
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def get_data(url, body=None, parse=json.loads, headers=None):
    """Send a GET request, or a POST request if there is a body. Returns the parsed answer."""
    # Feina Activa answers 404 unless every type is accepted.
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json, text/xml;q=0.9, */*;q=0.1", "Accept-Encoding": "gzip", **(headers or {})}
    if body is not None:
        headers["Content-Type"], body = "application/json", json.dumps(body).encode()
    request = urllib.request.Request(url, body, headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        stream = gzip.GzipFile(fileobj=io.BufferedReader(response)) if response.headers.get("Content-Encoding") == "gzip" else response
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("answer is too large")
    return parse(data)


def parse_xml(data):
    if b"<!DOCTYPE" in data[:2000]:  # A feed needs none, and entities in it could blow up the memory.
        raise ValueError("no job feed")
    try:
        return ET.fromstring(data)
    except ET.ParseError as e:
        raise ValueError(f"invalid XML: {e}") from None


def plain(value):
    """HTML (also double-escaped, as Greenhouse sends it) to readable plain text."""
    value = html.unescape(str(value or ""))
    value = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", value)
    value = re.sub(r"(?i)<li[^>]*>", "\n- ", value)
    value = re.sub(r"(?i)<(br|/p|/div|/h\d|/ul|/ol)\b[^>]*>", "\n", value)
    value = html.unescape(re.sub(r"<[^>]+>", " ", value)).replace("\xa0", " ")
    value = re.sub(r"[ \t\r\f\v]+", " ", value)
    return re.sub(r" ?\n(?:\s*\n)+", "\n\n", value).strip()


def is_remote(*values):
    return int(bool(re.search(r"(?i)\b(remote|home ?office)\b", " ".join(str(v or "") for v in values))))


def site_of(source):
    """The name of the job site that must be shown with its ads, or an empty text for the job board of a company."""
    return SITES.get(source.split(":")[0], "")


def job(kind, board, name, number, title, **more):
    return {"key": f"{kind}:{board}:{number}", "source": f"{kind}:{board}",
            "company": name or board, "title": plain(title) or "Untitled", **more}


def place(*parts):
    return ", ".join(dict.fromkeys(p.strip() for p in parts if p and p.strip()))


def salary(low, high, currency, yearly):
    """Keep only yearly salaries, because the rating compares them with a yearly minimum."""
    try:
        low, high = (int(float(v)) if v else None for v in (low, high))
    except (TypeError, ValueError):
        low = high = None
    known = yearly and (low or high)
    return {"salary_from": low if known else None, "salary_to": high if known else None,
            "currency": currency if known else None}


def greenhouse(board, name, wanted, get):
    for j in get(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true")["jobs"]:
        location = (j.get("location") or {}).get("name") or ""
        yield job("greenhouse", board, name or j.get("company_name"), j["id"], j["title"], location=location,
                  url=j.get("absolute_url") or "", posted=(j.get("updated_at") or "")[:10],
                  text=plain(j.get("content")), remote=is_remote(j["title"], location))


def lever(board, name, wanted, get, host="api.lever.co", kind="lever"):
    for j in get(f"https://{host}/v0/postings/{board}?mode=json"):
        location = (j.get("categories") or {}).get("location") or ""
        parts = [j.get("descriptionPlain")]
        parts += [f"{x.get('text', '')}\n{plain(x.get('content'))}" for x in j.get("lists") or []]
        parts.append(j.get("additionalPlain"))
        pay = j.get("salaryRange") or {}
        yearly = "year" in (pay.get("interval") or "")
        posted = j.get("createdAt")
        yield job(kind, board, name, j["id"], j["text"], location=location, url=j.get("hostedUrl") or "",
                  posted=datetime.date.fromtimestamp(posted / 1000).isoformat() if posted else "",
                  text="\n\n".join(p.strip() for p in parts if p and p.strip()),
                  remote=int(j.get("workplaceType") == "remote" or is_remote(j["text"], location)),
                  salary_from=pay.get("min") if yearly else None,
                  salary_to=pay.get("max") if yearly else None,
                  currency=pay.get("currency") if yearly else None)


def lever_eu(board, name, wanted, get):
    return lever(board, name, wanted, get, host="api.eu.lever.co", kind="lever-eu")


def ashby(board, name, wanted, get):
    for j in get(f"https://api.ashbyhq.com/posting-api/job-board/{board}")["jobs"]:
        location = j.get("location") or ""
        yield job("ashby", board, name, j["id"], j["title"], location=location, url=j.get("jobUrl") or "",
                  posted=(j.get("publishedAt") or "")[:10],
                  text=(j.get("descriptionPlain") or plain(j.get("descriptionHtml"))).strip(),
                  remote=int(bool(j.get("isRemote")) or is_remote(j["title"], location)))


def smartrecruiters(board, name, wanted, get):
    base, offset = f"https://api.smartrecruiters.com/v1/companies/{board}/postings", 0
    while True:
        page = get(f"{base}?limit=100&offset={offset}")
        for j in page["content"]:
            where = j.get("location") or {}
            text = ""
            if wanted(j["name"]):  # The full text costs one request per ad, so only read useful ones.
                time.sleep(PAUSE)
                sections = (get(f"{base}/{j['id']}").get("jobAd") or {}).get("sections") or {}
                text = "\n\n".join(plain(s.get("text")) for s in sections.values() if s.get("text"))
            location = ", ".join(x for x in (where.get("city"), (where.get("country") or "").upper()) if x)
            yield job("smartrecruiters", board, name or (j.get("company") or {}).get("name"), j["id"], j["name"], location=location,
                      url=f"https://jobs.smartrecruiters.com/{board}/{j['id']}",
                      posted=(j.get("releasedDate") or "")[:10], text=text,
                      remote=int(bool(where.get("remote")) or is_remote(j["name"])))
        offset += len(page["content"])
        if not page["content"] or offset >= page.get("totalFound", 0):
            return
        time.sleep(PAUSE)


def personio(board, name, wanted, get):
    url, text = f"https://{board}.jobs.personio.de/xml", "jobDescriptions/jobDescription"
    ads, english = list(get(url, parse=parse_xml).iter("position")), {}
    if any(p.find(text) is None for p in ads):  # Ads written only in English have no text in the default feed.
        time.sleep(PAUSE)
        english = {p.findtext("id"): p for p in get(url + "?language=en", parse=parse_xml).iter("position")}
    for p in ads:
        if p.find(text) is None:
            p = english.get(p.findtext("id"), p)
        offices = [p.findtext("office")] + [o.text for o in p.iterfind("additionalOffices/office")]
        location = "; ".join(dict.fromkeys(o.strip() for o in offices if o and o.strip()))
        parts = [f"{plain(d.findtext('name'))}\n{plain(d.findtext('value'))}"
                 for d in p.iterfind(text)]
        pay, number, title = p.find("salaryInformation"), p.findtext("id").strip(), p.findtext("name") or ""
        low, high, currency, period = (pay.findtext(k) if pay is not None else None
                                       for k in ("min", "max", "currencyCode", "type"))
        yield job("personio", board, name or p.findtext("subcompany"), number, title, location=location,
                  url=f"https://{board}.jobs.personio.de/job/{number}", posted=(p.findtext("createdAt") or "")[:10],
                  text="\n\n".join(parts), remote=is_remote(title, location),
                  **salary(low, high, currency, "year" in (period or "")))


def recruitee(board, name, wanted, get):
    for j in get(f"https://{board}.recruitee.com/api/offers/")["offers"]:
        places = [place(x.get("city"), x.get("country")) for x in j.get("locations") or []]
        location = "; ".join(dict.fromkeys(filter(None, places))) or j.get("location") or ""
        pay = j.get("salary") or {}
        yield job("recruitee", board, name or j.get("company_name"), j["id"], j["title"], location=location,
                  url=j.get("careers_url") or "", posted=(j.get("published_at") or "")[:10],
                  text="\n\n".join(filter(None, (plain(j.get("description")), plain(j.get("requirements"))))),
                  remote=int(bool(j.get("remote")) or is_remote(j["title"], location)),
                  **salary(pay.get("min"), pay.get("max"), pay.get("currency"), "year" in (pay.get("period") or "")))


def workable(board, name, wanted, get):
    data, ads = get(f"https://apply.workable.com/api/v1/widget/accounts/{board}?details=true"), {}
    for j in data["jobs"]:  # A job in several cities comes several times with the same code.
        ads.setdefault(j["shortcode"], (j, []))[1].append(place(j.get("city"), j.get("country")))
    for code, (j, places) in ads.items():
        location = "; ".join(dict.fromkeys(filter(None, places)))
        yield job("workable", board, name or data.get("name"), code, j["title"], location=location,
                  url=j.get("url") or "", posted=(j.get("published_on") or "")[:10], text=plain(j.get("description")),
                  remote=int(bool(j.get("telecommuting")) or is_remote(j["title"], location)))


def workday(board, name, wanted, get, search=""):
    """board is like company.wd3/Careers, from https://company.wd3.myworkdayjobs.com/Careers."""
    host, site = board.split("/")
    web = f"https://{host}.myworkdayjobs.com"
    base, offset, total = f"{web}/wday/cxs/{host.split('.')[0]}/{site}", 0, None
    while True:
        page = get(f"{base}/jobs", {"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": search})
        total = page["total"] if total is None else total  # Later pages say 0.
        if total > WORKDAY_MAX:
            raise ValueError(f"{total} ads are too many, please set 'search' for this source")
        for j in page["jobPostings"]:
            path = j.get("externalPath")
            if not path:
                continue
            location, text, posted, kind = j.get("locationsText") or "", "", "", j.get("remoteType") or ""
            if wanted(j["title"]):  # Text and all places cost one request per ad.
                time.sleep(PAUSE)
                info = get(base + path)["jobPostingInfo"]
                text, posted = plain(info.get("jobDescription")), info.get("startDate") or ""
                places = [info.get("location"), *(info.get("additionalLocations") or [])]
                location, kind = "; ".join(filter(None, places)) or location, info.get("remoteType") or kind
            tail = path.rsplit("/", 1)[-1]
            yield job("workday", board, name or host.split(".")[0], tail.rsplit("_", 1)[-1], j["title"],
                      location=location, url=f"{web}/{site}{path}", posted=posted, text=text,
                      remote=is_remote(j["title"], location, kind))
        offset += len(page["jobPostings"])
        if not page["jobPostings"] or offset >= total:
            return
        time.sleep(PAUSE)


def site_job(kind, board, name, number, title, location, day, expires="", **more):
    """A remote job from a job site. Returns nothing if the ad is over."""
    if expires and expires[:10] < datetime.date.today().isoformat():
        return
    yield job(kind, board, name or "Unknown employer", number, title, location=f"Remote: {location or 'Worldwide'}", posted=day[:10], **more)


def day_of(seconds):
    return datetime.datetime.fromtimestamp(int(seconds), datetime.timezone.utc).date().isoformat() if seconds else ""


def himalayas(board, name, wanted, get, search="", country="", pages=HIMALAYAS_PAGES):
    """Remote jobs for a title, best hits first. With a country only jobs that can be done from there."""
    for page in range(1, pages + 1):
        query = {"q": search, **({"country": country} if country else {}), "page": page}
        data = get("https://himalayas.app/jobs/api/search?" + urllib.parse.urlencode(query))
        for j in data["jobs"]:
            if wanted(j["title"]):
                places = j.get("locationRestrictions") or []
                yield from site_job(
                    "himalayas", board, plain(j.get("companyName")), j["guid"].split("/companies/")[-1], j["title"],
                    ", ".join(places) if len(places) < 7 else f"{len(places)} countries", day_of(j.get("pubDate")), day_of(j.get("expiryDate")),
                    url=j["applicationLink"], text=plain(j.get("description")), remote=1,
                    **salary(j.get("minSalary"), j.get("maxSalary"), j.get("currency"), j.get("salaryPeriod") == "annual"))
        if not data["jobs"] or page * 20 >= (data.get("totalCount") or 0):
            return
        time.sleep(PAUSE)


def jobicy(board, name, wanted, get, search="", country=""):
    """Remote jobs of the last seven days for a title."""
    query = {"count": 100, "tag": search, **({"geo": JOBICY.get(country, "anywhere")} if country else {})}
    for j in get("https://jobicy.com/api/jobs?" + urllib.parse.urlencode(query)).get("jobs") or []:
        title = plain(j["jobTitle"])
        if wanted(title):
            yield from site_job(
                "jobicy", board, plain(j.get("companyName")), j["id"], title, place(*(j.get("jobGeo") or "").split(",")),
                j.get("pubDate") or "", j.get("expiryDate") or "", url=j["url"], text=plain(j.get("jobDescription")), remote=1,
                **salary(j.get("salaryMin"), j.get("salaryMax"), j.get("salaryCurrency"), j.get("salaryPeriod") == "yearly"))


def remoteok(board, name, wanted, get, country=""):
    """The newest 100 remote jobs. They cannot be filtered by country, so jobs for other countries do not count as remote."""
    for j in get("https://remoteok.com/api"):
        title = plain(j.get("position"))
        if title and wanted(title):  # The first entry contains only the terms.
            location = plain(j.get("location"))
            yield from site_job("remoteok", board, plain(j.get("company")), j["id"], title, location, j.get("date") or "", url=j["url"],
                                text=plain(j.get("description")), remote=int(is_open(location, country)),
                                **salary(j.get("salary_min"), j.get("salary_max"), "USD", True))


def workingnomads(board, name, wanted, get, country=""):
    """The newest remote jobs. They cannot be filtered by country, see remoteok()."""
    for j in get("https://www.workingnomads.com/api/exposed_jobs/"):
        title = plain(j.get("title"))
        if wanted(title):
            location = plain(j.get("location"))
            yield from site_job("workingnomads", board, plain(j.get("company_name")), j["url"].strip("/").rsplit("/", 1)[-1], title, location,
                                j.get("pub_date") or "", url=j["url"], text=plain(j.get("description")), remote=int(is_open(location, country)))


def arbetsformedlingen(board, name, wanted, get, search=""):
    """Jobs in Sweden, from the open data of the Swedish Public Employment Service."""
    for j in get("https://jobsearch.api.jobtechdev.se/search?" + urllib.parse.urlencode({"q": search, "limit": 100}))["hits"]:
        title, address = plain(j.get("headline")), j.get("workplace_address") or {}
        if wanted(title):
            yield job("arbetsformedlingen", board, (j.get("employer") or {}).get("name") or "Unknown employer", j["id"], title,
                      location=place(address.get("municipality"), address.get("country") or "Sverige"), url=j["webpage_url"],
                      posted=(j.get("publication_date") or "")[:10], text=plain((j.get("description") or {}).get("text")), remote=is_remote(title))


def feed_day(text):
    """The day of "Sat, 19 Dec 2026 18:44:27 GMT"."""
    found = re.search(r"(\d{1,2}) ([A-Z][a-z]{2}) (\d{4})", text or "")
    return f"{found[3]}-{MONTHS.index(found[2]) + 1:02}-{int(found[1]):02}" if found and found[2] in MONTHS else ""


def tech_jobs(kind, board, name, wanted, get):
    """IT jobs in one country, from the RSS feed of the site. The feed does not name the place."""
    host, country, currency = TECH_SITES[kind]
    for item in get(f"https://{host}/rss", parse=parse_xml).iter("item"):
        # Like "Linux Engineer (m/w/d) @ Example GmbH [50.000 - 80.000 €]"
        found = re.fullmatch(r"(?s)\s*(.+?)\s+@ (.+) \[([^\[\]]*)\]\s*", item.findtext("title") or "")
        if found and wanted(plain(found[1])):
            low, _, high = re.sub(r"[.,]\d\d?(?!\d)|[^\d-]", "", found[3]).partition("-")
            link = item.findtext("link").strip()
            yield job(kind, board, plain(found[2]), link.split("?")[0].rsplit("/", 1)[-1], found[1], location=country, url=link,
                      posted=feed_day(item.findtext("pubDate")), text=plain(item.findtext("description")), remote=is_remote(found[1]),
                      **salary(low, high, currency, True))


def feinaactiva(board, name, wanted, get):
    """All kinds of jobs in Catalonia, from the open data of its public employment service."""
    for ad in get("https://feinaactiva.gencat.cat/api/offers/offers-xml", parse=parse_xml).iter("ad"):
        field = {part.tag: (part.text or "").strip() for part in ad}
        title = plain(field["title"])
        if wanted(title):
            text = "\n\n".join(filter(None, (plain(field.get(key)) for key in ("content", "experience", "requirements", "studies", "contract", "workingHours"))))
            yield job("feinaactiva", board, plain(field.get("company")) or "Unknown employer", field["id"], title, url=field["url"], text=text,
                      location=place(field.get("city", "").title(), "Catalonia, Spain"), posted="-".join(reversed(field.get("date", "").split("/"))), remote=is_remote(title))


def berlinstartupjobs(board, name, wanted, get):
    """The newest jobs at start-ups in Berlin, from the RSS feed of the site. It contains only the first sentences."""
    for page in range(1, BERLIN_PAGES + 1):
        if page > 1:
            time.sleep(PAUSE)
        for item in get("https://berlinstartupjobs.com/feed/" + (f"?paged={page}" if page > 1 else ""), parse=parse_xml).iter("item"):
            title, _, company = plain(item.findtext("title")).rpartition(" // ")
            link = item.findtext("link").strip()
            if title and wanted(title):
                yield job("berlinstartupjobs", board, company, link.strip("/").rsplit("/", 1)[-1], title, location="Berlin", url=link,
                          posted=feed_day(item.findtext("pubDate")), text=plain(item.findtext("description")), remote=is_remote(title))



ADZUNA_COUNTRY = {"DE": "de", "AT": "at", "CH": "ch", "GB": "gb", "US": "us", "FR": "fr", "NL": "nl", "ES": "es", "IT": "it",
                  "PL": "pl", "BE": "be", "CA": "ca", "AU": "au", "BR": "br", "IN": "in", "MX": "mx", "NZ": "nz", "SG": "sg", "ZA": "za"}
ADZUNA_CURRENCY = {"de": "EUR", "at": "EUR", "fr": "EUR", "nl": "EUR", "es": "EUR", "it": "EUR", "be": "EUR",
                   "ch": "CHF", "gb": "GBP", "us": "USD", "pl": "PLN", "ca": "CAD", "au": "AUD"}
ADZUNA_PAGES = 1  # Free tier returns 503 for rapid paging; one page of 50 is plenty


def adzuna(board, name, wanted, get, search="", country=""):
    """Broad job search on Adzuna, all industries, by title and country. Needs ADZUNA_APP_ID and ADZUNA_APP_KEY."""
    app_id, app_key = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
    if not app_id or not app_key:
        raise ValueError("Adzuna needs ADZUNA_APP_ID and ADZUNA_APP_KEY in the environment")
    cc = ADZUNA_COUNTRY.get((country or "DE").upper(), "de")
    for page in range(1, ADZUNA_PAGES + 1):
        query = {"app_id": app_id, "app_key": app_key, "results_per_page": 50, "what": search, "content-type": "application/json"}
        data = get(f"https://api.adzuna.com/v1/api/jobs/{cc}/search/{page}?" + urllib.parse.urlencode(query))
        results = data.get("results") or []
        for j in results:
            title = plain(j.get("title"))
            if not title or not wanted(title):
                continue
            where = plain((j.get("location") or {}).get("display_name"))
            yield job("adzuna", board, plain((j.get("company") or {}).get("display_name")), j.get("id"), title,
                      location=where, url=j.get("redirect_url"), posted=(j.get("created") or "")[:10],
                      text=plain(j.get("description")), remote=is_remote(title, where),
                      **salary(j.get("salary_min"), j.get("salary_max"), ADZUNA_CURRENCY.get(cc, "EUR"), True))
        if len(results) < 50 or page * 50 >= (data.get("count") or 0):
            return
        time.sleep(PAUSE)


def softgarden(board, name, wanted, get):
    """Public schema.org job feed of a softgarden career site: https://<board>.career.softgarden.de. No login."""
    data = get(f"https://{board}.career.softgarden.de/jobs.feed.json")
    for el in data.get("dataFeedElement") or []:
        j = el.get("item") or {}
        title = plain(j.get("title"))
        if not title or not wanted(title):
            continue
        org = (j.get("hiringOrganization") or {}).get("name")
        loc = j.get("jobLocation") or {}
        if isinstance(loc, list):
            loc = loc[0] if loc else {}
        a = loc.get("address") or {}
        where = place(a.get("addressLocality"), a.get("addressRegion"), a.get("addressCountry"))
        ident = j.get("identifier") or {}
        number = ident.get("value") if isinstance(ident, dict) else ident
        url = j.get("url") or j.get("@id")
        if not number:
            number = (url or "").split("/jobs/")[-1].split("/")[0]
        yield job("softgarden", board, name or org, number, title, location=where, url=url,
                  posted=(j.get("datePosted") or "")[:10], text=plain(j.get("description")), remote=is_remote(title, where))


def teamtailor(board, name, wanted, get):
    """Public JSON Feed of a Teamtailor career site: https://<board>.teamtailor.com. No API token."""
    data = get(f"https://{board}.teamtailor.com/jobs.json")
    company = plain(data.get("title"))
    for j in data.get("items") or []:
        title = plain(j.get("title"))
        if not title or not wanted(title):
            continue
        jp = j.get("_jobposting") or {}
        org = (jp.get("hiringOrganization") or {}).get("name") or company
        locs = jp.get("jobLocation") or []
        if isinstance(locs, dict):
            locs = [locs]
        a = (locs[0] or {}).get("address") if locs else {}
        where = place((a or {}).get("addressLocality"), (a or {}).get("addressRegion"), (a or {}).get("addressCountry"))
        yield job("teamtailor", board, name or org, j.get("id"), title, location=where, url=j.get("url"),
                  posted=(j.get("date_published") or jp.get("datePosted") or "")[:10],
                  text=plain(jp.get("description") or j.get("content_html")), remote=is_remote(title, where))


def bamboohr(board, name, wanted, get):
    """Public careers feed of a BambooHR tenant: https://<board>.bamboohr.com/careers/list. No login."""
    data = get(f"https://{board}.bamboohr.com/careers/list")
    for j in data.get("result") or []:
        title = plain(j.get("jobOpeningName"))
        if not title or not wanted(title):
            continue
        loc = j.get("location") or {}
        where = place(loc.get("city"), loc.get("state"), loc.get("addressCountry") or loc.get("country"))
        if not where and (j.get("isRemote") or loc.get("isRemote")):
            where = "Remote"
        text = ""
        try:
            detail = get(f"https://{board}.bamboohr.com/careers/{j['id']}/detail").get("result") or {}
            text = plain((detail.get("jobOpening") or {}).get("description") or detail.get("description"))
        except Exception:
            pass
        yield job("bamboohr", board, name, j["id"], title,
                  location=where, url=f"https://{board}.bamboohr.com/careers/{j['id']}",
                  posted=(j.get("datePosted") or "")[:10], text=text, remote=is_remote(title, where, j.get("isRemote")))


def site_available(kind):
    """A site that needs credentials is offered only when they are set, so the phone apps (which have none) skip it."""
    if kind == "adzuna":
        return bool(os.environ.get("ADZUNA_APP_ID") and os.environ.get("ADZUNA_APP_KEY"))
    return True


def site_searches(title, country=""):
    """The entries of the configuration that look for a job title on all job sites."""
    label = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "search"
    english = cvimport.english_title(title)  # Himalayas and Jobicy list ads in English.
    return [{"type": kind, "board": label if kind in SEARCHES else "newest", "name": name,
             **({"search": english if english and kind in ENGLISH_SITES else title} if kind in SEARCHES else {}), **({"country": country} if country and kind not in ONLY_IN else {})}
            for kind, name in SITES.items() if (not country or ONLY_IN.get(kind, country) == country) and site_available(kind)]


READERS = {"adzuna": adzuna, "softgarden": softgarden, "teamtailor": teamtailor, "bamboohr": bamboohr,
           "greenhouse": greenhouse, "lever": lever, "lever-eu": lever_eu,
           "ashby": ashby, "smartrecruiters": smartrecruiters,
           "personio": personio, "recruitee": recruitee, "workable": workable, "workday": workday,
           "himalayas": himalayas, "jobicy": jobicy, "remoteok": remoteok, "workingnomads": workingnomads,
           "arbetsformedlingen": arbetsformedlingen, "berlinstartupjobs": berlinstartupjobs, "feinaactiva": feinaactiva,
           **{kind: functools.partial(tech_jobs, kind) for kind in TECH_SITES}}


def ads(source, wanted=lambda title: True, get=get_data):
    """Yield the ads of one source. Requests are sent only as far as ads are taken."""
    extra = {key: source[key] for key in ("search", "country") if source.get(key)}
    return READERS[source["type"]](source["board"], source.get("name"), wanted, get, **extra)


def read(source, wanted=lambda title: True, get=get_data):
    """Return all ads of one configured source as a list. Raises if the board cannot be read."""
    return list(ads(source, wanted, get))
