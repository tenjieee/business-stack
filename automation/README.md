# Lead-to-Booking Automation — Product

**One-liner:** Har lead ka **2 second mein jawab** + automatic booking.

## What's in this folder

| File | Purpose |
|------|---------|
| `lead-to-booking-workflow.json` | Import into n8n → the whole product |
| `README.md` | This file — build + sell instructions |

## The flow (what the client gets)

```
Customer fills form / sends message
        ↓  (~2 seconds)
AI auto-reply sent (email + chat)
        ↓
AI asks qualifying questions (name, need, time)
        ↓
Lead logged to Google Sheet (CRM)
        ↓
Owner alerted (Slack/Telegram)
        ↓
Booking link → slot booked in calendar
        ↓
If no reply in 6h → automatic follow-up
```

## Pricing (owner directive)

- **Setup:** ₹75,000 one-time
- **Monthly:** ₹25,000/month (maintenance + support)
- **Free trial:** 7 days, no card (trust reversal)

## Build steps (for a new client, ~4 hours)

1. Import `lead-to-booking-workflow.json` into their n8n
2. Replace `{{SHEET_ID}}` with client's Google Sheet
3. Connect SMTP (Brevo) + Slack/Telegram credentials
4. Set `{{BOOKING_LINK}}` to their Cal.com/Google Calendar link
5. Point their form/webhook to `/webhook/lead-capture`
6. Test with 3 fake leads → verify reply < 5s, sheet rows, alerts
7. Hand over + record a 3-min walkthrough video

## Target buyers

Real estate agents, clinics/dentists, coaching/consultants,
restaurants, interior designers — anyone whose leads currently
wait hours for a reply.

## Proof of concept

The same flow already runs for our own outreach
(cloud-agent + Brevo + Razorpay), so the components are proven
in production before we sell them.
