"""Read all configured sources, rate the ads and send messages. Used by the command line and the web page."""
import threading
import time
from pathlib import Path

from . import config, db, notify, rating, sources


def fetch(con, cfg, folder=".", report=print, error=print):
    """Read all sources one after another. One broken board does not stop the others. Returns the number of errors."""
    rules, failed = cfg["rating"], 0
    words = [w for rule in rules.get("title", []) if rule["points"] > 0 for w in rule["words"]]

    def wanted(title):
        return bool(rating.find(words, title)) and not rating.find(rules.get("exclude_title", []), title)

    for source in cfg.get("sources", []):
        label = f"{source['type']}:{source['board']}"
        try:
            jobs = sources.read(source, wanted, has_text=lambda key: db.has_text(con, key))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            error(f"{label}: failed ({type(e).__name__}: {e})")
            failed += 1
            continue
        # The first run of a board is only the starting point, so its ads cause no messages.
        first = not db.is_known(con, label)
        new = sum(db.save_job(con, j, notified=first) for j in jobs)
        if source["type"] in sources.PARTIAL:  # Only the newest hits were read, so a missing ad may still be open.
            gone = db.close_old(con, label)
        else:
            gone = db.close_missing(con, label, {j["key"] for j in jobs})
        db.board_read(con, label)
        con.commit()
        report(f"{label}: {len(jobs)} ads, {new} new, {gone} closed")
        time.sleep(sources.PAUSE)
    db.close_removed(con, {f"{s['type']}:{s['board']}" for s in cfg.get("sources", [])})
    rating.rate_all(con, rules)
    con.commit()
    for problem in notify.run(con, cfg.get("notify", {}), folder):
        error(f"message: {problem}")
        failed += 1
    return failed


class Worker:
    """Runs fetch in the background for the web page, one at a time."""

    def __init__(self, db_path, config_path):
        self.db_path, self.config_path = db_path, config_path
        self.lock, self.lines, self.errors, self.running, self.total = threading.Lock(), [], [], False, 0

    def start(self):
        """Returns False if it is running already."""
        cfg = config.load(self.config_path)
        with self.lock:
            if self.running:
                return False
            self.lines, self.errors, self.running, self.total = [], [], True, len(cfg.get("sources", []))
        threading.Thread(target=self.work, args=(cfg,), daemon=True).start()
        return True

    def work(self, cfg):
        try:
            with db.connect(self.db_path) as con:
                fetch(con, cfg, Path(self.config_path).parent, self.lines.append, self.errors.append)
        except Exception as e:
            self.errors.append(f"stopped ({type(e).__name__}: {e})")
        finally:
            self.running = False

    def state(self):
        return {"running": self.running, "total": self.total, "done": len(self.lines), "errors": list(self.errors)}
