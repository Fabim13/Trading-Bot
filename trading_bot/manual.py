"""Manueller Verkauf auf ausdrücklichen Klick des Nutzers ("Jetzt verkaufen"). Kauft nie.

Ablauf: API-Key prüfen (keine Auszahlungsrechte) -> Bestand lesen -> vorhandenen Stop-/Ziel-Auftrag des Wächters
abbrechen -> freie Menge per Marktorder verkaufen -> im Journal vermerken -> Schutz-Eintrag des Wächters entfernen."""
import json
import os
from dataclasses import dataclass

from . import holdings as hold
from .client import BinanceError
from .journal import log_trade
from .fmt import price as price_fmt, qty as qty_fmt


@dataclass
class SellResult:
    ok: bool
    message: str
    qty: float = 0.0
    price: float = 0.0
    pnl: float = 0.0


def load_state(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(path: str, state: dict) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, path)


def sell_all(client, cfg, symbol: str, state: dict) -> SellResult:
    """Verkauft den kompletten Spot-Bestand von `symbol` zum Marktpreis. `state` = Schutz-Einträge des Wächters
    (wird bei Erfolg um `symbol` bereinigt – Speichern übernimmt der Aufrufer)."""
    symbol = symbol.upper()
    base = symbol[:-4] if symbol.endswith("USDT") else symbol
    if not (getattr(client, "api_key", "") and getattr(client, "api_secret", "")):
        return SellResult(False, "Kein API-Key eingetragen. Für „Jetzt verkaufen“ braucht der Key das Recht „Spot-Handel“.")
    if cfg.require_no_withdrawal_key:
        w = client.withdrawals_enabled()
        if w is None or w:
            return SellResult(False, "API-Key unsicher: Er erlaubt Auszahlungen oder die Rechte sind nicht prüfbar. Erstelle einen Key nur mit „Lesen“ + „Spot-Handel“.")
    try:
        held, _, _ = hold.from_exchange(client, set(), 0.0, None, hold.overrides(cfg.holdings_file), hold.manual_buys(cfg.holdings_file))   # "Nie anfassen" gilt nicht: du verkaufst bewusst
    except BinanceError as e:
        return SellResult(False, f"Konto konnte nicht gelesen werden: {str(e)[:160]}")
    h = held.get(symbol)
    if not h:
        return SellResult(False, f"Kein Bestand von {base} im Konto gefunden (evtl. schon verkauft).")
    oco = (state.get(symbol) or {}).get("oco_id")
    if oco:                                                   # Stop-/Ziel-Auftrag des Wächters bindet die Coins -> zuerst abbrechen
        try:
            client.cancel_oco(symbol, oco)
        except BinanceError:
            pass                                              # evtl. schon ausgeführt/abgebrochen – die freie Menge entscheidet unten
    try:
        free = client.free_asset(base)
        qty = client.round_qty(symbol, free)
        price = client.price(symbol)
        if qty <= 0:
            where = "Earn/Funding-Wallet" if h.get("spot_qty", h["qty"]) < h["qty"] * 0.99 else "einem anderen offenen Auftrag"
            return SellResult(False, f"Keine freie {base}-Menge im Spot-Wallet. Die Coins liegen im {where} bzw. sind gebunden – "
                                     "in Binance prüfen (Offene Aufträge abbrechen / ins Spot-Wallet übertragen).")
        if qty * price < client.min_notional(symbol):
            return SellResult(False, f"Menge zu klein für eine Marktorder (unter dem Binance-Minimum von ca. {client.min_notional(symbol):.0f} USDT).")
        o = client.market_sell(symbol, qty)
    except BinanceError as e:
        return SellResult(False, f"Binance hat den Verkauf abgelehnt: {str(e)[:200]}")
    eq = float(o["executedQty"])
    avg = float(o["cummulativeQuoteQty"]) / eq if eq else price
    pnl = (avg - h["entry"]) * eq
    log_trade(cfg.journal_file, symbol, "SELL", eq, avg, "Manueller Verkauf (Programm)", pnl)
    state.pop(symbol, None)
    return SellResult(True, f"{qty_fmt(eq)} {base} verkauft zu {price_fmt(avg)} USDT (Ergebnis {pnl:+.2f} USDT).", eq, avg, pnl)
