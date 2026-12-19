"""A public test page for your own CV. It has no database and writes no files.

The server reads a PDF in its memory, sends the result back and forgets it. Everything else lives in the memory of the
browser tab and is gone as soon as the tab is closed."""
import itertools
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from . import config, cv, cvimport, rating, sources, web

PAGES = {"/": ("online.html", "text/html"), "/online.js": ("online.js", "text/javascript"),
         "/online.css": ("online.css", "text/css"), "/icon.svg": web.FILES["/icon.svg"],
         **{"/app" + path: file for path, file in web.FILES.items()}}
MAX_DETAILS = 20  # Full texts per search, to be gentle with the Federal Employment Agency
WAIT = 25  # Seconds to wait for a free place
CACHE_TIME, CACHE_SIZE = 3600, 400
EMPTY_JOB = {"text": "", "posted": "", "remote": 0, "salary_from": None, "salary_to": None, "currency": None}
BUSY = "Many people are trying this right now. Please try again in a minute"


class Cache:
    """Remembers public ads for an hour. Searches are never kept, because the job title comes from a CV."""

    def __init__(self):
        self.lock, self.found = threading.Lock(), {}

    def get(self, url, **more):
        if "was=" in url:
            return sources.get_data(url, **more)
        with self.lock:
            hit = self.found.get(url)
        if hit and time.monotonic() - hit[0] < CACHE_TIME:
            return hit[1]
        data = sources.get_data(url, **more)
        with self.lock:
            while len(self.found) >= CACHE_SIZE:
                self.found.pop(next(iter(self.found)))
            self.found[url] = (time.monotonic(), data)
        return data


class OnlineHandler(web.Handler):
    cache = Cache()
    reading, searching = threading.BoundedSemaphore(2), threading.BoundedSemaphore(3)
    reader = None
    links = {}
    frames = "'self'"
    timeout = 30

    def report(self, error):
        print(f"{self.command}: {type(error).__name__}", file=sys.stderr)  # No text: it could quote a CV.

    def get(self):
        path = self.path.split("?")[0]
        if path in PAGES:
            name, kind = PAGES[path]
            return self.answer(200, (web.STATIC / name).read_bytes(), kind)
        if path == "/api/start":
            return self.answer(200, {"cv": cv.EMPTY, "links": self.links})
        self.answer(404, {"error": "not found"})

    def post(self):
        places = {"/api/cv/read": self.reading, "/api/search": self.searching}.get(self.path)
        if not places:
            self.close_connection = True
            return self.answer(404, {"error": "not found"})
        # Wait before the body is read, so that many uploads cannot fill the memory.
        if not places.acquire(timeout=WAIT):
            self.close_connection = True
            return self.answer(503, {"error": BUSY})
        try:
            data = self.body()
            self.answer(200, self.search(data) if places is self.searching else self.read(data))
        finally:
            places.release()

    def read(self, data):
        if not self.reader:
            draft = self.read_cv(data)
            return {**draft, "near": []}
        # A second, isolated process reads the file, because PDF files from strangers can be malicious.
        request = urllib.request.Request(self.reader + "/api/cv/read", web.json.dumps(data).encode(),
                                         {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                return web.json.load(answer)
        except urllib.error.HTTPError as e:
            if e.code != 400:
                raise
            raise web.BadRequest(web.json.load(e)["error"]) from None

    def get_cv(self, query):
        return {"cv": cv.EMPTY}

    def load_config(self):
        return config.check({})

    def search(self, data):
        title = web.check_wishes(data)
        rules = cvimport.rules(config.check({})["rating"], title, data["titles"], data["skills"], data["near"])
        words = [w for rule in rules["title"] for w in rule["words"]]
        wanted, count = (lambda text: bool(rating.find(words, text))), itertools.count()
        searches = {
            "Federal Employment Agency": lambda: sources.arbeitsagentur(
                "online", "", wanted, self.cache.get, title, lambda key: next(count) >= MAX_DETAILS, pages=1),
            "Arbeitnow": lambda: sources.arbeitnow("online", "", wanted, self.cache.get)}
        jobs, errors = [], []
        for name, start in searches.items():
            try:
                for job in start():
                    job = {**EMPTY_JOB, **job}
                    stars, reasons = rating.rate(job, rules)
                    if stars:
                        jobs.append({**job, "shown_stars": stars, "reasons": "\n".join(reasons)})
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
                errors.append(f"{name} did not answer ({type(e).__name__})")
        jobs.sort(key=lambda j: j["posted"], reverse=True)
        jobs.sort(key=lambda j: j["shown_stars"], reverse=True)
        return {"jobs": jobs, "errors": errors, "words": list(dict.fromkeys(words + [w for r in rules["text"] for w in r["words"]]))}


def make_server(host="127.0.0.1", port=8080, names=(), reader=None, links=None):
    bound = {"reader": reader, "links": links or {}, "names": frozenset({"localhost", *(n.lower() for n in names)})}
    return ThreadingHTTPServer((host, port), type("BoundOnlineHandler", (OnlineHandler,), bound))


def serve(*args, **more):
    server = make_server(*args, **more)
    print(f"The test page is running on port {server.server_port}. It stores nothing (stop with Ctrl+C)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
