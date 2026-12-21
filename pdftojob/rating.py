"""Rate an ad from 0 to 5 stars and say why. All rules come from the configuration."""
import functools
import re

NEGATION = re.compile(r"(?i)\b(no|not|without|never|kein\w*|ohne|nicht)\W+(?:\w+\W+){0,3}$")


@functools.lru_cache(maxsize=2048)
def pattern(word):
    return re.compile(r"(?i)(?<!\w)" + re.escape(word) + r"(?!\w)")


def find(words, text):
    """Return the first word that occurs in text as a whole word, or None."""
    for word in words:
        if pattern(word).search(text):
            return word
    return None


def find_affirmed(words, text):
    """Like find(), but ignores hits such as 'no on-call duty'."""
    for word in words:
        for hit in pattern(word).finditer(text):
            if not NEGATION.search(text[max(0, hit.start() - 45):hit.start()]):
                return word
    return None


def rate(job, rules):
    """job: mapping with title, text, location, remote, salary_*. Returns (stars, reasons)."""
    title, text, location = job["title"], job["text"], job["location"]
    both = title + " " + text
    word = find(rules.get("exclude_title", []), title)
    if word:
        return 0, [f"excluded by title: {word}"]
    word = find_affirmed(rules.get("exclude_text", []), both)
    if word:
        return 0, [f"excluded by text: {word}"]

    points, reasons, title_hit = 0.0, [], False
    for where, value in (("title", title), ("text", both)):
        for rule in rules.get(where, []):
            word = find(rule["words"], value)
            if word:
                points += rule["points"]
                reasons.append(f"{rule['points']:+g} {where}: {word}")
                title_hit = title_hit or (where == "title" and rule["points"] > 0)
    if not title_hit:
        return 0, ["no wanted word in the title"]

    near = find(rules.get("near", []), location)
    limit = 5
    if near:
        points += rules.get("near_points", 0.5)
        reasons.append(f"{rules.get('near_points', 0.5):+g} close by: {near}")
    elif job["remote"]:
        points += rules.get("remote_points", 0.5)
        reasons.append(f"{rules.get('remote_points', 0.5):+g} remote")
    elif rules.get("near"):
        limit = rules.get("far_limit", 3)
        reasons.append(f"too far away: at most {limit} stars")

    minimum, top = rules.get("min_salary"), job["salary_to"] or job["salary_from"]
    if minimum and top and job["currency"] == rules.get("currency", "EUR"):
        if top < minimum:
            points -= 2
            reasons.append("-2 salary below your minimum")
        elif (job["salary_from"] or 0) >= minimum:
            points += 0.5
            reasons.append("+0.5 salary fits")
    return max(0, min(limit, int(points + 0.5))), reasons


def rate_all(con, rules):
    rows = con.execute("select * from jobs").fetchall()
    for row in rows:
        stars, reasons = rate(row, rules)
        con.execute("update jobs set stars=?, reasons=? where id=?", (stars, "\n".join(reasons), row["id"]))
    return len(rows)
