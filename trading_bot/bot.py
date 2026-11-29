import json
import logging
import os
import time
from datetime import date
from dataclasses import asdict

from .broker import BinanceBroker, PaperBroker
from .client import BinanceClient, BinanceError
from .config import Config
from .journal import log_trade
from .notify import Notifier
from .risk import Position, exit_reason
from .strategy import analyze

log = logging.getLogger("bot")


class TradingBot:
    def __init__(self, cfg: Config, client: BinanceClient | None = None, broker=None):
        self.cfg = cfg
        self.client = client or BinanceClient(cfg.api_key, cfg.api_secret, cfg.use_testnet)
        if broker is None:
            broker = (PaperBroker(self.client, cfg.paper_start_usdt, cfg.fee_pct)
                      if cfg.dry_run else BinanceBroker(self.client))
        self.broker = broker
        self.positions: dict[str, Position] = {}
        self.notifier = Notifier(cfg.telegram_token, cfg.telegram_chat_id)
        self.cooldown_until: dict[str, float] = {}
        self.day, self.day_start_equity, self.halted = None, None, False
        self._load()

    # ---- Persistenz ----
    def _load(self):
        if os.path.exists(self.cfg.state_file):
            with open(self.cfg.state_file) as f:
                d = json.load(f)
            self.positions = {k: Position(**v) for k, v in d.get("positions", {}).items()}
            if isinstance(self.broker, PaperBroker) and "paper_usdt" in d:
                self.broker.usdt = d["paper_usdt"]

    def _save(self):
        os.makedirs(os.path.dirname(self.cfg.state_file) or ".", exist_ok=True)
        d = {"positions": {k: asdict(v) for k, v in self.positions.items()}}
        if isinstance(self.broker, PaperBroker):
            d["paper_usdt"] = self.broker.usdt
        with open(self.cfg.state_file, "w") as f:
            json.dump(d, f, indent=2)

    # ---- Risiko-Schutz ----
    def equity(self, prices: dict) -> float:
        held = sum(p.qty * prices.get(s, p.entry) for s, p in self.positions.items())
        return self.broker.free_usdt() + held

    def entries_allowed(self, prices: dict) -> bool:
        """Kill-Switch: STOP-Datei oder Tagesverlust-Limit stoppt neue Käufe (Exits laufen weiter)."""
        if os.path.exists(self.cfg.stop_file):
            return False
        today, eq = date.today(), self.equity(prices)
        if self.day != today:
            self.day, self.day_start_equity, self.halted = today, eq, False
        if not self.halted and eq <= self.day_start_equity * (1 - self.cfg.max_daily_loss_pct / 100):
            self.halted = True
            msg = f"Tagesverlust-Limit {self.cfg.max_daily_loss_pct}% erreicht – keine neuen Käufe bis morgen."
            log.warning(msg)
            self.notifier.send(msg)
        return not self.halted

    # ---- Handelslogik ----
    def step(self, symbol: str):
        c = self.cfg
        df = self.client.klines(symbol, c.interval, 200)
        ticker = self.client.ticker_24h(symbol)
        sig = analyze(df, ticker, c.min_24h_quote_volume)
        price = ticker["price"]
        log.info("%s %.4f | %s score=%d | %s", symbol, price, sig.action, sig.score, "; ".join(sig.reasons))

        pos = self.positions.get(symbol)
        if pos:
            reason = exit_reason(pos, price, c.stop_loss_pct, c.take_profit_pct, c.trailing_stop_pct)
            if not reason and sig.action == "SELL":
                reason = "Verkaufssignal"
            if reason:
                qty, avg = self.broker.sell(symbol, pos.qty, price)
                pnl = (avg - pos.entry) * qty
                log.info("VERKAUF %s %.8f @ %.4f (%s) PnL=%.2f USDT", symbol, qty, avg, reason, pnl)
                del self.positions[symbol]
                self.cooldown_until[symbol] = time.time() + c.cooldown_minutes * 60
                log_trade(c.journal_file, symbol, "SELL", qty, avg, reason, pnl)
                self.notifier.send(f"VERKAUF {symbol} @ {avg:.4f} ({reason}) PnL {pnl:+.2f} USDT")
        elif (sig.action == "BUY" and len(self.positions) < c.max_open_positions
              and symbol not in c.blacklist and time.time() >= self.cooldown_until.get(symbol, 0)
              and self.entries_allowed({symbol: price})):
            if self.broker.free_usdt() < c.trade_usdt:
                log.warning("Zu wenig USDT für Kauf von %s", symbol)
            elif c.trade_usdt < self.client.min_notional(symbol):
                log.warning("TRADE_USDT unter Mindest-Ordergröße für %s", symbol)
            else:
                qty, avg = self.broker.buy(symbol, c.trade_usdt, price)
                self.positions[symbol] = Position(symbol, qty, avg, avg)
                log.info("KAUF %s %.8f @ %.4f", symbol, qty, avg)
                log_trade(c.journal_file, symbol, "BUY", qty, avg, "; ".join(sig.reasons[:2]))
                self.notifier.send(f"KAUF {symbol} @ {avg:.4f}")
        self._save()

    def run(self):
        mode = "PAPER (Simulation)" if self.cfg.dry_run else ("TESTNET" if self.cfg.use_testnet else "LIVE – ECHTES GELD")
        log.info("Bot gestartet im Modus %s | Symbole: %s", mode, ",".join(self.cfg.symbols))
        drift = self.client.clock_drift_ms()
        if drift > 1000:
            log.warning("Systemuhr weicht %d ms von Binance ab – signierte Requests können scheitern (NTP syncen)!", drift)
        self.notifier.send(f"Bot gestartet: {mode}")
        while True:
            for s in self.cfg.symbols:
                try:
                    self.step(s)
                except BinanceError as e:
                    log.error("%s: Binance-Fehler %s", s, e)
                except Exception:
                    log.exception("%s: unerwarteter Fehler", s)
            time.sleep(self.cfg.loop_seconds)
