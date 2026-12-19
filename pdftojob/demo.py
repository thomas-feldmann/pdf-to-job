"""Invented companies and ads, so the page can be tried without any configuration."""
import tempfile
from pathlib import Path

from . import config, cv, db, rating, web

RULES = {
    "exclude_title": ["intern", "apprentice"], "exclude_text": ["night shift"],
    "title": [{"words": ["Linux", "system administrator", "storage"], "points": 2.5},
              {"words": ["support", "service desk", "DevOps"], "points": 1.5},
              {"words": ["senior", "lead"], "points": -1}],
    "text": [{"words": ["Linux", "Debian"], "points": 0.5}, {"words": ["backup", "Docker"], "points": 0.5}],
    "near": ["Exampleville", "Sampleton"], "far_limit": 3, "min_salary": 50000, "currency": "EUR",
}
SOURCES = [{"type": "greenhouse", "board": "northwind-hosting", "name": "Northwind Hosting"},
           {"type": "personio", "board": "bluebird-storage", "name": "Bluebird Storage"},
           {"type": "workday", "board": "paperboat.wd3/Careers", "name": "Paper Boat Games"}]
JOBS = [
    ("Linux System Administrator", "Northwind Hosting", "Exampleville", 0, 54000, 62000,
     "You run our Debian servers, look after backups and help colleagues with Docker.\n\nWhat you bring:\n"
     "- Solid Linux knowledge\n- Calm and structured fault analysis\n- Good written English\n\nThere is no night shift."),
    ("Technical Support Engineer, Storage", "Bluebird Storage", "Remote", 1, 52000, 60000,
     "You solve customer cases around storage, networks and backup. You write clear answers and work with development."),
    ("Service Desk Specialist", "Lighthouse Software", "Sampleton", 0, 42000, 46000,
     "First contact for our colleagues: accounts, laptops and printers. Some Linux clients."),
    ("DevOps Engineer", "Paper Boat Games", "Faraway City", 0, None, None,
     "Build and release pipelines for our games, with Docker and Linux servers."),
    ("Senior Linux Engineer", "Quartz Analytics", "Remote", 1, 70000, 85000,
     "You design our Linux platform and automate it. Docker and backup concepts are part of the job."),
    ("Support Technician, Night Operations", "Moonlight Data", "Exampleville", 0, None, None,
     "Monitoring and first response. Rotating night shift."),
    ("Support Engineer, Hosting (m/f/d) - Sampleton", "Northwind Hosting", "Sampleton", 0, None, None,
     "You help customers with web hosting on Linux and write clear answers."),
    ("Support Engineer, Hosting (m/f/d) - Faraway City", "Northwind Hosting", "Faraway City", 0, None, None,
     "You help customers with web hosting on Linux and write clear answers."),
    ("Support Engineer, Hosting (m/f/d) - Hilltown", "Northwind Hosting", "Hilltown", 0, None, None,
     "You help customers with web hosting on Linux and write clear answers."),
    ("Storage and Backup Administrator", "City of Sampleton", "Sampleton", 0, 51000, 58000,
     "You operate our storage systems and test the backup every month. Linux experience is helpful."),
    ("Marketing Manager", "Lighthouse Software", "Remote", 1, None, None, "Campaigns, events and social media."),
]


CV = {
    "name": "Alex Example", "headline": "Linux and storage support",
    "contact": "Sampleton\nalex@example.com\n+00 000 000000\nhttps://example.com/alex",
    "summary": "I find the cause of faults calmly and step by step, and I explain technical things in plain words.",
    "sections": [
        {"heading": "Experience", "entries": [
            {"title": "Technical Support Engineer", "place": "Harbour Systems, Sampleton", "period": "2021 to today",
             "text": "- Solve customer cases around Linux servers, networks and backup\n- Write the guides for our help centre\n"
                     "- Pass difficult faults on to development and follow them up"},
            {"title": "Service Desk Assistant", "place": "Maple Office Supplies, Exampleville", "period": "2018 to 2021",
             "text": "- Accounts, laptops and printers for 200 colleagues\n- Introduced a shared list of known faults"}]},
        {"heading": "Projects", "entries": [
            {"title": "Home server", "place": "https://example.com/alex/server", "period": "since 2019",
             "text": "Docker on Debian with automatic backups, tested every month."}]},
        {"heading": "Education", "entries": [
            {"title": "IT specialist, system integration", "place": "Sampleton Vocational School", "period": "2015 to 2018", "text": ""}]}],
    "lists": [
        {"heading": "Skills", "items": [{"text": t} for t in (
            "Windows", "Office applications", "Linux (Debian, Ubuntu)", "Docker", "Backup and restore", "Networks (DNS, VPN)")]},
        {"heading": "Languages", "items": [{"text": "English (native)"}, {"text": "German (good)"}]},
        {"heading": "Interests", "items": [{"text": "Board games"}, {"text": "Cycling"}]}],
}


def fill(path):
    with db.connect(path) as con:
        for i, (title, company, location, remote, low, high, text) in enumerate(JOBS, 1):
            db.save_job(con, {"key": f"demo:{i}", "source": "demo", "title": title, "company": company,
                              "location": location, "url": f"https://example.com/jobs/{i}", "posted": db.today(),
                              "text": text, "remote": remote, "salary_from": low, "salary_to": high,
                              "currency": "EUR" if low else None})
        rating.rate_all(con, RULES)
        cv.save(con, CV)
        db.update_mine(con, 1, status="applied", note="Sent the CV, waiting for an answer.")
        db.update_mine(con, 10, status="saved")


def serve(host, port, names=()):
    with tempfile.TemporaryDirectory() as folder:
        path, settings = Path(folder) / "demo.db", Path(folder) / "config.toml"
        fill(path)
        config.save(settings, {"sources": SOURCES, "rating": RULES})
        web.serve(path, host, port, settings, names, demo=True)
