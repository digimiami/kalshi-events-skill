# Events API Quirk (Discovered Jun 26, 2026)

## The Problem

The auto trader was finding ZERO real events despite Kalshi having dozens of active event contracts. All 200 markets returned by `/markets` were MVE multi-event bundles.

## Root Cause

`GET /markets?status=open&limit=200` returns a flat list of 200 markets, filtered by the search engine. Real event contracts (like `KXELONMARS-99`) have a different ticker prefix structure than MVE bundles and ARE NOT returned by this endpoint. They only appear via:

```
GET /events?limit=50&status=open
→ event_tickers: [KXELONMARS-99, KXNEWPOPE-70, KXWARMING-50, ...]

GET /markets?event_ticker=KXELONMARS-99&limit=50
→ [{"ticker": "KXELONMARS-99", "yes_bid_dollars": 0.12, ...}]
```

## Fix

Added `get_events_markets()` function that:
1. Fetches open events
2. For each event, fetches its sub-markets
3. Filters by category, OI threshold, and price activity
4. Merges results with the standard market scan

The two sources are complementary — standard scan catches near-term markets (weather, NBA, etc.), events scan catches long-duration political/sci-fi/financial events with high OI.

## Verification

```
# Before: only 0-7 MVE markets found
# After: 161 real event markets with OI across 12 categories
```

When debugging silent runs, always check which source found what — the `[SILENT]` marker means both sources returned zero qualifying markets.
