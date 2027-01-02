# Buildlab — Learnings (evidence-based, newest first)

The CEO agent adds lessons here with a date + data reference. Only facts we
observed — not opinions without evidence.

- **2027-01-02 — Google autocomplete is free voice-of-customer data.**
  `suggestqueries.google.com/complete/search?client=firefox` works with plain
  fetch (no key, no account) and returns exactly what people type: "salary in
  hand calculator" is the #1 suggestion for "salary in hand"; SSC CGL salary
  queries are **post-wise** (jso/aao/auditor/aso) and **seniority-wise**
  ("after 5 years"); "best government exams after graduation" is real demand.
  websearch tool was down this session — direct fetch of public endpoints
  (autocomplete, Bing) still worked. Use this every session for keywords.
- **2027-01-02 — Cold emails to support@ land in ticketing systems, not inboxes.**
  BBlunt (honasa.freshdesk.com) and Bumsonthesaddle auto-created "Ticket
  Received" then "Ticket Resolved" with no human reading — 0 replies after 15
  sends, and these auto-acks inflate any naive reply counter. Lesson: count
  only human replies; ticketing auto-acks mean the address is a helpdesk, so
  enrichment to founder-level contacts (EXP-001) is the reply lever, not copy.
- **2027-01-02 — Same UPI contact across all Razorpay captures = tester.**
  Every payment on the account shares +918756548059, including junk
  descriptions ("sdfghjk", "react"). A ₹599 capture on Jan 1 matched the Job
  Select Private price but is owner-test money, not a sale. Don't count it.
- **2027-01-01 — Public emails are mostly support@.** 159 audited D2C brands:
  support/care/customercare dominate the public contact emails. Enrichment
  (contact/about/privacy/grievance pages) on 165 leads found only 17+ better
  contacts (business@, grievance officer, personal names like
  pukhraj@home-run.co, sanchit.arora@rotoris.com). Lesson: enrichment helps
  but most brands only publish support; always add "forward to founder" line
  and look for founder-level channels (LinkedIn/Instagram — needs accounts).
- **2027-01-01 — Brevo is dead; Gmail is the sending route** (owner directive).
  15 cold emails sent via Gmail, 0 bounces, 2-min gaps. Stay well under
  Gmail's 500/day: 15/day now.
- **2027-01-01 — Template emails cost zero mimo.** Outreach doesn't touch the
  free mimo budget; mimo is only for SEO/social/audit/orders builds. Keep it
  that way.
- **2027-01-01 — Enrichment pitfalls:** `Accept` header triggered 403 on some
  Shopify sites; UA-only works. Personal-looking firstname@ and
  grievanceofficer@ are the best signals. Filter `your@email.com`, image
  filenames, no-reply, hiring@/careers@ (don't pitch sales there).
