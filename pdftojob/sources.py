"""Read job ads from the public job feeds of eight applicant tracking systems and two job sites.

Only feeds that need no login are used, and no HTML pages are scraped. Workday does not
document its feed officially: it is the one that its own career pages use. The same is true for the job search of the German Federal Employment Agency."""
import base64
import datetime
import html
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

USER_AGENT = "pdf-to-job (personal job search tool)"
PAUSE = 0.5
MAX_BYTES = 60_000_000
WORKDAY_MAX = 1000
AGENCY = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc"
AGENCY_KEY = {"X-API-Key": "jobboerse-jobsuche"}  # Not a secret: everybody uses this one.
AGENCY_PAGES, ARBEITNOW_PAGES = 4, 4
PARTIAL = ("arbeitsagentur", "arbeitnow")


def get_data(url, body=None, parse=json.loads, headers=None):
    """Send a GET request, or a POST request if there is a body. Returns the parsed answer."""
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json, text/xml;q=0.9", **(headers or {})}
    if body is not None:
        headers["Content-Type"], body = "application/json", json.dumps(body).encode()
    request = urllib.request.Request(url, body, headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        data = response.read(MAX_BYTES + 1)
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
        yield job("greenhouse", board, name, j["id"], j["title"], location=location,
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
            yield job("smartrecruiters", board, name, j["id"], j["name"], location=location,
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


def arbeitsagentur(board, name, wanted, get, search="", has_text=lambda key: False, pages=AGENCY_PAGES):
    """The newest hits for a job title. board is only a label, the employer comes from the ad."""
    size = 50
    for page in range(1, pages + 1):
        query = urllib.parse.urlencode({"was": search, "size": size, "page": page, "angebotsart": 1})
        hits = get(f"{AGENCY}/v6/jobs?{query}", headers=AGENCY_KEY).get("ergebnisliste") or []
        for j in hits:
            number, title = j["referenznummer"], j.get("stellenangebotsTitel") or j.get("hauptberuf") or ""
            places = [(x.get("adresse") or {}).get("ort") for x in j.get("stellenlokationen") or []]
            text = ""
            if wanted(title) and not has_text(f"arbeitsagentur:{board}:{number}"):
                time.sleep(PAUSE)
                detail = f"{AGENCY}/v4/jobdetails/{base64.b64encode(number.encode()).decode()}"
                try:
                    text = plain(get(detail, headers=AGENCY_KEY).get("stellenangebotsBeschreibung"))
                except OSError:
                    pass  # Some ads vanish between list and detail. The others are still useful.
            url = f"https://www.arbeitsagentur.de/jobsuche/jobdetail/{urllib.parse.quote(number)}"
            yield job("arbeitsagentur", board, j.get("firma") or "Unknown employer", number, title,
                      location="; ".join(dict.fromkeys(filter(None, places))), url=j.get("externeURL") or url,
                      posted=(j.get("datumErsteVeroeffentlichung") or "")[:10], text=text, remote=is_remote(title))
        if len(hits) < size:
            return
        time.sleep(PAUSE)


def arbeitnow(board, name, wanted, get):
    """The newest ads of arbeitnow.com. Only ads with a wanted title are kept, because it covers all professions."""
    for page in range(1, ARBEITNOW_PAGES + 1):
        data = get(f"https://www.arbeitnow.com/api/job-board-api?page={page}")
        for j in data["data"]:
            if wanted(j["title"]):
                location, posted = j.get("location") or "", j.get("created_at")
                yield job("arbeitnow", board, j.get("company_name"), j["slug"], j["title"], location=location,
                          url=j.get("url") or "", text=plain(j.get("description")),
                          posted=datetime.date.fromtimestamp(int(posted)).isoformat() if posted else "",
                          remote=int(bool(j.get("remote")) or is_remote(j["title"], location)))
        if not (data.get("links") or {}).get("next"):
            return
        time.sleep(PAUSE)


READERS = {"greenhouse": greenhouse, "lever": lever, "lever-eu": lever_eu,
           "ashby": ashby, "smartrecruiters": smartrecruiters,
           "personio": personio, "recruitee": recruitee, "workable": workable, "workday": workday,
           "arbeitsagentur": arbeitsagentur, "arbeitnow": arbeitnow}


def ads(source, wanted=lambda title: True, get=get_data, has_text=None):
    """Yield the ads of one source. Requests are sent only as far as ads are taken."""
    extra = {"search": source["search"]} if source.get("search") else {}
    if has_text and source["type"] == "arbeitsagentur":
        extra["has_text"] = has_text
    return READERS[source["type"]](source["board"], source.get("name"), wanted, get, **extra)


def read(source, wanted=lambda title: True, get=get_data, has_text=None):
    """Return all ads of one configured source as a list. Raises if the board cannot be read."""
    return list(ads(source, wanted, get, has_text))
