"""Eigene (manuell gekaufte) Positionen. Der Berater kennt sie nur, wenn du sie einträgst."""
import json
import logging
import os
import time
from dataclasses import dataclass

from .logutil import warn_once

log = logging.getLogger("holdings")


def load(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return json.load(f)


def _save(path: str, d: dict):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=2)
    os.replace(tmp, path)


def add(path: str, symbol: str, entry: float, qty: float, ts_ms: int | None = None):
    d = load(path)
    d[symbol.upper()] = {"entry": entry, "qty": qty, "ts": ts_ms or int(time.time() * 1000)}
    _save(path, d)


def remove(path: str, symbol: str) -> dict | None:
    d = load(path)
    h = d.pop(symbol.upper(), None)
    _save(path, d)
    return h


STABLES = {"USDT", "USDC", "FDUSD", "BUSD", "TUSD", "DAI", "USDP", "RLUSD", "USD1", "USDE", "USDS", "USDG", "PYUSD", "XUSD", "UST", "FRAX", "U"}


def cost_basis(trades: list, base: str):
    """Durchschnittlicher Einkaufspreis aus der Trade-Historie (Gebühren in Basiswährung abgezogen,
    Verkäufe reduzieren zum Durchschnittspreis). Gibt (menge, durchschnittspreis, zeit_letzter_kauf_ms)."""
    qty = cost = 0.0
    last_buy = 0
    for t in sorted(trades, key=lambda x: x["time"]):
        q, price = float(t["qty"]), float(t["price"])
        if t["isBuyer"]:
            if t.get("commissionAsset") == base:
                q -= float(t.get("commission", 0))
            qty += q; cost += q * price; last_buy = t["time"]
        elif qty > 0:
            sold = min(q, qty)
            cost -= cost * sold / qty
            qty -= sold
    return (qty, cost / qty if qty > 1e-12 else 0.0, last_buy)


def lots_fifo(trades: list, base: str) -> list:
    """Noch vorhandene Käufe (Lots) nach FIFO: Verkäufe verbrauchen die ältesten Käufe zuerst (wie im deutschen Steuerrecht).
    Gibt [{ts, qty, price}] zurück (Preis in USDT, Gebühren in Basiswährung abgezogen)."""
    lots = []
    for t in sorted(trades, key=lambda x: x["time"]):
        q, price = float(t["qty"]), float(t["price"])
        if t["isBuyer"]:
            if t.get("commissionAsset") == base:
                q -= float(t.get("commission", 0))
            if q > 0:
                lots.append({"ts": int(t["time"]), "qty": q, "price": price})
        else:
            left = q
            while left > 1e-12 and lots:
                take = min(left, lots[0]["qty"])
                lots[0]["qty"] -= take
                left -= take
                if lots[0]["qty"] <= 1e-12:
                    lots.pop(0)
    return lots


@dataclass
class TaxInfo:
    """Steuer-Hinweis (Deutschland, § 23 EStG): Haltefrist je Kauf. Keine Steuerberatung."""
    free_qty: float            # Menge, die schon länger als die Haltefrist gehalten wird (Gewinn steuerfrei)
    young_qty: float           # Menge innerhalb der Frist
    unknown_qty: float         # Menge ohne bekanntes Kaufdatum (Geschenk/Übertrag/Belohnung?)
    next_free_ts: int | None   # ab wann das nächste Lot steuerfrei ist
    all_free_ts: int | None    # ab wann ALLE bekannten Lots steuerfrei sind
    young_gain_eur: float      # Gewinn (+) / Verlust (−) der Menge innerhalb der Frist bei Verkauf jetzt, in EUR (Näherung)
    days: int = 365
    freigrenze_eur: float = 1000.0


def tax_info(lots: list, held_qty: float, price_usdt: float, eur_rate: float | None, now_ms: int, days: int = 365, freigrenze: float = 1000.0):
    if not lots:
        return None
    span = days * 86_400_000
    free = sum(l["qty"] for l in lots if now_ms - l["ts"] >= span)
    young = [l for l in lots if now_ms - l["ts"] < span]
    yq = sum(l["qty"] for l in young)
    gain = sum(l["qty"] * (price_usdt - l["price"]) for l in young)
    gain_eur = gain / eur_rate if eur_rate else gain
    nxt = min((l["ts"] + span for l in young), default=None)
    last = max((l["ts"] + span for l in lots if now_ms - l["ts"] < span), default=None)
    return TaxInfo(free, yq, max(0.0, held_qty - free - yq), nxt, last, gain_eur, days, freigrenze)


def realized(trades: list, base: str, year: int, days: int = 365, details: list | None = None) -> dict:
    """Gewinne/Verluste aus VERKÄUFEN im Kalenderjahr `year` (FIFO). Preise in USDT. Gebühren in USDT werden abgezogen.
    taxable = Anteil, der vor Ablauf der Haltefrist verkauft wurde; free = nach der Frist; unknown_qty = verkaufte Menge ohne bekannten Kauf."""
    import datetime as _dt
    lots, out = [], {"coin": base, "sold_qty": 0.0, "taxable": 0.0, "free": 0.0, "unknown_qty": 0.0}
    span = days * 86_400_000
    for t in sorted(trades, key=lambda x: x["time"]):
        q, price = float(t["qty"]), float(t["price"])
        if t["isBuyer"]:
            if t.get("commissionAsset") == base:
                q -= float(t.get("commission", 0))
            if q > 0:
                lots.append([int(t["time"]), q, price])
            continue
        ts = int(t["time"])
        in_year = _dt.datetime.fromtimestamp(ts / 1000).year == year
        fee = float(t.get("commission", 0) or 0) if t.get("commissionAsset") in _STABLE_USD else 0.0
        left = q
        while left > 1e-12:
            if not lots:
                if in_year:
                    out["unknown_qty"] += left
                break
            take = min(left, lots[0][1])
            if in_year:
                fee_part = fee * take / q if q else 0.0
                gain = take * (price - lots[0][2]) - fee_part
                out["sold_qty"] += take
                out["taxable" if ts - lots[0][0] < span else "free"] += gain
                if details is not None:
                    details.append({"coin": base, "buy_ts": lots[0][0], "sell_ts": ts, "qty": take, "cost": take * lots[0][2],
                                    "proceeds": take * price - fee_part, "gain": gain, "days": (ts - lots[0][0]) / 86_400_000,
                                    "taxable": ts - lots[0][0] < span})
            lots[0][1] -= take
            left -= take
            if lots[0][1] <= 1e-12:
                lots.pop(0)
    return out


def tax_year(client, bases, eur_rate: float, year: int, days: int = 365, freigrenze: float = 1000.0, now_ms: int | None = None, manual: dict | None = None) -> dict:
    """Steuerjahr-Übersicht über alle Coins: realisierte Gewinne innerhalb/außerhalb der Haltefrist in EUR (Näherung) und Freigrenzen-Verbrauch.
    Bekannt sind nur Käufe/Verkäufe, die das Programm findet (Spot-Trades der angegebenen Coins, Karte/Apple Pay, Convert)."""
    hist = purchase_history(client, now_ms)
    coins = set(bases) | set((manual or {}).keys())
    coins |= {p.get("cryptoCurrency") for p in hist.get("fiat", []) if p.get("cryptoCurrency")}
    for t in hist.get("convert", []):
        for a in (t.get("fromAsset"), t.get("toAsset")):
            if a and a not in _STABLE_USD and a != "EUR":
                coins.add(a)
    rows, details = [], []
    for base in sorted(coins):
        trades = []
        try:
            trades += list(client.my_trades(base + "USDT"))
        except Exception as e:
            warn_once(log, "ty-trades-" + base, "%s: Trades nicht abrufbar (Steuerjahr): %s", base, str(e)[:80])
        trades += manual_trades(manual, base, eur_rate)
        try:
            trades += extra_trades(client, base, eur_rate, hist) + other_pair_trades(client, base, eur_rate)
        except Exception as e:
            warn_once(log, "ty-extra", "Zusätzliche Kaufquellen nicht abrufbar (Steuerjahr): %s", str(e)[:80])
        if not trades:
            continue
        det = []
        r = realized(trades, base, year, days, det)
        if r["sold_qty"] or r["unknown_qty"]:
            for x in det:                                                           # in Euro umrechnen (Näherung: heutiger Kurs)
                k = 1 / eur_rate if eur_rate else 1.0
                details.append(dict(x, cost=x["cost"] * k, proceeds=x["proceeds"] * k, gain=x["gain"] * k))
            r["taxable_eur"], r["free_eur"] = (r["taxable"] / eur_rate, r["free"] / eur_rate) if eur_rate else (r["taxable"], r["free"])
            rows.append(r)
    taxable = sum(r["taxable_eur"] for r in rows)
    details.sort(key=lambda x: (x["sell_ts"], x["coin"]))
    return {"year": year, "rows": rows, "details": details, "taxable_eur": taxable, "free_eur": sum(r["free_eur"] for r in rows),
            "unknown": sum(r["unknown_qty"] for r in rows) > 0, "freigrenze": freigrenze, "days": days,
            "over": taxable >= freigrenze, "used_pct": max(0.0, taxable) / freigrenze * 100 if freigrenze else 0.0}


def write_tax_details_csv(path: str, details: list) -> int:
    """Tabelle für die Steuererklärung (Anlage SO – private Veräußerungsgeschäfte): je Verkauf-Teilmenge mit Anschaffungs- und Veräußerungsdatum,
    Kosten, Erlös, Gewinn und Haltedauer. UTF-8 mit BOM, Semikolon, deutsche Zahlen (Excel). Näherung, keine Steuerberatung."""
    import csv
    import datetime as _dt
    num = lambda x: f"{x:.8f}".rstrip("0").rstrip(".").replace(".", ",") or "0"
    eur = lambda x: f"{x:.2f}".replace(".", ",")
    d_ = lambda ts: _dt.datetime.fromtimestamp(ts / 1000).strftime("%d.%m.%Y")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Coin", "Anschaffungsdatum", "Veräußerungsdatum", "Menge", "Anschaffungskosten (EUR)", "Veräußerungserlös (EUR)", "Gewinn/Verlust (EUR)", "Haltedauer (Tage)", "Innerhalb der Haltefrist (steuerpflichtig)"])
        for x in details:
            w.writerow([x["coin"], d_(x["buy_ts"]), d_(x["sell_ts"]), num(x["qty"]), eur(x["cost"]), eur(x["proceeds"]), eur(x["gain"]), f"{x['days']:.0f}", "Ja" if x["taxable"] else "Nein"])
        w.writerow([])
        w.writerow(["Hinweis", "Näherung: Euro-Werte mit dem heutigen Kurs aus USDT umgerechnet; nur Käufe/Verkäufe, die das Programm kennt; FIFO. Keine Steuerberatung."])
    return len(details)


def tax_year_text(d: dict) -> list:
    """[(Stufe, Satz)] – die Zusammenfassung in einfachen Sätzen."""
    t, lim = d["taxable_eur"], d["freigrenze"]
    if not d["rows"]:
        return [("info", f"Für {d['year']} wurden keine Verkäufe gefunden.")]
    out = []
    if d["over"]:
        out.append(("neg", f"Gewinne innerhalb der Haltefrist: ca. {t:,.0f} € – das liegt über der Freigrenze von {lim:,.0f} €. Dann ist der GANZE Betrag steuerpflichtig."))
    else:
        out.append(("pos" if t <= 0 else "warn", f"Gewinne innerhalb der Haltefrist: ca. {t:,.0f} € von {lim:,.0f} € Freigrenze genutzt ({d['used_pct']:.0f} %). Bleibst du darunter, sind sie steuerfrei."))
    out.append(("info", f"Gewinne nach Ablauf der Haltefrist ({d['days']} Tage): ca. {d['free_eur']:,.0f} € – steuerfrei."))
    if d["unknown"]:
        out.append(("warn", "Bei manchen Verkäufen ist der Kaufpreis unbekannt (z. B. Geschenk, Übertrag, Belohnung oder Käufe, die das Programm nicht findet) – diese Mengen fehlen hier."))
    out.append(("info", "Näherung: Euro-Werte werden mit dem heutigen Kurs umgerechnet; Gewinne und Verluste innerhalb der Frist werden verrechnet. Staking-/Zinserträge und Gewinne aus anderen Quellen fehlen. Keine Steuerberatung."))
    return out


def tax_summary(t, now_ms: int):
    """(Überschrift, Stufe 'ok'|'warn', Detail) für die Anzeige – oder None."""
    if t is None:
        return None
    import datetime as _dt
    fmt = lambda ts: _dt.datetime.fromtimestamp(ts / 1000).strftime("%d.%m.%Y")
    total = t.free_qty + t.young_qty + t.unknown_qty
    if t.young_qty <= 1e-12:
        head, level = ("Haltefrist abgelaufen – Gewinn steuerfrei" if t.free_qty > 0 else "Kaufdatum unbekannt"), ("ok" if t.free_qty > 0 else "warn")
        detail = ""
    else:
        days_left = max(0, int((t.next_free_ts - now_ms) / 86_400_000) + 1) if t.next_free_ts else 0
        if t.free_qty > 0 and total > 0:
            head = f"{t.free_qty / total * 100:.0f} % der Menge steuerfrei – Rest ab {fmt(t.all_free_ts)}"
        else:
            head = f"Steuerfrei ab {fmt(t.next_free_ts)}" + (f" (noch {days_left} Tage)" if t.next_free_ts == t.all_free_ts else f" – komplett ab {fmt(t.all_free_ts)}")
        level = "warn"
        if t.young_gain_eur > 0:
            detail = (f"Verkauf jetzt: Gewinn der Menge innerhalb der Frist ca. +{t.young_gain_eur:,.0f} € steuerpflichtig, falls deine Gewinne im Jahr über der "
                      f"Freigrenze von {t.freigrenze_eur:,.0f} € liegen (Freigrenze: bei Überschreitung ist der GANZE Betrag steuerpflichtig).")
        else:
            detail = f"Verkauf jetzt: Verlust der Menge innerhalb der Frist ca. {t.young_gain_eur:,.0f} € (kann Gewinne desselben Jahres mindern)."
    if total > 0 and t.unknown_qty / total > 0.02:
        detail = (detail + " " if detail else "") + f"Für {t.unknown_qty / total * 100:.0f} % der Menge ist das Kaufdatum unbekannt (Geschenk/Übertrag/Belohnung?) – dort prüfe die Frist selbst."
    return head, level, detail + (" Keine Steuerberatung." if detail else "")


_HIST: dict = {}                       # Zwischenspeicher: Kauf-/Convert-Verlauf je Client (1 Stunde)
_STABLE_USD = {"USDT", "USDC", "FDUSD", "BUSD", "TUSD", "USD1"}


def purchase_history(client, now_ms: int | None = None, ttl: int = 3600) -> dict:
    """Käufe, die NICHT in myTrades stehen: Karte/Apple Pay (fiat/payments) und Convert. Jede Quelle ist optional (Fehler -> leer)."""
    key = id(client)
    hit = _HIST.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    now = now_ms or int(time.time() * 1000)
    day = 86_400_000
    fiat, conv = [], []
    f = getattr(client, "fiat_buys", None)
    if f:
        for k in range(8):                                   # ca. 2 Jahre in 90-Tage-Fenstern
            try:
                fiat += f(now - (k + 1) * 90 * day, now - k * 90 * day)
            except Exception:
                break
    g = getattr(client, "convert_trades", None)
    if g:
        for k in range(12):                                  # 12 Monate in 30-Tage-Fenstern
            try:
                conv += g(now - (k + 1) * 30 * day, now - k * 30 * day)
            except Exception:
                break
    seen, uniq = set(), []                                   # Fenster-Grenzen können einen Eintrag doppelt liefern
    for x in fiat:
        k = ("f", x.get("orderNo") or id(x))
        if k not in seen:
            seen.add(k); uniq.append(x)
    fiat = uniq
    seen, uniq = set(), []
    for x in conv:
        k = ("c", x.get("orderId") or x.get("quoteId") or id(x))
        if k not in seen:
            seen.add(k); uniq.append(x)
    res = {"fiat": fiat, "convert": uniq}
    _HIST[key] = (time.time(), res)
    return res


def extra_trades(client, asset: str, eurusdt: float, hist: dict) -> list:
    """Wandelt Karten-/Apple-Pay-Käufe und Convert in Trades mit Preis in USDT um (Format wie myTrades).
    Kosten inkl. Gebühr (bezahlter Betrag / erhaltene Menge). EUR -> USDT mit dem aktuellen Kurs (Näherung)."""
    out = []
    for p in hist.get("fiat", []):
        try:
            if p.get("cryptoCurrency") != asset or str(p.get("status", "")).lower() != "completed":
                continue
            src, got, cur = float(p["sourceAmount"]), float(p["obtainAmount"]), p.get("fiatCurrency", "")
            rate = 1.0 if cur in _STABLE_USD else eurusdt if cur == "EUR" else None
            if rate and got > 0:
                out.append({"time": int(p.get("createTime", 0)), "qty": got, "price": src * rate / got, "isBuyer": True})
        except (TypeError, ValueError, KeyError):
            continue
    for t in hist.get("convert", []):
        try:
            if str(t.get("orderStatus", "")).upper() != "SUCCESS":
                continue
            fa, ta, fm, tm = t["fromAsset"], t["toAsset"], float(t["fromAmount"]), float(t["toAmount"])
            if ta == asset and tm > 0:                       # Kauf
                rate = 1.0 if fa in _STABLE_USD else eurusdt if fa == "EUR" else None
                if rate:
                    out.append({"time": int(t.get("createTime", 0)), "qty": tm, "price": fm * rate / tm, "isBuyer": True})
            elif fa == asset and fm > 0:                     # Verkauf der Menge (verringert die Menge, nicht den Durchschnitt)
                rate = 1.0 if ta in _STABLE_USD else eurusdt if ta == "EUR" else None
                if rate:
                    out.append({"time": int(t.get("createTime", 0)), "qty": fm, "price": tm * rate / fm, "isBuyer": False})
        except (TypeError, ValueError, KeyError):
            continue
    return out


def other_pair_trades(client, asset: str, eurusdt: float) -> list:
    """Käufe über EUR-/USDC-/FDUSD-Paare (z. B. XRP/EUR), umgerechnet in USDT-Preise."""
    out = []
    for quote, rate in (("EUR", eurusdt), ("USDC", 1.0), ("FDUSD", 1.0)):
        if not rate:
            continue
        try:
            for t in client.my_trades(asset + quote):
                out.append(dict(t, price=float(t["price"]) * rate, commissionAsset=t.get("commissionAsset")))
        except Exception:
            continue                                         # Paar existiert nicht / keine Trades
    return out


STATUS_TEXT = {
    "ok": "wird überwacht",
    "stable": "Stablecoin (Guthaben, keine Position)",
    "ignored": "ignoriert (Einstellung „Nie anfassen“)",
    "dust": "Staub – unter dem Mindestwert",
    "nopair": "kein USDT-Handelspaar bei Binance",
}


def account_rows(client, ignore: set, min_value_usdt: float = 5.0):
    """Liest ALLE Bestände (Spot, Earn-Token `LD…`, Funding-Wallet) und ordnet jedem einen Status zu – so ist
    nachvollziehbar, warum ein Coin angezeigt oder übersprungen wird. Gibt (zeilen, preise, guthaben_in_usdt)."""
    bal, prices = client.balances(), client.all_prices()
    funding = {}
    try:
        funding = client.funding_balances()          # Funding-Wallet (z. B. P2P/Pay) – optional, Fehler werden ignoriert
    except Exception:
        funding = {}
    parts: dict = {}
    for asset, qty in bal.items():
        base, kind = asset, "spot"
        if asset + "USDT" not in prices and asset.startswith("LD") and asset[2:] + "USDT" in prices:
            base, kind = asset[2:], "earn"           # Binance Earn (flexibel): LDXRP = XRP im Earn-Produkt
        parts.setdefault(base, {"spot": 0.0, "earn": 0.0, "funding": 0.0})[kind] += qty
    for asset, qty in funding.items():
        parts.setdefault(asset, {"spot": 0.0, "earn": 0.0, "funding": 0.0})["funding"] += qty
    skip = {a.upper() for a in ignore}
    rows = []
    for asset, p in parts.items():
        qty = sum(p.values())
        price = prices.get(asset + "USDT")
        value = qty * price if price else 0.0
        if asset in STABLES or asset == "EUR":
            status = "stable"
        elif asset in skip:
            status = "ignored"
        elif not price:
            status = "nopair"
        elif value < min_value_usdt:
            status = "dust"
        else:
            status = "ok"
        rows.append({"asset": asset, "qty": qty, "spot": p["spot"], "earn": p["earn"], "funding": p["funding"],
                     "value_usdt": value, "status": status})
    cash = bal.get("USDT", 0.0) + bal.get("EUR", 0.0) * prices.get("EURUSDT", 0.0) + funding.get("EUR", 0.0) * prices.get("EURUSDT", 0.0)
    return sorted(rows, key=lambda r: -r["value_usdt"]), prices, cash


def _override_path(holdings_file: str) -> str:
    return os.path.join(os.path.dirname(holdings_file) or ".", "entry_overrides.json")


def overrides(holdings_file: str) -> dict:
    """Von dir korrigierte Einstiegspreise (z. B. bei Convert-/Apple-Pay-Käufen, die in der Trade-Historie fehlen)."""
    return load(_override_path(holdings_file))


def set_override(holdings_file: str, symbol: str, price: float | None):
    d = overrides(holdings_file)
    if price is None:
        d.pop(symbol.upper(), None)
    else:
        d[symbol.upper()] = float(price)
    _save(_override_path(holdings_file), d)


def _manual_path(holdings_file: str) -> str:
    return os.path.join(os.path.dirname(holdings_file) or ".", "manual_buys.json")


def manual_buys(holdings_file: str) -> dict:
    """Von dir nachgetragene Käufe (z. B. Geschenk, Übertrag, alter Kauf, der nicht gefunden wird): {Coin: [{ts, qty, eur, note}]}."""
    try:
        with open(_manual_path(holdings_file), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def add_manual_buy(holdings_file: str, coin: str, ts_ms: int, qty: float, eur_paid: float, note: str = "") -> None:
    if qty <= 0 or eur_paid < 0:
        raise ValueError("Menge muss größer als 0 sein, der Betrag darf nicht negativ sein.")
    d = manual_buys(holdings_file)
    d.setdefault(coin.upper(), []).append({"ts": int(ts_ms), "qty": float(qty), "eur": float(eur_paid), "note": str(note)[:80]})
    d[coin.upper()].sort(key=lambda x: x["ts"])
    _save(_manual_path(holdings_file), d)


def remove_manual_buy(holdings_file: str, coin: str, index: int) -> bool:
    d = manual_buys(holdings_file)
    rows = d.get(coin.upper(), [])
    if not 0 <= index < len(rows):
        return False
    rows.pop(index)
    if not rows:
        d.pop(coin.upper(), None)
    _save(_manual_path(holdings_file), d)
    return True


def manual_trades(manual: dict | None, asset: str, eur_rate: float) -> list:
    """Nachgetragene Käufe als Trades (Preis in USDT, Format wie myTrades)."""
    out = []
    for m in (manual or {}).get(asset.upper(), []):
        try:
            if m["qty"] > 0:
                out.append({"time": int(m["ts"]), "qty": float(m["qty"]), "price": float(m["eur"]) * (eur_rate or 0.0) / float(m["qty"]), "isBuyer": True})
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            continue
    return out


def from_exchange(client, ignore: set, min_value_usdt: float = 5.0, rows_out: list | None = None, entry_overrides: dict | None = None, manual: dict | None = None):
    """Liest die Bestände direkt von Binance (read-only Key). Gibt (holdings, guthaben_in_usdt (USDT + EUR), hinweise)."""
    rows, prices, usdt = account_rows(client, ignore, min_value_usdt)
    if rows_out is not None:
        rows_out[:] = rows
    notes, out = [], {}
    for r in rows:
        if r["status"] == "nopair":
            notes.append(f"{r['asset']}: kein USDT-Handelspaar – übersprungen")
        if r["status"] != "ok":
            continue
        asset, sym = r["asset"], r["asset"] + "USDT"
        price = prices[sym]
        trades = []
        try:
            trades = list(client.my_trades(sym))
        except Exception as e:
            warn_once(log, "trades-" + sym, "%s: Trade-Verlauf nicht abrufbar (%s) – Einstiegspreis evtl. nur geschätzt.", sym, str(e)[:80])
        eur = prices.get("EURUSDT", 0.0)
        trades += manual_trades(manual, asset, prices.get("EURUSDT", 0.0))          # von dir nachgetragene Käufe
        try:                                                           # auch bei von dir eingetragenem Preis: Kaufdaten für die Haltefrist
            trades += extra_trades(client, asset, eur, purchase_history(client))
            trades += other_pair_trades(client, asset, eur)
        except Exception as e:
            warn_once(log, "extra-" + asset, "%s: Karten-/Convert-Verlauf nicht abrufbar (%s) – Kaufdatum/Einstieg evtl. unvollständig.", asset, str(e)[:80])
        try:
            lots = lots_fifo(trades, asset)
        except Exception:
            lots = []
        try:
            q, avg, last_buy = cost_basis(trades, asset)
        except Exception:
            q, avg, last_buy = 0.0, 0.0, 0
        if entry_overrides and sym in entry_overrides:
            avg = entry_overrides[sym]                                   # von dir eingetragen -> hat Vorrang
            last_buy = last_buy or int(time.time() * 1000)
        elif avg <= 0 or q <= 0:
            avg, last_buy = price, int(time.time() * 1000)
            notes.append(f"{asset}: Einkaufspreis unbekannt (weder in Trades noch in Apple-Pay-/Karten-Käufen oder Convert gefunden) – aktueller Kurs als Einstieg angenommen. Du kannst ihn unter Positionen korrigieren.")
        if r["earn"] > 0 or r["funding"] > 0:
            where = ", ".join(x for x, v in (("Earn", r["earn"]), ("Funding-Wallet", r["funding"])) if v > 0)
            notes.append(f"{asset}: Teil des Bestands liegt in {where} – für Stop/Verkauf ins Spot-Wallet übertragen")
        if avg > 0 and q > 0 and not (entry_overrides and sym in entry_overrides):
            cover = min(1.0, q / r["qty"]) if r["qty"] > 0 else 1.0
            if cover < 0.8:
                notes.append(f"{asset}: Einstiegspreis stammt nur aus {cover * 100:.0f} % deiner Menge (Rest: Geschenk/Übertrag/Belohnung?) – bei Bedarf unter Positionen korrigieren.")
        out[sym] = {"entry": avg, "qty": r["qty"], "spot_qty": r["spot"], "ts": last_buy, "source": "binance", "lots": lots}
    return out, usdt, notes
