"""A public test page for your own CV. It has no database. The only file it can write is the daily count (--counts).

The server reads a PDF in its memory, sends the result back and forgets it. Everything else lives in the memory of the
browser tab and is gone as soon as the tab is closed."""
import datetime
import functools
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer

from . import config, cv, cvimport, rating, sources, web

PAGES = {"/": ("online.html", "text/html"), "/online.js": ("online.js", "text/javascript"),
         "/online.css": ("online.css", "text/css"), "/icon.svg": web.FILES["/icon.svg"],
         **{"/app" + path: file for path, file in web.FILES.items()}}
CACHE_TIME = 3600
EMPTY_JOB = {"text": "", "posted": "", "remote": 0, "salary_from": None, "salary_to": None, "currency": None}
WAIT = 25  # Seconds to wait for a free place
MAX_WAITING = 60_000_000  # Bytes of all uploads together that are in the memory
SLOWEST = 100_000  # Bytes per second. Slower uploads are cut off after a while.
RATING_TIME = 20  # Seconds for rating the ads of one search
MAX_NAMES = 400  # Skills with all their spellings that are compared with every ad
CHILD, CHILD_TIME = [sys.executable, "-m", "pdftojob.alone"], 25
BUSY = "Many people are trying this right now. Please try again in a minute"


class Cache:
    """Remembers feeds that are the same for everybody for an hour. Searches are never kept, because the job title comes from a CV."""

    def __init__(self):
        self.lock, self.found = threading.Lock(), {}

    def get(self, url, **more):
        if any(word in url for word in ("q=", "tag=", "what=")):  # Adzuna searches are per-CV, like q=/tag=, so never cached
            return sources.get_data(url, **more)
        with self.lock:  # Also while reading, so that a large feed is read only once.
            hit = self.found.get(url)
            if not hit or time.monotonic() - hit[0] > CACHE_TIME:
                hit = self.found[url] = (time.monotonic(), sources.get_data(url, **more))
            return hit[1]


class Counts:
    """Three numbers per day: CVs read, CVs that could not be read, searches. Nothing about the visitor or the CV."""

    def __init__(self, path):
        self.lock, self.path = threading.Lock(), path

    def add(self, what):
        if not self.path:
            return
        try:
            with self.lock:
                days = {}
                if os.path.exists(self.path):
                    with open(self.path, encoding="utf-8") as file:
                        days = json.load(file)
                day = days.setdefault(datetime.datetime.now(datetime.timezone.utc).date().isoformat(), {"read": 0, "failed": 0, "searches": 0})
                day[what] += 1
                with open(self.path + ".new", "w", encoding="utf-8") as file:
                    json.dump(days, file)
                os.replace(self.path + ".new", self.path)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:  # The page must work without the count.
            print(f"count: {type(e).__name__}", file=sys.stderr)


class Memory:
    """Counts the bytes of all uploads that are being received or worked on."""

    def __init__(self, limit):
        self.lock, self.free = threading.Lock(), limit

    def take(self, size):
        with self.lock:
            if size > self.free:
                raise Busy
            self.free -= size

    def give(self, size):
        with self.lock:
            self.free += size


class Busy(Exception):
    pass


class OnlineHandler(web.Handler):
    cache = Cache()
    reading, searching = threading.BoundedSemaphore(2), threading.BoundedSemaphore(3)
    uploads, memory = threading.BoundedSemaphore(24), Memory(MAX_WAITING)
    held = 0
    reader = None
    links = {}
    counts = Counts(None)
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
        # Receiving has its own places, so that slow uploads do not keep others from reading and searching.
        if not self.uploads.acquire(blocking=False):
            self.close_connection = True
            return self.answer(503, {"error": BUSY})
        try:
            data = self.body()
            if not places.acquire(timeout=WAIT):
                raise Busy
            try:
                self.work(places, data)
            finally:
                places.release()
        except Busy:
            self.close_connection = True
            self.answer(503, {"error": BUSY})
        finally:
            self.memory.give(self.held)
            self.held = 0
            self.uploads.release()

    def receive(self, length):
        end = time.monotonic() + 15 + length / SLOWEST
        found = bytearray()
        while len(found) < length:
            part = self.rfile.read1(min(65536, length - len(found)))
            if not part:
                raise ConnectionResetError  # The visitor has gone.
            if time.monotonic() > end:
                self.close_connection = True
                raise web.BadRequest("the upload was too slow")
            self.memory.take(len(part))
            self.held += len(part)
            found += part
        return bytes(found)

    def work(self, places, data):
        count = (lambda what: None) if self.headers.get("X-Test") else self.counts.add  # The page sends it when opened with ?test.
        if places is self.searching:
            result = self.search(data)
            count("searches")
        else:
            try:
                result = self.read(data)
            except Exception:
                count("failed")
                raise
            count("read")
        self.answer(200, result)

    def read(self, data):
        if not self.reader:
            return self.read_alone(data)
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

    def read_alone(self, data):
        """Read the CV in a process of its own, which can be stopped when a prepared file takes too much time or memory."""
        try:
            done = subprocess.run(CHILD, input=web.json.dumps(data).encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=CHILD_TIME)
        except subprocess.TimeoutExpired:
            raise web.BadRequest("reading this CV took too long") from None
        if done.returncode < 0:  # Stopped by the limit for computing time or memory
            raise web.BadRequest("reading this CV took too long")
        if done.returncode:
            raise RuntimeError
        found = web.json.loads(done.stdout)
        if "error" in found:
            raise web.BadRequest(found["error"])
        return found["draft"]

    def get_cv(self, query):
        return {"cv": cv.EMPTY}

    def load_config(self):
        return config.check({})


    def search(self, data):
        title, country = web.check_wishes(data), web.check_country(data)
        rules = cvimport.rules(config.check({})["rating"], title, data["titles"][:30], data["skills"], data["near"][:30])
        rules["text"] = short(rules["text"])
        words = [w for rule in rules["title"] for w in rule["words"]]
        read = functools.partial(self.read_site, lambda text: bool(rating.find(words, text)))
        jobs, errors, spent = [], [], 0
        with ThreadPoolExecutor(4) as pool:
            for found, error in pool.map(read, sources.site_searches(title, country)):
                errors += error
                start = time.monotonic()
                for job in found:
                    if spent + time.monotonic() - start > RATING_TIME:
                        errors.append("There were too many words to compare. Some ads are missing")
                        break
                    job = {**EMPTY_JOB, **job, "site": sources.site_of(job["source"])}
                    stars, reasons = rating.rate(job, rules)
                    if stars:
                        jobs.append({**job, "shown_stars": stars, "reasons": "\n".join(reasons)})
                spent += time.monotonic() - start
        jobs.sort(key=lambda j: j["posted"], reverse=True)
        jobs.sort(key=lambda j: j["shown_stars"], reverse=True)
        return {"jobs": jobs, "errors": errors, "words": list(dict.fromkeys(words + [w for r in rules["text"] for w in r["words"]]))}

    def read_site(self, wanted, source):
        try:
            return sources.read(source, wanted, self.cache.get), []
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            return [], [f"{source['name']} did not answer ({type(e).__name__})"]


def short(rules):
    """At most ten spellings per skill and MAX_NAMES together."""
    found, left = [], MAX_NAMES
    for rule in rules:
        words = rule["words"][:min(10, left)]
        if words:
            found.append({**rule, "words": words})
            left -= len(words)
    return found


def make_server(host="127.0.0.1", port=8080, names=(), reader=None, links=None, counts=None):
    bound = {"reader": reader, "links": links or {}, "counts": Counts(counts), "names": frozenset({"localhost", *(n.lower() for n in names)})}
    return ThreadingHTTPServer((host, port), type("BoundOnlineHandler", (OnlineHandler,), bound))


def serve(*args, **more):
    server = make_server(*args, **more)
    print(f"The test page is running on port {server.server_port}. It does not store CVs (stop with Ctrl+C)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
