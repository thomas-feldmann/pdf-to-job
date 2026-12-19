"""Read job ads from the public job board APIs of four applicant tracking systems.

Only official, unauthenticated JSON endpoints are used. No HTML scraping, no logins."""
import datetime
import html
import json
import re
import time
import urllib.request

USER_AGENT = "job-scout (personal job search tool)"
PAUSE = 0.5
MAX_BYTES = 60_000_000


def get_json(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("answer is too large")
    return json.loads(data)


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
            "company": name, "title": plain(title) or "Untitled", **more}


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
            place = j.get("location") or {}
            text = ""
            if wanted(j["name"]):  # The full text costs one request per ad, so only read useful ones.
                time.sleep(PAUSE)
                sections = (get(f"{base}/{j['id']}").get("jobAd") or {}).get("sections") or {}
                text = "\n\n".join(plain(s.get("text")) for s in sections.values() if s.get("text"))
            location = ", ".join(x for x in (place.get("city"), (place.get("country") or "").upper()) if x)
            yield job("smartrecruiters", board, name, j["id"], j["name"], location=location,
                      url=f"https://jobs.smartrecruiters.com/{board}/{j['id']}",
                      posted=(j.get("releasedDate") or "")[:10], text=text,
                      remote=int(bool(place.get("remote")) or is_remote(j["name"])))
        offset += len(page["content"])
        if not page["content"] or offset >= page.get("totalFound", 0):
            return
        time.sleep(PAUSE)


READERS = {"greenhouse": greenhouse, "lever": lever, "lever-eu": lever_eu,
           "ashby": ashby, "smartrecruiters": smartrecruiters}


def read(source, wanted=lambda title: True, get=get_json):
    """Return all ads of one configured source as a list. Raises if the board cannot be read."""
    board = source["board"]
    return list(READERS[source["type"]](board, source.get("name") or board, wanted, get))
