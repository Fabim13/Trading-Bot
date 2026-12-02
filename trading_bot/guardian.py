"""Wächter: überwacht die Coins auf deinem Binance-Konto, die DU gekauft hast.

- KAUFT NIE (im Code gibt es keine Kauf-Funktion).
- Sichert jede Position mit einem OCO-Auftrag (Stop-Loss + Take-Profit) direkt bei Binance ab –
  wirkt auch, wenn der PC aus ist. Der Stop wird bei jedem Lauf nachgezogen (Trailing).
- Verkauft per Marktorder bei Verkaufssignal (abschaltbar: AUTO_SELL_ON_SIGNAL=false).
- DRY_RUN=true (Standard): zeigt nur, was er tun würde.
"""
import json
import logging
import os
import time
from dataclasses import dataclass

from . import holdings as hold
from .client import BinanceClient, BinanceError
from .config import Config
from .journal import log_trade
from .risk import Position, effective_cfg, stop_level
from .strategy import analyze
from .fmt import price as price_fmt, qty as qty_fmt

log = logging.getLogger("guardian")


def now_ms() -> int:
    return int(time.time() * 1000)


@dataclass
class Levels:
    stop: float
    tp: float
    emergency: bool   # True = Stop lag schon über dem Kurs (Einstieg lange her) -> Notfall-Stop vom aktuellen Kurs


def compute_levels(pos: Position, price: float, cfg: Config) -> Levels:
    stop = stop_level(pos, cfg.stop_loss_pct, cfg.trailing_stop_pct)
    tp = pos.entry * (1 + cfg.take_profit_pct / 100)
    emergency = False
    if stop >= price * 0.999:                      # Börse würde den Stop sofort auslösen/ablehnen
        stop, emergency = price * (1 - cfg.stop_loss_pct / 100), True
    if tp <= price * 1.005:
        tp = price * (1 + cfg.take_profit_pct / 100)
    return Levels(stop, tp, emergency)


class Guardian:
    def __init__(self, cfg: Config, client: BinanceClient | None = None):
        self.cfg = cfg
        self.client = client or BinanceClient(cfg.api_key, cfg.api_secret, cfg.use_testnet)
        self.state: dict = {}
        self.unprotected: set = set()          # Positionen, für die der Schutzauftrag nicht (mehr) gesetzt werden konnte
        if os.path.exists(cfg.state_file):
            with open(cfg.state_file) as f:
                self.state = json.load(f)

    def _save(self):
        os.makedirs(os.path.dirname(self.cfg.state_file) or ".", exist_ok=True)
        tmp = self.cfg.state_file + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.state, f, indent=2)
        os.replace(tmp, self.cfg.state_file)

    def say(self, msg: str):
        log.info(msg)

    # ---- Hauptlauf ----
    def run_once(self):
        c = self.cfg
        if os.path.exists(c.stop_file):
            log.warning("STOP-Datei vorhanden – Wächter pausiert (keine Orders).")
            return
        held, _usdt, notes = hold.from_exchange(self.client, set(c.ignore_assets), c.min_holding_usdt, None, hold.overrides(c.holdings_file), hold.manual_buys(c.holdings_file))
        for n in notes:
            log.info("Hinweis: %s", n)
        self.unprotected &= set(held)                             # verkaufte Coins sind nicht mehr „ungeschützt“
        for sym in [s for s in self.state if s not in held]:      # du hast manuell verkauft
            st = self.state.pop(sym)
            if st.get("oco_id") and not c.dry_run:
                try:
                    self.client.cancel_oco(sym, st["oco_id"])
                except BinanceError:
                    pass
            log.info("%s nicht mehr im Bestand – Schutz-Eintrag entfernt.", sym)
        for sym, h in held.items():
            try:
                self._manage(sym, h)
            except BinanceError as e:
                log.error("%s: Binance-Fehler: %s", sym, e)
        self._save()

    # ---- Einzelposition ----
    def _manage(self, sym: str, h: dict):
        c = self.cfg
        st = self.state.get(sym)
        df = self.client.klines(sym, c.interval, 250)
        price = self.client.ticker_24h(sym)["price"]
        since = st["last_check"] if st else h["ts"]
        pos = Position(sym, h["qty"], h["entry"], max(st["high"] if st else h["entry"], h["entry"]))
        newer = df[df["open_time"] > since]
        pos.high = max([pos.high, price] + ([float(newer["high"].max())] if len(newer) else []))

        if st and st.get("oco_id"):                       # hat Binance in der Zwischenzeit verkauft?
            res = self.client.oco_result(sym, st["oco_id"])
            if res is not None:
                if res["filled"]:
                    self._record_sale(sym, h["entry"], res["qty"], res["price"], f"{res['kind']} (Börse)")
                    self.state.pop(sym)
                    return
                st["oco_id"] = None                       # storniert -> neu absichern

        eff, lt = effective_cfg(df, c, sym)               # Langfrist-Modus: weite Stops, kein Kurzfrist-Verkauf
        if st is not None and st.get("longterm") != lt and st.get("oco_id"):
            self.say(f"{sym}: {'Langfrist-Modus' if lt else 'Kurzfrist-Modus'} aktiv.")
        sig = analyze(df, None, 0, c.min_buy_score)     # automatischer Verkauf nur nach den Kern-Signalen (Zusatzfaktoren sind beratend)
        if c.auto_sell_on_signal and sig.action == "SELL" and not lt:
            self._sell(sym, h, st, price, "Verkaufssignal: " + "; ".join(sig.reasons[:2]))
            return

        lv = compute_levels(pos, price, eff)   # ATR- bzw. Langfrist-Stops; Stop wird nur nachgezogen, nie gelockert
        st = self.state.setdefault(sym, {"oco_id": None, "oco_stop": 0.0, "oco_tp": 0.0})
        st.update(high=pos.high, last_check=now_ms(), longterm=lt)
        if lv.emergency and not st.get("oco_id"):
            self.say(f"{sym}: liegt unter dem Stop-Niveau deines Einstiegs ({price_fmt(h['entry'])}). "
                     f"Notfall-Stop bei {price_fmt(lv.stop)} (-{c.stop_loss_pct}% vom Kurs). Entscheide selbst, ob du verkaufst.")
        if not st.get("oco_id") or lv.stop > st["oco_stop"] * 1.003:
            self._protect(sym, h, st, lv, price)

    def _protect(self, sym: str, h: dict, st: dict, lv: Levels, price: float):
        qty = self.client.round_qty(sym, h.get("spot_qty", h["qty"]))
        if qty * price < self.client.min_notional(sym):
            log.info("%s: Menge unter Mindest-Ordergröße – kein Schutz möglich.", sym)
            return
        if self.cfg.dry_run:
            log.info("[DRY-RUN] %s: würde OCO setzen: Stop %.4f / TP %.4f (Menge %s)", sym, lv.stop, lv.tp, qty)
            return
        if st.get("oco_id"):
            self.client.cancel_oco(sym, st["oco_id"])
            st["oco_id"] = None
        try:
            o = self.client.place_oco_sell(sym, qty, lv.tp, lv.stop)
        except BinanceError as e:
            self.unprotected.add(sym)
            log.error("%s: Schutzauftrag NICHT gesetzt (%s) – die Position ist derzeit UNGESCHÜTZT. Evtl. sind die Coins in einer eigenen Order gebunden oder das Recht „Spot-Handel“ fehlt.", sym, str(e)[:120])
            return
        self.unprotected.discard(sym)
        st.update(oco_id=o["orderListId"], oco_stop=lv.stop, oco_tp=lv.tp)
        self.say(f"Schutz gesetzt: {sym} Stop {price_fmt(lv.stop)} / Take-Profit {price_fmt(lv.tp)}")

    def _sell(self, sym: str, h: dict, st: dict | None, price: float, reason: str):
        if self.cfg.dry_run:
            log.info("[DRY-RUN] %s: würde jetzt VERKAUFEN (%s)", sym, reason)
            return
        if st and st.get("oco_id"):
            try:
                self.client.cancel_oco(sym, st["oco_id"])
            except BinanceError:
                return    # evtl. gerade von Binance ausgeführt -> nächster Lauf verbucht es
        qty = self.client.round_qty(sym, h.get("spot_qty", h["qty"]))
        o = self.client.market_sell(sym, qty)
        eq = float(o["executedQty"])
        avg = float(o["cummulativeQuoteQty"]) / eq if eq else price
        self._record_sale(sym, h["entry"], eq, avg, reason)
        self.state.pop(sym, None)

    def _record_sale(self, sym: str, entry: float, qty: float, price: float, reason: str):
        pnl = (price - entry) * qty
        log_trade(self.cfg.journal_file, sym, "SELL", qty, price, reason, pnl)
        self.say(f"VERKAUFT {sym} {qty_fmt(qty)} @ {price_fmt(price)} ({reason}) Ergebnis {pnl:+.2f} USDT")
