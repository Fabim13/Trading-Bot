from trading_bot.coininfo import CoinInfoProvider, describe


class R:
    def __init__(self, rows):
        self._r = rows

    def raise_for_status(self):
        pass

    def json(self):
        return self._r


def row(sym, name, rank, cap, circ, total, mx, fdv, ath=-50.0):
    return {"symbol": sym, "name": name, "market_cap_rank": rank, "market_cap": cap, "circulating_supply": circ, "total_supply": total,
            "max_supply": mx, "fully_diluted_valuation": fdv, "ath_change_percentage": ath, "ath_date": "2025-10-06T10:57:42.000Z"}


class Sess:
    def __init__(self, fail=False):
        self.fail, self.calls = fail, 0

    def get(self, url, params=None, timeout=None, headers=None):
        self.calls += 1
        if self.fail:
            raise OSError("offline")
        if params["page"] == 2:
            return R([row("fake", "Fake Token", 400, 1e7, 1e6, 1e6, None, 1e7)])
        return R([row("btc", "Bitcoin", 1, 1.1e12, 20e6, 20.0001e6, 21e6, 1.1e12),
                  row("sui", "Sui", 30, 2.6e9, 4.1e9, 10e9, 10e9, 6.3e9),
                  row("dup", "Big Dup", 5, 1e10, 1e9, 1e9, 1e9, 1e10), row("dup", "Small Dup", 300, 1e7, 1e6, 1e6, 1e6, 1e7)])


def test_coininfo_flags_dilution_and_describes_in_german_format():
    p = CoinInfoProvider(session=Sess())
    p.refresh()
    btc, sui = p.get("btc"), p.get("SUI")
    assert btc.name == "Bitcoin" and abs(btc.float_pct - 95.2) < 0.2 and not [n for n in btc.notes if n[0] == "warn"]
    assert sui.float_pct == 41.0 and sui.dilution > 2 and len([n for n in sui.notes if n[0] == "warn"]) == 3          # noch nicht im Umlauf + wenig im Umlauf + hohe FDV
    assert abs(sui.locked_pct - 143.9) < 0.1 and any("Noch nicht im Umlauf" in n[1] for n in sui.notes)
    rows = dict((a, b) for a, b, _ in describe(sui))
    assert rows["Marktkapitalisierung"].startswith("2,6 Mrd €") and "Rang 30" in rows["Marktkapitalisierung"]
    assert p.get("dup").name == "Big Dup"                                      # gleiche Kürzel: größerer Coin gewinnt
    assert any("Marktrang 400" in n[1] for n in p.get("fake").notes)           # kleiner Coin -> Hinweis
    assert p.get("nix") is None


def test_coininfo_failure_is_harmless_and_cached():
    bad = CoinInfoProvider(session=Sess(fail=True))
    bad.refresh()
    assert bad.get("btc") is None and bad.status == "keine Daten"
    s = Sess()
    p = CoinInfoProvider(session=s)
    p.refresh(); n = s.calls
    p.refresh()
    assert s.calls == n                                                        # zweiter Abruf kommt aus dem Zwischenspeicher


def test_earn_apr_parse_and_advisor_integration(tmp_path):
    from trading_bot.client import BinanceClient
    c = BinanceClient("k" * 64, "s" * 64, testnet=False)
    c._request = lambda *a, **k: {"rows": [{"asset": "XRP", "totalAmount": "30", "latestAnnualPercentageRate": "0.0123"},
                                           {"asset": "ADA", "totalAmount": "0", "latestAnnualPercentageRate": "0.05"}, {"asset": "BAD"}]}
    assert c.earn_flexible() == {"XRP": 1.23}                                  # 1,23 % p. a.; leere/fehlerhafte Zeilen ignoriert
