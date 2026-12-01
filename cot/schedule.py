"""COT release calendar: US federal holidays and the expected next release.

CFTC rule of thumb (matches its published 2026 calendar):
  * positions as of Tuesday, released Friday 3:30 pm New York time;
  * if a federal holiday falls on the Wednesday, Thursday or Friday of that week, the release moves to the
    next business day after the Friday (usually Monday) - e.g. Veterans Day Wed 11-Nov-26 -> Mon 16-Nov-26,
    Thanksgiving -> Mon 30-Nov-26, Christmas Fri 25-Dec-26 -> Mon 28-Dec-26;
  * if the Tuesday itself is a holiday, Monday's positions are used.
After the CFTC switches to two reports a week (announced 27-Oct-26 "by the end of 2026"):
  * Monday positions -> Wednesday release, Wednesday positions -> Friday release.
The switch is detected automatically when a Monday or Wednesday "as of" date shows up in the data.
"""
import datetime as dt


def _nth(year, month, weekday, n):
    d = dt.date(year, month, 1)
    d += dt.timedelta(days=(weekday - d.weekday()) % 7)
    return d + dt.timedelta(weeks=n - 1)


def _last(year, month, weekday):
    d = dt.date(year, month + 1, 1) - dt.timedelta(days=1) if month < 12 else dt.date(year, 12, 31)
    return d - dt.timedelta(days=(d.weekday() - weekday) % 7)


def _observed(d):
    return d - dt.timedelta(days=1) if d.weekday() == 5 else d + dt.timedelta(days=1) if d.weekday() == 6 else d


def federal_holidays(year):
    h = {
        _observed(dt.date(year, 1, 1)): "New Year's Day",
        _nth(year, 1, 0, 3): "Martin Luther King Jr. Day",
        _nth(year, 2, 0, 3): "Presidents' Day",
        _last(year, 5, 0): "Memorial Day",
        _observed(dt.date(year, 6, 19)): "Juneteenth",
        _observed(dt.date(year, 7, 4)): "Independence Day",
        _nth(year, 9, 0, 1): "Labor Day",
        _nth(year, 10, 0, 2): "Columbus Day",
        _observed(dt.date(year, 11, 11)): "Veterans Day",
        _nth(year, 11, 3, 4): "Thanksgiving",
        _observed(dt.date(year, 12, 25)): "Christmas Day",
    }
    nxt = _observed(dt.date(year + 1, 1, 1))          # 1-Jan on a Saturday is observed on 31-Dec
    if nxt.year == year:
        h[nxt] = "New Year's Day"
    return h


def holiday(d):
    return federal_holidays(d.year).get(d)


def _business_after(d):
    d += dt.timedelta(days=1)
    while d.weekday() >= 5 or holiday(d):
        d += dt.timedelta(days=1)
    return d


def release_for(asof: dt.date, twice_weekly=False):
    """Expected (release date, note) for a report with positions as of `asof`."""
    if twice_weekly and asof.weekday() == 0:                  # Monday data -> Wednesday
        rel = asof + dt.timedelta(days=2)
        if holiday(rel) or holiday(asof + dt.timedelta(days=1)):
            return _business_after(rel), "delayed by a federal holiday"
        return rel, ""
    fri = asof + dt.timedelta(days=(4 - asof.weekday()) % 7)
    hol = [holiday(asof + dt.timedelta(days=k)) for k in range(1, (fri - asof).days + 1)]
    hol = [x for x in hol if x]
    if hol:
        return _business_after(fri), f"delayed by {hol[0]}"
    return fri, ""


def next_releases(last_asof: dt.date, twice_weekly: bool, today: dt.date, n=4):
    """The next n expected releases after the latest report we have."""
    out, d = [], last_asof
    while len(out) < n:
        if twice_weekly:
            d = d + dt.timedelta(days=2 if d.weekday() == 0 else 5)      # Mon -> Wed -> Mon ...
        else:
            d = d + dt.timedelta(days=7)
        asof = d
        if not twice_weekly and holiday(asof):                          # Tuesday holiday -> Monday data
            asof = asof - dt.timedelta(days=1)
        rel, note = release_for(asof, twice_weekly)
        if rel >= today - dt.timedelta(days=7):
            out.append({"asof": asof.isoformat(), "release": rel.isoformat(), "note": note,
                        "release_time": "3:30 pm New York"})
    return out
