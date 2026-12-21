"""CV data: one general version and, if wanted, one adapted copy per ad. The browser draws and prints it."""
import json
import re

from . import db

FONTS = ("sans", "serif", "modern")
LAYOUTS = ("sidebar", "light", "right", "band", "simple", "centered", "dates")
PHOTO = r"data:image/(?:png|jpeg|webp);base64,[A-Za-z0-9+/]+={0,2}"
MAX_PHOTO = 1_500_000
LIMITS = {"size": (8, 13), "margin": (8, 25)}
EMPTY = {
    "name": "", "headline": "", "photo": "", "contact": "", "summary": "",
    "sections": [{"heading": "Experience", "entries": []}, {"heading": "Education", "entries": []}],
    "lists": [{"heading": "Skills", "items": []}, {"heading": "Languages", "items": []}],
    "style": {"layout": "sidebar", "color": "#24483c", "font": "sans", "size": 10, "margin": 14},
}


class CvError(Exception):
    pass


def text(data, key, limit):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value) > limit:
        raise CvError(f"{key} must be a text of at most {limit} characters")
    return value


def rows(data, key, limit):
    value = data.get(key, [])
    if not isinstance(value, list) or len(value) > limit or not all(isinstance(v, dict) for v in value):
        raise CvError(f"{key} must be a list of at most {limit} entries")
    return value


def check(data):
    """Return a clean copy that contains only known fields. Raises CvError if something does not fit."""
    if not isinstance(data, dict):
        raise CvError("the CV must be an object")
    cv = {key: text(data, key, limit) for key, limit in
          (("name", 200), ("headline", 300), ("contact", 2000), ("summary", 5000), ("photo", MAX_PHOTO))}
    if cv["photo"] and not re.fullmatch(PHOTO, cv["photo"]):
        raise CvError("the photo must be a PNG, JPEG or WebP picture")
    cv["sections"] = [{"heading": text(s, "heading", 200), "entries": [
        {**{k: text(e, k, 300) for k in ("title", "place", "period")}, "text": text(e, "text", 5000),
         "show": e.get("show") is not False} for e in rows(s, "entries", 60)]} for s in rows(data, "sections", 12)]
    cv["lists"] = [{"heading": text(s, "heading", 200), "items": [
        {"text": text(i, "text", 300), "show": i.get("show") is not False, **({"group": text(i, "group", 60)} if text(i, "group", 60) else {})}
        for i in rows(s, "items", 80)]}
        for s in rows(data, "lists", 20)]
    style = {**EMPTY["style"], **(data.get("style") if isinstance(data.get("style"), dict) else {})}
    if style["layout"] not in LAYOUTS or style["font"] not in FONTS:
        raise CvError("unknown layout or font")
    if not isinstance(style["color"], str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", style["color"]):
        raise CvError("the colour must look like #24483c")
    for key, (low, high) in LIMITS.items():
        if isinstance(style[key], bool) or not isinstance(style[key], (int, float)) or not low <= style[key] <= high:
            raise CvError(f"{key} must be a number from {low} to {high}")
    cv["style"] = {key: style[key] for key in EMPTY["style"]}
    return cv


def load(con, key=""):
    """Return (CV, adapted). key is the key of an ad, or empty for the general version."""
    found = {r["key"]: r["data"] for r in con.execute("select key, data from cv where key in ('', ?)", (key,))}
    adapted = bool(key) and key in found
    data = found.get(key) or found.get("")
    return (json.loads(data) if data else EMPTY), adapted


def save(con, data, key=""):
    con.execute("insert or replace into cv values(?, ?, ?)", (key, json.dumps(check(data), ensure_ascii=False), db.today()))


def remove(con, key):
    """Drop the adapted version of an ad. The general version always stays."""
    if key:
        con.execute("delete from cv where key=?", (key,))
