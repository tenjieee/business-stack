# Buildlab — Experiments Board

Each experiment = one change + metric + deadline. The CEO agent updates this
daily: keep what works (double down), kill what fails by the kill date and
start the next one. Rules + kill defaults are in `CEO-PLAYBOOK.md`.

---

## EXP-001 — Cold email: decision-maker contacts (not support@)
- **Hypothesis:** emails to enriched business/founder-level contacts get a
  higher reply rate than support@ inboxes.
- **Change:** enrichment (`outreach/enrich.py`) found 17+ better contacts;
  new prospects use them; generic inboxes get the "forward to founder" line.
- **Started:** 2027-01-02
- **Metric:** reply rate over next ≥90 emails sent.
- **Kill/decide date:** 2027-01-14
- **Status:** running
- **Result:** —

## EXP-002 — SEO pages 3/day (salary / eligibility / how-to queries)
- **Hypothesis:** long-tail Indian job queries bring organic visitors who
  convert into Job Select buyers.
- **Change:** `seo-factory` builds 3 pages/day -> jobs/seo/ + sitemap.
- **Started:** 2027-01-01
- **Metric:** organic visits/sales (Search Console not connected — proxy: first
  sale/inquiry from SEO; page count + index coverage).
- **Kill/decide date:** 2027-02-01
- **Status:** running
- **Result:** —

## EXP-003 — Follow-up sequence (day 3, day 7)
- **Hypothesis:** follow-ups lift replies (most cold replies come from them).
- **Change:** `outreach --followup` runs daily 10:00 IST; stops on reply.
- **Started:** 2027-01-04 (first follow-ups due day 3 after Jan 1 send)
- **Metric:** replies from follow-up vs first email.
- **Kill/decide date:** 2027-01-18
- **Status:** running
- **Result:** —
