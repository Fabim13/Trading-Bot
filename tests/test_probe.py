from trading_bot import probe
from trading_bot.advisor import HoldingAdvice
from trading_bot.client import BinanceError


class FakeClient:
    def __init__(self, reject=None, min_n=5.0):
        self.reject, self.min_n, self.tested = reject or {}, min_n, []

    def round_qty(self, s, q): return int(q * 1e4) / 1e4
    def min_notional(self, s): return self.min_n

    def test_protection(self, s, qty, tp, stop):
        self.tested.append((s, qty, tp, stop))
        if s in self.reject:
            raise BinanceError(self.reject[s])


def adv(sym, price, qty, stop, tp):
    return HoldingAdvice(sym, price, price, qty, 0.0, "HALTEN", "", stop, tp)


def test_probe_reports_ok_fail_and_skips_in_plain_language():
    c = FakeClient(reject={"BADUSDT": '400 {"code":-1013,"msg":"Filter failure: PERCENT_PRICE"}', "NOKEYUSDT": '401 {"code":-2015,"msg":"Invalid API-key"}'})
    res = probe.run(None, c, [adv("XRPUSDT", 2.0, 20.0, 1.0, 4.0), adv("BADUSDT", 1.0, 20.0, 0.5, 2.0), adv("NOKEYUSDT", 1.0, 20.0, 0.5, 2.0),
                              adv("TINYUSDT", 1.0, 2.0, 0.5, 2.0), adv("DOWNUSDT", 1.0, 20.0, 1.2, 2.0)])
    lv = {n: (l, t) for n, l, t in res}
    assert lv["XRP"][0] == "ok" and "nichts aufgegeben" in lv["XRP"][1]
    assert lv["BAD"][0] == "fail" and "zu weit vom aktuellen Kurs" in lv["BAD"][1]
    assert lv["NOKEY"][0] == "fail" and "Spot-Handel" in lv["NOKEY"][1]
    assert lv["TINY"][0] == "warn" and "Mindestens" not in lv["TINY"][1] and "zu klein" in lv["TINY"][1].lower()
    assert lv["DOWN"][0] == "warn" and "unter der Verlustgrenze" in lv["DOWN"][1]
    assert [t[0] for t in c.tested] == ["XRPUSDT", "BADUSDT", "NOKEYUSDT"]                 # nur sinnvolle Fälle gehen an Binance
    assert "abgelehnt" in probe.summary(res) and probe.summary([("A", "ok", "")]).startswith("Für alle")
    assert probe.run(None, c, [])[0][1] == "warn"


def test_probe_flags_coins_outside_spot_wallet():
    class C(FakeClient):
        pass
    a = adv("XRPUSDT", 2.0, 40.0, 1.0, 4.0)
    res = probe.run(None, C(), [a], {"XRPUSDT": {"spot_qty": 10.0}})
    assert res[0][1] == "warn" and "Spot-Wallet" in res[0][2]


def test_client_test_protection_calls_order_test_twice_without_placing():
    from trading_bot.client import BinanceClient
    c = BinanceClient("k" * 64, "s" * 64, testnet=False)
    calls = []
    c._request = lambda method, base, path, params=None, signed=False: calls.append((method, path, dict(params or {}), signed)) or {}
    c.round_price = lambda s, p: round(p, 4)
    c.test_protection("XRPUSDT", 20.0, 4.0, 1.0)
    assert [x[1] for x in calls] == ["/api/v3/order/test", "/api/v3/order/test"] and all(x[0] == "POST" and x[3] for x in calls)
    assert calls[0][2]["type"] == "LIMIT_MAKER" and calls[1][2]["type"] == "STOP_LOSS_LIMIT" and calls[1][2]["stopPrice"] == "1"
    assert all("/orderList" not in x[1] and x[1] != "/api/v3/order" for x in calls)            # nie ein echter Auftrag
