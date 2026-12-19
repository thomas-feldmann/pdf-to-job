"""SQLite storage: one table for ads, one for the user's own notes and status."""
import datetime
import os
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

STATUSES = ("new", "saved", "applied", "interview", "offer", "rejected", "hidden")

SCHEMA = """
create table if not exists jobs(
  id integer primary key, key text unique not null, source text not null,
  title text not null, company text not null, location text not null default '',
  url text not null default '', posted text not null default '', text text not null default '',
  remote int not null default 0, salary_from int, salary_to int, currency text,
  first_seen text not null, last_seen text not null, closed int not null default 0,
  stars int not null default 0, reasons text not null default '',
  group_key text not null default '', notified int not null default 0);
create table if not exists boards(source text primary key, last_ok text not null);
create table if not exists cv(key text primary key, data text not null, changed text not null);
create table if not exists mine(
  key text primary key, status text not null default 'new', own_stars int,
  note text not null default '', changed text not null);
create virtual table if not exists jobs_fts using fts5(
  title, company, location, text, content='jobs', content_rowid='id',
  tokenize='unicode61 remove_diacritics 2');
create trigger if not exists jobs_ai after insert on jobs begin
  insert into jobs_fts(rowid, title, company, location, text)
  values(new.id, new.title, new.company, new.location, new.text); end;
create trigger if not exists jobs_au after update of title, company, location, text on jobs begin
  insert into jobs_fts(jobs_fts, rowid, title, company, location, text)
  values('delete', old.id, old.title, old.company, old.location, old.text);
  insert into jobs_fts(rowid, title, company, location, text)
  values(new.id, new.title, new.company, new.location, new.text); end;
"""


def default_path():
    """~/.local/share/pdf-to-job/jobs.db, or a jobs.db that already exists in the current folder."""
    if Path("jobs.db").is_file():
        return Path("jobs.db")
    base = os.environ.get("XDG_DATA_HOME") or (os.name == "nt" and os.environ.get("LOCALAPPDATA"))
    folder = Path(base or Path.home() / ".local" / "share")
    old = folder / "job-scout" / "jobs.db"  # The program was called Job Scout until version 0.4.
    return old if old.exists() else folder / "pdf-to-job" / "jobs.db"


def group_key(company, title, location):
    """The same for ads that differ only in their place or in additions such as (m/f/d)."""
    title = re.sub(r"[(\[]\s*(?:[a-z*]{1,3}\s*[/|]\s*){1,3}[a-z*]{1,3}\s*[)\]]|[(\[]\s*all genders\s*[)\]]", " ",
                   title.casefold())
    for part in re.split(r"[,;/|]", location.casefold()):
        if part.strip():
            title = re.sub(r"(?:\s[-–|@]\s*|,\s*|\(\s*|\bin\s+)" + re.escape(part.strip()) + r"\s*\)?\s*$", " ", title)
    return company.casefold().strip() + "|" + " ".join(title.split())


def today():
    return datetime.date.today().isoformat()


def upgrade(con):
    """Add what databases of version 0.1 do not have yet."""
    if "group_key" in {r["name"] for r in con.execute("pragma table_info(jobs)")}:
        return
    with con:
        con.execute("begin immediate")
        if "group_key" in {r["name"] for r in con.execute("pragma table_info(jobs)")}:
            return  # Another process was faster.
        con.execute("alter table jobs add column group_key text not null default ''")
        con.execute("alter table jobs add column notified int not null default 0")
        for r in con.execute("select id, company, title, location from jobs").fetchall():
            con.execute("update jobs set group_key=?, notified=1 where id=?",
                        (group_key(r["company"], r["title"], r["location"]), r["id"]))


@contextmanager
def connect(path):
    """Open the database, commit on success, roll back on error, always close."""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(SCHEMA)
        upgrade(con)
        with con:
            yield con
    finally:
        con.close()


def save_job(con, job, notified=False):
    """Insert an ad or refresh a known one. Returns True if the ad is new."""
    known = con.execute("select id, text from jobs where key=?", (job["key"],)).fetchone()
    row = {"location": "", "url": "", "posted": "", "text": "", "remote": 0,
           "salary_from": None, "salary_to": None, "currency": None, **job, "day": today(),
           "notified": int(notified)}
    row["group"] = group_key(row["company"], row["title"], row["location"])
    if known:
        row["text"] = row["text"] or known["text"]
        con.execute("""update jobs set title=:title, company=:company, location=:location, url=:url,
            posted=:posted, text=:text, remote=:remote, salary_from=:salary_from, salary_to=:salary_to,
            currency=:currency, last_seen=:day, closed=0, group_key=:group where key=:key""", row)
        return False
    con.execute("""insert into jobs(key, source, title, company, location, url, posted, text, remote,
        salary_from, salary_to, currency, first_seen, last_seen, group_key, notified)
        values(:key, :source, :title, :company, :location, :url, :posted, :text, :remote,
        :salary_from, :salary_to, :currency, :day, :day, :group, :notified)""", row)
    return True


def close_missing(con, source, seen):
    """Mark ads as closed that are gone from a board that was read completely."""
    gone = [r["id"] for r in con.execute("select id, key from jobs where source=? and closed=0", (source,))
            if r["key"] not in seen]
    con.executemany("update jobs set closed=1 where id=?", [(i,) for i in gone])
    return len(gone)


def board_read(con, source):
    """Note that a board was read completely."""
    con.execute("insert or replace into boards values(?, ?)", (source, today()))


def is_known(con, source):
    return bool(con.execute("select 1 from boards where source=:s union select 1 from jobs where source=:s",
                            {"s": source}).fetchone())


def close_old(con, source, days=21):
    """For sources that show only their newest ads: close what has not been seen for some time."""
    limit = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
    return con.execute("update jobs set closed=1 where source=? and closed=0 and last_seen < ?", (source, limit)).rowcount


def has_text(con, key):
    return bool(con.execute("select 1 from jobs where key=? and text<>''", (key,)).fetchone())


def close_removed(con, sources):
    """Close the ads of boards that are no longer in the configuration."""
    for row in con.execute("select distinct source from jobs where closed=0").fetchall():
        if row["source"] not in sources:
            close_missing(con, row["source"], set())


def fts_query(words):
    """Turn free text into a safe prefix query: every word must occur."""
    return " ".join('"%s"*' % w.replace('"', "") for w in words.split() if w.strip('"'))


def search(con, words="", min_stars=0, status="", remote=False, limit=200):
    """Find ads. The same job in several places comes once, with the number of hits in 'places'."""
    sql = """select j.*, coalesce(m.status, 'new') status, m.own_stars, coalesce(m.note, '') note,
        coalesce(m.own_stars, j.stars) shown_stars
        from jobs j left join mine m on m.key = j.key where 1=1"""
    args = []
    query = fts_query(words)
    if query:
        sql += " and j.id in (select rowid from jobs_fts where jobs_fts match ?)"
        args.append(query)
    if min_stars:
        sql += " and coalesce(m.own_stars, j.stars) >= ?"
        args.append(min_stars)
    if status:
        sql += " and coalesce(m.status, 'new') = ?"
        args.append(status)
    else:
        sql += " and coalesce(m.status, 'new') <> 'hidden'"
    if remote:
        sql += " and j.remote = 1"
    # Closed ads disappear, unless the user already did something with them.
    sql += " and (j.closed = 0 or coalesce(m.status, 'new') <> 'new')"
    # An ad the user already works with represents its group, otherwise the best one.
    sql = f"""select * from (select *, count(*) over (partition by group_key) places, row_number() over (
        partition by group_key order by status <> 'new' desc, shown_stars desc, first_seen desc, id desc) nr
        from ({sql})) where nr = 1 order by shown_stars desc, first_seen desc, id desc limit ?"""
    return con.execute(sql, [*args, limit]).fetchall()


def other_places(con, job_id):
    return con.execute("""select o.id, o.location, o.title, coalesce(m.status, 'new') status
        from jobs j join jobs o on o.group_key = j.group_key and o.id <> j.id left join mine m on m.key = o.key
        where j.id=? and coalesce(m.status, 'new') <> 'hidden' and (o.closed=0 or coalesce(m.status, 'new') <> 'new')
        order by o.location, o.id""", (job_id,)).fetchall()


def update_mine(con, job_id, status=None, own_stars=-1, note=None):
    """Change only the given fields. own_stars=None removes the own rating, -1 keeps it."""
    job = con.execute("""select j.key, j.group_key, coalesce(m.status, 'new') status
        from jobs j left join mine m on m.key = j.key where j.id=?""", (job_id,)).fetchone()
    if not job:
        return False
    if status and "hidden" in (status, job["status"]) and status != job["status"]:
        # Hiding a job hides it in all places, and showing it again does so too.
        old, new = ("new", "hidden") if status == "hidden" else ("hidden", "new")
        con.execute("""insert into mine(key, status, changed) select j.key, ?, ? from jobs j
            left join mine m on m.key = j.key where j.group_key=? and coalesce(m.status, 'new')=?
            on conflict(key) do update set status=excluded.status, changed=excluded.changed""",
                    (new, today(), job["group_key"], old))
    con.execute("insert or ignore into mine(key, changed) values(?, ?)", (job["key"], today()))
    for column, value, change in (("status", status, status is not None),
                                  ("own_stars", own_stars, own_stars != -1),
                                  ("note", note, note is not None)):
        if change:
            con.execute(f"update mine set {column}=?, changed=? where key=?", (value, today(), job["key"]))
    return True
