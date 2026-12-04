"""Entry point.

    python run.py            daily: new day(s) -> scan -> backtest -> website -> email (only if a new day arrived)
    python run.py --force    manual run: also fills older history back to config history.start, then rebuilds all
    python run.py --no-email skip sending the email
    python run.py --site     after a Zacks download: rebuild the website (no email) even without a new day

The daily e-mail goes out only once the day's prices AND that day's VIX AND put/call ratio are all in.
If VIX or put/call is still missing, the website updates and the e-mail waits for the next scheduled run.
"""
import json
import sys
from pathlib import Path

from scanner.backtest import run_backtest
from scanner.config import CONFIG
from scanner.data_store import backfill_history, load_panel, stored_dates, update_prices, update_reference
from scanner.export import build_site
from scanner.indicators import compute
from scanner.massive import Massive
from scanner.report import fmt_date, send_email
from scanner.scan import run_scan
from scanner import zportfolio
from scanner.holdings import update_holdings


EMAIL_STATE = Path(__file__).parent / "data" / "email_state.json"


def _mood_status(st):
    from scanner import status
    m = (st or {}).get("summary") or {}
    vix = ((st or {}).get("vix") or {}).get("VIX") or {}
    pcr = (st or {}).get("pcr") or {}
    vd, pd_ = (max(vix) if vix else None), (max(pcr) if pcr else None)
    status.record("vix", bool(vd), day=vd, msg=None if vd else "VIX download failed", value=m.get("vix"))
    status.record("pcr", bool(pd_), day=pd_, msg=None if pd_ else "put/call download failed", value=m.get("pcr_total"))


def _emailed():
    try:
        return json.loads(EMAIL_STATE.read_text()).get("last_emailed", "")
    except Exception:
        return ""


def _mood_ready(st, day):
    """True when the market-mood file has VIX and the put/call ratio for `day` (or later)."""
    m = (st or {}).get("summary") or {}
    return (m.get("vix_date") or "") >= day and (m.get("pcr_date") or "") >= day


def _too_early():
    """Automatic runs wait for 4:25 am New York: prices, VIX, put/call and the Zacks download are all in by then,
    and the website + e-mail go out together at ~4:30 am."""
    import os
    from zoneinfo import ZoneInfo
    from datetime import datetime
    if os.environ.get("GITHUB_EVENT_NAME") in ("schedule", "workflow_run"):
        t = datetime.now(ZoneInfo("America/New_York"))
        return t.hour < 4 or (t.hour == 4 and t.minute < 25)
    return False


def main():
    force = "--force" in sys.argv
    no_email = "--no-email" in sys.argv
    if _too_early():
        print("Before 4:25 am New York - the 4:30 am run does everything. Nothing to do.")
        return
    from scanner import status
    client = Massive(base_url=CONFIG["api"]["base_url"],
                     requests_per_minute=CONFIG["api"]["requests_per_minute"])
    try:
        added = update_prices(client)
        if force:
            added += backfill_history(client)
    except Exception as e:
        status.record("massive", False, day=(stored_dates() or [None])[-1] and stored_dates()[-1].isoformat(), msg=str(e)[:160])
        raise
    _sd = stored_dates()
    status.record("massive", True, day=_sd[-1].isoformat() if _sd else None,
                  msg=f"{len(added)} new day(s)" if added else "no new day yet")
    have = stored_dates()
    last_day = have[-1].isoformat() if have else ""
    pending = bool(last_day) and _emailed() < last_day and not no_email   # prices are in, e-mail still waiting
    site_only = not added and not force and "--site" in sys.argv
    if not added and not force and not site_only and not pending:
        print("No new trading day - nothing to do.")
        return
    if pending and not added and not force and not site_only:
        try:                                        # cheap check first: are VIX and put/call in yet?
            from scanner.sentiment import update as update_mood
            st0 = update_mood([d.isoformat() for d in have])
            _mood_status(st0)
        except Exception as e:
            print(f"market mood: {e}")
            st0 = None
        if not _mood_ready(st0, last_day):
            m = (st0 or {}).get("summary") or {}
            print(f"E-mail for {last_day} still waiting: VIX up to {m.get('vix_date')}, put/call up to {m.get('pcr_date')}")
            return
    try:
        update_holdings()                           # S&P 500 / Nasdaq 100 / sector ETF members (once a day)
    except Exception as e:
        print(f"holdings: skipped ({e})")
    def ai_picks(w, ind):
        try:
            from scanner.ai import update as update_ai
            update_ai(w, ind)
        except Exception as e:
            print(f"AI picks: skipped ({e})")

    def mood(w, daily_email=None):
        """Refresh VIX / put-call. A new red alert gets its own e-mail unless today's full e-mail carries it.
        daily_email=None: the full e-mail goes out only if VIX and put/call for the latest price day are in."""
        try:
            from scanner.sentiment import update as update_mood, OUT as MOOD_FILE
            st = update_mood([d.strftime("%Y-%m-%d") for d in w["close"].index])
            _mood_status(st)
            if daily_email is None:
                daily_email = _mood_ready(st, w["close"].index[-1].strftime("%Y-%m-%d"))
            m = st.get("summary") or {}
            red = any(a["level"] == "red" for a in m.get("alerts", [])) or bool(m.get("changed"))
            if red and m.get("alert_key") != st.get("alert_sent"):
                if not daily_email and not no_email:
                    from scanner.report import send_alert
                    send_alert(m)
                st["alert_sent"] = m.get("alert_key")
                MOOD_FILE.write_text(json.dumps(st, separators=(",", ":")))
            return st
        except Exception as e:
            print(f"market mood: skipped ({e})")
            return None
    if site_only:                                   # new Zacks file, same prices: refresh the website only
        w = load_panel()
        mood(w, daily_email=False)
        ind = compute(w)
        zportfolio.update(w, ind)                   # marks to market; buys only on a new price day
        ai_picks(w, ind)
        status.record("site", True, day=w["close"].index[-1].strftime("%Y-%m-%d"))
        build_site(w, ind)
        return
    update_reference(client)

    w = load_panel()
    print(f"loaded {len(w['close'])} days x {w['close'].shape[1]} tickers")
    ind = compute(w)
    result = run_scan(w, ind)
    print(f"{fmt_date(result['date'])}: {len(result['trend'])} in trend, {len(result['breakouts'])} breakouts, "
          f"{len(result['rs_days'])} up-while-SPY-down, {len(result['rs_leaders'])} RS leaders")
    bt = run_backtest(w, ind)
    zp = zportfolio.update(w, ind)
    day = w["close"].index[-1].strftime("%Y-%m-%d")
    md = mood(w, daily_email=False if no_email else (True if force else None))
    send_now = not no_email and (force or (_mood_ready(md, day) and _emailed() < day))
    ai_picks(w, ind)
    status.record("site", True, day=day)
    if not send_now and not no_email:
        m = (md or {}).get("summary") or {}
        status.record("email", False, day=_emailed() or None,
                      msg=f"waiting for VIX / put-call for {day} (VIX to {m.get('vix_date')}, put/call to {m.get('pcr_date')})")
    build_site(w, ind)
    if not send_now and not no_email:
        m = (md or {}).get("summary") or {}
        print(f"E-mail for {day} waits for VIX / put-call (VIX up to {m.get('vix_date')}, put/call up to {m.get('pcr_date')}); "
              "the next scheduled run sends it once both are in")
    if send_now:
        try:
            from scanner.brief import build as build_brief
            brief = build_brief(w, ind, result, zp)
            brief["mood"] = (md or {}).get("summary")
            try:
                from scanner.ai import DIR as AI_DIR
                last = sorted(AI_DIR.glob("????-??-??.json"))[-1]
                brief["ai"] = json.loads(last.read_text())
                sc = sorted(AI_DIR.glob("scores-????-??-??.json"))
                brief["aiscores"] = json.loads(sc[-1].read_text())
                hp = sorted((AI_DIR / "hist").glob("????-??-??.json"))
                brief["aiprev"] = json.loads(hp[-2].read_text()) if len(hp) >= 2 else {}
            except Exception:
                pass
        except Exception as e:                      # the email still goes out without the extras
            print(f"morning brief: skipped ({e})")
            brief = None
        send_email(result, bt, zp, brief)
        EMAIL_STATE.write_text(json.dumps({"last_emailed": max(day, _emailed())}))
        status.record("email", True, day=day, msg="sent")
        site_status = Path(__file__).parent / "site" / "data" / "status.json"
        if site_status.parent.exists():                 # the website is published after this script ends
            site_status.write_text(status.FILE.read_text())


if __name__ == "__main__":
    main()
