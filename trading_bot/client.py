"""Minimaler Binance-Spot-REST-Client (öffentliche Marktdaten + signierte Orders)."""
import hashlib
import os
import hmac
import time
from decimal import Decimal, ROUND_DOWN
from urllib.parse import urlencode

import pandas as pd
import requests

LIVE_URL = "https://api.binance.com"
TESTNET_URL = "https://testnet.binance.vision"


class BinanceError(Exception):
    pass


def _clean(err) -> str:
    """Fehlertext ohne Adresse/Query (dort stehen Zeitstempel und Signatur) – kürzer und sicherer fürs Protokoll."""
    import re
    txt = re.sub(r"https?://\S+", "<Adresse>", str(err))
    txt = re.sub(r"\?[^\s)\']+", "?…", txt)                      # komplette Query (Zeitstempel, Signatur) entfernen
    return txt[:200]


class BinanceClient:
    def __init__(self, api_key: str = "", api_secret: str = "", testnet: bool = True, timeout: int = 15):
        self.api_key = api_key
        self.api_secret = api_secret
        self.trade_url = TESTNET_URL if testnet else LIVE_URL
        # Marktdaten immer vom echten Markt. BINANCE_DATA_URL erlaubt eine andere Adresse (z. B. https://data-api.binance.vision,
        # der öffentliche Marktdaten-Spiegel – nützlich, wenn api.binance.com am Standort gesperrt ist (HTTP 451)).
        self.data_url = (os.environ.get("BINANCE_DATA_URL") or LIVE_URL).rstrip("/")
        self.timeout = timeout
        self.session = requests.Session()
        if api_key:
            self.session.headers["X-MBX-APIKEY"] = api_key
        self._filters: dict = {}
        self._offset: int | None = None       # Serverzeit − lokale Zeit (ms), wird beim ersten signierten Aufruf gemessen

    # ---- Zeit-Abgleich: Eine falsch gehende PC-Uhr darf signierte Anfragen nicht scheitern lassen (Fehler -1021) ----
    def _sync_time(self) -> int:
        """Misst die Abweichung zwischen Binance-Serverzeit und lokaler Uhr (ms) und merkt sie sich."""
        try:
            t0 = time.time() * 1000
            srv = self.session.get(self.data_url + "/api/v3/time", timeout=self.timeout).json()["serverTime"]
            t1 = time.time() * 1000
            self._offset = int(srv - (t0 + t1) / 2)
        except Exception:
            self._offset = getattr(self, "_offset", 0) or 0
        return self._offset

    def _signed_params(self, params: dict) -> dict:
        if getattr(self, "_offset", None) is None:
            self._sync_time()
        p = dict(params)
        p["timestamp"] = int(time.time() * 1000) + self._offset - 250      # kleine Sicherheitsreserve: lieber etwas zu früh als zu spät
        p["recvWindow"] = 10000
        query = urlencode(p)
        p["signature"] = hmac.new(self.api_secret.encode(), query.encode(), hashlib.sha256).hexdigest()
        return p

    # ---- Low-level ----
    def _request(self, method: str, base: str, path: str, params: dict | None = None, signed: bool = False):
        base_params = dict(params or {})
        if signed and (not self.api_key or not self.api_secret):
            raise BinanceError("API-Key/Secret fehlen")
        resynced = False
        # Retry mit Backoff nur für idempotente GETs (nie Orders doppelt senden!)
        attempts = 4 if method == "GET" else 1
        i = 0
        while i < attempts:
            p = self._signed_params(base_params) if signed else base_params
            try:
                r = self.session.request(method, base + path, params=p, timeout=self.timeout)
            except requests.RequestException as e:
                if i == attempts - 1:
                    raise BinanceError(f"Netzwerkfehler: {_clean(e)}")
                time.sleep(2 ** i)
                i += 1
                continue
            if signed and r.status_code == 400 and '"code":-1021' in r.text.replace(" ", "") and not resynced:
                self._sync_time()                      # Uhr weicht ab -> Offset neu messen und GENAU EINMAL wiederholen
                resynced = True                        # (-1021 = Anfrage wurde abgelehnt, nichts ausgeführt -> Wiederholen ist sicher)
                continue
            if r.status_code in (418, 429, 500, 502, 503) and i < attempts - 1:
                time.sleep(int(r.headers.get("Retry-After", 2 ** (i + 1))))
                i += 1
                continue
            if r.status_code != 200:
                raise BinanceError(f"{r.status_code} {r.text}")
            return r.json()

    # ---- Marktdaten ----
    def klines(self, symbol: str, interval: str, limit: int = 200) -> pd.DataFrame:
        raw = self._request("GET", self.data_url, "/api/v3/klines",
                            {"symbol": symbol, "interval": interval, "limit": limit})
        return self._to_df(raw)

    @staticmethod
    def _to_df(raw) -> pd.DataFrame:
        df = pd.DataFrame(raw, columns=["open_time", "open", "high", "low", "close", "volume",
                                        "close_time", "quote_volume", "trades", "tb_base", "tb_quote", "ignore"])
        for c in ("open", "high", "low", "close", "volume", "quote_volume", "tb_base", "tb_quote"):
            df[c] = df[c].astype(float)
        return df

    def history(self, symbol: str, interval: str, total: int = 3000) -> pd.DataFrame:
        """Lädt mehr als 1000 Kerzen per Paging (für Backtests)."""
        frames, end = [], None
        while sum(len(f) for f in frames) < total:
            params = {"symbol": symbol, "interval": interval, "limit": 1000}
            if end:
                params["endTime"] = end
            raw = self._request("GET", self.data_url, "/api/v3/klines", params)
            if not raw:
                break
            frames.append(self._to_df(raw))
            end = raw[0][0] - 1
        return pd.concat(frames[::-1]).drop_duplicates("open_time").tail(total).reset_index(drop=True)

    def depth(self, symbol: str, limit: int = 100) -> dict:
        return self._request("GET", self.data_url, "/api/v3/depth", {"symbol": symbol, "limit": limit})

    def clock_drift_ms(self) -> int:
        """Abweichung lokale Uhr vs. Binance-Server (signierte Requests brauchen < recvWindow)."""
        t0 = int(time.time() * 1000)
        srv = self._request("GET", self.data_url, "/api/v3/time")["serverTime"]
        return abs(srv - t0)

    def ticker_24h(self, symbol: str) -> dict:
        t = self._request("GET", self.data_url, "/api/v3/ticker/24hr", {"symbol": symbol})
        return {
            "price": float(t["lastPrice"]),
            "change_pct": float(t["priceChangePercent"]),
            "quote_volume": float(t["quoteVolume"]),
            "high": float(t["highPrice"]),
            "low": float(t["lowPrice"]),
        }

    def all_tickers_24h(self) -> list:
        """Alle Handelspaare in EINEM Aufruf (für die automatische Coin-Auswahl)."""
        out = []
        for t in self._request("GET", self.data_url, "/api/v3/ticker/24hr"):
            try:
                out.append({"symbol": t["symbol"], "price": float(t["lastPrice"]), "change_pct": float(t["priceChangePercent"]),
                            "quote_volume": float(t["quoteVolume"]), "high": float(t["highPrice"]), "low": float(t["lowPrice"])})
            except (KeyError, ValueError):
                continue
        return out

    def price(self, symbol: str) -> float:
        return float(self._request("GET", self.data_url, "/api/v3/ticker/price", {"symbol": symbol})["price"])

    def filters(self, symbol: str) -> dict:
        if symbol not in self._filters:
            info = self._request("GET", self.data_url, "/api/v3/exchangeInfo", {"symbol": symbol})
            self._filters[symbol] = {f["filterType"]: f for f in info["symbols"][0]["filters"]}
        return self._filters[symbol]

    def round_qty(self, symbol: str, qty: float) -> float:
        step = Decimal(self.filters(symbol)["LOT_SIZE"]["stepSize"])
        return float((Decimal(str(qty)) // step) * step) if step > 0 else qty

    def round_price(self, symbol: str, price: float) -> float:
        tick = Decimal(self.filters(symbol)["PRICE_FILTER"]["tickSize"])
        return float((Decimal(str(price)) // tick) * tick) if tick > 0 else price

    def min_notional(self, symbol: str) -> float:
        f = self.filters(symbol)
        for key in ("NOTIONAL", "MIN_NOTIONAL"):
            if key in f:
                return float(f[key].get("minNotional", 0))
        return 0.0

    # ---- Konto / Orders (signiert) ----
    def balance(self, asset: str) -> float:
        acc = self._request("GET", self.trade_url, "/api/v3/account", signed=True)
        for b in acc["balances"]:
            if b["asset"] == asset:
                return float(b["free"])
        return 0.0

    def market_sell(self, symbol: str, qty: float) -> dict:
        return self._request("POST", self.trade_url, "/api/v3/order", {
            "symbol": symbol, "side": "SELL", "type": "MARKET",
            "quantity": f"{Decimal(str(qty)).quantize(Decimal('0.00000001'), ROUND_DOWN):f}"}, signed=True)

    # ---- OCO: Stop-Loss + Take-Profit liegen bei Binance und wirken auch bei ausgeschaltetem PC ----
    def place_oco_sell(self, symbol: str, qty: float, tp: float, stop: float) -> dict:
        tp, stop = self.round_price(symbol, tp), self.round_price(symbol, stop)
        limit = self.round_price(symbol, stop * 0.998)  # Limit knapp unter Stop, damit er ausgeführt wird
        return self._request("POST", self.trade_url, "/api/v3/orderList/oco", {
            "symbol": symbol, "side": "SELL", "quantity": f"{qty:.8f}".rstrip("0").rstrip("."),
            "aboveType": "LIMIT_MAKER", "abovePrice": f"{tp:.8f}".rstrip("0").rstrip("."),
            "belowType": "STOP_LOSS_LIMIT", "belowStopPrice": f"{stop:.8f}".rstrip("0").rstrip("."),
            "belowPrice": f"{limit:.8f}".rstrip("0").rstrip("."), "belowTimeInForce": "GTC",
        }, signed=True)

    @staticmethod
    def _num(x: float) -> str:
        return f"{x:.8f}".rstrip("0").rstrip(".")

    def test_protection(self, symbol: str, qty: float, tp: float, stop: float) -> None:
        """Prüft über Binances Test-Schnittstelle (/order/test – führt NICHTS aus), ob die beiden Teile des Schutzauftrags
        (Gewinnziel = LIMIT_MAKER, Verlustgrenze = STOP_LOSS_LIMIT) angenommen würden. Wirft BinanceError, wenn Binance ablehnen würde."""
        tp, stop = self.round_price(symbol, tp), self.round_price(symbol, stop)
        limit = self.round_price(symbol, stop * 0.998)
        q = self._num(qty)
        self._request("POST", self.trade_url, "/api/v3/order/test", {"symbol": symbol, "side": "SELL", "type": "LIMIT_MAKER", "quantity": q, "price": self._num(tp)}, signed=True)
        self._request("POST", self.trade_url, "/api/v3/order/test", {"symbol": symbol, "side": "SELL", "type": "STOP_LOSS_LIMIT", "quantity": q, "price": self._num(limit),
                                                                       "stopPrice": self._num(stop), "timeInForce": "GTC"}, signed=True)

    def cancel_oco(self, symbol: str, order_list_id: int) -> dict:
        return self._request("DELETE", self.trade_url, "/api/v3/orderList",
                             {"symbol": symbol, "orderListId": order_list_id}, signed=True)

    def oco_result(self, symbol: str, order_list_id: int):
        """None = läuft noch; sonst {'filled': bool, 'qty', 'price', 'kind'} (kind: Take-Profit/Stop-Loss)."""
        ol = self._request("GET", self.trade_url, "/api/v3/orderList", {"orderListId": order_list_id}, signed=True)
        if ol["listOrderStatus"] == "EXECUTING":
            return None
        for o in ol["orders"]:
            od = self._request("GET", self.trade_url, "/api/v3/order",
                               {"symbol": symbol, "orderId": o["orderId"]}, signed=True)
            if od["status"] in ("FILLED", "PARTIALLY_FILLED") and float(od["executedQty"]) > 0:
                q = float(od["executedQty"])
                return {"filled": True, "qty": q, "price": float(od["cummulativeQuoteQty"]) / q,
                        "kind": "Take-Profit" if od["type"] == "LIMIT_MAKER" else "Stop-Loss"}
        return {"filled": False}

    def free_asset(self, asset: str) -> float:
        return self.balance(asset)

    def withdrawals_enabled(self) -> bool | None:
        """True, wenn der Key Auszahlungen erlaubt (gefährlich). None = nicht prüfbar (z. B. Testnet)."""
        try:
            r = self._request("GET", self.trade_url, "/sapi/v1/account/apiRestrictions", signed=True)
            return bool(r.get("enableWithdrawals"))
        except BinanceError:
            return None

    # ---- Nur Lesen (Berater-Modus): Bestände und Trade-Historie ----
    def balances(self) -> dict:
        """{asset: free+locked} für alle Assets mit Bestand (locked = z. B. in offenen Orders)."""
        acc = self._request("GET", self.trade_url, "/api/v3/account", signed=True)
        out = {}
        for b in acc["balances"]:
            tot = float(b["free"]) + float(b["locked"])
            if tot > 0:
                out[b["asset"]] = tot
        return out

    def funding_balances(self) -> dict:
        """Bestände im Funding-Wallet (POST /sapi/v1/asset/get-funding-asset, signiert)."""
        rows = self._request("POST", self.trade_url, "/sapi/v1/asset/get-funding-asset", {}, signed=True)
        out = {}
        for r in rows:
            tot = float(r.get("free", 0)) + float(r.get("locked", 0)) + float(r.get("freeze", 0))
            if tot > 0:
                out[r["asset"]] = tot
        return out

    def all_prices(self) -> dict:
        return {x["symbol"]: float(x["price"]) for x in self._request("GET", self.data_url, "/api/v3/ticker/price")}

    def fiat_buys(self, begin_ms: int, end_ms: int) -> list:
        """Käufe mit Karte/Apple Pay ('Krypto kaufen'), nicht in myTrades enthalten. Fenster max. 90 Tage. Braucht nur Lese-Recht."""
        out, page = [], 1
        while page <= 5:
            r = self._request("GET", self.trade_url, "/sapi/v1/fiat/payments",
                              {"transactionType": 0, "beginTime": begin_ms, "endTime": end_ms, "page": page, "rows": 500}, signed=True)
            rows = (r or {}).get("data") or []
            out += rows
            if len(rows) < 500:
                break
            page += 1
        return out

    def convert_trades(self, start_ms: int, end_ms: int) -> list:
        """Convert-Verlauf (nicht in myTrades enthalten). Fenster max. 30 Tage."""
        r = self._request("GET", self.trade_url, "/sapi/v1/convert/tradeFlow",
                          {"startTime": start_ms, "endTime": end_ms, "limit": 1000}, signed=True)
        return (r or {}).get("list") or []

    def earn_flexible(self) -> dict:
        """Simple-Earn-Guthaben (flexibel) mit Jahreszins: {Coin: Zins in % p. a.}. Nur Lesen."""
        r = self._request("GET", self.trade_url, "/sapi/v1/simple-earn/flexible/position", {"size": 100}, signed=True)
        out = {}
        for x in (r or {}).get("rows") or []:
            try:
                if float(x.get("totalAmount", 0)) > 0:
                    out[x["asset"]] = float(x.get("latestAnnualPercentageRate", 0)) * 100      # Binance liefert den Fallwert (0,05 = 5 %)
            except (TypeError, ValueError, KeyError):
                continue
        return out

    def my_trades(self, symbol: str, limit: int = 1000) -> list:
        return self._request("GET", self.trade_url, "/api/v3/myTrades",
                             {"symbol": symbol, "limit": limit}, signed=True)
