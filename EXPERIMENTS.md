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

## EXP-004 — Salary in Hand Calculator lead magnet (free tool page)
- **Hypothesis:** Google autocomplete's #1 suggestion for "salary in hand" is
  "salary in hand calculator" — a free calculator page ranks and converts
  Job Select buyers (they came for a salary number, we sell the full report).
- **Change:** built `jobs/salary-calculator.html` (7th CPC pay levels, DA/HRA,
  NPS + new-regime tax → in-hand estimate), linked from 2 salary SEO pages +
  sitemap. CTA → Job Select ₹599+.
- **Started:** 2027-01-02
- **Metric:** organic visits to the calculator → click-through to
  `jobs/index.html` → first sale from it (proxy: any inquiry mentioning it).
- **Kill/decide date:** 2027-01-23 (21-day SEO window)
- **Status:** running
- **Result:** —

## EXP-005 — Keyword harvester automation (autocomplete → SEO queue)
- **Hypothesis:** harvesting what people actually autocomplete beats our
  guessed keyword list; keeps the 3-pages/day factory fed past the ~2-week
  static queue.
- **Change:** new `seo/keyword_harvest.py` + `.github/workflows/keyword-harvest.yml`
  (cron 06:15 IST, zero mimo, prepends ≤12 fresh keywords/day to
  `seo/keywords.json`, dedup + junk filter).
- **Started:** 2027-01-02 (built + tested: py_compile, yaml, dry-run, live run
  added 12 → queue 49)
- **Metric:** queue depth stays >20 pages; ≥5 new keywords/day accepted by
  seo-factory; traffic/sales from harvested pages vs guessed pages.
- **Kill/decide date:** 2027-01-16 (if it adds junk or starves, kill)
- **Status:** running (deploy: needs workflow file on main via session persist)
- **Result:** —
