#!/usr/bin/env python3
"""
Buildlab Automation Audit engine.
- Fetches new responses from the published Google Sheet CSV (public, no auth)
- For each new response: generates an automation blueprint (free mimo),
  renders it to a branded PDF (headless Chrome), generates 3 ready-to-import
  n8n workflow JSONs (best effort), emails everything via Gmail SMTP
- Tracks processed responses in audit-state.json (workflow commits it back)

Run from repo root:  python3 automation/audit-engine.py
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

# Published CSV of "Automation Audit - Business Details (Responses)"
# (Form -> Sheet link, File > Share > Publish to web, format = CSV). 2027-01-01.
CSV_URL = (
    "https://docs.google.com/spreadsheets/d/e/"
    "2PACX-1vRyDyoeYa9hG-N8g8iWqSYn9uIM0GCMq8-J89Wz3eOgjY1snZDp1Vh1YnC5X2vHIB0-XOI2q7uLx4sb"
    "/pub?output=csv"
)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
try:
    from ops.mimo_budget import take as _mimo_take
except Exception:  # noqa: BLE001
    def _mimo_take(n=1):
        return True
STATE_PATH = os.path.join(HERE, "audit-state.json")
OUT_DIR = os.path.join(HERE, "out")
SAMPLE_WORKFLOW = os.path.join(HERE, "lead-to-booking-workflow.json")

MODEL = "opencode/mimo-v2.6-flash-free"   # owner directive: free model only
MAX_REPORTS_PER_RUN = 2
GEN_ATTEMPTS = 2
GEN_TIMEOUT_S = 300
MAX_JSONS = 3
JSON_TIMEOUT_S = 280     # ONE call generates all workflow JSONs (best effort)

C_NAME = "Business ka naam kya hai?"
C_EMAIL = "Email kahan par report aani chahiye?"
C_INDUSTRY = "Business kis field mein hai?"
C_TEAM = "Team kitne logon ki hai?"
C_PROCESS = "Roz ka sabse bada manual kaunsa kaam hai? (theek se batao - kaun, kya, kitna time)"
C_TOOLS = "Abhi kaunse tools use karte ho?"
C_PAY = "Payment ID (Razorpay se aaya - thanks page par likha hai)"

PRICE = "Rs 7,500"

# Windows console (cp1252) crashes on unicode like "->"; keep logs safe everywhere
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001 - non-fatal on exotic runners
    pass


def log(msg):
    print(f"[audit] {msg}", flush=True)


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
    return f"""You are Buildlab's Automation Audit analyst. Write ONE personalized business automation blueprint in Markdown for this customer.

CUSTOMER
- Business name: {g(row, C_NAME) or 'not provided'}
- Industry: {g(row, C_INDUSTRY) or 'not provided'}
- Team size: {g(row, C_TEAM) or 'not provided'}
- Biggest manual process (their words): {g(row, C_PROCESS) or 'not provided'}
- Tools they use now: {g(row, C_TOOLS) or 'not provided'}

OUTPUT RULES
- Markdown only. Start with `# Automation Audit - <business name>`. No preamble, no code fence around the whole report.
- Tone: friendly Hinglish like the Buildlab brand (simple roman-Hindi connectors ok), but keep ALL tool names, workflow names and section headers in English.
- Use Markdown tables where they help (ROI, roadmap).
- NEVER invent tools that cost money as the first choice - free/open-source first (n8n self-hosted, Google Sheets, WhatsApp Business, Gmail, Telegram), paid only as an upgrade note.
- Do not promise exact rupee savings - give honest ranges based on team size.

SECTIONS (exact order)
1. `## 1. Current state` - what their manual process is costing (hours/week + where errors creep in), based ONLY on what they told you.
2. `## 2. Automation opportunities` - 4-6 prioritized. Table: Priority | Process | How to automate (tool) | Effort (hrs) | Monthly time saved (range).
3. `## 3. ROI table` - table: Item | Value. Include their one-time fee Rs 7,500 vs estimated monthly hours saved, and a payback line (honest range).
4. `## 4. 30-day roadmap` - Week 1 / Week 2 / Week 3 / Week 4, concrete steps, starting with the easiest win.
5. `## 5. Recommended workflows` - list 3-5 workflow names to build first, each with ONE line: what it does + which nodes/tools it uses (real n8n node names like Schedule Trigger, HTTP Request, Gmail, Google Sheets, Telegram, IF, Set).
6. `## 6. Disclaimer` - one short paragraph: estimates based on the details provided, actual savings depend on implementation, no guarantee.

Keep total length 900-1300 words. Be specific and useful, never generic filler."""


def _find_opencode():
    """Resolve the opencode binary cross-platform (Windows npm shims vs Linux)."""
    for name in ("opencode.exe", "opencode.cmd", "opencode"):
        p = shutil.which(name)
        if p:
            return p
    appdata = os.environ.get("APPDATA")
    if appdata:  # npm global install without .exe in PATH
        cand = os.path.join(appdata, "npm", "node_modules",
                            "@opencode", "cli", "bin", "opencode.exe")
        if os.path.exists(cand):
            return cand
    return "opencode"


def run_mimo(prompt, timeout=GEN_TIMEOUT_S, attempts=None):
    last_err = None
    exe = _find_opencode()
    n_attempts = GEN_ATTEMPTS if attempts is None else attempts
    for attempt in range(1, n_attempts + 1):
        try:
            if not _mimo_take():
                last_err = "mimo daily budget reached (ops/mimo_budget)"
                break
            log(f"generating (attempt {attempt}/{GEN_ATTEMPTS})...")
            proc = subprocess.run(
                [exe, "run", "--archived", "-m", MODEL, prompt],
                capture_output=True, timeout=timeout,
                cwd=os.path.dirname(HERE),
                encoding="utf-8", errors="replace",
            )
            out = (proc.stdout or "").strip()
            if proc.returncode == 0 and len(out) > 400:
                log(f"generated ({len(out)} chars)")
                return out
            last_err = f"rc={proc.returncode} len={len(out)} err={(proc.stderr or '')[:200]}"
        except subprocess.TimeoutExpired:
            last_err = f"timeout after {timeout}s"
        log(f"attempt {attempt} failed: {last_err}")
        if attempt < n_attempts:
            time.sleep(30)
    raise RuntimeError(f"generation failed: {last_err}")


def generate_report(row):
    return run_mimo(build_prompt(row))


def generate_workflow_jsons(row):
    """Best effort: ALL workflow JSONs in ONE model call (saves minutes).
    Returns list of saved paths (may be empty)."""
    prompt = f"""Return THREE valid n8n workflow JSON objects for this business, separated by exactly this line on its own: ===WORKFLOW===
No markdown fences, no commentary, nothing before the first JSON or after the last.

Business: {g(row, C_NAME) or 'small business'} ({g(row, C_INDUSTRY) or 'general'})
Their biggest manual process: {g(row, C_PROCESS) or 'follow-ups and data entry'}
Tools they use: {g(row, C_TOOLS) or 'WhatsApp, Excel'}

Each workflow = one simple, realistic automation for a TOP pain point above that a small Indian business can import into n8n self-hosted. Make the three workflows DIFFERENT from each other.

Each JSON object requirements:
- Keys: "name" (string), "nodes" (array), "connections" (object)
- 3-6 nodes max, using only common n8n node types: scheduleTrigger, httpRequest, gmail, telegram, googleSheets, if, set, code, webhook
- Each node needs: parameters object, id string (e.g. n1), name string, type string, typeVersion 1, position array of two numbers
- "connections" maps a node name to an object with key "main" whose value is a list of lists of connection objects (each has node, type "main", index 0)"""
    try:
        out = run_mimo(prompt, timeout=JSON_TIMEOUT_S, attempts=1)
        out = re.sub(r"^```(?:json)?\s*|\s*```$", "", out.strip(), flags=re.M)
        chunks = [c for c in out.split("===WORKFLOW===") if c.strip()]
        paths = []
        for i, chunk in enumerate(chunks[:MAX_JSONS]):
            start = chunk.find("{")
            end = chunk.rfind("}")
            if start < 0 or end <= start:
                continue
            try:
                obj = json.loads(chunk[start:end + 1])
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict) and "nodes" in obj and "connections" in obj:
                path = os.path.join(OUT_DIR, f"workflow-{len(paths) + 1}.json")
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(obj, f, indent=2, ensure_ascii=False)
                paths.append(path)
                log(f"workflow json {len(paths)} valid: {obj.get('name', '?')}")
        if not paths:
            log("workflow jsons: none valid (non-critical)")
        return paths
    except Exception as e:  # noqa: BLE001 - best effort add-on
        log(f"workflow jsons failed (non-critical): {e}")
        return []


def md_to_html(md):
    """Minimal markdown -> HTML (headers, tables, lists, bold, code)."""
    import markdown  # available on runner via pip? fallback below
    try:
        return markdown.markdown(md, extensions=["tables"])
    except Exception:
        pass
    # ultra-light fallback converter
    html_lines = []
    in_table = False
    for line in md.splitlines():
        s = line.rstrip()
        if not s:
            if in_table:
                html_lines.append("</table>")
                in_table = False
            html_lines.append("")
            continue
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue  # separator row
            if not in_table:
                html_lines.append("<table>")
                in_table = True
                row = "".join(f"<th>{c}</th>" for c in cells)
            else:
                row = "".join(f"<td>{c}</td>" for c in cells)
            html_lines.append(f"<tr>{row}</tr>")
            continue
        if in_table:
            html_lines.append("</table>")
            in_table = False
        if s.startswith("# "):
            html_lines.append(f"<h1>{s[2:]}</h1>")
        elif s.startswith("## "):
            html_lines.append(f"<h2>{s[3:]}</h2>")
        elif s.startswith("### "):
            html_lines.append(f"<h3>{s[4:]}</h3>")
        elif s.startswith(("- ", "* ")):
            html_lines.append(f"<li>{s[2:]}</li>")
        elif re.match(r"^\d+\.\s", s):
            html_lines.append(f"<li>{re.sub(r'^\\d+\\.\\s', '', s)}</li>")
        else:
            html_lines.append(f"<p>{s}</p>")
    if in_table:
        html_lines.append("</table>")
    body = "\n".join(html_lines)
    body = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", body)
    body = re.sub(r"`([^`]+)`", r"<code>\1</code>", body)
    return body


def make_pdf(md, name, payment_id, out_base):
    html = md_to_html(md)
    doc = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
  body{{font-family:Georgia,'Times New Roman',serif;color:#17171A;max-width:760px;margin:36px auto;line-height:1.55;font-size:10.5pt}}
  h1{{font-family:Arial,sans-serif;font-size:20pt;border-bottom:3px solid #C1272D;padding-bottom:8px;color:#17171A}}
  h2{{font-family:Arial,sans-serif;font-size:13pt;color:#1E4FD8;margin-top:22px;text-transform:uppercase;letter-spacing:.5px}}
  h3{{font-family:Arial,sans-serif;font-size:11pt}}
  table{{border-collapse:collapse;width:100%;margin:10px 0;font-size:9.5pt}}
  th{{background:#17171A;color:#F5F3EE;text-align:left;padding:6px 8px;font-family:Arial,sans-serif}}
  td{{border:1px solid #C9C4B8;padding:6px 8px}}
  tr:nth-child(even) td{{background:#F5F3EE}}
  code{{background:#EDEAE2;padding:1px 5px;font-family:monospace;font-size:9pt}}
  li{{margin:4px 0}}
  .foot{{margin-top:28px;border-top:2px solid #17171A;padding-top:8px;font-family:Arial,sans-serif;font-size:8pt;color:#4A4A50;letter-spacing:1px;text-transform:uppercase}}
</style></head><body>{html}
<div class="foot">Buildlab · Automation Audit · {name} · Order {payment_id or 'N/A'} · Rs 7,500</div>
</body></html>"""
    html_path = out_base + ".html"
    pdf_path = out_base + ".pdf"
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(doc)
    chrome = (shutil.which("google-chrome") or shutil.which("google-chrome-stable")
              or shutil.which("chromium") or shutil.which("chromium-browser")
              or r"C:\Program Files\Google\Chrome\Application\chrome.exe"
              or r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe")
    for cand in (chrome, r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                 r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"):
        if cand and os.path.exists(cand) or (cand and shutil.which(cand)):
            chrome = cand
            break
    if not chrome or not (os.path.exists(str(chrome)) or shutil.which(str(chrome))):
        raise RuntimeError("chrome not found")
    subprocess.run(
        [chrome, "--headless", "--disable-gpu", "--no-sandbox",
         "--print-to-pdf=" + pdf_path, "--no-pdf-header-footer",
         "file:///" + html_path.replace("\\", "/")],
        capture_output=True, timeout=120,
    )
    if not os.path.exists(pdf_path):
        raise RuntimeError("pdf not produced")
    log(f"pdf ready: {os.path.getsize(pdf_path)} bytes")
    return pdf_path


def notify_owner(name, amount, payment_id):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        log("telegram alert skipped: creds not set")
        return
    text = (f"\U0001f4b0 NEW SALE - Automation Audit\n"
            f"Amount: Rs {amount}\nBusiness: {name}\nOrder: {payment_id or 'N/A'}")
    try:
        urllib.request.urlopen(
            urllib.request.Request(
                f"https://api.telegram.org/bot{token}/sendMessage",
                data=json.dumps({"chat_id": chat_id, "text": text}).encode(),
                headers={"Content-Type": "application/json"},
            ),
            timeout=30,
        )
        log("telegram alert sent")
    except Exception as e:  # noqa: BLE001
        log(f"telegram alert failed (non-critical): {e}")


def send_email(to_addr, name, pdf_path, payment_id, wf_paths):
    user = os.environ.get("GMAIL_USER", "").strip()
    pw = os.environ.get("GMAIL_APP_PASSWORD", "").strip()
    owner = os.environ.get("OWNER_EMAIL", "").strip()
    if not user or not pw:
        raise RuntimeError("GMAIL_USER / GMAIL_APP_PASSWORD not set")

    msg = MIMEMultipart()
    msg["From"] = f"Buildlab <{user}>"
    msg["To"] = to_addr
    msg["Subject"] = f"Your Automation Audit blueprint - {name}"
    if owner and owner.lower() != to_addr.lower():
        msg["Bcc"] = owner

    wf_names = ", ".join(os.path.basename(p) for p in wf_paths) or "none"
    msg.attach(MIMEText(f"""<div style="font-family:Arial,sans-serif;color:#17171A;max-width:560px">
<p>Hi {name},</p>
<p>Aapka <b>Automation Audit</b> blueprint attached hai (PDF).</p>
<ul>
<li><b>Order ID:</b> {payment_id or 'N/A'}</li>
<li><b>Workflow files:</b> {wf_names} (email ke neeche attached - n8n mein import karo)</li>
</ul>
<p>Blueprint mein: current state, prioritized automation opportunities, ROI table,
30-day roadmap. Koi doubt ho toh isipe reply karo.</p>
<p>— Buildlab</p>
</div>""", "html"))

    with open(pdf_path, "rb") as f:
        att = MIMEApplication(f.read(), Name="automation-audit.pdf")
    att["Content-Disposition"] = f'attachment; filename="automation-audit-{payment_id or "order"}.pdf"'
    msg.attach(att)

    for p in wf_paths:
        with open(p, "rb") as f:
            wa = MIMEApplication(f.read(), Name=os.path.basename(p))
        wa["Content-Disposition"] = f'attachment; filename="{os.path.basename(p)}"'
        msg.attach(wa)

    # 587 STARTTLS first (proven path), SSL 465 fallback, 2 attempts each.
    last_err = None
    for port, use_ssl in ((587, False), (465, True)):
        for attempt in (1, 2):
            try:
                if use_ssl:
                    s = smtplib.SMTP_SSL("smtp.gmail.com", port, timeout=120)
                else:
                    s = smtplib.SMTP("smtp.gmail.com", port, timeout=120)
                    s.starttls()
                with s:
                    s.login(user, pw)
                    s.send_message(msg)
                log(f"email sent to {to_addr} (+{len(wf_paths)} workflow files)")
                return
            except Exception as e:  # noqa: BLE001 - retry other route
                last_err = e
                log(f"smtp port {port} attempt {attempt} failed: {e}")
                time.sleep(15)
    raise RuntimeError(f"smtp failed on both ports: {last_err}")


def main():
    rows = fetch_rows()
    state = load_state()
    processed = set(state.get("processed", []))
    os.makedirs(OUT_DIR, exist_ok=True)

    sent = 0
    errors = 0
    for row in rows:
        if sent >= MAX_REPORTS_PER_RUN:
            log("per-run cap reached")
            break
        key = row_key(row)
        if key in processed:
            continue
        name = g(row, C_NAME) or "there"
        email = g(row, C_EMAIL)
        pay = g(row, C_PAY)
        plan = "Automation Audit"
        try:
            if not email or "@" not in email:
                raise RuntimeError(f"bad email: {email!r}")
            log(f"processing {key}")
            md = generate_report(row)
            out_base = os.path.join(OUT_DIR, f"audit-{abs(hash(key))}")
            pdf = make_pdf(md, name, pay, out_base)
            # save markdown too (nice artifact)
            with open(out_base + ".md", "w", encoding="utf-8") as f:
                f.write(md)
            wf_paths = generate_workflow_jsons(row)
            send_email(email, name, pdf, pay, wf_paths)
            notify_owner(name, "7500", pay)
            state["processed"].append(key)
            save_state(state)
            sent += 1
        except Exception as e:  # noqa: BLE001
            errors += 1
            log(f"FAILED for {key}: {e}")

    log(f"done: {sent} sent, {errors} failed")
    return 1 if (sent == 0 and errors > 0) else 0


if __name__ == "__main__":
    sys.exit(main())
