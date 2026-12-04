"""data/status.json: when each data source was last pulled, whether it worked, and which day it covers.
Shown in the website's top-right "Data" button.

    python -m scanner.status zacks success     (run by the Zacks workflow, success/failure = job status)
"""
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "data" / "status.json"


def now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load():
    try:
        return json.loads(FILE.read_text())
    except Exception:
        return {}


def record(source, ok, day=None, msg=None, **extra):
    st = load()
    prev = st.get(source) or {}
    st[source] = {"at": now(), "ok": bool(ok), "day": day or prev.get("day"), "msg": msg,
                  "last_ok": now() if ok else prev.get("last_ok"), **extra}
    FILE.write_text(json.dumps(st, indent=1))


def zacks_files():
    """Latest file date of each Zacks screen, as YYYY-MM-DD."""
    out = {}
    for f in (ROOT / "data" / "zacks").glob("zacks_*_??-??-????.csv"):
        m = re.match(r"zacks_(\w+?)_(\d\d)-(\d\d)-(\d{4})\.csv", f.name)
        if m:
            d = f"{m[4]}-{m[3]}-{m[2]}"
            out[m[1]] = max(out.get(m[1], ""), d)
    return out


if __name__ == "__main__" and len(sys.argv) >= 3 and sys.argv[1] == "zacks":
    files = zacks_files()
    ok = sys.argv[2] == "success"
    record("zacks", ok, day=min(files.values()) if files else None, files=files,
           msg=None if ok else "download failed - the site keeps using the last good file")
    print("status: zacks", sys.argv[2], files)
