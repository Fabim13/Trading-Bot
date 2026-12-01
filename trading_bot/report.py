"""Fehlerbericht ohne Geheimnisse: Version, System, Einstellungen (ohne API-Schlüssel), letzte Protokollzeilen und – falls vorhanden –
der Stand der letzten Aktualisierung. Alles, was wie ein Schlüssel aussieht, wird entfernt. Die Datei bleibt auf deinem PC;
du entscheidest, ob und wem du sie gibst."""
import datetime as _dt
import platform
import re

from .version import VERSION

SECRET_KEYS = {"api_key", "api_secret", "telegram_token", "telegram_chat_id"}
_KEYLIKE = re.compile(r"[A-Za-z0-9+/=_\-]{32,}")


def scrub(text: str) -> str:
    return _KEYLIKE.sub("[entfernt]", str(text))


def build(settings: dict, log_lines=None, snap=None, selfcheck_results=None, now=None) -> str:
    now = now or _dt.datetime.now()
    L = ["Krypto-Assistent – Fehlerbericht", f"Erstellt: {now.strftime('%d.%m.%Y %H:%M:%S')}", f"Version: {VERSION}",
         f"System: {platform.platform()} · Python {platform.python_version()}", ""]
    L.append("== Einstellungen (ohne Schlüssel) ==")
    for k in sorted(settings):
        if k in SECRET_KEYS:
            L.append(f"{k}: {'[gesetzt]' if settings[k] else '[leer]'}")
        else:
            L.append(f"{k}: {scrub(settings[k])}")
    if snap is not None:
        L += ["", "== Letzte Aktualisierung =="]
        L.append(f"Zeit: {_dt.datetime.fromtimestamp(snap.ts).strftime('%d.%m.%Y %H:%M:%S') if snap.ts else '–'}")
        L.append(f"Quelle der Bestände: {scrub(snap.source or '–')}")
        L.append(f"Geprüfte Coins: {snap.scanned} · Vorschläge: {len(snap.suggestions)} · Positionen: {len(snap.advices)}")
        if snap.error:
            L.append(f"Fehler: {scrub(snap.error)}")
        for n in snap.notes[:10]:
            L.append(f"Hinweis: {scrub(n)}")
    if selfcheck_results:
        L += ["", "== Daten-Selbstprüfung =="]
        L += [f"[{lvl}] {name}: {scrub(txt)}" for name, lvl, txt in selfcheck_results]
    L += ["", "== Protokoll (letzte Zeilen) =="]
    L += [scrub(x) for x in (log_lines or [])][-300:] or ["(leer)"]
    return "\n".join(L) + "\n"
