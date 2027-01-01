#!/usr/bin/env python3
"""
Buildlab watchdog - 'set and forget' guard.

Daily: checks every critical workflow's latest run.
  - failure  -> try ONE automatic re-run via GitHub API (self-heal)
  - missing  -> alert
  - all ok   -> silent (no owner email = everything is fine!)

Owner email only when something is actually wrong (or an auto-retry was fired).
"""
import json
import os
import smtplib
import sys
import urllib.request
from datetime import datetime, timezone
from email.mime.text import MIMEText

REPO = os.environ.get("GITHUB_REPOSITORY", "tenjieee/business-stack")
TOKEN = os.environ.get("AGENT_PAT", "") or os.environ.get("GITHUB_TOKEN", "")
OWNER = os.environ.get("OWNER_EMAIL", "").strip() or "savneeshkumar446@gmail.com"

CRITICAL = [
    "Job Select Report Engine", "outreach", "outreach-replies", "seo-factory",
    "audit-engine", "orders", "Buildlab Cloud Agent", "social-engine",
]


def log(m):
    print(f"[watchdog] {m}", flush=True)


def api(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"https://api.github.com/repos/{REPO}{path}",
        data=data, method=method,
        headers={"Authorization": f"token {TOKEN}",
                 "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read().decode("utf-8", "replace")
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return {"raw": body[:300]}


def send_owner(subject, body):
    user = os.environ.get("GMAIL_USER", "").strip()
    pw = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not user or not pw:
        log("owner email skipped: GMAIL creds missing")
        return
    try:
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"] = f"Buildlab Watchdog <{user}>"
        msg["To"] = OWNER
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=60) as s:
            s.starttls()
            s.login(user, pw)
            s.send_message(msg)
        log(f"owner notified: {subject}")
    except Exception as e:  # noqa: BLE001
        log(f"owner notify failed: {e}")


def main():
    if not TOKEN:
        log("no GitHub token - cannot check")
        return 1
    try:
        wfs = api("GET", "/actions/workflows?per_page=100").get("workflows", [])
    except Exception as e:  # noqa: BLE001
        log(f"workflow list failed: {e}")
        return 1
    by_name = {(w.get("name") or "").strip(): w for w in wfs}

    ok, failed, missing, retried, stale = [], [], [], [], []
    for name in CRITICAL:
        w = by_name.get(name)
        if not w:
            missing.append(name)
            continue
        try:
            runs = api("GET", f"/actions/workflows/{w['id']}/runs?per_page=3").get("workflow_runs", [])
        except Exception as e:  # noqa: BLE001
            log(f"{name}: runs fetch failed: {e}")
            continue
        if not runs:
            missing.append(name)
            continue
        latest = runs[0]
        st, conc = latest.get("status"), latest.get("conclusion")
        age_h = 999.0
        try:
            created = datetime.fromisoformat(str(latest.get("created_at", "")).replace("Z", "+00:00"))
            age_h = (datetime.now(timezone.utc) - created).total_seconds() / 3600
        except Exception:  # noqa: BLE001
            pass
        if conc == "success" or st in ("in_progress", "queued"):
            ok.append(f"{name} ({conc or st})")
        elif conc == "failure" and age_h <= 36:
            failed.append(f"{name} (run {latest.get('id')})")
            try:
                api("POST", f"/actions/runs/{latest.get('id')}/rerun", {})
                retried.append(name)
                log(f"{name}: auto-rerun triggered for run {latest.get('id')}")
            except Exception as e:  # noqa: BLE001
                log(f"{name}: rerun failed: {e}")
        elif conc == "failure":
            stale.append(f"{name} (last run {age_h:.0f}h old)")
        else:
            ok.append(f"{name} ({conc or st})")

    log(f"ok={len(ok)} failed={len(failed)} missing={len(missing)} retried={len(retried)} stale={len(stale)}")
    if failed or missing or stale:
        lines = []
        if failed:
            lines.append("FAILED: " + ", ".join(failed))
        if missing:
            lines.append("NO RUNS FOUND: " + ", ".join(missing))
        if stale:
            lines.append("OLD FAILURES (ignored, no recent run): " + ", ".join(stale))
        if retried:
            lines.append("Auto-retry fired for: " + ", ".join(retried))
        lines.append("")
        lines.append("OK: " + ", ".join(ok))
        send_owner("[BuildLab] WATCHDOG - kuch garbar hai (details andar)",
                   "\n".join(lines) + "\n\n— Buildlab watchdog (auto)")
    else:
        log("all critical workflows healthy - staying silent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
