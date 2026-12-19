"""SQLite storage: one table for ads, one for the user's own notes and status."""
import datetime
import sqlite3
from contextlib import contextmanager

STATUSES = ("new", "saved", "applied", "interview", "offer", "rejected", "hidden")

SCHEMA = """
create table if not exists jobs(
  id integer primary key, key text unique not null, source text not null,
  title text not null, company text not null, location text not null default '',
  url text not null default '', posted text not null default '', text text not null default '',
  remote int not null default 0, salary_from int, salary_to int, currency text,
  first_seen text not null, last_seen text not null, closed int not null default 0,
  stars int not null default 0, reasons text not null default '');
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


def today():
    return datetime.date.today().isoformat()


@contextmanager
def connect(path):
    """Open the database, commit on success, roll back on error, always close."""
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(SCHEMA)
        with con:
            yield con
    finally:
        con.close()


def save_job(con, job):
    """Insert an ad or refresh a known one. Returns True if the ad is new."""
    known = con.execute("select id, text from jobs where key=?", (job["key"],)).fetchone()
    row = {"location": "", "url": "", "posted": "", "text": "", "remote": 0,
           "salary_from": None, "salary_to": None, "currency": None, **job, "day": today()}
    if known:
        row["text"] = row["text"] or known["text"]
        con.execute("""update jobs set title=:title, company=:company, location=:location, url=:url,
            posted=:posted, text=:text, remote=:remote, salary_from=:salary_from, salary_to=:salary_to,
            currency=:currency, last_seen=:day, closed=0 where key=:key""", row)
        return False
    con.execute("""insert into jobs(key, source, title, company, location, url, posted, text, remote,
        salary_from, salary_to, currency, first_seen, last_seen)
        values(:key, :source, :title, :company, :location, :url, :posted, :text, :remote,
        :salary_from, :salary_to, :currency, :day, :day)""", row)
    return True


def close_missing(con, source, seen):
    """Mark ads as closed that are gone from a board that was read completely."""
    gone = [r["id"] for r in con.execute("select id, key from jobs where source=? and closed=0", (source,))
            if r["key"] not in seen]
    con.executemany("update jobs set closed=1 where id=?", [(i,) for i in gone])
    return len(gone)


def fts_query(words):
    """Turn free text into a safe prefix query: every word must occur."""
    return " ".join('"%s"*' % w.replace('"', "") for w in words.split() if w.strip('"'))


def search(con, words="", min_stars=0, status="", remote=False, limit=200):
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
    sql += " order by shown_stars desc, j.first_seen desc, j.id desc limit ?"
    return con.execute(sql, [*args, limit]).fetchall()


def update_mine(con, job_id, status=None, own_stars=-1, note=None):
    """Change only the given fields. own_stars=None removes the own rating, -1 keeps it."""
    job = con.execute("select key from jobs where id=?", (job_id,)).fetchone()
    if not job:
        return False
    con.execute("insert or ignore into mine(key, changed) values(?, ?)", (job["key"], today()))
    for column, value, change in (("status", status, status is not None),
                                  ("own_stars", own_stars, own_stars != -1),
                                  ("note", note, note is not None)):
        if change:
            con.execute(f"update mine set {column}=?, changed=? where key=?", (value, today(), job["key"]))
    return True
