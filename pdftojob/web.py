"""Small web page and JSON API. There is no login, so it listens on this computer only by default."""
import base64
import binascii
import ipaddress
import json
import shutil
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import boards, collect, config, countries, cv, cvimport, db, notify, rating, sources

STATIC = Path(__file__).parent / "static"
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
         "/base.js": ("base.js", "text/javascript"),
         "/app.css": ("app.css", "text/css"), "/cv": ("cv.html", "text/html"), "/cv.js": ("cv.js", "text/javascript"),
         "/fill.js": ("fill.js", "text/javascript"),
         "/cv.css": ("cv.css", "text/css"), "/icon.svg": ("icon.svg", "image/svg+xml"),
         "/font.woff2": ("font.woff2", "font/woff2"), "/font-ext.woff2": ("font-ext.woff2", "font/woff2")}
SUMMARY = ("id", "title", "company", "location", "posted", "remote", "shown_stars", "status", "closed", "places")
DETAIL = SUMMARY[:-1] + ("url", "text", "reasons", "own_stars", "note", "salary_from", "salary_to", "currency",
                    "first_seen", "source", "has_cv")
MAX_BODY = 100_000
MAX_PARTS = 250_000  # Lists, objects and commas in a body. Millions of them would fill the memory.
MAX_CV = 3_000_000  # With a photo.
MAX_UPLOAD = 14_000_000  # A PDF file of 10 MB, encoded as text.
BODIES = {"/api/cv": MAX_CV, "/api/cv/use": MAX_CV, "/api/cv/read": MAX_UPLOAD}




class BadRequest(Exception):
    pass


def number(value, low, high):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise BadRequest(f"number from {low} to {high} expected")
    return value


def check_wishes(data):
    """Check title, earlier titles, skills and places of an uploaded CV. Returns the job title."""
    if not isinstance(data, dict) or not isinstance(data.get("title"), str) or not 2 < len(data["title"].strip()) <= 100:
        raise BadRequest("please enter a job title")
    for key in ("titles", "skills", "near"):
        if not isinstance(data.get(key), list) or len(data[key]) > 100 or not config.is_words([*data[key], "x"]) \
                or any(len(word) > 300 for word in data[key]):
            raise BadRequest(f"{key} must be a list of words")
    return " ".join(data["title"].split())


def check_country(data):
    country = data.get("country", "")
    if not isinstance(country, str) or country and country not in countries.COUNTRIES:
        raise BadRequest("please choose a country from the list")
    return country


def parse_change(data):
    """Check the body of a change request and return keyword arguments for db.update_mine()."""
    if not isinstance(data, dict):
        raise BadRequest("JSON object expected")
    change = {}
    if "status" in data:
        if data["status"] not in db.STATUSES:
            raise BadRequest("unknown status")
        change["status"] = data["status"]
    if "own_stars" in data:
        change["own_stars"] = None if data["own_stars"] is None else number(data["own_stars"], 0, 5)
    if "note" in data:
        if not isinstance(data["note"], str) or len(data["note"]) > 20_000:
            raise BadRequest("note must be a text of at most 20000 characters")
        change["note"] = data["note"]
    return change


class Handler(BaseHTTPRequestHandler):
    db_path = "jobs.db"
    config_path = None
    names = frozenset({"localhost"})
    worker = None
    demo = False
    timeout = 60  # For a connection that sends nothing.
    frames = "'none'"
    lock = threading.Lock()

    def log_message(self, *args):
        pass

    def answer(self, code, body, kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        for name, value in (("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(body))),
                            ("Cache-Control", "max-age=604800" if kind.startswith("font/") else "no-store"), ("X-Content-Type-Options", "nosniff"),
                            ("Content-Security-Policy", f"default-src 'self'; img-src 'self' data:; frame-ancestors {self.frames}")):
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def handle_safely(self, action):
        try:
            if not self.known_host():
                return self.answer(403, {"error": "unknown host name, start the program with --hostname NAME"})
            action()
        except (BadRequest, boards.NotFound, config.ConfigError, cv.CvError,
                cvimport.ImportFailed) as e:
            self.answer(400, {"error": str(e)})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            self.report(e)
            self.answer(500, {"error": "internal error"})

    def report(self, error):
        print(f"{self.command} {self.path}: {type(error).__name__}: {error}", file=sys.stderr)

    def known_host(self):
        """Refuse foreign names. Otherwise another website could point its own name here (DNS rebinding)."""
        try:
            name = urllib.parse.urlsplit("//" + self.headers.get("Host", "")).hostname or ""
            if name in self.names:
                return True
            return bool(ipaddress.ip_address(name))
        except ValueError:
            return False

    def load_config(self):
        if not self.config_path:
            raise BadRequest("there is no configuration file")
        return config.load(self.config_path) if Path(self.config_path).exists() else config.check({})

    def settings(self):
        cfg = self.load_config()
        # Only what the page can change. File names of secrets and mail settings stay in the file.
        return {"sources": cfg.get("sources", []), "rating": cfg["rating"], "types": config.SOURCE_TYPES,
                "searches": ("workday", *config.SEARCHES), "with_country": config.WITH_COUNTRY, "countries": countries.CHOICES,
                "min_stars": cfg["notify"].get("min_stars", 4), "messages": notify.is_on(cfg["notify"])}

    def save_settings(self, data):
        if not isinstance(data, dict) or not data.keys() <= {"sources", "rating", "min_stars"}:
            raise BadRequest("unknown setting")
        with self.lock:
            cfg = self.load_config()
            if "sources" in data:
                cfg["sources"] = data["sources"]
            if "rating" in data:
                if not isinstance(data["rating"], dict):
                    raise BadRequest("rating must be an object")
                cfg["rating"] = data["rating"]
            if "min_stars" in data:
                cfg["notify"]["min_stars"] = number(data["min_stars"], 1, 5)
            config.save(self.config_path, cfg)
            with db.connect(self.db_path) as con:
                rating.rate_all(con, cfg["rating"])

    def rule_words(self):
        """The words of the rating rules with positive points, to compare an ad with the CV."""
        try:
            rules = self.load_config()["rating"]
        except (BadRequest, config.ConfigError):
            return []
        return list(dict.fromkeys(w for key in ("title", "text") for rule in rules.get(key, [])
                                  if rule["points"] > 0 for w in rule["words"]))

    def get_cv(self, query):
        job = urllib.parse.parse_qs(query).get("job", [""])[0]
        with db.connect(self.db_path) as con:
            if not job:
                return {"cv": cv.load(con)[0], "ad": None, "adapted": False}
            row = con.execute("select key, title, company, text from jobs where id=?", (self.number_of(job),)).fetchone()
            if not row:
                raise BadRequest("unknown ad")
            data, adapted = cv.load(con, row["key"])
        return {"cv": data, "adapted": adapted, "ad": {k: row[k] for k in ("title", "company", "text")} | {
            "words": self.rule_words()}}

    def save_cv(self, data):
        if not isinstance(data, dict) or not data.keys() <= {"job", "cv"} or "cv" not in data:
            raise BadRequest("CV expected")
        with db.connect(self.db_path) as con:
            key = ""
            if data.get("job") is not None:
                row = con.execute("select key from jobs where id=?", (number(data["job"], 1, 10**15),)).fetchone()
                if not row:
                    raise BadRequest("unknown ad")
                key = row["key"]
            if data["cv"] is None and key:
                cv.remove(con, key)
            else:
                cv.save(con, data["cv"], key)

    def read_cv(self, data):
        """Turn an uploaded PDF or pasted text into a draft. Nothing is stored yet."""
        if isinstance(data, dict) and isinstance(data.get("pdf"), str):
            try:
                text = cvimport.pdf_text(base64.b64decode(data["pdf"], validate=True))
            except binascii.Error:
                raise BadRequest("the file arrived damaged") from None
        elif isinstance(data, dict) and isinstance(data.get("text"), str) and data["text"].strip():
            text = data["text"][:200_000]
        else:
            raise BadRequest("PDF or text expected")
        draft = cvimport.parse(text)
        draft["cv"]["style"] = self.get_cv("")["cv"]["style"]
        draft["cv"] = cv.check(draft["cv"])
        try:
            cfg = self.load_config()
            untouched = any(s["board"] == "your-board" for s in cfg.get("sources", []))  # Invented places of the template
            # The places of the settings win; without them, the place found in the CV is the draft.
            draft["near"] = (not untouched and cfg["rating"].get("near")) or draft["near"]
        except (BadRequest, config.ConfigError):
            pass
        draft["countries"] = countries.CHOICES
        return draft

    def use_cv(self, data):
        """Store the checked draft, fit the rating rules to it."""
        title, country = check_wishes(data), check_country(data)
        clean = cv.check(data.get("cv"))
        with self.lock:
            cfg = self.load_config()
            cfg["rating"] = cvimport.rules(cfg["rating"], title, data["titles"], data["skills"], data["near"])
            found = [s for s in cfg.get("sources", []) if s["board"] != "your-board"]  # The example of the template
            if data.get("search") is True:  # The searches of an earlier upload make room for the new title.
                found = [s for s in found if s["type"] not in sources.SITES] + sources.site_searches(title, country)
            cfg["sources"] = found
            path = Path(self.config_path)
            if path.exists():
                shutil.copy2(path, path.with_name(path.name + ".before-cv"))
            config.save(path, cfg)
            with db.connect(self.db_path) as con:
                cv.save(con, clean)
                rating.rate_all(con, cfg["rating"])

    def start_fetch(self):
        if self.demo:
            raise BadRequest("the demo has only invented ads and reads no job boards")
        if not self.config_path:
            raise BadRequest("there is no configuration file")
        self.worker.start()
        return self.worker.state()

    def job_id(self, path):
        return self.number_of(path.removeprefix("/api/jobs/"))

    def number_of(self, tail):
        if not (tail.isascii() and tail.isdigit() and len(tail) < 16):
            raise BadRequest("invalid id")
        return int(tail)

    def do_GET(self):
        self.handle_safely(self.get)

    def do_HEAD(self):  # Link previews and link checkers ask like this.
        self.do_GET()

    def do_POST(self):
        self.handle_safely(self.post)

    def get(self):
        url = urllib.parse.urlsplit(self.path)
        if url.path in FILES:
            name, kind = FILES[url.path]
            return self.answer(200, (STATIC / name).read_bytes(), kind)
        if url.path == "/api/jobs":
            q = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
            stars, status = q.get("stars", "0"), q.get("status", "")
            if stars not in "012345" or len(stars) != 1 or status not in ("", *db.STATUSES):
                raise BadRequest("invalid filter")
            with db.connect(self.db_path) as con:
                rows = db.search(con, q.get("q", "")[:200], int(stars), status, q.get("remote") == "1")
            return self.answer(200, [{k: r[k] for k in SUMMARY} | {"site": sources.site_of(r["source"])} for r in rows])
        if url.path == "/api/fetch":
            return self.answer(200, {**self.worker.state(), "demo": self.demo})
        if url.path == "/api/cv":
            return self.answer(200, self.get_cv(url.query))
        if url.path == "/api/settings":
            return self.answer(200, self.settings())
        if url.path.startswith("/api/jobs/"):
            job_id = self.job_id(url.path)
            with db.connect(self.db_path) as con:
                row = con.execute("""select j.*, coalesce(m.status, 'new') status, m.own_stars,
                    coalesce(m.note, '') note, coalesce(m.own_stars, j.stars) shown_stars
                    , exists(select 1 from cv where cv.key = j.key) has_cv
                    from jobs j left join mine m on m.key = j.key where j.id=?""", (job_id,)).fetchone()
                others = [dict(r) for r in db.other_places(con, job_id)]
            if row:
                return self.answer(200, {**{k: row[k] for k in DETAIL}, "others": others, "site": sources.site_of(row["source"])})
        self.answer(404, {"error": "not found"})

    def body(self):
        # Browsers cannot send this content type across sites without asking first (CORS preflight).
        if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            raise BadRequest("Content-Type must be application/json")
        length = self.headers.get("Content-Length", "")
        if not (length.isascii() and length.isdigit()) or int(length) > BODIES.get(self.path, MAX_BODY):
            self.close_connection = True
            raise BadRequest("missing or too large body")
        raw = self.receive(int(length))
        if sum(raw.count(sign) for sign in (b"[", b"{", b",")) > MAX_PARTS:
            raise BadRequest("the data has too many parts")
        try:
            return json.loads(raw)
        except (ValueError, RecursionError):
            raise BadRequest("invalid JSON") from None

    def receive(self, length):
        return self.rfile.read(length)

    def post(self):
        data = self.body()
        if self.path == "/api/fetch":
            return self.answer(200, self.start_fetch())
        if self.path == "/api/cv/read":
            return self.answer(200, self.read_cv(data))
        if self.path == "/api/cv/use":
            self.use_cv(data)
            return self.answer(200, {"ok": True})
        if self.path == "/api/cv":
            self.save_cv(data)
            return self.answer(200, {"ok": True})
        if self.path == "/api/settings":
            self.save_settings(data)
            return self.answer(200, {"ok": True})
        if self.path == "/api/find":
            if not isinstance(data, dict) or not isinstance(data.get("url"), str) or not 0 < len(data["url"]) < 2000:
                raise BadRequest("address expected")
            return self.answer(200, boards.look_up(data["url"]))
        if not self.path.startswith("/api/jobs/"):
            return self.answer(404, {"error": "not found"})
        job_id, change = self.job_id(self.path), parse_change(data)
        with db.connect(self.db_path) as con:
            found = db.update_mine(con, job_id, **change)
        return self.answer(200, {"ok": True}) if found else self.answer(404, {"error": "not found"})


def make_server(db_path, host="127.0.0.1", port=8080, config_path=None, names=(), demo=False):
    with db.connect(db_path):
        pass  # Create the tables now, so errors show up at start.
    bound = {"db_path": str(db_path), "config_path": config_path, "lock": threading.Lock(),
             "worker": collect.Worker(str(db_path), config_path), "demo": demo,
             "names": frozenset({"localhost", *(n.lower() for n in names)})}
    return ThreadingHTTPServer((host, port), type("BoundHandler", (Handler,), bound))


def serve(db_path, host="127.0.0.1", port=8080, config_path=None, names=(), demo=False):
    server = make_server(db_path, host, port, config_path, names, demo)
    print(f"PDF-to-Job is running on http://{host}:{server.server_port} (stop with Ctrl+C)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
