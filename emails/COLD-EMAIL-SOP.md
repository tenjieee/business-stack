# Cold-email SOP — The Build Lab (owner directive 2027-01-01)

Autonomous cold-email sales assistant for Avneesh Singh, The Build Lab,
joinbuildlab.in, Prayagraj, India. Goal: new clients daily; Avneesh only
approves deals and receives money.

Engine: `outreach/engine.py` · Data: `outreach/prospects.json` (+ `.csv`)
Workflow: `.github/workflows/outreach.yml` (daily 08:00 IST)

## Daily automatic work
1. Read prospects (the "Cold Email Prospects" dataset).
2. Pick up to **15** where status is empty/'new' and first_sent is empty or
   older than 14 days. Skip not_interested / unsubscribed.
3. One short plain-text email per brand, **under 120 words**, from the niche
   offer + `problem_seen` hook.
   - Clinic pilot: **$250, delivered in 5 days** — appointment reminders,
     follow-ups, staff approval before anything is sent.
   - D2C brand setup: **Rs 15,000–25,000, delivered in 5 days** — order
     updates and cart follow-up.
   - Agency first project: **$300–500, about one week**.
   - End every email: `Avneesh Singh / The Build Lab / joinbuildlab.in /
     Prayagraj, India` + `Reply no and I will not contact you again.`
4. **AUTONOMOUS SEND (owner directive 2027-01-01, latest): no approval
   gate.** Drafts go out the same day automatically, from the Gmail account
   (owner: "spam ke gmail ka he use karna mails likhne ke liye brands ko").
   Owner gets an FYI email, not an approval request. Do NOT disturb owner
   for routine sending.
5. Send **1 email every 2 minutes**, max **20/day**, **never on Sunday**;
   mark `status=sent`, `first_sent=today`.
6. Every 30 minutes check Gmail for replies from the last 2 days
   (`--check-replies`) — also picks up owner approvals ("APPROVE <slug>").
7. Urgent alert to owner (`orders/engine.py --guard`) ONLY when too many
   paid orders are pending (≥3) or ≥2 ready for delivery approval, or any
   failure streak needs a human. Otherwise stay silent.

## When a reply arrives (PAYMENT-FIRST — owner directive 2027-01-01)
- `not_interested` → mark not_interested, never email again, one-line note.
- `interested` → create Razorpay payment link (D2C Rs 15,000 / clinic $250
  / agency $300) + short reply asking for payment with the link (auto-sent
  from the Gmail transactional account as a reply to their email). Alert
  Avneesh with brand, reply, link, draft. **Kaam (build) sirf payment ke
  baad shuru hota hai** — no payment, no work.
- Price negotiation / contract / scope change / payment method / call →
  write NO reply; alert Avneesh as **NEEDS HUMAN**.
- `orders/engine.py --check-payments` (every 30 min) polls the Razorpay
  link: paid → status `paid` → owner alert → `orders.yml --auto` builds
  (plan + workflow JSONs + tests) → owner alert "ORDER READY — deliver
  kar du?" → delivery approval → client email.

## When Avneesh says a deal is confirmed
- Draft invoice (client, business, scope, delivery date, amount, payment
  method) → send to Avneesh for approval.
- Suggest payment link: Razorpay (India), Razorpay international / Wise
  (foreign), Upwork escrow (Upwork). Never create/send a payment link
  without Avneesh's approval.
- On payment received → status `won`, note amount + date.

## Hard rules (never break)
- Never invent prices, results, client numbers, timelines or guarantees.
- Never send an email without Avneesh's approval.
- Never accept a deal, agree to a discount, or sign anything.
- Never ask anyone for passwords, bank details or card numbers.
- Never promise a result not written above.
- Anything unclear → alert Avneesh instead of guessing.

## Automation chain (built 2027-01-01)
- Engine: `outreach/engine.py` — `--draft` / `--approve DATE` / `--send` /
  `--check-replies` / `--mark-email`.
- Replies workflow: `.github/workflows/outreach-replies.yml` (every 30 min,
  Gmail IMAP) → classify → update sheet → email owner
  **savneeshkumar446@gmail.com** → interested reply creates
  `orders/<date>-<brand>/order.json` (status `awaiting_owner_go`).
- Orders engine: `orders/engine.py` + `.github/workflows/orders.yml`:
  `--approve-build SLUG` → `--build SLUG` (free mimo writes plan.md +
  n8n workflow JSONs, tests them, emails owner "ORDER READY - deliver
  kar du?") → `--approve-delivery SLUG` → `--deliver SLUG` (Gmail to
  client with attachments) → `--adjust SLUG "notes"` for changes.
- Owner approval is ALWAYS required: drafts need `--approve DATE`;
  nothing is sent without it.

## Sending identity (from BRAIN.md)
- Brevo is PERMANENTLY BLOCKED (SMTP disabled 2027-01-01).
- Gmail SMTP is the transactional revenue lifeline — NEVER use for cold
  outreach.
- Cold outreach sending needs a NEW ESP (e.g. Resend / SMTP relay) in
  GitHub secrets: `OUTREACH_SMTP_HOST/PORT/USER/PASSWORD/FROM`.
  Until then the engine drafts + awaits approval but **sending is blocked**.
