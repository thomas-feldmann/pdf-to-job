"""Load, check and save the TOML configuration."""
import json
import math
import os
import re
import shutil
import tomllib
from pathlib import Path

from .countries import COUNTRIES

SOURCE_TYPES = ("greenhouse", "lever", "lever-eu", "ashby", "smartrecruiters",
                "personio", "recruitee", "workable", "workday",
                "himalayas", "jobicy", "remoteok", "workingnomads", "arbetsformedlingen", "germantechjobs", "berlinstartupjobs",
                "swissdevjobs", "devitjobs-uk", "devitjobs-us", "devitjobs-fr", "devitjobs-nl", "feinaactiva",
                "adzuna", "softgarden", "teamtailor", "bamboohr")
SEARCHES = ("himalayas", "jobicy", "arbetsformedlingen", "adzuna")
WITH_COUNTRY = ("himalayas", "jobicy", "remoteok", "workingnomads", "adzuna")
REMOVED = ("arbeitsagentur", "arbeitnow")  # Readers of earlier versions. Such entries in old files are skipped.
BOARD = r"[A-Za-z0-9._-]+"
WORKDAY_BOARD = r"[A-Za-z0-9_-]+\.wd\d+/[A-Za-z0-9._-]+"
HEADER = "# Written by the PDF-to-Job settings page. You can also edit this file by hand.\n"


class ConfigError(Exception):
    pass


def load(path):
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"{path} not found. Copy config.example.toml to {path} first.")
    try:
        cfg = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        raise ConfigError(f"{path}: {e}") from e
    return check(cfg)


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def is_words(value):
    return isinstance(value, list) and all(isinstance(w, str) and w.strip() for w in value)


def check_source(s):
    if not isinstance(s, dict) or s.get("type") not in SOURCE_TYPES:
        raise ConfigError(f"type must be one of {', '.join(SOURCE_TYPES)}")
    workday = s["type"] == "workday"
    board = s.get("board")
    # The board name becomes part of a URL, so allow only harmless characters.
    if not isinstance(board, str) or not re.fullmatch(WORKDAY_BOARD if workday else BOARD, board) or ".." in board:
        raise ConfigError("invalid or missing board name" + (", expected like company.wd3/Careers" if workday else ""))
    for key in ("name", "search", "country"):
        if not isinstance(s.get(key, ""), str):
            raise ConfigError(f"{key} must be a text")
    if s.get("search") and not workday and s["type"] not in SEARCHES:
        raise ConfigError(f"search works only with workday, {', '.join(SEARCHES)}")
    if s["type"] in SEARCHES and not s.get("search", "").strip():
        raise ConfigError(f"{s['type']} needs search, for example a job title")
    if s.get("country") and (s["type"] not in WITH_COUNTRY or s["country"] not in COUNTRIES):
        raise ConfigError(f"country must be a code such as DE or US and works only with {', '.join(WITH_COUNTRY)}")


def check(cfg):
    sources = cfg.get("sources", [])
    if not isinstance(sources, list):
        raise ConfigError("sources must be written as [[sources]]")
    if any(isinstance(s, dict) and s.get("type") in REMOVED for s in sources):
        sources = cfg["sources"] = [s for s in sources if not (isinstance(s, dict) and s.get("type") in REMOVED)]
    for i, s in enumerate(sources, 1):
        try:
            check_source(s)
        except ConfigError as e:
            raise ConfigError(f"source {i}: {e}") from None
    r = cfg.setdefault("rating", {})
    if not isinstance(r, dict):
        raise ConfigError("rating must be written as [rating]")
    for key in ("exclude_title", "exclude_text", "near"):
        if not is_words(r.get(key, [])):
            raise ConfigError(f"{key} must be a list of words")
    for key in ("near_points", "remote_points", "far_limit", "min_salary"):
        if not is_number(r.get(key, 0)):
            raise ConfigError(f"{key} must be a number")
    if not isinstance(r.get("currency", ""), str):
        raise ConfigError("currency must be a text")
    for key in ("title", "text"):
        rules = r.get(key, [])
        if not isinstance(rules, list) or not all(
                isinstance(x, dict) and is_words(x.get("words")) and is_number(x.get("points")) for x in rules):
            raise ConfigError("every rating rule needs 'words' (a list) and 'points' (a number)")
    check_notify(cfg.setdefault("notify", {}))
    return cfg


def check_notify(n):
    if not isinstance(n, dict):
        raise ConfigError("notify must be written as [notify]")
    stars = n.get("min_stars", 4)
    if isinstance(stars, bool) or not isinstance(stars, int) or not 1 <= stars <= 5:
        raise ConfigError("notify: min_stars must be a number from 1 to 5")
    for key in ("discord_webhook_file", "smtp_host", "smtp_user", "smtp_password_file", "mail_from", "mail_to"):
        if not isinstance(n.get(key, ""), str):
            raise ConfigError(f"notify: {key} must be a text")
    if not isinstance(n.get("smtp_port", 587), int):
        raise ConfigError("notify: smtp_port must be a number")
    if n.get("smtp_host") and not (n.get("mail_from") and n.get("mail_to")):
        raise ConfigError("notify: email needs mail_from and mail_to")
    if bool(n.get("smtp_user")) != bool(n.get("smtp_password_file")):
        raise ConfigError("notify: smtp_user and smtp_password_file belong together")


def to_toml(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    if is_number(value):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")  # JSON escapes are valid TOML.
    if isinstance(value, list):
        return "[" + ", ".join(map(to_toml, value)) + "]"
    raise ConfigError(f"cannot save a value of type {type(value).__name__}")


def dumps(data, prefix=""):
    """Write a dictionary as TOML. The standard library can only read it."""
    lines, tables = [], []
    for key, value in data.items():
        name = key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else to_toml(key)
        if isinstance(value, dict):
            tables.append(f"\n[{prefix}{name}]\n" + dumps(value, f"{prefix}{name}."))
        elif isinstance(value, list) and value and all(isinstance(v, dict) for v in value):
            tables += [f"\n[[{prefix}{name}]]\n" + dumps(v, f"{prefix}{name}.") for v in value]
        else:
            lines.append(f"{name} = {to_toml(value)}\n")
    return "".join(lines + tables)


def save(path, cfg):
    """Check and write the configuration. A hand-written file is kept once as config.toml.bak."""
    path = Path(path)
    text = HEADER + dumps(check(cfg))
    tomllib.loads(text)
    if path.exists() and not path.read_text(encoding="utf-8").startswith(HEADER):
        shutil.copy2(path, path.with_name(path.name + ".bak"))
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(path.name + ".new")
    new.write_text(text, encoding="utf-8")
    os.replace(new, path)
