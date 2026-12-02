"""Zielverteilung: Du legst fest, wie viel Prozent deines Depots in welchem Coin liegen sollen (z. B. „BTC 40; ETH 30; XRP 30“).
Das Programm zeigt die Abweichung und welcher Coin als Nächstes aufgestockt werden sollte – es kauft und verkauft nie selbst."""
import re


def parse(text: str):
    """({COIN: Prozent}, [Fehler]). Format: COIN Prozent, getrennt durch ; oder Zeilenumbruch. Summe höchstens 100."""
    targets, errs = {}, []
    for part in re.split(r"[;\n]+", text or ""):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^([A-Za-z0-9]{2,12})\s+([\d.,]+)\s*%?$", part)
        if not m:
            errs.append(part)
            continue
        pct = float(m.group(2).replace(",", "."))
        if not 0 < pct <= 100:
            errs.append(part)
            continue
        targets[m.group(1).upper()] = pct
    if sum(targets.values()) > 100.0001:
        errs.append(f"Summe {sum(targets.values()):.0f} % (höchstens 100 %)")
    return targets, errs


def plan(advices, targets: dict, eur_rate: float | None, tolerance_pp: float = 5.0, min_eur: float = 5.0):
    """Gibt (Zeilen, nächster Kauf) zurück. Zeile: {coin, current, target, drift, buy_eur, state}.
    state: 'under' (mehr als tolerance unter Ziel), 'over' (mehr als tolerance über Ziel), 'ok'.
    buy_eur: so viel müsstest du zukaufen, damit der Coin sein Ziel erreicht, wenn dieser Betrag zum Depot dazukommt."""
    if not targets or not eur_rate:
        return [], None
    value = {a.symbol[:-4]: a.qty * a.price / eur_rate for a in advices}
    total = sum(value.values())
    rows = []
    for coin in sorted(set(targets) | set(value)):
        v, t = value.get(coin, 0.0), targets.get(coin)
        cur = v / total * 100 if total else 0.0
        if t is None:
            rows.append({"coin": coin, "current": cur, "target": None, "drift": None, "buy_eur": 0.0, "state": "none"})
            continue
        frac = t / 100
        buy = max(0.0, (frac * total - v) / (1 - frac)) if frac < 1 and total >= 0 else 0.0
        drift = cur - t
        state = "under" if drift < -tolerance_pp else "over" if drift > tolerance_pp else "ok"
        rows.append({"coin": coin, "current": cur, "target": t, "drift": drift, "buy_eur": buy, "state": state})
    rows.sort(key=lambda r: (r["drift"] is None, r["drift"] if r["drift"] is not None else 0))      # am stärksten unter Ziel zuerst
    under = [r for r in rows if r["state"] == "under" and r["buy_eur"] >= min_eur]
    return rows, (under[0] if under else None)
