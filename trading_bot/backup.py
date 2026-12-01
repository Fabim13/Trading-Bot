"""Sicherung und Wiederherstellung deiner Daten als ZIP-Datei – OHNE API-Schlüssel und Secret.
Enthalten: Einstellungen, Einstiegspreis-Korrekturen, Ratenpläne, Vorschlags-Bilanz, Kauf-/Verkaufsprotokoll, „Seit letztem Besuch“, Mengen-Verlauf.
Nicht enthalten: Schlüssel, Wächter-Zustand (gehört zu den Aufträgen deines aktuellen Kontos)."""
import json
import os
import zipfile

DATA_FILES = ("holdings.json", "entry_overrides.json", "plans.json", "suggestions.json", "last_seen.json", "supply_history.json", "trades.csv")
NEVER = {"api_key", "api_secret", "telegram_token", "telegram_chat_id"}


def create(path: str, app_dir: str) -> list:
    """Schreibt die Sicherung nach `path`; gibt die enthaltenen Namen zurück."""
    names = []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        sp = os.path.join(app_dir, "settings.json")
        if os.path.isfile(sp):
            try:
                with open(sp, encoding="utf-8") as f:
                    s = json.load(f)
            except (OSError, ValueError):
                s = {}
            s = {k: v for k, v in s.items() if k not in NEVER}
            z.writestr("settings.json", json.dumps(s, ensure_ascii=False, indent=1))
            names.append("settings.json")
        for n in DATA_FILES:
            p = os.path.join(app_dir, "data", n)
            if os.path.isfile(p):
                z.write(p, "data/" + n)
                names.append("data/" + n)
    return names


def restore(path: str, app_dir: str) -> list:
    """Stellt eine Sicherung wieder her. Nur erlaubte Dateinamen; vorhandene Dateien werden vorher als .vorher-Kopie behalten.
    API-Schlüssel und Secret in den aktuellen Einstellungen bleiben unverändert."""
    done = []
    with zipfile.ZipFile(path) as z:
        allowed = {"settings.json"} | {"data/" + n for n in DATA_FILES}
        for name in z.namelist():
            if name not in allowed:
                continue                                           # unbekannte/gefährliche Pfade ignorieren
            raw = z.read(name)
            dest = os.path.join(app_dir, name)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if name == "settings.json":
                try:
                    new = {k: v for k, v in json.loads(raw.decode("utf-8")).items() if k not in NEVER}
                except ValueError:
                    continue
                try:
                    with open(dest, encoding="utf-8") as f:
                        cur = json.load(f)
                except (OSError, ValueError):
                    cur = {}
                for k in NEVER:                                      # Schlüssel des aktuellen Programms behalten
                    if k in cur:
                        new[k] = cur[k]
                raw = json.dumps(new, ensure_ascii=False, indent=1).encode("utf-8")
            if os.path.isfile(dest):
                try:
                    os.replace(dest, dest + ".vorher")
                except OSError:
                    pass
            with open(dest, "wb") as f:
                f.write(raw)
            done.append(name)
    return done
