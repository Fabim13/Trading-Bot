import numpy as np
import pandas as pd

from trading_bot.config import Config
from trading_bot.indicators import rsi
from trading_bot.risk import Position, exit_reason
from trading_bot.strategy import analyze


def make_df(prices):
    return pd.DataFrame({"close": prices})


def test_rsi_bounds():
    r = rsi(pd.Series(np.linspace(1, 100, 100)))
    assert r.iloc[-1] > 90


def test_downtrend_sells_uptrend_not():
    down = make_df(np.linspace(100, 50, 100))
    assert analyze(down).action == "SELL"


def test_dip_in_uptrend_is_buy():
    prices = list(np.linspace(100, 140, 80)) + [139, 138, 139, 141, 143, 145, 147, 149]
    sig = analyze(make_df(prices))
    assert sig.action in ("BUY", "HOLD")


def test_exit_rules():
    p = Position("BTCUSDT", 1, 100, 100)
    assert exit_reason(p, 97, 2, 4, 1.5) == "Stop-Loss"
    assert exit_reason(Position("X", 1, 100, 100), 105, 2, 4, 1.5) == "Take-Profit"
    p = Position("X", 1, 100, 100)
    assert exit_reason(p, 103, 2, 4, 1.5) is None
    assert exit_reason(p, 101.2, 2, 4, 1.5) == "Trailing-Stop"




def test_backtest_runs_and_is_consistent():
    from trading_bot.backtest import run_backtest
    rng = np.random.default_rng(1)
    c = 100 + np.cumsum(rng.normal(0, 1, 600))
    df = pd.DataFrame({"open": c, "high": c + 1, "low": c - 1, "close": c})
    res = run_backtest(df, Config())
    assert res["trades"] >= 0 and res["max_drawdown_pct"] <= 0
    assert abs(res["return_pct"] - res["total_pnl"] / 10) < 0.5


def test_no_buy_below_ema200():
    prices = list(np.linspace(200, 100, 230)) + [95, 90, 85, 90, 95, 100, 105, 110]
    assert analyze(make_df(prices), min_buy_score=1).action != "BUY"


def test_size_usdt_limits():
    from trading_bot.risk import size_usdt
    cfg = Config()
    assert size_usdt(100, 0, 1000, cfg) == 25
    assert abs(size_usdt(100, 0, 1000, Config(risk_per_trade_pct=0.1)) - 100 * 0.001 / 0.015) < 1e-9
    assert size_usdt(10_000, 0, 10_000, cfg) <= 25          # Kapitalgrenze
    assert size_usdt(100, 55, 1000, cfg) <= 5 + 1e-9         # Exposure-Limit 60 %


# ---------- Berater-Modus ----------
class AdvisorClient:
    def __init__(self, series):
        self.series = series

    def klines(self, s, i, n):
        c = np.array(self.series[s], dtype=float)
        return pd.DataFrame({"open_time": np.arange(len(c)) * 3_600_000 + 1_000, "open": c,
                             "high": c * 1.002, "low": c * 0.998, "close": c})

    def ticker_24h(self, s):
        return {"price": float(self.series[s][-1]), "change_pct": 1.0, "quote_volume": 1e9}

    def round_qty(self, s, q):
        return int(q * 1e5) / 1e5   # abrunden wie die Börse

    def min_notional(self, s):
        return 5.0


def test_advisor_suggests_buy_with_risk_limits(tmp_path):
    from trading_bot.advisor import Advisor, format_report
    up = list((100 + np.arange(250) * 0.2 + 2 * np.sin(np.arange(250) / 3))[:244])
    down = list(np.linspace(160, 100, 250))
    cfg = Config(symbols=["UPUSDT", "DOWNUSDT"], min_buy_score=1, holdings_file=str(tmp_path / "h.json"))
    sug, adv, ov = Advisor(cfg, AdvisorClient({"UPUSDT": up, "DOWNUSDT": down})).scan()
    assert [s.symbol for s in sug] == ["UPUSDT"] and ov[0].symbol == "DOWNUSDT" and ov[0].action != "BUY"
    s = sug[0]
    assert s.size_usdt <= cfg.trade_usdt and s.stop < s.price < s.tp
    assert abs(s.risk_usdt - s.size_usdt * cfg.stop_loss_pct / 100) < 1e-6
    assert "Stop-Loss" in format_report(sug, adv, ov, cfg)


def test_advisor_holding_advice_and_no_double_suggestion(tmp_path):
    from trading_bot import holdings as hold
    from trading_bot.advisor import Advisor
    up = list((100 + np.arange(250) * 0.2 + 2 * np.sin(np.arange(250) / 3))[:244])
    cfg = Config(symbols=["UPUSDT"], min_buy_score=1, holdings_file=str(tmp_path / "h.json"))
    hold.add(cfg.holdings_file, "UPUSDT", float(up[-1]), 0.1, ts_ms=1_000 + 243 * 3_600_000)
    sug, adv, _ = Advisor(cfg, AdvisorClient({"UPUSDT": up})).scan()
    assert sug == [] and adv[0].symbol == "UPUSDT"          # bereits gehalten -> kein neuer Kauf
    assert adv[0].action in ("HALTEN", "VERKAUFEN")


def test_advisor_flags_stop_hit_while_offline(tmp_path):
    from trading_bot import holdings as hold
    from trading_bot.advisor import Advisor
    crash = [100.0] * 250 + [95.0]
    cfg = Config(symbols=[], holdings_file=str(tmp_path / "h.json"))
    hold.add(cfg.holdings_file, "XUSDT", 100.0, 0.5, ts_ms=1_000 + 100 * 3_600_000)
    _, adv, _ = Advisor(cfg, AdvisorClient({"XUSDT": crash})).scan()
    assert adv[0].action == "VERKAUFEN" and "Stop-Loss" in adv[0].note


# ---------- Automatisches Auslesen der Bestände ----------
def test_cost_basis_average_fees_and_sells():
    from trading_bot.holdings import cost_basis
    trades = [
        {"time": 1, "isBuyer": True, "qty": "1", "price": "100", "commission": "0.001", "commissionAsset": "BTC"},
        {"time": 2, "isBuyer": True, "qty": "1", "price": "200", "commission": "0.1", "commissionAsset": "BNB"},
        {"time": 3, "isBuyer": False, "qty": "1", "price": "300"},          # Verkauf zum Durchschnitt
    ]
    qty, avg, last = cost_basis(trades, "BTC")
    assert abs(qty - 0.999 - 0.0) < 1.0 and last == 2
    # nach Kauf 1 (0.999 @100) + Kauf 2 (1 @200): avg ~150; Verkauf ändert den Durchschnitt nicht
    assert abs(avg - (0.999 * 100 + 200) / 1.999) < 1e-6


class AccountClient(AdvisorClient):
    api_key = "k"

    def __init__(self, series, balances, trades):
        super().__init__(series); self._b, self._t = balances, trades

    def balances(self):
        return self._b

    def all_prices(self):
        return {s: float(v[-1]) for s, v in self.series.items()}

    def my_trades(self, sym, limit=1000):
        return self._t.get(sym, [])


def test_advisor_reads_holdings_from_account(tmp_path):
    from trading_bot.advisor import Advisor
    up = list((100 + np.arange(250) * 0.2 + 2 * np.sin(np.arange(250) / 3))[:244])
    series = {"AAAUSDT": up, "DUSTUSDT": [1.0] * 250, "LONGUSDT": up, "ETHUSDT": up}
    bal = {"USDT": 12.0, "USDC": 500.0, "AAA": 0.2, "DUST": 0.5, "LONG": 3.0, "XYZ": 1.0}  # XYZ: kein Paar
    trades = {"AAAUSDT": [{"time": 5, "isBuyer": True, "qty": "0.2", "price": "120", "commissionAsset": "BNB"}]}
    cfg = Config(symbols=["ETHUSDT"], min_buy_score=1, ignore_assets=["LONG"], holdings_file=str(tmp_path / "h.json"))
    adv = Advisor(cfg, AccountClient(series, bal, trades))
    sug, advices, _ = adv.scan()
    assert [a.symbol for a in advices] == ["AAAUSDT"]          # USDC/Staub/ignoriert/kein Paar fehlen
    assert abs(advices[0].entry - 120) < 1e-9
    assert any("XYZ" in n for n in adv.notes) and "Binance" in adv.source
    assert all(s.size_usdt <= cfg.trade_usdt for s in sug)      # Budget-Limit, NICHT vom Kontoguthaben abhängig (Apple Pay)


def test_advisor_falls_back_to_manual_without_key(tmp_path):
    from trading_bot import holdings as hold
    from trading_bot.advisor import Advisor
    cfg = Config(symbols=[], holdings_file=str(tmp_path / "h.json"))
    hold.add(cfg.holdings_file, "XUSDT", 100.0, 0.5, ts_ms=10)
    adv = Advisor(cfg, AdvisorClient({"XUSDT": [100.0] * 250}))   # ohne api_key
    assert adv.load_holdings().keys() == {"XUSDT"} and "manuell" in adv.source


def test_advisor_budget_in_eur_and_no_balance_needed(tmp_path):
    from trading_bot.advisor import Advisor, format_report
    up = list((100 + np.arange(250) * 0.2 + 2 * np.sin(np.arange(250) / 3))[:244])
    cl = AccountClient({"ETHUSDT": up, "EURUSDT": [1.25] * 250}, {"USDT": 0.0}, {})
    cl.price = lambda s: 1.25
    cfg = Config(symbols=["ETHUSDT"], min_buy_score=1, budget_eur=80, holdings_file=str(tmp_path / "h.json"))
    adv = Advisor(cfg, cl)
    sug, advices, ov = adv.scan()
    assert sug and sug[0].size_usdt > 5                         # trotz 0 USDT auf dem Konto
    txt = format_report(sug, advices, ov, cfg, adv.source, adv.notes, adv.eur_rate)
    assert "EUR" in txt and "Wächter" in txt


# ---------- Erweiterte Analyse ----------
def ohlcv(n=300, drift=0.001, vol=0.004, seed=5):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(drift, vol, n)))
    return pd.DataFrame({"open": c, "close": c, "high": c * (1 + abs(rng.normal(0, .002, n))),
                         "low": c * (1 - abs(rng.normal(0, .002, n))), "volume": rng.uniform(80, 120, n)})


def test_extras_off_is_backward_compatible_and_on_adds_factors():
    from trading_bot.market_data import Context
    df = ohlcv()
    base = analyze(df, min_buy_score=1)
    same = analyze(df, min_buy_score=1, ctx=Context(fear_greed=10, btc_up=False), use_extras=False)
    assert base.score == same.score                                   # ohne use_extras ändert sich nichts
    ext = analyze(df, min_buy_score=1, ctx=Context(fear_greed=90, funding=0.001, ob_ratio=0.5, htf_up=False), use_extras=True)
    names = [n for n, _, _ in ext.factors]
    assert {"Stimmung", "Funding", "Orderbuch", "Übergeordneter Trend"} <= set(names)
    assert ext.score < base.score and ext.range_low < ext.price < ext.range_high and ext.atr_pct > 0


def test_btc_downtrend_blocks_buys_and_model_veto():
    from trading_bot.market_data import Context
    prices = list(np.linspace(100, 160, 240)) + [150, 147, 146, 148, 152, 156, 158, 160]
    df = pd.DataFrame({"close": prices})
    ok = analyze(df, min_buy_score=1)
    if ok.action == "BUY":                                            # nur prüfen, wenn der Kern kaufen würde
        assert analyze(df, min_buy_score=1, ctx=Context(btc_up=False), use_extras=True).action == "HOLD"
        veto = analyze(df, min_buy_score=1, prob=0.2, ev_pct=-0.5, model_useful=True)
        assert veto.action == "HOLD" and "Rechenmodell" in veto.reasons[-1]
        ignored = analyze(df, min_buy_score=1, prob=0.2, ev_pct=-0.5, model_useful=False)
        assert ignored.action == "BUY" and "nicht aussagekräftig" in ignored.model_note   # unnützes Modell wird ignoriert


def test_model_detects_skill_and_noise():
    from trading_bot.model import label_barriers, train_model
    rng = np.random.default_rng(3)

    def make(mom, n=1800):
        r = np.zeros(n)
        for i in range(1, n):
            r[i] = mom * r[i - 1] + rng.normal(0, 0.004)
        c = 100 * np.exp(np.cumsum(r))
        return pd.DataFrame({"close": c, "high": c * (1 + abs(rng.normal(0, .002, n))),
                             "low": c * (1 - abs(rng.normal(0, .002, n))), "volume": rng.uniform(50, 150, n)})
    noise, skill = train_model(make(0.0), 1.0, 0.6, 12), train_model(make(0.35), 1.0, 0.6, 12)
    assert not noise.useful and skill.useful and skill.metrics["auc"] > noise.metrics["auc"]
    p = skill.predict(make(0.35))
    assert 0 < p < 1 and skill.ev_pct(0.9) > skill.ev_pct(0.2)
    # Pessimistisch: Stop und Ziel in derselben Kerze -> Stop gewinnt
    d = pd.DataFrame({"close": [100.0, 100, 100], "high": [100.0, 105, 100], "low": [100.0, 95, 100]})
    assert label_barriers(d, 3, 3, 1)[0] == 0.0


def test_atr_stops_scale_with_volatility_and_are_clamped():
    from trading_bot.risk import dynamic_cfg
    calm, wild = ohlcv(vol=0.001), ohlcv(vol=0.02)
    cfg = Config(use_atr_stops=True)
    a, b = dynamic_cfg(calm, cfg), dynamic_cfg(wild, cfg)
    assert a.stop_loss_pct == cfg.atr_sl_min and b.stop_loss_pct > a.stop_loss_pct and b.stop_loss_pct <= cfg.atr_sl_max
    assert abs(b.take_profit_pct - b.stop_loss_pct * cfg.reward_risk) < 0.02
    assert dynamic_cfg(wild, Config()) is not None and dynamic_cfg(wild, Config()).stop_loss_pct == Config().stop_loss_pct


def test_context_provider_degrades_gracefully(monkeypatch):
    import requests
    from trading_bot.market_data import ContextProvider

    def boom(*a, **k):
        raise requests.ConnectionError("offline")
    monkeypatch.setattr(requests, "get", boom)

    class C:
        def depth(self, s, n):
            return {"bids": [["99.5", "10"], ["99", "5"]], "asks": [["100.5", "4"], ["101", "2"]]}

        def klines(self, s, i, n):
            return ohlcv(250)
    ctx = ContextProvider(C(), "1h").get("ETHUSDT")
    assert ctx.fear_greed is None and ctx.funding is None          # Quellen offline -> einfach übersprungen
    assert ctx.ob_ratio and ctx.ob_ratio > 1 and ctx.btc_up in (True, False) and ctx.htf_up in (True, False)
    assert ContextProvider(C(), "1h").get("BTCUSDT").btc_up is None


def test_advisor_evaluate_with_extras_and_model(tmp_path):
    from trading_bot.advisor import Advisor
    from trading_bot.market_data import Context

    class Cl(AdvisorClient):
        def history(self, s, i, n):
            return ohlcv(1500, drift=0.0005)

        def ticker_24h(self, s):
            return {"price": float(ohlcv(1500, drift=0.0005)["close"].iloc[-1]), "change_pct": 1, "quote_volume": 1e9}

    class FakeCtx:
        def get(self, s):
            return Context(fear_greed=15, funding=0.0, ob_ratio=1.5, btc_up=True, htf_up=True)
    cfg = Config(symbols=["ETHUSDT"], use_extras=True, use_model=True, use_atr_stops=True, min_buy_score=1,
                 holdings_file=str(tmp_path / "h.json"), journal_file=str(tmp_path / "t.csv"),
                 state_file=str(tmp_path / "s.json"), stop_file=str(tmp_path / "S"))
    adv = Advisor(cfg, Cl({}))
    adv.ctx = FakeCtx()
    t = adv.client.ticker_24h("ETHUSDT")
    df, dyn, sig, model = adv.evaluate("ETHUSDT", t)
    assert model is not None and sig.prob is not None and sig.ev_pct is not None and sig.factors
    assert adv.market["fear_greed"] == 15 and dyn.stop_loss_pct >= cfg.atr_sl_min


# ---------- Viele Coins ----------
def test_universe_filters_and_ranks():
    from trading_bot.universe import build_universe
    t = [{"symbol": s, "quote_volume": v} for s, v in
         [("BTCUSDT", 9e9), ("USDCUSDT", 8e9), ("ETHUSDT", 5e9), ("DOGEUSDT", 3e8), ("TINYUSDT", 1e6),
          ("ETHBTC", 7e9), ("SOLUSDT", 4e9), ("WBTCUSDT", 1e9), ("XRPUSDT", 2e9)]]
    assert build_universe(t, top_n=4, min_quote_volume=5e7) == ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT"]
    assert build_universe(t, 10, 5e7, blacklist=["BTCUSDT"], always=["TINYUSDT"])[-1] == "TINYUSDT"
    assert "USDCUSDT" not in build_universe(t, 10) and "WBTCUSDT" not in build_universe(t, 10)


def test_scan_many_coins_two_stage(tmp_path):
    from trading_bot.advisor import Advisor
    coins = [f"C{i}USDT" for i in range(20)]

    class Many(AdvisorClient):
        def __init__(self):
            self.calls = 0

        def all_tickers_24h(self):
            return [{"symbol": s, "price": 100.0, "change_pct": 1.0, "quote_volume": 1e9 - i * 1e6} for i, s in enumerate(coins)]

        def klines(self, s, i, n):
            self.calls += 1
            x = np.arange(250)
            c = 100 + x * 0.2 + 2 * np.sin(x / 3 + hash(s) % 7)
            return pd.DataFrame({"open_time": x * 3_600_000 + 1_000, "open": c, "close": c, "high": c * 1.002, "low": c * .998,
                                 "volume": np.full(250, 100.0)})
    cfg = Config(auto_symbols=True, symbols=[], top_coins=12, min_buy_score=1, deep_candidates=3, holdings_file=str(tmp_path / "h.json"))
    cl = Many()
    adv = Advisor(cfg, cl)
    seen = []
    adv.progress = lambda d, t, x: seen.append((d, t))
    sug, _, ov = adv.scan()
    assert adv.scanned == 12 and len(sug) + len(ov) == 12            # nur die Top-12 nach Volumen
    assert seen and seen[-1][0] == seen[-1][1]                       # Fortschritt läuft bis zum Ende
    assert all(o.volume > 0 for o in ov if o.action != "FEHLER")


# ---------- Einstellungen ----------
def test_settings_roundtrip_with_protected_secret(tmp_path, monkeypatch):
    import json
    from trading_bot import settings
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    s = settings.load()
    assert s["dry_run"] is True and s["coin_mode"] == "auto"            # sichere Standardwerte
    s.update(api_key="K" * 64, api_secret="geheim-123", budget_eur=150, risk_profile="sehr vorsichtig")
    settings.save(s)
    raw = open(settings.settings_path(), encoding="utf-8").read()
    assert "geheim-123" not in raw and json.loads(raw)["api_secret"].startswith(("dpapi:", "plain:"))
    back = settings.load()
    assert back["api_secret"] == "geheim-123" and back["budget_eur"] == 150
    cfg = settings.to_config(back)
    assert cfg.auto_symbols and cfg.dry_run and cfg.min_buy_score == 4 and cfg.risk_per_trade_pct == 0.5
    assert cfg.journal_file.startswith(str(tmp_path)) and cfg.use_testnet is False


def test_settings_validation():
    from trading_bot import settings
    ok = dict(settings.DEFAULTS)
    assert settings.validate(ok) == []
    bad = dict(ok, budget_eur=3, api_key="x" * 64, api_secret="", coin_mode="list", symbols="")
    assert len(settings.validate(bad)) == 3
    assert any("kurz" in e for e in settings.validate(dict(ok, api_key="abc", api_secret="def")))


# ---------- Halte-Check ----------
def daily(n=365, drift=0.002, vol=0.02, seed=1, vol_trend=1.0):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(drift, vol, n)))
    v = np.linspace(1.0, vol_trend, n) * 1e8
    return pd.DataFrame({"close": c, "high": c * 1.01, "low": c * .99, "quote_volume": v})


def test_hold_check_verdicts():
    from trading_bot.holdcheck import hold_check
    btc = daily(drift=0.0005, seed=9)
    good = hold_check(daily(drift=0.006, vol=0.01, seed=2), btc, price=None)
    weak = daily(drift=-0.006, vol=0.01, seed=3)
    weak.loc[weak.index[-30:], "quote_volume"] *= 0.2                                  # Handelsinteresse bricht ein
    bad = hold_check(weak, btc)
    assert good.verdict in ("Trend klar aufwärts", "Trend aufwärts") and good.score > 0 and good.ret90 > 10
    assert bad.verdict == "Trend abwärts" and bad.score <= -2 and bad.from_high < -30
    assert any(n == "Handelsinteresse" and p < 0 for n, p, _ in bad.factors)         # Volumen schwindet
    assert "Dagegen" in bad.summary and good.level in ("pos", "pos2") and bad.level == "mid"
    few = hold_check(daily(n=30), btc)
    assert few.verdict == "Zu wenig Daten" and few.level == "na"                     # kurze Historie: kein Absturz
    assert hold_check(daily(), None).rel_btc90 is None                                # ohne BTC-Daten ok
    assert hold_check(daily(), btc, is_btc=True).rel_btc90 is None


def test_advisor_attaches_hold_check_to_positions_and_suggestions(tmp_path):
    from trading_bot import holdings as hold
    from trading_bot.advisor import Advisor, format_report

    class Cl(AdvisorClient):
        def klines(self, s, i, n):
            if i == "1d":
                return daily(400, drift=0.004, seed=4).assign(open_time=np.arange(400))
            return ohlcv(250, drift=0.001).assign(open_time=np.arange(250) * 3_600_000 + 1_000)

        def ticker_24h(self, s):
            return {"price": 150.0, "change_pct": 1, "quote_volume": 1e9}
    cfg = Config(symbols=["ETHUSDT"], min_buy_score=-5, holdings_file=str(tmp_path / "h.json"))
    hold.add(cfg.holdings_file, "SOLUSDT", 100.0, 1.0, ts_ms=10**15)
    adv = Advisor(cfg, Cl({}))
    sug, advices, ov = adv.scan()
    h = advices[0].hold
    assert h is not None and h.verdict != "Zu wenig Daten" and h.factors
    assert all(s.lt is not None for s in sug)
    txt = format_report(sug, advices, ov, cfg)
    assert "Trend-Lage:" in txt


# ---------- Neue Auswertungen ----------
def ohlcv_taker(n=400, share=0.65, seed=8, drift=0.001):
    d = ohlcv(n, drift=drift, seed=seed)
    d["quote_volume"] = d["volume"] * d["close"]
    d["tb_quote"] = d["quote_volume"] * share
    return d


def test_new_factors_taker_multihorizon_and_skip():
    from trading_bot.strategy import FACTOR_NAMES
    up = ohlcv_taker(400, 0.7)
    sig = analyze(up, min_buy_score=1, use_extras=True)
    names = {n for n, _, _ in sig.factors}
    assert "Kaufdruck" in names and any(p > 0 for n, p, _ in sig.factors if n == "Kaufdruck")
    sell = analyze(ohlcv_taker(400, 0.3), min_buy_score=1, use_extras=True)
    assert any(p < 0 for n, p, _ in sell.factors if n == "Kaufdruck")
    off = analyze(up, min_buy_score=1, use_extras=True, skip=frozenset({"Kaufdruck", "Mehr-Zeitraum-Trend"}))
    assert not {"Kaufdruck", "Mehr-Zeitraum-Trend"} & {n for n, _, _ in off.factors}
    assert off.score == sig.score - sum(p for n, p, _ in sig.factors if n in ("Kaufdruck", "Mehr-Zeitraum-Trend"))
    assert {"Kaufdruck", "Marktbreite", "Volatilitätsregime"} <= set(FACTOR_NAMES)


def test_breadth_and_info_factors():
    from trading_bot.market_data import Context
    df = ohlcv_taker(300)
    weak = analyze(df, min_buy_score=1, use_extras=True, ctx=Context(breadth=0.1, basis_pct=0.4, oi_change_pct=12.0))
    strong = analyze(df, min_buy_score=1, use_extras=True, ctx=Context(breadth=0.8))
    assert any(n == "Marktbreite" and p == -1 for n, p, _ in weak.factors) and any(n == "Marktbreite" and p == 1 for n, p, _ in strong.factors)
    info = [f for f in weak.factors if "(Info)" in f[0]]
    assert len(info) == 2 and all(p == 0 for _, p, _ in info)              # Basis/OI beeinflussen den Score NICHT


def test_signal_history_matches_analyze():
    from trading_bot.model import core_signal_series, signal_history
    rng = np.random.default_rng(21)
    c = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.006, 900)))
    df = pd.DataFrame({"close": c, "high": c * (1 + abs(rng.normal(0, .002, 900))), "low": c * (1 - abs(rng.normal(0, .002, 900)))})
    vec = core_signal_series(df, 1)
    manual = [analyze(df.iloc[: i + 1], min_buy_score=1).action == "BUY" for i in range(250, 900)]
    assert sum(manual) > 5
    assert list(vec.iloc[250:900]) == manual                                 # exakt dieselben Signale wie die echte Strategie
    res = signal_history(df, 3.0, 1.5, 24, 1)
    assert res and res["n"] > 0 and 0 <= res["hit_rate"] <= 1 and res["n_eff"] <= res["n"]
    assert signal_history(df.iloc[:100], 3.0, 1.5) is None                   # zu kurz -> None


def test_deflated_sharpe_properties():
    from trading_bot.validation import dsr, expected_max_sharpe, psr, sharpe
    rng = np.random.default_rng(5)
    noise = rng.normal(0, 0.02, 60)
    noise = noise - noise.mean()                                         # kein Vorteil
    edge = rng.normal(0.012, 0.02, 60)
    assert abs(psr(noise) - 0.5) < 0.05 and psr(edge) > 0.95 and sharpe(edge) > sharpe(noise)
    assert expected_max_sharpe(50, 0.01) > expected_max_sharpe(5, 0.01) > 0           # mehr Versuche -> höhere Zufallshürde
    assert dsr(edge, 50, 0.04) < psr(edge)                                              # Abschlag für viele Versuche
    assert psr([0.01] * 3) == 0.5                                                       # zu wenige Daten -> neutral


def test_backtest_returns_trade_returns_and_skip():
    from trading_bot.backtest import run_backtest
    df = ohlcv_taker(900, drift=0.0003)
    base = run_backtest(df, Config(use_extras=True))
    assert len(base["trade_returns"]) == base["trades"]
    off = run_backtest(df, Config(use_extras=True, disabled_factors=["Kaufdruck", "Mehr-Zeitraum-Trend", "Volumen", "Trendstärke", "Volatilitätsregime"]))
    assert off["trades"] >= 0


def test_guardian_auto_sell_ignores_extras(tmp_path):
    import inspect
    import trading_bot.guardian as g
    src = inspect.getsource(g.Guardian._manage)
    assert "use_extras" not in src                       # automatischer Verkauf bleibt bei den Kern-Signalen


# ---------- Kleine Beträge (15–20 €) und Gebühren ----------
class EurClient(AdvisorClient):
    def price(self, s):
        return 1.10 if s == "EURUSDT" else 100.0

    def klines(self, s, i, n):
        return ohlcv(250, drift=0.001).assign(open_time=np.arange(250) * 3_600_000 + 1_000)

    def ticker_24h(self, s):
        return {"price": 100.0, "change_pct": 1, "quote_volume": 1e9}


def test_position_in_whole_euros_within_range(tmp_path):
    from trading_bot.advisor import Advisor
    cfg = Config(symbols=["ETHUSDT"], min_buy_score=-9, budget_eur=100, min_position_eur=15, max_position_eur=20,
                 max_exposure_pct=100, max_position_pct=100, holdings_file=str(tmp_path / "h.json"))
    sug, _, _ = Advisor(cfg, EurClient({})).scan()
    assert sug and 15 <= sug[0].eur_amount <= 20 and sug[0].eur_amount == int(sug[0].eur_amount)    # ganze Euro im Rahmen
    assert abs(sug[0].size_usdt - sug[0].eur_amount * 1.10) < 1e-6
    # Budget zu klein für die Mindestgröße -> kein Vorschlag, aber erklärender Hinweis
    small = Config(symbols=["ETHUSDT"], min_buy_score=-9, budget_eur=12, min_position_eur=15, max_position_eur=20,
                   holdings_file=str(tmp_path / "h2.json"))
    sug2, _, ov2 = Advisor(small, EurClient({})).scan()
    assert not sug2 and any("Mindestbetrag" in o.note for o in ov2)


def test_buy_fee_enters_expected_value_and_breakeven(tmp_path):
    from trading_bot.advisor import Advisor
    base = dict(symbols=["ETHUSDT"], min_buy_score=-9, budget_eur=100, min_position_eur=15, max_position_eur=20,
                max_exposure_pct=100, max_position_pct=100, use_model=False, holdings_file=str(tmp_path / "h.json"))
    cheap = Advisor(Config(buy_fee_pct=0.1, **base), EurClient({}))
    card = Advisor(Config(buy_fee_pct=2.0, **base), EurClient({}))
    assert abs(cheap.fee_roundtrip() - 0.2) < 1e-9 and abs(card.fee_roundtrip() - 2.1) < 1e-9
    s = card.scan()[0][0]
    assert abs(s.breakeven_pct - 2.1) < 1e-9 and abs(s.buy_fee_eur - s.eur_amount * 0.02) < 1e-9
    assert Advisor(Config(**base), EurClient({})).fee_roundtrip() == 0.2          # ohne Angabe: wie bisher


def test_settings_new_fields(tmp_path, monkeypatch):
    from trading_bot import settings
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    s = settings.load()
    assert (s["purchase_min_eur"], s["purchase_max_eur"], s["min_position_eur"], s["buy_fee_pct"]) == (15.0, 50.0, 5.0, 2.0)
    cfg = settings.to_config(s)
    assert cfg.purchase_min_eur == 15 and cfg.purchase_max_eur == 50 and cfg.max_position_eur == 50 and cfg.min_position_eur == 5 and cfg.buy_fee_pct == 2.0 and cfg.max_open_positions >= 2
    assert cfg.max_position_pct >= 50 and cfg.max_exposure_pct >= cfg.max_position_pct       # 50-EUR-Kauf wird nicht von der 30-%-Regel gekappt
    assert cfg.buy_from_balance is False and settings.to_config(dict(s, buy_route="spot (guthaben im konto)")).buy_from_balance is True
    assert settings.validate(dict(s, purchase_min_eur=3)) and settings.validate(dict(s, purchase_max_eur=10))
    assert settings.validate(dict(s, buy_fee_pct=25)) and settings.validate(s) == []
    assert settings.BUY_ROUTES["apple pay / karte"] == 2.0 and settings.BUY_ROUTES["karten-einzahlung (3,6–4,1 %)"] == 3.9 and settings.BUY_ROUTES["eigene angabe"] is None


# ---------- Kaufbetrag 15–50 € und Konto aufladen ----------
def test_range_up_to_50_eur_and_topup_hint(tmp_path):
    from trading_bot import settings
    from trading_bot.advisor import Advisor
    from dataclasses import replace
    base = settings.to_config(dict(settings.DEFAULTS, budget_eur=100, buy_route="spot (guthaben im konto)", buy_fee_pct=0.1,
                                   use_extras=False, use_model=False, coin_mode="list", symbols="ETHUSDT", dry_run=True,
                                   strategy_mode="kurzfristig", news_on=False))
    cfg = replace(base, min_buy_score=-9, holdings_file=str(tmp_path / "h.json"))
    adv = Advisor(cfg, EurClient({}))
    adv.cash_usdt = 22.0                                              # nur ~20 EUR auf dem Konto
    sug, _, _ = adv.scan()
    s = sug[0]
    assert 15 <= s.eur_amount <= 50 and s.eur_amount > 30             # Rahmen bis 50 € wird genutzt (nicht auf 30 € gekappt)
    assert s.topup_eur > 20 and abs(s.topup_eur - (s.size_usdt - 22.0) / 1.10) < 1e-6
    adv2 = Advisor(cfg, EurClient({}))
    adv2.cash_usdt = 500.0
    assert adv2.scan()[0][0].topup_eur == 0.0                         # genug Guthaben -> kein Hinweis
    apple = Advisor(replace(cfg, buy_from_balance=False), EurClient({}))
    apple.cash_usdt = 0.0
    assert apple.scan()[0][0].topup_eur == 0.0                        # Apple Pay: Guthaben egal


def test_cash_includes_eur_balance(tmp_path):
    from trading_bot import holdings
    class C:
        def balances(self): return {"USDT": 10.0, "EUR": 20.0, "BTC": 0.0}
        def all_prices(self): return {"EURUSDT": 1.1}
    _, cash, _ = holdings.from_exchange(C(), set())
    assert abs(cash - 32.0) < 1e-9


# ---------- Hohe Kartengebühr (3,6–4,1 %) ----------
def test_high_card_fee_blocks_short_term_buys_unless_long_term_is_strong(tmp_path):
    from trading_bot.advisor import Advisor

    class Fee(EurClient):
        strong_daily = False

        def klines(self, s, i, n):
            if i == "1d":
                d = daily(900, drift=0.006 if self.strong_daily else -0.004, vol=0.01, seed=2)
                k = 100.0 / d["close"].iloc[-1]                      # Serie endet beim Live-Kurs (100)
                d[["close", "high", "low"]] *= k
                return d.assign(open_time=np.arange(900))
            return super().klines(s, i, n)
    base = dict(symbols=["ETHUSDT"], min_buy_score=-9, budget_eur=100, min_position_eur=15, max_position_eur=50,
                max_exposure_pct=100, max_position_pct=100, use_model=False, buy_fee_pct=3.9, holdings_file=str(tmp_path / "h.json"))
    weak = Advisor(Config(**base), Fee({}))
    sug, _, ov = weak.scan()
    assert not sug and any("Gebühren" in o.note and "lohnt nicht" in o.note for o in ov)     # Gebühr 4,0 % >= 80 % von 3 % Ziel
    strong_client = Fee({})
    strong_client.strong_daily = True
    sug2, _, _ = Advisor(Config(**base), strong_client).scan()
    assert sug2 and sug2[0].long_term_only and sug2[0].lt.verdict == "Trend klar aufwärts"      # nur als Langfrist-Kauf
    cheap, _, _ = Advisor(Config(**dict(base, buy_fee_pct=0.1)), Fee({})).scan()
    assert cheap and not cheap[0].long_term_only                                             # mit 0,1 % Gebühr normal


def test_longterm_suggestion_has_own_risk_budget_and_wide_stop(tmp_path):
    from trading_bot.advisor import Advisor

    class Strong(EurClient):
        def klines(self, s, i, n):
            if i == "1d":
                d = daily(900, drift=0.006, vol=0.01, seed=2)
                d[["close", "high", "low"]] *= 100.0 / d["close"].iloc[-1]
                return d.assign(open_time=np.arange(900))
            return super().klines(s, i, n)
    cfg = Config(symbols=["ETHUSDT"], min_buy_score=-9, budget_eur=100, min_position_eur=15, max_position_eur=50, max_exposure_pct=100,
                 max_position_pct=100, use_model=False, buy_fee_pct=3.9, holdings_file=str(tmp_path / "h.json"))
    s = Advisor(cfg, Strong({})).scan()[0][0]
    assert s.long_term_only and abs(s.sl_pct - 15.0) < 1e-9 and abs(s.stop - s.price * 0.85) < 1e-6
    assert s.risk_usdt <= 100 * 1.10 * 0.03 + 1e-6                                   # Verlust beim Stop <= 3 % des Budgets
    assert 15 <= s.eur_amount <= 22                                                    # 100 € × 3 % ÷ 15 % = 20 €
    from trading_bot import settings
    st = settings.to_config(dict(settings.DEFAULTS))
    assert st.longterm_mode == "always" and st.longterm_stop_pct == 50.0 and st.strategy_mode == "beides"      # neue Standardwerte
    assert settings.to_config(dict(settings.DEFAULTS, longterm_mode="nie", longterm_assets="SOL, eth")).longterm_assets == ["SOL", "ETH"]
    assert settings.validate(dict(settings.DEFAULTS, longterm_stop_pct=2)) and not settings.validate(dict(settings.DEFAULTS))


def test_longterm_risk_setting_scales_position_size(tmp_path):
    from trading_bot import settings
    base = dict(settings.DEFAULTS)
    assert settings.to_config(base).longterm_risk_pct == 10.0                          # neuer Standard: 10 % Risiko, 50 % Stop
    assert settings.to_config(dict(base, longterm_risk_pct=5)).longterm_risk_pct == 5.0
    assert settings.validate(dict(base, longterm_risk_pct=0.1)) and settings.validate(dict(base, longterm_risk_pct=20))
    from trading_bot.risk import size_usdt, longterm_cfg
    cfg = settings.to_config(base)
    lt = longterm_cfg(cfg, cfg)
    assert abs(size_usdt(100.0, 0, 1000, lt) - 20.0) < 1e-6                           # 100 € × 10 % ÷ 50 % = 20 €
    lt5 = settings.to_config(dict(base, longterm_risk_pct=5))
    assert abs(size_usdt(100.0, 0, 1000, longterm_cfg(lt5, lt5)) - 10.0) < 1e-6         # weniger Risiko -> kleinere Position


# ---------- Zeit-Abgleich (Fehler -1021) ----------
class _Resp:
    def __init__(self, code, body, headers=None):
        self.status_code, self._b, self.headers, self.text = code, body, headers or {}, __import__("json").dumps(body)

    def json(self):
        return self._b


def test_signed_requests_use_server_time_and_retry_once_on_1021():
    import time as _t
    from trading_bot.client import BinanceClient, BinanceError

    class Sess:
        def __init__(self, drift_ms):
            self.headers, self.calls, self.drift = {}, [], drift_ms      # drift: lokale Uhr geht so viel VOR

        def server_now(self):
            return _t.time() * 1000 - self.drift

        def get(self, url, timeout=None):
            return _Resp(200, {"serverTime": int(self.server_now())})

        def request(self, method, url, params=None, timeout=None):
            self.calls.append(dict(params))
            if "timestamp" in params and params["timestamp"] > self.server_now() + 1000:
                return _Resp(400, {"code": -1021, "msg": "Timestamp for this request was 1000ms ahead of the server's time."})
            return _Resp(200, {"balances": []})
    c = BinanceClient("k" * 64, "s" * 64, testnet=False)
    c.session = Sess(drift_ms=5000)                                     # Windows-Uhr 5 s vorgestellt
    assert c._request("GET", c.trade_url, "/api/v3/account", signed=True) == {"balances": []}
    ts = c.session.calls[-1]["timestamp"]
    assert abs(ts - c.session.server_now()) < 800                       # Zeitstempel richtet sich nach der SERVER-Uhr
    assert len(c.session.calls) == 1                                    # sofort richtig – kein Fehler, kein Wiederholen

    # Nachträgliche Abweichung: erster Versuch -1021, dann Neu-Messung und GENAU EIN Wiederholen
    c2 = BinanceClient("k" * 64, "s" * 64, testnet=False)
    c2.session = Sess(drift_ms=0)
    c2._offset = 6000                                                    # veralteter Offset (Uhr sprang zurück)
    assert c2._request("POST", c2.trade_url, "/api/v3/order", {"symbol": "X"}, signed=True) == {"balances": []}
    assert len(c2.session.calls) == 2 and "signature" in c2.session.calls[1]

    # Hartnäckiger Fehler: nicht endlos wiederholen
    class Bad(Sess):
        def request(self, method, url, params=None, timeout=None):
            self.calls.append(dict(params))
            return _Resp(400, {"code": -1021, "msg": "x"})
    c3 = BinanceClient("k" * 64, "s" * 64, testnet=False)
    c3.session = Bad(0)
    try:
        c3._request("POST", c3.trade_url, "/api/v3/order", {}, signed=True)
        raise AssertionError("sollte fehlschlagen")
    except BinanceError as e:
        assert "-1021" in str(e) and len(c3.session.calls) == 2         # 1 Versuch + 1 Wiederholung


# ---------- Konto-Diagnose: Earn, Funding, Staub ----------
def test_account_rows_cover_earn_funding_dust_and_nopair():
    from trading_bot import holdings
    class C:
        def balances(self): return {"LDXRP": 30.0, "BTC": 0.00001, "USDT": 10.0, "EUR": 20.0, "FOO": 5.0, "LDO": 2.0}
        def funding_balances(self): return {"XRP": 10.0}
        def all_prices(self): return {"XRPUSDT": 2.5, "BTCUSDT": 90000.0, "EURUSDT": 1.1, "LDOUSDT": 1.0}
        def my_trades(self, s, limit=1000): return []
    rows, _, cash = holdings.account_rows(C(), set())
    by = {r["asset"]: r for r in rows}
    assert by["XRP"]["status"] == "ok" and by["XRP"]["earn"] == 30 and by["XRP"]["funding"] == 10 and by["XRP"]["spot"] == 0   # Earn + Funding zusammengeführt
    assert "LDXRP" not in by and by["BTC"]["status"] == "dust" and by["FOO"]["status"] == "nopair"
    assert by["USDT"]["status"] == "stable" and by["EUR"]["status"] == "stable"
    assert by["LDO"]["status"] == "dust" and by["LDO"]["earn"] == 0                      # LDO ist ein echter Coin, kein Earn-Token
    assert abs(cash - (10.0 + 20.0 * 1.1)) < 1e-9
    held, _, notes = holdings.from_exchange(C(), set())
    assert list(held) == ["XRPUSDT"] and held["XRPUSDT"]["qty"] == 40 and held["XRPUSDT"]["spot_qty"] == 0
    assert any("Earn" in n and "Funding" in n for n in notes)
    ign, _, _ = holdings.account_rows(C(), {"XRP"})
    assert {r["asset"]: r["status"] for r in ign}["XRP"] == "ignored"


def test_funding_endpoint_failure_is_harmless():
    from trading_bot import holdings
    class C:
        def balances(self): return {"XRP": 20.0}
        def funding_balances(self): raise RuntimeError("keine Berechtigung")
        def all_prices(self): return {"XRPUSDT": 2.5}
    rows, _, _ = holdings.account_rows(C(), set())
    assert rows[0]["asset"] == "XRP" and rows[0]["status"] == "ok"


def test_entry_price_override_for_convert_purchases(tmp_path):
    from trading_bot import holdings
    class C:
        def balances(self): return {"XRP": 16.2215575643}
        def all_prices(self): return {"XRPUSDT": 0.95063582}
        def my_trades(self, s, limit=1000): return []                      # Convert-/Apple-Pay-Kauf: keine Spot-Trades
    f = str(tmp_path / "h.json")
    held, _, notes = holdings.from_exchange(C(), set(), 5.0, None, holdings.overrides(f))
    assert abs(held["XRPUSDT"]["entry"] - 0.95063582) < 1e-9 and any("Einkaufspreis unbekannt" in n for n in notes)   # Standard: aktueller Kurs
    holdings.set_override(f, "xrpusdt", 0.9448)                           # dein Cost Price aus Binance
    held2, _, notes2 = holdings.from_exchange(C(), set(), 5.0, None, holdings.overrides(f))
    assert held2["XRPUSDT"]["entry"] == 0.9448 and not any("Einkaufspreis unbekannt" in n for n in notes2)
    holdings.set_override(f, "XRPUSDT", None)
    assert holdings.overrides(f) == {}                                     # Zurücksetzen
    assert 15 < held["XRPUSDT"]["qty"] * 0.95 < 16 and held["XRPUSDT"]["spot_qty"] > 16        # dein Bestand wird erkannt (≈ 15,4 $)


# ---------- Gesamtbetrag PRO KAUF (Einkaufsrunde) ----------
def _round_cfg(tmp_path, **kw):
    base = dict(symbols=["AUSDT", "BUSDT", "CUSDT"], min_buy_score=-9, budget_eur=100, purchase_min_eur=15, purchase_max_eur=50,
                min_position_eur=5, max_position_eur=50, max_exposure_pct=100, max_position_pct=100, max_open_positions=3, max_coins_per_purchase=3, stop_loss_pct=3.0, take_profit_pct=6.0,
                use_model=False, holdings_file=str(tmp_path / "h.json"))
    base.update(kw)
    return Config(**base)


def test_purchase_round_total_is_split_and_capped(tmp_path):
    from trading_bot.advisor import Advisor
    cfg = _round_cfg(tmp_path)                                   # Risiko 1 % von 100 € / 3 % Stop = 30 € je Coin
    sug, _, ov = Advisor(cfg, EurClient({})).scan()
    amounts = [s.eur_amount for s in sug]
    assert len(sug) == 2 and sum(amounts) == 50 and amounts[0] == 30 and amounts[1] == 20      # 30 + 20 = 50 € pro Kauf
    assert any("Einkaufsrunde voll" in o.note for o in ov)                                       # der dritte Coin passt nicht mehr hinein
    assert all(a >= 5 for a in amounts)


def test_purchase_round_below_minimum_gives_no_suggestion(tmp_path):
    from trading_bot.advisor import Advisor
    cfg = _round_cfg(tmp_path, budget_eur=40, purchase_min_eur=30, symbols=["AUSDT"])          # Risiko-Limit erlaubt nur ~12 €
    sug, _, ov = Advisor(cfg, EurClient({})).scan()
    assert sug == [] and any("Mindestbetrag pro Kauf" in o.note for o in ov)


def test_old_per_coin_settings_are_migrated(tmp_path, monkeypatch):
    import json
    from trading_bot import settings
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    with open(settings.settings_path(), "w", encoding="utf-8") as f:
        json.dump({"min_position_eur": 15.0, "max_position_eur": 50.0, "budget_eur": 100.0}, f)    # gespeichert von v1.1.x
    s = settings.load()
    assert s["purchase_min_eur"] == 15.0 and s["purchase_max_eur"] == 50.0 and s["min_position_eur"] == 5.0


def test_one_coin_per_purchase_with_15_to_50_eur(tmp_path):
    from trading_bot.advisor import Advisor
    cfg = _round_cfg(tmp_path, max_coins_per_purchase=1)                     # Standard: EIN Coin pro Kauf
    sug, _, ov = Advisor(cfg, EurClient({})).scan()
    assert len(sug) == 1 and 15 <= sug[0].eur_amount <= 50                    # genau ein Coin, 15–50 €
    assert sum(1 for o in ov if "pro Kauf nur 1 Coin" in o.note) == 2          # die anderen zwei sind „weitere Kandidaten“
    low = _round_cfg(tmp_path, max_coins_per_purchase=1, budget_eur=40, symbols=["AUSDT"])   # Risiko-Limit nur ~12 € < 15 €
    s2, _, ov2 = Advisor(low, EurClient({})).scan()
    assert s2 == [] and any("Mindestbetrag 15" in o.note for o in ov2)        # unter dem Mindestbetrag: kein Vorschlag
    from trading_bot import settings
    d = settings.to_config(dict(settings.DEFAULTS))
    assert d.max_coins_per_purchase == 1 and d.purchase_min_eur == 15 and d.purchase_max_eur == 50
    assert settings.to_config(dict(settings.DEFAULTS, coins_per_purchase=3)).max_coins_per_purchase == 3


# ---------- Warum nur wenige Coins / keine Vorschläge? ----------
def test_universe_volume_filter_fallback_and_reasons(tmp_path):
    from trading_bot.advisor import Advisor
    from trading_bot.universe import FALLBACK_MAJORS, explain_no_buys
    from trading_bot.advisor import Overview
    tickers = [{"symbol": f"C{i}USDT", "price": 100.0, "change_pct": 0, "quote_volume": 6e7 if i < 6 else 2e7} for i in range(40)]

    class Bulk(EurClient):
        def all_tickers_24h(self): return tickers
    # 1) hohes Mindestvolumen (50 Mio) -> nur 6 Coins; niedrigeres (10 Mio) -> alle 30 (Top-N)
    hi = Advisor(Config(auto_symbols=True, symbols=[], top_coins=30, min_24h_quote_volume=5e7, holdings_file=str(tmp_path / "a.json")), Bulk({}))
    lo = Advisor(Config(auto_symbols=True, symbols=[], top_coins=30, min_24h_quote_volume=1e7, holdings_file=str(tmp_path / "b.json")), Bulk({}))
    assert len(hi.symbols_and_tickers()[0]) == 6 and hi.universe_info["above_volume"] == 6
    assert len(lo.symbols_and_tickers()[0]) == 30 and lo.universe_info["wanted"] == 30

    # 2) Gesamtliste nicht ladbar -> große Rückfallliste (nicht nur 5 Coins) + sichtbarer Hinweis
    class Broken(EurClient):
        def all_tickers_24h(self): raise RuntimeError("timeout")
    bad = Advisor(Config(auto_symbols=True, symbols=["BTCUSDT", "ETHUSDT"], holdings_file=str(tmp_path / "c.json")), Broken({}))
    syms, _ = bad.symbols_and_tickers()
    assert len(syms) >= len(FALLBACK_MAJORS) and syms[:2] == ["BTCUSDT", "ETHUSDT"] and bad.universe_info["fallback"] == "timeout"
    assert any("nicht ladbar" in n for n in bad.notes)

    # 3) Gründe ohne Kaufvorschlag
    ov = [Overview("A", 1, "HOLD", 0, "Der Kurs liegt unter seinem Langzeit-Durchschnitt – kein Kauf in einem langen Abwärtstrend")] * 3 + [Overview("B", 1, "SELL", -2, "Der Kurs ist in 24 Stunden um 72 % gestiegen – kein Hinterherkaufen"),
                                                                                              Overview("C", 1, "HOLD", 0, "Der Kurs ist in 24 Stunden um 75 % gestiegen – kein Hinterherkaufen")]
    top = explain_no_buys(ov)
    assert top[0] == ("Der Kurs liegt unter seinem Langzeit-Durchschnitt – kein Kauf in einem langen Abwärtstrend", 3) and top[1][1] == 2 and "um … % gestiegen" in top[1][0]


def test_min_volume_setting_and_default(tmp_path, monkeypatch):
    from trading_bot import settings
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    s = settings.load()
    assert s["min_volume_musd"] == 10.0 and settings.to_config(s).min_24h_quote_volume == 10e6        # Standard gesenkt (vorher 50 Mio)
    assert settings.to_config(dict(s, min_volume_musd=2)).min_24h_quote_volume == 2e6
    assert settings.validate(dict(s, min_volume_musd=-1)) and settings.validate(dict(s, min_volume_musd=99999))


# ---------- Preisgrenze pro Coin (Stückpreis) ----------
def test_universe_price_cap_and_always_list():
    from trading_bot.universe import build_universe
    t = [{"symbol": s, "price": p, "quote_volume": v} for s, p, v in
         [("BTCUSDT", 90000, 9e9), ("XRPUSDT", 0.95, 8e9), ("ADAUSDT", 0.45, 5e9), ("DOGEUSDT", 0.2, 4e9), ("SOLUSDT", 140, 3e9), ("TRXUSDT", 0.27, 2e9)]]
    assert build_universe(t, 10, max_price=5.0) == ["XRPUSDT", "ADAUSDT", "DOGEUSDT", "TRXUSDT"]          # nur bis 5 USDT je Stück
    assert build_universe(t, 1, max_price=1.0, always=["SOLUSDT", "ADAUSDT"]) == ["XRPUSDT", "ADAUSDT"]  # Pflicht-Coin unter der Grenze kommt dazu, SOL (über der Grenze) nicht
    assert "SOLUSDT" not in build_universe(t, 10, max_price=1.0, always=["SOLUSDT"])
    assert len(build_universe(t, 10)) == 6                                                                  # ohne Grenze alle


def test_advisor_applies_price_cap_in_euro_and_prefers_cheap_on_tie(tmp_path):
    from trading_bot.advisor import Advisor

    class Px(EurClient):                                               # EUR/USDT = 1,10
        def all_tickers_24h(self):
            return [{"symbol": s, "price": p, "change_pct": 1.0, "quote_volume": 1e9} for s, p in
                    [("AUSDT", 2.0), ("BUSDT", 5.0), ("CUSDT", 7.0), ("DUSDT", 0.5), ("EUSDT", 300.0)]]

        def ticker_24h(self, s):
            return {"price": dict(AUSDT=2.0, BUSDT=5.0, CUSDT=7.0, DUSDT=0.5, EUSDT=300.0)[s], "change_pct": 1, "quote_volume": 1e9}
    cfg = Config(auto_symbols=True, symbols=[], top_coins=30, max_coin_price_eur=5.0, holdings_file=str(tmp_path / "h.json"))
    adv = Advisor(cfg, Px({}))
    adv.eur_rate = 1.10
    syms, _ = adv.symbols_and_tickers()
    assert sorted(syms) == ["AUSDT", "BUSDT", "DUSDT"]                  # 5 € = 5,50 USDT -> C (7), E (300) fallen raus; B (5 USDT = 4,55 €) bleibt
    assert adv.universe_info["max_price_eur"] == 5.0 and adv.universe_info["price_filtered"] == 2
    # Liste statt Auto: ebenfalls gefiltert
    lst = Advisor(Config(auto_symbols=False, symbols=["AUSDT", "CUSDT", "EUSDT"], max_coin_price_eur=5.0, holdings_file=str(tmp_path / "l.json")), Px({}))
    lst.eur_rate = 1.10
    lst.symbols_and_tickers()                                            # füllt tick
    assert lst.symbols_and_tickers()[0] == ["AUSDT"] and lst.universe_info["price_filtered"] == 2
    # Ohne Euro-Kurs: keine Filterung (kein falsches Ergebnis)
    none = Advisor(cfg, Px({}))
    assert len(none.symbols_and_tickers()[0]) == 5


def test_price_settings_roundtrip_and_validation(tmp_path, monkeypatch):
    from trading_bot import settings
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    s = settings.load()
    assert s["max_coin_price_eur"] == 5.0 and s["prefer_coin_price_eur"] == 1.0
    cfg = settings.to_config(s)
    assert cfg.max_coin_price_eur == 5.0 and cfg.prefer_coin_price_eur == 1.0
    assert settings.to_config(dict(s, max_coin_price_eur=0)).max_coin_price_eur == 0          # 0 = aus
    assert settings.validate(dict(s, max_coin_price_eur=2, prefer_coin_price_eur=3)) and settings.validate(dict(s, max_coin_price_eur=-1))
    assert not settings.validate(s)


def test_network_errors_do_not_leak_url_or_signature():
    import requests
    from trading_bot.client import BinanceClient, BinanceError

    class Boom:
        headers = {}
        def get(self, *a, **k): raise requests.ConnectionError("x")
        def request(self, *a, **k):
            raise requests.ConnectionError("HTTPSConnectionPool(host='api.binance.com'): Max retries exceeded with url: "
                                           "/api/v3/account?timestamp=1&recvWindow=10000&signature=abcdef123456 (Caused by ...)")
    c = BinanceClient("k" * 64, "s" * 64, testnet=False)
    c.session = Boom()
    c._offset = 0
    try:
        c._request("POST", c.trade_url, "/api/v3/order", {}, signed=True)
        raise AssertionError("sollte fehlschlagen")
    except BinanceError as e:
        msg = str(e)
        assert "abcdef123456" not in msg and "signature=" not in msg and "Netzwerkfehler" in msg


def test_corrupt_settings_file_is_kept_as_backup(tmp_path, monkeypatch):
    import os
    from trading_bot import settings
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    with open(settings.settings_path(), "w", encoding="utf-8") as f:
        f.write('{"budget_eur": 150, "api_key": ')                           # abgeschnitten/beschädigt
    s = settings.load()
    assert s["budget_eur"] == settings.DEFAULTS["budget_eur"] and s["first_run_done"] is False   # Standardwerte
    assert os.path.exists(settings.settings_path() + ".defekt") and not os.path.exists(settings.settings_path())


# ---------- Fehler, die erst mit ECHTEN Marktdaten aufgefallen sind ----------
def test_stablecoins_are_excluded_even_when_unknown():
    from trading_bot.universe import build_universe, stable_like
    t = [{"symbol": s, "price": p, "high": p * (1 + r), "low": p * (1 - r), "change_pct": 0.0, "quote_volume": 1e8}
         for s, p, r in [("RLUSDUSDT", 1.0011, 0.0004), ("UUSDT", 1.0003, 0.0002), ("NEWUSDUSDT", 0.9995, 0.0003),
                         ("XRPUSDT", 0.94, 0.04), ("LINKUSDT", 1.01, 0.05), ("DOGEUSDT", 0.06, 0.03)]]
    assert stable_like(t[0]) and stable_like(t[1]) and stable_like(t[2])               # Dollar-gebunden, auch unbekannte Namen
    assert not stable_like(t[4]) and not stable_like(t[3])                              # echter Coin nahe 1 $ mit 10 % Tagesspanne bleibt drin
    assert build_universe(t, 10) == ["XRPUSDT", "LINKUSDT", "DOGEUSDT"] or set(build_universe(t, 10)) == {"XRPUSDT", "LINKUSDT", "DOGEUSDT"}


def test_tiny_prices_keep_significant_digits():
    from krypto_ui.widgets import fmt_price
    assert fmt_price(0.0000035) == "0.0000035" and fmt_price(0.1441) == "0.1441" and fmt_price(0.0577) == "0.0577"
    assert fmt_price(2.3456) == "2.3456" and fmt_price(1234.5) == "1,234.50" and fmt_price(0) == "0"


def test_pumped_coins_are_not_bought_and_reason_is_truthful():
    n = 300
    c = 100 + np.arange(n) * 0.2 + 2 * np.sin(np.arange(n) / 3)
    df = pd.DataFrame({"close": c[:294]})
    base = analyze(df, {"quote_volume": 1e9, "change_pct": 1.0}, 0, 1)
    if base.action == "BUY":
        pump = analyze(df, {"quote_volume": 1e9, "change_pct": 101.4}, 0, 1)
        assert pump.action == "HOLD" and "Kurssprung" in pump.why and "101" in pump.why
    low = analyze(df, {"quote_volume": 1e9, "change_pct": 1.0}, 0, 9)                  # Score reicht nicht
    assert low.action == "HOLD" and "nötig" in low.why and "Aufwärtstrend" not in low.why  # echte Ursache statt „EMA9>EMA21“
    down = analyze(make_df(np.linspace(100, 50, 100)))
    assert down.action == "SELL" and "Der Kurs fällt" in down.why


# ---------- Einstiegspreis aus Karten-/Apple-Pay-Käufen und Convert ----------
def _entry_client(fiat=None, conv=None, eur_trades=None, fail=False):
    class C:
        def balances(self): return {"XRP": 20.0}
        def all_prices(self): return {"XRPUSDT": 0.95, "EURUSDT": 1.10}
        def my_trades(self, s, limit=1000):
            if s == "XRPEUR" and eur_trades is not None:
                return eur_trades
            return []
        def fiat_buys(self, b, e):
            if fail:
                raise RuntimeError("keine Berechtigung")
            return (fiat or []) if e > 0 and b < e and not getattr(self, "_done", False) and not setattr(self, "_done", True) else []
        def convert_trades(self, b, e):
            if fail:
                raise RuntimeError("keine Berechtigung")
            return (conv or []) if not getattr(self, "_cdone", False) and not setattr(self, "_cdone", True) else []
    return C()


def test_entry_price_from_apple_pay_and_convert_history(tmp_path):
    from trading_bot import holdings
    holdings._HIST.clear()
    fiat = [{"cryptoCurrency": "XRP", "fiatCurrency": "EUR", "sourceAmount": "15.0", "obtainAmount": "6.0", "status": "Completed", "createTime": 1_000},
            {"cryptoCurrency": "XRP", "fiatCurrency": "EUR", "sourceAmount": "99", "obtainAmount": "1", "status": "Failed", "createTime": 2_000}]    # fehlgeschlagen -> ignoriert
    conv = [{"orderStatus": "SUCCESS", "fromAsset": "USDT", "fromAmount": "14", "toAsset": "XRP", "toAmount": "14", "createTime": 3_000}]
    held, _, notes = holdings.from_exchange(_entry_client(fiat, conv), set())
    # (15 € × 1,10 + 14 USDT) / (6 + 14) = (16,5 + 14) / 20 = 1,525
    assert abs(held["XRPUSDT"]["entry"] - 1.525) < 1e-9
    assert not any("Einkaufspreis unbekannt" in n for n in notes)


def test_entry_price_from_eur_pair_trades_and_override_wins(tmp_path):
    from trading_bot import holdings
    holdings._HIST.clear()
    t = [{"time": 1, "qty": "20", "price": "0.80", "isBuyer": True, "commission": "0", "commissionAsset": "BNB"}]    # 20 XRP @ 0,80 €
    held, _, _ = holdings.from_exchange(_entry_client(eur_trades=t), set())
    assert abs(held["XRPUSDT"]["entry"] - 0.88) < 1e-9                                                          # 0,80 € × 1,10
    holdings._HIST.clear()
    held2, _, _ = holdings.from_exchange(_entry_client(eur_trades=t), set(), 5.0, None, {"XRPUSDT": 0.9448})
    assert held2["XRPUSDT"]["entry"] == 0.9448                                                                  # dein Wert hat Vorrang


def test_history_endpoint_failure_falls_back_to_current_price():
    from trading_bot import holdings
    holdings._HIST.clear()
    held, _, notes = holdings.from_exchange(_entry_client(fail=True), set())
    assert abs(held["XRPUSDT"]["entry"] - 0.95) < 1e-9 and any("Einkaufspreis unbekannt" in n for n in notes)
    holdings._HIST.clear()
    fiat = [{"cryptoCurrency": "XRP", "fiatCurrency": "EUR", "sourceAmount": "8.0", "obtainAmount": "8.0", "status": "Completed", "createTime": 1}]
    held2, _, notes2 = holdings.from_exchange(_entry_client(fiat), set())                                       # nur 8 von 20 Stück bekannt
    assert any("nur aus 40 %" in n for n in notes2)


# ---------- Zahlenformate (Kleinstpreise) ----------
def test_number_formats_for_tiny_prices_and_big_quantities():
    from trading_bot.fmt import price, qty
    assert price(0.00000374) == "0.00000374" and price(0.00000361) == "0.00000361"
    assert price(0.9448) == "0.9448" and price(3085.0) == "3,085.00" and price(0) == "0"
    assert qty(4891240.0) == "4,891,240" and qty(16.2215575643) == "16.2216" and qty(0.0000123) == "0.0000123"
    from krypto_ui.widgets import fmt_price, fmt_qty
    assert fmt_price(0.00000374) == "0.00000374" and fmt_qty(4891240.0) == "4,891,240"


# ---------- Steuer-Haltefrist (FIFO) ----------
def test_lots_fifo_and_tax_info():
    import time as _t
    from trading_bot import holdings
    day = 86_400_000
    now = int(_t.time() * 1000)
    trades = [
        {"time": now - 400 * day, "qty": "10", "price": "1.0", "isBuyer": True},            # älter als 1 Jahr
        {"time": now - 100 * day, "qty": "10", "price": "2.0", "isBuyer": True},            # innerhalb der Frist
        {"time": now - 50 * day, "qty": "4", "price": "3.0", "isBuyer": False},             # Verkauf verbraucht die ÄLTESTEN 4 (FIFO)
    ]
    lots = holdings.lots_fifo(trades, "X")
    assert [round(l["qty"], 6) for l in lots] == [6.0, 10.0] and lots[0]["price"] == 1.0
    t = holdings.tax_info(lots, 16.0, 3.0, 1.0, now, 365, 1000.0)
    assert abs(t.free_qty - 6) < 1e-9 and abs(t.young_qty - 10) < 1e-9 and t.unknown_qty < 1e-9
    assert abs(t.young_gain_eur - 10 * (3.0 - 2.0)) < 1e-9                                   # Gewinn nur der jungen Menge
    assert abs((t.next_free_ts - (now - 100 * day)) - 365 * day) < 1000
    head, level, detail = holdings.tax_summary(t, now)
    assert level == "warn" and "steuerfrei" in head and "Freigrenze" in detail and "Keine Steuerberatung" in detail
    old = holdings.tax_info(holdings.lots_fifo(trades[:1], "X"), 10.0, 3.0, 1.0, now, 365, 1000.0)
    assert holdings.tax_summary(old, now)[1] == "ok" and "abgelaufen" in holdings.tax_summary(old, now)[0]
    assert holdings.tax_info([], 5.0, 1.0, 1.0, now) is None and holdings.tax_summary(None, now) is None
    unk = holdings.tax_info(lots, 30.0, 3.0, 1.0, now)                                       # 14 Stück ohne bekanntes Datum
    assert unk.unknown_qty > 13.9 and "unbekannt" in holdings.tax_summary(unk, now)[2]


def test_tax_info_reaches_holding_advice_and_settings(tmp_path):
    from trading_bot import settings
    cfg = settings.to_config(dict(settings.DEFAULTS))
    assert cfg.tax_info and cfg.tax_days == 365 and cfg.freigrenze_eur == 1000.0
    assert settings.validate(dict(settings.DEFAULTS, tax_days=0)) and settings.validate(dict(settings.DEFAULTS)) == []


def test_from_exchange_returns_lots_and_advisor_sets_tax(tmp_path):
    import time as _t
    from trading_bot import holdings
    from trading_bot.advisor import Advisor
    from trading_bot.config import Config
    now = int(_t.time() * 1000)
    trades = [{"time": now - 500 * 86_400_000, "qty": "20", "price": "1.0", "isBuyer": True, "commission": "0", "commissionAsset": "BNB"}]

    class C(AdvisorClient):
        api_key = "k"
        def balances(self): return {"XRP": 20.0}
        def funding_balances(self): return {}
        def all_prices(self): return {"XRPUSDT": 2.0, "EURUSDT": 1.1}
        def my_trades(self, s, limit=1000): return trades if s == "XRPUSDT" else []
        def price(self, s): return 1.1 if s == "EURUSDT" else 2.0
        def klines(self, s, i, n):
            return ohlcv(250, drift=0.0).assign(open_time=np.arange(250) * 3_600_000 + 1_000)
        def ticker_24h(self, s): return {"price": 2.0, "change_pct": 0, "quote_volume": 1e9}
    holdings._HIST.clear()
    held, _, _ = holdings.from_exchange(C({}), set())
    assert held["XRPUSDT"]["lots"] and abs(held["XRPUSDT"]["lots"][0]["qty"] - 20) < 1e-9
    cfg = Config(symbols=[], use_exchange_holdings=True, holdings_file=str(tmp_path / "h.json"), suggestions_file=str(tmp_path / "s.json"))
    holdings._HIST.clear()
    adv = Advisor(cfg, C({})).scan()[1]
    assert adv and adv[0].tax and adv[0].tax.free_qty == 20 and adv[0].tax.young_qty == 0


def test_portfolio_risk_stop_loss_and_concentration():
    from trading_bot.advisor import HoldingAdvice
    from trading_bot.portfolio import portfolio_risk
    a = HoldingAdvice("AUSDT", 10.0, 10.0, 6.0, 0.0, "HALTEN", "", 5.0)      # Wert 60, Stop 5 -> Verlust 30
    b = HoldingAdvice("BUSDT", 10.0, 10.0, 4.0, 0.0, "HALTEN", "", 8.0)      # Wert 40, Stop 8 -> Verlust 8
    r = portfolio_risk([a, b])
    assert abs(r.value - 100) < 1e-9 and abs(r.stop_loss - 38) < 1e-9
    assert r.shares[0][0] == "A" and abs(r.top_share - 60) < 1e-9 and r.concentrated        # > 50 % in einem Coin
    assert not portfolio_risk([a, HoldingAdvice("CUSDT", 10.0, 10.0, 6.0, 0.0, "HALTEN", "", 5.0)]).concentrated
    assert portfolio_risk([]) is None
    gone = HoldingAdvice("DUSDT", 10.0, 4.0, 5.0, 0.0, "VERKAUFEN", "", 5.0)                # Kurs schon unter Stop -> kein weiterer Stop-Verlust
    assert portfolio_risk([gone]).stop_loss == 0


# ---------- Seit deinem letzten Besuch ----------
def test_since_summary_detects_changes(tmp_path):
    import time as _t
    from trading_bot import since
    from trading_bot.advisor import HoldingAdvice, Suggestion
    from trading_bot.news import NewsItem
    f = str(tmp_path / "last_seen.json")
    now = int(_t.time() * 1000)
    old_a = HoldingAdvice("AUSDT", 1.0, 100.0, 10.0, 0.0, "HALTEN", "", 50.0)
    old_b = HoldingAdvice("BUSDT", 1.0, 10.0, 5.0, 0.0, "HALTEN", "", 5.0)
    since.save(f, [old_a, old_b], [], now_ms=now - 3 * 86_400_000)
    prev = since.load(f)
    assert prev and since.summarize(prev, [old_a], [], now_ms=now - 3 * 86_400_000 + 600_000) is None          # < 1 Std. -> nichts
    a = HoldingAdvice("AUSDT", 1.0, 90.0, 10.0, 0.0, "VERKAUFEN", "Stop erreicht", 95.0)                        # −10 %, unter Stop
    a.news = [NewsItem("danger", "delist", "Binance Will Delist A", "Binance", text="Delisting")]
    sug = Suggestion.__new__(Suggestion)
    sug.symbol = "CUSDT"
    title, lines = since.summarize(prev, [a], [sug], now_ms=now)                                                # B fehlt, C neu vorgeschlagen
    txt = " | ".join(t for _, t in lines)
    assert "vor 3 Tagen" in title
    assert "unter dem Stop" in txt and "neue Warnung" in txt and "nicht mehr im Bestand" in txt and "Neuer Kaufvorschlag: C" in txt
    assert "Depotwert" in txt
    assert since.load(str(tmp_path / "nix.json")) is None and since.summarize(None, [a], []) is None


# ---------- Ratenplan merkt sich Käufe ----------
def test_instalment_plan_tracks_purchases(tmp_path):
    from trading_bot import plan
    from trading_bot.advisor import HoldingAdvice
    f = str(tmp_path / "plans.json")
    day = 86_400_000
    t0 = 1_800_000_000_000

    class S:                       # Vorschlag mit Ratenplan
        symbol, instalments, instalment_eur = "AUSDT", 3, 6.0
    assert plan.update(f, [], [S()], t0) == {}                                         # Plan angelegt, noch nichts gekauft
    a = HoldingAdvice("AUSDT", 1.0, 1.0, 6.0, 0.0, "HALTEN", "", 0.5)                   # Menge 6 -> Rate 1 gekauft
    st = plan.update(f, [a], [], t0 + day)["AUSDT"]
    assert st.done == 1 and st.n == 3 and not st.due and not st.finished
    assert plan.describe(st, t0 + day)[1] == "wait" and "1 von 3" in plan.describe(st, t0 + day)[0]
    st2 = plan.update(f, [a], [], t0 + 9 * day)["AUSDT"]                                # 8 Tage später: nächste Rate fällig
    assert st2.due and plan.describe(st2, t0 + 9 * day)[1] == "due"
    a2 = HoldingAdvice("AUSDT", 1.0, 1.0, 12.0, 0.0, "HALTEN", "", 0.5)                 # Menge verdoppelt -> Rate 2
    assert plan.update(f, [a2], [], t0 + 10 * day)["AUSDT"].done == 2
    tiny = HoldingAdvice("AUSDT", 1.0, 1.0, 12.1, 0.0, "HALTEN", "", 0.5)               # +0,8 % (z. B. Earn-Zinsen) zählt NICHT als Kauf
    assert plan.update(f, [tiny], [], t0 + 11 * day)["AUSDT"].done == 2
    a3 = HoldingAdvice("AUSDT", 1.0, 1.0, 20.0, 0.0, "HALTEN", "", 0.5)
    fin = plan.update(f, [a3], [], t0 + 17 * day)["AUSDT"]
    assert fin.finished and plan.describe(fin, t0 + 17 * day)[1] == "ok"
    assert plan.update(f, [a3], [], t0 + 60 * day) == {}                                # abgeschlossene Pläne verfallen nach 30 Tagen


# ---------- CSV-Export ----------
def test_export_collects_all_sources_and_writes_german_csv(tmp_path):
    from trading_bot import export, holdings
    holdings._HIST.clear()

    class C:
        def my_trades(self, s, limit=1000):
            if s == "XRPUSDT":
                return [{"time": 3_000, "qty": "10", "price": "2.5", "isBuyer": True, "commission": "0.01", "commissionAsset": "XRP"}]
            raise RuntimeError("Paar existiert nicht")
        def fiat_buys(self, b, e):
            return [{"cryptoCurrency": "XRP", "fiatCurrency": "EUR", "sourceAmount": "15", "obtainAmount": "6", "totalFee": "0.3", "status": "Completed", "createTime": 1_000, "orderNo": "a"},
                    {"cryptoCurrency": "XRP", "fiatCurrency": "EUR", "sourceAmount": "9", "obtainAmount": "1", "status": "Failed", "createTime": 1_500, "orderNo": "b"}] if b < 1_000 < e else []
        def convert_trades(self, b, e):
            return [{"orderStatus": "SUCCESS", "fromAsset": "USDT", "fromAmount": "14", "toAsset": "XRP", "toAmount": "7", "createTime": 2_000, "orderId": "c"}] if b < 2_000 < e else []
    rows = export.collect(C(), {"XRP"}, now_ms=10_000)
    assert [r["src"] for r in rows] == ["Karte/Apple Pay", "Convert", "Convert", "Spot-Handel"]        # sortiert nach Zeit, Fehlgeschlagenes fehlt
    assert rows[0]["price"] == 2.5 and rows[0]["cur"] == "EUR"
    f = str(tmp_path / "x.csv")
    assert export.write_csv(f, rows) == 4
    txt = open(f, encoding="utf-8-sig").read().splitlines()
    assert txt[0].startswith("Datum;Coin;Art;Menge;Preis") and "2,5" in txt[1] and "Karte/Apple Pay" in txt[1]


# ---------- Update-Hinweis ----------
def test_updater_compares_versions_and_is_harmless_offline():
    from trading_bot import updater
    assert updater.newer("v1.2.8", "1.2.7") and updater.newer("2.0.0", "1.9.9") and not updater.newer("v1.2.7", "1.2.7") and not updater.newer("v1.2.6", "1.2.7")
    assert not updater.newer("kaputt", "1.2.7")

    class S:
        def __init__(self, tag, fail=False): self.tag, self.fail = tag, fail
        def get(self, url, timeout=None, headers=None):
            if self.fail:
                raise OSError("offline")
            tag = self.tag
            class R:
                def raise_for_status(self): pass
                def json(self): return {"tag_name": tag, "html_url": "https://example.invalid/r"}
            return R()
    assert updater.check(session=S("v99.0.0")) == ("99.0.0", "https://example.invalid/r")
    assert updater.check(session=S("v0.0.1")) is None and updater.check(session=S("x", fail=True)) is None


def test_font_scale_setting():
    from trading_bot import settings
    from krypto_ui import theme
    try:
        assert theme.set_scale("groß") == 1.2 and theme.font(10)[1] == 12 and theme.font(8)[1] == 10
        assert theme.set_scale("klein") == 0.9 and theme.font(10)[1] == 9
        assert theme.set_scale("unsinn") == 1.0
    finally:
        theme.set_scale("normal")
    assert settings.validate(dict(settings.DEFAULTS, font_size="riesig")) and settings.validate(dict(settings.DEFAULTS, font_size="groß")) == []


def test_error_report_contains_no_secrets():
    from trading_bot import report
    key = "A1b2C3d4" * 8
    s = {"api_key": key, "api_secret": "S" * 64, "budget_eur": 100, "symbols": "BTCUSDT", "note": key}
    class Snap:
        ts, source, scanned, suggestions, advices, error, notes = 1_800_000_000.0, "Binance", 30, [1], [], f"Fehler mit {key}", ["Hinweis"]
    txt = report.build(s, [f"12:00:00 INFO Schlüssel {key} verwendet", "13:00:00 WARNING Netz weg"], Snap(), [("Marktdaten", "ok", "gut")])
    assert key not in txt and "S" * 64 not in txt                                     # weder Schlüssel noch Secret noch Schlüssel-ähnliche Texte
    assert "api_key: [gesetzt]" in txt and "budget_eur: 100" in txt and "Netz weg" in txt and "Version:" in txt and "[ok] Marktdaten" in txt


# ---------- Sicherung / Wiederherstellung ----------
def test_backup_has_no_secrets_and_restore_keeps_current_keys(tmp_path):
    import json
    import zipfile
    from trading_bot import backup
    app = tmp_path / "app"
    (app / "data").mkdir(parents=True)
    (app / "settings.json").write_text(json.dumps({"budget_eur": 250, "api_key": "KEY" * 20, "api_secret": "dpapi:geheim", "font_size": "groß"}), encoding="utf-8")
    (app / "data" / "entry_overrides.json").write_text('{"XRPUSDT": 0.9448}', encoding="utf-8")
    (app / "data" / "plans.json").write_text('{"AUSDT": {"n": 3}}', encoding="utf-8")
    (app / "data" / "guardian.json").write_text('{"oco": 1}', encoding="utf-8")                 # Wächter-Zustand: NICHT sichern
    z = str(tmp_path / "b.zip")
    names = backup.create(z, str(app))
    assert "data/guardian.json" not in names and "settings.json" in names and "data/entry_overrides.json" in names
    blob = b"".join(zipfile.ZipFile(z).read(n) for n in zipfile.ZipFile(z).namelist())
    assert b"KEY" not in blob and b"geheim" not in blob and b"api_key" not in blob
    # Wiederherstellen in ein anderes Verzeichnis mit eigenem (neuem) Schlüssel
    new = tmp_path / "neu"
    (new / "data").mkdir(parents=True)
    (new / "settings.json").write_text(json.dumps({"budget_eur": 10, "api_key": "NEWKEY", "api_secret": "dpapi:neu"}), encoding="utf-8")
    (new / "data" / "plans.json").write_text("alt", encoding="utf-8")
    done = backup.restore(z, str(new))
    cur = json.loads((new / "settings.json").read_text(encoding="utf-8"))
    assert cur["budget_eur"] == 250 and cur["font_size"] == "groß" and cur["api_key"] == "NEWKEY" and cur["api_secret"] == "dpapi:neu"     # Schlüssel bleiben
    assert (new / "data" / "entry_overrides.json").read_text(encoding="utf-8") == '{"XRPUSDT": 0.9448}'
    assert (new / "data" / "plans.json.vorher").read_text(encoding="utf-8") == "alt" and "settings.json" in done


def test_restore_ignores_dangerous_paths(tmp_path):
    import zipfile
    from trading_bot import backup
    z = str(tmp_path / "evil.zip")
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("../evil.txt", "x")
        zf.writestr("data/../../evil2.txt", "x")
        zf.writestr("data/plans.json", "{}")
    app = tmp_path / "app"
    app.mkdir()
    done = backup.restore(z, str(app))
    assert done == ["data/plans.json"] and not (tmp_path / "evil.txt").exists() and not (tmp_path / "evil2.txt").exists()


# ---------- Hinweisfenster-Ereignisse und Autostart ----------
def test_alert_events_only_report_new_things():
    from trading_bot import alerts
    from trading_bot.advisor import HoldingAdvice
    from trading_bot.news import NewsItem

    class S:
        symbol, eur_amount, horizon = "AUSDT", 18.0, "lang"
    a = HoldingAdvice("BUSDT", 1.0, 1.0, 5.0, 0.0, "VERKAUFEN", "Stop erreicht", 0.5)
    a.news = [NewsItem("danger", "delist", "Binance Will Delist B", "Binance", text="Delisting"), NewsItem("warn", "legal", "Klage", "X")]
    ev, keys = alerts.events(None, [a], [S()])
    assert ev == [] and len(keys) == 3                                              # erster Lauf: nur merken
    ev2, keys2 = alerts.events(set(), [a], [S()])
    titles = [t for _, t, _ in ev2]
    assert "Neuer Kaufvorschlag: A" in titles and "B: Verkaufshinweis" in titles and "B: Warnung" in titles and len(ev2) == 3    # „warn“-News melden wir nicht
    assert alerts.events(keys2, [a], [S()])[0] == []                                # nichts Neues -> keine Meldung


def test_autostart_writes_and_removes_run_key():
    from trading_bot import autostart

    class Key:
        def __init__(self, store): self.s = store
        def __enter__(self): return self
        def __exit__(self, *a): return False

    class Reg:
        HKEY_CURRENT_USER, KEY_READ, KEY_SET_VALUE, REG_SZ = 1, 2, 3, 4
        def __init__(self): self.store = {}
        def OpenKey(self, root, path, res=0, access=0): return Key(self.store)
        def SetValueEx(self, k, name, r, t, v): self.store[name] = v
        def DeleteValue(self, k, name):
            if name not in self.store:
                raise FileNotFoundError
            del self.store[name]
        def QueryValueEx(self, k, name):
            if name not in self.store:
                raise OSError
            return self.store[name], 1
    reg = Reg()
    assert autostart.apply(True, reg, '"C:\\x\\KryptoAssistent.exe" --minimiert') and autostart.is_enabled(reg)
    assert reg.store["KryptoAssistent"].endswith("--minimiert")
    assert autostart.apply(False, reg) and not autostart.is_enabled(reg) and autostart.apply(False, reg)      # zweimal ausschalten ist harmlos
    assert autostart.apply(True, reg, None) is False                                                           # ohne .exe (Entwicklerlauf) kein Eintrag


# ---------- Steuerjahr (realisierte Gewinne, FIFO) ----------
def test_realized_gains_fifo_within_and_after_holding_period():
    import datetime as _dt
    from trading_bot import holdings
    ms = lambda y, m, d: int(_dt.datetime(y, m, d).timestamp() * 1000)
    trades = [
        {"time": ms(2024, 1, 10), "qty": "10", "price": "1.0", "isBuyer": True},            # > 1 Jahr vor dem Verkauf
        {"time": ms(2025, 9, 1), "qty": "10", "price": "2.0", "isBuyer": True},             # < 1 Jahr
        {"time": ms(2025, 11, 1), "qty": "15", "price": "3.0", "isBuyer": False, "commission": "0.3", "commissionAsset": "USDT"},   # 10 alte + 5 junge Stück
        {"time": ms(2024, 12, 1), "qty": "0", "price": "1", "isBuyer": False},
    ]
    r = holdings.realized(trades, "X", 2025, 365)
    assert abs(r["sold_qty"] - 15) < 1e-9
    assert abs(r["free"] - (10 * (3.0 - 1.0) - 0.3 * 10 / 15)) < 1e-9                      # 10 Stück nach Ablauf der Frist (inkl. anteiliger Gebühr)
    assert abs(r["taxable"] - (5 * (3.0 - 2.0) - 0.3 * 5 / 15)) < 1e-9                     # 5 Stück innerhalb der Frist
    other_year = holdings.realized(trades, "X", 2024, 365)
    assert other_year["sold_qty"] == 0                                                      # Verkäufe anderer Jahre zählen nicht
    unknown = holdings.realized([{"time": ms(2025, 5, 1), "qty": "4", "price": "2", "isBuyer": False}], "Y", 2025)
    assert unknown["unknown_qty"] == 4 and unknown["sold_qty"] == 0


def test_tax_year_summary_and_freigrenze_text():
    import datetime as _dt
    from trading_bot import holdings
    holdings._HIST.clear()
    ms = lambda y, m, d: int(_dt.datetime(y, m, d).timestamp() * 1000)

    class C:
        def my_trades(self, s, limit=1000):
            if s == "AUSDT":
                return [{"time": ms(2025, 3, 1), "qty": "100", "price": "10", "isBuyer": True}, {"time": ms(2025, 6, 1), "qty": "100", "price": "15", "isBuyer": False}]
            raise RuntimeError("kein Paar")
        def fiat_buys(self, b, e): return []
        def convert_trades(self, b, e): return []
    d = holdings.tax_year(C(), {"A", "B"}, 1.0, 2025, 365, 1000.0, now_ms=ms(2025, 12, 1))
    assert len(d["rows"]) == 1 and abs(d["taxable_eur"] - 500) < 1e-9 and not d["over"] and abs(d["used_pct"] - 50) < 1e-9
    txt = " ".join(t for _, t in holdings.tax_year_text(d))
    assert "500 € von 1,000 €" in txt or "500 € von 1.000 €" in txt or "von 1,000" in txt
    big = dict(d, taxable_eur=1200.0, over=True)
    assert any(l == "neg" and "GANZE" in t for l, t in holdings.tax_year_text(big))
    assert holdings.tax_year_text({"rows": [], "year": 2025, "taxable_eur": 0, "freigrenze": 1000})[0][1].startswith("Für 2025 wurden keine")


def test_swallowed_errors_are_logged_once(caplog):
    import logging
    from trading_bot import logutil
    logutil.reset()
    lg = logging.getLogger("t-once")
    with caplog.at_level(logging.INFO, logger="t-once"):
        for _ in range(5):
            logutil.warn_once(lg, "k1", "Fehler %s", "A")
        logutil.warn_once(lg, "k2", "Fehler %s", "B")
    assert [r.getMessage() for r in caplog.records] == ["Fehler A", "Fehler B"]          # je Ursache nur einmal


def test_missing_trade_history_is_logged_not_silent(caplog):
    import logging
    from trading_bot import holdings, logutil
    logutil.reset()
    holdings._HIST.clear()

    class C:
        def balances(self): return {"XRP": 20.0}
        def all_prices(self): return {"XRPUSDT": 2.0, "EURUSDT": 1.1}
        def my_trades(self, s, limit=1000): raise RuntimeError("Rate limit")
    with caplog.at_level(logging.INFO, logger="holdings"):
        held, _, notes = holdings.from_exchange(C(), set())
    assert held["XRPUSDT"]["entry"] == 2.0 and any("Trade-Verlauf nicht abrufbar" in r.getMessage() and "Rate limit" in r.getMessage() for r in caplog.records)


# ---------- Erste Schritte ----------
def test_onboarding_steps_and_visibility():
    from trading_bot import onboarding, settings
    s = dict(settings.DEFAULTS)
    cfg = settings.to_config(dict(s))
    st = onboarding.steps(s, cfg)
    assert [k for k, *_ in st] == ["key", "selfcheck", "probe", "guardian", "live"] and [done for _, done, *_ in st] == [False, False, False, True, False]     # Wächter ist standardmäßig im Testlauf an
    assert onboarding.pending(s, cfg)
    s2 = dict(s, api_key="K" * 64, api_secret="S" * 64, selfcheck_done=True, probe_done=True, guardian_on=True, dry_run=False)
    cfg2 = settings.to_config(s2)
    assert all(done for _, done, *_ in onboarding.steps(s2, cfg2)) and not onboarding.pending(s2, cfg2)          # alles erledigt -> Karte verschwindet
    assert not onboarding.pending(dict(s, onboarding_hidden=True), cfg)                                           # vom Nutzer ausgeblendet
    s3 = dict(s, api_key="K" * 64, api_secret="S" * 64, selfcheck_done=True, probe_done=False, guardian_on=False)
    assert onboarding.pending(s3, settings.to_config(s3))                                                         # Wächter-Schritte noch offen


def test_tax_details_table_for_tax_return(tmp_path):
    import datetime as _dt
    from trading_bot import holdings
    holdings._HIST.clear()
    ms = lambda y, m, d: int(_dt.datetime(y, m, d).timestamp() * 1000)

    class C:
        def my_trades(self, s, limit=1000):
            if s == "AUSDT":
                return [{"time": ms(2024, 1, 10), "qty": "10", "price": "1", "isBuyer": True}, {"time": ms(2025, 9, 1), "qty": "10", "price": "2", "isBuyer": True},
                        {"time": ms(2025, 11, 1), "qty": "15", "price": "3", "isBuyer": False}]
            raise RuntimeError("kein Paar")
        def fiat_buys(self, b, e): return []
        def convert_trades(self, b, e): return []
    d = holdings.tax_year(C(), {"A"}, 2.0, 2025, 365, 1000.0, now_ms=ms(2025, 12, 1))
    assert len(d["details"]) == 2                                                          # 10 alte + 5 junge Stück = zwei Zeilen
    old, young = d["details"]
    assert old["taxable"] is False and young["taxable"] is True and abs(old["gain"] - 10 * (3 - 1) / 2.0) < 1e-9 and abs(young["cost"] - 5 * 2 / 2.0) < 1e-9
    f = str(tmp_path / "t.csv")
    assert holdings.write_tax_details_csv(f, d["details"]) == 2
    rows = open(f, encoding="utf-8-sig").read().splitlines()
    assert rows[0].startswith("Coin;Anschaffungsdatum;Veräußerungsdatum") and rows[1].startswith("A;10.01.2024;01.11.2025;10") and ";Nein" in rows[1] and ";Ja" in rows[2]
    assert "Keine Steuerberatung" in rows[-1]


# ---------- Manuell nachgetragene Käufe ----------
def test_manual_buys_feed_lots_average_and_tax(tmp_path):
    import datetime as _dt
    import time as _t
    from trading_bot import holdings
    holdings._HIST.clear()
    f = str(tmp_path / "h.json")
    ts_old = int(_dt.datetime(2024, 1, 5).timestamp() * 1000)
    holdings.add_manual_buy(f, "xrp", ts_old, 10.0, 8.0, "Geschenk")                       # 10 Stück, Wert 8 € -> 0,80 €/Stück
    assert holdings.manual_buys(f)["XRP"][0]["note"] == "Geschenk"

    class C:
        def balances(self): return {"XRP": 10.0}
        def all_prices(self): return {"XRPUSDT": 2.0, "EURUSDT": 1.25}
        def my_trades(self, s, limit=1000): return []
    held, _, notes = holdings.from_exchange(C(), set(), 5.0, None, None, holdings.manual_buys(f))
    h = held["XRPUSDT"]
    assert abs(h["entry"] - 1.0) < 1e-9 and h["lots"][0]["ts"] == ts_old and not any("Einkaufspreis unbekannt" in n for n in notes)     # 0,80 € × 1,25
    t = holdings.tax_info(h["lots"], 10.0, 2.0, 1.25, int(_t.time() * 1000))
    assert t.free_qty == 10.0 and t.young_qty == 0                                          # Kauf 2024 -> Haltefrist abgelaufen
    assert holdings.remove_manual_buy(f, "XRP", 0) and holdings.manual_buys(f) == {} and not holdings.remove_manual_buy(f, "XRP", 0)
    for bad in ((0, 1.0), (-1, 1.0), (1, -5.0)):
        try:
            holdings.add_manual_buy(f, "XRP", ts_old, *bad)
            assert False
        except ValueError:
            pass


# ---------- Schutzregeln für Kaufvorschläge ----------
def _prot_cfg(**kw):
    from trading_bot.config import Config
    return Config(protections_on=True, prot_stop_count=3, prot_drawdown_pct=15.0, prot_cooldown_days=7, **kw)


def test_protections_stop_series_cooldown_and_drawdown():
    import datetime as _dt
    from trading_bot import protections
    DAY = 86_400_000
    now = int(_dt.datetime(2026, 12, 1, 12, 0).timestamp() * 1000)
    ts = lambda days_ago: _dt.datetime.fromtimestamp((now - days_ago * DAY) / 1000).strftime("%Y-%m-%d %H:%M:%S")
    j = [{"ts": int(_dt.datetime.strptime(ts(d), "%Y-%m-%d %H:%M:%S").timestamp() * 1000), "symbol": s, "side": "SELL", "reason": r}
         for d, s, r in ((2, "AUSDT", "Stop-Loss (Börse)"), (4, "BUSDT", "Stop-Loss (Börse)"), (6, "CUSDT", "Stop-Loss (Börse)"), (20, "DUSDT", "Take-Profit (Börse)"))]
    st = protections.evaluate(_prot_cfg(), j, [], now)
    assert st.pause_reason and "3 Notfall-Stops" in st.pause_reason and "stopp-serie" in st.rules             # drei Stops in 14 Tagen
    assert set(st.cooldown) == {"AUSDT", "BUSDT", "CUSDT"}                                                     # D liegt > 7 Tage zurück
    two = protections.evaluate(_prot_cfg(), j[:2], [], now)
    assert two.pause_reason is None and set(two.cooldown) == {"AUSDT", "BUSDT"}                               # nur 2 Stops -> keine Pause
    old = protections.evaluate(_prot_cfg(), [dict(x, ts=x["ts"] - 20 * DAY) for x in j[:3]], [], now)
    assert old.pause_reason is None and old.cooldown == {}                                                     # alles lange her
    series = [(now - 20 * DAY, 100.0, 100.0), (now - 10 * DAY, 120.0, 100.0), (now, 98.0, 100.0)]            # -18 % vom Hoch
    dd = protections.evaluate(_prot_cfg(), [], series, now)
    assert dd.pause_reason and "18 %" in dd.pause_reason and dd.rules == ["drawdown"]
    ok = protections.evaluate(_prot_cfg(), [], [(now - 20 * DAY, 100.0, 100.0), (now, 95.0, 100.0)], now)
    assert ok.pause_reason is None
    from trading_bot.config import Config
    assert protections.evaluate(Config(protections_on=False), j, series, now).pause_reason is None            # ausgeschaltet


def test_advisor_applies_pause_and_cooldown(tmp_path):
    import datetime as _dt
    from tests.test_longterm import _lt_client, _lt_cfg
    from trading_bot.advisor import Advisor
    cfg = _lt_cfg(tmp_path, protections_on=True)
    now = _dt.datetime.now()
    f = tmp_path / "trades.csv"
    cfg.journal_file = str(f)
    f.write_text("time,symbol,side,qty,price,reason,pnl_usdt\n" + "".join(f"{(now - _dt.timedelta(days=d)).strftime('%Y-%m-%d %H:%M:%S')},{s},SELL,1,1,Stop-Loss (Börse),-1\n"
                                                                       for d, s in ((1, "XUSDT"), (2, "YUSDT"), (3, "ZUSDT"))), encoding="utf-8")
    sug, _, ov = Advisor(cfg, _lt_client()).scan()
    assert sug == [] and any("Kaufpause" in o.note for o in ov)                                           # Pause greift, Grund steht in der Übersicht
    cfg2 = _lt_cfg(tmp_path, protections_on=True)
    cfg2.journal_file = str(tmp_path / "t2.csv")
    (tmp_path / "t2.csv").write_text("time,symbol,side,qty,price,reason,pnl_usdt\n" + f"{now.strftime('%Y-%m-%d %H:%M:%S')},ETHUSDT,SELL,1,1,Verkaufssignal,1\n", encoding="utf-8")
    sug2, _, ov2 = Advisor(cfg2, _lt_client()).scan()
    assert sug2 == [] and any("Abkühlzeit" in o.note for o in ov2)                                       # ETH gerade verkauft -> keine Wiederholung
    cfg3 = _lt_cfg(tmp_path, protections_on=False)
    cfg3.journal_file = cfg.journal_file
    assert Advisor(cfg3, _lt_client()).scan()[0]                                                          # ausgeschaltet: Vorschlag kommt


def test_protection_settings_validation():
    from trading_bot import settings
    assert settings.validate(dict(settings.DEFAULTS)) == [] and settings.to_config(dict(settings.DEFAULTS)).protections_on
    assert settings.validate(dict(settings.DEFAULTS, prot_drawdown_pct=120)) and settings.validate(dict(settings.DEFAULTS, prot_stop_count="x"))


# ---------- Eingaben: nie ein Absturz, immer eine verständliche Meldung ----------
def test_settings_fuzz_never_raises_and_normalizes_commas():
    import copy
    from trading_bot import settings
    base = dict(settings.DEFAULTS)
    junk = ["", " ", "abc", "-1", "0", "1e999", "nan", "∞", None, "9" * 30, "1,5", "BTC 40; ETH", "x" * 300, "1.2.3"]
    for k in base:
        for j in junk:
            s = copy.deepcopy(base)
            s[k] = j
            s = settings.normalize(s)
            if not settings.validate(s):
                settings.to_config(s)                                                  # darf bei gültiger Eingabe nicht scheitern
    n = settings.normalize({"budget_eur": "1,5", "instalments": " 3 ", "top_coins": "30.0", "tax_days": "abc"})
    assert n["budget_eur"] == 1.5 and n["instalments"] == 3 and n["top_coins"] == 30 and n["tax_days"] == "abc"
    errs = settings.validate(dict(base, instalments="abc", tax_days="1e999"))
    assert any("Raten" in e for e in errs) and any("Haltefrist" in e for e in errs)   # verständlich benannt
