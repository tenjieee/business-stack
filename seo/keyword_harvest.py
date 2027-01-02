#!/usr/bin/env python3
"""
Buildlab keyword harvester — keeps the SEO factory fed with REAL demand.

Why: seo/engine.py pops keywords from the front of seo/keywords.json at
3 pages/day. A static queue dries out in ~2 weeks, and static keywords are
our guesses, not what people actually type. This automation harvests Google
autocomplete suggestions (free, public endpoint, no key, no account) for a
seed list of job/calary/exam queries and prepends the fresh ones to the
queue so tomorrow's seo-factory run builds pages people are literally
searching for.

Rules: Python stdlib only, ZERO mimo calls, ZERO spend, only writes
seo/keywords.json + seo/harvest-state.json (never touches other engines).

Run:  python seo/keyword_harvest.py [--dry-run] [--limit N]
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
QUEUE_PATH = os.path.join(HERE, "keywords.json")
STATE_PATH = os.path.join(HERE, "harvest-state.json")
DONE_PATH = os.path.join(REPO, "seo", "state.json")

# Seeds = demand patterns around our money keywords (autocomplete prefix queries).
SEEDS = [
    "salary in hand",
    "ssc cgl salary in hand",
    "ssc cgl eligibility",
    "ibps clerk salary in hand",
    "sbi po salary in hand",
    "rrb ntpc salary in hand",
    "railway group d salary in hand",
    "ssc chsl salary in hand",
    "upsc after btech",
    "govt job vs private job",
    "best government exams after graduation",
    "which exam after graduation",
    "bank job salary in hand",
    "ssc gd constable salary",
    "delhi police salary in hand",
    "lic aao salary",
    "rbi grade b salary in hand",
    "state psc salary after selection",
    "teacher salary in hand bihar",
    "assistant professor salary india",
    "private job after btech salary",
    "government job age limit after graduation",
]

# Suggestions that never become pages (navigation / irrelevant / off-topic).
BAD_TOKENS = (
    "youtube", "video", "pdf", "download", "login", "app", "apk",
    "2019", "2020", "2021", "2022", "2023", "2024", "2025", "2026",
    "uk", "usa", "canada", "australia", "pakistan", "bangladesh",
    "quiz", "song", "lyrics", "images", "photos",
)
MAX_NEW_PER_RUN = 12
SLEEP_S = 0.35
AC_URL = "https://suggestqueries.google.com/complete/search?client=firefox&q="
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"


def log(msg):
    print(f"[keyword-harvest] {msg}")


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")


def fetch_suggestions(seed):
    url = AC_URL + urllib.parse.quote(seed)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as resp:
        payload = json.loads(resp.read().decode("utf-8", "replace"))
    return payload[1] if isinstance(payload, list) and len(payload) > 1 else []


# A suggestion only earns a page slot if it is specific: it names an exam /
# board / organisation, OR it is a long-tail (4+ words) question-style query.
EXAM_TOKENS = (
    "ssc", "ibps", "sbi", "rrb", "railway", "upsc", "lic", "rbi", "nabard",
    "bpsc", "uppsc", "hpsc", "mpsc", "ssc cgl", "ssc chsl", "ssc gd",
    "constable", "po ", "clerk", "mts", "group d", "ntpc", "assistant",
    "teacher", "ias", "ips", "engineer", "graduate", "btech", "12th pass",
    "after btech", "after graduation", "pension", "da ", "hra", "7th cpc",
    "pay commission", "interview", "admit card", "result", "syllabus",
    "exam pattern", "age limit",
)


def is_clean(s):
    low = s.lower().strip()
    if not (8 <= len(low) <= 70):
        return False
    if any(b in low for b in BAD_TOKENS):
        return False
    if not any(ch.isalpha() for ch in low):
        return False
    words = low.split()
    SPECIFIC = ("calculator", "vs ", "after ", "per month", "2027", "2028",
                "eligibility", "which", "how ", "why ", "difference",
                "in hindi", "for 12th", "after 5 years", "after selection")
    specific = (
        any(t in low for t in EXAM_TOKENS)
        or any(t in low for t in SPECIFIC)
        or len(words) >= 6
    )
    return specific


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="print, don't write")
    ap.add_argument("--limit", type=int, default=MAX_NEW_PER_RUN)
    args = ap.parse_args()

    queue = load_json(QUEUE_PATH, [])
    if not isinstance(queue, list):
        log("keywords.json is not a list — aborting")
        return 1
    seen = set(x.strip().lower() for x in queue if isinstance(x, str))
    # never re-queue a keyword we already built a page for
    done = load_json(DONE_PATH, {})
    for slug in done.get("done", []) if isinstance(done, dict) else []:
        seen.add(slug.replace("-", " ").lower())

    fresh = []
    errors = 0
    for seed in SEEDS:
        if len(fresh) >= args.limit:
            break
        try:
            sugs = fetch_suggestions(seed)
        except Exception as e:  # noqa: BLE001
            errors += 1
            log(f"fetch failed for '{seed}': {e}")
            continue
        for s in sugs:
            if len(fresh) >= args.limit:
                break
            s = (s or "").strip()
            if not is_clean(s):
                continue
            key = s.lower()
            if key in seen:
                continue
            # suggestion must actually relate to its seed (same core tokens)
            if seed.split()[0].lower() not in key and not any(
                t in key for t in ("salary", "exam", "job", "eligibility", "after")
            ):
                continue
            seen.add(key)
            fresh.append(s)

    if args.dry_run:
        log(f"dry-run: {len(fresh)} fresh suggestions, queue untouched")
        for s in fresh:
            print("  +", s)
        return 0

    if fresh:
        # prepend: seo/engine.py pops from the front
        queue = fresh + queue
        save_json(QUEUE_PATH, queue)

    today = dt.date.today().isoformat()
    state = load_json(STATE_PATH, {})
    runs = state.get("runs", [])
    runs.append({"date": today, "added": len(fresh), "errors": errors})
    save_json(STATE_PATH, {"runs": runs[-30:], "last_run": today,
                           "queue_size": len(queue)})

    log(f"added {len(fresh)} keywords (errors {errors}); queue now {len(queue)}")
    for s in fresh:
        print("  +", s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
