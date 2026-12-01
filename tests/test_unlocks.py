import datetime as _dt

from trading_bot import unlocks
from trading_bot.coininfo import CoinInfo, refresh_notes


def ms(y, m, d):
    return int(_dt.datetime(y, m, d).timestamp() * 1000)


def test_parse_manual_unlock_list_and_errors():
    items, errs = unlocks.parse("SUI 15.12.2026 4; arb 2027-03-16 2,1%\nXYZ kaputt; 99.99.2026 ETH")
    assert [(i["coin"], i["pct"]) for i in items] == [("SUI", 4.0), ("ARB", 2.1)] and len(errs) == 2
    assert unlocks.parse("")[0] == [] and unlocks.parse(None)[1] == []


def test_warnings_only_within_window_and_never_blocking():
    now = ms(2026, 12, 1)
    items = unlocks.parse("SUI 15.12.2026 4; ARB 01.06.2027; SUI 30.11.2026")[0]
    w = unlocks.warnings(items, "SUI", now)
    assert len(w) == 2 and all(n.level == "warn" and n.kind == "unlock" for n in w)         # in 14 Tagen + gerade erst vorbei
    assert any("in 14 Tagen" in n.text and "4 %" in n.text for n in w)
    assert unlocks.warnings(items, "ARB", now) == [] and unlocks.warnings(items, "BTC", now) == []     # ARB zu weit weg


def test_supply_history_growth_needs_observation_period(tmp_path):
    day = 86_400_000
    h = unlocks.SupplyHistory(str(tmp_path / "s.json"))
    t0 = ms(2026, 1, 1)
    h.record("SUI", 100.0, t0)
    h.record("SUI", 101.0, t0 + 5 * day)
    assert h.growth("SUI", t0 + 5 * day) is None                                              # < 14 Tage beobachtet
    h.record("SUI", 108.0, t0 + 30 * day)
    pct, span = h.growth("SUI", t0 + 30 * day)
    assert abs(pct - 8.0) < 1e-9 and abs(span - 30) < 1e-9
    h.record("SUI", 109.0, t0 + 30 * day + 3_600_000)                                        # < 20 Std. später: kein neuer Eintrag
    assert len(h.d["SUI"]) == 3
    h.save()
    assert unlocks.SupplyHistory(str(tmp_path / "s.json")).d["SUI"][-1][1] == 108.0           # bleibt nach Neustart erhalten
    info = CoinInfo("Sui", 30, 2.6e9, 108.0, 200.0, 200.0, 5e9, -50.0)
    info.growth = (8.0, 30.0)
    refresh_notes(info)
    assert any("gewachsen" in n[1] and n[0] == "warn" for n in info.notes)                    # 8 % in 30 Tagen = deutliches Wachstum


def test_settings_validation_for_unlock_list():
    from trading_bot import settings
    assert settings.validate(dict(settings.DEFAULTS, token_unlocks="SUI 15.12.2026 4")) == []
    assert any("Token-Freischaltungen" in e for e in settings.validate(dict(settings.DEFAULTS, token_unlocks="Quatsch")))
    assert settings.to_config(dict(settings.DEFAULTS, token_unlocks="SUI 15.12.2026")).token_unlocks == "SUI 15.12.2026"
