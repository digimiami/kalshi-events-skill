# Settlements API Quirk — Empty Detail Entries & Status Names

## Empty Detail Entries

The `/portfolio/settlements?limit=200` endpoint returns entries for recently-settled positions BUT the detail fields are all zeros/null:

```json
{
  "ticker": "KXSILVERD-26JUL0217-T58",
  "side": "?",
  "count": 0,
  "total_cost": 0,
  "payout": 0,
  "result": "?"
}
```

This happens for ~24-48 hours after settlement. The entries exist (the ticker is present) but carry no PnL data. This means:
- ✅ The settlement entry IS sufficient for the `clean_settled_trades()` dedup to remove the ticker from the state file
- ❌ You CANNOT reconstruct PnL from these entries during the window
- ✅ After ~2 days, the same endpoint returns full detail (count, cost, payout, result)

## Workaround

For real-time PnL on a just-settled day's positions:
1. Check the raw balance change: `balance_breakdown[0].balance` (parsed from string) vs yesterday's balance
2. The `portfolio_value` field (11343 = $113.43) reflects the mark-to-market of unsettled positions
3. When positions settle, `portfolio_value` drops and `balance` jumps up by the settlement amount minus any loss

## Observing the Transition

Track by comparing these two timestamps:
- `updated_ts` in `/portfolio/balance` response (Unix ms) — when balance was last updated
- Settlement time — positions typically settle ~30 min after market close

**Example** (Jul 2, 2026): Silver + Brent daily positions expired at 17:00 UTC. Settlements appeared empty within 15 min. By Jul 3 the detail should populate fully.

## Market Status Names — Critical for Cleanup

Kalshi uses at least **three** terminal status names for expired markets, and `clean_settled_trades()` must recognize all of them:

| Status | Meaning | Used By |
|--------|---------|---------|
| `finalized` | Market resolved, payout processed | Long-duration event markets (Pope, Elections, etc.) |
| `settled` | Market resolved, payout processed | Same as finalized in practice |
| `determined` | Price determined, pending settlement clearing | **Daily commodity markets** (Silver, Brent, Gold, Copper, NatGas) |

**Critical bug (Jul 3, 2026):** The original cleanup only checked `finalized` and `settled`. Daily commodities use `determined`. Five expired Silver/Brent trades stayed in the state file for 12+ hours, consuming 98% of the $50 risk cap. The scanner ran silently every 2h, found nothing new, and never reported the problem.

**Fix:** Check each known trade ticker directly via `GET /markets/{ticker}` and accept all three statuses. The direct ticker lookup is more reliable than the settlements endpoint (which may have empty entries for ~48h) or the closed-markets scan (which paginates and may miss tickers).
