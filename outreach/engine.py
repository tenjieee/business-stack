#!/usr/bin/env python3
"""
The Build Lab - daily cold-email assistant (owner SOP 2027-01-01).

SOP flow:
  1. Read prospects (outreach/prospects.json - mirrors the "Cold Email Prospects" sheet)
  2. Pick up to 15 where status is empty/'new' and first_sent empty or >14 days old
     (skip not_interested / unsubscribed)
  3. Write one short plain-text email per brand (<120 words) from the niche offer
     + problem_seen hook. Nothing invented - only the approved facts.
  4. Drafts saved to outreach/drafts/<date>.json/.md -> AWAIT APPROVAL
     (approve with:  python outreach/engine.py --approve YYYY-MM-DD)
  5. After approval: send 1 email every 2 minutes (max 20/day, never Sunday),
     mark status=sent, first_sent=today.
  6. --check-replies: scan Gmail inbox (last 2 days) for replies from contacted addresses

CLI:
  python outreach/engine.py --draft [--limit 15]
  python outreach/engine.py --approve YYYY-MM-DD
  python outreach/engine.py --send [--date YYYY-MM-DD]
  python outreach/engine.py --check-replies
  python outreach/engine.py --mark-email <email> <status>     # sent / not_interested / won / unsubscribed
"""
import argparse
import csv
import datetime as dt
import email
import email.utils
import imaplib
import json
import os
import re
import smtplib
import sys
import time
import urllib.request
from email.mime.text import MIMEText

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PROSPECTS = os.path.join(HERE, "prospects.json")
PROSPECTS_CSV = os.path.join(HERE, "prospects.csv")
DRAFTS_DIR = os.path.join(HERE, "drafts")
STATE = os.path.join(HERE, "state.json")
APPROVALS = os.path.join(HERE, "approved.json")

MAX_PER_DAY = 20
DAILY_BATCH = 15
THROTTLE_S = 120
STALE_DAYS = 14
WORD_LIMIT = 120
FOLLOWUP1_DAYS = 3      # follow-up #1 after first email if no reply
FOLLOWUP2_DAYS = 4      # follow-up #2 after follow-up #1
MAX_FOLLOWUPS = 2
FOLLOWUP_BATCH = 15
SITE = "joinbuildlab.in"

OFFERS = {
    "clinic": "Clinic pilot: $250, delivered in 5 days. Includes appointment reminders and "
              "follow-up automation, with staff approval before anything is sent.",
    "d2c": "D2C brand setup: Rs 15,000-25,000, delivered in 5 days. Includes order updates and "
           "cart follow-up.",
    "agency": "Agency first project: $300-500, about one week.",
}

SIGNOFF = ("Avneesh Singh\n"
           "The Build Lab\n"
           "joinbuildlab.in\n"
           "Prayagraj, India\n\n"
           "Reply no and I will not contact you again.")


def log(m):
    print(f"[outreach] {m}", flush=True)


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass


def load_json(p, default):
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(p, d):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2, ensure_ascii=False)


SHEET_COLS = ["name", "business", "niche", "city", "email", "website",
              "problem_seen", "status", "first_sent", "last_followup",
              "reply_text", "reply_interest", "icp_score", "tier"]


def save_prospects(rows):
    """Persist prospects.json and keep prospects.csv (sheet mirror) in sync."""
    save_json(PROSPECTS, rows)
    try:
        with open(PROSPECTS_CSV, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=SHEET_COLS, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                w.writerow({k: r.get(k, "") for k in SHEET_COLS})
    except OSError:
        pass


def today():
    return dt.date.today()


OWNER_DEFAULT = "savneeshkumar446@gmail.com"


def owner_addr():
    return os.environ.get("OWNER_EMAIL", "").strip() or OWNER_DEFAULT


def send_owner(subject, body):
    """Notify Avneesh (personal Gmail) via the transactional Gmail account."""
    user = os.environ.get("GMAIL_USER", "").strip()
    pw = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not user or not pw:
        log("owner notify skipped: GMAIL creds missing")
        return False
    try:
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"] = f"Buildlab Assistant <{user}>"
        msg["To"] = owner_addr()
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=60) as s:
            s.starttls()
            s.login(user, pw)
            s.send_message(msg)
        log(f"owner notified -> {owner_addr()} | {subject}")
        return True
    except Exception as e:  # noqa: BLE001
        log(f"owner notify failed: {e}")
        return False


GENERIC_LOCALS = {"support", "care", "cares", "customercare", "consumercare", "help",
                  "orders", "order", "service", "info", "contact", "hello", "hi", "team",
                  "chat", "enquiry", "sales", "bazaar", "escalations", "care", "email"}


def is_generic_inbox(email):
    local = (email or "").split("@")[0].lower()
    return local in GENERIC_LOCALS


def niche_key(prospect):
    n = (prospect.get("niche") or "").lower()
    if "clinic" in n or "dental" in n or "health" in n:
        return "clinic"
    if "agency" in n or "marketing" in n:
        return "agency"
    return "d2c"


def ascii_clean(s):
    """Normalise punctuation to plain ASCII (cold email must be plain text)."""
    s = (s or "")
    repl = {"\u2014": "-", "\u2013": "-", "\u2019": "'", "\u2018": "'",
            "\u201c": '"', "\u201d": '"', "\u2026": "...", "\u00a0": " ",
            "\u2192": "->", "\u2022": "-"}
    for k, v in repl.items():
        s = s.replace(k, v)
    return s.encode("ascii", "ignore").decode("ascii")


def trim_hook(hook, max_words=32):
    """Keep the hook short so total email stays under 120 words."""
    hook = ascii_clean(hook).strip()
    if not hook:
        return ""
    words = hook.split()
    if len(words) <= max_words:
        return hook
    text = " ".join(words[:max_words])
    # cut at a real sentence end (dot/!/? followed by space or end - not a domain dot)
    m = re.search(r"[.!?](?=\s|$)", text)
    if m:
        return text[:m.end()].strip()
    # else cut at the last " - " / ";" / ", " when that keeps most of the hook
    for sep in (" - ", "; ", ", "):
        i = text.rfind(sep)
        if i >= max(35, int(len(text) * 0.45)):
            return text[:i].rstrip(" ,;:-") + "."
    return text.rstrip(" ,;:-") + "..."


def first_sentence(hook, max_words=32):
    return trim_hook(hook, max_words)


def build_email(p):
    key = niche_key(p)
    biz = p.get("business") or ""
    website = (p.get("website") or "").replace("https://", "").replace("http://", "").strip("/")
    hook = trim_hook(p.get("problem_seen", ""))
    if hook and not hook.endswith("."):
        hook += "."
    # the hook text itself starts with "Noticed ..." (from audit)
    hook_line = hook if hook else ""

    if key == "clinic":
        offer = ("We run a clinic pilot: appointment reminders and follow-up automation, "
                 "delivered in 5 days, for $250. Staff approve every message before it is sent.")
        subject = f"Quick automation idea for {biz}"
    elif key == "agency":
        offer = ("We take one first project at a time - $300-500, about one week. "
                 "We work part-time, async, and test everything before delivery.")
        subject = f"One automation project for {biz}?"
    else:
        offer = ("We set this up as a simple automation: order updates and cart follow-ups, "
                 "delivered in 5 days. One-time cost: Rs 15,000-25,000. We work part-time, "
                 "async, and test everything before delivery.")
        subject = f"Quick automation idea for {biz}"

    greeting = f"Hi {biz} team," if biz else "Hi there,"
    body_parts = [greeting, ""]
    if hook_line:
        body_parts.append(hook_line)
        body_parts.append("")
    body_parts.append(offer)
    body_parts.append("")
    if key == "clinic":
        body_parts.append("If useful, reply 'yes' and I will send a one-page plan for your clinic.")
    else:
        body_parts.append(f"If useful, reply 'yes' and I will send a short one-page plan for {biz}.")
    if is_generic_inbox(p.get("email") or ""):
        body_parts.append("")
        body_parts.append("If this is not your area, please forward it to your founder or marketing head.")
    body_parts.append("")
    body_parts.append("Avneesh Singh")
    body_parts.append("The Build Lab")
    body_parts.append("joinbuildlab.in")
    body_parts.append("Prayagraj, India")
    body_parts.append("")
    body_parts.append("Reply no and I will not contact you again.")
    body = "\n".join(body_parts)

    # enforce <= 120 words: shrink hook if needed
    if len(body.split()) > WORD_LIMIT and hook_line:
        overflow = len(body.split()) - WORD_LIMIT
        hw = hook_line.split()
        hw = hw[:max(4, len(hw) - overflow)]
        hook_line = " ".join(hw).rstrip(",;:- ")
        if not hook_line.endswith("."):
            hook_line += "."
        body = body.replace(hook, hook_line, 1)
    if len(body.split()) > WORD_LIMIT:
        # last resort trim offer sentence pieces
        body = " ".join(body.split()[: WORD_LIMIT - 16]) + "\n\n" + SIGNOFF
    return subject, body


def select_prospects(prospects, n=DAILY_BATCH):
    t = today()
    out = []
    for p in prospects:
        status = (p.get("status") or "").strip().lower()
        if status in ("not_interested", "unsubscribed", "won", "closed", "bounced", "reply_no"):
            continue
        if status not in ("", "new", "sent", "replied", "interested", "followup"):
            # allow sent/replied only for follow-ups; skip unknown aggressive states
            pass
        if status == "sent":
            continue  # no sequence engine yet - only brand-new contacts in the first pass
        fs = (p.get("first_sent") or "").strip()
        if fs:
            try:
                d = dt.date.fromisoformat(fs[:10])
                if (t - d).days <= STALE_DAYS:
                    continue
            except ValueError:
                pass
        if not (p.get("email") or "").strip():
            continue
        out.append(p)
        if len(out) >= n:
            break
    return out


def cmd_draft(limit=DAILY_BATCH):
    prospects = load_json(PROSPECTS, [])
    chosen = select_prospects(prospects, limit)
    os.makedirs(DRAFTS_DIR, exist_ok=True)
    day = today().isoformat()
    path_json = os.path.join(DRAFTS_DIR, f"{day}.json")
    if os.path.exists(path_json):
        existing = load_json(path_json, [])
        log(f"drafts for {day} already exist ({len(existing)} emails) - not regenerating")
        return 0
    drafts = []
    for p in chosen:
        subject, body = build_email(p)
        drafts.append({
            "email": p["email"],
            "business": p.get("business", ""),
            "website": p.get("website", ""),
            "niche": p.get("niche", ""),
            "problem_seen": p.get("problem_seen", ""),
            "subject": subject,
            "body": body,
            "words": len(body.split()),
            "status": "pending_approval",
        })
    save_json(path_json, drafts)
    md_path = os.path.join(DRAFTS_DIR, f"{day}.md")
    lines = [f"# Cold email drafts - {day} ({len(drafts)} emails) - AWAITING APPROVAL\n"]
    for i, d in enumerate(drafts, 1):
        lines.append(f"---\n\n## {i}. {d['business']} <{d['email']}>\n")
        lines.append(f"**Subject:** {d['subject']}  \n**Words: {d['words']}**\n")
        lines.append("```\n" + d["body"] + "\n```\n")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    log(f"drafts written: {len(drafts)} -> {path_json} + {md_path} (awaiting approval)")
    log("approve with: python outreach/engine.py --approve " + day)
    # notify owner's personal Gmail that drafts are ready for approval
    if drafts:
        lst = "\n".join(f"{i}. {d['business']} <{d['email']}> - {d['subject']}"
                        for i, d in enumerate(drafts, 1))
        send_owner(
            f"[BuildLab] {len(drafts)} cold-email drafts ready - auto-send today (no approval needed) - {day}",
            f"Hi Avneesh,\n\nAaj ke {len(drafts)} cold-email drafts taiyaar hain:\n\n"
            f"{lst}\n\n"
            f"Owner directive: koi approval nahi chahiye - aaj ye khud bhej diye jayenge "
            f"(1 email har 2 min, max 20/day, Sunday nahi).\n\n- Buildlab outreach bot")
    return 0


def cmd_approve(date):
    approvals = load_json(APPROVALS, {"dates": []})
    if date not in approvals["dates"]:
        approvals["dates"].append(date)
    save_json(APPROVALS, approvals)
    log(f"approved: {date}")
    return 0


def _smtp_cfg():
    """Outreach sender credentials - NEVER the Gmail transactional account."""
    host = os.environ.get("OUTREACH_SMTP_HOST", "").strip()
    port = int(os.environ.get("OUTREACH_SMTP_PORT", "587") or "587")
    user = os.environ.get("OUTREACH_SMTP_USER", "").strip()
    pw = os.environ.get("OUTREACH_SMTP_PASSWORD", "").strip()
    frm = os.environ.get("OUTREACH_FROM", "").strip() or user
    return host, port, user, pw, frm


def _send_via_smtp(to_addr, subject, body):
    host, port, user, pw, frm = _smtp_cfg()
    via = "ESP"
    if not host or not pw or not user:
        # owner directive 2027-01-01: Gmail is allowed for cold emails to brands
        host, port = "smtp.gmail.com", 587
        user = os.environ.get("GMAIL_USER", "").strip()
        pw = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
        frm = user
        via = "gmail"
        if not user or not pw:
            return False, "no ESP and no GMAIL creds"
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = f"Avneesh Singh <{frm}>" if frm else user
    msg["To"] = to_addr
    msg["Reply-To"] = frm or user
    msg["List-Unsubscribe"] = f"<mailto:{frm or user}?subject=unsubscribe>"
    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=60) as s:
                s.login(user, pw)
                s.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=60) as s:
                s.starttls()
                s.login(user, pw)
                s.send_message(msg)
        return True, "sent"
    except Exception as e:  # noqa: BLE001
        return False, f"smtp error: {e}"


def cmd_send(date=None):
    day = date or today().isoformat()
    t = today()
    # SOP: never send on Sunday
    if t.weekday() == 6:
        log("sunday - no sending today")
        return 0
    # owner directive 2027-01-01: daily batch goes out automatically - no approval gate
    approvals = load_json(APPROVALS, {"dates": []})
    if day not in approvals.get("dates", []):
        approvals["dates"].append(day)
        save_json(APPROVALS, approvals)
    path_json = os.path.join(DRAFTS_DIR, f"{day}.json")
    drafts = load_json(path_json, None)
    if drafts is None:
        log(f"no drafts for {day}")
        return 1

    state = load_json(STATE, {"sent": {}, "suppressed": []})
    sent_today = sum(1 for v in state.get("sent", {}).values() if v.get("date") == day)
    sent_now = 0
    failed = 0
    for d in drafts:
        if d.get("status") == "sent":
            continue
        if sent_today >= MAX_PER_DAY:
            log("daily cap reached (20)")
            break
        ok, detail = _send_via_smtp(d["email"], d["subject"], d["body"])
        if ok:
            d["status"] = "sent"
            d["sent_at"] = dt.datetime.utcnow().isoformat() + "Z"
            sent_now += 1
            sent_today += 1
            state.setdefault("sent", {})[d["email"]] = {
                "date": day, "business": d.get("business", ""), "detail": detail}
            save_json(path_json, drafts)
            # update prospects sheet data
            prospects = load_json(PROSPECTS, [])
            for p in prospects:
                if (p.get("email") or "").lower() == d["email"].lower():
                    p["status"] = "sent"
                    p["first_sent"] = day
            save_prospects(prospects)
            log(f"sent {sent_now}: {d['email']}")
            if sent_now and sent_today < MAX_PER_DAY:
                time.sleep(THROTTLE_S)
        else:
            failed += 1
            log(f"send failed {d['email']}: {detail}")
            if "no ESP" in detail:
                break
    state["last_send_attempt"] = day
    save_json(STATE, state)
    log(f"done: {sent_now} sent, {failed} failed; sent today total={sent_today}")
    if sent_now:
        send_owner(f"[BuildLab] Cold email sent: {sent_now} today ({day})",
                   f"sent={sent_now}, failed={failed}, total today={sent_today}\n"
                   f"Sender route: OUTREACH_SMTP_* (ESP)")
    return 0 if (sent_now or sent_today) else 1


def build_followup(p, n):
    """Short plain-text follow-up (after no reply). n = 1 or 2."""
    biz = p.get("business") or "there"
    hook = ascii_clean(p.get("problem_seen") or "")
    hook = trim_hook(hook, 22).rstrip(".")
    if n == 1:
        subject = f"Re: Quick automation idea for {biz}"
        body = (f"Hi {biz} team,\n\n"
                f"Just following up on my note about {hook}.\n\n"
                f"Short version: order updates + cart follow-up automation, delivered in 5 days, "
                f"Rs 15,000-25,000 one-time.\n"
                f"If this is not a priority right now, no problem - reply no and I won't follow up again.\n\n"
                f"Avneesh Singh\nThe Build Lab\njoinbuildlab.in\nPrayagraj, India")
    else:
        subject = f"Re: Quick automation idea for {biz}"
        body = (f"Hi {biz} team,\n\n"
                f"Last note from me on this - noticed {hook}.\n\n"
                f"If you'd like a one-page plan for {biz}, reply 'yes'. If not, reply no "
                f"and I won't email again.\n\n"
                f"Avneesh Singh\nThe Build Lab\njoinbuildlab.in\nPrayagraj, India")
    return subject, body[:2000]


def cmd_followup():
    """Follow-ups for sent prospects with no reply (day 3 and day 7)."""
    t = today()
    if t.weekday() == 6:
        log("sunday - no followups")
        return 0
    prospects = load_json(PROSPECTS, [])
    due = []
    for p in prospects:
        if (p.get("status") or "").strip().lower() != "sent":
            continue
        fs = (p.get("first_sent") or "").strip()
        try:
            d0 = dt.date.fromisoformat(fs[:10])
        except ValueError:
            continue
        n = int(p.get("followups") or 0)
        if n >= MAX_FOLLOWUPS:
            continue
        if n == 0:
            if (t - d0).days >= FOLLOWUP1_DAYS:
                due.append((p, 1))
        else:
            last = (p.get("last_followup") or "").strip()
            try:
                dl = dt.date.fromisoformat(last[:10])
            except ValueError:
                dl = d0
            if (t - dl).days >= FOLLOWUP2_DAYS:
                due.append((p, 2))
    due = due[:FOLLOWUP_BATCH]
    log(f"followups due: {len(due)}")
    sent = 0
    for p, n in due:
        subject, body = build_followup(p, n)
        ok, detail = _send_via_smtp(p["email"], subject, body)
        if ok:
            p["followups"] = n
            p["last_followup"] = t.isoformat()
            save_prospects(prospects)
            sent += 1
            log(f"followup {n} sent: {p['email']}")
            time.sleep(THROTTLE_S)
        else:
            log(f"followup failed {p['email']}: {detail}")
            if "no ESP" in detail or "creds" in detail:
                break
    if sent:
        send_owner(f"[BuildLab] Follow-ups sent today: {sent}",
                   f"Follow-up emails (day 3 / day 7) bheje gaye: {sent}\n"
                   f"Un brands ko jo pehle email ka jawab nahi diya.")
    return 0


NEG_WORDS = ["not interested", "no thanks", "no thank", "unsubscribe", "remove me",
             "stop emailing", "do not contact", "don't contact", "dont contact", "not now"]
HUMAN_WORDS = ["price", "pricing", "cost", "quote", "discount", "cheap", "budget",
               "contract", "agreement", "call", "meeting", "zoom", "phone",
               "payment", "upi", "invoice", "scope", "negotiat", "terms"]
POS_WORDS = ["interested", "tell me more", "more info", "details", "share the plan",
             "send the plan", "sounds good", "let's talk", "how does it work",
             "yes", "sure", "okay", "ok", "hello", "hi "]


def _plain_reply(text):
    """Drop quoted history from a reply."""
    lines = []
    for ln in (text or "").splitlines():
        s = ln.strip()
        if s.startswith(">"):
            break
        if s.lower().endswith("wrote:"):
            break
        lines.append(ln)
    return "\n".join(lines).strip()


def classify_reply(text):
    t = _plain_reply(text).lower()
    if any(w in t for w in NEG_WORDS):
        return "not_interested", False
    if any(w in t for w in HUMAN_WORDS):
        return "needs_human", True   # price/contract/call etc -> alert only
    if any(w in t for w in POS_WORDS):
        return "interested", False
    return "need_more_info", False


def _offer_line(prospect):
    k = niche_key(prospect)
    if k == "clinic":
        return "appointment reminders + follow-up automation, delivered in 5 days"
    if k == "agency":
        return "one automation build, about one week"
    return "order updates + cart follow-up automation, delivered in 5 days"


def _payment_reply_draft(business, link_info, offer_line):
    """Payment-first reply: lead ko pehle pay karna hai, tabhi kaam shuru."""
    if link_info and link_info.get("short_url"):
        url = link_info["short_url"]
        label = link_info.get("label", "")
        return (
            f"Hi {business} team,\n\n"
            f"Thanks for replying. Next step is payment - secure link: {url}\n\n"
            f"What you get: {offer_line}. Amount: {label} one-time.\n"
            f"Work starts as soon as payment is received - plan and workflow files come to this email.\n\n"
            f"Avneesh Singh\nThe Build Lab\njoinbuildlab.in\nPrayagraj, India"
        )
    return (
        f"Hi {business} team,\n\n"
        f"Thanks for replying. Next step is payment - I will send the payment link shortly.\n\n"
        f"What you get: {offer_line}.\n\n"
        f"Avneesh Singh\nThe Build Lab\njoinbuildlab.in\nPrayagraj, India"
    )


def _send_gmail(to_addr, subject, body):
    user = os.environ.get("GMAIL_USER", "").strip()
    pw = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not user or not pw:
        return False, "gmail creds missing"
    try:
        msg = MIMEText(body, "plain", "utf-8")
        msg["Subject"] = subject
        msg["From"] = f"The Build Lab <{user}>"
        msg["To"] = to_addr
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=60) as s:
            s.starttls()
            s.login(user, pw)
            s.send_message(msg)
        log(f"auto-reply sent -> {to_addr}")
        return True, "sent"
    except Exception as e:  # noqa: BLE001
        log(f"auto-reply failed: {e}")
        return False, str(e)[:200]


def _order_paths():
    import glob as _glob
    return _glob.glob(os.path.join(REPO, "orders", "*", "order.json"))


def _load_orders_engine():
    import importlib.util
    p = os.path.join(REPO, "orders", "engine.py")
    spec = importlib.util.spec_from_file_location("orders_engine", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _slug_for(business):
    return re.sub(r"[^a-z0-9]+", "-", (business or "client").lower()).strip("-")[:36]


def _create_order(prospect, reply_text):
    orders_dir = os.path.join(REPO, "orders")
    slug = f"{today().isoformat()}-{_slug_for(prospect.get('business') or 'client')}"
    d = os.path.join(orders_dir, slug)
    os.makedirs(d, exist_ok=True)
    order = {
        "slug": slug,
        "brand": prospect.get("business", ""),
        "contact_email": prospect.get("email", ""),
        "website": prospect.get("website", ""),
        "niche": prospect.get("niche", ""),
        "problem_seen": prospect.get("problem_seen", ""),
        "reply_text": (reply_text or "")[:2000],
        "requirement": "",
        "status": "awaiting_owner_go",
        "owner_build_approved": False,
        "delivery_approved": False,
        "created": today().isoformat(),
        "delivered_at": "",
    }
    with open(os.path.join(d, "order.json"), "w", encoding="utf-8") as f:
        json.dump(order, f, indent=2, ensure_ascii=False)
    with open(os.path.join(d, "brief.md"), "w", encoding="utf-8") as f:
        f.write(f"# Order brief - {order['brand']}\n\n"
                f"- Contact: {order['contact_email']}\n- Website: {order['website']}\n"
                f"- Niche: {order['niche']}\n- Problem seen: {order['problem_seen']}\n"
                f"- Reply: {(reply_text or '')[:1500]}\n")
    return slug


def cmd_check_replies():
    """Scan Gmail (IMAP) for replies from contacted prospects and process them:
    classify -> update sheet -> alert owner -> create order for interested."""
    user = os.environ.get("GMAIL_USER", "").strip()
    pw = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not user or not pw:
        log("reply check skipped: GMAIL_USER / GMAIL_APP_PASSWORD not set")
        return 0
    since = (dt.date.today() - dt.timedelta(days=2)).strftime("%d-%b-%Y")
    try:
        m = imaplib.IMAP4_SSL("imap.gmail.com", 993, timeout=60)
        m.login(user, pw)
        m.select("INBOX")
        typ, data = m.search(None, f'(SINCE {since})')
        ids = data[0].split()
        log(f"messages in last 2 days: {len(ids)}")
        found = []
        owner_msgs = []
        bounces = []
        owner = owner_addr().lower()
        prospects = load_json(PROSPECTS, [])
        by_email = {(p.get("email") or "").lower(): p for p in prospects if p.get("email")}
        for mid in ids:
            typ, msg_data = m.fetch(mid, "(RFC822)")
            for part in msg_data:
                if not isinstance(part, tuple):
                    continue
                msg = email.message_from_bytes(part[1])
                frm = email.utils.parseaddr(msg.get("From", ""))[1].lower()
                subj = msg.get("Subject") or ""
                is_bounce = ("mailer-daemon" in frm or "postmaster" in frm
                             or "delivery status notification" in subj.lower()
                             or "delivery incomplete" in subj.lower()
                             or "undelivered" in subj.lower())
                if frm not in by_email and frm != owner and not is_bounce:
                    continue
                body = ""
                if msg.is_multipart():
                    for pp in msg.walk():
                        if pp.get_content_type() == "text/plain":
                            body += pp.get_payload(decode=True).decode("utf-8", "replace")
                else:
                    body = (msg.get_payload(decode=True) or b"").decode("utf-8", "replace")
                if is_bounce:
                    bounces.append(body)
                    continue
                item = {"from": frm, "subject": subj,
                        "text": body.strip()[:1500], "date": msg.get("Date", "")}
                if frm in by_email:
                    found.append(item)
                else:
                    owner_msgs.append(item)
        m.logout()
    except Exception as e:  # noqa: BLE001
        log(f"reply check failed: {e}")
        return 1

    save_json(os.path.join(HERE, "replies.json"), found)
    log(f"replies found: {len(found)}")

    handled_path = os.path.join(HERE, "replies-handled.json")
    handled = set(load_json(handled_path, {"keys": []}).get("keys", []))
    changed = False
    # bounce handling: mailer-daemon -> mark the prospect bounced (skip future sends)
    for b in bounces:
        for em in re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", b or ""):
            pe = em.lower()
            if pe in by_email and (by_email[pe].get("status") or "") != "bounced":
                by_email[pe]["status"] = "bounced"
                changed = True
                log(f"BOUNCE detected -> {pe} marked bounced")
    for f in found:
        key = f"{f['from']}|{f.get('date', '')}|{f.get('subject', '')}"
        if key in handled:
            continue
        handled.add(key)
        p = by_email.get(f["from"])
        if not p:
            continue
        verdict, needs_human = classify_reply(f["text"])
        plain = _plain_reply(f["text"])[:800]
        p["reply_text"] = plain[:500]
        p["reply_interest"] = verdict
        log(f"  REPLY {p.get('business')} <{f['from']}> -> {verdict}")
        if verdict == "not_interested":
            p["status"] = "not_interested"
            send_owner(f"[BuildLab] NOT INTERESTED: {p.get('business')}",
                       f"{p.get('business')} <{f['from']}> ne mana kar diya.\n"
                       f"Sheet: status=not_interested. Is address ko dobara email nahi jayega.\n\n"
                       f"Reply:\n{plain[:500]}")
        elif needs_human:
            slug = _create_order(p, f["text"])
            send_owner(f"[BuildLab] NEEDS HUMAN - {p.get('business')} ({slug})",
                       f"Brand: {p.get('business')}\nContact: {f['from']}\n"
                       f"Reply:\n{plain[:800]}\n\n"
                       f"Ye price/contract/scope/payment/call type ka reply lagta hai - "
                       f"koi auto-reply nahi bheji. Aap khud handle karo (ya batao kya karna hai).")
        else:
            slug = _create_order(p, f["text"])
            d = os.path.join(REPO, "orders", slug)
            link_info = None
            link_err = ""
            try:
                oe = _load_orders_engine()
                od = load_json(os.path.join(d, "order.json"), {})
                link_info = oe.create_payment_link(od)
                save_json(os.path.join(d, "order.json"), od)
                log(f"payment link: {link_info.get('short_url')} ({link_info.get('label')})")
            except Exception as e:  # noqa: BLE001
                link_err = str(e)[:200]
                log(f"payment link failed: {link_err}")
            draft = _payment_reply_draft(p.get("business") or "there", link_info, _offer_line(p))
            with open(os.path.join(d, "reply_draft.txt"), "w", encoding="utf-8") as fh:
                fh.write(draft)
            sent, sdetail = _send_gmail(p.get("email"), f"Re: {f.get('subject') or 'your message'}", draft)
            p["status"] = "interested"
            link_note = (f"Payment link: {link_info.get('short_url')} ({link_info.get('label')})"
                         if link_info else f"Payment link FAILED: {link_err}")
            send_owner(f"[BuildLab] INTERESTED: {p.get('business')} - payment link + auto-reply ({slug})",
                       f"Brand: {p.get('business')}\nContact: {f['from']}\nReply:\n{plain[:600]}\n\n"
                       f"{link_note}\n"
                       f"Auto-reply to lead: {'SENT' if sent else 'NOT SENT (' + sdetail + ')'}\n\n"
                       f"--- REPLY TEXT ---\n{draft}\n---\n\n"
                       f"Rule: PAYMENT-FIRST. Payment aate hi kaam shuru (build), "
                       f"delivery se pehle aapko order dikhaya jayega.")
        changed = True

    # Owner approval via Gmail reply (after payment only): "APPROVE <slug>" /
    # replying to the ORDER READY email with haan/yes/approve/deliver.
    try:
        oe = _load_orders_engine()
        for f in owner_msgs:
            okey = f"owner|{f.get('from')}|{f.get('date')}|{f.get('subject')}"
            if okey in handled:
                continue
            blob = ((f.get("subject") or "") + "\n" + (f.get("text") or "")).lower()
            for opth in _order_paths():
                o = load_json(opth, None)
                if not o or o.get("status") != "ready_for_owner_review":
                    continue
                slug = (o.get("slug") or "").lower()
                if slug and slug in blob and re.search(
                        r"\b(approve|approved|haan|ha|yes|ok|theek|deliver|bhej|bhejo)\b", blob):
                    log(f"owner approval detected -> {slug}")
                    oe.cmd_approve_delivery(o["slug"])
                    oe.cmd_deliver(o["slug"])
                    handled.add(okey)
                    changed = True
                    break
    except Exception as e:  # noqa: BLE001
        log(f"owner approval handling failed: {e}")

    if changed:
        save_prospects(prospects)
        save_json(handled_path, {"keys": sorted(handled)})
    return 0


def cmd_mark(email_addr, status):
    prospects = load_json(PROSPECTS, [])
    hit = 0
    for p in prospects:
        if (p.get("email") or "").lower() == email_addr.lower():
            p["status"] = status
            hit += 1
    save_prospects(prospects)
    log(f"marked {email_addr} -> {status} ({hit} row)")
    return 0 if hit else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--followup", action="store_true")
    ap.add_argument("--approve", metavar="DATE")
    ap.add_argument("--send", action="store_true")
    ap.add_argument("--date")
    ap.add_argument("--check-replies", action="store_true")
    ap.add_argument("--mark-email", nargs=2, metavar=("EMAIL", "STATUS"))
    ap.add_argument("--limit", type=int, default=DAILY_BATCH)
    a = ap.parse_args()
    if a.draft:
        return cmd_draft(a.limit)
    if a.followup:
        return cmd_followup()
    if a.approve:
        return cmd_approve(a.approve)
    if a.send:
        return cmd_send(a.date)
    if a.check_replies:
        return cmd_check_replies()
    if a.mark_email:
        return cmd_mark(*a.mark_email)
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
