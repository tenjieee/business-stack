#!/usr/bin/env python3
"""
Free email enrichment for cold-outreach leads.

Problem: pool/audit emails are support@ / care@ / customercare@ - support
inboxes don't buy. We want business / founder-level contacts.

Method (100% free, plain HTTP - no paid API, no mimo):
  for each lead's store, fetch the homepage + contact/about/privacy/terms/
  grievance pages, pull every public email + the text around it, score them
  (business@ / founder name / grievance-officer > info@/hello@ > support@)
  and save the best contact email back into outreach/prospects.json.

Run:  python outreach/enrich.py [--limit N] [--only-new]
"""
import argparse
import concurrent.futures as cf
import json
import os
import re
import ssl
import sys
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PROSPECTS = os.path.join(HERE, "prospects.json")

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
BAD_LOCAL = {"no-reply", "noreply", "noreply", "mailer-daemon", "postmaster", "abuse",
             "dmarc", "spf", "privacy", "webmaster", "example"}
BAD_DOMAINS = {"example.com", "sentry.io", "wixpress.com", "google.com", "facebook.com",
               "instagram.com", "cloudflare.com", "shopify.com", "myshopify.com"}
# context words that indicate a decision-maker / business contact
CTX_BOOST = {
    "founder": 4, "co-founder": 4, "cofounder": 4, "owner": 4, "ceo": 4, "director": 3,
    "business": 3, "partnership": 3, "partners": 3, "wholesale": 3, "bulk": 2, "sales": 2,
    "corporate": 2, "grievance": 2, "marketing": 2, "brand": 2, "press": 1, "media": 1,
}
PREFIX_SCORE = {
    "business": 6, "sales": 6, "partnership": 6, "partners": 6, "wholesale": 5,
    "bulk": 5, "corporate": 5, "corporate.sales": 6, "founder": 7, "cofounder": 7,
    "ceo": 7, "director": 6, "owner": 6, "admin": 4,
    "info": 4, "hello": 4, "hi": 4, "contact": 4, "team": 3, "reach": 3, "care": 2,
    "support": 1, "help": 2, "orders": 1, "order": 1, "service": 2, "customercare": 2,
    "consumercare": 2, "careers": 1, "hr": 1, "jobs": 1,
}
PAGES = ["/pages/contact", "/pages/contact-us", "/pages/about", "/pages/about-us",
         "/pages/our-story", "/policies/privacy-policy", "/pages/privacy-policy",
         "/pages/grievance", "/pages/grievance-redressal",
         "/policies/terms-of-service", "/pages/terms-of-service",
         "/pages/refund-policy", "/pages/shipping-policy"]

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/122.0 Safari/537.36"}
SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE


def log(m):
    print(f"[enrich] {m}", flush=True)


def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=12, context=SSL_CTX) as r:
        raw = r.read(400_000)
    return raw.decode("utf-8", "replace")


def domain_of(website):
    w = (website or "").strip()
    if not w:
        return ""
    if "://" not in w:
        w = "https://" + w
    h = urllib.parse.urlparse(w).hostname or ""
    return h.lower().lstrip("/")


def emails_with_context(text):
    out = []
    for m in EMAIL_RE.finditer(text):
        em = m.group(0).lower().strip(".")
        lo = max(0, m.start() - 90)
        ctx = text[lo:m.end() + 90]
        ctx = re.sub(r"\s+", " ", ctx)
        out.append((em, ctx.lower()))
    return out


def score_email(email, ctx, current_domain):
    local, _, dom = email.partition("@")
    if not dom or any(b in dom for b in BAD_DOMAINS):
        return -1
    if local in BAD_LOCAL or len(local) > 40:
        return -1
    if "u003e" in local or "\\u" in local:
        return -1
    s = PREFIX_SCORE.get(local, 2)
    for k, v in CTX_BOOST.items():
        if k in ctx:
            s += v
    # personal-looking firstname@ / firstname.lastname@ on company domain
    if re.fullmatch(r"[a-z]+(?:[._-][a-z]+)?", local) and local not in PREFIX_SCORE and dom == current_domain:
        s += 4
    # free-mail domains (gmail/yahoo) can be the founder in small D2C brands
    if dom in ("gmail.com", "yahoo.com", "outlook.com", "rediffmail.com"):
        s += 3
    if dom == current_domain:
        s += 1
    return s


def candidate_urls(domain, home_html):
    base = f"https://{domain}"
    urls = []
    for p in PAGES:
        urls.append(base + p)
    # also find contact/about/grievance links in the homepage
    for m in re.finditer(r'href=["\']([^"\']+)["\']', home_html or "", flags=re.I):
        href = m.group(1)
        if re.search(r"contact|about|grievance|privacy|terms|support|policies", href, flags=re.I):
            full = urllib.parse.urljoin(base + "/", href)
            host = (urllib.parse.urlparse(full).hostname or "").lower()
            if host == domain or host.endswith("." + domain):
                urls.append(full)
    # dedupe, keep order
    seen = set(); out = []
    for u in urls:
        if u not in seen:
            seen.add(u); out.append(u)
    return out[:10]


def enrich_one(p):
    dom = domain_of(p.get("website"))
    if not dom:
        return p.get("email"), [], p.get("email"), "no-domain"
    best = {"email": "", "score": -1, "ctx": ""}
    try:
        home = fetch(f"https://{dom}")
    except Exception:  # noqa: BLE001
        try:
            home = fetch(f"https://www.{dom}")
        except Exception:  # noqa: BLE001
            return p.get("email"), [], p.get("email"), "fetch-failed"
    all_e = {}
    for em, ctx in emails_with_context(home):
        sc = score_email(em, ctx, dom)
        if sc > all_e.get(em, (-1, ""))[0]:
            all_e[em] = (sc, ctx[:200])
    urls = candidate_urls(dom, home)
    for u in urls[1:]:
        try:
            t = fetch(u)
        except Exception:  # noqa: BLE001
            continue
        for em, ctx in emails_with_context(t):
            sc = score_email(em, ctx, dom)
            if sc > all_e.get(em, (-1, ""))[0]:
                all_e[em] = (sc, ctx[:200])
    ranked = sorted(all_e.items(), key=lambda kv: -kv[1][0])
    if ranked:
        best["email"], (best["score"], best["ctx"]) = ranked[0][0], ranked[0][1]
    return best["email"] or p.get("email"), [e for e, _ in ranked[:6]], best["email"], (best.get("ctx") or "")[:200]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only-new", action="store_true")
    args = ap.parse_args()
    prospects = json.load(open(PROSPECTS, encoding="utf-8"))
    todo_idx = [i for i, p in enumerate(prospects)
                if (not args.only_new or (p.get("status") or "new") in ("new", ""))
                and not p.get("enriched")]
    if args.limit:
        todo_idx = todo_idx[:args.limit]
    log(f"enriching {len(todo_idx)} prospects (threads=16)")
    changed = 0
    with cf.ThreadPoolExecutor(max_workers=16) as ex:
        futs = {ex.submit(enrich_one, prospects[i]): i for i in todo_idx}
        done = 0
        for fut in cf.as_completed(futs):
            i = futs[fut]
            done += 1
            try:
                best_email, alt, raw_best, ctx = fut.result()
            except Exception as e:  # noqa: BLE001
                log(f"ERR {prospects[i].get('business')}: {e}")
                continue
            p = prospects[i]
            p["enriched"] = True
            p["alt_emails"] = alt
            p["best_email_found"] = raw_best or ""
            p["best_email_ctx"] = ctx or ""
            cur = (p.get("email") or "").lower()
            if raw_best and raw_best.lower() != cur and (p.get("status") or "new") in ("new", ""):
                # upgrade the contact email (old kept in alt)
                if cur and cur not in alt:
                    alt.append(cur)
                p["email"] = raw_best.lower()
                changed += 1
            if done % 20 == 0:
                log(f"progress {done}/{len(todo_idx)} (upgraded {changed})")
    with open(PROSPECTS, "w", encoding="utf-8") as f:
        json.dump(prospects, f, indent=2, ensure_ascii=False)
    log(f"done: {len(todo_idx)} enriched, {changed} emails upgraded to better contacts")


if __name__ == "__main__":
    main()
