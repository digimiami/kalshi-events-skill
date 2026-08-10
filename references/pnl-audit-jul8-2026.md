# P&L Audit — Jul 8, 2026

## Summary

49 MLB props settled via Kalshi portfolio. **Overall: ~53% Yes / 47% No hit rate.** With 50¢ average entry prices and spread costs, the bot was **losing money** due to the hedging bug (buying both YES and NO on the same ticker).

## Performance by Market Type

| Market Type | Games | Yes Hit | No Hit | Hit Rate | Verdict |
|-------------|-------|---------|--------|----------|---------|
| HR props (KXMLBHR/RR) | 8 | 5 | 3 | **62%** | ✅ Best category |
| Run spread (KXMLBSPREAD) | 8 | 5 | 3 | **62%** | ✅ Strong |
| Strikeout props (KXMLBKS) | 10 | 5 | 5 | **50%** | Random — no edge |
| Outs props (KXMLBOUTS) | 4 | 2 | 2 | **50%** | Random |
| Total runs (KXMLBTOTAL) | 7 | 3 | 4 | **43%** | Below average |
| TEMP weather (KXTEMP) | 5 | 0 | 5 | **0%** | 🚩 REMOVED |

## Hedging Bug Impact

Before fix (Jul 8), the bot bought both YES and NO on the same ticker:

| Market | YES | Cost | NO | Cost | Total Risk | Max Payout | Max Profit |
|--------|-----|------|----|------|------------|------------|------------|
| Sasaki 6+ Ks | 20x@48¢ | $9.60 | 18x@53¢ | $9.54 | $19.14 | $20.00 | **+$0.86** |
| Seymour 6+ Ks | 20x@48¢ | $9.60 | 18x@55¢ | $9.90 | $19.50 | $20.00 | **+$0.50** |
| Warren 6+ Ks | 29x@34¢ | $9.86 | 14x@68¢ | $9.52 | $19.38 | $20.00 | **+$0.62** |

With bid-ask spread, actual EV is negative — one side always loses ~$9.50+, the other wins at most $10. Net: **small loss guaranteed per trade.**

**Fix applied Jul 8:** `find_trades()` now picks ONE side per ticker.

## Metrics for Future Comparison

| Metric | Value |
|--------|-------|
| Total settlements analyzed | 200 |
| MLB prop settlements | 49 |
| Non-MLB (crypto, weather, esports, etc.) | 151 |
| Bot start balance (approx) | ~$191 |
| Current balance (Jul 8) | $169.42 |
| Portfolio value | $66.19 |
| Drawdown | ~$22 (11.5%) |

## TEMP Weather (Removed)

5 TEMP NYC temperature markets, all settled NO:
- KXTEMPNYCH-26JUN2408-T66.99 → NO
- KXTEMPNYCH-26JUN2609-T69.99 → NO
- KXTEMPNYCH-26JUN2609-T71.99 → NO
- KXTEMPNYCH-26JUN3008-T76.99 → NO
- KXTEMPNYCH-26JUN3008-T77.99 → NO

**Do not re-enable without positive EV evidence.**
