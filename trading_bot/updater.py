"""Hinweis auf neue Programmversionen: vergleicht die eigene Version mit dem neuesten GitHub-Release (öffentlich, ohne Anmeldung).
Es wird NICHTS heruntergeladen oder installiert – nur ein Hinweis mit Link. Ohne Internet passiert nichts."""
import re

import requests

from .version import REPO, VERSION


def _parse(v: str):
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)", str(v).strip())
    return tuple(int(x) for x in m.groups()) if m else None


def newer(latest: str, current: str = VERSION) -> bool:
    a, b = _parse(latest), _parse(current)
    return bool(a and b and a > b)


def check(timeout: int = 8, session=None):
    """(neue Version, Link) oder None, wenn aktuell / nicht erreichbar."""
    s = session or requests
    try:
        r = s.get(f"https://api.github.com/repos/{REPO}/releases/latest", timeout=timeout,
                  headers={"User-Agent": "KryptoAssistent", "Accept": "application/vnd.github+json"})
        r.raise_for_status()
        j = r.json()
        tag = str(j.get("tag_name", ""))
        if newer(tag):
            return tag.lstrip("v"), j.get("html_url") or f"https://github.com/{REPO}/releases/latest"
    except Exception:
        pass
    return None
