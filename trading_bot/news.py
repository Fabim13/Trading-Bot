"""Nachrichten als WARNSCHICHT (keine Kurs-Prognose).

Quellen (öffentlich, ohne Schlüssel, alle optional – fällt eine aus, wird sie übersprungen):
  * Binance-Ankündigungen: Delistings, Monitoring-Tag  (amtlich -> Stufe „danger“, blockiert Kaufvorschläge)
  * Krypto-News per RSS (Cointelegraph, CoinDesk)       (Schlagwort-Erkennung -> höchstens „warn“, nur Hinweis)

Eine Schlagwort-Erkennung ist ungenau und an echten Daten nicht auf Vorhersagekraft prüfbar. Darum fließt sie NIE in den
Score ein: harte Ereignisse (Delisting, Hack, Klage, Insolvenz) werden nur angezeigt; nur amtliche Binance-Delistings
verhindern einen Kaufvorschlag.
"""
import html
import logging
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

import requests

log = logging.getLogger("news")

UA = {"User-Agent": "Mozilla/5.0 (compatible; KryptoAssistent)"}
BN_LIST = "https://www.binance.com/bapi/composite/v1/public/cms/article/list/query"
BN_DETAIL = "https://www.binance.com/bapi/composite/v1/public/cms/article/detail/query"
BN_ARTICLE = "https://www.binance.com/en/support/announcement/"
# Bei den größten Coins betrifft ein „Hack“ in Überschriften fast immer eine Börse/App, die den Namen nur enthält (z. B. „Mercado Bitcoin“) – dort kein Alarm
QUIET_KINDS = {"BTC": ("hack", "insolvency", "outage"), "ETH": ("hack", "insolvency", "outage")}
FEEDS = (("Cointelegraph", "https://cointelegraph.com/rss"), ("CoinDesk", "https://www.coindesk.com/arc/outboundfeeds/rss"))

NAMES = {                          # Klartext-Namen großer Coins (Ticker allein ist oft ein normales Wort)
    "BTC": ("bitcoin",), "ETH": ("ethereum", "ether"), "XRP": ("ripple",), "SOL": ("solana",), "BNB": ("bnb chain", "binance coin"),
    "ADA": ("cardano",), "DOGE": ("dogecoin",), "DOT": ("polkadot",), "LINK": ("chainlink",), "LTC": ("litecoin",),
    "AVAX": ("avalanche",), "POL": ("polygon",), "MATIC": ("polygon",), "TRX": ("tron",), "XLM": ("stellar",),
    "ATOM": ("cosmos",), "NEAR": ("near protocol",), "UNI": ("uniswap",), "SHIB": ("shiba inu",), "TON": ("toncoin",),
    "BCH": ("bitcoin cash",), "ETC": ("ethereum classic",), "ALGO": ("algorand",), "HBAR": ("hedera",), "SUI": ("sui network",),
    "APT": ("aptos",), "ARB": ("arbitrum",), "OP": ("optimism",), "FIL": ("filecoin",), "ICP": ("internet computer",),
}

# (Muster, Art, Text) – Reihenfolge = Priorität
KEYWORDS = (
    (r"\b(hack(ed|ers?)?|exploit(ed|s)?|drained|stolen|breach(ed)?|rug ?pull)\b", "hack", "Hack / Sicherheitsvorfall"),
    (r"\b(bankrupt\w*|insolven\w*|chapter 11|halts? withdrawals?|suspends? withdrawals?|withdrawals? (halted|paused|suspended))\b", "insolvency", "Insolvenz / Auszahlungsstopp"),
    (r"\bdelist\w*\b", "delist", "Delisting"),
    (r"\b(sues?|sued|lawsuit|charges?|charged|subpoena\w*|investigat\w+|probe|indict\w*|fraud|scam)\b", "legal", "Klage / Ermittlung"),
    (r"\b(outage|network halt\w*|chain halt\w*|paused|depeg\w*)\b", "outage", "Ausfall / Pause"),
)


@dataclass
class NewsItem:
    level: str                  # danger | warn | info
    kind: str                   # delist | monitoring | hack | insolvency | legal | outage | headline
    title: str
    source: str
    url: str = ""
    ts: int = 0                 # ms
    pairs: list = field(default_factory=list)   # (BASE, QUOTE) bei Handelspaar-Entfernungen
    text: str = ""              # Anzeigetext (deutsch, kurz)
    coins: list = field(default_factory=list)   # direkt genannte Coins (z. B. Monitoring-Tag)


def _flatten(node) -> str:
    if isinstance(node, dict):
        if node.get("node") == "text":
            return node.get("text", "")
        return " ".join(_flatten(c) for c in node.get("child", []) or [])
    return ""


def _mentions(text: str, base: str) -> bool:
    b = base.upper()
    if re.search(rf"(?<![A-Za-z0-9]){re.escape(b)}(?![A-Za-z0-9])", text) and len(b) >= 3:       # Ticker nur GROSS und ab 3 Zeichen
        return True
    low = text.lower()
    return any(re.search(rf"\b{re.escape(n)}\b", low) for n in NAMES.get(b, ()))


def classify_headline(title: str):
    """(kind, Text) für harte Ereignisse in einer Nachrichten-Überschrift, sonst None."""
    low = title.lower()
    for pat, kind, text in KEYWORDS:
        if re.search(pat, low):
            return kind, text
    return None


class NewsProvider:
    def __init__(self, ttl: int = 1800, timeout: int = 10, notice_days: int = 45, news_hours: int = 72, session=None):
        self.ttl, self.timeout, self.notice_days, self.news_hours = ttl, timeout, notice_days, news_hours
        self.s = session or requests
        self._t = 0.0
        self.items: list[NewsItem] = []
        self.headlines: list[NewsItem] = []
        self.status = ""

    # ---- Abruf ----
    def refresh(self, force: bool = False) -> list:
        if not force and self._t and time.time() - self._t < self.ttl:
            return self.items
        items, heads, ok = [], [], 0
        for fn in (self._binance_notices, self._feeds):
            try:
                a, b, n_ok, _n = fn()
                items += a
                heads += b
                ok += n_ok
            except Exception as e:
                log.info("News-Quelle nicht verfügbar: %s", str(e)[:80])
        self.items, self.headlines, self._t = items, heads, time.time()
        self.status = f"{ok} Quellen erreichbar" if ok else "keine Nachrichtenquelle erreichbar"
        return self.items

    def _get(self, url, params=None):
        r = self.s.get(url, params=params, headers=UA, timeout=self.timeout)
        r.raise_for_status()
        return r

    def _binance_notices(self):
        items, ok, removed = [], 0, {}
        now = time.time() * 1000
        for cat, kind in ((161, "delist"), (49, "monitoring")):
            try:
                j = self._get(BN_LIST, {"type": 1, "catalogId": cat, "pageNo": 1, "pageSize": 20}).json()
                arts = j["data"]["catalogs"][0]["articles"]
                ok += 1
            except Exception:
                continue
            for a in arts:
                ts = int(a.get("releaseDate") or 0)
                title = a.get("title", "")
                if now - ts > self.notice_days * 86400_000:
                    continue
                low = title.lower()
                url = BN_ARTICLE + str(a.get("code", ""))
                if cat == 49:
                    if "monitoring tag" not in low:
                        continue
                    rm = re.split(r"\bRemov\w*\b", title, maxsplit=1)
                    for t in (re.findall(r"\b[A-Z0-9]{2,10}\b", rm[1]) if len(rm) > 1 else []):
                        removed[t] = max(removed.get(t, 0), ts)
                    tagged = re.split(r"\bRemov\w*\b", title, maxsplit=1)[0]                # nach „Remove“ stehen Coins, die den Tag LOSWERDEN
                    coins = re.findall(r"\b[A-Z0-9]{2,10}\b", tagged.split("Include")[-1] if "Include" in tagged else tagged.split(" for ")[-1])
                    items.append(NewsItem("danger", "monitoring", title, "Binance", url, ts, coins=coins, text="Binance stuft den Coin als Hochrisiko ein (Monitoring-Tag)"))
                    continue
                if "alpha" in low:
                    continue                                                    # Alpha-Liste: für Spot-Käufer unerheblich
                if any(w in low for w in ("futures", "margin", "loan", "convert", "uah", "fiat")):
                    continue                                                    # betrifft keine Spot-Käufe
                if "removal of spot trading pairs" in low:
                    items.append(NewsItem("danger", "delist", title, "Binance", url, ts, pairs=self._pairs(a.get("code", "")),
                                          text="Binance entfernt Handelspaare"))
                    continue
                items.append(NewsItem("danger", "delist", title, "Binance", url, ts, text="Binance nimmt den Coin aus dem Handel (Delisting)"))
        for n in items:                                                         # später aus dem Tag entfernte Coins nicht mehr warnen
            if n.kind == "monitoring":
                n.coins = [c for c in n.coins if removed.get(c, 0) <= n.ts]
        return [n for n in items if n.kind != "monitoring" or n.coins], [], ok, 2

    def _pairs(self, code: str) -> list:
        try:
            d = self._get(BN_DETAIL, {"articleCode": code}).json()["data"]
            import json
            body = _flatten(json.loads(d["body"]))
        except Exception:
            return []
        return [(m.group(1), m.group(2)) for m in re.finditer(r"\b([A-Z0-9]{2,12})/([A-Z0-9]{2,6})\b", body)]

    def _feeds(self):
        items, heads, ok = [], [], 0
        now = time.time()
        for name, url in FEEDS:
            try:
                root = ET.fromstring(self._get(url).content)
                ok += 1
            except Exception:
                continue
            for it in root.findall(".//item"):
                title = html.unescape((it.findtext("title") or "").strip())
                try:
                    from email.utils import parsedate_to_datetime
                    ts = int(parsedate_to_datetime(it.findtext("pubDate")).timestamp() * 1000)
                except Exception:
                    ts = int(now * 1000)
                if now * 1000 - ts > self.news_hours * 3600_000:
                    continue
                link = (it.findtext("link") or "").strip()
                hit = classify_headline(title)
                n = NewsItem("warn" if hit else "info", hit[0] if hit else "headline", title, name, link, ts, text=hit[1] if hit else "")
                (items if hit else heads).append(n)
        return items, heads, ok, len(FEEDS)

    # ---- Abfrage je Coin ----
    def for_coin(self, base: str, include_info: bool = False, limit: int = 3) -> list:
        base = base.upper()
        out = []
        for n in self.items + (self.headlines if include_info else []):
            if n.pairs:
                hit = [q for b, q in n.pairs if b == base]
                if not hit:
                    continue
                usdt = "USDT" in hit
                n = NewsItem("danger" if (usdt and n.level == "danger") else "warn", n.kind, n.title, n.source, n.url, n.ts, n.pairs,
                             f"Binance entfernt {base}/{'USDT' if usdt else hit[0]}" + ("" if usdt else " (USDT-Handel bleibt)"))
            elif n.coins:
                if base not in n.coins:
                    continue
            elif not _mentions(n.title, base):
                continue
            if n.kind in QUIET_KINDS.get(base, ()) and n.source != "Binance":
                continue
            out.append(n)
        out.sort(key=lambda n: ({"danger": 0, "warn": 1, "info": 2}[n.level], -n.ts))
        return out[:limit]


def worst(items: list) -> str | None:
    for lv in ("danger", "warn", "info"):
        if any(n.level == lv for n in items):
            return lv
    return None
