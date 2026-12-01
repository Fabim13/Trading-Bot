"""Eigene (manuell gekaufte) Positionen. Der Berater kennt sie nur, wenn du sie einträgst."""
import json
import os
import time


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


def from_exchange(client, ignore: set, min_value_usdt: float = 5.0, rows_out: list | None = None, entry_overrides: dict | None = None):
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
        except Exception:
            pass
        if not (entry_overrides and sym in entry_overrides):          # nur nötig, wenn du den Preis nicht selbst eingetragen hast
            eur = prices.get("EURUSDT", 0.0)
            try:
                trades += extra_trades(client, asset, eur, purchase_history(client))
                trades += other_pair_trades(client, asset, eur)
            except Exception:
                pass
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
        out[sym] = {"entry": avg, "qty": r["qty"], "spot_qty": r["spot"], "ts": last_buy, "source": "binance"}
    return out, usdt, notes
