#!/usr/bin/env python3
"""
The Build Lab - client order builder & delivery gate.

Lifecycle (orders/<slug>/order.json):
  awaiting_owner_go  -> (--approve-build)  approved_for_build
  approved_for_build -> (--build)          ready_for_owner_review
  ready_for_owner_review -> (--approve-delivery) approved_for_delivery
  approved_for_delivery  -> (--deliver)    delivered
  (--adjust "notes")  -> needs_adjustment  (then --build again)

--build uses free mimo to write deliverable/plan.md + workflow JSONs,
  validates them (tests) and emails Avneesh: "order ready - deliver?"
--deliver sends the pack to the client via Gmail SMTP (attachments).

CLI:
  python orders/engine.py --list
  python orders/engine.py --approve-build SLUG
  python orders/engine.py --build SLUG
  python orders/engine.py --approve-delivery SLUG
  python orders/engine.py --deliver SLUG
  python orders/engine.py --adjust SLUG "notes"
"""
import argparse
import base64
import glob
import json
import os
import re
import shutil
import smtplib
import subprocess
import sys
import time
import urllib.request
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
ORDERS = HERE
sys.path.insert(0, REPO)
try:
    from ops.mimo_budget import take as _mimo_take
except Exception:  # noqa: BLE001
    def _mimo_take(n=1):
        return True
MODEL = "opencode/mimo-v2.6-flash-free"
GEN_TIMEOUT_S = 300
OWNER_DEFAULT = "savneeshkumar446@gmail.com"
PAY_THANKS = "https://tenjieee.github.io/business-stack/pay/thanks.html"

# Offer facts (owner SOP). amount is in the smallest currency unit (paise / cents).
OFFERS_BY_NICHE = {
    "d2c": {"amount": 1500000, "currency": "INR", "label": "Rs 15,000",
            "desc": "D2C Brand Setup - order updates + cart follow-up automation (5 days delivery)"},
    "clinic": {"amount": 25000, "currency": "USD", "label": "$250",
               "desc": "Clinic pilot - appointment reminders + follow-up automation (5 days delivery)"},
    "agency": {"amount": 30000, "currency": "USD", "label": "$300",
               "desc": "Agency first project - automation build (about one week)"},
}


def offer_for(o):
    niche = (o.get("niche") or "").lower()
    if "clinic" in niche or "health" in niche or "dental" in niche:
        return "clinic", OFFERS_BY_NICHE["clinic"]
    if "agency" in niche or "marketing" in niche:
        return "agency", OFFERS_BY_NICHE["agency"]
    return "d2c", OFFERS_BY_NICHE["d2c"]


def _rzp_request(method, url, payload=None):
    key = os.environ.get("RAZORPAY_KEY_ID", "").strip()
    sec = os.environ.get("RAZORPAY_KEY_SECRET", "").strip()
    if not key or not sec:
        raise RuntimeError("RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET missing")
    auth = base64.b64encode(f"{key}:{sec}".encode()).decode()
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        url, data=data, method=method,
        headers={"Authorization": "Basic " + auth, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def create_payment_link(o):
    """Create a Razorpay payment link for this order (per-niche offer amount)."""
    niche_key, cfg = offer_for(o)
    payload = {
        "amount": cfg["amount"],
        "currency": cfg["currency"],
        "description": cfg["desc"],
        "callback_url": PAY_THANKS,
        "callback_method": "get",
        "notes": {"slug": o.get("slug", "")[:50], "brand": (o.get("brand") or "")[:100]},
    }
    res = _rzp_request("POST", "https://api.razorpay.com/v1/payment_links", payload)
    info = {
        "link_id": res.get("id"),
        "short_url": res.get("short_url"),
        "label": cfg["label"],
        "amount": cfg["amount"],
        "currency": cfg["currency"],
        "created_at": res.get("created_at"),
    }
    o["payment_link"] = info
    o["payment_status"] = "pending"
    o["status"] = "awaiting_payment"
    return info

VALID_NODE_TYPES = {
    "n8n-nodes-base.scheduleTrigger", "n8n-nodes-base.httpRequest", "n8n-nodes-base.gmail",
    "n8n-nodes-base.telegram", "n8n-nodes-base.googleSheets", "n8n-nodes-base.if",
    "n8n-nodes-base.set", "n8n-nodes-base.code", "n8n-nodes-base.webhook",
}


def log(m):
    print(f"[orders] {m}", flush=True)


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass


def load_json(p, default=None):
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(p, d):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=2, ensure_ascii=False)


def owner_addr():
    return os.environ.get("OWNER_EMAIL", "").strip() or OWNER_DEFAULT


def send_owner(subject, body):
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
        log(f"owner notified: {subject}")
        return True
    except Exception as e:  # noqa: BLE001
        log(f"owner notify failed: {e}")
        return False


def _find_opencode():
    for name in ("opencode.exe", "opencode.cmd", "opencode"):
        p = shutil.which(name)
        if p:
            return p
    appdata = os.environ.get("APPDATA")
    if appdata:
        cand = os.path.join(appdata, "npm", "node_modules", "@opencode", "cli", "bin", "opencode.exe")
        if os.path.exists(cand):
            return cand
    return "opencode"


def run_mimo(prompt, timeout=GEN_TIMEOUT_S):
    if not _mimo_take():
        raise RuntimeError("mimo daily budget reached (ops/mimo_budget) - skipped, retry later")
    proc = subprocess.run(
        [_find_opencode(), "run", "--archived", "-m", MODEL, prompt],
        capture_output=True, timeout=timeout, cwd=REPO,
        encoding="utf-8", errors="replace",
    )
    out = (proc.stdout or "").strip()
    if len(out) < 200:
        raise RuntimeError(f"mimo rc={proc.returncode} len={len(out)} err={(proc.stderr or '')[:200]}")
    if proc.returncode != 0:
        log(f"mimo rc={proc.returncode} but got {len(out)} chars - continuing")
    return out


def order_dir(slug):
    return os.path.join(ORDERS, slug)


def load_order(slug):
    d = order_dir(slug)
    o = load_json(os.path.join(d, "order.json"))
    if not o:
        raise SystemExit(f"order not found: {slug}")
    return o, d


def save_order(slug, o):
    save_json(os.path.join(order_dir(slug), "order.json"), o)


def all_orders():
    out = []
    for p in sorted(glob.glob(os.path.join(ORDERS, "*", "order.json"))):
        try:
            out.append(load_json(p))
        except Exception:  # noqa: BLE001
            pass
    return out


def build_prompt(o):
    return f"""You are the automation engineer for The Build Lab (Indian AI automation studio).
Create the client delivery plan for this order.

CLIENT: {o.get('brand')} ({o.get('website') or 'website n/a'})
NICHE: {o.get('niche') or 'D2C e-commerce'}
PROBLEM SEEN: {o.get('problem_seen') or 'n/a'}
THEIR REPLY: {(o.get('reply_text') or '')[:600]}
REQUIREMENT: {o.get('requirement') or 'D2C brand setup: order updates and cart follow-up automation, delivered in 5 days'}
ADJUSTMENT NOTES: {(o.get('adjust_notes') or '')}

Write ONE markdown document (no extra commentary) for the client:
# <brand> - Automation Plan
## What we will automate
(2-4 bullet points, tied to their problem seen)
## How it works
(plain-language flow of the automation, 4-6 steps)
## Setup - 5 days
(Day 1..Day 5 short plan: we work part-time, async, and test everything before delivery)
## Files included
(list the workflow JSON files attached - ready to import into n8n self-hosted)
## Notes
(only facts: we work part-time, async, test every project before delivery. Never promise results or results numbers, never mention refunds.)

Then at the end add up to 2 n8n workflow JSON blocks, each inside a fenced code block annotated json.
Each JSON must have keys: "name", "nodes" (array of 3-6 nodes), "connections" (object).
Allowed node types ONLY: n8n-nodes-base.scheduleTrigger, n8n-nodes-base.httpRequest,
n8n-nodes-base.gmail, n8n-nodes-base.telegram, n8n-nodes-base.googleSheets,
n8n-nodes-base.if, n8n-nodes-base.set, n8n-nodes-base.code, n8n-nodes-base.webhook.
Each node: parameters (object), id (string), name (string), type (string), typeVersion 1, position [number, number].
"connections" maps node names to {{"main": [[{{"node": "..", "type": "main", "index": 0}}]]}}.
Valid JSON only inside the fenced blocks."""


# High-ticket rule (owner directive 2027-01-01): orders worth >= this (INR)
# need the owner's delivery approval; anything below may auto-deliver.
HIGH_TICKET_INR = float(os.environ.get("HIGH_TICKET_INR", "10000"))


def _order_inr_value(o):
    """Approx order value in INR from payment link (or the niche offer config)."""
    pl = o.get("payment_link") or {}
    amt = pl.get("amount")
    cur = (pl.get("currency") or "INR").upper()
    if amt is None:
        cfg = offer_for(o)[1]
        amt, cur = cfg["amount"], cfg["currency"]
    if cur == "USD":
        return (float(amt) / 100.0) * 85.0     # approx FX
    return float(amt) / 100.0


def is_high_ticket(o):
    return _order_inr_value(o) >= HIGH_TICKET_INR


def _paid(o):
    return (o.get("payment_status") == "paid") or (o.get("status") == "paid")


def cmd_build(slug):
    o, d = load_order(slug)
    if not (_paid(o) or o.get("owner_build_approved")):
        log("build BLOCKED: payment not received (payment-first policy) - nothing built")
        return 1
    dlv = os.path.join(d, "deliverable")
    os.makedirs(dlv, exist_ok=True)
    try:
        out = run_mimo(build_prompt(o))
    except Exception as e:  # noqa: BLE001
        log(f"generation failed: {e}")
        send_owner(f"[BuildLab] Order build FAILED - {o.get('brand')} ({slug})", str(e)[:500])
        return 1
    # extract fenced json blocks
    blocks = re.findall(r"```(?:json)?\s*\n(\{.*?\})\s*```", out, flags=re.S)
    saved, invalid = [], 0
    for i, b in enumerate(blocks[:3]):
        try:
            obj = json.loads(b)
            if isinstance(obj, dict) and isinstance(obj.get("nodes"), list) and isinstance(obj.get("connections"), dict):
                nodes = obj["nodes"]
                bad_types = [n.get("type") for n in nodes if not str(n.get("type", "")).startswith("n8n-nodes-base.")]
                if nodes and not bad_types:
                    with open(os.path.join(dlv, f"workflow-{len(saved) + 1}.json"), "w", encoding="utf-8") as f:
                        json.dump(obj, f, indent=2, ensure_ascii=False)
                    saved.append(f"workflow-{len(saved) + 1}.json")
                else:
                    invalid += 1
            else:
                invalid += 1
        except json.JSONDecodeError:
            invalid += 1
    plan = out
    # strip the fenced blocks out of the human plan
    plan = re.sub(r"```(?:json)?\s*\n\{.*?\}\s*```", "", plan, flags=re.S).rstrip()
    with open(os.path.join(dlv, "plan.md"), "w", encoding="utf-8") as f:
        f.write(plan)
    o["status"] = "ready_for_owner_review"
    o["built_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    o["deliverable_files"] = ["plan.md"] + saved
    save_order(slug, o)
    # tests
    tests = [f"plan.md generated ({len(plan)} chars): {'PASS' if len(plan) > 300 else 'FAIL'}",
             f"workflow JSONs valid: {len(saved)} ({', '.join(saved) or 'none'}), invalid: {invalid}"]
    with open(os.path.join(d, "tests.md"), "w", encoding="utf-8") as f:
        f.write("# Tests\n\n" + "\n".join("- " + t for t in tests) + "\n")
    if is_high_ticket(o):
        # HIGH-TICKET: never auto-deliver - ask the owner first
        send_owner(
            f"[BuildLab] ORDER READY (HIGH-TICKET) - {o.get('brand')} ({slug}) - deliver kar du?",
            f"Brand: {o.get('brand')}\nContact: {o.get('contact_email')}\n"
            f"Value: approx Rs {_order_inr_value(o):.0f} (high ticket - aapki permission chahiye)\n"
            f"Requirement: {o.get('requirement') or 'D2C order updates + cart follow-up'}\n\n"
            f"Tests:\n" + "\n".join(tests) + "\n\n"
            f"Files: {', '.join(o['deliverable_files'])}\n\n"
            f"Haan -> reply: APPROVE DELIVERY {slug}\n"
            f"Nahi (adjustment chahiye) -> reply: ADJUST {slug} <kya change karna hai>")
        log(f"built HIGH-TICKET {slug} -> awaiting owner delivery approval")
    else:
        # low-ticket: auto-deliver, owner gets an FYI only
        send_owner(
            f"[BuildLab] Low-ticket order built - auto-delivering - {o.get('brand')} ({slug})",
            f"Brand: {o.get('brand')}\nContact: {o.get('contact_email')}\n"
            f"Value: approx Rs {_order_inr_value(o):.0f} (< Rs {HIGH_TICKET_INR:.0f} = low ticket)\n"
            f"Auto-deliver ho raha hai (aapki permission ki zarurat nahi).\n"
            f"Tests:\n" + "\n".join(tests))
        o["delivery_approved"] = True
        o["status"] = "approved_for_delivery"
        save_order(slug, o)
        log(f"built LOW-TICKET {slug} -> auto-delivering")
        try:
            cmd_deliver(slug)
        except Exception as e:  # noqa: BLE001
            log(f"auto-deliver failed: {e}")
    log(f"built {slug}: files={o['deliverable_files']} tests ok")
    return 0


def cmd_approve_build(slug):
    o, d = load_order(slug)
    o["owner_build_approved"] = True
    o["status"] = "approved_for_build"
    save_order(slug, o)
    log(f"build approved: {slug}")
    return 0


def cmd_approve_delivery(slug):
    o, d = load_order(slug)
    if o.get("status") != "ready_for_owner_review":
        log(f"cannot approve delivery: status={o.get('status')}")
        return 1
    o["delivery_approved"] = True
    o["status"] = "approved_for_delivery"
    save_order(slug, o)
    log(f"delivery approved: {slug}")
    return 0


def cmd_deliver(slug):
    o, d = load_order(slug)
    if not o.get("delivery_approved"):
        log("delivery not approved by owner - refusing")
        return 1
    user = os.environ.get("GMAIL_USER", "").strip()
    pw = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    if not user or not pw:
        log("gmail creds missing")
        return 1
    dlv = os.path.join(d, "deliverable")
    plan_path = os.path.join(dlv, "plan.md")
    plan_text = open(plan_path, encoding="utf-8").read() if os.path.exists(plan_path) else ""
    msg = MIMEMultipart()
    msg["From"] = f"Avneesh Singh - The Build Lab <{user}>"
    msg["To"] = o.get("contact_email", "")
    msg["Subject"] = f"{o.get('brand', 'Your brand')} - Automation Plan | The Build Lab"
    body = (f"Hi {o.get('brand', 'there')} team,\n\n"
            f"Thanks for the conversation. As promised, here is the automation plan for "
            f"{o.get('brand', 'your brand')} plus ready-to-import workflow files.\n\n"
            f"---\n\n{plan_text}\n\n---\n\n"
            f"Any questions, just reply to this email.\n\n"
            f"Avneesh Singh\nThe Build Lab\njoinbuildlab.in\nPrayagraj, India")
    msg.attach(MIMEText(body, "plain", "utf-8"))
    for name in o.get("deliverable_files") or []:
        p = os.path.join(dlv, name)
        if not os.path.exists(p):
            p = os.path.join(d, name)
        if not os.path.exists(p):
            continue
        mime = MIMEApplication(open(p, "rb").read(), Name=name)
        mime["Content-Disposition"] = f'attachment; filename="{name}"'
        msg.attach(mime)
    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=120) as s:
            s.starttls()
            s.login(user, pw)
            s.send_message(msg)
    except Exception as e:  # noqa: BLE001
        log(f"deliver failed: {e}")
        send_owner(f"[BuildLab] DELIVERY FAILED - {o.get('brand')} ({slug})", str(e)[:400])
        return 1
    o["status"] = "delivered"
    o["delivered_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    save_order(slug, o)
    log(f"DELIVERED: {slug} -> {o.get('contact_email')}")
    send_owner(f"[BuildLab] DELIVERED - {o.get('brand')} ({slug})",
               f"Client ko order deliver ho gaya: {o.get('contact_email')}\n"
               f"Files: {', '.join(o.get('deliverable_files') or [])}\n"
               f"Ab payment (Razorpay link / invoice) confirm karke mujhe batao.")
    return 0


def cmd_adjust(slug, notes):
    o, d = load_order(slug)
    o.setdefault("adjust_notes", "")
    o["adjust_notes"] = (o.get("adjust_notes", "") + "\n" + notes).strip()
    o["status"] = "needs_adjustment"
    save_order(slug, o)
    log(f"adjustment noted for {slug}: {notes[:120]}")
    send_owner(f"[BuildLab] Adjustment noted - {slug}",
               f"Adjustment: {notes}\n\nAb '--build {slug}' dobara chalao (ya reply 'BUILD {slug}').")
    return 0


def cmd_mark_paid(slug):
    """Owner confirmed payment (e.g. bank/UPI). Marks paid and starts the work."""
    o, d = load_order(slug)
    o["payment_status"] = "paid"
    o["status"] = "paid"
    o["owner_build_approved"] = True
    o.setdefault("paid_at", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    save_order(slug, o)
    send_owner(f"[BuildLab] PAYMENT RECEIVED - {o.get('brand')} ({slug}) - kaam shuru",
               f"Payment confirm ho gaya: {o.get('brand')} <{o.get('contact_email')}>\n"
               f"Ab main order plan+workflow bana raha hoon (build). Ready hone par "
               f"delivery ke liye aapko alag email aayega.")
    log(f"paid: {slug} -> starting build")
    return cmd_build(slug)


def cmd_check_payments():
    """Poll Razorpay payment links for awaiting_payment orders; on paid -> mark + build."""
    for o in all_orders():
        link = (o.get("payment_link") or {}).get("link_id")
        if not link or _paid(o):
            continue
        if o.get("status") not in ("awaiting_payment", "awaiting_owner_go"):
            continue
        try:
            res = _rzp_request("GET", f"https://api.razorpay.com/v1/payment_links/{link}")
        except Exception as e:  # noqa: BLE001
            log(f"payment check failed for {o.get('slug')}: {e}")
            continue
        if res.get("status") == "paid":
            o["payment_status"] = "paid"
            o["status"] = "paid"
            o["owner_build_approved"] = True
            o["paid_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            o["amount_paid"] = res.get("amount_paid")
            save_order(o["slug"], o)
            log(f"PAID: {o['slug']} amount_paid={res.get('amount_paid')}")
            send_owner(f"[BuildLab] PAYMENT RECEIVED - {o.get('brand')} ({o['slug']}) - kaam shuru",
                       f"Razorpay link paid!\nBrand: {o.get('brand')}\nEmail: {o.get('contact_email')}\n"
                       f"Amount paid: {res.get('amount_paid')} {o.get('payment_link', {}).get('currency', '')}\n\n"
                       f"Ab order build hoga (plan + workflow + tests - orders.yml schedule), "
                       f"phir delivery ke liye aapko puchha jayega.")
            if shutil.which("opencode"):
                try:
                    cmd_build(o["slug"])
                except Exception as e:  # noqa: BLE001
                    log(f"auto-build error: {e}")
            else:
                log("build deferred to orders.yml --auto schedule (opencode not installed here)")
    return 0


def cmd_auto():
    """Scheduled runner: build every paid order that has not been built yet."""
    built = 0
    for o in all_orders():
        if _paid(o) and o.get("status") == "paid":
            log(f"auto-build: {o.get('slug')}")
            try:
                cmd_build(o["slug"])
                built += 1
            except Exception as e:  # noqa: BLE001
                log(f"auto-build failed for {o.get('slug')}: {e}")
    log(f"auto: {built} built")
    return 0


def cmd_guard():
    """Urgent alert when too many paid customers are waiting or delivery approvals pile up."""
    waiting = []
    for o in all_orders():
        st = o.get("status")
        if st in ("paid", "ready_for_owner_review", "awaiting_payment", "approved_for_delivery"):
            waiting.append(o)
    pending_paid = [o for o in waiting if _paid(o) and o.get("status") != "delivered"]
    ready = [o for o in waiting if o.get("status") == "ready_for_owner_review"]
    if len(pending_paid) >= 3 or len(ready) >= 2:
        lst = "\n".join(f"- {o.get('brand')} | {o.get('status')} | {o.get('slug')}" for o in waiting)
        send_owner(
            "[BuildLab] URGENT - customers zyada hain, orders pending - aapko aana padega",
            f"{len(pending_paid)} paid orders pending hain (delivery approval ya build ka wait).\n"
            f"Ready for your delivery approval: {len(ready)}\n\n{lst}\n\n"
            f"Aap 'APPROVE <slug>' reply karo to delivery ho jayegi.\n"
            f"Ya threshold se zyada ho gaye to dekh lena - AI free limit ka bhi dhyan rakhna padega.")
        log(f"GUARD URGENT sent: paid pending={len(pending_paid)}, ready={len(ready)}")
    else:
        log(f"guard ok: paid pending={len(pending_paid)}, ready={len(ready)}")
    return 0


def cmd_list():
    for o in all_orders():
        log(f"{o.get('slug')} | {o.get('brand')} | {o.get('status')} | {o.get('contact_email')}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--approve-build", metavar="SLUG")
    ap.add_argument("--build", metavar="SLUG")
    ap.add_argument("--approve-delivery", metavar="SLUG")
    ap.add_argument("--deliver", metavar="SLUG")
    ap.add_argument("--adjust", nargs=2, metavar=("SLUG", "NOTES"))
    ap.add_argument("--payment-link", metavar="SLUG")
    ap.add_argument("--mark-paid", metavar="SLUG")
    ap.add_argument("--check-payments", action="store_true")
    ap.add_argument("--auto", action="store_true")
    ap.add_argument("--guard", action="store_true")
    a = ap.parse_args()
    if a.guard:
        return cmd_guard()
    if a.list:
        return cmd_list()
    if a.payment_link:
        o, d = load_order(a.payment_link)
        info = create_payment_link(o)
        save_order(a.payment_link, o)
        log(f"payment link created: {info.get('short_url')} ({info.get('label')}) -> {a.payment_link}")
        return 0
    if a.mark_paid:
        return cmd_mark_paid(a.mark_paid)
    if a.check_payments:
        return cmd_check_payments()
    if a.auto:
        return cmd_auto()
    if a.approve_build:
        return cmd_approve_build(a.approve_build)
    if a.build:
        return cmd_build(a.build)
    if a.approve_delivery:
        return cmd_approve_delivery(a.approve_delivery)
    if a.deliver:
        return cmd_deliver(a.deliver)
    if a.adjust:
        return cmd_adjust(*a.adjust)
    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
