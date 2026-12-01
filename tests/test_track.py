import pandas as pd

from trading_bot import track
from trading_bot.advisor import Suggestion


def sug(sym="AAAUSDT", price=100.0, stop=98.0, tp=104.0, lt=False):
    return Suggestion(sym, price, 3, price * 1.002, stop, tp, 20.0, 0.2, 0.4, 0.8, [], [], long_term_only=lt)


def candles(rows, t0=1_000):
    return pd.DataFrame([{"open_time": t0 + (i + 1) * 3_600_000, "high": h, "low": l, "close": c} for i, (h, l, c) in enumerate(rows)])


_N = [0]


def run_eval(tmp_path, rows, s=None, horizon=24):
    _N[0] += 1
    p = str(tmp_path / f"s{_N[0]}.json")                                           # jeder Fall mit eigener Datei
    track.record(p, s or sug(), 1_000, 2.1, "1h", horizon)
    track.evaluate_open(p, lambda sym, iv, n: candles(rows), 10**13)
    return track._load(p)[0]


def test_target_stop_and_expiry_with_fees(tmp_path):
    r = run_eval(tmp_path, [(101, 99.5, 100.5), (105, 100, 104)])                 # Ziel (104) in der 2. Kerze
    assert r["status"] == "ziel" and abs(r["ret_pct"] - (4.0 - 2.1)) < 1e-9
    r = run_eval(tmp_path, [(100.5, 97.5, 98)])                                    # Stop (98) zuerst
    assert r["status"] == "stop" and abs(r["ret_pct"] - (-2.0 - 2.1)) < 1e-9
    r = run_eval(tmp_path, [(105, 97, 100)])                                       # Ziel UND Stop in derselben Kerze -> pessimistisch Stop
    assert r["status"] == "stop"
    r = run_eval(tmp_path, [(101, 99.5, 100.4)] * 3, horizon=3)                    # nichts erreicht -> abgelaufen, Rendite am Ende
    assert r["status"] == "abgelaufen" and abs(r["ret_pct"] - (0.4 - 2.1)) < 1e-9


def test_open_entries_dedupe_and_only_future_candles(tmp_path):
    p = str(tmp_path / "s.json")
    assert track.record(p, sug(), 1_000, 2.1, "1h", 24) is True
    assert track.record(p, sug(), 2_000, 2.1, "1h", 24) is False                     # gleicher Coin, noch offen -> nicht doppelt
    assert track.record(p, sug("BBBUSDT"), 2_000, 2.1, "1h", 24) is True
    old = pd.DataFrame([{"open_time": 500, "high": 200, "low": 1, "close": 100}])    # Kerze VOR dem Vorschlag zählt nicht
    track.evaluate_open(p, lambda s, i, n: old, 10**13)
    assert all(r["status"] == "open" for r in track._load(p))
    track.evaluate_open(p, lambda s, i, n: (_ for _ in ()).throw(RuntimeError("Netz weg")), 10**13)   # Fehler -> bleibt offen, kein Absturz
    assert all(r["status"] == "open" for r in track._load(p))


def test_summary_excludes_long_term_from_hit_rate_and_is_honest_when_empty(tmp_path):
    p = str(tmp_path / "s.json")
    assert track.summary(p)["hit_rate"] is None and track.summary(p)["n_total"] == 0
    for i, (sym, rows, lt) in enumerate([("A1USDT", [(105, 100, 104)], False), ("A2USDT", [(100, 97, 98)], False),
                                         ("A3USDT", [(105, 100, 104)], False), ("L1USDT", [(100, 80, 85)], True)]):
        s = sug(sym, stop=98.0 if not lt else 85.0, tp=104.0 if not lt else 200.0, lt=lt)
        track.record(p, s, 1_000, 2.1, "1h", 24)
    track.evaluate_open(p, lambda sym, iv, n: candles([(105, 100, 104)] if sym in ("A1USDT", "A3USDT") else [(100, 97, 98)] if sym == "A2USDT" else [(100, 80, 85)]), 10**13)
    sm = track.summary(p)
    assert sm["n_closed"] == 3 and sm["wins"] == 2 and abs(sm["hit_rate"] - 2 / 3) < 1e-9     # Langfrist-Vorschlag zählt nicht mit
    assert sm["targets"] == 2 and sm["stops"] == 1 and sm["n_total"] == 4 and len(sm["recent"]) == 4


def test_advisor_records_suggestions_and_exposes_summary(tmp_path):
    import numpy as np
    from trading_bot.advisor import Advisor
    from trading_bot.config import Config
    from tests.test_core import EurClient, ohlcv
    class Cl(EurClient):
        def klines(self, s, i, n):
            return ohlcv(250, drift=0.001).assign(open_time=np.arange(250) * 3_600_000 + 1_000)
    cfg = Config(symbols=["ETHUSDT"], min_buy_score=-9, budget_eur=100, purchase_min_eur=15, purchase_max_eur=50, max_position_pct=100,
                 max_exposure_pct=100, use_model=False, holdings_file=str(tmp_path / "h.json"), suggestions_file=str(tmp_path / "sg.json"))
    adv = Advisor(cfg, Cl({}))
    sug_, _, _ = adv.scan()
    assert sug_ and adv.track["n_total"] == 1 and adv.track["n_open"] + adv.track["n_closed"] == 1
    adv.scan()
    assert adv.track["n_total"] == 1                                                    # zweiter Lauf: kein Duplikat


def test_long_term_suggestions_are_compared_with_bitcoin(tmp_path):
    day = 86_400_000
    p = str(tmp_path / "long.json")
    s = sug("ALTUSDT", 100.0, 50.0, 200.0, lt=True)
    assert track.record(p, s, 0, 2.0, "1d", 24, long_horizon_days=3)                      # 3 Tage Horizont (Test)

    def fetch(sym, iv, n):
        if sym == "BTCUSDT":                                                              # BTC: +10 % vom Start bis zum Ende
            return pd.DataFrame([{"open_time": (i + 1) * day, "open": 100 + 5 * i, "high": 130, "low": 90, "close": 105 + 5 * i} for i in range(3)])
        return pd.DataFrame([{"open_time": (i + 1) * day, "open": 100, "high": 110, "low": 95, "close": 100 + 6 * (i + 1)} for i in range(3)])   # Alt: +18 % (Schluss 118)
    track.evaluate_open(p, fetch, 10**13)
    r = track._load(p)[0]
    assert r["status"] == "abgelaufen" and abs(r["ret_pct"] - (18.0 - 2.0)) < 1e-9
    assert abs(r["btc_ret_pct"] - ((115 / 100 - 1) * 100 - 2.0)) < 1e-9                  # BTC-Schluss 115 / Start-Open 100 (erste Kerze nach dem Vorschlag)
    lg = track.summary(p)["long"]
    assert lg["n_closed"] == 1 and lg["n_vs_btc"] == 1 and lg["beat_btc"] == 1 and track.summary(p)["n_short"] == 0
