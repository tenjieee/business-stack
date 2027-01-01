# Outreach Email Sequence v3 — evidence-based
# Source: Gong (28M emails), Hunter 2026, Belkins 2026, Instantly 2026.
# Every rule below is tied to a measured effect, not a guess.

## The evidence we are designing to
| Rule | Effect | Source |
|------|--------|--------|
| No product/price pitch in first touch | pitch language cuts replies **up to 57%** | Gong 2025 |
| First email **under 80-100 words** | replies drop sharply past 100 words | Gong 2025 |
| Subject **1-4 words** | highest opens | Gong 2026 |
| Target **0-10 person** companies | **0.72%** reply vs 0.22% at 10,000+ | Belkins 2026 |
| Segments of **21-50 recipients** | **6.2%** vs 4.5% average (+158%) | Hunter 2026 |
| **Follow-ups** | **42%** of all replies come from them | Instantly 2026 |
| Send from **custom domain** | **5.2%** vs 2.5% freemail | Hunter 2026 |
| **No open-tracking pixel** | **7.4%** vs 4.4% with it | Hunter 2026 |
| One person per company (cold) | higher reply than multi-threading | Hunter 2026 |

## Hard rules
- **First touch: no price, no "audit", no features.** Only their problem.
- Subject lines: 1-4 words. No numbers in subject (cuts opens 17.9%).
- Every email ≤ 100 words until follow-up #3.
- **No open-tracking pixel** — measure replies, not opens.
- Stop the sequence the moment they reply, including "not now".
- Max 4 emails total. "STOP" or "no" = permanent removal.
- Only `buildlab@joinbuildlab.in` sends. Never freemail.

---

## Email 1 — Day 0 (their problem only, ~55 words)

**Subject:** checkout leaking

Hi,

Quick check on {{store_name}} turned up two things quietly killing carts:

- {{finding_1}}
- {{finding_2}}

Both are fixable in a day, and neither needs new ad spend.

Want me to send the numbers for your store?

— Buildlab

---

## Email 2 — Day 3 (new angle, no re-pitch)

**Subject:** re: {{store_name}}

Hi,

One more on {{store_name}}: {{finding_3}}

That one usually costs more than the first two combined, because it hits every
visitor you already pay for.

Same offer — want the numbers?

— Buildlab

---

## Email 3 — Day 7 (specific proof, still no price)

**Subject:** similar store

Hi,

A store your size had {{finding_1}}. Theirs:

- Before: {{gap_description}}
- After fixing it: ₹3.8 lakh recovered over 90 days

{{store_name}} won't match that number exactly — but you'd know yours in 48
hours.

Interested? Reply "yes".

— Buildlab

---

## Email 4 — Day 11 (clean close)

**Subject:** last one

Hi,

Three emails from me — that's it, your inbox is yours.

If you ever want the {{store_name}} leak check: {{payment_link}}
₹15,000 · 48 hours · full 25-point report with rupee impact ranking.

All the best with the store — it's a good one.

— Buildlab

---

## Why price only appears in Email 4
The first three emails earn the right to pitch by talking about *their* problem.
Gong's data is unambiguous: leading with your product, price or ROI claims is
the single biggest way to lose the reply. Email 4 is the close, and by then
they have seen three problem-focused touches.

---

## Reply handling (same session, always)
| Reply | Action |
|-------|--------|
| "yes" / interested | Confirm scope + send `payment_link` immediately |
| Question | Answer from `emails/faq.md` |
| "no" / "STOP" / unsubscribe | **Permanent removal** — never contact again |
| Auto-reply / out-of-office | Do nothing, keep sequence running |
| Bounce | Remove lead |

## Objection handling (Email 4 + FAQ only, never Email 1)
- **Price** → ₹15K vs ₹50K+/year leak — the report names every leak with rupee impact
- **"I get these all day"** → three emails were about your store, not us
- **Trust** → 48-hour delivery, 25-point report, findings before any next step
- **Timing** → 5 audits/month, state the real remaining slots

## Segment rules (build the list this way)
- **Company size 0-10 people** first. Founder/owner as the contact.
- One person per company. Never mail two people at the same store.
- 21-50 recipients per segment, sharing role + size + situation.
- Skip anything that looks like a brand you have heard of.
- Verify every address before sending; bounces damage the domain.
