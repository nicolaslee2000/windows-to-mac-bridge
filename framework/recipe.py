"""Read-only loader for per-app Sikarugir recipes."""
import json
import re
from dataclasses import dataclass
from pathlib import Path

from framework.core import BridgeError
from framework.sikarugir import Sikarugir

_NAME = r"[A-Za-z0-9][A-Za-z0-9 ()_-]{0,63}"
_PART = r"[A-Za-z0-9][A-Za-z0-9 _-]{0,63}"
_RULES = {
    "slug": r"[a-z0-9]+(?:-[a-z0-9]+)*",
    "name": _NAME,
    "wrapper": _NAME + r"\.app",
    "identifier_prefix": r"[A-Za-z][A-Za-z0-9]*(?:\.[A-Za-z][A-Za-z0-9]*)+",
    "version": r"[0-9A-Za-z][0-9A-Za-z._-]{0,31}",
    "data_dir": _PART + "(?:/" + _PART + ")*",
    "program": r".+",  # fully validated by Sikarugir._edits
}


@dataclass(frozen=True)
class Recipe:
    slug: str
    name: str
    wrapper: str
    identifier_prefix: str
    version: str
    data_dir: str
    program: str
    roles: dict

    def runtime(self, home):
        home = Path(home)
        return Sikarugir(home / "Applications/Sikarugir" / self.wrapper / "Contents",
                         self.identifier_prefix,
                         home / "Library/Application Support" / self.data_dir)


def _pairs(items):
    out = {}
    for key, value in items:
        if key in out:
            raise BridgeError(f"Duplicate key {key!r} in recipe.")
        out[key] = value
    return out


def _constant(name):
    raise BridgeError(f"Invalid JSON constant {name}.")


def load_recipe(root, slug):
    """Load and validate root/apps/<slug>/recipe.json without modifying anything."""
    if not isinstance(root, Path) or not isinstance(slug, str) or not re.fullmatch(_RULES["slug"], slug):
        raise BridgeError("Invalid recipe root or slug.")
    folder = root / "apps" / slug
    path = folder / "recipe.json"
    if any(p.is_symlink() for p in (folder.parent, folder, path)) or not path.is_file():
        raise BridgeError("Recipe must be a regular file in real folders.")
    try:
        raw = json.loads(path.read_bytes().decode("utf-8"),
                         object_pairs_hook=_pairs, parse_constant=_constant)
    except BridgeError:
        raise
    except (OSError, ValueError, RecursionError) as exc:
        raise BridgeError(f"Unreadable recipe: {exc}") from exc
    if not isinstance(raw, dict) or set(raw) != set(_RULES) | {"roles"}:
        raise BridgeError("Recipe must be an object with exactly the expected fields.")
    for key, rule in _RULES.items():
        if not isinstance(raw[key], str) or not re.fullmatch(rule, raw[key]):
            raise BridgeError(f"Invalid recipe field {key!r}.")
    if raw["slug"] != slug:
        raise BridgeError("Recipe slug does not match its folder.")
    Sikarugir._edits(raw["program"], (), {})
    roles = raw["roles"]
    if not isinstance(roles, dict) or not roles or any(
            not re.fullmatch(r"[a-z0-9_-]+\.exe", k) or not isinstance(v, str)
            or not re.fullmatch(r"[a-z0-9]+", v) for k, v in roles.items()):
        raise BridgeError("Invalid recipe roles.")
    return Recipe(**raw)
