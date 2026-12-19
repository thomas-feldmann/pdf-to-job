"""Read a CV from a PDF and turn it into editable data and rating rules. Works with plain rules, without AI."""
import html
import io
import re
import shutil
import subprocess

MAX_PAGES = 12
HEADINGS = {
    "experience": r"(?:work |professional |relevant )?experience|employment(?: history)?|career(?: history)?|work history"
                  r"|berufserfahrung(?:en)?|(?:beruflicher )?werdegang|berufspraxis|berufliche stationen",
    "education": r"education(?: and training)?|(?:schul- und )?(?:berufs)?ausbildung|bildungsweg|bildung|studium|schulbildung",
    "projects": r"(?:own |personal |eigene |private )?(?:projects|projekte?)",
    "skills": r"(?:technical |key |core |it |professional )?skills|(?:it-|edv-|fach)?kenntnisse|f[äa]higkeiten|kompetenzen|technologies"
              r"|kenntnisse und f[äa]higkeiten",
    "languages": r"languages?|sprach(?:en|kenntnisse)",
    "interests": r"(?:hobbies|interests)(?: (?:and|&) (?:hobbies|interests))?|hobbys?|interessen|hobbys und interessen",
    "summary": r"summary|(?:about me|profile|profil)|(?:ü|u)ber mich|kurzprofil|personal statement",
    "contact": r"contact(?: details)?|kontakt(?:daten)?|pers(?:ö|o)nliche daten|personal details",
    "courses": r"certifi(?:cates|cations)|courses|zertifikate|weiterbildung(?:en)?",
}
MONTH = r"(?:\d{1,2}[./]|(?:jan|feb|m[aä]r|apr|ma[iy]|jun|jul|aug|sep|o[ck]t|nov|de[cz])[a-zä]*\.?\s+)"
DAY = rf"(?:\d{{1,2}}\.)?{MONTH}?(?:19|20)\d\d"
NOW = r"today|present|now|current|heute|jetzt|aktuell|laufend"
PERIOD = re.compile(rf"(?i)(?<![\w.])(?:(?:since|seit|ab)\s+{DAY}|{DAY}\s*(?:[-–—]|to|bis|until)\s*(?:{DAY}|{NOW})|(?<!\d\.){MONTH}?(?:19|20)\d\d)(?!\w)")
ONGOING = re.compile(rf"(?i)\b(?:since|seit|{NOW})\b")
BULLET = re.compile(r"^\s*[-•*▪●‣–·›»]\s+")
NO_JOB = re.compile(r"(?i)\b(?:projekte?|projects?|elternzeit|parental leave|arbeitssuchend|job search|sabbatical|auszeit)\b")
EXTRA = re.compile(r"(?i)\s*[(\[](?:[a-z*]{1,3}\s*[/|]\s*){1,3}[a-z*]{1,3}[)\]]")


class ImportFailed(Exception):
    pass


def pdf_text(data):
    """Return the text of a PDF file, with pdftotext (Poppler) or the Python package pypdf."""
    if not data.startswith(b"%PDF-"):
        raise ImportFailed("this is not a PDF file")
    tool = shutil.which("pdftotext")
    if tool:
        try:
            done = subprocess.run([tool, "-l", str(MAX_PAGES), "-enc", "UTF-8", "-bbox-layout", "-", "-"], input=data,
                                  capture_output=True, timeout=30)
        except subprocess.TimeoutExpired:
            raise ImportFailed("reading the PDF took too long") from None
        if done.returncode:
            raise ImportFailed("the PDF cannot be read. Is it damaged or protected with a password?")
        text = read_columns(done.stdout.decode("utf-8", "replace"))
    else:
        try:
            import pypdf
        except ImportError:
            raise ImportFailed("reading a PDF needs pdftotext (package poppler-utils) or the Python package pypdf. "
                               "Without them, paste the text of your CV instead") from None
        try:
            text = "\n".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(data)).pages[:MAX_PAGES])
        except Exception as e:  # pypdf raises many different errors for broken files.
            raise ImportFailed(f"the PDF cannot be read ({type(e).__name__})") from None
    if len(re.sub(r"\W", "", text)) < 40:
        raise ImportFailed("the PDF contains no text. It is probably a scan. Paste the text of your CV instead")
    return text


def read_columns(layout):
    """Put the lines of 'pdftotext -bbox-layout' in reading order. Many CVs have a sidebar, which is read on its own."""
    streams = {"main": [], "side": []}
    for page in re.split(r"<page ", layout)[1:]:
        size = [float(v) for v in re.findall(r'(?:width|height)="([\d.]+)"', page)[:2]]
        lines = []
        for x0, y0, x1, y1, words in re.findall(
                r'<line xMin="([-\d.]+)" yMin="([-\d.]+)" xMax="([-\d.]+)" yMax="([-\d.]+)">(.*?)</line>', page, re.S):
            text = " ".join(html.unescape(w) for w in re.findall(r"<word [^>]*>(.*?)</word>", words, re.S)).strip()
            if text:
                lines.append((float(x0), float(y0), float(x1), float(y1), text))
        at = find_gutter(lines, size[0]) if len(size) == 2 else None
        if at is None:
            streams["main"] += rows(lines)
            continue
        left, right = [x for x in lines if x[0] < at], [x for x in lines if x[0] >= at]
        wide, narrow = (left, right) if at > size[0] / 2 else (right, left)
        streams["main"] += rows(wide)
        streams["side"] += rows(narrow)
    return "\n".join(streams["main"]) + ("\n\f\n" + "\n".join(streams["side"]) if streams["side"] else "")


def find_gutter(lines, width):
    """Return the x position of the empty strip between two columns, or None."""
    best, start = (0, None), None
    steps = range(int(width * 0.2), int(width * 0.8))
    for x in [*steps, None]:
        if x is not None and sum(a < x < b for a, _, b, _, _ in lines) <= len(lines) // 40:
            start = x if start is None else start
        elif start is not None:
            end = (x or steps[-1]) - 1
            best, start = max(best, (end - start, (start + end) / 2)), None
    if best[1] is None or best[0] < 5:
        return None
    for side in ([x for x in lines if x[0] < best[1]], [x for x in lines if x[0] >= best[1]]):
        # A column of dates belongs to the jobs beside it and must not be read on its own.
        if len(side) < 6 or sum(bool(PERIOD.search(x[4])) and len(x[4]) < 30 for x in side) > len(side) * 0.3:
            return None
    return best[1]


def rows(lines):
    """Join what stands side by side, such as a job title on the left and its period on the right."""
    found = []
    for line in sorted(lines, key=lambda x: (x[1] + x[3]) / 2):
        middle = (line[1] + line[3]) / 2
        if found and found[-1][0][1] < middle < found[-1][0][3] and all(line[0] >= x[2] or line[2] <= x[0] for x in found[-1]):
            found[-1].append(line)
        else:
            found.append([line])
    return [" | ".join(x[4] for x in sorted(row)) for row in found]


def split_sections(text):
    """Return [(kind, heading, lines)]. What stands before the first heading of a column has the kind 'top'."""
    parts = [("top", "", [])]
    for raw in text.replace("\n\f\n", "\n\0\n").replace("\f", "\n").replace("\xa0", " ").splitlines():
        if raw == "\0":
            parts.append(("top", "", []))
            continue
        line = " ".join(raw.split())
        bare = line.strip(" :•|").lower()
        kind = next((k for k, pattern in HEADINGS.items() if re.fullmatch(pattern, bare)), None)
        if kind:
            parts.append((kind, line.strip(" :•|").capitalize() if line.isupper() else line.strip(" :•|"), []))
        else:
            parts[-1][2].append(line)
    return parts


def is_short(line):
    return bool(line) and len(line) <= 90 and not BULLET.match(line)


def entries(lines):
    """Split a section into entries. Each one is recognised by its period, such as '2019 - 2021'."""
    starts = []
    for i, line in enumerate(lines):
        hit = PERIOD.search(line)
        # A year inside a sentence is no period: what is left beside it must be short, or a range must be given.
        if hit and not BULLET.match(line) and (len(line) - len(hit[0]) <= 60):
            starts.append((i, hit))
    first = next((line for line in lines if line), "")
    title_above = bool(starts) and not PERIOD.search(first)
    found, begin = [], []
    for i, hit in starts:
        rest = re.sub(r"\(\s*\)", "", lines[i][:hit.start()] + " " + lines[i][hit.end():]).strip(" |,;:–—-")
        head = i
        if not rest and title_above:
            while head > 0 and i - head < 2 and is_short(lines[head - 1]) and (not begin or head - 1 > begin[-1][2]):
                head -= 1
        begin.append((head, hit[0], i, rest))
    for n, (head, period, at, rest) in enumerate(begin):
        end = begin[n + 1][0] if n + 1 < len(begin) else len(lines)
        body = [x for x in ([rest] if rest else []) + lines[head:at] + lines[at + 1:end] if x]
        title = body.pop(0) if body else ""
        place = body.pop(0) if body and is_short(body[0]) and not body[0].endswith(".") else ""
        for k in range(len(body) - 1, 0, -1):  # A list item that goes on in the next line
            if not BULLET.match(body[k]) and any(BULLET.match(x) for x in body[:k]):
                body[k - 1] += " " + body.pop(k)
        found.append({"title": title[:300], "place": place[:300], "period": period, "show": True,
                      "text": "\n".join(BULLET.sub("- ", x) for x in body)[:5000]})
    return found


def items(lines):
    """Split lists such as 'Systems: Linux (Debian, Ubuntu), Windows' into their items."""
    found = []
    for line in lines:
        line = re.sub(r"^[^,:(]{2,40}:\s+", "", BULLET.sub("", line))
        for part in re.split(r"[,;•|·●▪](?![^(]*\))", line):
            part = part.strip(" .-–")
            if 1 < len(part) <= 60 and len(part.split()) <= 7 and part.lower() not in (f.lower() for f in found):
                found.append(part)
    return found[:80]


def parse(text):
    """Return {"cv", "title", "titles", "skills"}. It is a draft that the user checks."""
    parts = split_sections(text)
    top = [part for kind, _, lines in parts if kind == "top" for line in lines for part in line.split(" | ") if part]
    about = "\n".join(top + [line for kind, _, lines in parts if kind == "contact" for line in lines])
    details = list(dict.fromkeys(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", about)
                                 + [p.strip() for p in re.findall(r"(?<![\w/.-])(?:\+|00|0)\d[\d ()/-]{6,18}\d(?!\w)", about)]
                                 + re.findall(r"(?i)\b(?:https?://|www\.)[^\s|,;]+", about)))
    name = next((x for x in top[:12] if re.fullmatch(r"(?:[^\W\d_][\w.'’-]*\s+){1,3}[^\W\d_][\w'’-]+", x)
                 and not re.search(r"(?i)lebenslauf|curriculum|vitae|resume", x)), "")
    after = top[top.index(name) + 1:] if name else top
    headline = next((x for x in after[:2] if is_short(x) and "@" not in x and not re.search(r"\d{3}", x)), "")
    cv = {"name": name[:200], "headline": headline[:300], "contact": "\n".join(details)[:2000], "summary": "", "photo": "",
          "sections": [], "lists": []}
    jobs, skills = [], []
    for kind, heading, lines in parts:
        heading = heading[:200]
        if kind == "summary":
            cv["summary"] = " ".join(x for x in lines if x)[:5000]
        elif kind in ("experience", "education", "projects", "courses"):
            found = entries(lines)[:60]
            if not found and any(lines) and kind != "experience":
                found = [{"title": x[:300], "place": "", "period": "", "text": "", "show": True} for x in items(lines)[:60]]
            same = next((s for s in cv["sections"] if s["heading"] == heading), None)  # Goes on on the next page
            if same:
                same["entries"] = (same["entries"] + found)[:60]
            elif found:
                cv["sections"].append({"heading": heading, "entries": found})
            jobs += found if kind == "experience" else []
        elif kind in ("skills", "languages", "interests"):
            found = items(lines)
            found = [{"text": x, "show": True} for x in found]
            same = next((s for s in cv["lists"] if s["heading"] == heading), None)
            if same:
                same["items"] = (same["items"] + found)[:80]
            elif found:
                cv["lists"].append({"heading": heading, "items": found})
            found = [x["text"] for x in found]
            skills += found if kind == "skills" else []
    cv["sections"], cv["lists"] = cv["sections"][:12], cv["lists"][:20]
    titles = list(dict.fromkeys(filter(None, (clean_title(j["title"]) for j in jobs))))
    titles = [t for t in titles if not NO_JOB.search(t)]
    now = next((clean_title(j["title"]) for j in jobs if ONGOING.search(j["period"]) and not NO_JOB.search(j["title"])), "") or (titles or [clean_title(headline)])[0]
    return {"cv": cv, "title": now, "titles": titles[:20], "skills": skills}


def clean_title(title):
    title = re.sub(r"\s*\([^()]*\)\s*$", "", EXTRA.sub("", title))
    title = re.split(r"\s+(?:at|bei|@)\s+|\s*[|,]\s*|\s+[–—-]\s+", title)[0]
    return re.sub(r"/(?:-?in|frau|r)\b", "", title).strip()[:100]


def title_words(title):
    """Spellings of the whole title, and its last words as a weaker sign."""
    exact = list(dict.fromkeys([title, title.replace("-", " "), re.sub(r"(?i)\bIT (?=\w)", "IT-", title)]))
    parts = re.split(r"[\s-]+", title)
    loose = parts[-1] if len(parts) > 1 and len(parts[-1]) >= 12 else " ".join(parts[-2:]) if len(parts) > 2 else ""
    return exact, [loose] if loose and loose not in exact else []


def rules(old, title, others, skills, near):
    """Rating rules that fit the CV. Exclusions, salary and rules with negative points stay as they are."""
    exact, loose = title_words(title)
    titles = [{"words": exact, "points": 3}] + ([{"words": loose, "points": 2}] if loose else [])
    others = [t for t in others if t and t != title]
    if others:
        titles.append({"words": others, "points": 1})
    words = {}
    for skill in skills:  # "Linux (Debian, Ubuntu)" counts once, for any of its names.
        names = [n.strip() for n in re.split(r"[(),;/]", skill) if len(n.strip()) > 1]
        if names:
            words[names[0].lower()] = {"words": names, "points": 0.25}
    keep = {key: [r for r in old.get(key, []) if r["points"] < 0] for key in ("title", "text")}
    return {**old, "title": titles + keep["title"], "text": list(words.values()) + keep["text"], "near": near}
