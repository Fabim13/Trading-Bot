"""Broker-Abstraktion: PaperBroker (Simulation) und BinanceBroker (echte/Testnet-Orders)."""
from .client import BinanceClient


class PaperBroker:
    def __init__(self, client: BinanceClient, start_usdt: float, fee_pct: float = 0.1):
        self.client, self.usdt, self.fee = client, start_usdt, fee_pct / 100

    def free_usdt(self) -> float:
        return self.usdt

    def buy(self, symbol: str, usdt: float, price: float):
        qty = self.client.round_qty(symbol, usdt * (1 - self.fee) / price)
        self.usdt -= usdt
        return qty, price

    def sell(self, symbol: str, qty: float, price: float):
        self.usdt += qty * price * (1 - self.fee)
        return qty, price


class BinanceBroker:
    def __init__(self, client: BinanceClient):
        self.client = client

    def free_usdt(self) -> float:
        return self.client.balance("USDT")

    def buy(self, symbol: str, usdt: float, price: float):
        o = self.client.market_buy_quote(symbol, usdt)
        qty = float(o["executedQty"])
        avg = float(o["cummulativeQuoteQty"]) / qty if qty else price
        base = symbol[:-4] if symbol.endswith("USDT") else symbol
        fee_base = sum(float(f["commission"]) for f in o.get("fills", []) if f["commissionAsset"] == base)
        return self.client.round_qty(symbol, qty - fee_base), avg

    def sell(self, symbol: str, qty: float, price: float):
        qty = self.client.round_qty(symbol, qty)
        o = self.client.market_sell(symbol, qty)
        eq = float(o["executedQty"])
        avg = float(o["cummulativeQuoteQty"]) / eq if eq else price
        return eq, avg
