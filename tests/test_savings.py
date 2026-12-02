from trading_bot import savings

DAY = 86_400_000


def test_savings_schedule_done_and_snooze(tmp_path):
    f = str(tmp_path / "sav.json")
    t0 = 1_800_000_000_000
    assert savings.status(False, 50, 30, f, t0) is None                                        # aus
    s = savings.status(True, 50.0, 30, f, t0)
    assert s["due"] and s["first"] and s["eur"] == 50.0                                        # erster Termin sofort
    savings.mark_done(f, t0)
    s2 = savings.status(True, 50.0, 30, f, t0 + 10 * DAY)
    assert not s2["due"] and not s2["first"] and abs(s2["next_ts"] - (t0 + 30 * DAY)) < 1       # nächster Termin in 30 Tagen
    assert savings.status(True, 50.0, 30, f, t0 + 30 * DAY)["due"]
    savings.snooze(f, t0 + 30 * DAY, 24)
    assert not savings.status(True, 50.0, 30, f, t0 + 30 * DAY + 3_600_000)["due"]             # „Später erinnern“
    assert savings.status(True, 50.0, 30, f, t0 + 31 * DAY + 1)["due"]
    savings.mark_done(f, t0 + 31 * DAY)
    assert not savings.status(True, 50.0, 30, f, t0 + 32 * DAY)["due"]                         # Zeitraum beginnt neu (Schlummern aufgehoben)
    assert savings.INTERVALS == {"wöchentlich": 7, "alle 2 Wochen": 14, "monatlich": 30}


def test_savings_alert_and_settings(tmp_path):
    from trading_bot import alerts, settings
    ev, keys = alerts.events(set(), [], [], {"due": True, "eur": 50.0})
    assert [t for _, t, _ in ev] == ["Sparplan fällig"] and "savings" in keys
    assert alerts.events(keys, [], [], {"due": True, "eur": 50.0})[0] == []                      # nur einmal melden
    assert alerts.events(None, [], [], {"due": True, "eur": 50.0})[0] == []                      # erster Lauf: nichts
    cfg = settings.to_config(dict(settings.DEFAULTS, savings_on=True, savings_eur=25, savings_interval="Alle 2 Wochen"))
    assert cfg.savings_on and cfg.savings_eur == 25.0 and cfg.savings_days == 14
    assert settings.validate(dict(settings.DEFAULTS, savings_on=True, savings_eur=2)) and settings.validate(dict(settings.DEFAULTS, savings_interval="täglich"))
    assert settings.validate(dict(settings.DEFAULTS, savings_on=True, savings_eur=50)) == []
