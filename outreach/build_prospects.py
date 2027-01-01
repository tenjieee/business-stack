#!/usr/bin/env python3
"""
Build the Cold Email Prospects dataset for The Build Lab.
Merges leads/pool.json (contact basics) + leads/audits.json (problem seen / hook)
into outreach/prospects.json + outreach/prospects.csv with the SOP columns:

  name, business, niche, city, email, website, problem_seen,
  status, first_sent, last_followup, reply_text, reply_interest
  (+ icp_score, hook, source for prioritisation - ignored by engine)

Run from repo root:  python outreach/build_prospects.py
"""
import csv
import json
import os
import re

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")
BAD_TLDS = {"nileshrao", "local", "test", "example", "invalid", "localhost"}
COMMON_TLDS = {"com", "in", "co", "net", "org", "io", "shop", "store", "us", "uk",
               "info", "biz", "me", "ai", "app", "dev", "xyz", "online", "site"}


def email_ok(email):
    if not EMAIL_RE.match(email):
        return False
    tld = email.rsplit(".", 1)[-1].lower()
    if tld in BAD_TLDS:
        return False
    return tld in COMMON_TLDS or email.lower().endswith(".co.in")

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
POOL = os.path.join(REPO, "leads", "pool.json")
AUDITS = os.path.join(REPO, "leads", "audits.json")
OUT_JSON = os.path.join(HERE, "prospects.json")
OUT_CSV = os.path.join(HERE, "prospects.csv")

COLS = ["name", "business", "niche", "city", "email", "website",
        "problem_seen", "status", "first_sent", "last_followup",
        "reply_text", "reply_interest"]


def niche_for(lead):
    src = (lead.get("source") or "").lower()
    if "shopify" in src or "clearpath" in src:
        return "D2C / Shopify e-commerce"
    return "D2C e-commerce"


def main():
    pool = json.load(open(POOL, encoding="utf-8"))
    audits = json.load(open(AUDITS, encoding="utf-8"))
    by_domain = {}
    for a in audits:
        d = (a.get("domain") or "").lower().strip()
        if d:
            by_domain[d] = a

    existing = {}
    if os.path.exists(OUT_JSON):
        for p in json.load(open(OUT_JSON, encoding="utf-8")):
            existing[p.get("email", "").lower()] = p

    rows = []
    seen = set()
    for lead in pool:
        email = (lead.get("email") or "").strip()
        dom = (lead.get("domain") or "").strip().lower()
        if not email or "@" not in email or email.lower() in seen:
            continue
        if not EMAIL_RE.match(email) or not email_ok(email):
            continue
        seen.add(email.lower())
        a = by_domain.get(dom, {})
        prev = existing.get(email.lower(), {})
        row = {
            "name": prev.get("name", ""),           # contact person unknown - never invent
            "business": lead.get("name", "") or dom,
            "niche": niche_for(lead),
            "city": prev.get("city", ""),
            "email": email,
            "website": "https://" + dom if dom else "",
            "problem_seen": (a.get("outreachHook") or "").strip(),
            "status": prev.get("status", "new") or "new",
            "first_sent": prev.get("first_sent", ""),
            "last_followup": prev.get("last_followup", ""),
            "reply_text": prev.get("reply_text", ""),
            "reply_interest": prev.get("reply_interest", ""),
            "icp_score": a.get("icpScore", 0),
            "tier": a.get("icpTier", ""),
            "leak_flags": a.get("leakFlags", []),
            "pitch_angle": a.get("recommendedPitchAngle", ""),
            "source": lead.get("source", ""),
        }
        rows.append(row)

    # highest icp_score first (best problem_seen / pitch angle available)
    rows.sort(key=lambda r: (-(r.get("icp_score") or 0), r.get("business", "")))
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=2, ensure_ascii=False)
    with open(OUT_CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS + ["icp_score", "tier", "leak_flags", "pitch_angle", "source"], extrasaction="ignore")
        w.writeheader()
        for r in rows:
            out = dict(r)
            out["leak_flags"] = ";".join(r.get("leak_flags") or [])
            w.writerow(out)
    print(f"prospects: {len(rows)} rows, {sum(1 for r in rows if r['problem_seen'])} with problem_seen")


if __name__ == "__main__":
    main()
