"""Send a message about good new ads to a Discord channel or by email."""
import json
import re
import smtplib
import ssl
import urllib.error
import urllib.request
from email.message import EmailMessage
from pathlib import Path

from . import sources

WEBHOOK = r"https://(?:\w+\.)?discord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/[\w-]+"
MAX_DISCORD = 1900  # Discord allows 2000 characters.


class NotifyError(Exception):
    pass


def secret(folder, name):
    """Read a secret from a file. Error messages never contain the secret itself."""
    try:
        return (Path(folder) / Path(name).expanduser()).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError) as e:
        raise NotifyError(f"{name} cannot be read ({type(e).__name__})") from None


def lines(jobs, clean=str, link=str):
    for j in jobs:
        places = f" and {j['places'] - 1} more" if j["places"] > 1 else ""
        where = f" ({j['location']}{places})" if j["location"] else ""
        url = j["url"] if re.fullmatch(r"https?://[^\s<>]+", j["url"]) else ""
        yield "★" * j["stars"] + "☆" * (5 - j["stars"]) + " " + clean(f"{j['title']}, {j['company']}{where}") + (
            "\n" + link(url) if url else "")


def headline(jobs):
    return "1 new job ad for you" if len(jobs) == 1 else f"{len(jobs)} new job ads for you"


def discord_text(jobs):
    text = f"**{headline(jobs)}**"
    items = lines(jobs, lambda s: re.sub(r"([\\*_~`|<>\[\]#@])", r"\\\1", s)[:600], lambda u: f"<{u}>")
    for done, line in enumerate(items):
        rest = f"\n\nand {len(jobs) - done} more"
        if len(text) + len(line) + len(rest) + 2 > MAX_DISCORD:
            return text + rest
        text += "\n\n" + line
    return text


def send_discord(url, text):
    if not re.fullmatch(WEBHOOK, url):
        raise NotifyError("the webhook file does not contain a Discord webhook address")
    body = json.dumps({"content": text, "allowed_mentions": {"parse": []}}).encode()
    request = urllib.request.Request(url, body, {"Content-Type": "application/json", "User-Agent": sources.USER_AGENT})
    try:
        urllib.request.urlopen(request, timeout=30).close()
    except urllib.error.HTTPError as e:
        raise NotifyError(f"Discord answered with error {e.code}") from None
    except OSError as e:
        raise NotifyError(f"Discord cannot be reached ({type(e).__name__})") from None


def send_mail(n, password, subject, text):
    mail, port = EmailMessage(), n.get("smtp_port", 587)
    try:
        mail["Subject"], mail["From"], mail["To"] = subject, n["mail_from"], n["mail_to"]
        mail.set_content(text)
        secure = ssl.create_default_context()
        server = (smtplib.SMTP_SSL(n["smtp_host"], port, timeout=30, context=secure) if port == 465
                  else smtplib.SMTP(n["smtp_host"], port, timeout=30))
        with server:
            if port != 465:
                server.starttls(context=secure)
            if password:
                server.login(n["smtp_user"], password)
            server.send_message(mail)
    except (OSError, ValueError, smtplib.SMTPException) as e:
        raise NotifyError(f"the mail could not be sent ({type(e).__name__})") from None


def is_on(n):
    return bool(n.get("discord_webhook_file") or n.get("smtp_host"))


def send(n, folder, jobs):
    """Use every configured channel. Returns (number of successes, list of errors)."""
    sent, errors = 0, []
    channels = []
    if n.get("discord_webhook_file"):
        channels.append(lambda: send_discord(secret(folder, n["discord_webhook_file"]), discord_text(jobs)))
    if n.get("smtp_host"):
        channels.append(lambda: send_mail(
            n, secret(folder, n["smtp_password_file"]) if n.get("smtp_password_file") else None,
            f"PDF-to-Job: {headline(jobs)}", "\n\n".join(lines(jobs)) + "\n"))
    for channel in channels:
        try:
            channel()
            sent += 1
        except NotifyError as e:
            errors.append(str(e))
    return sent, errors


def run(con, n, folder):
    """Report new good ads once. If no message gets through, the next run tries again."""
    jobs = con.execute("""select *, count(*) places, max(stars) best from (select j.* from jobs j left join mine m on m.key = j.key
        where j.notified=0 and j.closed=0 and j.stars >= ? and coalesce(m.status, 'new')='new'
        order by j.stars desc, j.id) group by group_key order by stars desc, id""",
                       (n.get("min_stars", 4),)).fetchall()
    sent, errors = send(n, folder, jobs) if jobs and is_on(n) else (1, [])
    if sent:
        con.execute("update jobs set notified=1 where notified=0")
    return errors
