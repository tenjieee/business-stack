# PENDING-QUEUE (FIFO — next session picks up top first)

- [ ] OWNER ACTION: Re-enable/activate Brevo SMTP/sending platform (contact@brevo.com per API error). Sending currently disabled; blocks outreach, follow-ups, and owner summary emails.
- [ ] OWNER ACTION: Configure `GMAIL_USER` and `GMAIL_APP_PASSWORD` (IMAP) so replies can be checked (24h SLA risk).
- [ ] Mark `awaytravel.com` / `hello@awaytravel.com` as removed-invalid (hard bounce 2026-12-31). Do not contact again.
- [ ] When sending is restored: verify no replies missed during Gmail-blocked window; then resume follow-ups for 2026-12-31 batch on 2027-01-02/03 if no reply (follow-up #1 only, max 2 total).
- [ ] Confirm whether any Razorpay payment should map to Revenue Leak Audit (none detected).
- [ ] 2027-01-01: Cold outreach BLOCKED — Brevo account under review, sending paused (403 permission_denied). I replied to compliance@t.brevo.com requesting unblock. Next session: re-test canary send FIRST; if unblocked, today's 100-send quota (unused) becomes the first batch of 2027-01-02, from `buildlab@joinbuildlab.in` only, IN D2C small-business segment only.
- [ ] 2027-01-02/03: Follow-up #1 to the 2026-12-31 batch (10 recipients, minus bounced awaytravel.com) — only if no reply, max 2 follow-ups total, only if Brevo is unblocked.
- [ ] Owner summary for 2027-01-01 was sent via Gmail SMTP (Brevo canary failed) — keep using Gmail SMTP for summaries until Brevo review completes.
- [ ] When Brevo unblocks: verify no replies were missed during the Gmail-blocked window (IMAP now works; re-run inbox check for 31-Dec → unblock date).
