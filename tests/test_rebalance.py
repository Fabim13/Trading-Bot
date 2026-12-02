from trading_bot import rebalance
from trading_bot.advisor import HoldingAdvice


def adv(sym, qty, price):
    return HoldingAdvice(sym, price, price, qty, 0.0, "HALTEN", "", price * 0.5)


def test_parse_targets_and_errors():
    t, e = rebalance.parse("btc 40; ETH 30,5%\nxrp 29")
    assert t == {"BTC": 40.0, "ETH": 30.5, "XRP": 29.0} and e == []
    t2, e2 = rebalance.parse("BTC 60; ETH 50; Quatsch; SOL 0")
    assert any("Summe" in x for x in e2) and "Quatsch" in e2 and "SOL 0" in e2
    assert rebalance.parse("") == ({}, []) and rebalance.parse(None) == ({}, [])


def test_plan_finds_most_underweight_coin_and_buy_amount():
    # Depot 100 €: BTC 70, ETH 30. Ziel: BTC 40, ETH 30, XRP 30
    a = [adv("BTCUSDT", 70, 1.0), adv("ETHUSDT", 30, 1.0)]
    rows, nxt = rebalance.plan(a, {"BTC": 40.0, "ETH": 30.0, "XRP": 30.0}, 1.0)
    by = {r["coin"]: r for r in rows}
    assert by["BTC"]["state"] == "over" and by["ETH"]["state"] == "ok" and by["XRP"]["state"] == "under"
    assert nxt["coin"] == "XRP"
    # x so, dass (0 + x)/(100 + x) = 30 %  ->  x = 30 / 0.7 ≈ 42,86
    assert abs(nxt["buy_eur"] - 100 * 0.3 / 0.7) < 1e-9
    assert rows[0]["coin"] == "XRP"                                                           # am stärksten unter Ziel zuerst
    rows2, nxt2 = rebalance.plan([adv("BTCUSDT", 40, 1.0), adv("ETHUSDT", 30, 1.0), adv("XRPUSDT", 30, 1.0)], {"BTC": 40.0, "ETH": 30.0, "XRP": 30.0}, 1.0)
    assert nxt2 is None and all(r["state"] == "ok" for r in rows2)
    assert rebalance.plan(a, {}, 1.0) == ([], None) and rebalance.plan(a, {"BTC": 50.0}, None) == ([], None)
    other = rebalance.plan(a + [adv("DOGEUSDT", 5, 1.0)], {"BTC": 70.0}, 1.0)[0]
    assert {r["coin"]: r["state"] for r in other}["DOGE"] == "none"                          # Coin ohne Ziel wird markiert


def test_target_settings_validation():
    from trading_bot import settings
    assert settings.validate(dict(settings.DEFAULTS, target_weights="BTC 40; ETH 30")) == []
    assert any("Zielverteilung" in e for e in settings.validate(dict(settings.DEFAULTS, target_weights="BTC 80; ETH 50")))
    assert settings.to_config(dict(settings.DEFAULTS, target_weights=" BTC 50 ")).target_weights == "BTC 50"
