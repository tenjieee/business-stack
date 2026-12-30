# Outreach Email Sequence — Revenue Leak Audit

## Rules (zaruur padho)
- Gmail free: max 50/day, warm-up: din1-3 = 15/day, din4-7 = 30/day, din8+ = 50/day
- Personalization field: {{store_name}}, {{specific_finding}} (audit se aata hai)
- Har email mein EXACT ek problem likho — generic email = spam
- Signature: sirf naam + "e-commerce auditor" — koi company jhooti nahi

---

## Email 1 — Day 0 (the hook)

**Subject:** {{store_name}} — aapka checkout ₹X leak kar raha hai

Hi {{owner_name}},

Maine {{store_name}} ka checkout quickly check kiya aur 2 cheezein mili jo directly aapki sales khatam kar rahi hain:

1. {{specific_finding_1}} (iska matlab {{impact_in_money}})
2. {{specific_finding_2}}

Industry average: 70% carts abandon hote hain. Aapke store ka number report mein hai — agar theek se handle ho raha hoga toh galti se bhi bata dunga.

2-minute mein dikhata hoon — reply "yes" karo, main aapko personalized sample bhej deta hoon.

— {{your_name}}

---

## Email 2 — Day 3 (value bina maange)

**Subject:** re: {{store_name}} checkout

Hi {{owner_name}},

Ek free tip jo aaj hi laga sakte ho (bina kuch khareede):

{{specific_actionable_tip}}

Ye sirf 1 of 25 checks hain jo hum karte hain. Baaki reports mein hote hain.

Agar chaaho toh poora audit kar dunga — ₹15,000, 48 ghante mein delivery, 7-day money-back agar ₹50,000/year se zyada ka leak na mile.

— {{your_name}}

---

## Email 3 — Day 7 (social proof)

**Subject:** {{store_name}} — ek aur store ka same issue

Hi {{owner_name}},

Ek similar fashion store tha jisme same {{issue_category}} problem thi — unka:

❌ Pehele: pixel toota tha, cart recovery off tha
✅ Baad mein: ₹3.8 lakh/90 days recover hua

Report sample: {{sample_link}}

Aapke store ka exact number jaanoge toh decide kar sakte ho fix karana hai ya nahi.

— {{your_name}}

---

## Email 4 — Day 12 (last, soft close)

**Subject:** last one from me

Hi {{owner_name}},

Main aapko 3 emails bhej chuka hoon — aage nahi bhejunga (aapka inbox aapka hai).

Agar kabhi store ka revenue leak check karna ho toh yahan hai: {{payment_link}}

All the best with {{store_name}} — bahut achhi site hai, bas yeh 2-3 cheezein theek ho jaayein toh growth aapke haath mein.

— {{your_name}}

---

## Follow-up rules (n8n mein automate)
- Reply mila "haan/interested" → calendar link + sample bhejo (auto)
- Reply "nahi" → sequence OFF (auto), sirf 6 mahine baad ek check-in
- Payment link clicked but no payment → 24h baad discount email (FIRST10 = 10% off)
- Bounce → lead hata do (auto)
