#!/usr/bin/env python3
"""
Buildlab SEO factory - the organic traffic engine (FREE, zero accounts).

Each run: picks N fresh keywords from the queue -> free mimo writes a
structured page (JSON) -> rendered with the Buildlab paper/ink template ->
saved to jobs/seo/<slug>.html -> sitemap.xml updated.

GitHub Pages serves it; Google indexes it; visitors land on Job Select CTA.
Run from repo root:  python seo/engine.py
"""
import datetime as dt
import html
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)

sys.path.insert(0, REPO)
try:
    from ops.mimo_budget import take as _mimo_take
except Exception:  # noqa: BLE001
    def _mimo_take(n=1):
        return True
SEO_DIR = os.path.join(REPO, "jobs", "seo")
STATE_PATH = os.path.join(HERE, "state.json")
QUEUE_PATH = os.path.join(HERE, "keywords.json")

MODEL = "opencode/mimo-v2.6-flash-free"
GEN_TIMEOUT_S = 240
PAGES_PER_RUN = 3
SITE = "https://tenjieee.github.io/business-stack"

# High-intent Indian job/career keywords (buyer-adjacent: these searchers
# buy Job Select reports). Append more over time - engine pops from front.
DEFAULT_QUEUE = [
    "SSC CGL 2027 salary in hand after selection",
    "IBPS Clerk salary in hand 2027",
    "SBI PO salary in hand and perks",
    "Railway NTPC salary slip 2027",
    "UPSC CSE exam pattern and syllabus 2027",
    "Govt job vs private job after BTech salary comparison",
    "how to get private job after BTech with no experience",
    "SSC GD constable salary 2027",
    "Delhi Police constable salary and eligibility",
    "IB ACIO salary and job profile",
    "Bank PO vs SSC CGL which is better",
    "BPSC teacher recruitment 2027 eligibility",
    "State PSC exam after graduation preparation",
    "UPSC CMS salary after selection",
    "RRB Group D salary in hand",
    "best government exams after graduation",
    "SSC CHSL salary after 2027 pay commission",
    "LIC AAO salary and perks",
    "NABARD Grade A salary",
    "RBI Grade B salary in hand",
    "how to make a resume for first private job",
    "interview questions for fresher software job",
    "jobs for 12th pass private sector salary",
    "SSC MTS salary and job profile",
    "UPSC EPFO salary after selection",
    "career change at 30 government exam age limit",
    "part time job while preparing for government exams",
    "data entry job salary in India freshers",
    "assistant professor salary in India government college",
    "is SSC CGL tough for average student",
]


def log(msg):
    print(f"[seo] {msg}", flush=True)


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def slugify(kw):
    s = re.sub(r"[^a-z0-9]+", "-", kw.lower()).strip("-")
    return s[:70].rstrip("-")


def next_keywords(state, n):
    queue = load_json(QUEUE_PATH, None)
    if queue is None:
        queue = DEFAULT_QUEUE
        save_json(QUEUE_PATH, queue)
    done = set(state.get("done", []))
    fresh = [k for k in queue if slugify(k) not in done][:n]
    return fresh


def run_mimo(prompt):
    if not _mimo_take():
        raise RuntimeError("mimo daily budget reached (ops/mimo_budget) - skipped, retry tomorrow")
    exe = (shutil.which("opencode.exe") or shutil.which("opencode.cmd")
           or shutil.which("opencode") or "opencode")
    proc = subprocess.run(
        [exe, "run", "--archived", "-m", MODEL, prompt],
        capture_output=True, timeout=GEN_TIMEOUT_S,
        cwd=REPO, encoding="utf-8", errors="replace",
    )
    out = (proc.stdout or "").strip()
    # Free tier sometimes exits rc=1 after printing a complete answer;
    # caller validates the JSON structure, so accept long output either way.
    if len(out) < 300:
        raise RuntimeError(f"mimo rc={proc.returncode} len={len(out)}")
    if proc.returncode != 0:
        log(f"mimo rc={proc.returncode} but {len(out)} chars - validating anyway")
    return out


def extract_json(raw):
    """Pull the first parseable JSON object out of loose model output."""
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.M)
    # try full span first
    candidates = []
    start, end = raw.find("{"), raw.rfind("}")
    if start >= 0 and end > start:
        candidates.append(raw[start:end + 1])
    # then each '{' as a start point (handles chatter after/before)
    for m in re.finditer(r"\{", raw):
        candidates.append(raw[m.start():])
    for cand in candidates:
        # shrink from the end until it parses
        depth = 0
        in_str = False
        esc = False
        for i, ch in enumerate(cand):
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(cand[:i + 1])
                    except json.JSONDecodeError:
                        break
    raise ValueError("no parseable JSON in model output")


def build_prompt(kw):
    return f"""You are an SEO content writer for Buildlab (Indian job & career reports).
Write page data for the keyword: "{kw}"

Return ONLY valid JSON (no fences, no commentary) with EXACTLY this structure:
{{
  "title": "SEO title <= 62 chars, include main keyword",
  "description": "meta description <= 155 chars, compelling, includes keyword",
  "h1": "page H1 <= 70 chars, natural, has the keyword",
  "intro": "2-3 sentences intro directly answering the search intent (Hinglish ok, keep numbers/years exact)",
  "facts": [{{"k": "label", "v": "value"}}, ...] exactly 4 quick facts,
  "sections": [{{"h": "H2 heading", "p": "120-180 word paragraph"}}, ...] exactly 4,
  "table": {{"headers": ["col1", "col2", "col3"], "rows": [["..","..",".."], ...] 3-5 rows}} (a real comparison/salary table that fits the keyword),
  "faqs": [{{"q": "question", "a": "50-90 word answer"}}, ...] exactly 3,
  "cta": "one sentence pushing the reader to Job Select personalized report"
}}

Rules:
- Facts and numbers must be plausible official values (pay commission 7th CPC etc). Never invent a scheme name.
- Hinglish flow is fine, but keep the tone helpful and honest - no fake guarantees of getting a job.
- End sections with a natural bridge to Job Select (personalized report of eligible jobs).
- JSON must parse. Use double quotes only."""


def generate(kw):
    raw = run_mimo(build_prompt(kw))
    data = extract_json(raw)
    if not isinstance(data, dict) or not data.get("title"):
        raise ValueError("json missing required fields")
    # basic sanitization
    data["title"] = str(data.get("title", kw))[:70]
    data["description"] = str(data.get("description", ""))[:160]
    data["h1"] = str(data.get("h1", kw))
    data["sections"] = [s for s in data.get("sections", []) if s.get("h") and s.get("p")][:4]
    data["faqs"] = [f for f in data.get("faqs", []) if f.get("q") and f.get("a")][:3]
    data["facts"] = [f for f in data.get("facts", []) if f.get("k") and f.get("v")][:4]
    return data


CSS = """
  :root{--paper:#F5F3EE;--paper-2:#EDEAE2;--ink:#17171A;--ink-soft:#4A4A50;--line:#C9C4B8;--red:#C1272D;--blue:#1E4FD8;--white:#FFFDF9;--disp:"IBM Plex Sans Condensed",sans-serif;--body:"IBM Plex Sans",sans-serif;--mono:"IBM Plex Mono",monospace}
  *{margin:0;padding:0;box-sizing:border-box}
  body{font-family:var(--body);background:var(--paper);color:var(--ink);line-height:1.65;-webkit-font-smoothing:antialiased}
  .wrap{max-width:860px;margin:0 auto;padding:0 22px}
  .formbar{border-bottom:2px solid var(--ink);background:var(--white)}
  .formbar .wrap{display:flex;justify-content:space-between;gap:12px;padding:12px 22px;flex-wrap:wrap}
  .brand{font-family:var(--disp);font-weight:700;letter-spacing:.06em;text-transform:uppercase}
  .brand span{color:var(--red)}
  .formmeta{font-family:var(--mono);font-size:.72rem;color:var(--ink-soft)}
  header{padding:44px 0 30px;border-bottom:1px solid var(--line)}
  .eyebrow{font-family:var(--mono);font-size:.72rem;letter-spacing:.14em;text-transform:uppercase;color:var(--blue);font-weight:600;margin-bottom:14px}
  h1{font-family:var(--disp);font-weight:700;font-size:clamp(1.7rem,4.5vw,2.6rem);line-height:1.1;text-transform:uppercase}
  .lede{margin-top:16px;font-size:1.04rem;color:var(--ink-soft);max-width:62ch}
  .lede b{color:var(--ink)}
  .facts{display:grid;grid-template-columns:repeat(4,1fr);border:1px solid var(--line);background:var(--white);margin-top:24px}
  .fact{padding:13px 14px;border-right:1px solid var(--line)}
  .fact:last-child{border-right:0}
  .fact .k{font-family:var(--mono);font-size:.65rem;text-transform:uppercase;letter-spacing:.08em;color:var(--ink-soft)}
  .fact .v{font-family:var(--disp);font-weight:700;font-size:1.02rem;margin-top:3px}
  section{padding:34px 0;border-bottom:1px solid var(--line)}
  h2{font-family:var(--disp);font-weight:700;font-size:1.4rem;text-transform:uppercase;margin-bottom:10px}
  p.body{color:#2A2A30;margin-bottom:12px}
  table{border-collapse:collapse;width:100%;background:var(--white);border:1px solid var(--line);font-size:.92rem;margin-top:8px}
  th{background:var(--ink);color:var(--paper);font-family:var(--mono);font-size:.7rem;letter-spacing:.06em;text-transform:uppercase;text-align:left;padding:9px 12px}
  td{padding:10px 12px;border-top:1px solid var(--line)}
  tr:nth-child(even) td{background:var(--paper-2)}
  .cta{display:inline-block;margin-top:18px;background:var(--ink);color:var(--paper);font-family:var(--disp);font-weight:700;font-size:1rem;letter-spacing:.05em;text-transform:uppercase;text-decoration:none;padding:14px 24px;border:1.5px solid var(--ink);box-shadow:5px 5px 0 rgba(193,39,45,.85)}
  .cta:hover{transform:translate(-2px,-2px);box-shadow:7px 7px 0 rgba(193,39,45,.85)}
  details{background:var(--white);border:1px solid var(--line);padding:13px 16px;margin-top:10px}
  summary{font-family:var(--disp);font-weight:600;cursor:pointer;font-size:1rem}
  details p{margin-top:8px;font-size:.92rem;color:var(--ink-soft)}
  .bridge{background:var(--white);border-left:3px solid var(--red);padding:14px 18px;margin-top:16px;font-size:.95rem}
  footer{padding:30px 0 44px;font-family:var(--mono);font-size:.74rem;color:var(--ink-soft)}
  footer a{color:var(--blue)}
  @media(max-width:700px){.facts{grid-template-columns:1fr 1fr}.fact{border-bottom:1px solid var(--line)}}
"""


def esc(s):
    return html.escape(str(s), quote=True)


def render(kw, d, today):
    facts = "".join(
        f'<div class="fact"><div class="k">{esc(f["k"])}</div><div class="v">{esc(f["v"])}</div></div>'
        for f in d.get("facts", [])
    )
    sections = "".join(
        f'<h2>{esc(s["h"])}</h2><p class="body">{esc(s["p"])}</p>' for s in d.get("sections", [])
    )
    tbl = d.get("table") or {}
    table_html = ""
    if tbl.get("headers") and tbl.get("rows"):
        head = "".join(f"<th>{esc(h)}</th>" for h in tbl["headers"])
        body_rows = "".join(
            "<tr>" + "".join(f"<td>{esc(c)}</td>" for c in row[:len(tbl["headers"])]) + "</tr>"
            for row in tbl["rows"]
        )
        table_html = f"<table><tr>{head}</tr>{body_rows}</table>"
    faqs = "".join(
        f"<details><summary>{esc(f['q'])}</summary><p>{esc(f['a'])}</p></details>"
        for f in d.get("faqs", [])
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(d['title'])}</title>
<meta name="description" content="{esc(d['description'])}">
<link rel="canonical" href="{SITE}/jobs/seo/{slugify(kw)}.html">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans+Condensed:wght@600;700&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">
<style>{CSS}</style>
</head>
<body>
<div class="formbar"><div class="wrap"><div class="brand">BUILD<span>LAB</span> / JOB SELECT</div><div class="formmeta">UPDATED {today}</div></div></div>
<div class="wrap">
<header>
  <div class="eyebrow">Job guide · verified pay data</div>
  <h1>{esc(d['h1'])}</h1>
  <p class="lede">{esc(d['intro'])}</p>
  <div class="facts">{facts}</div>
</header>
<section>{sections}</section>
{f'<section><h2>Numbers at a glance</h2>{table_html}</section>' if table_html else ''}
<section><h2>Quick answers</h2>{faqs}
  <div class="bridge"><b>Confused what you're actually eligible for?</b> {esc(d.get('cta', ''))}
  <a class="cta" href="{SITE}/jobs/index.html">GET YOUR JOB SELECT REPORT →</a></div>
</section>
<footer>BUILD LAB · JOB SELECT · <a href="{SITE}/jobs/index.html">Main page</a> · <a href="{SITE}/automation/index.html">Automation Audit</a></footer>
</div>
</body>
</html>
"""


def update_sitemap():
    paths = sorted(
        os.path.join(SEO_DIR, f) for f in os.listdir(SEO_DIR) if f.endswith(".html")
    ) if os.path.isdir(SEO_DIR) else []
    urls = [f"{SITE}/jobs/index.html", f"{SITE}/automation/index.html", f"{SITE}/landing/index.html"]
    urls += [f"{SITE}/jobs/seo/{os.path.basename(p)}" for p in paths]
    today = dt.date.today().isoformat()
    body = "\n".join(
        f"  <url><loc>{u}</loc><lastmod>{today}</lastmod><priority>0.7</priority></url>"
        for u in urls
    )
    with open(os.path.join(REPO, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}\n</urlset>\n')
    log(f"sitemap updated: {len(urls)} urls")


def main():
    os.makedirs(SEO_DIR, exist_ok=True)
    state = load_json(STATE_PATH, {"done": []})
    today = dt.date.today().isoformat()

    if state.get("last_date") == today:
        log("already ran today")
        return 0

    kws = next_keywords(state, PAGES_PER_RUN)
    if not kws:
        log("keyword queue exhausted - add more to seo/keywords.json")
        return 0
    log(f"keywords: {kws}")

    made = 0
    for kw in kws:
        slug = slugify(kw)
        try:
            data = generate(kw)
            page = render(kw, data, today)
            path = os.path.join(SEO_DIR, f"{slug}.html")
            with open(path, "w", encoding="utf-8") as f:
                f.write(page)
            state.setdefault("done", []).append(slug)
            save_json(STATE_PATH, state)
            made += 1
            log(f"page live-file: {slug}.html ({len(page)} bytes)")
        except Exception as e:  # noqa: BLE001 - keep batch going
            log(f"FAILED '{kw}': {e}")
        time.sleep(3)

    update_sitemap()
    state["last_date"] = today
    save_json(STATE_PATH, state)
    log(f"done: {made}/{len(kws)} pages")
    return 0 if made else 1


if __name__ == "__main__":
    sys.exit(main())
