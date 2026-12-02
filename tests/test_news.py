import json
import time

from trading_bot.news import NewsProvider, classify_headline


def _ts(h=1):
    return int((time.time() - h * 3600) * 1000)


class R:
    def __init__(self, data=None, content=b""):
        self._d, self.content = data, content

    def raise_for_status(self):
        pass

    def json(self):
        return self._d


def _body(text):
    return json.dumps({"node": "root", "child": [{"node": "text", "text": text}]})


class FakeSession:
    """Binance-Ankündigungen + ein RSS-Feed, ohne Netzwerk."""
    def __init__(self, fail_feeds=False):
        self.fail_feeds = fail_feeds

    def get(self, url, params=None, headers=None, timeout=None):
        if "article/list" in url:
            if params["catalogId"] == 161:
                arts = [
                    {"title": "Binance Will Delist EPIC, QUICK on 2026-10-28", "code": "a1", "releaseDate": _ts(24)},
                    {"title": "Notice of Removal of Spot Trading Pairs - 2026-11-20", "code": "a2", "releaseDate": _ts(24)},
                    {"title": "Binance Futures Will Delist PTBUSDT", "code": "a3", "releaseDate": _ts(24)},
                ]
            else:
                arts = [{"title": "Binance Will Extend the Monitoring Tag to Include BANK, ONE & ZIL, Remove the Seed Tag for HYPE", "code": "m1", "releaseDate": _ts(24)}]
            return R({"data": {"catalogs": [{"articles": arts}]}})
        if "article/detail" in url:
            return R({"data": {"body": _body("At 2026-11-20: GAS/TRY, HBAR/BNB and SOL/USDT")}})
        if self.fail_feeds:
            raise OSError("offline")
        rss = ("<rss><channel><item><title>Solana exploit drains $5M from DeFi app</title><link>http://x/1</link>"
               "<pubDate>Mon, 30 Nov 2099 06:00:00 +0000</pubDate></item>"
               "<item><title>Cardano price rallies on partnership</title><link>http://x/2</link><pubDate>Mon, 30 Nov 2099 06:00:00 +0000</pubDate></item></channel></rss>")
        return R(content=rss.encode())


def test_classify_headline_finds_hard_events_only():
    assert classify_headline("Exchange hacked, $5M stolen")[0] == "hack"
    assert classify_headline("SEC sues crypto firm")[0] == "legal"
    assert classify_headline("Cardano price rallies on partnership") is None


def test_binance_delisting_is_danger_and_futures_is_ignored():
    p = NewsProvider(session=FakeSession())
    p.refresh()
    epic = p.for_coin("EPIC")
    assert epic and epic[0].level == "danger" and epic[0].source == "Binance"
    assert p.for_coin("PTB") == []                              # Futures-Delisting betrifft Spot-Käufer nicht


def test_pair_removal_blocks_only_usdt_pair():
    p = NewsProvider(session=FakeSession())
    p.refresh()
    assert p.for_coin("SOL")[0].level in ("danger", "warn")      # SOL/USDT wird entfernt -> danger (oder durch Exploit-News gewarnt)
    assert any(n.level == "danger" for n in p.for_coin("SOL"))
    hbar = p.for_coin("HBAR")
    assert hbar and hbar[0].level == "warn" and "USDT-Handel bleibt" in hbar[0].text


def test_monitoring_tag_removed_coins_are_not_flagged():
    p = NewsProvider(session=FakeSession())
    p.refresh()
    assert [n.level for n in p.for_coin("BANK")] == ["danger"]
    assert p.for_coin("HYPE") == []


def test_news_headline_warns_but_never_blocks():
    p = NewsProvider(session=FakeSession())
    p.refresh()
    sol = [n for n in p.for_coin("SOL") if n.source != "Binance"]
    assert sol and sol[0].level == "warn" and sol[0].kind == "hack"
    assert p.for_coin("ADA") == []                              # normale Schlagzeile = keine Warnung


def test_sources_failing_is_harmless():
    p = NewsProvider(session=FakeSession(fail_feeds=True))
    p.refresh()
    assert p.for_coin("EPIC")                                   # Binance-Teil funktioniert weiter

    class Dead:
        def get(self, *a, **k):
            raise OSError("offline")
    d = NewsProvider(session=Dead())
    d.refresh()
    assert d.items == [] and "keine" in d.status and d.for_coin("BTC") == []


def test_advisor_blocks_buy_on_binance_delisting_and_shows_warning(tmp_path):
    from tests.test_longterm import _lt_client, _lt_cfg
    from trading_bot.advisor import Advisor
    from trading_bot.news import NewsItem

    class Fixed:
        def __init__(self, items):
            self.items, self.status = items, "1 Quellen erreichbar"

        def refresh(self):
            pass

        def for_coin(self, base):
            return [n for n in self.items if base in n.coins]

    cfg = _lt_cfg(tmp_path, news_on=True)
    ok = Advisor(cfg, _lt_client())
    ok.newsp = Fixed([])
    assert ok.scan()[0], "ohne Nachricht gibt es einen Vorschlag"
    warn = Advisor(cfg, _lt_client())
    warn.newsp = Fixed([NewsItem("warn", "legal", "SEC sues ETH app", "Cointelegraph", text="Klage / Ermittlung", coins=["ETH"])])
    sug = warn.scan()[0]
    assert sug and sug[0].news and sug[0].news[0].level == "warn"          # Hinweis, aber kein Block
    bad = Advisor(cfg, _lt_client())
    bad.newsp = Fixed([NewsItem("danger", "delist", "Binance Will Delist ETH", "Binance", text="Delisting", coins=["ETH"])])
    sug, _, ov = bad.scan()
    assert not sug and any("Nachrichten-Sperre" in o.note for o in ov)


def test_hack_headlines_do_not_alarm_for_btc_and_eth_but_do_for_others():
    from trading_bot.news import NewsItem
    p = NewsProvider(session=FakeSession())
    p.refresh()
    p.items += [NewsItem("warn", "hack", "Mercado Bitcoin restores trading after $49M hack", "Cointelegraph", text="Hack / Sicherheitsvorfall"),
                NewsItem("warn", "legal", "SEC sues Ethereum app", "CoinDesk", text="Klage / Ermittlung")]
    assert [n for n in p.for_coin("BTC") if n.kind == "hack"] == []                       # Börsen-Hack mit „Bitcoin“ im Namen: kein Alarm
    assert any(n.kind == "legal" for n in p.for_coin("ETH"))                              # Klage bleibt sichtbar
    assert any(n.kind == "hack" for n in p.for_coin("SOL"))                               # bei anderen Coins weiter gewarnt (Test-Feed: Solana-Exploit)
