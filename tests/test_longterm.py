import numpy as np
import pandas as pd

from trading_bot.longterm import assess, rolling_drawdowns


def series(n, drift=0.0005, vol=0.03, seed=2):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(drift, vol, n)))
    return pd.DataFrame({"close": c, "high": c * 1.02})


def test_rolling_drawdowns_known_values():
    c = np.array([100.0] * 10 + [50.0] * 10 + [100.0] * 200)            # Absturz um 50 %
    dd = rolling_drawdowns(c, window=20, step=1)
    assert abs(dd.min() + 0.5) < 1e-9 and dd.max() <= 0
    assert len(rolling_drawdowns(np.array([1.0, 2.0]), window=180)) == 0


def test_established_liquid_coin_is_suitable_and_has_honest_risk_info():
    v = assess(series(900), vol_rank=8)
    assert v.eligible and v.verdict == "Geeignet zum Halten" and v.quality >= 70
    assert v.typical_dd < -15 and v.worst_dd <= v.typical_dd                   # ehrliche Angabe: solche Rückgänge kamen vor
    assert {"Etabliert", "Marktbedeutung", "Kein freier Fall", "Schwankung"} <= {r[0] for r in v.reasons}


def test_young_low_rank_or_collapsing_coins_are_not_suitable():
    assert not assess(series(200), vol_rank=5).eligible                         # zu jung
    assert not assess(series(900), vol_rank=120).eligible                       # zu geringe Marktbedeutung
    crash = series(900, drift=0.0)
    crash.loc[crash.index[-60:], ["close", "high"]] *= np.linspace(1, 0.1, 60)[:, None]   # −90 % in 60 Tagen
    v = assess(crash, vol_rank=5)
    assert not v.eligible and v.verdict == "Nicht geeignet" and any(r[0] == "Kein freier Fall" and r[1] < 0 for r in v.reasons)
    assert assess(None).verdict == "Nicht geeignet"


def test_stretched_price_recommends_buying_in_instalments():
    d = series(900, drift=0.0)
    d.loc[d.index[-5:], ["close", "high"]] *= np.linspace(1.1, 1.6, 5)[:, None]
    v = assess(d, vol_rank=5)
    assert v.stretched and any(r[0] == "Einstiegszeitpunkt" for r in v.reasons)


def _lt_client(price=1.0, days=900):
    import numpy as np
    from tests.test_core import AdvisorClient

    class Lt(AdvisorClient):
        def price(self, s):
            return 1.10 if s == "EURUSDT" else price

        def klines(self, s, i, n):
            import pandas as pd
            m = min(n, days if i == "1d" else 300)
            x = np.linspace(0, 1, m)
            c = price * (1 + 0.6 * x + 0.04 * np.sin(x * 40))
            step = 86_400_000 if i == "1d" else 3_600_000
            return pd.DataFrame({"open_time": np.arange(m) * step + 1_000, "open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": np.full(m, 1e6)})

        def history(self, s, i, total=3000):
            return self.klines(s, i, total)

        def ticker_24h(self, s):
            return {"price": price, "change_pct": 1.0, "quote_volume": 1e9}
    return Lt({})


def _lt_cfg(tmp_path, **kw):
    from trading_bot import settings
    base = dict(settings.DEFAULTS, budget_eur=100, coin_mode="list", symbols="ETHUSDT", use_model=False, use_extras=False, dry_run=True, news_on=False, coin_info=False)
    base.update(kw)
    cfg = settings.to_config(base)
    cfg.holdings_file = str(tmp_path / "h.json")
    cfg.suggestions_file = str(tmp_path / "s.json")
    return cfg


def test_langfrist_pipeline_suggests_established_coin_with_instalments(tmp_path):
    from trading_bot.advisor import Advisor
    cfg = _lt_cfg(tmp_path, strategy_mode="langfristig")
    assert cfg.strategy_mode == "langfrist"
    sug, _, _ = Advisor(cfg, _lt_client()).scan()
    assert sug, "etablierter Coin mit 900 Tagen Historie muss vorgeschlagen werden"
    s = sug[0]
    assert s.long_term_only and abs(s.sl_pct - 50.0) < 1e-9 and s.lv and s.lv.eligible
    assert 1 <= s.instalments <= 3 and s.instalment_eur >= 5


def test_langfrist_rejects_young_coin(tmp_path):
    from trading_bot.advisor import Advisor
    sug, _, _ = Advisor(_lt_cfg(tmp_path), _lt_client(days=200)).scan()
    assert not sug                                                  # zu wenig Historie (< 730 Tage)


def test_beides_prefers_longterm_for_robust_coin_and_falls_back_to_short(tmp_path):
    from trading_bot.advisor import Advisor
    cfg = _lt_cfg(tmp_path)
    assert cfg.strategy_mode == "beides"
    sug, _, _ = Advisor(cfg, _lt_client()).scan()
    assert sug and sug[0].horizon == "lang" and sug[0].long_term_only and sug[0].instalments >= 1     # robust -> zum Halten
    # junger Coin (zu wenig Historie): kein Langfrist-Vorschlag; ein starkes Kurzfrist-Signal bleibt aber möglich oder wird erklärt
    sug2, _, ov2 = Advisor(_lt_cfg(tmp_path, min_volume_musd=1.0), _lt_client(days=200)).scan()
    for s in sug2:
        assert s.horizon == "kurz" or s.long_term_only          # nie „lang“ ohne bestandenen Robustheits-Check
    assert sug2 or ov2                                          # entweder Kurzfrist-Vorschlag oder erklärter Grund


def test_settings_default_is_beides_and_old_langfristig_is_migrated(tmp_path, monkeypatch):
    import json
    from trading_bot import settings
    monkeypatch.setenv("KRYPTO_HOME", str(tmp_path))
    assert settings.to_config(dict(settings.DEFAULTS)).strategy_mode == "beides"
    (tmp_path / "settings.json").write_text(json.dumps({"settings_version": 2, "strategy_mode": "langfristig", "budget_eur": 100}), encoding="utf-8")
    s = settings.load()
    assert s["strategy_mode"] == "beides (automatisch)" and s["settings_version"] == 3
    (tmp_path / "settings.json").write_text(json.dumps({"settings_version": 3, "strategy_mode": "kurzfristig"}), encoding="utf-8")
    assert settings.load()["strategy_mode"] == "kurzfristig"                    # bewusste Wahl bleibt erhalten


def _held_cfg(tmp_path, entry, qty, **kw):
    from trading_bot import holdings as hold
    cfg = _lt_cfg(tmp_path, **kw)
    hold.add(cfg.holdings_file, "ETHUSDT", entry, qty, ts_ms=1_000 + 299 * 3_600_000)
    return cfg


def test_addon_hint_for_held_robust_coin_below_entry(tmp_path):
    from trading_bot.advisor import Advisor
    cfg = _held_cfg(tmp_path, entry=1.6, qty=10.0, budget_eur=200, news_on=False)       # Kurs ≈ 1,6 · hier: Einstieg deutlich über Kurs? Kurs 1,0-1,6
    sug, adv, _ = Advisor(cfg, _lt_client(price=1.0)).scan()
    a = adv[0]
    assert a.addon and a.addon.kind == "guenstiger" and a.addon.dip_pct < -10
    assert 5 <= a.addon.eur <= 50 and a.addon.eur == int(a.addon.eur)
    assert a.addon.new_entry < a.entry and a.addon.new_entry > a.price * 0.5              # Durchschnitt sinkt


def test_no_addon_when_not_robust_or_greedy_or_news_or_position_full(tmp_path):
    from trading_bot.advisor import Advisor
    from trading_bot.news import NewsItem
    cfg = _held_cfg(tmp_path, entry=1.6, qty=10.0, budget_eur=200, news_on=False)
    assert not Advisor(cfg, _lt_client(price=1.0, days=200)).scan()[1][0].addon          # zu junger Coin -> kein Nachkauf

    class Fixed:
        status = ""
        def __init__(self, items): self.items = items
        def refresh(self): pass
        def for_coin(self, base): return self.items
    cfg2 = _held_cfg(tmp_path, entry=1.6, qty=10.0, budget_eur=200, news_on=True)
    adv = Advisor(cfg2, _lt_client(price=1.0))
    adv.newsp = Fixed([NewsItem("danger", "delist", "Binance Will Delist ETH", "Binance", text="Delisting", coins=["ETH"])])
    assert not adv.scan()[1][0].addon                                                    # Nachrichten-Sperre
    big = _held_cfg(tmp_path, entry=1.0, qty=1000.0, budget_eur=100, news_on=False)       # Position viel größer als erlaubter Anteil
    assert not Advisor(big, _lt_client(price=1.0)).scan()[1][0].addon
    kurz = _held_cfg(tmp_path, entry=1.6, qty=10.0, budget_eur=200, news_on=False, strategy_mode="kurzfristig")
    assert not Advisor(kurz, _lt_client(price=1.0)).scan()[1][0].addon                   # nur Langfrist/Beides


def test_advisor_attaches_coin_info_and_earn_apr(tmp_path):
    from trading_bot import holdings as hold
    from trading_bot.advisor import Advisor
    from trading_bot.coininfo import CoinInfo
    cfg = _held_cfg(tmp_path, entry=1.0, qty=10.0, budget_eur=200, news_on=False, coin_info=True)
    cl = _lt_client(price=1.0)
    cl.api_key = "k"
    cl.balances = lambda: {"ETH": 10.0}
    cl.funding_balances = lambda: {}
    cl.all_prices = lambda: {"ETHUSDT": 1.0, "EURUSDT": 1.1}
    cl.my_trades = lambda s, limit=1000: []
    cl.earn_flexible = lambda: {"ETH": 2.5}
    adv = Advisor(cfg, cl)

    class P:
        def refresh(self): pass
        def get(self, b): return CoinInfo("Ether", 2, 1.9e11, 1e8, 1e8, None, 1.9e11, -60.0) if b == "ETH" else None
    adv.coininfo = P()
    hold.add(cfg.holdings_file, "ETHUSDT", 1.0, 10.0)
    _, advices, _ = adv.scan()
    assert adv.coininfo_map["ETH"].name == "Ether" and advices[0].earn_apr == 2.5


def test_addon_aufstocken_only_with_target_allocation_underweight(tmp_path):
    from trading_bot import holdings as hold
    from trading_bot.advisor import Advisor
    # Kein Minus (Kurs = Einstieg), Position klein: ohne Zielverteilung KEIN Hinweis (kein Dauer-Rauschen)
    cfg = _held_cfg(tmp_path, entry=1.0, qty=10.0, budget_eur=200, news_on=False)
    assert not Advisor(cfg, _lt_client(price=1.0)).scan()[1][0].addon
    # Zwei Positionen (ETH 10 €, XRP 5 €); Ziel: ETH 40 %, XRP 60 % -> XRP ist zu klein, ETH zu groß
    cfg2 = _held_cfg(tmp_path, entry=1.0, qty=10.0, budget_eur=200, news_on=False, target_weights="ETH 40; XRP 60")
    hold.add(cfg2.holdings_file, "XRPUSDT", 1.0, 5.0, ts_ms=1_000 + 299 * 3_600_000)
    advs = {a.symbol: a for a in Advisor(cfg2, _lt_client(price=1.0)).scan()[1]}
    assert advs["XRPUSDT"].addon and advs["XRPUSDT"].addon.kind == "aufstocken" and "Zielverteilung" in " ".join(advs["XRPUSDT"].addon.reasons)
    assert not advs["ETHUSDT"].addon                                                  # ETH liegt über Ziel -> kein Nachkauf-Hinweis
