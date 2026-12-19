"""Small web page and JSON API. There is no login, so it listens on this computer only by default."""
import json
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import db

STATIC = Path(__file__).parent / "static"
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
         "/app.css": ("app.css", "text/css"), "/icon.svg": ("icon.svg", "image/svg+xml")}
SUMMARY = ("id", "title", "company", "location", "posted", "remote", "shown_stars", "status", "closed")
DETAIL = SUMMARY + ("url", "text", "reasons", "own_stars", "note", "salary_from", "salary_to", "currency",
                    "first_seen", "source")
MAX_BODY = 100_000


class BadRequest(Exception):
    pass


def number(value, low, high):
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise BadRequest(f"number from {low} to {high} expected")
    return value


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

    def log_message(self, *args):
        pass

    def answer(self, code, body, kind="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        for name, value in (("Content-Type", kind + "; charset=utf-8"), ("Content-Length", str(len(body))),
                            ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                            ("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def handle_safely(self, action):
        try:
            action()
        except BadRequest as e:
            self.answer(400, {"error": str(e)})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            print(f"{self.command} {self.path}: {type(e).__name__}: {e}", file=sys.stderr)
            self.answer(500, {"error": "internal error"})

    def job_id(self, path):
        tail = path.removeprefix("/api/jobs/")
        if not (tail.isascii() and tail.isdigit() and len(tail) < 16):
            raise BadRequest("invalid id")
        return int(tail)

    def do_GET(self):
        self.handle_safely(self.get)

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
            return self.answer(200, [{k: r[k] for k in SUMMARY} for r in rows])
        if url.path.startswith("/api/jobs/"):
            job_id = self.job_id(url.path)
            with db.connect(self.db_path) as con:
                row = con.execute("""select j.*, coalesce(m.status, 'new') status, m.own_stars,
                    coalesce(m.note, '') note, coalesce(m.own_stars, j.stars) shown_stars
                    from jobs j left join mine m on m.key = j.key where j.id=?""", (job_id,)).fetchone()
            if row:
                return self.answer(200, {k: row[k] for k in DETAIL})
        self.answer(404, {"error": "not found"})

    def post(self):
        # Browsers cannot send this content type across sites without asking first (CORS preflight).
        if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            raise BadRequest("Content-Type must be application/json")
        length = self.headers.get("Content-Length", "")
        if not (length.isascii() and length.isdigit()) or int(length) > MAX_BODY:
            self.close_connection = True
            raise BadRequest("missing or too large body")
        try:
            data = json.loads(self.rfile.read(int(length)))
        except ValueError:
            raise BadRequest("invalid JSON") from None
        if not self.path.startswith("/api/jobs/"):
            return self.answer(404, {"error": "not found"})
        job_id, change = self.job_id(self.path), parse_change(data)
        with db.connect(self.db_path) as con:
            found = db.update_mine(con, job_id, **change)
        return self.answer(200, {"ok": True}) if found else self.answer(404, {"error": "not found"})


def make_server(db_path, host="127.0.0.1", port=8080):
    with db.connect(db_path):
        pass  # Create the tables now, so errors show up at start.
    return ThreadingHTTPServer((host, port), type("BoundHandler", (Handler,), {"db_path": str(db_path)}))


def serve(db_path, host="127.0.0.1", port=8080):
    server = make_server(db_path, host, port)
    print(f"Job Scout is running on http://{host}:{server.server_port} (stop with Ctrl+C)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
