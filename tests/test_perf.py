from trading_bot import perf
from trading_bot.advisor import HoldingAdvice

DAY = 86_400_000


def adv(sym, qty, price):
    return HoldingAdvice(sym, price, price, qty, 0.0, "HALTEN", "", price * 0.5)


def test_index_ignores_purchases_and_compares_with_bitcoin(tmp_path):
    f = str(tmp_path / "p.json")
    t0 = 1_800_000_000_000
    assert perf.record(f, [adv("AUSDT", 10, 1.0)], 100.0, 1.0, t0)                       # Wert 10 €, Bitcoin 100
    assert not perf.record(f, [adv("AUSDT", 10, 1.0)], 100.0, 1.0, t0 + 3_600_000)         # < 20 Std.: kein neuer Punkt
    assert perf.record(f, [adv("AUSDT", 10, 1.1)], 105.0, 1.0, t0 + 10 * DAY)              # +10 % Kurs, Bitcoin +5 %
    assert perf.record(f, [adv("AUSDT", 110, 1.1)], 105.0, 1.0, t0 + 11 * DAY)             # 100 Stück GEKAUFT: Depotwert springt, Index darf nicht springen
    s = perf.summary(f, t0 + 11 * DAY)
    assert abs(s["depot"] - 10.0) < 1e-9 and abs(s["btc"] - 5.0) < 1e-9 and s["n"] == 3
    assert s["series"][0][1:] == (100.0, 100.0) and abs(s["series"][-1][1] - 110.0) < 1e-9
    by = {w: (days, d, b) for w, days, d, b in s["periods"]}
    assert 7 in by and abs(by[7][0] - 11) < 1e-9 and abs(by[7][1] - 10.0) < 1e-9             # nächster Punkt liegt 11 Tage zurück -> tatsächlicher Zeitraum wird genannt
    assert 365 not in by and 90 not in by                                                    # Zeiträume noch nicht abgedeckt


def test_summary_needs_enough_data_and_handles_new_and_sold_coins(tmp_path):
    f = str(tmp_path / "p.json")
    t0 = 1_800_000_000_000
    assert perf.summary(f, t0) is None
    perf.record(f, [adv("AUSDT", 10, 1.0)], 100.0, 1.0, t0)
    assert perf.summary(f, t0) is None                                                       # nur ein Punkt
    perf.record(f, [adv("BUSDT", 5, 2.0)], 100.0, 1.0, t0 + 2 * DAY)                        # A verkauft, B neu: keine gemeinsamen Coins -> Index bleibt
    s = perf.summary(f, t0 + 2 * DAY)
    assert s is not None and abs(s["depot"]) < 1e-9
    assert not perf.record(str(tmp_path / "x.json"), [], 100.0, 1.0, t0) and not perf.record(str(tmp_path / "x.json"), [adv("A", 1, 1)], None, 1.0, t0)
