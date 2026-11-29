"""Zusatzdaten für bessere Signale (alle kostenlos/öffentlich, alle optional: fällt eine Quelle aus, wird sie übersprungen)."""
import logging
import time
from dataclasses import dataclass

import requests

from . import indicators as ind

log = logging.getLogger("market")


@dataclass
class Context:
    fear_greed: int | None = None     # 0 = extreme Angst … 100 = extreme Gier (alternative.me)
    funding: float | None = None      # Funding-Rate der Perpetual-Futures (Binance), z. B. 0.0001 = 0,01 %
    ob_ratio: float | None = None     # Orderbuch: Kaufvolumen / Verkaufsvolumen innerhalb ±1 % vom Kurs
    btc_up: bool | None = None        # Bitcoin im Aufwärtstrend (4h)? None für BTC selbst/unbekannt
    htf_up: bool | None = None        # Übergeordneter Trend (4h) dieses Coins aufwärts?


HTF = {"1m": "15m", "5m": "1h", "15m": "1h", "30m": "4h", "1h": "4h", "2h": "1d", "4h": "1d", "1d": "1w"}


class ContextProvider:
    def __init__(self, client, interval: str = "1h", ttl: int = 900, timeout: int = 8):
        self.client, self.interval, self.ttl, self.timeout = client, interval, ttl, timeout
        self._cache: dict = {}

    def _cached(self, key, fn):
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < self.ttl:
            return hit[1]
        try:
            val = fn()
        except Exception as e:
            log.info("Zusatzdaten %s nicht verfügbar: %s", key, str(e)[:80])
            val = None
        self._cache[key] = (time.time(), val)
        return val

    def fear_greed(self):
        def f():
            r = requests.get("https://api.alternative.me/fng/?limit=1", timeout=self.timeout)
            r.raise_for_status()
            return int(r.json()["data"][0]["value"])
        return self._cached("fng", f)

    def funding(self, symbol: str):
        def f():
            r = requests.get("https://fapi.binance.com/fapi/v1/premiumIndex", params={"symbol": symbol}, timeout=self.timeout)
            r.raise_for_status()
            return float(r.json()["lastFundingRate"])
        return self._cached(("fund", symbol), f)

    def orderbook_ratio(self, symbol: str):
        def f():
            d = self.client.depth(symbol, 100)
            bids = [(float(p), float(q)) for p, q in d["bids"]]
            asks = [(float(p), float(q)) for p, q in d["asks"]]
            mid = (bids[0][0] + asks[0][0]) / 2
            b = sum(p * q for p, q in bids if p >= mid * 0.99)
            a = sum(p * q for p, q in asks if p <= mid * 1.01)
            return b / a if a else None
        return self._cached(("ob", symbol), f)

    def _trend_up(self, symbol: str):
        def f():
            df = self.client.klines(symbol, HTF.get(self.interval, "4h"), 220)
            c = df["close"]
            return bool(c.iloc[-1] > ind.ema(c, 50).iloc[-1])
        return self._cached(("htf", symbol), f)

    def get(self, symbol: str) -> Context:
        return Context(
            fear_greed=self.fear_greed(),
            funding=self.funding(symbol),
            ob_ratio=self.orderbook_ratio(symbol),
            btc_up=None if symbol == "BTCUSDT" else self._trend_up("BTCUSDT"),
            htf_up=self._trend_up(symbol),
        )
