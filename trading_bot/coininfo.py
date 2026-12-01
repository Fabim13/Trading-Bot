"""Coin-Steckbrief aus CoinGecko (kostenlos, ohne Schlüssel): Marktkapitalisierung, Umlauf-/Maximalmenge, Verwässerung, Höchststand.
Nur BESCHREIBEND – keine Kursprognose. Zuordnung über das Kürzel (bei gleichen Kürzeln gilt der Coin mit der höchsten Marktkapitalisierung).
Fällt die Quelle aus, fehlt der Steckbrief; alles andere läuft weiter."""
import logging
import time
from dataclasses import dataclass, field

import requests

log = logging.getLogger("coininfo")
URL = "https://api.coingecko.com/api/v3/coins/markets"


@dataclass
class CoinInfo:
    name: str
    rank: int | None
    market_cap_eur: float | None
    circulating: float | None
    total_supply: float | None
    max_supply: float | None
    fdv_eur: float | None
    ath_change_pct: float | None
    ath_date: str = ""
    notes: list = field(default_factory=list)         # [(Stufe 'warn'|'info', Text)]
    growth: tuple | None = None                       # (beobachtetes Umlauf-Wachstum in %, Zeitraum in Tagen) aus eigener Aufzeichnung

    @property
    def float_pct(self) -> float | None:
        """Anteil der Menge im Umlauf an Maximal- (sonst Gesamt-)Menge in %."""
        base = self.max_supply or self.total_supply
        return self.circulating / base * 100 if (self.circulating and base) else None

    @property
    def locked_pct(self) -> float | None:
        """Noch nicht im Umlauf befindliche Menge in % der heutigen Umlaufmenge (Obergrenze der möglichen Freischaltungen; Zeitplan unbekannt)."""
        base = self.max_supply or self.total_supply
        return (base - self.circulating) / self.circulating * 100 if (self.circulating and base and base > self.circulating) else None

    @property
    def dilution(self) -> float | None:
        """Vollverwässerte Bewertung geteilt durch Marktkapitalisierung (1 = alles schon im Umlauf)."""
        return self.fdv_eur / self.market_cap_eur if (self.fdv_eur and self.market_cap_eur) else None


def _notes(i: CoinInfo) -> list:
    out = []
    fp, dl = i.float_pct, i.dilution
    if fp is not None and fp < 50:
        out.append(("warn", f"Erst {fp:.0f} % der {'Maximalmenge' if i.max_supply else 'Gesamtmenge'} sind im Umlauf – es können noch viele Coins hinzukommen (Verwässerung)."))
    elif fp is not None and fp >= 90:
        out.append(("info", f"{fp:.0f} % der {'Maximalmenge' if i.max_supply else 'Gesamtmenge'} sind im Umlauf – wenig neue Coins zu erwarten."))
    lp = i.locked_pct
    if lp is not None and lp >= 20:
        out.append(("warn", f"Noch nicht im Umlauf: ca. {lp:.0f} % der heutigen Umlaufmenge. Wann sie freigegeben werden, ist hier unbekannt (Termine selbst prüfen und unter Einstellungen → Token-Freischaltungen eintragen)."))
    if i.growth and i.growth[1] >= 14:
        pct, span = i.growth
        per30 = pct / span * 30
        if per30 >= 3:
            out.append(("warn", f"Die Umlaufmenge ist in {span:.0f} Tagen um {pct:.1f} % gewachsen (≈ {per30:.1f} % pro 30 Tage) – laufende Freigaben/Ausgabe (selbst beobachtet)."))
        else:
            out.append(("info", f"Umlaufmenge in {span:.0f} Tagen: {pct:+.1f} % (selbst beobachtet)."))
    if dl is not None and dl > 2:
        out.append(("warn", f"Vollverwässerte Bewertung = {dl:.1f}× Marktkapitalisierung – ein großer Teil der Coins ist noch nicht im Umlauf."))
    if i.max_supply is None and i.total_supply:
        out.append(("info", "Keine feste Maximalmenge – das Angebot kann weiter wachsen."))
    if i.rank and i.rank > 200:
        out.append(("warn", f"Marktrang {i.rank}: kleiner Coin – tendenziell größere Schwankungen und geringere Liquidität."))
    return out


def refresh_notes(i: CoinInfo) -> None:
    i.notes = _notes(i)


class CoinInfoProvider:
    def __init__(self, ttl: int = 6 * 3600, timeout: int = 12, pages: int = 2, session=None):
        self.ttl, self.timeout, self.pages = ttl, timeout, pages
        self.s = session or requests
        self._t = 0.0
        self.by_symbol: dict = {}
        self.status = ""

    def refresh(self, force: bool = False) -> None:
        if not force and self._t and time.time() - self._t < self.ttl:
            return
        data = {}
        ok = 0
        for page in range(1, self.pages + 1):
            try:
                r = self.s.get(URL, params={"vs_currency": "eur", "order": "market_cap_desc", "per_page": 250, "page": page}, timeout=self.timeout,
                               headers={"User-Agent": "Mozilla/5.0 (compatible; KryptoAssistent)"})
                r.raise_for_status()
                rows = r.json()
                ok += 1
            except Exception as e:
                log.info("CoinGecko nicht erreichbar: %s", str(e)[:80])
                break
            for x in rows:
                sym = str(x.get("symbol", "")).upper()
                rank = x.get("market_cap_rank") or 10**6
                if sym and (sym not in data or rank < (data[sym].rank or 10**6)):
                    i = CoinInfo(x.get("name", sym), x.get("market_cap_rank"), x.get("market_cap"), x.get("circulating_supply"), x.get("total_supply"),
                                 x.get("max_supply"), x.get("fully_diluted_valuation"), x.get("ath_change_percentage"), str(x.get("ath_date") or "")[:10])
                    i.notes = _notes(i)
                    data[sym] = i
        if data:
            self.by_symbol, self._t = data, time.time()
        elif not self.by_symbol:
            self._t = time.time() - self.ttl + 600                  # bei Fehler in 10 Minuten erneut versuchen
        self.status = f"{len(self.by_symbol)} Coins" if self.by_symbol else "keine Daten"

    def get(self, base: str):
        return self.by_symbol.get(base.upper())


def _de(x: float, nd: int = 1) -> str:
    return f"{x:,.{nd}f}".replace(",", "§").replace(".", ",").replace("§", ".")          # deutsches Zahlenformat


def describe(i: CoinInfo) -> list:
    """[(Beschriftung, Wert, Stufe)] für die Anzeige."""
    rows = []
    if i.market_cap_eur:
        v = i.market_cap_eur
        rows.append(("Marktkapitalisierung", (f"{_de(v / 1e9)} Mrd €" if v >= 1e9 else f"{_de(v / 1e6, 0)} Mio €") + (f"  ·  Rang {i.rank}" if i.rank else ""), "info"))
    if i.locked_pct is not None:
        rows.append(("Noch nicht im Umlauf", f"ca. {_de(i.locked_pct, 0)} % der heutigen Umlaufmenge", "warn" if i.locked_pct >= 20 else "info"))
    if i.float_pct is not None:
        rows.append(("Anteil im Umlauf", f"{i.float_pct:.0f} % der {'Maximalmenge' if i.max_supply else 'Gesamtmenge'}", "warn" if i.float_pct < 50 else "info"))
    if i.dilution is not None:
        rows.append(("Verwässerung (FDV ÷ Marktkap.)", _de(i.dilution, 2) + "×", "warn" if i.dilution > 2 else "info"))
    if i.ath_change_pct is not None:
        rows.append(("Abstand zum Allzeithoch", f"{i.ath_change_pct:+.0f} %" + (f"  (Hoch am {i.ath_date})" if i.ath_date else ""), "info"))
    return rows
