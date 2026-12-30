# AI Business Stack - Setup Status

## Components

| Component | Status | Notes |
|---|---|---|
| n8n (outreach automation engine) | ⏳ Installing to `E:\npm-global` (C: drive full!) | Start with `START.bat` → http://localhost:5678 |

## ⚠️ DISK ISSUE
- C: drive: 0 GB free (install failed once with ENOSPC)
- npm cache cleaned (freed ~1.16 GB)
- n8n installing to E: drive (LOCAL dev copy — laptop band ho tab bhi kaam chalta rahe)
- ACTION NEEDED BY USER: free up C: drive space (Downloads, old files)

## ☁️ HOSTING DECISION (2026-12-30): GitHub Codespaces
- User cannot keep laptop on 24/7; Oracle rejects their card
- CHOSEN: GitHub Codespaces free quota — 120 core-hours/month, NO card required
  (verified: community reports running without payment method on file)
- Auto-start: .github/workflows/wake-n8n.yml (daily 5:30 AM IST cron)
  requires: repo secret CODESPACES_PAT (PAT with codespace scope) + var CODESPACE_NAME
- Auto-stop: codespace inactivity timeout (default 30 min) — quota bachti hai
- Need: 1 GitHub account (free, no card) from user
| 9 outreach workflow templates | ✅ Cloned → `apify-n8n-outreach-workflows/templates/` + `/workflows/` | Import into n8n: open n8n → New Workflow → paste JSON |
| Headquarters CRM | ⚠️ Cloned but needs Docker + Supabase (not installed on this machine) | Options: install Docker Desktop, OR use a lighter CRM |
| Cal.com (booking) | ⬜ Not installed | Needs Docker too - defer until first client |
| Invoicing (mavri/inkvoice) | ⬜ Not installed | Defer until first client |

## Outreach workflow templates (ready to import)

From `apify-n8n-outreach-workflows/`:

**templates/**
- n8n-website-email-extractor.json - website se email/phone/social nikalo
- n8n-ats-jobs-monitor.json - company hiring se intent signal
- n8n-github-developer-leads.json - developer leads
- n8n-sec-form-d-funding-alerts.json - naye funded startups (budget hote hain)
- n8n-podcast-host-emails.json - podcast hosts (coaching/service selling)

**workflows/**
- shopify-revenue-leak-audit.json - Shopify stores ko audit offer karo
- b2b-dns-ats-intent-enrichment.json - domain enrichment
- woocommerce-wp-plugin-audit.json - WP store audit
- geo-ai-readiness-audit.json - AI readiness audit (2026 ki demand)

## Credentials status (2026-12-30)
- Razorpay: ✅ DONE - live keys in .env (rzp_live_...)
- Gmail: ✅ DONE - tenjiekun@gmail.com (app password still needed for SMTP sending)
- GitHub: ✅ DONE - username tenjieee, classic PAT (repo+workflow) in .env
- Apify: ✅ DONE - token in .env (apify_api_U4p3...)
- Brevo: ✅ DONE - SMTP relay creds in .env (smtp-relay.brevo.com:587, user cb8540001@smtp-brevo.com)
- Telegram bot: pending (can fallback to email initially)

## Setup steps pending

1. n8n first-run: open http://localhost:5678, create owner account
2. Import 2-3 workflows (paste JSON on canvas)
3. Apify account banana (free tier) - API token daalna HTTP Request node mein
4. CRM decide karna: Docker install karo ya lightweight alternative

## Costs

- n8n: FREE (self-hosted)
- Templates: FREE (MIT license)
- Apify: free monthly tier for testing, then $0.90-2.50 per 1000 results
