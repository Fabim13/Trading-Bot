# Vergleich ähnlicher Open-Source-Bots (Stand Nov 2026)

Quellen: GitHub-Seite von Freqtrade sowie Vergleichsartikel (deploy.finance, python.financial, gainium.io). Sterne/Funktionen können sich ändern.

| Bot | Fokus | Stärken | Schwächen |
|---|---|---|---|
| **Freqtrade** (~57k ★, GPL-3.0) | Strategie-Entwicklung, Spot/Futures | Backtesting, Hyperopt, Dry-Run, SQLite-Persistenz, Telegram + WebUI, Black-/Whitelist, `stopentry`/`forceexit`, Lookahead-Analyse, FreqAI (ML) | Keine Gewinn-Strategie enthalten; hohe Einstiegshürde (TA-Lib, Docker, Konfig); Betrieb & Risiko-Regeln liegen beim Nutzer |
| **Hummingbot** (~18–21k ★, Apache-2.0) | Market Making, Arbitrage, 40+ Börsen inkl. DEX | Connector-Architektur, institutionelle Ausführung, Gateway CEX+DEX | Komplex; Inventar-/Börsenrisiko beim Nutzer; Overkill für einfaches Signal-Trading |
| **OctoBot** | Einsteigerfreundlich, Web-UI | Einfacher Start, Module („Tentacles“), Backtesting | Weniger Tiefe als Freqtrade; Cloud-Option bringt Key-Abhängigkeit |
| **Jesse** (~9k ★, MIT-Kern) | Research/Backtesting | Saubere Strategie-API, Monte-Carlo, Train/Test-Optimierung | Live-/Paper-Handel nur per kostenpflichtigem Plugin; weniger Börsen |
| **CCXT** | Bibliothek, kein Bot | 100+ Börsen einheitlich | Keine Strategie, kein Risikomanagement |

**Gemeinsame Lücken aller Bots** (laut Vergleichen): Betrieb/Monitoring, selbst codiertes Risikomanagement (Drawdown-Limits, Kill-Switch), Verwahrung der API-Keys.

## Was wir übernommen haben
| Stärke | Quelle | Umsetzung bei uns |
|---|---|---|
| Backtesting vor Live-Handel | Freqtrade, Jesse | `backtest.py` / `trading_bot/backtest.py`: gleiche Strategie + Risikoregeln, Fees, Max-Drawdown, Vergleich mit Buy&Hold |
| Look-ahead-Schutz | Freqtrade (lookahead-analysis) | Signal aus Kerze *i*, Ausführung zur Eröffnung *i+1*; SL/TP pessimistisch über Low/High |
| Dry-Run als Standard | Freqtrade | `DRY_RUN=true` Default, Testnet-Stufe, Live nur mit Bestätigung |
| Persistenz & Nachvollziehbarkeit | Freqtrade (SQLite) | `data/state.json` + CSV-Journal `data/trades.csv` |
| Kill-Switch / `stopentry` | Freqtrade, Lücke aller Bots | `data/STOP`-Datei + Tagesverlust-Limit (`MAX_DAILY_LOSS_PCT`) |
| Black-/Whitelist | Freqtrade | `SYMBOLS` / `BLACKLIST` |
| Cooldown nach Exit | Freqtrade (Protections) | `COOLDOWN_MINUTES` |
| Uhr-Check (NTP) | Freqtrade-Doku | `clock_drift_ms()` beim Start |
| Robuste API-Anbindung | CCXT-Prinzip | Retry mit Backoff nur für GETs (Orders werden nie doppelt gesendet), 429/418-Handling |
| Schlanke, lesbare Codebasis | Gegenpol zu Freqtrade/Hummingbot | ~500 Zeilen, nur `requests` + `pandas`, keine TA-Lib |

## Bewusst (noch) nicht übernommen
- Hyperopt/FreqAI (Überanpassungsgefahr, hoher Aufwand), Futures/Leverage, Market Making, DEX, Web-UI.
- Mögliche nächste Schritte: Walk-Forward-Test, Positionsgröße nach Volatilität (ATR), serverseitige Stop-Orders bei Binance (OCO).


## Nachtrag Dez 2026: weitere Ideen aus ähnlichen Tools
Quellen: Freqtrade-Dokumentation (Protections), Rebalancing-Bots für Binance (GitHub), CEXTrader (DCA/Grid, Paper-Trading), rotki und tax-lot-tracker (Steuer-Abrechnung), Ghostfolio (Depot-Analyse).

| Idee | Quelle | Umsetzung bei uns |
|---|---|---|
| Schutzregeln: StoplossGuard, MaxDrawdown, CooldownPeriod | Freqtrade | `protections.py` – wirken auf Kaufvorschläge; Notbremse-Knopf für den Wächter |
| Kostenbasis je Verkauf, Export, fehlende Anschaffungen nachtragen | rotki, tax-lot-tracker | Steuer-Detailtabelle (Anlage SO), „Kauf nachtragen“, CSV-Import |
| Entwicklung über Zeiträume, Benchmark | Ghostfolio | `perf.py` – Index ohne Käufe/Verkäufe, Vergleich mit Bitcoin |
| Statische Risikoanalyse des Depots | Ghostfolio | `depotcheck.py` – Ampel in einfachen Sätzen |
| Zielverteilung / Threshold-Rebalancing | Rebalancing-Bots | `rebalance.py` – nur Hinweis, kein automatischer Handel |
| Regelmäßiges Investieren (DCA) | DCA-Bots | `savings.py` – Erinnerung, du kaufst selbst |

Bewusst nicht übernommen: Grid-Bots, Hebel/Futures, automatisches Kaufen, KI-Optimierung, Copy-Trading, Web-/Handy-Oberfläche.
