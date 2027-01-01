#!/usr/bin/env python3
"""
Shared daily budget for the free mimo model (opencode/mimo-v2.6-flash-free).

Why: the free tier has a daily usage limit shared by every workflow that
calls `opencode run -m opencode/mimo-v2.6-flash-free`. If engines burn
through it, the Cloud Agent (and paid order builds) fail with
"Free usage limit reached".

How it works: every engine calls take() right before each mimo call.
The counter lives in ops/mimo-usage.json (committed by the workflows so
all engines share one number for the day).

Priority when the budget is tight:
  1. orders build (customer already paid)
  2. audit-engine (customer already paid)
  3. SEO / social (growth - can wait a day)

Env: MIMO_DAILY_CAP overrides the default cap (default 15 calls/day -
leaves headroom for the Cloud Agent's own mimo usage).
"""
import datetime as dt
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
USAGE_PATH = os.path.join(HERE, "mimo-usage.json")
DEFAULT_CAP = 15


def _today():
    return dt.date.today().isoformat()


def _load():
    if os.path.exists(USAGE_PATH):
        try:
            with open(USAGE_PATH, encoding="utf-8") as f:
                return json.load(f)
        except Exception:  # noqa: BLE001
            pass
    return {"date": _today(), "used": 0}


def _save(d):
    try:
        with open(USAGE_PATH, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=2)
    except OSError:
        pass


def cap():
    try:
        return int(os.environ.get("MIMO_DAILY_CAP", "") or DEFAULT_CAP)
    except ValueError:
        return DEFAULT_CAP


def used():
    d = _load()
    if d.get("date") != _today():
        return 0
    return int(d.get("used", 0))


def remaining():
    return max(0, cap() - used())


def take(n=1):
    """Reserve n mimo calls. Returns True if allowed, False if budget spent."""
    d = _load()
    if d.get("date") != _today():
        d = {"date": _today(), "used": 0}
    if int(d.get("used", 0)) + n > cap():
        return False
    d["used"] = int(d.get("used", 0)) + n
    _save(d)
    return True


def status():
    return {"date": _today(), "used": used(), "cap": cap(), "remaining": remaining()}


if __name__ == "__main__":
    print(json.dumps(status(), indent=2))
