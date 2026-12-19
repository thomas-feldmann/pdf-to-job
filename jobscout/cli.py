"""Command line: fetch, rate, search, add, serve, demo."""
import argparse
import sqlite3
import sys
import time
from pathlib import Path

from . import boards, config, db, demo, notify, rating, sources, web


def fetch(con, cfg, folder="."):
    """Read all sources one after another. One broken board does not stop the others."""
    rules, failed = cfg["rating"], 0
    words = [w for rule in rules.get("title", []) if rule["points"] > 0 for w in rule["words"]]

    def wanted(title):
        return bool(rating.find(words, title)) and not rating.find(rules.get("exclude_title", []), title)

    for source in cfg.get("sources", []):
        label = f"{source['type']}:{source['board']}"
        try:
            jobs = sources.read(source, wanted)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            print(f"{label}: failed ({type(e).__name__}: {e})", file=sys.stderr)
            failed += 1
            continue
        # The first run of a board is only the starting point, so its ads cause no messages.
        first = not db.is_known(con, label)
        new = sum(db.save_job(con, j, notified=first) for j in jobs)
        gone = db.close_missing(con, label, {j["key"] for j in jobs})
        db.board_read(con, label)
        con.commit()
        print(f"{label}: {len(jobs)} ads, {new} new, {gone} closed")
        time.sleep(sources.PAUSE)
    db.close_removed(con, {f"{s['type']}:{s['board']}" for s in cfg.get("sources", [])})
    rating.rate_all(con, rules)
    con.commit()
    for error in notify.run(con, cfg.get("notify", {}), folder):
        print(f"message: {error}", file=sys.stderr)
        failed += 1
    return failed


def add(path, url, name):
    """Find the job board behind an address and write it to the configuration."""
    cfg = config.load(path) if Path(path).exists() else config.check({})
    found = boards.look_up(url)
    source = {"type": found["type"], "board": found["board"], "name": name or found["name"]}
    label = f"{source['type']}:{source['board']}"
    if any(s["type"] == source["type"] and s["board"] == source["board"] for s in cfg.get("sources", [])):
        return print(f"{label} is already there")
    cfg.setdefault("sources", []).append(source)
    config.save(path, cfg)
    print(f"added {label} as {source['name']}" + ("" if found["has_ads"] else " (it has no ads at the moment)"))


def test_message(cfg, folder):
    job = {"title": "Test message", "company": "Job Scout", "location": "", "stars": 5, "places": 1, "url": ""}
    if not notify.is_on(cfg["notify"]):
        sys.exit("Error: no channel is set up under [notify] in the configuration")
    sent, errors = notify.send(cfg["notify"], folder, [job])
    print(f"{sent} test message(s) sent")
    if errors:
        sys.exit("Error: " + "; ".join(errors))


def main(argv=None):
    p = argparse.ArgumentParser(prog="jobscout", description=__doc__)
    p.add_argument("--config", default="config.toml")
    p.add_argument("--db", help="default: ~/.local/share/job-scout/jobs.db")
    commands = p.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="read all configured job boards and rate the ads")
    commands.add_parser("rate", help="rate all stored ads again, for example after a config change")
    n = commands.add_parser("add", help="add a company by the address of its careers page")
    n.add_argument("url")
    n.add_argument("--name", help="how the company is shown")
    commands.add_parser("test-message", help="send a test message to the channels under [notify]")
    s = commands.add_parser("search", help="search the stored ads")
    s.add_argument("words", nargs="*")
    s.add_argument("--stars", type=int, default=0)
    s.add_argument("--remote", action="store_true")
    s.add_argument("--limit", type=int, default=20)
    for name, text in (("serve", "start the web page"), ("demo", "start the web page with invented data")):
        c = commands.add_parser(name, help=text)
        c.add_argument("--host", default="127.0.0.1")
        c.add_argument("--port", type=int, default=8080)
        c.add_argument("--hostname", action="append", default=[], help="name under which the page may be opened, "
                       "for example jobs.lan. Not needed for localhost and IP addresses")
    a = p.parse_args(argv)
    a.db = a.db or db.default_path()
    try:
        if a.command == "demo":
            return demo.serve(a.host, a.port, a.hostname)
        if a.command == "serve":
            return web.serve(a.db, a.host, a.port, a.config, a.hostname)
        if a.command == "add":
            return add(a.config, a.url, a.name)
        if a.command == "search":
            with db.connect(a.db) as con:
                for r in db.search(con, " ".join(a.words), a.stars, remote=a.remote, limit=a.limit):
                    stars = "*" * r["shown_stars"]
                    more = f" (+{r['places'] - 1} more)" if r["places"] > 1 else ""
                    print(f"{stars:<5} {r['title']} | {r['company']} | {r['location']}{more}\n      {r['url']}")
            return None
        cfg, folder = config.load(a.config), Path(a.config).parent
        if a.command == "test-message":
            return test_message(cfg, folder)
        with db.connect(a.db) as con:
            if a.command == "rate":
                print(rating.rate_all(con, cfg["rating"]), "ads rated")
            elif fetch(con, cfg, folder):
                sys.exit(1)
    except (config.ConfigError, boards.NotFound, sqlite3.OperationalError) as e:
        sys.exit(f"Error: {e}")
