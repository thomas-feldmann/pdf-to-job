"""A public test page for your own CV. It has no database, writes no files and asks no job sites.

The server reads a PDF in its memory, sends the result back and forgets it. Everything else lives in the memory of the
browser tab and is gone as soon as the tab is closed."""
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from . import config, cv, web

PAGES = {"/": ("online.html", "text/html"), "/online.js": ("online.js", "text/javascript"),
         "/online.css": ("online.css", "text/css"), "/icon.svg": web.FILES["/icon.svg"],
         **{"/app" + path: file for path, file in web.FILES.items()}}
WAIT = 25  # Seconds to wait for a free place
BUSY = "Many people are trying this right now. Please try again in a minute"


class OnlineHandler(web.Handler):
    reading = threading.BoundedSemaphore(2)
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
        if self.path != "/api/cv/read":
            self.close_connection = True
            return self.answer(404, {"error": "not found"})
        # Wait before the body is read, so that many uploads cannot fill the memory.
        if not self.reading.acquire(timeout=WAIT):
            self.close_connection = True
            return self.answer(503, {"error": BUSY})
        try:
            self.answer(200, self.read(self.body()))
        finally:
            self.reading.release()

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
