"""Berater-Modus: prüft den Markt und gibt Kauf-/Verkaufsvorschläge. Es werden KEINE Orders gesendet
und KEINE API-Keys benötigt (nur öffentliche Marktdaten)."""
from dataclasses import dataclass, field

from . import holdings as hold
from .client import BinanceClient, BinanceError
from .config import Config
from .risk import Position, exit_reason, intrabar_exit, size_usdt, stop_level
from .strategy import analyze


@dataclass
class Suggestion:
    symbol: str
    price: float
    score: int
    entry_max: float
    stop: float
    tp: float
    size_usdt: float
    qty: float
    risk_usdt: float
    reward_usdt: float
    reasons: list = field(default_factory=list)
    spark: list = field(default_factory=list)   # letzte Schlusskurse für Mini-Chart


@dataclass
class HoldingAdvice:
    symbol: str
    entry: float
    price: float
    qty: float
    pnl_pct: float
    action: str            # VERKAUFEN / HALTEN
    note: str
    stop: float
    tp: float = 0.0
    spark: list = field(default_factory=list)


@dataclass
class Overview:
    symbol: str
    price: float
    action: str
    score: int
    note: str
    spark: list = field(default_factory=list)


class Advisor:
    def __init__(self, cfg: Config, client: BinanceClient | None = None):
        self.cfg = cfg
        self.client = client or BinanceClient()
        self.notes: list = []
        self.eur_rate: float | None = None    # USDT pro EUR (für die Anzeige in Euro)
        self.source = "manuell (data/holdings.json)"

    def load_holdings(self) -> dict:
        c = self.cfg
        if c.use_exchange_holdings and getattr(self.client, "api_key", ""):
            try:
                held, _usdt, self.notes = hold.from_exchange(
                    self.client, set(c.ignore_assets), c.min_holding_usdt)
                self.source = "automatisch von Binance gelesen"
                return held
            except BinanceError as e:
                self.notes.append(f"Binance-Konto nicht lesbar ({str(e)[:80]}) – nutze manuelle Liste")
        return hold.load(c.holdings_file)

    # ---- eigene Positionen bewerten ----
    def advise_holding(self, symbol: str, h: dict) -> HoldingAdvice:
        c = self.cfg
        df = self.client.klines(symbol, c.interval, 250)
        price = self.client.ticker_24h(symbol)["price"]
        pos = Position(symbol, h["qty"], h["entry"], h["entry"])
        spark = [float(x) for x in df["close"].tail(48)]
        tp = h["entry"] * (1 + c.take_profit_pct / 100)
        note = ""
        for row in df[df["open_time"] > h["ts"]].itertuples():     # Zeit seit deinem Kauf nachspielen
            hit = intrabar_exit(pos, row.open, row.high, row.low, c.stop_loss_pct, c.take_profit_pct, c.trailing_stop_pct)
            if hit:
                note = f"{hit[0]} wurde seit deinem Kauf erreicht (ca. {hit[1]:.4f}) – prüfe, ob verkauft wurde!"
                return HoldingAdvice(symbol, h["entry"], price, h["qty"], (price / h["entry"] - 1) * 100,
                                     "VERKAUFEN", note, hit[1], tp, spark)
        reason = exit_reason(pos, price, c.stop_loss_pct, c.take_profit_pct, c.trailing_stop_pct)
        sig = analyze(df, None, 0, c.min_buy_score)
        stop = stop_level(pos, c.stop_loss_pct, c.trailing_stop_pct)
        if reason:
            action, note = "VERKAUFEN", f"{reason} erreicht"
        elif sig.action == "SELL":
            action, note = "VERKAUFEN", "Verkaufssignal: " + "; ".join(sig.reasons[:2])
        else:
            action = "HALTEN"
            note = f"Stop-Loss bei Binance auf {stop:.4f} setzen/nachziehen"
        return HoldingAdvice(symbol, h["entry"], price, h["qty"], (price / h["entry"] - 1) * 100, action, note, stop, max(tp, price * 1.005), spark)

    # ---- Hauptlauf ----
    def scan(self):
        c = self.cfg
        held = self.load_holdings()
        advices, invested = [], 0.0
        for sym, h in held.items():
            try:
                a = self.advise_holding(sym, h)
                advices.append(a); invested += a.qty * a.price
            except BinanceError:
                continue
        try:
            self.eur_rate = float(self.client.price("EURUSDT"))
        except Exception:
            self.eur_rate = None
        # Du zahlst per Apple Pay direkt beim Kauf -> kein Guthaben nötig; das Budget kommt aus der Config
        capital = c.budget_eur * self.eur_rate if (c.budget_eur and self.eur_rate) else c.max_capital_usdt
        free = max(0.0, capital - invested)

        suggestions, overview = [], []
        for sym in c.symbols:
            if sym in held or sym in c.blacklist:
                continue
            try:
                df = self.client.klines(sym, c.interval, 250)
                t = self.client.ticker_24h(sym)
            except BinanceError as e:
                overview.append(Overview(sym, 0, "FEHLER", 0, str(e)[:60])); continue
            sig = analyze(df, t, c.min_24h_quote_volume, c.min_buy_score)
            spark = [float(x) for x in df["close"].tail(48)]
            if sig.action != "BUY":
                overview.append(Overview(sym, t["price"], sig.action, sig.score, sig.reasons[-1], spark))
                continue
            if len(held) + len(suggestions) >= c.max_open_positions:
                overview.append(Overview(sym, t["price"], "BUY-Signal", sig.score, "Max. Positionen erreicht", spark))
                continue
            size = size_usdt(capital, invested, free, c)
            try:
                qty = self.client.round_qty(sym, size / t["price"])
                min_n = self.client.min_notional(sym)
            except BinanceError:
                qty, min_n = size / t["price"], 5.0
            if qty * t["price"] < max(min_n, 5):
                overview.append(Overview(sym, t["price"], "BUY-Signal", sig.score, "Risiko-Limit lässt keine ausreichende Größe zu", spark))
                continue
            size = qty * t["price"]
            suggestions.append(Suggestion(
                sym, t["price"], sig.score, t["price"] * 1.002,
                t["price"] * (1 - c.stop_loss_pct / 100), t["price"] * (1 + c.take_profit_pct / 100),
                size, qty, size * c.stop_loss_pct / 100, size * c.take_profit_pct / 100, sig.reasons, spark))
            invested += size; free -= size     # nächster Vorschlag berücksichtigt den vorigen
        suggestions.sort(key=lambda s: -s.score)
        return suggestions, advices, overview


def format_report(suggestions, advices, overview, cfg: Config, source: str = "manuell", notes: list | None = None,
                  eur_rate: float | None = None) -> str:
    def eur(usdt):
        return f" (≈ {usdt / eur_rate:.2f} EUR)" if eur_rate else ""

    budget = f"{cfg.budget_eur:.0f} EUR" if cfg.budget_eur else f"{cfg.max_capital_usdt:.0f} USDT"
    L = [f"=== Krypto-Berater ({cfg.interval}-Kerzen, Budget {budget}) ===",
         f"Bestände: {source}", ""]
    for n in notes or []:
        L.append(f"  ! {n}")
    if notes:
        L.append("")
    if advices:
        L.append("DEINE POSITIONEN")
        for a in advices:
            L.append(f"  [{a.action}] {a.symbol}: Kauf {a.entry:.4f} → jetzt {a.price:.4f} ({a.pnl_pct:+.2f}%) | {a.note}")
        L.append("")
    if suggestions:
        L.append("KAUFVORSCHLÄGE")
        for s in suggestions:
            L += [f"  >> {s.symbol}  (Score {s.score})",
                  f"     Kaufen:      ca. {s.size_usdt:.2f} USDT{eur(s.size_usdt)} = {s.qty:g} {s.symbol[:-4]}; nur kaufen, solange Kurs <= {s.entry_max:.4f} (aktuell {s.price:.4f})",
                  f"     Stop-Loss:   {s.stop:.4f}  → max. Verlust ca. {s.risk_usdt:.2f} USDT{eur(s.risk_usdt)}",
                  f"     Take-Profit: {s.tp:.4f}  → Ziel ca. +{s.reward_usdt:.2f} USDT",
                  f"     Nach dem Kauf: Der Wächter (python main.py) sichert die Position automatisch mit Stop-Loss + Take-Profit ab.",
                  f"     Gründe: " + "; ".join(s.reasons)]
    else:
        L.append("KEINE KAUFVORSCHLÄGE – abwarten ist auch eine Entscheidung.")
    if overview:
        L += ["", "WEITERE COINS"]
        for o in overview:
            L.append(f"  {o.symbol:10} {o.price:>12.4f}  {o.action:10} Score {o.score:+d}  {o.note}")
    L += ["", "Hinweis: Keine Anlageberatung. Vorschläge gelten nur für die aktuelle Kerze – bei Verspätung neu prüfen."]
    return "\n".join(L)
