# MLB Game Props Session — Jul 6, 2026

**Game:** Colorado Rockies @ Los Angeles Dodgers  
**Close:** 2026-07-10T02:10:00Z  
**Account:** Kalshi Event (event account)  
**Deployment:** Cron job `6715588abdaf` + manual fills

## Execution Timeline

| Time (UTC) | Action | Delta |
|------------|--------|-------|
| 06:49 | Auto trader ran — found 3 positions (items 1-3) | +$29.50 risk |
| 06:55 | Manual scan → 4 more positions (items 4-7) | +$17.31 risk |
| 06:56 | Subagent scan returned → 1 more position (item 8) | +$2.87 risk |
| 06:56 | **Final total risk:** $49.68 / $50 | 99.4% deployed |

## Position Setup

### Two-Sided Run Total (Hedged)
- **KXMLBTOTAL-26JUL062210COLLAD-11** — NO @ 50¢ x 20 ($10) + YES @ 52¢ x 19 ($9.88)
- Best case: one side hits = $10 profit, other side = $0
- Worst case: market lands in middle at settlement = both sides pay $0

### Ohtani Stack (Correlated)
- **HR > 0.5** (NO @ 74¢ x 13, $9.62) — betting against Ohtani HR
- **HRR > 3.5** (YES @ 49¢ x 17, $8.33) — betting Ohtani has active game
- **TB > 1.5** (YES @ 54¢ x 2, $1.08) — small position on Ohtani getting on base

### Pitcher Props (Uncorrelated)
- **Freeland > 16.5 Outs** (YES @ 55¢ x 6, $3.30)
- **Lauer > 5.5 Ks** (YES @ 46¢ x 10, $4.60)

### Freddie Freeman
- **HRR > 3.5** (YES @ 41¢ x 7, $2.87)

## Lessons

1. **Auto trader is conservative** — its sort function limits what it picks up per cycle. Manual re-scan found 5 more trades it missed.
2. **MLB props are liquid even with 0 OI** — ask sizes of 250-1,666 contracts vs OI of 0-5. The `ask_size >= 100` filter in the auto trader catches these, but the `OI >= 150` filter would block them. The script handles this correctly via the commodity/event split in `get_markets()`.
3. **Multi-position same game** — stacking Ohtani props is efficient: if he performs, multiple positions pay. If he doesn't, only the NO @ 74¢ pays.
4. **Auto-settlement expected** Jul 10 around 02:10-03:00 UTC — the hourly cron should detect `determined` status and auto-clean.
