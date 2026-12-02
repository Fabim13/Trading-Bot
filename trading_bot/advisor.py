"""Berater-Modus: prüft den Markt und gibt Kauf-/Verkaufsvorschläge. Es werden KEINE Orders gesendet
und KEINE API-Keys benötigt (nur öffentliche Marktdaten)."""
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, replace

from . import holdings as hold
from .client import BinanceClient, BinanceError
from .config import Config
from .holdcheck import HoldVerdict, hold_check
from .market_data import ContextProvider
from . import track
from .holdings import STABLES
from .universe import FALLBACK_MAJORS, build_universe, explain_no_buys, stable_like
from .model import ModelCache, signal_history, train_model
from .risk import Position, dynamic_cfg, exit_reason, fee_gate_active, intrabar_exit, is_longterm, longterm_cfg, size_usdt, stop_level
from .longterm import LongTermView, assess
from .coininfo import CoinInfoProvider, refresh_notes as coininfo_refresh
from . import perf as perf_mod
from . import protections as prot_mod
from . import rebalance as rebalance_mod
from . import unlocks as unlocks_mod
from .logutil import warn_once
from .news import NewsProvider
from .strategy import Signal, analyze
from . import plan as plan_mod
from .fmt import price as price_fmt, qty as qty_fmt


log = logging.getLogger("advisor")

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
    sl_pct: float = 0.0
    tp_pct: float = 0.0
    prob: float | None = None                   # Modell: P(Ziel vor Stop)
    ev_pct: float | None = None                 # Modell: Erwartungswert pro Trade in %
    model_note: str = ""
    model_metrics: dict = field(default_factory=dict)
    factors: list = field(default_factory=list)
    range_low: float | None = None
    range_high: float | None = None
    atr_pct: float | None = None
    lt: HoldVerdict | None = None          # Langfrist-Check des Kaufkandidaten
    edge: dict | None = None               # Signal-Historie: Trefferquote dieses Signals bei diesem Coin
    eur_amount: float | None = None        # Kaufbetrag in ganzen Euro (Apple Pay)
    buy_fee_eur: float | None = None       # erwartete Kaufgebühr in EUR
    breakeven_pct: float = 0.0             # so viel Prozent muss der Kurs steigen, damit die Gebühren gedeckt sind
    long_term_only: bool = False           # Gebühren ≥ Ziel: nur als langfristiger Kauf sinnvoll (kein Kurzfrist-Trade)
    topup_eur: float = 0.0                 # so viel EUR musst du vor dem Kauf noch aufs Konto einzahlen (Spot-Kauf vom Guthaben)
    lv: LongTermView | None = None         # Langfrist-Robustheit (Alter, Marktbedeutung, Rückgänge)
    instalments: int = 0                   # empfohlene Anzahl Raten
    instalment_eur: float = 0.0
    greed: int | None = None
    news: list = field(default_factory=list)      # Warnhinweise aus Nachrichten (NewsItem)
    horizon: str = ""                             # "lang" = zum Halten, "kurz" = kurzer Trade (Tage)


@dataclass
class AddOn:
    """Hinweis: Nachkaufen eines bereits gehaltenen Coins lohnt sich (Robustheits-Check bestanden, Platz im Budget)."""
    kind: str                  # "guenstiger" (Kurs deutlich unter deinem Einstieg) | "aufstocken" (Position noch klein)
    eur: float
    qty: float
    new_entry: float           # neuer Durchschnitts-Einstieg nach dem Kauf (inkl. Gebühr)
    dip_pct: float             # aktueller Kurs gegenüber deinem Einstieg in %
    instalments: int = 1
    instalment_eur: float = 0.0
    reasons: list = field(default_factory=list)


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
    hold: HoldVerdict | None = None        # Halte-Check: lohnt es sich, den Coin zu halten?
    longterm: bool = False                 # Wächter sichert diese Position im Langfrist-Modus (weiter Stop)
    news: list = field(default_factory=list)
    addon: AddOn | None = None             # Nachkauf-Hinweis
    tax: object = None                     # Steuer-Hinweis (holdings.TaxInfo)
    plan: object = None                    # Ratenplan-Stand (plan.PlanStatus)
    earn_apr: float | None = None          # Simple-Earn-Jahreszins in % (falls der Coin in Earn liegt)


@dataclass
class Overview:
    symbol: str
    price: float
    action: str
    score: int
    note: str
    spark: list = field(default_factory=list)
    prob: float | None = None
    factors: list = field(default_factory=list)
    change_pct: float = 0.0
    volume: float = 0.0
    ev_pct: float | None = None


class Advisor:
    def __init__(self, cfg: Config, client: BinanceClient | None = None):
        self.cfg = cfg
        self.client = client or BinanceClient()
        self.notes: list = []
        self.eur_rate: float | None = None    # USDT pro EUR (für die Anzeige in Euro)
        self.source = "manuell (data/holdings.json)"
        self.ctx = ContextProvider(self.client, cfg.interval) if cfg.use_extras else None
        self.models = ModelCache()
        self.scanned = 0
        self.fgp = ContextProvider(self.client, cfg.interval)          # Fear&Greed unabhängig von USE_EXTRAS
        self.ranks: dict = {}
        self.newsp = NewsProvider() if cfg.news_on else None
        self.news_status = ""
        self.coininfo = CoinInfoProvider() if getattr(cfg, "coin_info", False) else None
        self.unlock_items = unlocks_mod.parse(getattr(cfg, "token_unlocks", ""))[0]
        self.supply = unlocks_mod.SupplyHistory(os.path.join(os.path.dirname(cfg.holdings_file) or ".", "supply_history.json"))
        self.pause_info = None                 # (Grund, bis wann) wenn die Kaufvorschläge pausieren
        self.coininfo_map: dict = {}           # Kürzel -> CoinInfo für Vorschläge, Positionen und Marktübersicht
        self.lt_views: dict = {}
        self.universe_info: dict = {}
        self.no_buy_reasons: list = []
        self.track: dict = {}                 # Vorschlags-Bilanz (Trefferquote bisheriger Vorschläge)
        self.breadth: float | None = None
        self.account_rows: list = []          # Konto-Diagnose: jeder Bestand mit Status
        self.cash_usdt: float | None = None   # kaufbares Guthaben im Konto (USDT + EUR), nur mit API-Key bekannt
        self._daily_cache: dict = {}
        self.market: dict = {}               # Marktumfeld für die Kopfzeile (Fear&Greed, BTC-Trend)

    def load_holdings(self) -> dict:
        c = self.cfg
        if c.use_exchange_holdings and getattr(self.client, "api_key", ""):
            try:
                held, self.cash_usdt, self.notes = hold.from_exchange(
                    self.client, set(c.ignore_assets), c.min_holding_usdt, self.account_rows,
                    hold.overrides(c.holdings_file), hold.manual_buys(c.holdings_file))
                self.source = "automatisch von Binance gelesen"
                return held
            except BinanceError as e:
                self.notes.append(f"Binance-Konto nicht lesbar ({str(e)[:80]}) – nutze manuelle Liste")
        return hold.load(c.holdings_file)

    # ---- eigene Positionen bewerten ----
    def advise_holding(self, symbol: str, h: dict) -> HoldingAdvice:
        df = self.client.klines(symbol, self.cfg.interval, 250)
        dyn = dynamic_cfg(df, self.cfg)
        lt = is_longterm(self.cfg, symbol, dyn)
        c = longterm_cfg(self.cfg, dyn) if lt else dyn
        price = self.client.ticker_24h(symbol)["price"]
        pos = Position(symbol, h["qty"], h["entry"], h["entry"])
        spark = [float(x) for x in df["close"].tail(48)]
        tp = h["entry"] * (1 + c.take_profit_pct / 100)
        note = ""
        for row in df[df["open_time"] > h["ts"]].itertuples():     # Zeit seit deinem Kauf nachspielen
            hit = intrabar_exit(pos, row.open, row.high, row.low, c.stop_loss_pct, c.take_profit_pct, c.trailing_stop_pct)
            if hit:
                note = f"{hit[0]} wurde seit deinem Kauf erreicht (ca. {price_fmt(hit[1])}) – prüfe, ob verkauft wurde!"
                return HoldingAdvice(symbol, h["entry"], price, h["qty"], (price / h["entry"] - 1) * 100,
                                     "VERKAUFEN", note, hit[1], tp, spark, self.long_term(symbol, df, price))
        reason = exit_reason(pos, price, c.stop_loss_pct, c.take_profit_pct, c.trailing_stop_pct)
        sig = analyze(df, None, 0, c.min_buy_score, use_extras=self.cfg.use_extras)
        stop = stop_level(pos, c.stop_loss_pct, c.trailing_stop_pct)
        if reason:
            action, note = "VERKAUFEN", f"{reason} erreicht"
        elif sig.action == "SELL" and not lt:
            action, note = "VERKAUFEN", "Verkaufshinweis: " + "; ".join(sig.reasons[:2])
        else:
            action = "HALTEN"
            note = (f"Langfrist-Modus: Notfall-Verkauf, falls der Kurs auf {price_fmt(stop)} fällt ({c.stop_loss_pct:.0f} % unter deinem Einstieg bzw. {c.trailing_stop_pct:.0f} % unter dem Höchstkurs)" if lt
                    else f"Verlustgrenze (Stop-Loss) bei Binance auf {price_fmt(stop)} setzen oder nachziehen")
        model = prob = ev = None
        if self.cfg.use_model and getattr(self.client, "history", None):
            try:
                hist = self.client.history(symbol, self.cfg.interval, 1500)
                model, prob, ev = self._model(symbol, hist, dyn)
            except Exception as e:
                warn_once(log, "model-hold", "Rechenmodell für Positionen nicht berechenbar: %s", str(e)[:80])
        hv = self.long_term(symbol, df, price, prob, ev, bool(model and model.useful))
        if h.get("spot_qty", h["qty"]) < h["qty"] * 0.99:
            note += "  ·  Teil liegt nicht im Spot-Wallet (Earn/Funding) – für Stop/Verkauf erst ins Spot-Wallet übertragen"
        return HoldingAdvice(symbol, h["entry"], price, h["qty"], (price / h["entry"] - 1) * 100, action, note, stop, max(tp, price * 1.005), spark, hv, lt)

    # ---- Langfrist-Daten & Halte-Check ----
    def _daily(self, sym: str):
        hit = self._daily_cache.get(sym)
        if hit and time.time() - hit[0] < 3600:
            return hit[1]
        try:
            hist = getattr(self.client, "history", None)
            # Langfrist braucht ≥ 2 Jahre Tageskerzen (mehr als die 1000 pro Abruf) -> Paging über history()
            df = hist(sym, "1d", max(1100, self.cfg.longterm_min_days + 200)) if hist else self.client.klines(sym, "1d", 400)
        except Exception:
            try:
                df = self.client.klines(sym, "1d", 400)
            except Exception:
                df = None
        self._daily_cache[sym] = (time.time(), df)
        return df

    def _model(self, sym: str, df, dyn):
        """(Modell, P(Ziel vor Stop), Erwartungswert) – None, wenn Modell aus/nicht möglich."""
        c = self.cfg
        if not c.use_model:
            return None, None, None
        try:
            model = self.models.get(sym, lambda: train_model(df, dyn.take_profit_pct, dyn.stop_loss_pct, c.forecast_horizon))
            if model:
                prob = model.predict(df)
                return model, prob, (model.ev_pct(prob, self.fee_roundtrip()) if prob is not None else None)
        except Exception as e:
            self.notes.append(f"{sym}: Modell nicht verfügbar ({str(e)[:50]})")
        return None, None, None

    def _topup(self, size_usdt: float, committed: float) -> float:
        """EUR, die vor dem Kauf noch eingezahlt werden müssen (nur bei Kauf vom Konto-Guthaben mit bekanntem Guthaben)."""
        if not (self.cfg.buy_from_balance and self.cash_usdt is not None and self.eur_rate):
            return 0.0
        missing = size_usdt + committed - self.cash_usdt
        return max(0.0, missing / self.eur_rate)

    def fee_roundtrip(self) -> float:
        """Gebühren für Kauf + Verkauf in % (Kaufweg-Gebühr + Spot-Verkaufsgebühr)."""
        c = self.cfg
        return (c.buy_fee_pct or c.fee_pct) + c.fee_pct

    def _edge(self, sym: str, df, dyn):
        try:
            return self.models.get(("edge", sym), lambda: signal_history(df, dyn.take_profit_pct, dyn.stop_loss_pct,
                                                                         self.cfg.forecast_horizon, self.cfg.min_buy_score, self.fee_roundtrip()))
        except Exception:
            return None

    def long_term(self, sym: str, short, price: float, prob=None, ev=None, useful=False) -> HoldVerdict:
        btc = None if sym == "BTCUSDT" else self._daily("BTCUSDT")
        return hold_check(self._daily(sym), btc, short, price, prob, ev, useful, is_btc=sym == "BTCUSDT")

    def _addon(self, a: HoldingAdvice, capital: float, invested: float, tick: dict, fg, underweight: set | None = None) -> AddOn | None:
        """Lohnt sich ein Nachkauf? Nur im Langfrist-/Beides-Modus; verlangt bestandenen Robustheits-Check (wie ein neuer Kauf),
        keine Nachrichten-Sperre, keine extreme Gier, Platz im Budget und je Coin (max. Positionsanteil). Keine Renditeprognose."""
        c = self.cfg
        if c.strategy_mode not in ("langfrist", "beides") or a.action == "VERKAUFEN" or not self.eur_rate or not c.budget_eur:
            return None
        if any(n.level == "danger" for n in a.news):
            return None
        if fg is not None and c.greed_limit and fg > c.greed_limit:
            return None
        lv = assess(self._daily(a.symbol), (self.ranks or self._volume_ranks(tick)).get(a.symbol), c.longterm_max_rank, c.longterm_min_days)
        if not (lv.eligible and lv.quality >= 70) or lv.stretched:
            return None
        value_eur = a.qty * a.price / self.eur_rate
        cap_eur = c.max_position_pct / 100 * c.budget_eur                   # so viel darf ein Coin höchstens vom Budget ausmachen
        free_eur = max(0.0, (capital - invested) / self.eur_rate)
        amount = int(min(c.purchase_max_eur or 50.0, cap_eur - value_eur, free_eur))
        if amount < max(c.purchase_min_eur, 5.0):
            return None
        dip = (a.price / a.entry - 1) * 100
        if dip <= -10.0:
            kind = "guenstiger"
        elif underweight and a.symbol[:-4] in underweight:                  # „Aufstocken“ nur, wenn deine Zielverteilung den Coin als zu klein ausweist (sonst wäre es Dauer-Rauschen)
            kind = "aufstocken"
        else:
            return None
        fee = (c.buy_fee_pct or c.fee_pct) / 100
        add_qty = amount * self.eur_rate * (1 - fee) / a.price
        new_entry = (a.qty * a.entry + amount * self.eur_rate) / (a.qty + add_qty)
        n_r = max(1, min(int(c.instalments), amount // 5))
        why = [f"Zuverlässigkeit des Coins {lv.quality} von 100 (lange am Markt, gut handelbar, kein Absturz)"]
        why.append(f"Kurs {abs(dip):.0f} % unter deinem Einstieg – ein Nachkauf senkt deinen Durchschnitts-Einstieg" if kind == "guenstiger"
                   else f"Laut deiner Zielverteilung ist {a.symbol[:-4]} zu klein (Position {value_eur:.0f} €, erlaubter Anteil {cap_eur:.0f} € je Coin)")
        return AddOn(kind, float(amount), add_qty, new_entry, dip, n_r, amount / n_r, why)

    def _refresh_news(self):
        if not self.newsp:
            return
        try:
            self.newsp.refresh()
            self.news_status = self.newsp.status
        except Exception as e:                                  # Nachrichten sind optional und dürfen die Analyse nie stören
            self.news_status = f"Nachrichten nicht verfügbar ({str(e)[:40]})"

    def _news_for(self, sym: str) -> list:
        base = sym[:-4] if sym.endswith("USDT") else sym
        out = []
        if self.newsp:
            try:
                out = list(self.newsp.for_coin(base))
            except Exception:
                out = []
        try:                                                                       # eigene Freischaltungs-Termine (nur Hinweis)
            out += unlocks_mod.warnings(self.unlock_items, base, int(time.time() * 1000))
        except Exception as e:
            warn_once(log, "unlocks", "Freischaltungs-Hinweise nicht berechenbar: %s", str(e)[:80])
        return out

    def _volume_ranks(self, tick: dict) -> dict:
        usdt = [s for s, x in tick.items() if s.endswith("USDT") and s[:-4] not in STABLES and not stable_like(x)]
        return {s: i + 1 for i, s in enumerate(sorted(usdt, key=lambda s: -tick[s]["quote_volume"]))}

    def _longterm_entries(self, quick, tick):
        """Langfrist-Strategie: bewertet ROBUSTHEIT (etabliert, liquide, kein freier Fall) – keine Renditeprognose."""
        c = self.cfg
        self.ranks = self._volume_ranks(tick)
        try:
            fg = self.fgp.fear_greed()
        except Exception:
            fg = None
        if fg is not None:
            self.market["fear_greed"] = fg
        with ThreadPoolExecutor(max_workers=6) as ex:
            dailies = list(ex.map(lambda q: self._daily(q[0]), quick))
        out = []
        for (sym, t, df, _sig), daily in zip(quick, dailies):
            lv = assess(daily, self.ranks.get(sym), c.longterm_max_rank, c.longterm_min_days)
            self.lt_views[sym] = lv
            action = "BUY" if (lv.eligible and lv.quality >= 70) else "HOLD"
            why = ""
            if action == "BUY" and fg is not None and c.greed_limit and fg > c.greed_limit:
                action, why = "HOLD", (f"Die Anleger sind überschwänglich (Stimmungswert {fg} von 100) – das war historisch die schlechteste Zeit zum Einstieg" if fg >= 60
                                     else f"Der Stimmungswert {fg} liegt über deiner eingestellten Grenze von {c.greed_limit} – deshalb keine Käufe")
            if action == "HOLD" and not why:
                neg = [r for r in lv.reasons if r[1] < 0]
                why = neg[0][2] if neg else f"Der Coin ist nur mittelmäßig zuverlässig (Wertung {lv.quality} von 100, empfohlen ab 70)"
            out.append((sym, t, df, c, Signal(action, lv.quality, t["price"], [r[2] for r in lv.reasons], factors=list(lv.reasons), why=why), None))
        return out

    # ---- Analyse eines Coins (Indikatoren + Zusatzdaten + Modell) ----
    def evaluate(self, sym: str, t: dict):
        c = self.cfg
        hist = getattr(self.client, "history", None) if c.use_model else None
        df = hist(sym, c.interval, 1500) if hist else self.client.klines(sym, c.interval, 250)
        dyn = dynamic_cfg(df, c)
        ctx = self.ctx.get(sym) if self.ctx else None
        if ctx is not None and self.breadth is not None:
            ctx.breadth = self.breadth
            self.market["breadth"] = self.breadth
        if ctx:
            self.market.update(fear_greed=ctx.fear_greed)
            if ctx.btc_up is not None:
                self.market["btc_up"] = ctx.btc_up
        model, prob, ev = self._model(sym, df, dyn)
        sig = analyze(df, t, c.min_24h_quote_volume, c.min_buy_score, ctx=ctx, use_extras=c.use_extras, prob=prob,
                      ev_pct=ev, model_useful=bool(model and model.useful), min_ev_pct=c.min_ev_pct, horizon=c.forecast_horizon,
                      skip=frozenset(c.disabled_factors))
        return df, dyn, sig, model

    # ---- Hauptlauf ----
    # ---- Coin-Auswahl ----
    def symbols_and_tickers(self):
        c = self.cfg
        bulk, tick, all_t, err = getattr(self.client, "all_tickers_24h", None), {}, None, ""
        if bulk:
            for attempt in range(2):                                  # ein zweiter Versuch, bevor wir auf die kleine Liste zurückfallen
                try:
                    all_t = bulk()
                    tick = {t["symbol"]: t for t in all_t}
                    break
                except Exception as e:
                    err = str(e)[:80]
        max_usdt = c.max_coin_price_eur * self.eur_rate if (c.max_coin_price_eur and self.eur_rate) else 0.0
        info = {"max_price_eur": c.max_coin_price_eur if max_usdt else 0.0, "price_filtered": 0, "mode": "auto" if c.auto_symbols else "list", "wanted": c.top_coins if c.auto_symbols else len(c.symbols),
                "min_volume": c.min_24h_quote_volume, "fallback": ""}
        if c.auto_symbols and all_t:
            syms = build_universe(all_t, c.top_coins, c.min_24h_quote_volume, c.blacklist, always=c.symbols, max_price=max_usdt)
            info["above_volume"] = len([1 for x in all_t if x["symbol"].endswith("USDT") and x["quote_volume"] >= c.min_24h_quote_volume
                                        and x["symbol"][:-4] not in STABLES and not stable_like(x) and not (max_usdt and x["price"] > max_usdt)])
            info["price_filtered"] = len([1 for x in all_t if x["symbol"].endswith("USDT") and x["quote_volume"] >= c.min_24h_quote_volume
                                          and max_usdt and x["price"] > max_usdt])
        elif c.auto_symbols:                                          # Gesamtliste nicht ladbar -> größere Rückfallliste statt nur 5 Coins
            self.notes.append(f"Coin-Liste von Binance nicht ladbar ({err or 'unbekannter Fehler'}) – es wird eine feste Liste großer Coins geprüft.")
            info["fallback"] = err or "unbekannt"
            syms = [x for x in dict.fromkeys(list(c.symbols) + FALLBACK_MAJORS) if x not in c.blacklist]
        else:
            syms = list(c.symbols)
        if max_usdt and not info["price_filtered"]:                   # Liste/Rückfall: ebenfalls nach Stückpreis filtern
            keep = [x for x in syms if not (tick.get(x) and tick[x]["price"] > max_usdt)]
            info["price_filtered"] = len(syms) - len(keep)
            syms = keep
        self.universe_info = info
        return syms, tick

    def _quick(self, sym: str, tick: dict):
        """Stufe 1 (schnell): nur Kerzen + Kern-Indikatoren."""
        t = tick.get(sym) or self.client.ticker_24h(sym)
        df = self.client.klines(sym, self.cfg.interval, 250)
        return sym, t, df, analyze(df, t, self.cfg.min_24h_quote_volume, self.cfg.min_buy_score)

    def _progress(self, done, total, text=""):
        cb = getattr(self, "progress", None)
        if cb:
            cb(done, total, text)

    def _advise_all(self, held: dict):
        """Bewertet alle eigenen Positionen; gibt (Liste, investierter Wert in USDT) zurück."""
        advices, invested = [], 0.0
        for sym, h in held.items():
            try:
                a = self.advise_holding(sym, h)
                a.news = self._news_for(sym)
                advices.append(a); invested += a.qty * a.price
            except BinanceError:
                continue
        return advices, invested

    def _quick_all(self, symbols, tick, overview):
        """Stufe 1: alle Coins parallel schnell prüfen; Fehler je Coin landen als „FEHLER“ in der Übersicht."""
        quick = []
        self._progress(0, len(symbols), "Prüfe Coins …")
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = {ex.submit(self._quick, sym, tick): sym for sym in symbols}
            for i, f in enumerate(as_completed(futs), 1):
                try:
                    quick.append(f.result())
                except BinanceError as e:
                    overview.append(Overview(futs[f], 0, "FEHLER", 0, str(e)[:60]))
                except Exception as e:
                    overview.append(Overview(futs[f], 0, "FEHLER", 0, str(e)[:60]))
                self._progress(i, len(symbols), "Prüfe Coins …")

        return quick

    def _enrich(self, advices, suggestions, overview, capital, invested, tick):
        """Ergänzt Positionen und Vorschläge um Nachkauf-Hinweis, Steckbrief, Earn-Zins und Ratenplan (alles optional, Fehler werden protokolliert)."""
        c = self.cfg
        try:
            rows_, _n = rebalance_mod.plan(advices, rebalance_mod.parse(getattr(c, "target_weights", ""))[0], self.eur_rate)
            under = {r["coin"] for r in rows_ if r["state"] == "under"}
        except Exception:
            under = set()
        for ad in advices:                                                       # Nachkauf-Hinweise für bereits gehaltene Coins
            try:
                ad.addon = self._addon(ad, capital, invested, tick, self.market.get("fear_greed"), under)
            except Exception:
                ad.addon = None
        if self.coininfo:                                                          # Steckbriefe (CoinGecko) für alles, was angezeigt wird
            try:
                self.coininfo.refresh()
                bases = {x.symbol[:-4] for x in suggestions} | {x.symbol[:-4] for x in advices} | {o.symbol[:-4] for o in overview[:60]}
                now_ms = int(time.time() * 1000)
                for info_b, info in sorted(getattr(self.coininfo, "by_symbol", {}).items(), key=lambda kv: kv[1].rank or 10**6)[:150]:
                    self.supply.record(info_b, info.circulating, now_ms)           # Umlaufmenge aufzeichnen (beobachtetes Wachstum)
                self.coininfo_map = {b: self.coininfo.get(b) for b in bases if self.coininfo.get(b)}
                for info_b, info in self.coininfo_map.items():
                    info.growth = self.supply.growth(info_b, now_ms)
                    coininfo_refresh(info)
                self.supply.save()
            except Exception:
                self.coininfo_map = {}
        if getattr(self.client, "api_key", "") and hasattr(self.client, "earn_flexible") and any(ad for ad in advices):
            try:                                                                   # Earn-Zinsen der gehaltenen Coins (nur Lesen)
                apr = self.client.earn_flexible()
                for ad in advices:
                    ad.earn_apr = apr.get(ad.symbol[:-4])
            except Exception as e:
                warn_once(log, "earn", "Earn-Zinsen nicht abrufbar: %s", str(e)[:80])
        try:                                                                       # Ratenplan: Käufe erkennen, Stand je Position
            st = plan_mod.update(os.path.join(os.path.dirname(c.holdings_file) or ".", "plans.json"), advices, suggestions,
                                 int(time.time() * 1000), c.instalment_days)
            for ad in advices:
                ad.plan = st.get(ad.symbol)
        except Exception as e:
            warn_once(log, "plan", "Ratenplan nicht aktualisierbar: %s", str(e)[:80])

    def _protections(self):
        c = self.cfg
        try:
            now = int(time.time() * 1000)
            series = []
            if c.protections_on and c.prot_drawdown_pct:
                series = perf_mod.index_series(perf_mod._load(self.history_path()))
            return prot_mod.evaluate(c, prot_mod.read_journal(c.journal_file) if c.protections_on else [], series, now)
        except Exception as e:
            warn_once(log, "protections", "Schutzregeln nicht auswertbar: %s", str(e)[:80])
            return prot_mod.State()

    def history_path(self) -> str:
        return os.path.join(os.path.dirname(self.cfg.holdings_file) or ".", "portfolio_history.json")

    def _history(self, advices):
        """Depotstand für den Verlauf speichern (höchstens einmal je ~20 Stunden)."""
        if not advices:
            return
        try:
            perf_mod.record(self.history_path(), advices, float(self.client.price("BTCUSDT")), self.eur_rate, int(time.time() * 1000))
        except Exception as e:
            warn_once(log, "history", "Depotverlauf nicht speicherbar: %s", str(e)[:80])

    def _track(self, suggestions):
        """Vorschlags-Bilanz: neue Vorschläge merken, offene bewerten (darf die Analyse nie stören)."""
        c = self.cfg
        try:                                                   # Vorschlags-Bilanz: neue Vorschläge merken, offene bewerten
            import time as _t
            now = int(_t.time() * 1000)
            for x in suggestions:
                track.record(c.suggestions_file, x, now, self.fee_roundtrip(), "1d" if x.long_term_only else c.interval, c.forecast_horizon, long_horizon_days=90)
            track.evaluate_open(c.suggestions_file, self.client.klines, now)
            self.track = track.summary(c.suggestions_file, short_only=True)
        except Exception as e:                                 # die Bilanz darf die Analyse nie stören
            self.notes.append(f"Vorschlags-Bilanz nicht verfügbar ({str(e)[:50]})")

    # ---- Hauptlauf ----
    def scan(self):
        c = self.cfg
        self.notes = [n for n in self.notes if "Binance-Konto" in n or "Einkaufspreis" in n or "kein USDT" in n]
        held = self.load_holdings()
        self._refresh_news()
        advices, invested = self._advise_all(held)
        try:
            self.eur_rate = float(self.client.price("EURUSDT"))
        except Exception:
            self.eur_rate = None
        if c.tax_info:
            for ad in advices:
                try:
                    ad.tax = hold.tax_info(held[ad.symbol].get("lots") or [], ad.qty, ad.price, self.eur_rate, int(time.time() * 1000), c.tax_days, c.freigrenze_eur)
                except Exception:
                    ad.tax = None
        # Du zahlst per Apple Pay direkt beim Kauf -> kein Guthaben nötig; das Budget kommt aus der Config
        capital = c.budget_eur * self.eur_rate if (c.budget_eur and self.eur_rate) else c.max_capital_usdt
        free = max(0.0, capital - invested)

        symbols, tick = self.symbols_and_tickers()
        symbols = [x for x in symbols if x not in held and x not in c.blacklist]
        suggestions, overview, quick = [], [], []
        prot = self._protections()
        self.pause_info = (prot.pause_reason, prot.pause_until) if prot.pause_reason else None
        cooled = [x for x in symbols if x in prot.cooldown]
        for sym in cooled:                                                          # Abkühlzeit nach einem Verkauf: nicht gleich wieder vorschlagen
            overview.append(Overview(sym, 0.0, "HOLD", 0, "Abkühlzeit nach deinem Verkauf: erst ab " + time.strftime("%d.%m.%Y", time.localtime(prot.cooldown[sym] / 1000)) + " wieder ein Vorschlag"))
        symbols = [x for x in symbols if x not in prot.cooldown]
        round_left = float(c.purchase_max_eur)       # noch freier Betrag der Einkaufsrunde (EUR)
        committed = 0.0                              # Summe der bereits vorgeschlagenen Käufe (Guthaben wird nur einmal verplant)
        quick = self._quick_all(symbols, tick, overview)
        if quick:                                   # Marktbreite: Anteil der Coins über ihrem 50er-Durchschnitt
            from . import indicators as _ind
            above = [float(q[2]["close"].iloc[-1]) > float(_ind.ema(q[2]["close"], 50).iloc[-1]) for q in quick if len(q[2]) >= 60]
            self.breadth = sum(above) / len(above) if len(above) >= 8 else None
            if self.breadth is not None:
                self.market["breadth"] = self.breadth

        # Stufe 2: nur aussichtsreiche Coins bekommen die tiefe Analyse (Modell, Zusatzdaten)
        lt_mode = c.strategy_mode == "langfrist"
        both = c.strategy_mode == "beides"            # beides: je Coin prüfen, ob Halten oder ein kurzer Trade passt
        horizon: dict = {}
        deep_on = (c.use_extras or c.use_model) and not lt_mode
        floor = max(0, c.min_buy_score - 2) if deep_on else c.min_buy_score
        cands = sorted([q for q in quick if q[3].action != "SELL" and q[3].score >= floor],
                       key=lambda q: (-q[3].score, -q[1]["quote_volume"]))[:max(1, c.deep_candidates)]
        cand_syms = {q[0] for q in cands}
        for sym, t, df, sig in ([] if (lt_mode or both) else quick):
            if sym not in cand_syms:
                overview.append(Overview(sym, t["price"], sig.action, sig.score, (sig.why or sig.reasons[-1]),
                                         [float(x) for x in df["close"].tail(48)], None, sig.factors,
                                         t.get("change_pct", 0.0), t.get("quote_volume", 0.0)))
        deep = []
        if lt_mode:
            deep = self._longterm_entries(quick, tick)
        elif deep_on:
            self._progress(0, len(cands), "Tiefe Analyse …")
            with ThreadPoolExecutor(max_workers=4) as ex:
                futs = {ex.submit(self.evaluate, q[0], q[1]): q for q in cands}
                for i, f in enumerate(as_completed(futs), 1):
                    q = futs[f]
                    try:
                        deep.append((q[0], q[1]) + f.result())
                    except Exception:
                        deep.append((q[0], q[1], q[2], dynamic_cfg(q[2], c), q[3], None))   # Rückfall: Kern-Signal
                    self._progress(i, len(cands), "Tiefe Analyse …")
        else:
            deep = [(q[0], q[1], q[2], dynamic_cfg(q[2], c), q[3], None) for q in cands]

        if both:                                      # Langfrist-Prüfung für ALLE Coins, Kurzfrist-Analyse nur für Kandidaten; je Coin ein Urteil
            long_map = {d[0]: d for d in self._longterm_entries(quick, tick)}
            short_map = {d[0]: d for d in deep}
            deep = []
            for sym in list(long_map) + [x for x in short_map if x not in long_map]:
                l, s = long_map.get(sym), short_map.get(sym)
                if l and l[4].action == "BUY":
                    deep.append(l); horizon[sym] = "lang"                   # robust genug zum Halten: Langfrist hat Vorrang
                elif s and s[4].action == "BUY":
                    deep.append(s); horizon[sym] = "kurz"                   # sonst: kurzer Trade, falls das Signal passt
                else:
                    deep.append(s or l)
        pref_usdt = c.prefer_coin_price_eur * self.eur_rate if (c.prefer_coin_price_eur and self.eur_rate) else 0.0
        deep.sort(key=lambda d: (-round((d[4].ev_pct if d[4].ev_pct is not None else 0.0) / 0.25), -d[4].score,    # Bewertung zuerst …
                                 1 if (pref_usdt and d[1]["price"] > pref_usdt) else 0))                           # … bei Gleichstand günstigere Coins zuerst
        for sym, t, df, dyn, sig, model in deep:
            spark = [float(x) for x in df["close"].tail(48)]
            extra = dict(change_pct=t.get("change_pct", 0.0), volume=t.get("quote_volume", 0.0), ev_pct=sig.ev_pct)
            if sig.action != "BUY":
                overview.append(Overview(sym, t["price"], sig.action, sig.score, (sig.why or sig.reasons[-1]), spark, sig.prob, sig.factors, **extra))
                continue
            if c.max_coins_per_purchase and len(suggestions) >= c.max_coins_per_purchase:
                overview.append(Overview(sym, t["price"], "BUY-Signal", sig.score,
                                         f"Weiterer Kandidat – pro Kauf {'nur 1 Coin' if c.max_coins_per_purchase == 1 else str(c.max_coins_per_purchase) + ' Coins'} (der beste steht oben)",
                                         spark, sig.prob, sig.factors, **extra))
                continue
            nws = self._news_for(sym)
            bad = [n for n in nws if n.level == "danger"]
            if bad:
                overview.append(Overview(sym, t["price"], "BUY-Signal", sig.score, f"Nachrichten-Sperre: {bad[0].text} ({bad[0].source})", spark, sig.prob, sig.factors, **extra))
                continue
            if len(held) + len(suggestions) >= c.max_open_positions:
                overview.append(Overview(sym, t["price"], "BUY-Signal", sig.score, "Max. Positionen erreicht", spark, sig.prob, sig.factors, **extra))
                continue
            lt_check = self.long_term(sym, df, t["price"], sig.prob, sig.ev_pct, bool(model and model.useful))
            hurdle = self.fee_roundtrip()
            is_lt = lt_mode or horizon.get(sym) == "lang"
            long_only = True if is_lt else fee_gate_active(c, dyn)           # Gebühren ≥ 80 % des kurzfristigen Ziels
            if long_only and not is_lt:
                lv0 = assess(self._daily(sym), self.ranks.get(sym) or self._volume_ranks(tick).get(sym), c.longterm_max_rank, c.longterm_min_days)
                if not (lv0.eligible and lv0.quality >= 70):
                    overview.append(Overview(sym, t["price"], "BUY-Signal", sig.score,
                                             f"Gebühren {hurdle:.1f} % ≥ Ziel {dyn.take_profit_pct:.1f} % – kurzfristig lohnt nicht, und der Coin ist kein robuster Langfrist-Kandidat", spark, sig.prob, sig.factors, **extra))
                    continue
                self.lt_views[sym] = lv0
            eff = longterm_cfg(c, dyn) if long_only else dyn         # Langfrist-Käufe: weiter Stop, eigenes Risikobudget
            cap_eur = c.purchase_max_eur or c.max_position_eur
            sz_cfg = replace(eff, trade_usdt=cap_eur * self.eur_rate) if (cap_eur and self.eur_rate) else eff
            size = size_usdt(capital, invested, free, sz_cfg)
            eur_amount = None
            if self.eur_rate and cap_eur:
                eur_amount = float(int(size / self.eur_rate))                       # ganze Euro (Apple-Pay-Betrag)
                floor_eur = max(c.min_position_eur, 5.0) if c.purchase_max_eur else c.min_position_eur
                if c.max_coins_per_purchase == 1 and c.purchase_min_eur:
                    floor_eur = max(floor_eur, c.purchase_min_eur)                   # ein Coin pro Kauf: er muss den Mindestbetrag erreichen
                if c.purchase_max_eur:                                              # Gesamtbetrag der Einkaufsrunde begrenzen
                    if round_left < max(floor_eur, 1.0):
                        overview.append(Overview(sym, t["price"], "BUY-Signal", sig.score,
                                                 f"Einkaufsrunde voll (Gesamtbetrag max. {c.purchase_max_eur:.0f} €)", spark, sig.prob, sig.factors, **extra))
                        continue
                    eur_amount = min(eur_amount, float(int(round_left)))
                if floor_eur and eur_amount < floor_eur:
                    overview.append(Overview(sym, t["price"], "BUY-Signal", sig.score,
                                             f"Risiko-/Budget-Limit erlaubt nur {eur_amount:.0f} € (Mindestbetrag {floor_eur:.0f} €)", spark, sig.prob, sig.factors, **extra))
                    continue
                size = eur_amount * self.eur_rate
            try:
                qty = self.client.round_qty(sym, size / t["price"])
                min_n = self.client.min_notional(sym)
            except BinanceError:
                qty, min_n = size / t["price"], 5.0
            if qty * t["price"] < max(min_n, 5):
                overview.append(Overview(sym, t["price"], "BUY-Signal", sig.score, "Risiko-Limit lässt keine ausreichende Größe zu", spark, sig.prob, sig.factors, **extra))
                continue
            size = qty * t["price"]
            suggestions.append(Suggestion(
                sym, t["price"], sig.score, t["price"] * 1.002,
                t["price"] * (1 - eff.stop_loss_pct / 100), t["price"] * (1 + eff.take_profit_pct / 100),
                size, qty, size * eff.stop_loss_pct / 100, size * eff.take_profit_pct / 100, sig.reasons, spark,
                eff.stop_loss_pct, eff.take_profit_pct, sig.prob, sig.ev_pct, sig.model_note,
                model.metrics if model else {}, sig.factors, sig.range_low, sig.range_high, sig.atr_pct,
                lt_check,
                None if is_lt else self._edge(sym, df, dyn), eur_amount,
                (eur_amount * (c.buy_fee_pct or c.fee_pct) / 100) if eur_amount else None, self.fee_roundtrip(),
                long_only, self._topup(size, committed)))
            sg = suggestions[-1]
            sg.lv = self.lt_views.get(sym)
            sg.greed = self.market.get("fear_greed")
            sg.news = nws
            sg.horizon = "lang" if (is_lt or long_only) else "kurz"
            if is_lt and eur_amount:                                             # Kauf in Raten (je mind. 5 €)
                n_r = max(1, min(int(c.instalments), int(eur_amount // 5)))
                sg.instalments, sg.instalment_eur = n_r, eur_amount / n_r
            committed += size
            if eur_amount:
                round_left -= eur_amount
            invested += size; free -= size     # nächster Vorschlag berücksichtigt den vorigen
        if c.purchase_min_eur and suggestions and self.eur_rate:                # Mindest-Gesamtbetrag pro Kauf
            total = sum(x.eur_amount or 0 for x in suggestions)
            if total < c.purchase_min_eur:
                for x in suggestions:
                    overview.append(Overview(x.symbol, x.price, "BUY-Signal", x.score,
                                             f"Gesamtbetrag nur {total:.0f} € – unter dem Mindestbetrag pro Kauf ({c.purchase_min_eur:.0f} €), Risiko-Limit erlaubt nicht mehr",
                                             x.spark, x.prob, x.factors))
                suggestions = []
        if prot.pause_reason and suggestions:                                       # Kaufpause: Vorschläge zurückhalten, aber den Grund zeigen
            for x in suggestions:
                overview.append(Overview(x.symbol, x.price, "BUY-Signal", x.score, "Kaufpause: " + prot.pause_reason, x.spark, x.prob, x.factors))
            suggestions = []
        self._enrich(advices, suggestions, overview, capital, invested, tick)
        overview.sort(key=lambda o: -o.score)
        self.scanned = len(symbols)
        self.no_buy_reasons = explain_no_buys(overview) if not suggestions else []
        self._track(suggestions)
        self._history(advices)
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
            ts_ = hold.tax_summary(a.tax, int(time.time() * 1000))
            if ts_:
                L.append(f"  [STEUER] {a.symbol}: {ts_[0]}" + (f" – {ts_[2]}" if ts_[2] else ""))
            if a.addon:
                L.append(f"  [NACHKAUF] {a.symbol}: ca. {a.addon.eur:.0f} € ({'; '.join(a.addon.reasons)}) → neuer Ø-Einstieg {price_fmt(a.addon.new_entry)}")
            L.append(f"  [{a.action}] {a.symbol}: Kauf {price_fmt(a.entry)} → jetzt {price_fmt(a.price)} ({a.pnl_pct:+.2f}%) | {a.note}")
            if a.hold:
                L.append(f"      Trend-Lage: {a.hold.verdict} (Bewertung {a.hold.score:+d}) – {a.hold.summary}")
        L.append("")
    if suggestions:
        tot = sum(x.eur_amount or 0 for x in suggestions)
        L.append("KAUFVORSCHLÄGE" + (f" – Einkaufsrunde: insgesamt {tot:.0f} € auf {len(suggestions)} Coin(s)" if tot else ""))
        for s in suggestions:
            L += [f"  >> {s.symbol}  (Bewertung {s.score})",
                  (f"     Kaufen:      {s.eur_amount:.0f} € (≈ {s.size_usdt:.2f} USDT) = ca. {qty_fmt(s.qty)} {s.symbol[:-4]}; nur kaufen, solange Kurs <= {price_fmt(s.entry_max)} (aktuell {price_fmt(s.price)})" if s.eur_amount else f"     Kaufen:      ca. {s.size_usdt:.2f} USDT{eur(s.size_usdt)} = {qty_fmt(s.qty)} {s.symbol[:-4]}; nur kaufen, solange Kurs <= {price_fmt(s.entry_max)} (aktuell {price_fmt(s.price)})"),
                  f"     Verlustgrenze (Stop-Loss): {price_fmt(s.stop)}  → größter Verlust ca. {s.risk_usdt:.2f} USDT{eur(s.risk_usdt)}",
                  f"     Gewinnziel (Take-Profit):  {price_fmt(s.tp)}  → Gewinn ca. +{s.reward_usdt:.2f} USDT",
                  "     Nach dem Kauf sichert der Wächter die Position automatisch mit einer Verlustgrenze und einem Gewinnziel bei Binance ab.",
                  "     Gründe: " + "; ".join(s.reasons)]
            if s.lt:
                L.append(f"     Trend-Lage: {s.lt.verdict} (Bewertung {s.lt.score:+d}) – {s.lt.summary}")
            if s.long_term_only:
                L.append(f"     ⚠ Nur langfristig sinnvoll: Die Gebühren würden einen kurzen Gewinn fast auffressen. Der Wächter sichert im Langfrist-Modus mit einer weiten Verlustgrenze (−{s.sl_pct:.0f} %) ohne enges Gewinnziel.")
            if s.topup_eur > 0.5:
                L.append(f"     Konto aufladen: Es fehlen noch ca. {s.topup_eur:.0f} € Guthaben für diesen Kauf (Spot-Kauf vom Konto).")
            if s.breakeven_pct > 0.5:
                L.append(f"     Gebühren: ca. {s.buy_fee_eur:.2f} € Kaufgebühr – der Kurs muss erst um {s.breakeven_pct:.1f} % steigen, damit Kauf+Verkauf gedeckt sind." if s.buy_fee_eur else f"     Gebühren: Kurs muss erst um {s.breakeven_pct:.1f} % steigen.")
            if s.edge and s.edge.get('hit_rate') is not None:
                e = s.edge
                L.append(f"     Frühere Signale bei diesem Coin: {e['hit_rate'] * 100:.0f} % trafen zu ({e['n_eff']} voneinander unabhängige Fälle; zufällig wären {e['base_rate'] * 100:.0f} % zu erwarten), im Schnitt {e['ev_pct']:+.2f} % pro Trade")
            if s.prob is not None:
                m = s.model_metrics
                L.append(f"     Rechenmodell: {s.prob * 100:.0f} % Chance, das Gewinnziel vor der Verlustgrenze zu erreichen (im Schnitt {s.ev_pct:+.2f} % pro Trade) – "
                         f"Trefferqualität {m.get('auc', '?')} (0,5 = Zufall), {s.model_note}")
            if s.range_low:
                L.append(f"     Üblicher Schwankungsbereich (in etwa 2 von 3 Fällen, {cfg.forecast_horizon} Kerzen): {price_fmt(s.range_low)} – {price_fmt(s.range_high)}  (typische Schwankung {s.atr_pct:.2f} %, Verlustgrenze {s.sl_pct:.1f} % / Gewinnziel {s.tp_pct:.1f} %)")
    else:
        L.append("KEINE KAUFVORSCHLÄGE – abwarten ist auch eine Entscheidung.")
    if overview:
        L += ["", "WEITERE COINS"]
        for o in overview:
            L.append(f"  {o.symbol:10} {o.price:>12.4f}  {o.action:10} Bewertung {o.score:+d}  {o.note}")
    L += ["", "Hinweis: Keine Anlageberatung. Vorschläge gelten nur für die aktuelle Kerze – bei Verspätung neu prüfen."]
    return "\n".join(L)
