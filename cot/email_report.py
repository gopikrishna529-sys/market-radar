"""Weekly COT e-mail (uses the same Gmail secrets as the daily scan: SMTP_USER, SMTP_PASSWORD, EMAIL_TO)."""
import os
import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from html import escape
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
TH = 'style="text-align:left;padding:6px 8px;border-bottom:2px solid #ddd;font-size:12px;color:#555;white-space:nowrap"'
TD = 'style="padding:6px 8px;border-bottom:1px solid #eee;font-size:13px;vertical-align:top"'
H2 = 'style="font-size:17px;margin:24px 0 6px"'
GREEN, RED, GREY = "#0a7d38", "#c62828", "#666"


def fd(d):
    return pd.Timestamp(d).strftime("%d-%b-%y")


def _n(v, d=0):
    return "–" if v is None else f"{v:,.{d}f}"


def _idx(v):
    if v is None:
        return f'<span style="color:{GREY}">–</span>'
    c = GREEN if v >= 80 else RED if v <= 20 else "#333"
    return f'<span style="color:{c};font-weight:{700 if v >= 80 or v <= 20 else 400}">{v:.0f}</span>'


def _bias(r):
    s = r.get("score", 0)
    c = GREEN if s >= 1 else RED if s <= -1 else GREY
    return f'<span style="color:{c};font-weight:700">{escape(r.get("bias", "Neutral"))}</span> <span style="color:{GREY}">({s:+d})</span>'


def _hist(m, side):
    st = (m or {}).get("stats") or {}
    t, s = st.get(f"{side}_trig") or {}, st.get(f"{side}_setup") or {}
    base = (st.get("base") or {}).get("up8")
    if not s.get("n"):
        return f'<span style="color:{GREY}">no price history</span>'
    def one(x, lab):
        if not x.get("n8"):
            return ""
        w = x["win8"]
        return f"{lab}: <b>{w:.0f}%</b> won after 8 wks (n={x['n8']})<br>"
    b = base if side == "long" else (None if base is None else 100 - base)
    return (one(s, "Setups") + one(t, "Triggered")
            + (f'<span style="color:{GREY}">any week: {b:.0f}%</span>' if b is not None else ""))


def _status(r):
    st = r.get("status") or ""
    lvl = r.get("lvl")
    if st.startswith("Triggered"):
        return f'<b style="background:#fff3b0;padding:1px 4px">{escape(st)}</b>'
    if st == "Waiting for price" and lvl is not None:
        return f'Waiting – weekly close {"above" if r["setup"] == "LONG" else "below"} <b>{lvl:,.4g}</b>'
    return escape(st)


def _setup_table(rows, mk, side):
    if not rows:
        return '<p style="color:#666">None this week.</p>'
    out = [f'<table cellspacing="0" style="border-collapse:collapse;width:100%"><tr>'
           + "".join(f"<th {TH}>{h}</th>" for h in
                     ["Market", "Bias", "Comm. COT 26w / 3y", "Funds / public", "Status", "History", "What Williams would say"]) + "</tr>"]
    for r in rows:
        m = mk.get(r["id"], {})
        tags = ("" if not r.get("fresh") else ' <span style="background:#e3f0ff;color:#1a5fb4;font-size:11px;padding:0 4px;border-radius:3px">NEW</span>') + \
               ("" if not r.get("one") else ' <span style="background:#fde7c8;color:#8a4b00;font-size:11px;padding:0 4px;border-radius:3px">ONE-SIDED</span>')
        wk = r.get("wk")
        out.append(
            f"<tr><td {TD}><b>{escape(m.get('name', r['id']))}</b>{tags}<br><span style='color:{GREY};font-size:12px'>{escape(m.get('group', ''))}"
            + (f" · week {wk:+.1f}%" if wk is not None else "") + f"</span></td>"
            f"<td {TD}>{_bias(r)}</td><td {TD}>{_idx(r.get('c26'))} / {_idx(r.get('c156'))}</td>"
            f"<td {TD}>{_idx(r.get('s26'))} / {_idx(r.get('n26'))}</td><td {TD}>{_status(r)}</td>"
            f"<td {TD} style='font-size:12px'>{_hist(m, side)}</td>"
            f"<td {TD} style='font-size:12px;color:#333;min-width:260px'>{escape(r.get('says', ''))}</td></tr>")
    return "".join(out) + "</table>"


def build(idx, rows, mk, dates):
    d = idx["latest"]
    week = next((x for x in idx.get("next", []) if x["asof"] > d), None)
    from . import schedule
    import datetime as dt
    rel, note = schedule.release_for(dt.date.fromisoformat(d), twice_weekly=pd.Timestamp(d).weekday() == 0)
    order = lambda r: (0 if (r.get("status") or "").startswith("Triggered") else 1, 0 if mk.get(r["id"], {}).get("major") else 1,
                       -abs(r.get("score", 0)))
    L = sorted([r for r in rows if r.get("setup") == "LONG"], key=order)
    S = sorted([r for r in rows if r.get("setup") == "SHORT"], key=order)
    Lm, Sm = [r for r in L if mk.get(r["id"], {}).get("major")], [r for r in S if mk.get(r["id"], {}).get("major")]
    skip = {"Power", "Emissions & credits"}
    oth = lambda xs: sorted([r for r in xs if not mk.get(r["id"], {}).get("major") and mk.get(r["id"], {}).get("group") not in skip],
                            key=lambda r: -abs(r.get("score", 0)))
    Lo_all, So_all = oth(L), oth(S)
    Lo, So = Lo_all[:25], So_all[:25]
    from .build import week_summary
    sm = week_summary(rows, mk)
    eq = [r for r in rows if mk.get(r["id"], {}).get("group") == "Equities" and mk.get(r["id"], {}).get("major")]
    nq = next((r for r in eq if mk[r["id"]].get("ticker") == "NQ=F"), None)
    site = os.environ.get("SITE_URL", "")

    subject = (f"COT {fd(d)}: {len(Lm)} long ({sum(1 for r in Lm if (r.get('status') or '').startswith('Triggered'))} triggered) · "
               f"{len(Sm)} short ({sum(1 for r in Sm if (r.get('status') or '').startswith('Triggered'))} triggered) in major futures"
               + (f" · NQ {nq['bias']}" if nq else ""))

    def li(items, f, mx=15):
        return (", ".join(f(x) for x in items[:mx]) + (f" +{len(items) - mx} more" if len(items) > mx else "")) if items else "none"
    brief = [
        f"<b>{len(L)}</b> markets have a <span style='color:{GREEN}'>bullish COT setup</span> ({sm['long_major']} of them majors) and "
        f"<b>{len(S)}</b> a <span style='color:{RED}'>bearish</span> one ({sm['short_major']} majors). "
        f"Price has confirmed on <b>{sm['long_trig']}</b> long and <b>{sm['short_trig']}</b> short setups.",
        f"New this week: longs – {escape(li(sm['new_long'], str))}; shorts – {escape(li(sm['new_short'], str))}.",
        f"One-sided markets (commercials at an extreme, funds and public on the other side): {escape(li(sm['one_sided'], str))}.",
        f"Commercials bought the most (as % of open interest): {escape(li(sm['comm_buy'], lambda x: f'{x[0]} {x[1]:+.1f}%'))}.",
        f"Commercials sold the most: {escape(li(sm['comm_sell'], lambda x: f'{x[0]} {x[1]:+.1f}%'))}.",
        f"Biggest price moves this week (majors): up – {escape(li(sm['up'], lambda x: f'{x[0]} {x[1]:+.1f}%'))}; "
        f"down – {escape(li(sm['down'], lambda x: f'{x[0]} {x[1]:+.1f}%'))}.",
        f"Of {sm['n_major']} major markets, {sm['bull_major']} have a bullish and {sm['bear_major']} a bearish Williams bias (score ±3 or more).",
    ]
    pooled = (idx.get("pooled") or {}).get("All majors") or {}
    lt, st_ = pooled.get("long_trig") or {}, pooled.get("short_trig") or {}
    ls, ss = pooled.get("long_setup") or {}, pooled.get("short_setup") or {}
    base = (idx.get("pooled") or {}).get("_base_up8")

    eq_rows = []
    for r in eq:
        m = mk[r["id"]]
        eq_rows.append(f"<tr><td {TD}><b>{escape(m['name'])}</b></td><td {TD}>{_bias(r)}</td><td {TD}>{_idx(r.get('c26'))} / {_idx(r.get('c156'))}</td>"
                       f"<td {TD}>{_idx(r.get('lev26'))}</td><td {TD}>{_idx(r.get('am26'))}</td><td {TD}>{_idx(r.get('dealer26'))}</td>"
                       f"<td {TD}>{'' if r.get('wk') is None else f'{r['wk']:+.1f}%'}</td>"
                       f"<td {TD} style='font-size:12px'>{escape(r.get('says', ''))}</td></tr>")
    maj = sorted([r for r in rows if mk.get(r["id"], {}).get("major")], key=lambda r: (mk[r["id"]]["group"], -r.get("score", 0)))
    maj_rows = "".join(
        f"<tr><td {TD}>{escape(mk[r['id']]['group'])}</td><td {TD}><b>{escape(mk[r['id']]['name'])}</b></td><td {TD}>{_bias(r)}</td>"
        f"<td {TD}>{_idx(r.get('c26'))}</td><td {TD}>{_idx(r.get('c156'))}</td><td {TD}>{_idx(r.get('s26'))}</td><td {TD}>{_idx(r.get('n26'))}</td>"
        f"<td {TD}>{'–' if r.get('px') is None else f'{r['px']:,.4g}'}</td><td {TD}>{'' if r.get('wk') is None else f'{r['wk']:+.1f}%'}</td></tr>"
        for r in maj)

    html = f"""<meta charset="utf-8"><div style="font-family:-apple-system,Segoe UI,Arial,sans-serif;max-width:1000px;color:#222">
<h1 style="font-size:21px;margin:0">COT report – positions as of {pd.Timestamp(d).strftime('%a')} {fd(d)}</h1>
<p style="color:#666;margin:4px 0 0">Released by the CFTC {pd.Timestamp(rel).strftime('%a')} {fd(rel)} 3:30 pm New York{(' (' + note + ')') if note else ''}.
{('Next report: positions as of ' + fd(week['asof']) + ', expected ' + pd.Timestamp(week['release']).strftime('%a') + ' ' + fd(week['release']) + (' – ' + week['note'] if week['note'] else '') + '.') if week else ''}
{('<a href="' + site + '#cot">Open the COT tab →</a>') if site else ''}</p>

<h2 {H2}>The week in brief</h2>
<ul style="margin:4px 0;padding-left:20px;line-height:1.6;font-size:14px">{''.join(f'<li>{b}</li>' for b in brief)}</ul>

<h2 {H2} style="color:{GREEN}">▲ Bullish setups – major markets</h2>{_setup_table(Lm, mk, 'long')}
<h2 {H2} style="color:{RED}">▼ Bearish setups – major markets</h2>{_setup_table(Sm, mk, 'short')}

<h2 {H2}>Stock index futures (incl. NQ)</h2>
<table cellspacing="0" style="border-collapse:collapse;width:100%"><tr>{''.join(f'<th {TH}>{h}</th>' for h in ['Market','Bias','Comm. COT 26w / 3y','Leveraged funds','Asset managers','Dealers','Week','Read'])}</tr>{''.join(eq_rows)}</table>
<p style="font-size:12.5px;color:#444;line-height:1.55;margin:6px 0">For stock indices the 'commercials' are mostly dealers and big portfolios hedging stock,
so COT is a weaker signal here than in grains, metals or energy. The Traders in Financial Futures columns help: <b>leveraged funds</b> (hedge funds, CTAs) chase trends,
so a very high reading = crowded long (contrarian warning) and very low = crowded short (fuel for a squeeze); <b>asset managers</b> are slow long-only money.
For day trading NQ, use this only as a <b>weekly lean</b>: favour intraday longs when the bias is bullish and shorts when bearish – never as an entry signal on its own.</p>

<h2 {H2}>All major markets</h2>
<table cellspacing="0" style="border-collapse:collapse;width:100%"><tr>{''.join(f'<th {TH}>{h}</th>' for h in ['Group','Market','Bias','Comm. 26w','Comm. 3y','Funds','Public','Close','Week'])}</tr>{maj_rows}</table>

<h2 {H2}>Other markets with a setup</h2>
<p style="font-size:13px;line-height:1.6">{('<b>Bullish:</b> ' + escape(', '.join(f"{mk[r['id']]['name']} ({mk[r['id']]['exch']}, COT {r.get('c26', 0):.0f})" for r in Lo))) if Lo else 'Bullish: none'}<br>
{('<b>Bearish:</b> ' + escape(', '.join(f"{mk[r['id']]['name']} ({mk[r['id']]['exch']}, COT {r.get('c26', 0):.0f})" for r in So))) if So else 'Bearish: none'}<br>
<span style="color:#666">Strongest {len(Lo)} of {len(Lo_all)} bullish and {len(So)} of {len(So_all)} bearish (power and environmental-credit contracts left out).
No price data for these, so no trigger or history – see the COT tab for all of them.</span></p>

<h2 {H2}>How to read this – and should you take the trade?</h2>
<div style="font-size:13px;line-height:1.6;color:#333">
<p><b>COT Index (0–100)</b>: where this week's net position sits in its range of the last 26 weeks (3y = last 156 weeks).
<b style="color:{GREEN}">80+</b> = most long in 6 months, <b style="color:{RED}">20 or less</b> = most short. For commercials (hedgers) high is bullish;
for funds and the public it is read the other way round.</p>
<p><b>Bias score</b>: commercials 26w (±1 to ±3) + commercials 3y (±1) + funds (±1, reversed) + public (±1, reversed) + leveraged funds for financials (±1, reversed)
+ commercials buying into falling prices / selling into rising prices (±1). +5 or more = strong bullish, –5 or less = strong bearish.
<b>One-sided</b> = commercials at an extreme and both funds and the public at the opposite extreme – the setup Williams likes most.</p>
<p><b>Should you take it?</b> Not on COT alone. Commercials are often weeks early. Williams' rule: COT gives the direction, price gives the entry.
Take a long only when the setup is there <i>and</i> price has turned (weekly close above the prior week's high – "Triggered"), put the stop under the recent swing low,
and size it so a loss is small. "Waiting for price" means watch it, don't buy it. Skip setups where price is still crashing, where the history column shows
no edge over "any week", or where the market is illiquid.</p>
<p><b>History column</b>: how this market's own past signals did 8 weeks later (since 2006). Across all majors: bullish setups won
{lt.get('win8', '–')}% of the time once triggered (n={lt.get('n', 0)}) and {ls.get('win8', '–')}% as plain setups (n={ls.get('n', 0)});
bearish triggered {st_.get('win8', '–')}% (n={st_.get('n', 0)}), plain {ss.get('win8', '–')}% (n={ss.get('n', 0)}); any random week was up {base if base is not None else '–'}% of the time.
Small samples are noisy, and past results don't promise future ones.</p>
<p style="color:#666">Data: CFTC Commitments of Traders (Legacy and Traders in Financial Futures, futures only), positions as of the report date.
Prices: Yahoo Finance continuous contracts, weekly close of the release week. Not financial advice.</p>
</div></div>"""
    return subject, html


def send(idx, rows, mk, dates):
    subject, html = build(idx, rows, mk, dates)
    (ROOT / "data" / "cot" / "last_email.html").write_text(html)
    user, pwd, to = (os.environ.get(k) for k in ("SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO"))
    if not (user and pwd and to):
        print("COT e-mail not sent: SMTP_USER / SMTP_PASSWORD / EMAIL_TO not set (saved data/cot/last_email.html)")
        return False
    msg = MIMEMultipart("alternative")
    msg["Subject"], msg["From"], msg["To"] = subject, user, to
    msg.attach(MIMEText(html, "html", "utf-8"))
    with smtplib.SMTP_SSL(os.environ.get("SMTP_HOST") or "smtp.gmail.com", int(os.environ.get("SMTP_PORT") or 465),
                          context=ssl.create_default_context()) as s:
        s.login(user, pwd)
        s.sendmail(user, [a.strip() for a in to.split(",")], msg.as_string())
    print(f"COT e-mail sent to {to}: {subject}")
    return True
