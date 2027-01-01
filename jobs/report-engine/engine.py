#!/usr/bin/env python3
"""
Job Select report engine.
- Fetches new responses from the published Google Sheet CSV (no auth needed)
- For each new response: generates a report with free mimo (opencode CLI),
  renders it to a branded PDF via headless Chrome, emails it via Gmail SMTP
- Tracks processed responses in state.json (the workflow commits it back)

Run from repo root:  python3 jobs/report-engine/engine.py
"""
import csv
import io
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

# Published CSV of "Job Select - Report Details (Responses)" (Form -> Sheet link,
# File > Share > Publish to web, format = CSV). Created 2027-01-01.
CSV_URL = (
    "https://docs.google.com/spreadsheets/d/e/"
    "2PACX-1vRoFO6648Di8ozfynA3mLGR6IUf_UsY5htQlosmCTrIzw4mp2IaFU2zcw8oalDB_aGlYcR7HMCS7feD"
    "/pub?output=csv"
)

HERE = os.path.dirname(os.path.abspath(__file__))
STATE_PATH = os.path.join(HERE, "state.json")
OUT_DIR = os.path.join(HERE, "out")

MODEL = "opencode/mimo-v2.6-flash-free"   # owner directive: free model only
MAX_REPORTS_PER_RUN = 5                    # queue drains across runs (every 15 min)
GEN_ATTEMPTS = 2                           # ride out region-gate flaps
GEN_TIMEOUT_S = 300

C_PLAN = "Aapne kaunsa plan khareeda?"
C_EMAIL = "Email (report isi par jayega)"
C_NAME = "Full name"
C_EDU = "Education (degree, stream, year)"
C_EXP = "Past experience - job role, company, kitne saal"
C_PAST_SAL = "Past/Current salary (CTC)"
C_NEXT_SAL = "Next salary kitni expect kar rahe ho?"
C_TARGET = "Kis specific job role ya company mein place hona chahte ho?"
C_EXAM = "Kis exam ki prep kar rahe ho?"
C_NOTES = "Kuch aur batana chahte ho? (optional)"
C_PAY = "Payment ID"


def log(msg):
    print(f"[engine] {msg}", flush=True)


def fetch_rows():
    with urllib.request.urlopen(CSV_URL, timeout=60) as resp:
        data = resp.read().decode("utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(data)))
    log(f"fetched {len(rows)} response(s) from sheet")
    return rows


def row_key(row):
    ts = (row.get("Timestamp") or "").strip()
    pay = (row.get(C_PAY) or "").strip()
    return f"{ts}|{pay}"


def load_state():
    if os.path.exists(STATE_PATH):
        with open(STATE_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {"processed": []}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


def g(row, col):
    return (row.get(col) or "").strip()


def build_prompt(row):
    plan = g(row, C_PLAN) or "Combo - Rs 1299"
    if "Private" in plan:
        scope = "PRIVATE sector jobs only (IT, product, service companies)."
    elif "Govt" in plan:
        scope = "GOVERNMENT jobs only (central govt, PSUs, state govt, banking, rail, teaching)."
    else:
        scope = "BOTH private and government jobs."
    return f"""You are Buildlab's Job Select report analyst. Write ONE personalized job report in Markdown for this customer.

CUSTOMER
- Plan bought: {plan}
- Name: {g(row, C_NAME) or 'not provided'}
- Education: {g(row, C_EDU) or 'not provided'}
- Past experience: {g(row, C_EXP) or 'not provided'}
- Past/Current salary: {g(row, C_PAST_SAL) or 'not provided'}
- Expected next salary: {g(row, C_NEXT_SAL) or 'not provided'}
- Target role/company: {g(row, C_TARGET) or 'not provided'}
- Exams they prepare for: {g(row, C_EXAM) or 'not provided'}
- Extra notes: {g(row, C_NOTES) or 'none'}

PLAN SCOPE: {scope}

OUTPUT RULES
- Markdown only. Start with `# Job Select Report - <name>`. No preamble, no code fence around the whole report.
- Tone: friendly Hinglish like the Buildlab brand (simple roman-Hindi connectors ok), but keep ALL job titles, company/department names and section headers in English.
- Use Markdown tables where they help (jobs list, salary bands).

SECTIONS (exact order)
1. `## 1. Eligible jobs for you` - 5-8 real job roles matching their education/experience/target. Table: Role | Who hires | Why you match.
2. `## 2. Salary reality` - current vs expected vs realistic band for their target roles. Table: Role | Entry | Mid (3-5 yr) | Your gap.
3. `## 3. Selection chance` - honest percentage (50-85% range) WITH inputs: eligibility match, competition level, their exam prep. Never promise selection.
4. `## 4. Interview questions` - 8-10 real questions for their target roles, grouped by company type. Each question must name its source type (e.g. "AmbitionBox - TCS Digital", "Glassdoor - analyst role").
5. `## 5. 30-day action plan` - week-by-week (W1-W4), concrete, mixing their exam prep with job applications.
6. `## 6. Disclaimer` - one short paragraph: estimates based on public data, verify on official notifications, no guarantee of selection.

Keep total length 900-1300 words. Be specific and useful, never generic filler."""


def generate_report(row):
    prompt = build_prompt(row)
    last_err = None
    for attempt in range(1, GEN_ATTEMPTS + 1):
        try:
            log(f"generating report (attempt {attempt}/{GEN_ATTEMPTS})...")
            proc = subprocess.run(
                ["opencode", "run", "--archived", "-m", MODEL, prompt],
                capture_output=True, text=True, timeout=GEN_TIMEOUT_S,
                cwd=os.path.dirname(HERE),
            )
            out = (proc.stdout or "").strip()
            if proc.returncode == 0 and len(out) > 500:
                log(f"report generated ({len(out)} chars)")
                return out
            last_err = f"rc={proc.returncode} len={len(out)} err={(proc.stderr or '')[:200]}"
        except subprocess.TimeoutExpired:
            last_err = f"timeout after {GEN_TIMEOUT_S}s"
        log(f"attempt {attempt} failed: {last_err}")
        if attempt < GEN_ATTEMPTS:
            time.sleep(30)
    raise RuntimeError(f"report generation failed: {last_err}")


def md_to_html(md):
    try:
        import markdown  # pip package
        return markdown.markdown(md, extensions=["tables"])
    except ImportError:
        # minimal fallback: headings, bold, italics, lists, paragraphs
        html = re.sub(r"^### (.*)$", r"<h3>\1</h3>", md, flags=re.M)
        html = re.sub(r"^## (.*)$", r"<h2>\1</h2>", html, flags=re.M)
        html = re.sub(r"^# (.*)$", r"<h1>\1</h1>", html, flags=re.M)
        html = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html)
        html = re.sub(r"^- (.*)$", r"<li>\1</li>", html, flags=re.M)
        html = re.sub(r"(<li>.*</li>\n?)+", lambda m: f"<ul>{m.group(0)}</ul>", html)
        html = re.sub(r"\n\n+", "</p><p>", html)
        return f"<p>{html}</p>"


HTML_TEMPLATE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
body{{font-family:Georgia,'Times New Roman',serif;color:#17171A;background:#F5F3EE;margin:0;padding:36px 40px;line-height:1.55;font-size:13.5px}}
.header{{border-bottom:3px double #17171A;padding-bottom:12px;margin-bottom:22px;display:flex;justify-content:space-between;align-items:flex-end}}
.brand{{font-family:Arial,sans-serif;font-weight:800;letter-spacing:.14em;font-size:15px}}
.brand span{{color:#C1272D}}
.meta{{font-family:'Courier New',monospace;font-size:11px;color:#55555C;text-align:right}}
h1{{font-family:Arial,sans-serif;font-size:22px;margin:0 0 6px}}
h2{{font-family:Arial,sans-serif;font-size:15.5px;color:#1E4FD8;border-bottom:1px solid #D9D5CB;padding-bottom:4px;margin-top:26px}}
table{{border-collapse:collapse;width:100%;margin:12px 0;font-size:12.5px}}
th{{background:#17171A;color:#F5F3EE;font-family:Arial,sans-serif;text-align:left;padding:7px 9px;font-size:11.5px;letter-spacing:.03em}}
td{{border:1px solid #D9D5CB;padding:7px 9px;vertical-align:top}}
tr:nth-child(even) td{{background:#FAF9F5}}
li{{margin:4px 0}}
.disclaimer{{margin-top:26px;border-left:3px solid #C1272D;padding:8px 14px;font-size:11.5px;color:#55555C;background:#fff}}
.footer{{margin-top:24px;border-top:1px solid #D9D5CB;padding-top:10px;font-family:'Courier New',monospace;font-size:10.5px;color:#8A8A92;text-align:center}}
</style></head><body>
<div class="header">
  <div><div class="brand">BUILD<span>LAB</span> / JOB SELECT</div>
  <div class="meta">PERSONALIZED JOB REPORT</div></div>
  <div class="meta">PLAN: {plan}<br>ORDER: {order}<br>DATE: {date}</div>
</div>
{body}
<div class="footer">Buildlab · buildlab@joinbuildlab.in · Generated {date} · This report is an estimate based on public data</div>
</body></html>"""


def make_pdf(md, plan, payment_id, out_base):
    html = HTML_TEMPLATE.format(
        plan=plan.replace(" - Rs ", " @ Rs "),
        order=payment_id or "N/A",
        date=time.strftime("%d %b %Y"),
        body=md_to_html(md),
    )
    html_path = out_base + ".html"
    pdf_path = out_base + ".pdf"
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    chrome = shutil.which("google-chrome") or shutil.which("google-chrome-stable") or shutil.which("chromium-browser")
    if not chrome:
        raise RuntimeError("chrome not found on runner")
    subprocess.run(
        [chrome, "--headless", "--disable-gpu", "--no-sandbox",
         "--no-pdf-header-footer", f"--print-to-pdf={pdf_path}",
         f"file://{html_path}"],
        check=True, capture_output=True, timeout=60,
    )
    if not os.path.exists(pdf_path) or os.path.getsize(pdf_path) < 1000:
        raise RuntimeError("pdf not produced")
    log(f"pdf ready: {os.path.getsize(pdf_path)} bytes")
    return pdf_path


def send_email(to_addr, name, plan, pdf_path, payment_id):
    user = os.environ.get("GMAIL_USER", "").strip()
    pw = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    owner = os.environ.get("OWNER_EMAIL", "").strip()
    if not user or not pw:
        raise RuntimeError("GMAIL_USER / GMAIL_APP_PASSWORD not set")

    msg = MIMEMultipart()
    msg["From"] = f"Buildlab <{user}>"
    msg["To"] = to_addr
    msg["Subject"] = f"Your Job Select report - {name} ({plan.split(' - ')[0]})"
    if owner and owner.lower() != to_addr.lower():
        msg["Bcc"] = owner  # owner always gets a copy

    body = f"""<div style="font-family:Arial,sans-serif;color:#17171A;max-width:560px">
<p>Hi {name},</p>
<p>Aapki <b>Job Select</b> report taiyaar hai — attached PDF mein.</p>
<ul>
<li><b>Plan:</b> {plan}</li>
<li><b>Order ID:</b> {payment_id or 'N/A'}</li>
</ul>
<p>Report mein: eligible jobs, salary bands, selection chance (with inputs),
asli interview questions aur 30-day action plan.</p>
<p>Koi sawaal ho toh seedha reply karo — hum yahin hain.</p>
<p style="background:#F5F3EE;border:1px dashed #1E4FD8;padding:10px 14px">
<b>Refer &amp; earn:</b> apne dost ko bhejo jise job change karna hai —
dost ko <b>₹100 off</b> pehle report par, aur tumhe bhi <b>₹100 off</b>
agle report par. Dost ka email isi thread mein reply karke bhej do, ya
<a href="https://wa.me/?text=Mujhe%20Job%20Select%20report%20chahiye%20%E2%80%94%20yahan%20se%20le%3A%20https%3A%2F%2Ftenjieee.github.io%2Fbusiness-stack%2Fjobs%2Findex.html">WhatsApp par seedha share</a> karo.</p>
<p>— Team Buildlab<br><a href="https://tenjieee.github.io/business-stack/jobs/index.html">buildlab</a> · buildlab@joinbuildlab.in</p>
<p style="background:#FFFDF9;border:1px solid #C1272D;padding:10px 14px;font-size:13px">
<b>Apna business chalate ho?</b> Buildlab ka <b>Automation Audit</b> batata hai
roz ka manual kaam (WhatsApp follow-up, Excel entry, invoices) kaise automate
hoga — ready workflow files ke saath, 48 ghante mein. Rs 7,500 ek baar →
<a href="https://tenjieee.github.io/business-stack/automation/index.html">details yahan</a>.</p>
</div>"""
    msg.attach(MIMEText(body, "html"))

    with open(pdf_path, "rb") as f:
        part = MIMEApplication(f.read(), Name=os.path.basename(pdf_path))
    part["Content-Disposition"] = f'attachment; filename="{os.path.basename(pdf_path)}"'
    msg.attach(part)

    with smtplib.SMTP("smtp.gmail.com", 587, timeout=60) as smtp:
        smtp.starttls()
        smtp.login(user, pw)
        smtp.sendmail(user, [to_addr] + ([owner] if owner and owner.lower() != to_addr.lower() else []), msg.as_string())
    log(f"email sent to {to_addr}")


def notify_owner(name, plan, payment_id, to_addr):
    """Instant Telegram alert to the owner on every sale. Non-critical:
    missing creds or API failure only logs, never fails the pipeline."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        log("telegram alert skipped: TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set")
        return
    amount = "1299" if "Combo" in plan else ("999" if "Govt" in plan else "599")
    text = (
        f"\U0001f4b0 NEW SALE - Job Select\n"
        f"Plan: {plan}\nAmount: Rs {amount}\n"
        f"Customer: {name} <{to_addr}>\nOrder: {payment_id or 'N/A'}"
    )
    try:
        urllib.request.urlopen(
            urllib.request.Request(
                f"https://api.telegram.org/bot{token}/sendMessage",
                data=json.dumps({"chat_id": chat_id, "text": text}).encode(),
                headers={"Content-Type": "application/json"},
            ),
            timeout=30,
        )
        log("telegram alert sent to owner")
    except Exception as e:  # noqa: BLE001 - alerting must never break delivery
        log(f"telegram alert failed (non-critical): {e}")


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    state = load_state()
    processed = set(state["processed"])

    rows = fetch_rows()
    pending = [r for r in rows if row_key(r) not in processed]
    log(f"{len(pending)} new response(s) pending")

    if not pending:
        log("nothing to do")
        return 0

    sent = 0
    errors = 0
    for row in pending[:MAX_REPORTS_PER_RUN]:
        key = row_key(row)
        email = g(row, C_EMAIL)
        name = g(row, C_NAME) or "candidate"
        plan = g(row, C_PLAN) or "Combo - Rs 1299"
        pay = g(row, C_PAY)
        safe = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower() or "candidate"
        out_base = os.path.join(OUT_DIR, f"report-{safe}-{int(time.time())}")
        try:
            if not email or "@" not in email:
                raise RuntimeError(f"bad email: {email!r}")
            md = generate_report(row)
            pdf = make_pdf(md, plan, pay, out_base)
            send_email(email, name, plan, pdf, pay)
            notify_owner(name, plan, pay, email)
            state["processed"].append(key)
            save_state(state)   # save after EACH success so retries don't duplicate
            sent += 1
        except Exception as e:  # noqa: BLE001 - keep queue alive
            errors += 1
            log(f"FAILED for {key}: {e}")
            # do NOT mark processed — next run retries

    log(f"done: {sent} sent, {errors} failed")
    return 1 if (sent == 0 and errors > 0) else 0


if __name__ == "__main__":
    sys.exit(main())