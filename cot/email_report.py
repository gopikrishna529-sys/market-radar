"""Weekly COT e-mail - short and actionable, same rules as the COT tab.
Uses the daily scan's Gmail secrets: SMTP_USER, SMTP_PASSWORD, EMAIL_TO."""
import datetime as dt
import os
import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from html import escape
from pathlib import Path

import pandas as pd

from . import schedule

ROOT = Path(__file__).resolve().parent.parent
TH = 'style="text-align:left;padding:6px 8px;border-bottom:2px solid #ddd;font-size:12px;color:#555;white-space:nowrap"'
TD = 'style="padding:6px 8px;border-bottom:1px solid #eee;font-size:13px;vertical-align:top"'
H2 = 'style="font-size:16px;margin:22px 0 6px"'
GREEN, RED, GREY, BLUE = "#0a7d38", "#c62828", "#777", "#1a5fb4"
HI, LO = 80, 20


def fd(d):
    return pd.Timestamp(d).strftime("%d-%b-%y")


def day(d):
    return pd.Timestamp(d).strftime("%a")


def px(v):
    if v is None:
        return "–"
    a = abs(v)
    return f"{v:,.0f}" if a >= 1000 else f"{v:,.2f}" if a >= 1 else f"{v:.4f}"


def label(m):
    """Natural Gas (NG · NYMEX) - always with its exchange; the symbol links to TradingView."""
    name = escape(m.get("name", ""))
    sym, ex = m.get("sym"), m.get("ex")
    ex = ex or ""
    if sym:
        s = escape(sym)
        if m.get("tv"):
            s = f'<a href="https://www.tradingview.com/chart/?symbol={escape(m["tv"])}" style="color:{BLUE};text-decoration:none">{s}</a>'
        return f"<b>{name}</b> <span style='color:{GREY}'>({s}{' · ' + escape(ex) if ex else ''})</span>"
    return f"<b>{name}</b>" + (f" <span style='color:{GREY}'>({escape(ex)})</span>" if ex else "")


def idx(v, rev=False):
    if v is None:
        return f'<span style="color:{GREY}">–</span>'
    good = v <= LO if rev else v >= HI
    bad = v >= HI if rev else v <= LO
    c = GREEN if good else RED if bad else "#333"
    return f'<span style="color:{c};font-weight:{700 if good or bad else 400}">{v:.0f}</span>'


def bias(r):
    s = r.get("score", 0)
    c = GREEN if s >= 1 else RED if s <= -1 else GREY
    return f'<span style="color:{c};font-weight:700;white-space:nowrap">{escape(r.get("bias", "Neutral"))} {s:+d}</span>'


def edge(m, side):
    st = (m or {}).get("stats") or {}
    t, s, b = st.get(f"{side}_trig") or {}, st.get(f"{side}_setup") or {}, (st.get("base") or {}).get("up8")
    x = t if t.get("n8") else s
    if b is None or not x.get("n8"):
        return None
    base = b if side == "long" else 100 - b
    return {"win": round(x["win8"]), "base": round(base), "d": round(x["win8"] - base), "n": x["n8"]}


def trig_ago(st):
    if not st or not st.startswith("Triggered"):
        return None
    return 0 if st == "Triggered this week" else int(st.split()[1])


def action(r, m):
    """Same rules as cotAction() on the website."""
    if not r.get("setup"):
        return None
    L = r["setup"] == "LONG"
    if r.get("status") == "No price data":
        return ("nopx", "No price data", "No price feed – check the chart yourself.")
    ago, strong = trig_ago(r.get("status")), abs(r.get("score", 0)) >= 3
    e = edge(m, "long" if L else "short")
    if e and e["d"] <= -5 and e["n"] >= 10:
        return ("weak", "Weak history", f"{'Price confirmed, but in' if ago is not None else 'In'} this market these signals were right only "
                f"{e['win']}% of the time vs {e['base']}% for a normal week – skip.")
    if ago is not None and ago <= 2 and strong:
        when = "this week" if ago == 0 else "last week" if ago == 1 else "2 weeks ago"
        return ("take", "Buy candidate" if L else "Sell candidate",
                f"Price confirmed {when}. Stop {'under the recent swing low' if L else 'above the recent swing high'}.")
    if ago is not None and ago <= 2:
        return ("weak", "Mild", "Price confirmed, but the bias is only mild – lower conviction.")
    if ago is not None:
        return ("late", "Late", f"Confirmed {ago} weeks ago – already moving. Wait for a pullback or the next signal.")
    lv = r.get("lvl")
    return ("watch", "Watch", f"{'Buy' if L else 'Sell'} only on a weekly close {'above' if L else 'below'} {px(lv)}." if lv is not None
            else "Wait for price to turn.")


PILL = {"take": "background:#fff3b0;color:#6b4e00", "watch": "background:#e3f0ff;color:#1a5fb4", "late": "background:#eee;color:#555",
        "weak": "background:#eee;color:#555", "nopx": "background:#eee;color:#555"}
RANK = {"take": 0, "watch": 1, "weak": 2, "late": 3, "nopx": 4}


def pill(a):
    return f'<span style="{PILL[a[0]]};padding:1px 6px;border-radius:9px;font-size:11.5px;font-weight:700;white-space:nowrap">{escape(a[1])}</span>'


def eq_line(r, m):
    if not r:
        return ""
    s = r.get("score", 0)
    a = action(r, m)
    t = f"{label(m)}: <span style='color:{GREEN if s >= 1 else RED if s <= -1 else GREY}'>{escape(r.get('bias', 'Neutral'))} ({s:+d})</span>"
    t += f" · {'bullish' if r['setup'] == 'LONG' else 'bearish'} setup – {escape(a[2])}" if a else " · no COT setup"
    lev = r.get("lev26")
    if lev is not None and (lev >= HI or lev <= LO):
        t += f" · hedge funds crowded {'long (flush risk)' if lev >= HI else 'short (squeeze fuel)'}"
    e = edge(m, "long" if s >= 0 else "short")
    if e and abs(e["d"]) < 5:
        t += f" · <span style='color:{GREY}'>COT has had no real edge here ({e['win']}% vs {e['base']}% normal)</span>"
    return t


def setup_table(rows, mk, side):
    if not rows:
        return f'<p style="color:{GREY};margin:4px 0">None this week.</p>'
    h = (f'<table cellspacing="0" style="border-collapse:collapse;width:100%"><tr>'
         + "".join(f"<th {TH}>{x}</th>" for x in ["Market", "Action", "Bias", "Hedgers 26w · 3y", "Crowd: funds · public", "Edge (history)"]) + "</tr>")
    for r in rows:
        m = mk[r["id"]]
        a = r["_act"]
        e = edge(m, side)
        ed = "–" if not e else (f"<b style='color:{GREEN if e['d'] >= 5 else RED if e['d'] <= -5 else GREY}'>{e['d']:+d} pts</b> "
                                f"<span style='color:{GREY}'>({e['win']}% vs {e['base']}%)</span>")
        tags = " <span style='background:#fde7c8;color:#8a4b00;font-size:10.5px;padding:0 4px;border-radius:3px'>ONE-SIDED</span>" if r.get("one") else ""
        wk = r.get("wk")
        h += (f"<tr><td {TD}>{label(m)}{tags}<br><span style='color:{GREY};font-size:11.5px'>{escape(m.get('group', ''))}"
              + (f" · this week {wk:+.1f}%" if wk is not None else "") + "</span></td>"
              f"<td {TD}>{pill(a)}<br><span style='font-size:12px'>{escape(a[2])}</span></td><td {TD}>{bias(r)}</td>"
              f"<td {TD}>{idx(r.get('c26'))} · {idx(r.get('c156'))}</td><td {TD}>{idx(r.get('s26'), True)} · {idx(r.get('n26'), True)}</td>"
              f"<td {TD} style='font-size:12px'>{ed}</td></tr>")
    return h + "</table>"


def build(idx_, rows, mk, dates):
    d = idx_["latest"]
    rel, note = schedule.release_for(dt.date.fromisoformat(d), twice_weekly=pd.Timestamp(d).weekday() == 0)
    nxt = next((x for x in idx_.get("next", []) if x["asof"] > d), None)
    site = os.environ.get("SITE_URL", "")
    for r in rows:
        r["_act"] = action(r, mk.get(r["id"], {}))
    maj = [r for r in rows if mk.get(r["id"], {}).get("major") and r["_act"]]
    key = lambda r: (RANK[r["_act"][0]], -abs(r.get("score", 0)))
    L = sorted([r for r in maj if r["setup"] == "LONG"], key=key)
    S = sorted([r for r in maj if r["setup"] == "SHORT"], key=key)
    takeL = [r for r in L if r["_act"][0] == "take"]
    takeS = [r for r in S if r["_act"][0] == "take"]
    watch = sorted([r for r in maj if r["_act"][0] == "watch" and r.get("lvl") is not None and abs(r.get("score", 0)) >= 3],
                   key=lambda r: -abs(r.get("score", 0)))
    nq = next((r for r in rows if mk.get(r["id"], {}).get("sym") == "NQ"), None)
    es = next((r for r in rows if mk.get(r["id"], {}).get("sym") == "ES"), None)

    def names(xs):
        return ", ".join(x["sym"] or x["name"] for x in (mk[r["id"]] for r in xs))
    subject = f"COT {fd(d)}: buy {names(takeL) or 'none'} · sell {names(takeS) or 'none'} · {len(watch)} on watch"

    chip = lambda r: (f"<span style='display:inline-block;border:1px solid #ddd;border-radius:12px;padding:2px 9px;margin:2px 4px 2px 0'>"
                      f"{label(mk[r['id']])} <span style='color:{GREEN if r['score'] > 0 else RED}'>{r['score']:+d}</span></span>")
    wchip = lambda r: (f"<span style='display:inline-block;border:1px solid #ddd;border-radius:12px;padding:2px 9px;margin:2px 4px 2px 0'>"
                       f"{label(mk[r['id']])} <span style='color:{GREY}'>{'buy above' if r['setup'] == 'LONG' else 'sell below'}</span> <b>{px(r['lvl'])}</b></span>")
    row = lambda lab, col, body: (f"<tr><td style='padding:7px 10px;font-weight:700;color:{col};white-space:nowrap;vertical-align:top;width:90px'>{lab}</td>"
                                  f"<td style='padding:7px 8px 7px 0;font-size:13px;line-height:1.7'>{body}</td></tr>")
    todo = ("<table cellspacing='0' style='border-collapse:collapse;width:100%;background:#fafafa;border:1px solid #eee'>"
            + row("▲ Buy", GREEN, "".join(chip(r) for r in takeL) or f"<span style='color:{GREY}'>none – no bullish setup confirmed by price in the last 2 weeks</span>")
            + row("▼ Sell", RED, "".join(chip(r) for r in takeS) or f"<span style='color:{GREY}'>none – no bearish setup confirmed by price in the last 2 weeks</span>")
            + row("👀 Watch", BLUE, "".join(wchip(r) for r in watch[:10]) or f"<span style='color:{GREY}'>none</span>")
            + row("NQ / ES", "#222", eq_line(nq, mk.get(nq["id"], {}) if nq else {}) + "<br>" + eq_line(es, mk.get(es["id"], {}) if es else {}))
            + "</table>")

    html = f"""<meta charset="utf-8"><div style="font-family:-apple-system,Segoe UI,Arial,sans-serif;max-width:960px;color:#222">
<h1 style="font-size:20px;margin:0">COT report – positions as of {day(d)} {fd(d)}</h1>
<p style="color:{GREY};margin:4px 0 14px;font-size:13px">Released {day(rel)} {fd(rel)}{(' (' + note + ')') if note else ''} ·
next report {(day(nxt['release']) + ' ' + fd(nxt['release']) + (' (' + nxt['note'] + ')' if nxt['note'] else '')) if nxt else '–'}
{(' · <a href="' + site + '#cot">Open the COT tab →</a>') if site else ''}</p>

<h2 {H2} style="margin-top:0">What to do this week</h2>
{todo}
<p style="font-size:12px;color:#555;margin:6px 0 0"><b>Buy / Sell</b> = hedgers at an extreme (bias ±3 or more), price confirmed in the last 2 weeks, and this market's
past signals haven't done worse than a normal week. Still check the chart and use a stop. <b>Watch</b> = the setup is there but price hasn't turned –
it becomes a candidate on a weekly close past the level.</p>

<h2 {H2} style="color:{GREEN}">▲ Bullish setups (major futures)</h2>{setup_table(L, mk, 'long')}
<h2 {H2} style="color:{RED}">▼ Bearish setups (major futures)</h2>{setup_table(S, mk, 'short')}

<p style="font-size:12px;color:#555;line-height:1.6;margin:14px 0 0">
<b>Hedgers</b> (commercials): where their net position sits between their most short (0) and most long (100) of the last 26 weeks · 3 years – 80+ = bullish · <b>Crowd</b> (funds · public) is read the other way: 20 or less = bullish (green) ·
<b>Bias</b> max +7 (+8 for financial futures); +5 or more = strong bullish · <b>Edge</b> = how this market's past signals did 8 weeks later vs a normal week.
<b>Symbols</b>: type the symbol plus 1! in TradingView (6N1!, ZC1!, NQ1!), or click it.
Full notes and all markets are on the COT tab. Not financial advice.</p>
</div>"""
    return subject, html


def send(idx_, rows, mk, dates):
    subject, html = build(idx_, rows, mk, dates)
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
