#!/usr/bin/env python3
"""Market Radar - COT (Commitments of Traders) tab and weekly e-mail.

    python -m cot.build              normal run: only works (and e-mails) when a NEW CFTC report is out
    python -m cot.build --force      rebuild everything and e-mail the latest report again
    python -m cot.build --no-email   rebuild, never e-mail

Larry Williams' method, as used here
  1. Commercials (hedgers) are the "smart money" because they buy weakness and sell strength.
  2. Their net position is turned into a COT Index: where this week's net sits in its last 26 weeks (0-100).
     >= 80 = commercials unusually long (bullish setup), <= 20 = unusually short (bearish setup).
  3. Large speculators (funds) and small speculators (public) are read the other way round.
  4. COT is a setup, not an entry: the trade is taken only when price confirms
     (here: the weekly close breaks the previous week's high for longs / low for shorts).

Outputs (read by the website, see scanner/export.py):
  data/cot/index.json             weeks, markets, schedule, overall win rates
  data/cot/weeks/YYYY-MM-DD.json  one file per report: every market's numbers, bias, setup, Williams' read
  data/cot/markets/<code>.json    one file per market: full weekly history + its own historical win rates
"""
import datetime as dt
import json
import math
import os
import re
import sys
import time
import traceback
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from .markets import EXCH_SHORT, MAJORS, NAME_RULES, SUBGROUP_MAP, SYMBOLS, TV_PREFIX
from . import schedule

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "cot"
LEGACY = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"   # Legacy - futures only
TFF = "https://publicreporting.cftc.gov/resource/gpe5-46if.json"      # Traders in Financial Futures - futures only
START = "2006-01-01"          # history used for indexes, charts and win rates
WEEK_FILES_YEARS = 5          # how many years of weekly files the week picker offers
MIN_OI = 1000                 # markets below this open interest are left out (tiny / dead contracts)
SHORT_LB, LONG_LB = 26, 156   # COT Index lookbacks in weeks (Williams = 26)
HI, LO = 80, 20
HORIZONS = (4, 8, 13)         # weeks after the signal for the win rates
MINOR_HISTORY_FROM = "2016-01-01"   # chart history kept for markets without prices (keeps the repo small)
WEEK_NUM = (("c26", 0), ("c156", 0), ("s26", 0), ("n26", 0), ("lev26", 0), ("am26", 0), ("dealer26", 0),
            ("cnet", 0), ("cchg", 0), ("cchg4", 0), ("snet", 0), ("schg", 0), ("nnet", 0), ("oi", 0), ("oichg", 0),
            ("cpoi", 1), ("px", 5), ("wk", 2), ("chg4", 2), ("lvl", 5))
WEEK_COLS = ["id"] + [k for k, _ in WEEK_NUM] + ["setup", "status", "score", "fresh", "one"]


def _js(o):
    return o.item() if hasattr(o, "item") else str(o)


def dumps(x):
    return json.dumps(x, separators=(",", ":"), default=_js)


def log(*a):
    print(*a, flush=True)


def fmt(d):
    return pd.Timestamp(d).strftime("%d-%b-%y")


# =============================================================== CFTC download
def _get(url, params, tries=4):
    for i in range(tries):
        try:
            r = requests.get(url, params=params, timeout=180)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # noqa: BLE001
            if i == tries - 1:
                raise
            log(f"  CFTC request failed ({e}) - retrying")
            time.sleep(5 * (i + 1))


def _find(cols, must, avoid=("change", "pct", "trader", "_old", "_other", "conc", "spread", "spead")):
    c = [k for k in cols if all(m in k for m in must) and not any(a in k for a in avoid)]
    return min(c, key=len) if c else None


def fetch(url, kind, codes=None, since=START, where_extra=""):
    sample = _get(url, {"$limit": 1})
    if not sample:
        raise RuntimeError(f"{kind}: CFTC API returned nothing")
    cols = list(sample[0].keys())
    pick = {
        "date": _find(cols, ["report_date_as_yyyy_mm_dd"], avoid=()) or _find(cols, ["report_date"]),
        "code": _find(cols, ["cftc_contract_market_code"], avoid=()),
        "name": _find(cols, ["market_and_exchange_names"], avoid=()),
        "oi": _find(cols, ["open_interest_all"]) or _find(cols, ["open_interest"]),
        "group": _find(cols, ["commodity_group_name"]),
        "subgroup": _find(cols, ["commodity_subgroup_name"]),
    }
    if kind == "legacy":
        for g, key in (("comm", "comm_positions"), ("spec", "noncomm_positions"), ("small", "nonrept_positions")):
            for side in ("long", "short"):
                c = [k for k in cols if k.startswith(key) and side in k and "spread" not in k
                     and not any(a in k for a in ("change", "pct", "trader", "_old", "_other"))]
                pick[f"{g}_{side}"] = min(c, key=len) if c else None
    else:
        for g, key in (("dealer", "dealer_positions"), ("am", "asset_mgr_positions"), ("lev", "lev_money_positions")):
            for side in ("long", "short"):
                c = [k for k in cols if k.startswith(key) and side in k and "spread" not in k
                     and not any(a in k for a in ("change", "pct", "trader", "_old", "_other"))]
                pick[f"{g}_{side}"] = min(c, key=len) if c else None
    missing = [k for k, v in pick.items() if v is None and k not in ("group", "subgroup")]
    log(f"{kind}: columns {pick}")
    if missing:
        raise RuntimeError(f"{kind}: could not find columns {missing} in {cols}")
    where = f"{pick['date']} >= '{since}T00:00:00'"
    if codes:
        where += f" AND {pick['code']} in(" + ",".join(f"'{c}'" for c in codes) + ")"
    if where_extra:
        where += " AND " + where_extra.format(**pick)
    sel = ",".join(dict.fromkeys(v for v in pick.values() if v))
    rows, off, page = [], 0, 50000
    while True:
        b = _get(url, {"$select": sel, "$where": where, "$order": f"{pick['date']},{pick['code']}",
                       "$limit": page, "$offset": off})
        rows += b
        log(f"  {kind}: {len(rows):,} rows")
        if len(b) < page:
            break
        off += page
    df = pd.DataFrame(rows).rename(columns={v: k for k, v in pick.items() if v})
    df["date"] = pd.to_datetime(df["date"].str[:10])
    df["code"] = df["code"].astype(str).str.strip()
    for k in df.columns:
        if k not in ("date", "code", "name", "group", "subgroup"):
            df[k] = pd.to_numeric(df[k], errors="coerce")
    return df.drop_duplicates(["code", "date"], keep="last").sort_values(["code", "date"])


# =============================================================== maths
def cot_index(s, n):
    mp = max(13, n // 2)
    lo, hi = s.rolling(n, min_periods=mp).min(), s.rolling(n, min_periods=mp).max()
    return ((s - lo) / (hi - lo).replace(0, np.nan) * 100).round(1)


def weekly_last(df):
    """One report per week (the latest in the week) - keeps the 26-week maths right when the CFTC
    moves to Monday + Wednesday reports."""
    wk = df["date"].dt.to_period("W-SUN")
    return df.loc[df.groupby(wk)["date"].idxmax()].set_index("date").sort_index()


def fetch_prices(tickers):
    try:
        import yfinance as yf
    except ImportError:
        log("prices: yfinance not installed - no price triggers / win rates")
        return {}
    out = {}
    for attempt in range(3):
        todo = [t for t in tickers if t not in out]
        if not todo:
            break
        try:
            data = yf.download(todo, period="max", interval="1d", group_by="ticker", auto_adjust=False,
                               progress=False, threads=True)
        except Exception as e:  # noqa: BLE001
            log(f"prices: download failed ({e})")
            time.sleep(10)
            continue
        for t in todo:
            try:
                d = (data[t] if len(todo) > 1 else data)[["Open", "High", "Low", "Close"]].dropna()
                if isinstance(d.columns, pd.MultiIndex):
                    d.columns = d.columns.get_level_values(0)
                d.index = pd.to_datetime(d.index).tz_localize(None)
                if len(d) > 60:
                    out[t] = d
            except Exception:  # noqa: BLE001
                pass
        if len(out) < len(tickers):
            time.sleep(5)
    log(f"prices: {len(out)}/{len(tickers)} tickers ({', '.join(t for t in tickers if t not in out) or 'all ok'})")
    return out


def weekly_bars(d):
    w = d.resample("W-FRI").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()
    return w


# =============================================================== Williams read
def bias_score(r):
    """Points for the bullish (+) / bearish (-) case, Williams-style. Returns (score, reasons)."""
    s, why = 0, []
    c26 = r.get("c26")
    if c26 is not None and not math.isnan(c26):
        p = 3 if c26 >= 90 else 2 if c26 >= HI else 1 if c26 >= 65 else -3 if c26 <= 10 else -2 if c26 <= LO else -1 if c26 <= 35 else 0
        if p:
            why.append(f"commercials COT {c26:.0f} ({'+' if p > 0 else ''}{p})")
        s += p
    for key, label, rev in (("c156", "commercials 3-yr", False), ("s26", "large specs (funds)", True),
                            ("n26", "small specs (public)", True), ("lev26", "leveraged funds", True)):
        v = r.get(key)
        if v is None or (isinstance(v, float) and math.isnan(v)):
            continue
        p = (1 if v >= HI else -1 if v <= LO else 0) * (-1 if rev else 1)
        if p:
            why.append(f"{label} {v:.0f} ({'+' if p > 0 else ''}{p})")
        s += p
    cc, p4 = r.get("cchg4"), r.get("chg4")
    if cc is not None and p4 is not None and not (math.isnan(cc) or math.isnan(p4)):
        if cc > 0 and p4 < -2:
            s += 1
            why.append("commercials buying into falling prices (+1)")
        elif cc < 0 and p4 > 2:
            s -= 1
            why.append("commercials selling into rising prices (-1)")
    return s, why


def bias_label(s):
    return ("Strong bullish" if s >= 5 else "Bullish" if s >= 3 else "Leaning bullish" if s >= 1 else
            "Strong bearish" if s <= -5 else "Bearish" if s <= -3 else "Leaning bearish" if s <= -1 else "Neutral")


def williams_says(r, equity):
    c26, setup, st = r.get("c26"), r.get("setup"), r.get("status")
    lvl = r.get("lvl")
    lv = f"{lvl:,.4g}" if isinstance(lvl, (int, float)) and lvl == lvl and lvl is not None else None
    if setup == "LONG":
        if r.get("one"):
            t = (f"One-sided market: commercials are as long as they've been in 6 months (COT {c26:.0f}) while funds and the "
                 f"public are heavily short. This is the classic Williams bullish setup.")
        else:
            t = f"Commercials are unusually long (COT {c26:.0f}) - the bullish ingredient Williams looks for."
        if st and st.startswith("Triggered"):
            t += " Price has confirmed (weekly close above the prior week's high) - this is the kind of trade he takes, with a stop under the recent swing low."
        elif st == "Waiting for price":
            t += f" Price hasn't turned yet. He would wait for a weekly close above {lv}" if lv else " Price hasn't turned yet - wait for it"
            t += "; commercials are often early."
        if (r.get("chg4") or 0) < -6:
            t += " Price is still falling hard - don't catch the falling knife."
    elif setup == "SHORT":
        if r.get("one"):
            t = (f"One-sided market: commercials are as short as they've been in 6 months (COT {c26:.0f}) while funds and the "
                 f"public are heavily long. This is the classic Williams bearish setup.")
        else:
            t = f"Commercials are unusually short (COT {c26:.0f}) - the bearish ingredient Williams looks for."
        if st and st.startswith("Triggered"):
            t += " Price has confirmed (weekly close below the prior week's low) - this is the kind of trade he takes, with a stop above the recent swing high."
        elif st == "Waiting for price":
            t += f" Price hasn't turned yet. He would wait for a weekly close below {lv}" if lv else " Price hasn't turned yet - wait for it"
            t += "; commercials are often early."
        if (r.get("chg4") or 0) > 6:
            t += " Price is still rising strongly - don't fight it until it turns."
    elif c26 is None or (isinstance(c26, float) and math.isnan(c26)):
        t = "Not enough history for a COT Index yet."
    elif c26 >= 65:
        t = f"Commercials lean long (COT {c26:.0f}) but are not at an extreme. Watchlist only - no Williams setup yet."
    elif c26 <= 35:
        t = f"Commercials lean short (COT {c26:.0f}) but are not at an extreme. Watchlist only - no Williams setup yet."
    else:
        t = f"Commercials are mid-range (COT {c26:.0f}). No COT edge - Williams would ignore COT here and look elsewhere."
    if equity:
        lev = r.get("lev26")
        t += (" Stock-index caution: here the 'commercials' are mostly dealers and portfolio hedgers, so the signal is weaker than in "
              "commodities")
        if lev is not None and lev == lev:
            t += (f"; leveraged funds (hedge funds/CTAs) are at {lev:.0f} on their own index"
                  + (" - crowded long, a contrarian warning." if lev >= HI else " - crowded short, which can fuel a squeeze higher." if lev <= LO else "."))
        else:
            t += "."
    return t


# =============================================================== per-market history
def build_market(code, g, meta, tff, prices):
    w = weekly_last(g)
    h = pd.DataFrame(index=w.index)
    h["oi"] = w["oi"]
    h["cnet"] = w["comm_long"] - w["comm_short"]
    h["snet"] = w["spec_long"] - w["spec_short"]
    h["nnet"] = w["small_long"] - w["small_short"]
    h["c26"], h["c156"] = cot_index(h["cnet"], SHORT_LB), cot_index(h["cnet"], LONG_LB)
    h["s26"], h["n26"] = cot_index(h["snet"], SHORT_LB), cot_index(h["nnet"], SHORT_LB)
    h["cpoi"] = (h["cnet"] / h["oi"] * 100).round(1)
    if tff is not None and len(tff):
        t = weekly_last(tff)
        for k in ("dealer", "am", "lev"):
            net = (t[f"{k}_long"] - t[f"{k}_short"]).reindex(h.index)
            h[f"{k}net"] = net
            h[f"{k}26"] = cot_index(net, SHORT_LB)
    # price: weekly bar of the release week (Friday close) - you can only act once the report is out
    tk = meta.get("ticker")
    if tk and tk in prices:
        wb = weekly_bars(prices[tk])
        rel = h.index + pd.Timedelta(days=3)
        pos = wb.index.searchsorted(rel)          # the W-FRI bar that contains the release day
        ok = pos < len(wb)
        idx = np.where(ok, pos, len(wb) - 1)
        h["px"] = np.where(ok, wb["Close"].values[idx], np.nan)
        prev = np.clip(idx - 1, 0, None)
        h["pHi"] = np.where(ok & (idx > 0), wb["High"].values[prev], np.nan)
        h["pLo"] = np.where(ok & (idx > 0), wb["Low"].values[prev], np.nan)
        h["wk"] = np.where(ok & (idx > 0), (wb["Close"].values[idx] / wb["Close"].values[prev] - 1) * 100, np.nan)
        p4 = np.clip(idx - 4, 0, None)
        h["chg4"] = np.where(ok & (idx >= 4), (wb["Close"].values[idx] / wb["Close"].values[p4] - 1) * 100, np.nan)
        h["bar"] = np.where(ok, idx, -1)
        for k in HORIZONS:
            j = idx + k
            good = ok & (j < len(wb))
            h[f"f{k}"] = np.where(good, (wb["Close"].values[np.clip(j, 0, len(wb) - 1)] / wb["Close"].values[idx] - 1) * 100, np.nan)
        h["trig"] = np.where(h["px"] > h["pHi"], 1, np.where(h["px"] < h["pLo"], -1, 0))
        h.loc[h["px"].isna(), "trig"] = 0
    h["cchg"] = h["cnet"].diff()
    h["cchg4"] = h["cnet"].diff(4)
    h["schg"] = h["snet"].diff()
    h["oichg"] = h["oi"].diff()
    return h


def signal_rows(h, equity):
    """Bias / setup / status for every week of one market (point-in-time: uses only data up to that week)."""
    out = []
    has_px = "px" in h
    setup_age, trig_ago = 0, None
    prev_setup = None
    for d, r in h.iterrows():
        rr = {k: (None if (isinstance(v, float) and math.isnan(v)) else v) for k, v in r.items()}
        c26 = rr.get("c26")
        setup = "LONG" if c26 is not None and c26 >= HI else "SHORT" if c26 is not None and c26 <= LO else None
        setup_age = setup_age + 1 if setup and setup == prev_setup else (1 if setup else 0)
        if setup != prev_setup:
            trig_ago = None
        status, lvl = None, None
        if setup:
            want = 1 if setup == "LONG" else -1
            lvl = rr.get("pHi") if setup == "LONG" else rr.get("pLo")
            if not has_px or rr.get("px") is None:
                status = "No price data"
            elif rr.get("trig") == want:
                trig_ago = 0
                status = "Triggered this week"
            elif trig_ago is not None:
                trig_ago += 1
                status = f"Triggered {trig_ago} wk{'s' if trig_ago > 1 else ''} ago"
            else:
                status = "Waiting for price"
        rr.update(setup=setup, status=status, lvl=lvl, fresh=bool(setup and setup_age == 1), age=setup_age)
        rr["one"] = bool(setup and rr.get("s26") is not None and rr.get("n26") is not None and (
            (setup == "LONG" and rr["s26"] <= LO and rr["n26"] <= LO) or
            (setup == "SHORT" and rr["s26"] >= HI and rr["n26"] >= HI)))
        sc, why = bias_score(rr)
        rr.update(score=sc, bias=bias_label(sc), why=why)
        rr["says"] = williams_says(rr, equity)
        out.append((d, rr))
        prev_setup = setup
    return out


def market_stats(rows):
    """Historical win rates for this market's own signals (needs prices)."""
    ev, last = [], {}
    for d, r in rows:
        for side in ("LONG", "SHORT"):
            sign = 1 if side == "LONG" else -1
            if r.get("f8") is None and r.get("f4") is None:
                continue
            kinds = []
            if r["setup"] == side and r["fresh"]:
                kinds.append("setup")
            if r["setup"] == side and r["status"] == "Triggered this week":
                kinds.append("trig")
            for k in kinds:
                key = (side, k)
                if key in last and (d - last[key]).days < 28:      # one signal per 4 weeks
                    continue
                last[key] = d
                ev.append({"d": d.strftime("%Y-%m-%d"), "side": side, "kind": k,
                           **{f"r{h}": (None if r.get(f"f{h}") is None else round(r[f"f{h}"] * sign, 2)) for h in HORIZONS}})
    def agg(sel):
        o = {"n": len(sel)}
        for h in HORIZONS:
            v = [e[f"r{h}"] for e in sel if e[f"r{h}"] is not None]
            o[f"win{h}"] = round(100 * sum(x > 0 for x in v) / len(v), 0) if v else None
            o[f"avg{h}"] = round(float(np.mean(v)), 2) if v else None
            o[f"n{h}"] = len(v)
        return o
    st = {f"{s.lower()}_{k}": agg([e for e in ev if e["side"] == s and e["kind"] == k])
          for s in ("LONG", "SHORT") for k in ("setup", "trig")}
    base = {}
    for h in HORIZONS:
        v = [r[f"f{h}"] for _, r in rows if r.get(f"f{h}") is not None]
        base[f"up{h}"] = round(100 * sum(x > 0 for x in v) / len(v), 0) if v else None
        base[f"n{h}"] = len(v)
    st["base"] = base
    return st, ev


# =============================================================== main
def main():
    force, no_email = "--force" in sys.argv, "--no-email" in sys.argv
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "weeks").mkdir(exist_ok=True)
    (OUT / "markets").mkdir(exist_ok=True)
    state_f = OUT / "state.json"
    state = json.loads(state_f.read_text()) if state_f.exists() else {}

    # 1) which markets: everything with enough open interest in the latest report, plus the majors
    recent = fetch(LEGACY, "legacy", since=(dt.date.today() - dt.timedelta(days=21)).isoformat())
    latest = recent["date"].max()
    log(f"latest CFTC report: positions as of {fmt(latest)}")
    if state.get("latest") == latest.strftime("%Y-%m-%d") and not force:
        log("No new COT report - nothing to do.")
        return 0
    lr = recent[recent["date"] == latest]
    majors = {}
    for m in MAJORS:
        hit = lr[lr["code"] == m["code"]]
        if hit.empty and m.get("name_re"):
            hit = lr[lr["name"].str.contains(m["name_re"], regex=True, na=False)]
            if not hit.empty:
                log(f"  {m['name']}: code {m['code']} not found, using {hit.iloc[0]['code']} by name")
        if hit.empty:
            log(f"  {m['name']}: NOT in the latest report")
            continue
        majors[hit.iloc[0]["code"]] = m
    codes = sorted(set(lr.loc[lr["oi"] >= MIN_OI, "code"]) | set(majors))
    log(f"universe: {len(codes)} markets ({len(majors)} majors)")

    # 2) full history
    leg = fetch(LEGACY, "legacy", codes=codes)
    fin_codes = [c for c, m in majors.items() if m.get("fin")]
    try:
        tff = fetch(TFF, "tff", codes=fin_codes) if fin_codes else None
    except Exception as e:  # noqa: BLE001
        log(f"TFF report: skipped ({e})")
        tff = None
    prices = fetch_prices([m["ticker"] for m in majors.values() if m.get("ticker")])

    twice = bool(((leg["date"] >= latest - pd.Timedelta(days=21)) & (leg["date"].dt.day_of_week.isin([0, 2]))).any())
    names = leg.sort_values("date").groupby("code").last()

    markets, per_week, stats_pool = [], {}, []
    cut = latest - pd.DateOffset(years=WEEK_FILES_YEARS)
    for code in codes:
        g = leg[leg["code"] == code]
        if len(g) < 30:
            continue
        m = majors.get(code, {})
        nrow = names.loc[code]
        cname = str(nrow["name"])
        group = m.get("group") or next((gname for rx, gname in NAME_RULES if re.search(rx, cname.split(" - ")[0], re.I)), None) \
            or SUBGROUP_MAP.get(str(nrow.get("subgroup", "")).upper().strip())
        if not group:
            cg = str(nrow.get("group", "")).strip().upper()
            group = {"AGRICULTURE": "Other commodities", "NATURAL RESOURCES": "Energy", "FINANCIAL INSTRUMENTS": "Other financial"}.get(cg, "Other")
        nice = m.get("name") or re.sub(r"\s+", " ", cname.split(" - ")[0]).title()
        exch = cname.split(" - ")[-1].title() if " - " in cname else ""
        equity = group == "Equities"
        tg = tff[tff["code"] == code] if tff is not None else None
        h = build_market(code, g, m, tg, prices)
        rows = signal_rows(h, equity)
        st, ev = market_stats(rows) if m.get("ticker") in prices else (None, [])
        if st:
            stats_pool.append((group, ev))
        sym, ex = SYMBOLS.get(code, (None, None))
        if not ex:
            raw = cname.split(" - ")[-1].strip().upper() if " - " in cname else ""
            ex = EXCH_SHORT.get(raw) or raw.title()
        info = {"id": code, "name": nice, "cftc": cname, "exch": exch, "group": group, "major": bool(m),
                "sym": sym, "ex": ex, "tv": f"{TV_PREFIX[ex]}:{sym}1!" if sym and ex in TV_PREFIX else None,
                "ticker": m.get("ticker"), "fin": bool(tg is not None and len(tg)), "stats": st}
        markets.append(info)
        # market file (chart + history)
        if not m:
            h = h[h.index >= MINOR_HISTORY_FROM]
            rows = [(d, r) for d, r in rows if d >= pd.Timestamp(MINOR_HISTORY_FROM)]
        def col(k, nd=0):
            if k not in h or h[k].isna().all():
                return None
            return [None if (v is None or (isinstance(v, float) and math.isnan(v))) else
                    (float(f"{float(v):.{nd}g}") if nd else int(round(float(v)))) for v in h[k].values]
        mf = {**info, "updated": latest.strftime("%Y-%m-%d"),
              "h": {k: v for k, v in {
                  "d": [d.strftime("%Y-%m-%d") for d in h.index], "px": col("px", 5), "c26": col("c26"),
                  "c156": col("c156"), "s26": col("s26"), "n26": col("n26"), "lev26": col("lev26"),
                  "am26": col("am26"), "dealer26": col("dealer26"),
                  "cnet": col("cnet"), "snet": col("snet"), "nnet": col("nnet"), "oi": col("oi"),
                  "bias": [r["score"] for _, r in rows], "setup": "".join(r["setup"][0] if r["setup"] else "." for _, r in rows),
                  "trig": "".join("T" if (r.get("status") or "") == "Triggered this week" else "." for _, r in rows)}.items()
                  if v is not None},
              "events": ev}
        (OUT / "markets" / f"{code}.json").write_text(dumps(mf))
        for d, r in rows:
            if d < cut:
                continue
            keep = {"id": code}
            for k, nd in WEEK_NUM:
                v = r.get(k)
                if v is not None and not (isinstance(v, float) and math.isnan(v)):
                    keep[k] = round(float(v), nd) if nd else int(round(float(v)))
            keep.update({k: r[k] for k in ("setup", "status", "score", "bias", "says") if r.get(k) not in (None, [], "")})
            if r["fresh"]:
                keep["fresh"] = 1
            if r["one"]:
                keep["one"] = 1
            per_week.setdefault(d, []).append(keep)

    # 3) overall win rates (all majors pooled, and by group)
    def pool(evs):
        o = {}
        for side in ("LONG", "SHORT"):
            for kind in ("setup", "trig"):
                sel = [e for e in evs if e["side"] == side and e["kind"] == kind]
                v8 = [e["r8"] for e in sel if e["r8"] is not None]
                v4 = [e["r4"] for e in sel if e["r4"] is not None]
                v13 = [e["r13"] for e in sel if e["r13"] is not None]
                o[f"{side.lower()}_{kind}"] = {
                    "n": len(sel), "win4": round(100 * np.mean([x > 0 for x in v4])) if v4 else None,
                    "win8": round(100 * np.mean([x > 0 for x in v8])) if v8 else None,
                    "win13": round(100 * np.mean([x > 0 for x in v13])) if v13 else None,
                    "avg8": round(float(np.mean(v8)), 2) if v8 else None}
        return o
    all_ev = [e for _, ev in stats_pool for e in ev]
    pooled = {"All majors": pool(all_ev)}
    for grp in sorted({g for g, _ in stats_pool}):
        pooled[grp] = pool([e for g, ev in stats_pool if g == grp for e in ev])
    base_all = [m["stats"]["base"] for m in markets if m.get("stats")]
    pooled["_base_up8"] = round(float(np.nanmean([b["up8"] for b in base_all if b.get("up8") is not None])), 0) if base_all else None

    # 4) week files + index
    mk = {m["id"]: m for m in markets}
    dates = sorted(per_week)
    for d in dates:
        rows = per_week[d]
        rel, note = schedule.release_for(d.date(), twice_weekly=d.weekday() == 0)
        summ = week_summary(rows, mk)
        f = OUT / "weeks" / f"{d.strftime('%Y-%m-%d')}.json"
        body = dumps({"date": d.strftime("%Y-%m-%d"), "release": rel.isoformat(), "release_note": note,
                      "midweek": d.weekday() == 0, "summary": summ, "cols": WEEK_COLS,
                      "rows": [[_short(r.get(c)) for c in WEEK_COLS] for r in rows]})
        if not f.exists() or f.read_text() != body:
            f.write_text(body)
    keep = {d.strftime("%Y-%m-%d") for d in dates}
    for f in (OUT / "weeks").glob("*.json"):
        if f.stem not in keep:
            f.unlink()
    idx = {"updated_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"), "latest": latest.strftime("%Y-%m-%d"),
           "dates": [d.strftime("%Y-%m-%d") for d in dates], "twice_weekly": twice,
           "next": schedule.next_releases(latest.date(), twice, dt.date.today()),
           "markets": [{k: v for k, v in m.items()} for m in markets], "pooled": pooled,
           "thresholds": {"hi": HI, "lo": LO, "lookback": SHORT_LB, "long_lookback": LONG_LB, "horizons": HORIZONS}}
    (OUT / "index.json").write_text(dumps(idx))
    log(f"wrote {len(dates)} week files, {len(markets)} market files")

    # 5) e-mail
    sent_ok = False
    if not no_email:
        from .email_report import send
        try:
            sent_ok = send(idx, per_week[dates[-1]], mk, dates)
        except Exception as e:  # noqa: BLE001
            log(f"e-mail failed: {e}")
            traceback.print_exc()
    if sent_ok or no_email or force:
        state["latest"] = latest.strftime("%Y-%m-%d")
    state["last_run_utc"] = idx["updated_utc"]
    state_f.write_text(json.dumps(state, indent=1, default=_js))
    return 0


def _short(v):
    if isinstance(v, float) and v.is_integer() and abs(v) < 1e15:
        return int(v)
    if v == "Waiting for price":
        return "W"
    if v == "No price data":
        return "N"
    if v == "Triggered this week":
        return "T0"
    if isinstance(v, str) and v.startswith("Triggered "):
        return "T" + v.split()[1]
    return v


SUMMARY_SKIP = {"Power", "Emissions & credits"}   # left out of the weekly brief and counts (still in the table)


def week_summary(rows, mk):
    def nm(r):
        return mk.get(r["id"], {}).get("name", r["id"])
    rows = [r for r in rows if mk.get(r["id"], {}).get("group") not in SUMMARY_SKIP]
    rank = lambda xs: sorted(xs, key=lambda r: (0 if mk.get(r["id"], {}).get("major") else 1, -abs(r.get("score", 0))))
    majors = [r for r in rows if mk.get(r["id"], {}).get("major")]
    L = [r for r in rows if r.get("setup") == "LONG"]
    S = [r for r in rows if r.get("setup") == "SHORT"]
    trig = lambda xs: [r for r in xs if (r.get("status") or "").startswith("Triggered")]
    mv = sorted([r for r in majors if "wk" in r], key=lambda r: r["wk"])
    flow = sorted([r for r in rows if "cchg" in r and (r.get("oi") or 0) >= 20000], key=lambda r: r["cchg"] / r["oi"])
    return {
        "long": len(L), "short": len(S), "long_trig": len(trig(L)), "short_trig": len(trig(S)),
        "long_major": sum(1 for r in L if mk.get(r["id"], {}).get("major")),
        "short_major": sum(1 for r in S if mk.get(r["id"], {}).get("major")),
        "one_sided": [nm(r) for r in rank([r for r in rows if r.get("one")])],
        "new_long": [nm(r) for r in rank([r for r in L if r.get("fresh")])],
        "new_short": [nm(r) for r in rank([r for r in S if r.get("fresh")])],
        "up": [[nm(r), r["wk"]] for r in mv[::-1][:5] if r["wk"] > 0],
        "down": [[nm(r), r["wk"]] for r in mv[:5] if r["wk"] < 0],
        "comm_buy": [[nm(r), round(100 * r["cchg"] / r["oi"], 1)] for r in flow[::-1][:5] if r["cchg"] > 0],
        "comm_sell": [[nm(r), round(100 * r["cchg"] / r["oi"], 1)] for r in flow[:5] if r["cchg"] < 0],
        "bull_major": sum(1 for r in majors if r.get("score", 0) >= 3),
        "bear_major": sum(1 for r in majors if r.get("score", 0) <= -3),
        "n_major": len(majors), "n": len(rows),
    }


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(1)
