"""Schutzregeln gegen Panik- und Serienverluste (Idee: Freqtrade „Protections“) – für die KAUFVORSCHLÄGE, nicht für den Wächter:
  * Stopp-Serie:   Lösen mehrere Notfall-Stops in kurzer Zeit aus, gibt es für einige Tage keine Kaufvorschläge.
  * Drawdown-Bremse: Fällt dein Depot (Kursverlauf, Käufe/Verkäufe herausgerechnet) deutlich vom Höchststand, pausieren die Vorschläge.
  * Abkühlzeit:    Ein gerade verkaufter Coin wird einige Tage nicht wieder vorgeschlagen.
Sie verhindern nichts, was du selbst entscheidest – sie halten nur das Programm davon ab, in einer schlechten Phase zum Kaufen zu drängen."""
import csv
import datetime as _dt
from dataclasses import dataclass, field

DAY = 86_400_000


@dataclass
class State:
    pause_reason: str | None = None
    pause_until: int | None = None            # None = solange die Bedingung gilt
    cooldown: dict = field(default_factory=dict)     # Symbol -> Ende der Abkühlzeit (ms)
    rules: list = field(default_factory=list)        # Welche Regel gerade greift (für die Anzeige)


def read_journal(path: str) -> list:
    """Verkäufe aus dem Protokoll des Wächters/manueller Verkäufe: [{ts, symbol, side, reason}]."""
    rows = []
    try:
        with open(path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                try:
                    ts = int(_dt.datetime.strptime(r["time"], "%Y-%m-%d %H:%M:%S").timestamp() * 1000)
                except (KeyError, ValueError, TypeError):
                    continue
                rows.append({"ts": ts, "symbol": r.get("symbol", ""), "side": r.get("side", ""), "reason": r.get("reason", "")})
    except (OSError, UnicodeDecodeError):
        pass
    return rows


def evaluate(cfg, journal: list, series: list, now_ms: int) -> State:
    st = State()
    if not getattr(cfg, "protections_on", False):
        return st
    sells = [r for r in journal if str(r["side"]).upper() == "SELL"]
    # Abkühlzeit
    cd = int(getattr(cfg, "prot_cooldown_days", 0) or 0)
    if cd > 0:
        for r in sells:
            until = r["ts"] + cd * DAY
            if until > now_ms:
                st.cooldown[r["symbol"]] = max(until, st.cooldown.get(r["symbol"], 0))
    # Stopp-Serie
    n = int(getattr(cfg, "prot_stop_count", 0) or 0)
    if n > 0:
        recent = [r for r in sells if "stop" in str(r["reason"]).lower() and now_ms - r["ts"] <= 14 * DAY]
        if len(recent) >= n:
            until = max(r["ts"] for r in recent) + 7 * DAY
            if until > now_ms:
                st.pause_reason = f"{len(recent)} Notfall-Stops in den letzten 14 Tagen – Kaufpause bis {_dt.datetime.fromtimestamp(until / 1000).strftime('%d.%m.%Y')}, damit du nicht in einer schlechten Phase nachkaufst."
                st.pause_until = until
                st.rules.append("stopp-serie")
    # Drawdown-Bremse (aus dem Depot-Index der letzten 30 Tage)
    dd_lim = float(getattr(cfg, "prot_drawdown_pct", 0) or 0)
    if dd_lim > 0 and series:
        win = [s for s in series if now_ms - s[0] <= 30 * DAY] or series[-1:]
        peak, cur = max(s[1] for s in win), series[-1][1]
        dd = (cur / peak - 1) * 100 if peak else 0.0
        if dd <= -dd_lim and st.pause_reason is None:
            st.pause_reason = f"Dein Depot ist in den letzten 30 Tagen um {abs(dd):.0f} % vom Höchststand gefallen (Grenze {dd_lim:.0f} %) – Kaufpause, bis es sich erholt hat."
            st.rules.append("drawdown")
    return st
