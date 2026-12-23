"""Find the job board of a company from the address of its careers page."""
import collections
import html
import ipaddress
import re
import socket
import urllib.parse
import urllib.request

from . import config, sources

MAX_PAGE = 5_000_000
NOT_A_COMPANY = {"www", "api", "app", "apply", "careers", "jobs", "help", "docs", "resources", "support", "blog",
                 "assets", "static", "cdn", "embed", "oneclick-ui", "v1", "j", "robots.txt", "favicon.ico"}


class NotFound(Exception):
    pass


def detect(url):
    """Return {"type", "board"} if the address belongs to a supported provider, otherwise None."""
    try:
        parts = urllib.parse.urlsplit(url.strip())
        host = (parts.hostname or "").lower()
    except ValueError:
        return None
    path = [p for p in urllib.parse.unquote(parts.path).split("/") if p]
    first, sub = path[0] if path else "", host.split(".")[0]
    kind, board = None, None
    if host.endswith("greenhouse.io"):
        if host.startswith("boards-api.") and len(path) > 2:
            first = path[2]
        kind, board = "greenhouse", (urllib.parse.parse_qs(parts.query).get("for") or [first])[0]
    elif host in ("jobs.lever.co", "jobs.eu.lever.co"):
        kind, board = "lever-eu" if ".eu." in host else "lever", first
    elif host == "jobs.ashbyhq.com":
        kind, board = "ashby", first
    elif host in ("careers.smartrecruiters.com", "jobs.smartrecruiters.com"):
        kind, board = "smartrecruiters", path[2] if path[:2] == ["oneclick-ui", "company"] and len(path) > 2 else first
    elif host == "apply.workable.com":
        kind, board = "workable", first
    elif host.endswith(".workable.com"):
        kind, board = "workable", sub
    elif host.endswith(".recruitee.com"):
        kind, board = "recruitee", sub
    elif re.fullmatch(r"[^.]+\.jobs\.personio\.(de|com)", host):
        kind, board = "personio", sub
    elif re.fullmatch(r"[^.]+\.wd\d+\.myworkdayjobs\.com", host):
        if path[:2] == ["wday", "cxs"]:
            path = path[3:]
        elif path and re.fullmatch(r"[a-z]{2}-[A-Z]{2}", path[0]):
            path = path[1:]
        kind, board = "workday", host.removesuffix(".myworkdayjobs.com") + "/" + (path[0] if path else "")
    elif host.endswith(".teamtailor.com"):
        kind, board = "teamtailor", sub
    elif host.endswith(".career.softgarden.de"):
        kind, board = "softgarden", sub
    elif host.endswith(".bamboohr.com"):
        kind, board = "bamboohr", sub
    if not kind or (board or "").lower() in NOT_A_COMPANY or sub == "www":
        return None
    found = {"type": kind, "board": board}
    try:
        config.check_source(found)
    except config.ConfigError:
        return None
    return found


def detect_in_page(page):
    """Return the board that a careers page links to most often, or None."""
    page = html.unescape(page).replace("\\/", "/")
    hits = collections.Counter()
    for url in re.findall(r"(?:https?:)?//[^\s\"'<>\\]+", page):
        found = detect(url if url.startswith("http") else "https:" + url)
        if found:
            hits[found["type"], found["board"]] += 1
    return dict(zip(("type", "board"), hits.most_common(1)[0][0])) if hits else None


def check_public(url):
    """Refuse addresses in the home network, so that the web page cannot be used to look around there."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise NotFound("please enter an address that starts with https://")
    for entry in socket.getaddrinfo(parts.hostname, None):
        if not ipaddress.ip_address(entry[4][0].split("%")[0]).is_global:
            raise NotFound("this address is not on the public internet")


class PublicRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_public(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def read_page(url):
    """Return the final address and the text of one page."""
    check_public(url)
    request = urllib.request.Request(url, headers={"User-Agent": sources.USER_AGENT, "Accept": "text/html"})
    with urllib.request.build_opener(PublicRedirects).open(request, timeout=30) as response:
        return response.url, response.read(MAX_PAGE).decode("utf-8", "replace")


def look_up(url, get=sources.get_data, page=read_page):
    """Find the board for an address and try it out with one request. Raises NotFound with a readable reason."""
    url = url.strip()
    if url and not re.match(r"(?i)[a-z][a-z0-9+.-]*:", url):
        url = "https://" + url
    try:
        found = detect(url)
        if not found:
            final, text = page(url)
            found = detect(final) or detect_in_page(text)
    except (OSError, ValueError) as e:
        raise NotFound(f"the page could not be read ({e})") from None
    if not found:
        raise NotFound("no supported job board found on this page. Open one of the company's ads and use its address.")
    try:
        first = next(iter(sources.ads(found, lambda title: False, get)), None)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise NotFound(f"{found['type']} board '{found['board']}' could not be read ({e})") from None
    return {**found, "name": first["company"] if first else found["board"], "has_ads": first is not None}
