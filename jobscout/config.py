"""Load and check the TOML configuration."""
import re
import tomllib
from pathlib import Path

SOURCE_TYPES = ("greenhouse", "lever", "lever-eu", "ashby", "smartrecruiters")


class ConfigError(Exception):
    pass


def load(path):
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"{path} not found. Copy config.example.toml to {path} first.")
    try:
        cfg = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path}: {e}") from e
    return check(cfg)


def check(cfg):
    for i, s in enumerate(cfg.get("sources", []), 1):
        if s.get("type") not in SOURCE_TYPES:
            raise ConfigError(f"source {i}: type must be one of {', '.join(SOURCE_TYPES)}")
        # The board name becomes part of a URL, so allow only harmless characters.
        if not re.fullmatch(r"[A-Za-z0-9._-]+", s.get("board", "")):
            raise ConfigError(f"source {i}: invalid or missing board name")
    r = cfg.setdefault("rating", {})
    for rule in r.get("title", []) + r.get("text", []):
        if not isinstance(rule.get("words"), list) or not isinstance(rule.get("points"), (int, float)):
            raise ConfigError("every rating rule needs 'words' (a list) and 'points' (a number)")
    return cfg
