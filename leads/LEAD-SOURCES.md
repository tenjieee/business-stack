# Lead Sources — What Works, What's Dead (tested 2026-12-31)

Lead supply = the binding constraint at 100 sends/day (~700/week).
Use this file first; do not re-test dead sources.

## DEAD (do not waste quota)

| Source | Why dead |
|--------|----------|
| `storedetector.com/shopify-stores/india` | Only ~478 domains total (no real pagination — `?page=` beyond 1 returns the same 515 links). Emails exhausted: 171 leads harvested, remaining domains return `emails: []` from the audit actor. |
| `clearpath~shopify-store-leads` | Caps at 26 rows/run, ignores `country`/`maxItems` variations, returns the same global stores. `contacts` field is usually null. |
| `insanedev~shopify-store-list` | Has an `emails` field (best schema seen) but `{"countries":["IN"]}` returns only 4 unique stores regardless of `offset`/`limit`. Country filter seems to mean ships-to, not store country. Unknown input schema — `exampleRunInput` is a placeholder. |
| `zaver.api~shopify-store-finder` | Ignores country filter (returns US/DE/GB), no emails (`emailsSeed` only). Junk domains (shopify.com, w3.org). |
| `pnda~shopify-woocommerce-stores` | 26 rows, ignores country, mostly US stores. |
| `storeinspect~shopify-store-search` | Returned 0 items with country input. |
| `bbird923~shopify-outreach-audit-engine` on old domains | Works fine technically, but storedetector's remaining domains have no emails on contact pages. Batches of ≤6, async start+poll only (sync times out >6 domains). |

## ALIVE (use these)

| Source | How | Yield |
|--------|-----|-------|
| **Direct contact-page scrape** (Python, 12-30 threads) | Fetch homepage + `/contact` + `/pages/contact`, regex `mailto:` + email pattern | ~8-21 emails per 100 domains. Rate-limited but FREE and repeatable. |
| **`bbird923` audit actor on FRESH domains** | batches of ≤6, async start + poll 10s, `checkContactPage: True` | ~5-11 new leads per 6-domain batch when domains are fresh. |
| **`insanedev~shopify-store-list` WITHOUT country filter** | `{"limit":50}` returns ~50 global stores with `emails` — filter `country=="IN"` locally | Low IN ratio (~8%) but emails are real. Worth1 run/week. |

## Sourcing rules for the daily agent

1. Check `leads/pool.json` active count first. If active < tomorrow's target,
   sourcing outranks sending (BRAIN rule).
2. Order of attack:
   a. Direct scrape of any untried domain list (mail is free).
   b. `bbird923` audit actor on fresh domains, ≤6/batch, async.
   c. `insanedev` no-filter run → local IN filter → add emails.
3. Save with atomic write (`tmp` + `os.replace`) — pool.json corruption from
   disk-full already happened once (2026-12-31). Never `json.dump` direct.
4. Push after every harvest session so GitHub has tomorrow's supply.
5. New sources: test ONE batch before committing quota; log result here.

## Demand side (if supply stays tight)

- Lower daily sends rather than burn quota on bad lists (bounce >5% rule).
- Quality > quantity: ICP-filtered leads (Indian D2C, founder-led) convert;
  random global stores waste sends.
