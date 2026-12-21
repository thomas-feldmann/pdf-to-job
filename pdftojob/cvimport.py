"""Read a CV from a PDF and turn it into editable data and rating rules. Works with plain rules, without AI."""
import html
import io
import re
import shutil
import subprocess

MAX_PAGES = 12
MAX_WIDTH = 3000  # Points. An A4 page has 595.
MAX_WORD, MAX_LINE = 300, 2000  # Longer ones appear in no CV, but can keep the rules below busy for minutes.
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
    "attachments": r"anlagen?|anh(?:ä|a)nge?|attachments?|enclosures?",
}
MONTH = r"(?:\d{1,2}[./]|(?:jan|feb|m[aä]r|apr|ma[iy]|jun|jul|aug|sep|o[ck]t|nov|de[cz])[a-zä]*\.?\s+)"
DAY = rf"(?:\d{{1,2}}\.)?{MONTH}?(?:19|20)\d\d"
NOW = r"today|present|now|current|heute|jetzt|aktuell|laufend"
PERIOD = re.compile(rf"(?i)(?<![\w.])(?:(?:since|seit|ab)\s+{DAY}|{DAY}\s*(?:[-–—]|to|bis|until)\s*(?:{DAY}|{NOW})|(?<!\d\.){MONTH}?(?:19|20)\d\d)(?!\w)")
ONGOING = re.compile(rf"(?i)\b(?:since|seit|{NOW})\b")
BULLET = re.compile(r"^\s*[-+•*▪●‣–·›»]\s+")
NO_JOB = re.compile(r"(?i)\b(?:projekte?|projects?|elternzeit|parental leave|arbeitssuchend|job search|sabbatical|auszeit)\b")
TOWN = re.compile(r"(?<![\d-])\d{4,5}[ \t]+([A-ZÄÖÜ][a-zäöüß]+(?:[ -][A-ZÄÖÜ][a-zäöüß]+)?)(?![\w-])")
PLACE = re.compile(r"[A-ZÄÖÜ][a-zäöüß]+(?:[ -](?:am |an der |im |bei )?[A-ZÄÖÜ][a-zäöüß]+){0,2}")
COMPANY = re.compile(r"(?i)\b(?:gmbh|ag|inc|ltd|llc|kg|se|corp|group|remote|home ?office|hosting|software|systems?|solutions?)\b")
INLINE = re.compile(r"^([^\W\d_][^:•|]{1,38}?)\s*:\s+(\S.*)$")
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
    if width > MAX_WIDTH:
        return None
    best, start = (0, 0), None
    steps = range(int(width * 0.2), int(width * 0.8))
    for x in [*steps, None]:
        if x is not None and sum(a < x < b for a, _, b, _, _ in lines) <= len(lines) // 40:
            start = x if start is None else start
        elif start is not None:
            end = (x or steps[-1]) - 1
            best, start = max(best, (end - start, (start + end) / 2)), None
    if best[0] < 5:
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
    blank, inline = True, False  # Was the line before empty? Did the current section start with "Heading: text"?
    for raw in text.replace("\n\f\n", "\n\0\n").replace("\f", "\n").replace("\xa0", " ").splitlines():
        if raw == "\0":
            parts.append(("top", "", []))
            blank, inline = True, False
            continue
        line = " ".join(raw.split())
        bare = line.strip(" :•|#").lower()
        if len(bare.split()) >= 4 and all(len(w) <= 3 for w in bare.split()):
            bare = bare.replace(" ", "")  # A letter-spaced heading such as "A t t a c h m e n t s"
        kind = next((k for k, pattern in HEADINGS.items() if re.fullmatch(pattern, bare)), None)
        # "Kenntnisse: Linux, Debian" is a heading with its first line. Inside an entry such a line stays text,
        # so it only counts after an empty line, at the top or after another such line.
        label = INLINE.match(line) if not kind and (blank or inline or parts[-1][0] == "top") else None
        label_kind = label and next((k for k, pattern in HEADINGS.items() if re.fullmatch(pattern, label[1].lower())), None)
        if kind:
            parts.append((kind, line.strip(" :•|#").capitalize() if line.isupper() else line.strip(" :•|#"), []))
            inline = False
        elif label_kind:
            parts.append((label_kind, label[1].capitalize() if label[1].isupper() else label[1], [label[2]]))
            inline = True
        else:
            parts[-1][2].append(line)
        blank = not line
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


SEPARATOR = re.compile(r"[,;•|·●▪]")
GROUP = re.compile(r"^([^\W\d_][^:•|,;()]{1,38}?)\s*:(?:\s+(.*))?$")
LEVEL = re.compile(r"(?i)(?:muttersprache|native(?: speaker)?|mother tongue|flie(?:ß|ss)end|fluent|business fluent|verhandlungssicher"
                   r"|sehr gut|gut|good|grundkenntnisse|basic|basics|[abc][12](?:\s*[-/]\s*[abc][12])?)(?:\s*\(.*\))?")


# Words that name a group of skills. A row such as "Storage | RAID | LVM" starts with a group only if it is one of these.
CATEGORY = re.compile(r"(?i)(?:\w*(?:systeme?|systems?)|betriebssysteme|operating systems|storage|speicher|server\w*|netzw\w*|network\w*"
                      r"|support|cloud|devops|virtuali[sz]\w*|datenbank\w*|databases?|programmier\w*|programming|(?:programming )?languages"
                      r"|sprachen|frameworks?|tools?|werkzeuge|software|hardware|security|sicherheit|it-sicherheit|office|methoden|methods"
                      r"|monitoring|automati[sz]\w*|web|frontend|backend|mobile|testing|tests?|design|management|soft skills|sonstiges|other"
                      r"|weitere|more|(?:aus |from )?(?:eigenen |own |private |privaten )?projekten?|(?:from )?(?:own |personal )?projects)")


def join_broken(lines):
    """Join words that were split at the end of a line, such as "Linux-" and "Distributionen"."""
    found = []
    for line in lines:
        if found and len(found[-1]) < MAX_LINE and re.search(r"[^\W\d_]-$", found[-1][-2:]) and line[:1].isalpha():
            found[-1] = found[-1][:-1] + ("-" if line[0].isupper() else "") + line
        else:
            found.append(line)
    return found


def grouped(lines):
    """Return [(group, line)]. Groups are "Systems: Linux, Windows" or a short line above a line with several items."""
    lines = [BULLET.sub("", x[:MAX_LINE]).strip() for x in join_broken([x for x in lines if x.strip()])]
    # A table with the group in the first cell: "Storage | RAID, LVM, iSCSI"
    cell = re.compile(r"^([^,;|()]{2,40}?)\s+\|\s+([^|]*[,;][^|]*)$")
    if sum(bool(cell.match(x)) for x in lines) >= 2:
        found = []
        for line in lines:
            hit = cell.match(line)
            first = line.split(",")[0].split()
            if hit and len(hit[1].split()) <= 4:
                found.append((hit[1].strip(), hit[2]))
            elif not hit and "|" not in line and len(first) >= 3:  # The cells ran together: "Own projects nginx, Git"
                found.append((" ".join(first[:-1]), first[-1] + line[len(line.split(",")[0]):]))
            else:
                found.append((found[-1][0] if found else "", line))
        return found
    # Rows of single cells: "Storage | RAID / mdadm | LVM", the first cell naming the group.
    rows = [x.split(" | ") for x in lines]
    named = [r for r in rows if len(r) >= 3 and CATEGORY.fullmatch(r[0].strip())]
    if len(named) >= 2 and not any(not SEPARATOR.search(x) and i + 1 < len(lines) and SEPARATOR.search(lines[i + 1])
                                   for i, x in enumerate(lines[:-1])):
        found, group = [], ""
        for row in rows:
            first = row[0].split()
            if CATEGORY.fullmatch(row[0].strip()) and len(row) >= 2:
                group, row = row[0].strip(), row[1:]
            elif len(first) >= 2 and CATEGORY.fullmatch(" ".join(first[:-1])):  # "Own projects nginx | Git"
                group, row = " ".join(first[:-1]), [first[-1], *row[1:]]
            found += [(group, cell) for cell in row]
        return found
    alone = [i for i, x in enumerate(lines[:-1]) if not SEPARATOR.search(x) and len(x.split()) <= 4 and not LEVEL.fullmatch(x)
             and SEPARATOR.search(lines[i + 1]) and not GROUP.match(lines[i + 1])]
    # One short line above a list can be an item that stands alone. Only a pattern that repeats shows groups.
    alone = set(alone) if len(alone) >= 2 else set()
    found, group = [], ""
    for i, line in enumerate(lines):
        if len(line.split(" | ")) >= 2 and all(CATEGORY.fullmatch(x.strip()) for x in line.split(" | ")):
            continue  # Headings of a grid with several columns. Its items cannot be told apart, so they stay without group.
        label = GROUP.match(line)
        if label:
            group = label[1].strip()
            if label[2]:
                found.append((group, label[2]))
        elif i in alone:
            group = line
        else:
            found.append((group, line))
    return found


def items(lines, kind="skills"):
    """Split lists such as 'Systems: Linux (Debian, Ubuntu), Windows' into [(group, item)]."""
    found, seen = [], set()
    for group, line in grouped(lines):
        for part in re.split(r"[,;•|·●▪](?![^(]*\))", line):
            part = part.strip(" .-–")
            if kind == "languages" and found and LEVEL.fullmatch(part) and "(" not in found[-1][1]:
                found[-1] = (found[-1][0], f"{found[-1][1]} ({part})")  # "Deutsch | Muttersprache" is one language.
            elif 1 < len(part) <= 60 and len(part.split()) <= 7 and part.lower() not in seen:
                seen.add(part.lower())
                found.append((group[:60], part))
    return found[:80]


def parse(text):
    """Return {"cv", "title", "titles", "skills", "skill_groups", "near"}. It is a draft that the user checks."""
    text = re.sub(rf"\S{{{MAX_WORD},}}", lambda word: word[0][:MAX_WORD], text)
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
        if kind in ("skills", "languages", "interests"):  # A quote from a reference letter ends a short list.
            lines = lines[:next((i for i, x in enumerate(lines) if x[:1] in "„“\"'»«"), len(lines))]
        if kind == "summary":
            cv["summary"] = " ".join(x for x in lines if x)[:5000]
        elif kind in ("experience", "education", "projects", "courses"):
            found = entries(lines)[:60]
            if not found and any(lines) and kind != "experience":
                found = [{"title": x[:300], "place": "", "period": "", "text": "", "show": True} for _, x in items(lines)[:60]]
            same = next((s for s in cv["sections"] if s["heading"] == heading), None)  # Goes on on the next page
            if same:
                same["entries"] = (same["entries"] + found)[:60]
            elif found:
                cv["sections"].append({"heading": heading, "entries": found})
            jobs += found if kind == "experience" else []
        elif kind in ("skills", "languages", "interests"):
            found = [{"text": x, "show": True, **({"group": g} if g else {})} for g, x in items(lines, kind)]
            same = next((s for s in cv["lists"] if s["heading"] == heading), None)
            if same:
                same["items"] = (same["items"] + found)[:80]
            elif found:
                cv["lists"].append({"heading": heading, "items": found})
            skills += found if kind == "skills" else []
    cv["sections"], cv["lists"] = cv["sections"][:12], cv["lists"][:20]
    titles = list(dict.fromkeys(filter(None, (clean_title(j["title"]) for j in jobs))))
    titles = [t for t in titles if not NO_JOB.search(t)]
    now = next((clean_title(j["title"]) for j in jobs if ONGOING.search(j["period"]) and not NO_JOB.search(j["title"])), "") or (titles or [clean_title(headline)])[0]
    current = next((j for j in jobs if ONGOING.search(j["period"]) and not NO_JOB.search(j["title"])), jobs[0] if jobs else None)
    groups = {}
    for item in skills:
        groups.setdefault(item.get("group", ""), []).append(item["text"])
    return {"cv": cv, "title": now, "titles": titles[:20], "skills": [x["text"] for x in skills],
            "skill_groups": [[g, found] for g, found in groups.items()], "near": near_place(about, current)}


def near_place(about, job):
    """A place the person can reach: the town of the address, else the place of the current job. A draft to check."""
    town = TOWN.search(about)
    if town:
        return [town[1]]
    if job:
        # "Admin, Example Ltd, Berlin" names the place in the title line, else it stands in the line below.
        for parts in (re.split(r"\s*[,|]\s*", job["title"])[2:], re.split(r"\s*[,|]\s*", job["place"])):
            place = parts[-1] if parts else ""
            if PLACE.fullmatch(place) and not COMPANY.search(place):
                return [place]
    return []


def clean_title(title):
    title = re.sub(r"\s*\([^()]*\)\s*$", "", EXTRA.sub("", title))
    title = re.split(r"\s+(?:at|bei|@)\s+|\s*[|,]\s*|\s+[–—-]\s+", title)[0]
    return re.sub(r"/(?:-?in|frau|r)\b", "", title).strip()[:100]


# German job titles and their English words, so that ads in English fit, too. Female forms end in "in".
ENGLISH_PHRASES = {
    "fachinformatiker für systemintegration": "System Administrator",
    "fachinformatiker für anwendungsentwicklung": "Software Developer",
}
ENGLISH_WORDS = {
    "systemadministrator": "System Administrator", "netzwerkadministrator": "Network Administrator",
    "datenbankadministrator": "Database Administrator", "softwareentwickler": "Software Developer",
    "webentwickler": "Web Developer", "anwendungsentwickler": "Application Developer", "entwickler": "Developer",
    "systemingenieur": "Systems Engineer", "softwareingenieur": "Software Engineer", "ingenieur": "Engineer",
    "netzwerktechniker": "Network Technician", "servicetechniker": "Service Technician", "systemtechniker": "Systems Technician",
    "techniker": "Technician", "berater": "Consultant", "projektleiter": "Project Manager", "teamleiter": "Team Lead",
    "systemarchitekt": "Systems Architect", "architekt": "Architect", "datenanalyst": "Data Analyst",
    "supportmitarbeiter": "Support Specialist", "kundenberater": "Customer Advisor", "fachinformatiker": "IT Specialist",
    "informatiker": "Computer Scientist", "buchhalter": "Accountant", "verkäufer": "Sales Assistant", "koch": "Cook",
    "lehrer": "Teacher", "elektriker": "Electrician", "mechaniker": "Mechanic", "krankenpfleger": "Nurse",
    "pflegefachkraft": "Nurse", "grafiker": "Graphic Designer", "sachbearbeiter": "Clerk",
}


def english_title(title):
    """The English words for a German job title, such as "Linux System Administrator", or "" if there are none."""
    phrase = ENGLISH_PHRASES.get(title.lower())
    if phrase:
        return phrase
    words, changed = [], False
    for word in title.split():
        lower = word.lower()
        prefix, base = (lower[:3], lower[3:]) if lower.startswith("it-") else ("", lower)
        english = ENGLISH_WORDS.get(base) or (ENGLISH_WORDS.get(base[:-2]) if base.endswith("in") else None)
        if english:
            words.append(("IT " if prefix else "") + english)
            changed = True
        else:
            words.append(word)
    return " ".join(words) if changed else ""


def title_words(title):
    """Spellings of the whole title, its English words, and its last words as a weaker sign."""
    english = english_title(title)
    exact = list(dict.fromkeys([title, title.replace("-", " "), re.sub(r"(?i)\bIT (?=\w)", "IT-", title)]
                               + ([english] if english else [])))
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
