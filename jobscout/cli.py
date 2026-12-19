"""Command line: fetch, rate, search, serve, demo."""
import argparse
import sqlite3
import sys
import time

from . import config, db, demo, rating, sources, web


def fetch(con, cfg):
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
        new = sum(db.save_job(con, j) for j in jobs)
        gone = db.close_missing(con, label, {j["key"] for j in jobs})
        con.commit()
        print(f"{label}: {len(jobs)} ads, {new} new, {gone} closed")
        time.sleep(sources.PAUSE)
    rating.rate_all(con, rules)
    return failed


def main(argv=None):
    p = argparse.ArgumentParser(prog="jobscout", description=__doc__)
    p.add_argument("--config", default="config.toml")
    p.add_argument("--db", default="jobs.db")
    commands = p.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="read all configured job boards and rate the ads")
    commands.add_parser("rate", help="rate all stored ads again, for example after a config change")
    s = commands.add_parser("search", help="search the stored ads")
    s.add_argument("words", nargs="*")
    s.add_argument("--stars", type=int, default=0)
    s.add_argument("--remote", action="store_true")
    s.add_argument("--limit", type=int, default=20)
    for name, text in (("serve", "start the web page"), ("demo", "start the web page with invented data")):
        c = commands.add_parser(name, help=text)
        c.add_argument("--host", default="127.0.0.1")
        c.add_argument("--port", type=int, default=8080)
    a = p.parse_args(argv)
    try:
        if a.command == "demo":
            return demo.serve(a.host, a.port)
        if a.command == "serve":
            return web.serve(a.db, a.host, a.port)
        if a.command == "search":
            with db.connect(a.db) as con:
                for r in db.search(con, " ".join(a.words), a.stars, remote=a.remote, limit=a.limit):
                    stars = "*" * r["shown_stars"]
                    print(f"{stars:<5} {r['title']} | {r['company']} | {r['location']}\n      {r['url']}")
            return None
        cfg = config.load(a.config)
        with db.connect(a.db) as con:
            if a.command == "rate":
                print(rating.rate_all(con, cfg["rating"]), "ads rated")
            elif fetch(con, cfg):
                sys.exit(1)
    except (config.ConfigError, sqlite3.OperationalError) as e:
        sys.exit(f"Error: {e}")
