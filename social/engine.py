#!/usr/bin/env python3
"""
Buildlab social auto-publish engine (FREE stack - no paid APIs).

Daily pipeline:
  1. DISCOVER  - newest/rotation content pages (SEO pages, product pages)
  2. GENERATE  - one free-mimo call writes platform-specific posts
                 (X, LinkedIn, Reddit, Threads) + hashtags
  3. QUEUE     - social/queue/<date>.json (status: pending | posted | awaiting-account)
  4. PUBLISH   - post via each platform's FREE API where creds exist in env;
                 platforms without creds are skipped (awaiting-account) so the
                 queue is ready the moment the owner adds accounts.

Run from repo root:  python social/engine.py
"""
import datetime as dt
import hashlib
import hmac
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, REPO)
try:
    from ops.mimo_budget import take as _mimo_take
except Exception:  # noqa: BLE001
    def _mimo_take(n=1):
        return True
QUEUE_DIR = os.path.join(HERE, "queue")
STATE_PATH = os.path.join(HERE, "state.json")

MODEL = "opencode/mimo-v2.6-flash-free"   # free model only (owner directive)
GEN_TIMEOUT_S = 240
MAX_POSTS_PER_RUN = 4

SITE = "https://tenjieee.github.io/business-stack"

# Content rotation: newest HTML pages first, then evergreen product pages.
CONTENT_GLOBS = [
    os.path.join(REPO, "jobs", "seo", "*.html"),
    os.path.join(REPO, "automation", "index.html"),
    os.path.join(REPO, "jobs", "index.html"),
    os.path.join(REPO, "landing", "index.html"),
]

# Evergreen product promos (used when no fresh SEO page exists)
PROMOS = [
    {
        "title": "Job Select - personalized job report",
        "url": f"{SITE}/jobs/index.html",
        "summary": "Qualification batao -> eligible jobs, package, selection chance "
                   "aur interview questions ek report mein. Rs 599 se.",
        "tags": ["jobsearch", "sarkarinaukri", "career"],
    },
    {
        "title": "Automation Audit - Rs 7,500 blueprint",
        "url": f"{SITE}/automation/index.html",
        "summary": "Roz ka manual kaam (WhatsApp follow-up, Excel, invoices) kaise "
                   "automate hoga - ROI table + ready workflow files. 48h delivery.",
        "tags": ["automation", "smallbusiness", "n8n"],
    },
]


def log(msg):
    print(f"[social] {msg}", flush=True)


try:  # Windows console cp1252 crashes on unicode - keep logs safe
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass


def load_state():
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {"posted_urls": [], "last_date": ""}


def save_state(state):
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


def discover_content(state):
    """Fresh SEO pages (last 3 days) not yet used, else rotating promos."""
    import glob
    items = []
    cutoff = time.time() - 3 * 86400
    for pattern in CONTENT_GLOBS:
        for path in sorted(glob.glob(pattern), key=os.path.getmtime, reverse=True):
            if os.path.getmtime(path) < cutoff:
                continue
            rel = os.path.relpath(path, REPO).replace("\\", "/")
            url = f"{SITE}/{rel}"
            if url in state.get("posted_urls", []):
                continue
            try:
                html = open(path, encoding="utf-8", errors="replace").read(4000)
            except OSError:
                continue
            m = re.search(r"<title>([^<]+)</title>", html, re.I)
            title = (m.group(1) if m else os.path.basename(path)).strip()[:90]
            d = re.search(r'name="description" content="([^"]+)"', html, re.I)
            summary = (d.group(1) if d else title)[:200]
            items.append({"title": title, "url": url, "summary": summary, "tags": []})
    # fallback / supplement with promos (rotate by weekday)
    if not items:
        items = [dict(PROMOS[dt.date.today().toordinal() % len(PROMOS)])]
    return items[:MAX_POSTS_PER_RUN]


def build_prompt(items):
    listing = "\n".join(
        f"- {i['title']} | {i['url']} | {i['summary']}" for i in items
    )
    return f"""You are Buildlab's social media writer. For EACH content item below, write platform-specific promotional posts in Hinglish (roman Hindi ok), engaging, NO fake claims, no emojis overload (max 2 per post).

ITEMS:
{listing}

Return ONLY JSON, no fences, exact structure:
{{"posts": [{{"url": "<content url>", "x": "<max 260 chars, hook + link + 1-2 hashtags>", "linkedin": "<300-500 chars, professional tone, ends with link>", "reddit": "<helpful tone, value first, link only at end, <=500 chars>", "threads": "<casual, <=400 chars, link included>"}}]}}

Rules: every post must include its content URL. Reddit post must give genuine value (not pure ad). Use hashtags only on x and threads."""


def run_mimo(prompt):
    if not _mimo_take():
        raise RuntimeError("mimo daily budget reached (ops/mimo_budget) - skipped, retry tomorrow")
    exe = shutil.which("opencode.exe") or shutil.which("opencode.cmd") or shutil.which("opencode") or "opencode"
    proc = subprocess.run(
        [exe, "run", "--archived", "-m", MODEL, prompt],
        capture_output=True, timeout=GEN_TIMEOUT_S,
        cwd=REPO, encoding="utf-8", errors="replace",
    )
    out = (proc.stdout or "").strip()
    if proc.returncode != 0 or len(out) < 50:
        raise RuntimeError(f"mimo rc={proc.returncode} len={len(out)}")
    return out


def generate_posts(items):
    raw = run_mimo(build_prompt(items))
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.M)
    start, end = raw.find("{"), raw.rfind("}")
    data = json.loads(raw[start:end + 1])
    posts = []
    for p in data.get("posts", []):
        if not p.get("url"):
            continue
        posts.append({
            "url": p["url"],
            "x": (p.get("x") or "").strip(),
            "linkedin": (p.get("linkedin") or "").strip(),
            "reddit": (p.get("reddit") or "").strip(),
            "threads": (p.get("threads").strip() if p.get("threads") else ""),
        })
    return posts


# ---------- FREE publishers (skip when creds missing) ----------

def _http_json(url, data=None, headers=None, method=None, timeout=30):
    req = urllib.request.Request(
        url,
        data=json.dumps(data).encode() if isinstance(data, (dict, list)) else data,
        headers={"Content-Type": "application/json", **(headers or {})},
        method=method or ("POST" if data is not None else "GET"),
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read().decode("utf-8", "replace")
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return {"raw": body[:500]}


def _oauth1_header(method, url, ck, cs, at, ats, extra=None):
    """OAuth 1.0a HMAC-SHA1 signing (stdlib only) - for X/Twitter v2."""
    def pct(s):
        return urllib.parse.quote(str(s), safe="~")
    params = dict(extra or {})
    params.update({
        "oauth_consumer_key": ck,
        "oauth_nonce": hashlib.md5(str(time.time()).encode()).hexdigest(),
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": str(int(time.time())),
        "oauth_token": at,
        "oauth_version": "1.0",
    })
    param_str = "&".join(f"{pct(k)}={pct(v)}" for k, v in sorted(params.items()))
    base = "&".join([method.upper(), pct(url), pct(param_str)])
    key = f"{pct(cs)}&{pct(ats)}"
    sig = base64.b64encode(hmac.new(key.encode(), base.encode(), hashlib.sha1).digest()).decode()
    params["oauth_signature"] = sig
    auth = "OAuth " + ", ".join(f'{pct(k)}="{pct(v)}"' for k, v in sorted(params.items()))
    return auth


def env(*names):
    return [os.environ.get(n, "").strip() for n in names]


def pub_x(text):
    ck, cs, at, ats = env("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_SECRET")
    if not all([ck, cs, at, ats]):
        return "awaiting-account", "X creds missing"
    url = "https://api.twitter.com/2/tweets"
    auth = _oauth1_header("POST", url, ck, cs, at, ats)
    res = _http_json(url, {"text": text}, {"Authorization": auth})
    if "data" in res or "id" in res:
        return "posted", res.get("data", {}).get("id", "ok")
    return "failed", str(res)[:200]


def pub_linkedin(text):
    (token,) = env("LINKEDIN_ACCESS_TOKEN")
    if not token:
        return "awaiting-account", "LinkedIn token missing"
    # requires LINKEDIN_PERSON_URN (member id) - post as simple text share
    urn, = env("LINKEDIN_PERSON_URN")
    if not urn:
        return "awaiting-account", "LinkedIn person URN missing"
    res = _http_json(
        "https://api.linkedin.com/rest/posts",
        {
            "author": urn,
            "commentary": text,
            "visibility": "PUBLIC",
            "distribution": "FEED_SHARE",
            "lifecycleState": "PUBLISHED",
            "isReshareDisabled": False,
        },
        {"Authorization": f"Bearer {token}", "X-Restli-Protocol-Version": "2.0.0",
         "LinkedIn-Version": "202601"},
    )
    if res.get("id"):
        return "posted", res["id"]
    return "failed", str(res)[:200]


def pub_reddit(text):
    cid, cs, user, pw = env("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "REDDIT_USERNAME", "REDDIT_PASSWORD")
    if not all([cid, cs, user, pw]):
        return "awaiting-account", "Reddit creds missing"
    # split title (first line or <=100 chars) from body
    lines = text.split("\n")
    title = (lines[0] if lines else "Buildlab")[:100]
    body = "\n".join(lines[1:]) if len(lines) > 1 else text
    tok = _http_json(
        "https://www.reddit.com/api/v1/access_token",
        data=urllib.parse.urlencode({"grant_type": "password", "username": user, "password": pw}).encode(),
        headers={"Authorization": "Basic " + base64.b64encode(f"{cid}:{cs}".encode()).decode(),
                 "Content-Type": "application/x-www-form-urlencoded"},
    ).get("access_token")
    if not tok:
        return "failed", "reddit token failed"
    res = _http_json(
        "https://www.reddit.com/api/submit",
        data=urllib.parse.urlencode({"api_type": "json", "kind": "self", "sr": "india_careers",
                                     "title": title, "text": body}).encode(),
        headers={"Authorization": f"Bearer {tok}",
                 "Content-Type": "application/x-www-form-urlencoded"},
    )
    if res.get("json", {}).get("data", {}).get("id"):
        return "posted", res["json"]["data"]["id"]
    return "failed", str(res)[:200]


def pub_threads(text):
    (token,) = env("THREADS_ACCESS_TOKEN")
    if not token:
        return "awaiting-account", "Threads token missing"
    # two-step: create container -> publish
    c = _http_json(
        "https://graph.threads.net/v1.0/me/threads",
        data=urllib.parse.urlencode({"media_type": "TEXT", "text": text,
                                     "access_token": token}).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    if not c.get("id"):
        return "failed", "container: " + str(c)[:150]
    res = _http_json(
        "https://graph.threads.net/v1.0/me/threads_publish",
        data=urllib.parse.urlencode({"creation_id": c["id"], "access_token": token}).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    if res.get("id"):
        return "posted", res["id"]
    return "failed", str(res)[:150]


PUBLISHERS = {
    "x": pub_x,
    "linkedin": pub_linkedin,
    "reddit": pub_reddit,
    "threads": pub_threads,
}


def main():
    os.makedirs(QUEUE_DIR, exist_ok=True)
    state = load_state()
    today = dt.date.today().isoformat()

    if state.get("last_date") == today:
        log("already ran today - nothing to do")
        return 0

    items = discover_content(state)
    log(f"content selected: {len(items)} item(s)")

    try:
        posts = generate_posts(items)
    except Exception as e:  # noqa: BLE001
        log(f"generation failed: {e}")
        return 1
    log(f"posts generated: {len(posts)}")

    queue_path = os.path.join(QUEUE_DIR, f"{today}.json")
    results = []
    for p in posts:
        entry = {"url": p["url"], "created": today, "platforms": {}}
        for platform, fn in PUBLISHERS.items():
            text = p.get(platform, "")
            if not text:
                entry["platforms"][platform] = {"status": "skipped", "detail": "no text"}
                continue
            try:
                status, detail = fn(text)
            except Exception as e:  # noqa: BLE001
                status, detail = "failed", str(e)[:200]
            entry["platforms"][platform] = {"status": status, "detail": detail, "chars": len(text)}
            log(f"  {platform}: {status} ({detail})")
        results.append(entry)
        state.setdefault("posted_urls", []).append(p["url"])

    with open(queue_path, "w", encoding="utf-8") as f:
        json.dump({"date": today, "entries": results}, f, indent=2, ensure_ascii=False)

    state["last_date"] = today
    state["posted_urls"] = state["posted_urls"][-200:]
    save_state(state)

    posted = sum(1 for e in results for v in e["platforms"].values() if v["status"] == "posted")
    awaiting = sum(1 for e in results for v in e["platforms"].values() if v["status"] == "awaiting-account")
    log(f"done: {posted} posted, {awaiting} awaiting-account, queue -> {queue_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
