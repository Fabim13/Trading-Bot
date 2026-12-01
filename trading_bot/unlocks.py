"""Token-Freischaltungen (Unlocks): Ein kostenloser, verlässlicher Datenfeed mit Terminen existiert nicht (DefiLlama: nur Bezahl-API, HTTP 402).
Darum zwei ehrliche Wege:
  1) Eigene Liste in den Einstellungen („SUI 15.12.2026 4; ARB 16.03.2027 2.1“) – Termine siehe z. B. defillama.com/unlocks/calendar oder tokenomist.ai.
     Das Programm warnt dann rechtzeitig auf Karten und in der Positionsliste.
  2) Beobachtetes Mengenwachstum: Aus CoinGecko wird die Umlaufmenge bei jedem Lauf gespeichert; wächst sie deutlich, steht eine Warnung dabei.
Beides sind nur Hinweise (keine Kursprognose, keine Sperre)."""
import datetime as _dt
import json
import os
import re

from .news import NewsItem


def parse(text: str):
    """(Einträge, Fehler). Format je Eintrag: COIN DATUM [PROZENT] – getrennt durch ; oder Zeilenumbruch. Datum TT.MM.JJJJ oder JJJJ-MM-TT."""
    items, errs = [], []
    for part in re.split(r"[;\n]+", text or ""):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^([A-Za-z0-9]{2,12})\s+(\d{1,2}\.\d{1,2}\.\d{4}|\d{4}-\d{2}-\d{2})(?:\s+([\d.,]+)\s*%?)?$", part)
        if not m:
            errs.append(part)
            continue
        try:
            d = m.group(2)
            dt = _dt.datetime.strptime(d, "%d.%m.%Y" if "." in d else "%Y-%m-%d")
        except ValueError:
            errs.append(part)
            continue
        pct = float(m.group(3).replace(",", ".")) if m.group(3) else None
        items.append({"coin": m.group(1).upper(), "ts": int(dt.timestamp() * 1000), "pct": pct})
    return items, errs


def warnings(items: list, base: str, now_ms: int, days: int = 30) -> list:
    """NewsItem-Warnungen für Freischaltungen von `base` in den nächsten `days` Tagen (oder gerade erst vor 2 Tagen)."""
    out = []
    for u in items:
        if u["coin"] != base.upper():
            continue
        left = (u["ts"] - now_ms) / 86_400_000
        if -2 <= left <= days:
            when = _dt.datetime.fromtimestamp(u["ts"] / 1000).strftime("%d.%m.%Y")
            how = "heute" if -1 < left < 1 else f"in {int(round(left))} Tagen" if left >= 1 else "vor Kurzem"
            share = f" (ca. {u['pct']:g} % der Umlaufmenge)" if u.get("pct") else ""
            out.append(NewsItem("warn", "unlock", f"Token-Freischaltung am {when}", "Eigene Liste", ts=u["ts"],
                                text=f"Token-Freischaltung {how}{share} – zusätzliche Coins können auf den Markt kommen"))
    return out


class SupplyHistory:
    """Merkt sich die Umlaufmenge je Coin (höchstens ein Eintrag je ~20 Stunden) und meldet das beobachtete Wachstum."""
    def __init__(self, path: str):
        self.path = path
        try:
            with open(path, encoding="utf-8") as f:
                self.d = json.load(f)
        except (OSError, ValueError):
            self.d = {}
        self.dirty = False

    def record(self, base: str, circulating: float | None, now_ms: int) -> None:
        if not circulating:
            return
        rows = self.d.setdefault(base.upper(), [])
        if not rows or now_ms - rows[-1][0] >= 20 * 3_600_000:
            rows.append([int(now_ms), float(circulating)])
            del rows[:-400]
            self.dirty = True

    def growth(self, base: str, now_ms: int, days: int = 30, min_days: int = 14):
        """(Wachstum in %, Zeitraum in Tagen) oder None, wenn die Beobachtung noch zu kurz ist."""
        rows = self.d.get(base.upper()) or []
        if len(rows) < 2:
            return None
        ref = next((r for r in rows if now_ms - r[0] <= days * 86_400_000), rows[0])
        span = (rows[-1][0] - ref[0]) / 86_400_000
        if span < min_days or ref[1] <= 0:
            return None
        return (rows[-1][1] / ref[1] - 1) * 100, span

    def save(self) -> None:
        if not self.dirty:
            return
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.d, f)
            os.replace(tmp, self.path)
            self.dirty = False
        except OSError:
            pass
