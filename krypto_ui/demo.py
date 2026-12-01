"""Erfundene Beispieldaten (für Selbsttest und Bildschirmfotos der Oberfläche)."""
import math
import time

from trading_bot.advisor import AddOn, HoldingAdvice, Overview, Suggestion
from trading_bot.holdcheck import HoldVerdict
from trading_bot.coininfo import CoinInfo, _notes
from trading_bot.holdings import TaxInfo
from trading_bot.news import NewsItem
from .engine import Snapshot


def series(start, drift, amp, n=48, phase=0.0):
    return [start * (1 + drift * i / n + amp * math.sin(i / 4 + phase)) for i in range(n)]


def _hv(verdict, score, summary, r30, r90, rel, hi, vol):
    f = [("Langfrist-Trend", 1 if score > 0 else -1, "Kurs über dem 200-Tage-Durchschnitt (+18 %)" if score > 0 else "Kurs unter dem 200-Tage-Durchschnitt (-14 %)"),
         ("Mittelfrist-Trend", 1 if score > 0 else -1, "Kurs über dem 50-Tage-Durchschnitt (+9 %)" if score > 0 else "Kurs unter dem 50-Tage-Durchschnitt (-8 %)"),
         ("30-Tage-Momentum", 1 if r30 > 5 else -1 if r30 < -10 else 0, f"{r30:+.0f} % in 30 Tagen"),
         ("90-Tage-Trend", 1 if r90 > 10 else -1 if r90 < -15 else 0, f"{r90:+.0f} % in 90 Tagen"),
         ("Stärke vs. Bitcoin", 1 if rel > 5 else -1 if rel < -10 else 0, f"{rel:+.0f} Prozentpunkte gegenüber Bitcoin (90 Tage)"),
         ("Schwankung", 0, f"Jährliche Schwankung ca. {vol:.0f} %")]
    return HoldVerdict(verdict, score, f, summary, r30, r90, rel, hi, vol)


def demo_snapshot() -> Snapshot:
    sol, eth, btc, xrp, ada, doge = (series(150, .03, .012, phase=2), series(3120, .02, .006), series(98000, -.01, .004, phase=1),
                                     series(2.4, -.03, .01), series(0.9, .015, .02, phase=3), series(0.31, -.01, .03, phase=4))
    sug = [Suggestion("SOLUSDT", sol[-1], 4, sol[-1] * 1.002, sol[-1] * .979, sol[-1] * 1.042, 24.8, 0.164, .52, 1.04,
                      ["EMA9>EMA21 (Aufwärtstrend)", "MACD-Momentum steigt", "RSI 33 überverkauft"], sol, 2.1, 4.2, 0.46, 0.62,
                      "Modell bestätigt", {"auc": 0.583, "base_rate": 0.34},
                      [("Trend", 1, "EMA9>EMA21 (Aufwärtstrend)"), ("Momentum", 1, "MACD-Momentum steigt"), ("RSI", 1, "RSI 33 überverkauft"),
                       ("Volumen", 1, "Volumen 2.1× Durchschnitt bei steigender Kerze"),
                       ("Übergeordneter Trend", 1, "Übergeordneter Trend (höherer Zeitrahmen) aufwärts"),
                       ("Funding", -1, "Funding-Rate 0.062% (viele gehebelte Longs)"),
                       ("Kaufdruck", 1, "Aggressive Käufer dominieren (61 % des Volumens)"), ("Mehr-Zeitraum-Trend", 1, "Trend auf 5 von 5 Zeithorizonten aufwärts"),
                       ("Futures-Basis (Info)", 0, "Perpetual-Basis +0.041 % – fließt nicht in den Score ein")],
                      sol[-1] * .955, sol[-1] * 1.05, 1.05,
                      _hv("Trend aufwärts", 2, "Dafür: über dem 50-Tage-Durchschnitt; +21 % in 90 Tagen.", 6, 21, 4, -31, 88),
                      {"n": 61, "n_eff": 34, "hit_rate": 0.41, "base_rate": 0.33, "ev_pct": 0.19}, 18.0, 0.36, 2.1),
           Suggestion("ADAUSDT", ada[-1], 3, ada[-1] * 1.002, ada[-1] * .85, ada[-1] * 2.0, 19.5, 21.0, 2.93, 19.5,
                      ["EMA9>EMA21 (Aufwärtstrend)", "ADX 31: starker Aufwärtstrend"], ada, 15.0, 100.0, 0.41, 0.18,
                      "Modell bestätigt", {"auc": 0.561, "base_rate": 0.33}, [("Trend", 1, "EMA9>EMA21"), ("Trendstärke", 1, "ADX 31")],
                      ada[-1] * .94, ada[-1] * 1.06, 1.5,
                      _hv("Trend klar aufwärts", 4, "Dafür: Kurs über dem 200-Tage-Durchschnitt; stärker als Bitcoin (90 Tage).", 9, 28, 11, -35, 71),
                      {"n": 14, "n_eff": 7, "hit_rate": 0.43, "base_rate": 0.31, "ev_pct": 0.3}, 17.0, 0.34, 2.1, True)]
    adv = [HoldingAdvice("ETHUSDT", 3085.0, eth[-1], 0.0072, (eth[-1] / 3085 - 1) * 100, "HALTEN",
                         "Stop-Loss bei Binance auf 3010 setzen/nachziehen", 3010.0, 3290.0, eth,
                         _hv("Trend klar aufwärts", 4, "Dafür: Kurs über dem 200-Tage-Durchschnitt; stärker als Bitcoin (90 Tage).", 12, 31, 14, -22, 62), True),
           HoldingAdvice("XRPUSDT", 2.55, xrp[-1], 9.0, (xrp[-1] / 2.55 - 1) * 100, "VERKAUFEN",
                         "Verkaufssignal: EMA9<EMA21 (Abwärtstrend)", 2.51, 2.63, xrp,
                         _hv("Trend abwärts", -3, "Dagegen: Kurs unter dem 200-Tage-Durchschnitt; schwächer als Bitcoin (90 Tage).", -18, -27, -31, -58, 96))]
    _n = int(time.time() * 1000)
    adv[0].tax = TaxInfo(0.0, 0.0072, 0.0, _n + 101 * 86_400_000, _n + 101 * 86_400_000, 14.0)
    adv[1].tax = TaxInfo(9.0, 0.0, 0.0, None, None, 0.0)
    adv[0].earn_apr = 2.4
    adv[0].addon = AddOn("guenstiger", 20.0, 0.0062, adv[0].entry * 0.93, -9.8, 3, 6.0, ["Robustheit 92/100 (etabliert, liquide, kein Absturz)", "Kurs 12 % unter deinem Einstieg – ein Nachkauf senkt deinen Durchschnitts-Einstieg"])
    sug[0].news = [NewsItem("warn", "legal", "Regulator prüft Solana-Staking-Produkt (Beispiel)", "Cointelegraph", "https://cointelegraph.com", text="Klage / Ermittlung")]
    adv[1].news = [NewsItem("danger", "delist", "Binance Will Delist XRP/BNB Pair (Beispiel)", "Binance", "https://www.binance.com", text="Binance entfernt XRP/BNB (USDT-Handel bleibt)")]
    names = [("BTCUSDT", btc, "HOLD", -1, "RSI 72 überkauft", .31, -0.8, 9e9), ("DOGEUSDT", doge, "SELL", -2, "EMA9<EMA21 (Abwärtstrend)", None, -3.4, 8e8),
             ("BNBUSDT", series(620, .004, .004), "HOLD", 1, "Kurs unter EMA200", None, 0.4, 7e8),
             ("AVAXUSDT", series(38, .01, .015, phase=5), "HOLD", 2, "Modell rät vom Kauf ab", .22, 2.2, 3e8),
             ("LINKUSDT", series(17, -.02, .02, phase=6), "SELL", -2, "EMA9<EMA21 (Abwärtstrend)", None, -2.1, 2e8)]
    ov = [Overview(s, v[-1], a, sc, n, v, p, [], ch, vol) for s, v, a, sc, n, p, ch, vol in names]
    ov.insert(0, Overview("SOLUSDT", sol[-1], "KAUFEN", 4, "Siehe Kaufvorschlag", sol, .46, [], 5.2, 1.2e9))
    now = int(time.time() * 1000)
    recent = [{"symbol": "SOLUSDT", "status": "ziel", "ret_pct": 1.9, "closed_ts": now - 3_600_000, "long_term": False},
              {"symbol": "ADAUSDT", "status": "stop", "ret_pct": -1.6, "closed_ts": now - 9_000_000, "long_term": False},
              {"symbol": "XRPUSDT", "status": "abgelaufen", "ret_pct": 0.4, "closed_ts": now - 20_000_000, "long_term": False}]
    track = {"n_total": 14, "n_closed": 12, "n_open": 2, "wins": 7, "hit_rate": 7 / 12, "avg_ret": 0.31, "targets": 5, "stops": 5, "recent": recent}
    _ci = CoinInfo("Solana", 7, 7.2e10, 4.6e8, 6.1e8, None, 9.5e10, -55.0, "2025-01-19")
    _ci.notes = _notes(_ci)
    return Snapshot(ts=time.time(), coininfo={"SOL": _ci}, since=("Seit deinem letzten Besuch (28.11. 18:40, vor 3 Tagen)", [("neg", "Depotwert (ohne Käufe/Verkäufe): −2.4 %"), ("neg", "XRP: jetzt Verkaufshinweis – Verkaufssignal: EMA9<EMA21"), ("warn", "ETH: neue Warnung – Klage / Ermittlung (Cointelegraph)"), ("info", "Neuer Kaufvorschlag: SOL")]), track=track, suggestions=sug, advices=adv, overview=ov, source="automatisch von Binance gelesen (DEMO)",
                    eur_rate=1.08, market={"fear_greed": 28, "btc_up": True, "breadth": 0.54}, scanned=30, universe={"mode": "auto", "wanted": 30, "min_volume": 1e7, "above_volume": 30, "fallback": ""}, no_buy_reasons=[("Bitcoin im Abwärtstrend – keine Käufe von Altcoins", 14), ("Kurs unter EMA200 (kein Kauf im Abwärtstrend)", 9), ("EMA9<EMA21 (Abwärtstrend)", 5)],
                    notes=["DEMO mit erfundenen Daten"], guardian="Wächter: Testlauf (keine Orders)", cash_usdt=64.2,
                    account_rows=[{"asset": "ETH", "qty": 0.0072, "spot": 0.0072, "earn": 0.0, "funding": 0.0, "value_usdt": 22.8, "status": "ok"},
                                  {"asset": "XRP", "qty": 9.0, "spot": 0.0, "earn": 9.0, "funding": 0.0, "value_usdt": 20.8, "status": "ok"},
                                  {"asset": "BTC", "qty": 0.00001, "spot": 0.00001, "earn": 0.0, "funding": 0.0, "value_usdt": 0.97, "status": "dust"},
                                  {"asset": "USDT", "qty": 64.2, "spot": 64.2, "earn": 0.0, "funding": 0.0, "value_usdt": 64.2, "status": "stable"}])
