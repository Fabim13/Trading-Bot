from trading_bot import depotcheck
from trading_bot.advisor import HoldingAdvice
from trading_bot.coininfo import CoinInfo
from trading_bot.holdings import TaxInfo

DAY = 86_400_000


def adv(sym, qty, price, entry=None, stop=None):
    a = HoldingAdvice(sym, entry or price, price, qty, ((price / (entry or price)) - 1) * 100, "HALTEN", "", stop if stop is not None else price * 0.5)
    return a


def lv(items):
    return {t: l for l, t, _ in items}


def test_single_coin_and_concentration_levels():
    one = depotcheck.check([adv("AUSDT", 10, 1.0)], {}, 1.0, 100.0, 0)
    assert lv(one)["Keine Streuung"] == "bad" and one[0][0] == "bad"                               # schlimmstes zuerst
    two = depotcheck.check([adv("AUSDT", 75, 1.0), adv("BUSDT", 25, 1.0)], {}, 1.0, 100.0, 0)
    assert lv(two)["Sehr stark konzentriert"] == "bad"
    mid = depotcheck.check([adv("AUSDT", 60, 1.0), adv("BUSDT", 40, 1.0)], {}, 1.0, 100.0, 0)
    assert lv(mid)["Stark konzentriert"] == "warn"
    good = depotcheck.check([adv("BTCUSDT", 40, 1.0), adv("ETHUSDT", 30, 1.0), adv("SOLUSDT", 30, 1.0)], {}, 1.0, 1000.0, 0)
    assert lv(good)["Gute Streuung"] == "ok" and lv(good)["Keine auffälligen Risiken"] == "ok"
    assert depotcheck.check([], {}, 1.0, 100.0, 0) == []


def test_small_coins_dilution_losses_stop_risk_and_tax_dates():
    ci = {"ZZZ": CoinInfo("Zzz", 400, 1e7, 1e6, 1e7, 1e7, 1e7, -50.0), "SUI": CoinInfo("Sui", 30, 2.6e9, 4.1e9, 10e9, 10e9, 6.3e9, -50.0)}
    a = [adv("ZZZUSDT", 40, 1.0, entry=2.0), adv("SUIUSDT", 30, 1.0), adv("BTCUSDT", 30, 1.0, stop=0.1)]
    now = 1_800_000_000_000
    a[2].tax = TaxInfo(0.0, 30.0, 0.0, now + 10 * DAY, now + 10 * DAY, 5.0)
    res = depotcheck.check(a, ci, 1.0, 100.0, now)
    l = lv(res)
    assert l["Viele kleine Coins"] == "warn" and l["Viele Coins noch nicht im Umlauf"] == "warn"
    assert l["Positionen mit großem Minus"] == "warn" and l["Bald steuerfrei"] == "info"
    assert l["Hohes Risiko bei den Notfall-Stops"] == "warn"
    txt = " ".join(t for _, _, t in res)
    assert "ZZZ" in txt and "SUI" in txt and "in 11 Tagen steuerfrei" in txt
