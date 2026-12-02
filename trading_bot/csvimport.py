"""Käufe aus einer CSV-Datei einlesen (Rückfall, wenn der Kaufverlauf per Schnittstelle nicht abrufbar ist):
  * Binance „Handelsverlauf“ (Spot): Date(UTC), Pair, Side, Price, Executed, Amount, Fee
  * Eigene Tabellen/Exporte mit Spalten wie Datum, Coin, Art/Side, Menge, Preis, Währung, Wert
Es werden nur KÄUFE übernommen. Die Spalten werden tolerant erkannt; was nicht eindeutig ist, wird übersprungen und gemeldet."""
import calendar
import csv
import datetime as _dt
import io
import re

STABLES = {"USDT", "USDC", "FDUSD", "BUSD", "TUSD", "USD1"}
QUOTES = ("USDT", "USDC", "FDUSD", "BUSD", "TUSD", "EUR", "BTC", "ETH", "BNB", "TRY")
DATE_FORMATS = ("%Y-%m-%d %H:%M:%S", "%d.%m.%Y %H:%M:%S", "%Y-%m-%d %H:%M", "%d.%m.%Y %H:%M", "%d.%m.%Y", "%Y-%m-%d", "%Y/%m/%d %H:%M:%S", "%m/%d/%Y %H:%M:%S")


def _num(x) -> float | None:
    m = re.match(r"^\s*(-?[\d.,]+)", str(x or ""))
    if not m:
        return None
    s = m.group(1)
    if "," in s and "." in s:
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _date(x, utc: bool) -> int | None:
    t = str(x or "").strip()
    for f in DATE_FORMATS:
        try:
            d = _dt.datetime.strptime(t, f)
            return int((calendar.timegm(d.timetuple()) if utc else d.timestamp()) * 1000)
        except ValueError:
            continue
    try:
        return int(_dt.datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def _col(header: list, *names) -> int | None:
    low = [h.strip().lower() for h in header]
    for n in names:
        if n in low:
            return low.index(n)
    return None


def parse(text: str, eur_rate: float | None):
    """(Käufe [{ts, coin, qty, eur, note}], Hinweise). `eur_rate` = USDT je EUR zum Umrechnen von USDT-Preisen."""
    text = text.lstrip("﻿")
    try:
        dialect = csv.Sniffer().sniff(text[:2000], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rd = list(csv.reader(io.StringIO(text), dialect))
    notes, out = [], []
    if not rd:
        return [], ["Die Datei ist leer."]
    header = rd[0]
    i_date = _col(header, "date(utc)", "utc_time", "datum", "date", "time", "timestamp", "zeit")
    i_pair = _col(header, "pair", "market", "symbol", "paar")
    i_coin = _col(header, "coin", "asset", "währung_coin")
    i_side = _col(header, "side", "type", "art", "operation", "seite")
    i_exec = _col(header, "executed", "menge", "qty", "quantity", "filled")
    i_price = _col(header, "price", "preis")
    i_cur = _col(header, "währung", "currency", "quote")
    i_val = _col(header, "wert", "total", "bezahlt", "bezahlt (eur)", "bezahlt_eur", "amount_quote")
    i_amt = _col(header, "amount")
    utc = i_date is not None and header[i_date].strip().lower() in ("date(utc)", "utc_time")
    if i_date is None or i_side is None or i_exec is None or (i_pair is None and i_coin is None):
        return [], ["Die Spalten wurden nicht erkannt. Erwartet werden z. B. „Date(UTC); Pair; Side; Price; Executed; Amount“ (Binance Handelsverlauf) "
                    "oder „Datum; Coin; Art; Menge; Preis; Währung; Wert“."]
    skipped = 0
    for row in rd[1:]:
        if not row or len(row) <= max(i for i in (i_date, i_side, i_exec) if i is not None):
            continue
        side = row[i_side].strip().lower()
        if not (side.startswith("buy") or side.startswith("kauf")):
            continue                                                         # Verkäufe und anderes werden nicht übernommen
        ts, qty = _date(row[i_date], utc), _num(row[i_exec])
        coin, quote = None, None
        if i_pair is not None and row[i_pair].strip():
            pair = row[i_pair].strip().upper().replace("/", "").replace("-", "").replace("_", "")
            for q in QUOTES:
                if pair.endswith(q) and len(pair) > len(q):
                    coin, quote = pair[:-len(q)], q
                    break
        if coin is None and i_coin is not None:
            coin = row[i_coin].strip().upper()
            quote = row[i_cur].strip().upper() if i_cur is not None and len(row) > i_cur else None
        if not ts or not qty or qty <= 0 or not coin:
            skipped += 1
            continue
        total = None                                                         # bezahlter Betrag in der Preis-Währung
        if i_val is not None and len(row) > i_val and _num(row[i_val]) is not None:
            total = _num(row[i_val])
        elif i_pair is not None and i_amt is not None and len(row) > i_amt and _num(row[i_amt]) is not None:
            total = _num(row[i_amt])                                         # Binance: „Amount“ = Betrag in der Quote-Währung
        elif i_price is not None and _num(row[i_price]) is not None:
            total = _num(row[i_price]) * qty
        if total is None:
            skipped += 1
            continue
        if quote == "EUR":
            eur = total
        elif quote in STABLES and eur_rate:
            eur = total / eur_rate
        else:
            skipped += 1                                                     # z. B. BTC-Paar: Euro-Wert unbekannt
            continue
        out.append({"ts": ts, "coin": coin, "qty": qty, "eur": eur, "note": "CSV-Import"})
    if skipped:
        notes.append(f"{skipped} Zeile(n) übersprungen (unklare Werte oder Paare ohne Euro-/Dollar-Bezug, z. B. BTC-Paare).")
    if not out and not notes:
        notes.append("Keine Käufe in der Datei gefunden.")
    return out, notes


def new_only(rows: list, existing: dict) -> list:
    """Entfernt Käufe, die schon (fast identisch) nachgetragen sind."""
    seen = {(c, int(m["ts"] // 60_000), round(m["qty"], 6)) for c, ms in (existing or {}).items() for m in ms}
    return [r for r in rows if (r["coin"].upper(), int(r["ts"] // 60_000), round(r["qty"], 6)) not in seen]
