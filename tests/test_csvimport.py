import calendar
import datetime as _dt

from trading_bot import csvimport

BINANCE = """Date(UTC),Pair,Side,Price,Executed,Amount,Fee
2025-03-01 10:00:00,XRPUSDT,BUY,2.5,20XRP,50USDT,0.02XRP
2025-03-02 11:30:00,XRPUSDT,SELL,2.6,5XRP,13USDT,0.01USDT
2025-03-05 09:15:00,ADAEUR,BUY,0.5,40ADA,20EUR,0.04ADA
2025-03-06 09:15:00,SOLBTC,BUY,0.002,1SOL,0.002BTC,0.001SOL
"""


def utc_ms(y, m, d, hh=0, mm=0):
    return int(calendar.timegm(_dt.datetime(y, m, d, hh, mm).timetuple()) * 1000)


def test_binance_trade_history_only_buys_with_euro_value():
    rows, notes = csvimport.parse(BINANCE, 1.25)                                              # 1,25 USDT je EUR
    assert [(r["coin"], r["qty"]) for r in rows] == [("XRP", 20.0), ("ADA", 40.0)]            # Verkauf und BTC-Paar fehlen
    xrp, ada = rows
    assert xrp["ts"] == utc_ms(2025, 3, 1, 10) and abs(xrp["eur"] - 50 / 1.25) < 1e-9 and abs(ada["eur"] - 20.0) < 1e-9
    assert any("1 Zeile" in n for n in notes)                                                  # SOL/BTC übersprungen und gemeldet
    assert csvimport.parse(BINANCE, None)[0][0]["coin"] == "ADA"                               # ohne Kurs: USDT-Käufe nicht umrechenbar


def test_generic_german_csv_and_unknown_format():
    de = "Datum;Coin;Art;Menge;Preis;Währung;Wert\n05.01.2024 12:00:00;XRP;Kauf;10,5;0,80;EUR;8,40\n06.01.2024;ETH;Verkauf;1;2000;EUR;2000\n"
    rows, notes = csvimport.parse(de, 1.1)
    assert len(rows) == 1 and rows[0]["coin"] == "XRP" and abs(rows[0]["qty"] - 10.5) < 1e-9 and abs(rows[0]["eur"] - 8.4) < 1e-9
    bad, n2 = csvimport.parse("foo;bar\n1;2\n", 1.1)
    assert bad == [] and "Spalten" in n2[0]
    assert csvimport.parse("", 1.1)[1] == ["Die Datei ist leer."]
    assert csvimport.parse("﻿Datum;Coin;Art;Menge;Wert\n", 1.1)[1] == ["Keine Käufe in der Datei gefunden."]


def test_new_only_skips_existing_manual_buys():
    rows, _ = csvimport.parse(BINANCE, 1.25)
    existing = {"XRP": [{"ts": rows[0]["ts"], "qty": 20.0, "eur": 40.0}]}
    assert [r["coin"] for r in csvimport.new_only(rows, existing)] == ["ADA"]
    assert csvimport.new_only(rows, {}) == rows
