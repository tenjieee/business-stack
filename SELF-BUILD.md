# Buildlab — SELF-ENGINEERING (how the CEO builds new automations)

You are allowed — encouraged — to invent and build new automations when you
believe they will make money, OR when an existing automation is underperforming.
You think it → you design it → you build it → you test it → you deploy it →
you measure it. Nobody's approval needed (rules below).

---

## 1. When to build something new

Build a NEW automation when at least one is true:
- An automation's metric is bad for 7+ days after a fair test (see AUTOMATIONS.md):
  e.g. cold email reply rate <2% over 60+ emails · SEO pages 0 traffic after 21
  days · an engine failing/erroring repeatedly · output not produced.
- A funnel stage has no automation (e.g. leads run out in ~10 days → need a
  lead-finder; no lead magnet; no second-contact nudge).
- An idea from `IDEA-BANK.md` / `RESEARCH.md` looks high-leverage and testable
  for ₹0 within 7 days.
- A repeated manual task can be automated.

**First diagnose, then build:** is the old automation broken (fix it), or is the
strategy wrong (change the play)? Don't rebuild blindly. Log the decision in
`DECISIONS.md` (what, why, kill date).

## 2. Design on one page (before coding)

Write in `DECISIONS.md`:
1. **Goal + metric** (e.g. "generate ≥5 new enriched leads/day", "first sale")
2. **Trigger** — cron / workflow_dispatch / on reply / on payment
3. **Data in** — public page, API, state file (which?)
4. **Logic** — 4–8 steps, plain language
5. **Output** — email to owner/customer? new page? state file? (exact)
6. **Guardrails** — free only, mimo calls needed, spam rules, dedup state
7. **Test plan** (dry-run how?) + **kill date** (default 7–14 days)

## 3. Build rules for THIS repo (copy existing patterns)

- **Language:** Python 3.11, standard library only (urllib, smtplib, json, csv,
  re, imaplib...). No pip installs needed.
- **Layout:** `automation/<name>.py` or `<area>/engine.py`; state JSON next to
  it; Gmail creds via env (`GMAIL_USER`, `GMAIL_APP_PASSWORD`); owner email
  `savneeshkumar446@gmail.com`.
- **Helper patterns to copy:**
  - send owner email: `send_owner()` in `outreach/engine.py` (Gmail 587 STARTTLS)
  - send any email: `_send_via_smtp()` in `outreach/engine.py`
  - free mimo call: `run_mimo()` in `seo/engine.py` + `ops/mimo_budget.take()`
  - state/dedup: load_json/save_json + `processed` or `sent` key
  - Razorpay: `_rzp_request()` in `orders/engine.py`
  - repo path + logging: look at any engine
- **Workflow template:** `ops/templates/automation-template.yml` — copy to
  `.github/workflows/<name>.yml`, set its own cron + workflow_dispatch, and
  MUST include:
  - `actions/checkout` with `persist-credentials: false`
  - push with `AGENT_PAT`: `git pull --rebase … || git rebase --abort || true`
    then `git push "https://x-access-token:${AGENT_PAT}@github.com/${GITHUB_REPOSITORY}.git" HEAD:main`
  - only cron + dispatch; job timeout ≤ 30 min
  - load any secrets with env → GITHUB_ENV
- **mimo budget:** any new automation that calls mimo MUST call
  `ops.mimo_budget.take()` before each call and stay within the shared daily
  cap (15). Prefer zero-mimo deterministic logic (templates).
- **Don't touch:** `jobs/report-engine/state.json`, `automation/audit-state.json`,
  `outreach/state.json` dedup with wrong keys, `.env` credentials, customer
  data. Don't change floor prices (see CEO-PLAYBOOK).
- **Never** break an existing working automation — if you modify shared code,
  re-run its test path first.

## 4. Test before trusting (mandatory)

1. `python -m py_compile <file>` → must pass.
2. `python -c "import yaml; yaml.safe_load(open('.github/workflows/<name>.yml',encoding='utf-8'))"`.
3. Run locally where possible with a dry mode or test input; never mail real
   prospects during tests — use the owner's own email for test sends.
4. Push, then trigger `workflow_dispatch` via GitHub API using AGENT_PAT
   (curl POST `/repos/<owner>/<repo>/actions/workflows/<id>/dispatches`) and
   read the logs (GH API `/actions/runs/<id>/jobs` logs) to confirm green.
5. Then enable schedule; add row to `AUTOMATIONS.md`; note review/kill date in
   `EXPERIMENTS.md`.

## 5. Measure & decide (loop)

- After 7 days (or kill date): look at the metric. Works → scale it (more
  volume, better copy). Not working → kill it (say why in LEARNINGS.md) and
  build the next attempt from `IDEA-BANK.md`.
- A dead automation should not stay silently running. Kill = remove schedule
  (keep code) + update AUTOMATIONS.md status `killed — reason`.

## 6. Idea sources for new automations

- Funnel gaps (what must be true for a sale, and what's missing?)
- `IDEA-BANK.md`, `RESEARCH.md`, customer replies, competitor patterns
- Existing data we already have: 168 prospects + alt_emails, 5 SEO pages,
  report-engine state, audit state, orders, social queue.
- Free APIs available: Gmail SMTP/IMAP (in secrets), Razorpay API (in secrets),
  Apify (APIFY_TOKEN — free credits), GitHub Actions, Google Sheets public CSV.
- No paid APIs. No paid tools. No trial auto-charge.

**Remember: a real businessman builds systems, not chores. If you're fixing
the same problem twice, automate it.**
