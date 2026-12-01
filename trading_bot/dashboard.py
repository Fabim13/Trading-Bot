"""Erzeugt ein eigenständiges HTML-Dashboard (kein Internet nötig, nur Inline-CSS/SVG)."""
from .fmt import price as price_fmt, qty as qty_fmt
import csv
import json
import os
import time
from html import escape as e


def _spark(vals, w=132, h=38) -> str:
    if len(vals) < 2:
        return ""
    lo, hi = min(vals), max(vals)
    rng = (hi - lo) or 1.0
    pts = [(i * (w - 2) / (len(vals) - 1) + 1, h - 3 - (v - lo) / rng * (h - 6)) for i, v in enumerate(vals)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = f"1,{h} {line} {w - 1},{h}"
    cls = "up" if vals[-1] >= vals[0] else "down"
    return (f'<svg class="spark {cls}" viewBox="0 0 {w} {h}" width="{w}" height="{h}" aria-hidden="true">'
            f'<polygon points="{area}" class="fill"/><polyline points="{line}" class="line"/></svg>')


def _levels(stop, entry, price, tp) -> str:
    """Balken Stop ──●── Ziel mit Markierungen für Einstieg und aktuellen Kurs."""
    lo, hi = min(stop, price) * 0.998, max(tp, price) * 1.002
    pos = lambda v: max(0.0, min(100.0, (v - lo) / (hi - lo) * 100))
    return (f'<div class="levels"><div class="track"><div class="zone loss" style="width:{pos(entry):.1f}%"></div>'
            f'<div class="zone gain" style="left:{pos(entry):.1f}%;width:{100 - pos(entry):.1f}%"></div>'
            f'<i class="mk entry" style="left:{pos(entry):.1f}%" title="Einstieg"></i>'
            f'<i class="mk now" style="left:{pos(price):.1f}%" title="Aktuell"></i></div>'
            f'<div class="lv"><span class="neg">Stop {price_fmt(stop)}</span><span>Jetzt {price_fmt(price)}</span>'
            f'<span class="pos">Ziel {price_fmt(tp)}</span></div></div>')


def _score(n: int) -> str:
    cls = "pos" if n >= 3 else "neg" if n < 0 else "mid"
    return f'<span class="score {cls}" title="Signal-Score">{n:+d}</span>'


def _signed(v, suffix="", digits=2) -> str:
    cls = "pos" if v > 0 else "neg" if v < 0 else ""
    return f'<span class="{cls}">{v:+,.{digits}f}{suffix}</span>'


def _model_block(s, cfg) -> str:
    out = ""
    if s.sl_pct:
        out += f'<div class="row"><span>Stop / Ziel (ATR {s.atr_pct or 0:.2f}%)</span><span class="num"><span class="neg">−{s.sl_pct:.1f}%</span> / <span class="pos">+{s.tp_pct:.1f}%</span></span></div>'
    if s.prob is not None:
        m = s.model_metrics or {}
        cls = "pos" if (s.ev_pct or 0) > 0 else "neg"
        out += (f'<div class="row"><span>Chance „Ziel vor Stop“</span><b class="num">{s.prob * 100:.0f} %</b></div>'
                f'<div class="bar"><i style="width:{min(100, s.prob * 100):.0f}%"></i></div>'
                f'<div class="row"><span>Erwartungswert / Trade</span><b class="num {cls}">{(s.ev_pct or 0):+.2f} %</b></div>'
                f'<div class="note">Modell-Güte AUC {m.get("auc", "–")} (0,5 = Zufall) · {e(s.model_note)}</div>')
    if s.range_low:
        out += (f'<div class="row"><span>Statistische Spanne ({cfg.forecast_horizon} Kerzen, 1σ ≈ 68 %)</span>'
                f'<span class="num">{price_fmt(s.range_low)} – {price_fmt(s.range_high)}</span></div>')
    return out


def _factor_details(factors) -> str:
    if not factors:
        return ""
    rows = "".join(f'<div class="row"><span>{e(n)}</span><span class="num">{_score(p) if p else "±0"} <small class="sub">{e(t)}</small></span></div>'
                   for n, p, t in factors)
    total = sum(p for _, p, _ in factors)
    return f'<details class="why"><summary>Warum? {len(factors)} Faktoren, Summe {total:+d}</summary>{rows}</details>'


def _read_journal(path: str, n: int = 10):
    if not os.path.exists(path):
        return [], 0.0
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    realized = sum(float(r.get("pnl_usdt") or 0) for r in rows if r.get("side") == "SELL")
    return rows[-n:][::-1], realized


CSS = """
:root{--bg:#f4f5f7;--card:#fff;--ink:#14181f;--mute:#667085;--line:#e4e7ec;--pos:#0a8f5a;--neg:#d92d20;--warn:#b54708;
--acc:#2459e6;--posbg:#e7f6ef;--negbg:#fdeceb;--warnbg:#fff3e0;--accbg:#e8eefc;--shadow:0 1px 2px rgba(16,24,40,.06),0 1px 3px rgba(16,24,40,.08)}
@media(prefers-color-scheme:dark){:root{--bg:#0e1116;--card:#171b22;--ink:#e8ebf0;--mute:#8b95a5;--line:#262c36;--pos:#3ccf91;--neg:#ff6b60;
--warn:#f5a14a;--acc:#6b8cff;--posbg:#10281f;--negbg:#2f1614;--warnbg:#2c2112;--accbg:#18213a;--shadow:none}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:20px 16px 48px}
header{display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between;margin-bottom:18px}
h1{font-size:22px;margin:0;letter-spacing:-.01em}h2{font-size:13px;text-transform:uppercase;letter-spacing:.08em;color:var(--mute);margin:30px 0 12px}
.sub{color:var(--mute);font-size:13px}.badges{display:flex;gap:8px;flex-wrap:wrap;align-items:center}.btn{font-size:12px;font-weight:600;padding:5px 12px;border-radius:8px;background:var(--acc);color:#fff;text-decoration:none}.btn.quiet{background:var(--line);color:var(--mute)}
.badge{display:inline-flex;align-items:center;gap:6px;padding:3px 10px;border-radius:999px;font-size:12px;font-weight:600;background:var(--accbg);color:var(--acc)}
.badge.pos{background:var(--posbg);color:var(--pos)}.badge.neg{background:var(--negbg);color:var(--neg)}.badge.warn{background:var(--warnbg);color:var(--warn)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;box-shadow:var(--shadow)}
.kpi .lbl{font-size:12px;color:var(--mute)}.kpi .val{font-size:26px;font-weight:700;letter-spacing:-.02em;margin-top:2px;font-variant-numeric:tabular-nums}
.kpi .val.sm{font-size:21px;white-space:nowrap}.kpi .hint{font-size:12px;color:var(--mute)}.bar{height:6px;border-radius:99px;background:var(--line);margin-top:10px;overflow:hidden}.bar>i{display:block;height:100%;background:var(--acc);border-radius:99px}
.pos{color:var(--pos)}.neg{color:var(--neg)}.mid{color:var(--mute)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:14px}
.top{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}.sym{font-size:18px;font-weight:700}.coin{color:var(--mute);font-weight:500;font-size:13px;margin-left:4px}
.num{font-variant-numeric:tabular-nums}.row{display:flex;justify-content:space-between;gap:10px;padding:6px 0;border-top:1px solid var(--line);font-size:14px}.row span:first-child{color:var(--mute)}
.spark{display:block}.spark .line{fill:none;stroke-width:1.8;stroke-linejoin:round;stroke-linecap:round}.spark .fill{opacity:.12}
.spark.up .line{stroke:var(--pos)}.spark.up .fill{fill:var(--pos)}.spark.down .line{stroke:var(--neg)}.spark.down .fill{fill:var(--neg)}
.score{display:inline-block;min-width:32px;text-align:center;font-weight:700;padding:1px 8px;border-radius:8px;background:var(--line)}
.score.pos{background:var(--posbg)}.score.neg{background:var(--negbg)}
.levels{margin:12px 0 4px}.track{position:relative;height:8px;border-radius:99px;background:var(--line);overflow:hidden}
.zone{position:absolute;top:0;bottom:0}.zone.loss{left:0;background:var(--negbg);box-shadow:inset 0 0 0 1px var(--neg);opacity:.55}.zone.gain{background:var(--posbg);box-shadow:inset 0 0 0 1px var(--pos);opacity:.55}
.mk{position:absolute;top:-2px;width:3px;height:12px;border-radius:2px;transform:translateX(-50%)}.mk.entry{background:var(--mute)}.mk.now{background:var(--acc);width:5px}
.lv{display:flex;justify-content:space-between;font-size:12px;margin-top:6px;color:var(--mute)}.lv .neg{color:var(--neg)}.lv .pos{color:var(--pos)}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin-top:10px}.chip{font-size:12px;padding:2px 8px;border-radius:8px;background:var(--line);color:var(--mute)}
.note{font-size:13px;color:var(--mute);margin-top:8px}.empty{padding:22px;text-align:center;color:var(--mute)}
.alert{border-color:var(--neg)}.hold{border-left:4px solid var(--pos)}.sell{border-left:4px solid var(--neg)}
table{width:100%;border-collapse:collapse;font-size:14px}th{font-size:12px;color:var(--mute);text-align:left;font-weight:600;padding:8px 10px;border-bottom:1px solid var(--line)}
td.nw,.nw{white-space:nowrap}td{padding:10px;border-bottom:1px solid var(--line);vertical-align:middle}tr:last-child td{border-bottom:0}td.r,th.r{text-align:right}.tw{overflow-x:auto}
.warnbox{background:var(--warnbg);color:var(--warn);border-radius:10px;padding:8px 12px;font-size:13px;margin-top:8px}
details.why{margin-top:10px;font-size:13px}details.why summary{cursor:pointer;color:var(--acc);font-weight:600}details.why .row{font-size:13px}footer{margin-top:34px;color:var(--mute);font-size:12px}
@media(max-width:520px){.hs{display:none}td,th{padding:9px 6px}.kpi .val{font-size:22px}.grid{grid-template-columns:1fr}}
"""


def build_dashboard(cfg, suggestions, advices, overview, source="", notes=None, eur_rate=None, now=None,
                    live: bool = False, refresh_seconds: int = 0, market: dict | None = None) -> str:
    notes = notes or []
    eur = lambda usdt: f"≈ {usdt / eur_rate:,.2f} €" if eur_rate else ""
    state = {}
    if os.path.exists(cfg.state_file):
        try:
            state = json.load(open(cfg.state_file))
        except (OSError, ValueError):
            state = {}
    journal, realized = _read_journal(cfg.journal_file)
    paused = os.path.exists(cfg.stop_file)

    value = sum(a.qty * a.price for a in advices)
    cost = sum(a.qty * a.entry for a in advices)
    pnl = value - cost
    pnl_pct = pnl / cost * 100 if cost else 0.0
    budget = cfg.budget_eur * eur_rate if (cfg.budget_eur and eur_rate) else cfg.max_capital_usdt
    used_pct = min(100.0, value / budget * 100) if budget else 0.0
    n_sell = sum(a.action == "VERKAUFEN" for a in advices)

    mode = ('<span class="badge warn">Testlauf (DRY-RUN)</span>' if cfg.dry_run else '<span class="badge pos">Wächter LIVE</span>')
    mk = market or {}
    if mk.get("fear_greed") is not None:
        fg = mk["fear_greed"]
        lab = "extreme Angst" if fg <= 20 else "Angst" if fg <= 40 else "neutral" if fg <= 60 else "Gier" if fg <= 80 else "extreme Gier"
        mode += f'<span class="badge {"pos" if fg <= 40 else "neg" if fg > 60 else ""}" title="Fear &amp; Greed Index">Stimmung {fg}/100 · {lab}</span>'
    if mk.get("btc_up") is not None:
        mode += f'<span class="badge {"pos" if mk["btc_up"] else "neg"}">Bitcoin-Trend {"↑ aufwärts" if mk["btc_up"] else "↓ abwärts"}</span>'
    if paused:
        mode += '<span class="badge neg">PAUSIERT (STOP-Datei)</span>'
    ts = time.strftime("%d.%m.%Y %H:%M", time.localtime(now or time.time()))

    meta = f'<meta http-equiv="refresh" content="{int(refresh_seconds)}">' if refresh_seconds else ""
    ctrl = ('<a class="btn" href="/refresh">↻ Jetzt aktualisieren</a><a class="btn quiet" href="/quit" '
            'onclick="return confirm(\'Krypto-Assistent beenden?\')">Beenden</a>' if live else "")
    o = [f'<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">{meta}'
         f'<title>Krypto-Assistent</title><style>{CSS}</style></head><body><div class="wrap">',
         f'<header><div><h1>Krypto-Assistent</h1><div class="sub">Stand {ts}{' · lädt automatisch neu' if refresh_seconds else ''} · {e(cfg.interval)}-Kerzen · Bestände: {e(source or "manuell")}</div></div>'
         f'<div class="badges"><span class="badge">Du kaufst selbst</span>{mode}{ctrl}</div></header>']
    for n in notes:
        o.append(f'<div class="warnbox">⚠ {e(n)}</div>')

    # --- KPIs ---
    o.append('<section class="kpis" style="margin-top:14px">')
    o.append(f'<div class="card kpi"><div class="lbl">Positionswert</div><div class="val num">{value:,.2f} <small>USDT</small></div>'
             f'<div class="hint">{eur(value)} · {len(advices)} Position(en)</div></div>')
    o.append(f'<div class="card kpi"><div class="lbl">Offener Gewinn/Verlust</div><div class="val num">{_signed(pnl)} <small>USDT</small></div>'
             f'<div class="hint">{_signed(pnl_pct, " %")} auf Einstand {cost:,.2f}</div></div>')
    o.append(f'<div class="card kpi"><div class="lbl">Realisiert (Verkäufe)</div><div class="val num">{_signed(realized)} <small>USDT</small></div>'
             f'<div class="hint">laut Journal · {len(journal)} letzte Trades unten</div></div>')
    o.append(f'<div class="card kpi"><div class="lbl">Budget genutzt</div><div class="val num">{used_pct:.0f} %</div>'
             f'<div class="bar"><i style="width:{used_pct:.0f}%"></i></div><div class="hint">von {budget:,.0f} USDT {eur(budget)}</div></div>')
    sig_cls = "pos" if suggestions else "mid"
    o.append(f'<div class="card kpi"><div class="lbl">Signale</div><div class="val num sm"><span class="{sig_cls}">{len(suggestions)}</span> Kauf · '
             f'<span class="{"neg" if n_sell else "mid"}">{n_sell}</span> Verkauf</div><div class="hint">Entscheidung liegt bei dir</div></div>')
    o.append('</section>')

    # --- Kaufvorschläge ---
    o.append('<h2>Kaufvorschläge</h2>')
    if suggestions:
        o.append('<div class="grid">')
        for s in suggestions:
            o.append(
                f'<div class="card"><div class="top"><div><span class="sym">{e(s.symbol[:-4])}<span class="coin">/USDT</span></span><div class="sub num">'
                f'{price_fmt(s.price)} · {_score(s.score)}</div></div>{_spark(s.spark)}</div>'
                f'<div class="row"><span>Kaufbetrag</span><b class="num">{s.size_usdt:,.2f} USDT <small class="sub">{eur(s.size_usdt)}</small></b></div>'
                f'<div class="row"><span>Menge</span><b class="num">{qty_fmt(s.qty)} {e(s.symbol[:-4])}</b></div>'
                f'<div class="row"><span>Nur kaufen bis</span><b class="num">{price_fmt(s.entry_max)}</b></div>'
                f'<div class="row"><span>Max. Verlust / Ziel</span><span class="num"><span class="neg">−{s.risk_usdt:,.2f}</span> / <span class="pos">+{s.reward_usdt:,.2f}</span> USDT</span></div>'
                f'{_levels(s.stop, s.price, s.price, s.tp)}'
                f'{_model_block(s, cfg)}'
                f'<div class="chips">{"".join(f"<span class=chip>{e(r)}</span>" for r in s.reasons)}</div>'
                f'{_factor_details(s.factors)}'
                f'<div class="note">Nach deinem Kauf sichert der Wächter die Position automatisch ab.</div></div>')
        o.append('</div>')
    else:
        o.append('<div class="card empty"><b>Aktuell keine Kaufvorschläge.</b><br>Abwarten ist eine Entscheidung – der Bot schlägt nur starke Signale vor.</div>')

    # --- Positionen ---
    o.append('<h2>Deine Positionen</h2>')
    if advices:
        o.append('<div class="grid">')
        for a in advices:
            st = state.get(a.symbol, {})
            prot = ('<span class="badge pos">Stop bei Binance aktiv</span>' if st.get("oco_id")
                    else '<span class="badge warn">noch nicht abgesichert</span>')
            sell = a.action == "VERKAUFEN"
            o.append(
                f'<div class="card {"sell" if sell else "hold"}"><div class="top"><div><span class="sym">{e(a.symbol[:-4])}<span class="coin">/USDT</span></span>'
                f'<div class="sub num">{qty_fmt(a.qty)} · Einstieg {price_fmt(a.entry)}</div></div>{_spark(a.spark)}</div>'
                f'<div class="row"><span>Aktuell</span><b class="num">{price_fmt(a.price)} ({_signed(a.pnl_pct, " %")})</b></div>'
                f'<div class="row"><span>Wert / Ergebnis</span><span class="num">{a.qty * a.price:,.2f} USDT · {_signed((a.price - a.entry) * a.qty)}</span></div>'
                f'{_levels(st.get("oco_stop") or a.stop, a.entry, a.price, st.get("oco_tp") or a.tp)}'
                f'<div class="chips"><span class="badge {"neg" if sell else "pos"}">{e(a.action)}</span>{prot}</div>'
                f'<div class="note">{e(a.note)}</div></div>')
        o.append('</div>')
    else:
        o.append('<div class="card empty">Keine Positionen im Bestand.</div>')

    # --- Markt ---
    o.append('<h2>Markt-Übersicht</h2><div class="card tw"><table><thead><tr><th>Coin</th><th class="r">Kurs</th><th class="hs">Verlauf</th>'
             '<th>Signal</th><th class="r">Score</th><th class="r hs">Chance</th><th class="hs">Hinweis</th></tr></thead><tbody>')
    rows = list(overview) + [type("S", (), dict(symbol=s.symbol, price=s.price, action="KAUFEN", score=s.score, note="Siehe Kaufvorschlag", spark=s.spark, prob=s.prob))() for s in suggestions]
    for r in sorted(rows, key=lambda r: -r.score):
        cls = "pos" if r.action == "KAUFEN" else "neg" if r.action == "SELL" else "mid"
        o.append(f'<tr><td><b>{e(r.symbol[:-4])}</b></td><td class="r num">{price_fmt(r.price)}</td><td class="hs">{_spark(r.spark, 110, 30)}</td>'
                 f'<td class="{cls}"><b>{e(r.action)}</b></td><td class="r">{_score(r.score)}</td><td class="r num hs">{f"{r.prob * 100:.0f} %" if getattr(r, "prob", None) is not None else "–"}</td><td class="sub hs">{e(r.note)}</td></tr>')
    if not rows:
        o.append('<tr><td colspan="7" class="empty">Keine Daten.</td></tr>')
    o.append('</tbody></table></div>')

    # --- Journal ---
    o.append('<h2>Letzte Trades des Wächters</h2><div class="card tw">')
    if journal:
        o.append('<table><thead><tr><th>Zeit</th><th>Coin</th><th class="r hs">Menge</th><th class="r">Preis</th><th class="r">Ergebnis</th><th class="hs">Grund</th></tr></thead><tbody>')
        for r in journal:
            pnl_v = float(r.get("pnl_usdt") or 0)
            o.append(f'<tr><td class="sub nw">{e(r["time"][5:16])}</td><td><b>{e(r["symbol"][:-4])}</b></td>'
                     f'<td class="r num hs">{e(r["qty"])}</td><td class="r num">{price_fmt(float(r["price"]))}</td><td class="r num">{_signed(pnl_v)}</td><td class="sub hs">{e(r["reason"])}</td></tr>')
        o.append('</tbody></table>')
    else:
        o.append('<div class="empty">Noch keine Verkäufe protokolliert.</div>')
    o.append('</div>')

    o.append('<footer>Keine Anlageberatung. Vorschläge gelten für die aktuelle Kerze; die Strategie garantiert keine Gewinne. '
             'Der Bot kauft nie selbst – du entscheidest.</footer></div></body></html>')
    return "".join(o)
