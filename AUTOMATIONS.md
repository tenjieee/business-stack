# Buildlab — AUTOMATION REGISTRY (living · CEO keeps this updated)

Every automation we run. CEO reviews performance (weekly or before building
anything new) and records: is it working? what does it produce? fix, replace
or kill?

| # | Automation | Where | Trigger (IST) | What it does | Status (seed 2027-01-01) |
|---|---|---|---|---|---|
| 1 | Job Select Report Engine | `.github/workflows/report-engine.yml` + `jobs/report-engine/engine.py` | every 15 min | Form response → free-mimo report → PDF → Gmail to customer + owner BCC | ✅ live, test passed 2027-01-01 |
| 2 | Automation Audit engine | `.github/workflows/audit-engine.yml` + `automation/audit-engine.py` | 08:50 & 16:50 | ₹7,500 audit responses → blueprint + workflow JSONs → PDF + email | ✅ live, test passed 2027-01-01 |
| 3 | SEO factory | `.github/workflows/seo-factory.yml` + `seo/engine.py` | 09:30 daily | 3 new SEO pages/day from keyword queue + sitemap | ✅ live — 5 pages live, no traffic data yet (indexing window) |
| 4 | Social engine | `.github/workflows/social-engine.yml` + `social/engine.py` | 11:00 daily | 4 posts generated (X/LinkedIn/Reddit/Threads) | ⚠️ posts generate but publish blocked — needs accounts |
| 5 | Outreach (cold email) | `.github/workflows/outreach.yml` + `outreach/engine.py` | 08:00 daily | 15 drafts + auto-send via Gmail (enriched contacts), 2-min gap, ≤20/day | ✅ live — 15/15 sent Jan 1, 0 replies yet |
| 5b | Outreach follow-ups | same workflow | 10:00 daily | day-3 and day-7 follow-up if no reply | ⏳ first due Jan 4 |
| 6 | Outreach replies + payments + guard | `.github/workflows/outreach-replies.yml` | every 30 min | Gmail IMAP replies → classify → payment link + auto-reply → owner alert; Razorpay check-payments; guard urgent | ✅ live — first run OK |
| 7 | Orders (build & deliver) | `.github/workflows/orders.yml` + `orders/engine.py` | every 2h + dispatch | paid orders → plan + n8n workflow JSON + tests → owner approval → deliver via Gmail | ✅ ready — no paid orders yet |
| 8 | Cloud CEO Agent | `.github/workflows/cloud-agent.yml` | 07:00 daily | autonomous CEO loop (see CEO-PLAYBOOK.md + CEO-MIND.md) | ✅ next run 2027-01-02 |
| 9 | Email enrichment | `outreach/enrich.py` | manual/CEO | public store pages → better contact emails | ✅ run once — 17+ better contacts found |
| 10 | mimo budget guard | `ops/mimo_budget.py` | every mimo call | shared daily cap 15 calls across engines | ✅ live |
| 11 | GitHub Pages deploy | built-in | on push | publishes pages | ✅ live |
| 12 | Wake n8n (manual) | `.github/workflows/wake-n8n.yml` | manual only | n8n codespace (asleep) | ⏸ dormant — not needed |
| 13 | Keyword harvester | `.github/workflows/keyword-harvest.yml` + `seo/keyword_harvest.py` | 06:15 daily | Google autocomplete (free, no key) → fresh long-tail keywords prepended to `seo/keywords.json` | 🆕 built + tested 2027-01-02, zero mimo; kill/decide 2027-01-16 |

## Performance review log (CEO fills)
- 2027-01-02: outreach 15 sent / 0 human replies (2 ticketing auto-acks) —
  reply stage is the bottleneck, EXP-001 continues; SEO factory healthy (5
  pages, queue now 49 with harvester); social still blocked on accounts;
  report/audit engines green; **new #13 keyword harvester** deployed (test
  passed); flag: outreach persist step failed 01-01 — watching AGENT_PAT.
- 2027-01-01 (seed): outreach 15 sent / 0 reply (day 1 — no verdict yet);
  SEO 5 pages (indexing window); social blocked; report + audit engines tested OK.

## Candidate automations waiting in IDEA-BANK.md
- salary-in-hand calculator page (lead magnet)
- eligibility quiz page
- second-contact nudge (alt email after day 7)
- WhatsApp/phone number collection from store contact pages
- new lead batch via APIFY_TOKEN (free credits) → enrich → pool
