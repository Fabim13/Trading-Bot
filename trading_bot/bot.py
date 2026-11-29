import json
import logging
import os
import time
from dataclasses import asdict
from datetime import date

from .broker import BinanceBroker, PaperBroker
from .client import BinanceClient, BinanceError
from .config import Config
from .journal import log_trade
from .notify import Notifier
from .risk import Position, exit_reason, intrabar_exit, stop_level
from .strategy import analyze

log = logging.getLogger("bot")

_INTERVAL_MIN = {"m": 1, "h": 60, "d": 1440}


def interval_minutes(iv: str) -> int:
    return int(iv[:-1]) * _INTERVAL_MIN[iv[-1]]


def now_ms() -> int:
    return int(time.time() * 1000)


class TradingBot:
    """Der PC läuft nur gelegentlich. Darum:
    - Live/Testnet: Jede Position bekommt direkt bei Binance einen OCO-Auftrag (Stop-Loss + Take-Profit),
      der auch bei ausgeschaltetem PC greift. Beim Start wird mit der Börse abgeglichen (reconcile).
    - Paper: Beim Start werden verpasste Kerzen nachgespielt (SL/TP wie in der Offline-Zeit passiert).
    - Zustand (Positionen, Tagesstand, Cooldowns) liegt in data/state.json.
    """

    def __init__(self, cfg: Config, client: BinanceClient | None = None, broker=None):
        self.cfg = cfg
        self.client = client or BinanceClient(cfg.api_key, cfg.api_secret, cfg.use_testnet)
        if broker is None:
            broker = (PaperBroker(self.client, cfg.paper_start_usdt, cfg.fee_pct)
                      if cfg.dry_run else BinanceBroker(self.client))
        self.broker = broker
        self.live = not cfg.dry_run
        self.positions: dict[str, Position] = {}
        self.notifier = Notifier(cfg.telegram_token, cfg.telegram_chat_id)
        self.cooldown_until: dict[str, float] = {}
        self.day, self.day_start_equity, self.halted = None, None, False
        self.last_run = 0
        self.peak_equity, self.locked = 0.0, False
        self.loss_streak, self.pause_until = 0, 0.0
        self._load()

    # ---- Persistenz ----
    def _load(self):
        if not os.path.exists(self.cfg.state_file):
            return
        with open(self.cfg.state_file) as f:
            d = json.load(f)
        self.positions = {k: Position(**v) for k, v in d.get("positions", {}).items()}
        self.cooldown_until = d.get("cooldown_until", {})
        self.last_run = d.get("last_run", 0)
        self.peak_equity, self.locked = d.get("peak_equity", 0.0), d.get("locked", False)
        self.loss_streak, self.pause_until = d.get("loss_streak", 0), d.get("pause_until", 0.0)
        if d.get("day"):
            self.day, self.day_start_equity = date.fromisoformat(d["day"]), d.get("day_start_equity")
            self.halted = d.get("halted", False)
        if isinstance(self.broker, PaperBroker) and "paper_usdt" in d:
            self.broker.usdt = d["paper_usdt"]

    def _save(self):
        os.makedirs(os.path.dirname(self.cfg.state_file) or ".", exist_ok=True)
        d = {"positions": {k: asdict(v) for k, v in self.positions.items()},
             "cooldown_until": self.cooldown_until, "last_run": now_ms(),
             "day": self.day.isoformat() if self.day else None,
             "day_start_equity": self.day_start_equity, "halted": self.halted,
             "peak_equity": self.peak_equity, "locked": self.locked,
             "loss_streak": self.loss_streak, "pause_until": self.pause_until}
        if isinstance(self.broker, PaperBroker):
            d["paper_usdt"] = self.broker.usdt
        tmp = self.cfg.state_file + ".tmp"   # atomar schreiben: kein kaputter Zustand bei PC-Ausschalten
        with open(tmp, "w") as f:
            json.dump(d, f, indent=2)
        os.replace(tmp, self.cfg.state_file)

    # ---- Risiko-Schutz ----
    def equity(self, prices: dict) -> float:
        held = sum(p.qty * prices.get(s, p.entry) for s, p in self.positions.items())
        return self.broker.free_usdt() + held

    def entries_allowed(self, prices: dict) -> bool:
        """Kill-Switch: STOP-Datei oder Tagesverlust-Limit stoppt neue Käufe (Exits laufen weiter)."""
        if os.path.exists(self.cfg.stop_file) or self.locked or time.time() < self.pause_until:
            return False
        today, eq = date.today(), self.equity(prices)
        self.peak_equity = max(self.peak_equity, min(eq, self.cfg.max_capital_usdt))
        if self.peak_equity and eq <= self.peak_equity * (1 - self.cfg.max_drawdown_pct / 100):
            self.locked = True
            msg = (f"NOTSTOPP: Gesamtverlust {self.cfg.max_drawdown_pct}% vom Höchststand erreicht. "
                   "Keine neuen Käufe mehr. Nach Prüfung entsperren mit: python main.py --reset-lock")
            log.error(msg); self.notifier.send(msg)
            return False
        if self.day != today:
            self.day, self.day_start_equity, self.halted = today, eq, False
        if not self.halted and eq <= self.day_start_equity * (1 - self.cfg.max_daily_loss_pct / 100):
            self.halted = True
            msg = f"Tagesverlust-Limit {self.cfg.max_daily_loss_pct}% erreicht – keine neuen Käufe bis morgen."
            log.warning(msg)
            self.notifier.send(msg)
        return not self.halted

    def position_size(self, prices: dict) -> float:
        """Minimal-Risiko-Größe: begrenzt durch Risiko pro Trade, Max-Position, Max-Exposure und freies USDT."""
        c = self.cfg
        capital = min(self.equity(prices), c.max_capital_usdt)
        by_risk = capital * c.risk_per_trade_pct / 100 / (c.stop_loss_pct / 100)
        exposure = sum(p.qty * prices.get(s, p.entry) for s, p in self.positions.items())
        room = capital * c.max_exposure_pct / 100 - exposure
        size = min(by_risk, capital * c.max_position_pct / 100, c.trade_usdt, room, self.broker.free_usdt())
        return max(0.0, size)

    # ---- Börsen-seitiger Schutz (OCO) ----
    def protect(self, pos: Position):
        """Legt/erneuert SL+TP direkt bei Binance (Stop wird mit steigendem Kurs nachgezogen)."""
        if not (self.live and self.cfg.protect_with_oco):
            return
        c = self.cfg
        stop = stop_level(pos, c.stop_loss_pct, c.trailing_stop_pct)
        tp = max(pos.entry * (1 + c.take_profit_pct / 100), stop * 1.01)  # TP muss über dem Stop liegen
        if pos.oco_id:
            self.client.cancel_oco(pos.symbol, pos.oco_id)
            pos.oco_id = None
        o = self.client.place_oco_sell(pos.symbol, pos.qty, tp, stop)
        pos.oco_id, pos.oco_stop, pos.oco_tp = o["orderListId"], stop, tp
        log.info("Schutz bei Binance: %s Stop %.4f / TP %.4f (OCO %s)", pos.symbol, stop, tp, pos.oco_id)

    def _close(self, symbol: str, qty: float, avg: float, reason: str):
        pos = self.positions.pop(symbol)
        pnl = (avg - pos.entry) * qty
        self.cooldown_until[symbol] = time.time() + self.cfg.cooldown_minutes * 60
        self.loss_streak = self.loss_streak + 1 if pnl < 0 else 0
        if self.loss_streak >= self.cfg.max_consecutive_losses:
            self.pause_until = time.time() + 24 * 3600
            self.loss_streak = 0
            self.notifier.send(f"{self.cfg.max_consecutive_losses} Verluste in Folge – 24h Handelspause.")
            log.warning("Verlustserie – 24h Pause für neue Käufe")
        log.info("VERKAUF %s %.8f @ %.4f (%s) PnL=%.2f USDT", symbol, qty, avg, reason, pnl)
        log_trade(self.cfg.journal_file, symbol, "SELL", qty, avg, reason, pnl)
        self.notifier.send(f"VERKAUF {symbol} @ {avg:.4f} ({reason}) PnL {pnl:+.2f} USDT")

    # ---- Start-Abgleich nach Offline-Zeit ----
    def reconcile(self):
        if self.last_run:
            hours = (now_ms() - self.last_run) / 3.6e6
            log.info("Bot war ca. %.1f Stunden offline – gleiche %d Position(en) ab.", hours, len(self.positions))
        for symbol, pos in list(self.positions.items()):
            try:
                self._reconcile_live(symbol, pos) if self.live else self._reconcile_paper(symbol, pos)
            except BinanceError as e:
                log.error("%s: Abgleich fehlgeschlagen: %s", symbol, e)
        self._save()

    def _reconcile_live(self, symbol: str, pos: Position):
        if not pos.oco_id:
            return
        res = self.client.oco_result(symbol, pos.oco_id)
        if res is None:
            return  # Schutz-Auftrag läuft noch -> alles in Ordnung
        if res["filled"]:
            self._close(symbol, res["qty"], res["price"], f"{res['kind']} (Börse, während Offline-Zeit)")
        else:  # OCO storniert/abgelaufen -> ungeschützt
            pos.oco_id = None
            held = self.client.free_asset(symbol.removesuffix("USDT"))
            if held * pos.entry < self.client.min_notional(symbol):
                self._close(symbol, pos.qty, pos.entry, "Position extern aufgelöst")
            else:
                self.protect(pos)

    def _reconcile_paper(self, symbol: str, pos: Position):
        """Spielt verpasste Kerzen nach – so hätten SL/TP in der Offline-Zeit ausgelöst."""
        c = self.cfg
        since = pos.last_check or now_ms()
        n = min(1000, (now_ms() - since) // (interval_minutes(c.interval) * 60000) + 2)
        df = self.client.klines(symbol, c.interval, int(n))
        for row in df[df["open_time"] > since].itertuples():
            hit = intrabar_exit(pos, row.open, row.high, row.low, c.stop_loss_pct, c.take_profit_pct, c.trailing_stop_pct)
            if hit:
                qty, avg = self.broker.sell(symbol, pos.qty, hit[1])
                self._close(symbol, qty, avg, f"{hit[0]} (nachgeholt, Offline-Zeit)")
                return
        pos.last_check = now_ms()

    # ---- Handelslogik ----
    def step(self, symbol: str):
        c = self.cfg
        df = self.client.klines(symbol, c.interval, 250)
        ticker = self.client.ticker_24h(symbol)
        sig = analyze(df, ticker, c.min_24h_quote_volume, c.min_buy_score)
        price = ticker["price"]
        log.info("%s %.4f | %s score=%d | %s", symbol, price, sig.action, sig.score, "; ".join(sig.reasons))

        pos = self.positions.get(symbol)
        if pos:
            old_high = pos.high
            reason = exit_reason(pos, price, c.stop_loss_pct, c.take_profit_pct, c.trailing_stop_pct)
            if not reason and sig.action == "SELL":
                reason = "Verkaufssignal"
            if reason:
                if pos.oco_id:  # erst Börsen-Schutz entfernen, sonst ist die Menge blockiert
                    try:
                        self.client.cancel_oco(symbol, pos.oco_id)
                    except BinanceError:  # evtl. schon ausgeführt -> beim nächsten Abgleich erfasst
                        self._reconcile_live(symbol, pos)
                        return self._save()
                    pos.oco_id = None
                qty, avg = self.broker.sell(symbol, pos.qty, price)
                self._close(symbol, qty, avg, reason)
            else:
                pos.last_check = now_ms()
                if pos.oco_id and stop_level(pos, c.stop_loss_pct, c.trailing_stop_pct) > pos.oco_stop * 1.003:
                    self.protect(pos)  # Stop nachziehen
        elif (sig.action == "BUY" and len(self.positions) < c.max_open_positions
              and symbol not in c.blacklist and time.time() >= self.cooldown_until.get(symbol, 0)
              and self.entries_allowed({symbol: price})):
            size = self.position_size({symbol: price})
            if size < self.client.min_notional(symbol) or size < 5:
                log.info("%s: erlaubte Positionsgröße %.2f USDT zu klein/Limit erreicht – kein Kauf", symbol, size)
            else:
                qty, avg = self.broker.buy(symbol, size, price)
                pos = self.positions[symbol] = Position(symbol, qty, avg, avg, now_ms())
                log.info("KAUF %s %.8f @ %.4f", symbol, qty, avg)
                log_trade(c.journal_file, symbol, "BUY", qty, avg, "; ".join(sig.reasons[:2]))
                self.notifier.send(f"KAUF {symbol} @ {avg:.4f}")
                try:
                    self.protect(pos)
                except BinanceError as e:  # niemals ungeschützt über Nacht halten
                    log.error("Schutz-Order fehlgeschlagen (%s) – Position wird sofort glattgestellt", e)
                    q, a = self.broker.sell(symbol, pos.qty, price)
                    self._close(symbol, q, a, "Schutz-Order fehlgeschlagen")
        self._save()

    def run_pass(self):
        for s in self.cfg.symbols:
            try:
                self.step(s)
            except BinanceError as e:
                log.error("%s: Binance-Fehler %s", s, e)
            except Exception:
                log.exception("%s: unerwarteter Fehler", s)

    def run(self, once: bool = False):
        mode = "PAPER (Simulation)" if self.cfg.dry_run else ("TESTNET" if self.cfg.use_testnet else "LIVE – ECHTES GELD")
        log.info("Bot gestartet im Modus %s | Symbole: %s", mode, ",".join(self.cfg.symbols))
        drift = self.client.clock_drift_ms()
        if drift > 1000:
            log.warning("Systemuhr weicht %d ms von Binance ab – signierte Requests können scheitern (NTP syncen)!", drift)
        if self.live and not self.cfg.use_testnet and self.cfg.require_no_withdrawal_key:
            w = self.client.withdrawals_enabled()
            if w is None or w:
                raise SystemExit("API-Key unsicher: Auszahlungsrecht aktiv oder nicht prüfbar. "
                                 "Erstelle einen Key NUR mit 'Spot-Handel' (ohne Withdrawal) und IP-Whitelist.")
        if self.locked:
            log.error("Bot ist per Notstopp GESPERRT (keine neuen Käufe). Entsperren: python main.py --reset-lock")
        self.notifier.send(f"Bot gestartet: {mode}")
        self.reconcile()
        if once:
            self.run_pass()
            return
        try:
            while True:
                self.run_pass()
                time.sleep(self.cfg.loop_seconds)
        except KeyboardInterrupt:
            if self.live and self.cfg.protect_with_oco:
                log.info("Bot beendet. %d Position(en) bleiben durch OCO bei Binance geschützt.", len(self.positions))
            elif self.positions:
                log.warning("Bot beendet mit %d offenen Position(en) OHNE Börsen-Schutz!", len(self.positions))
            raise
