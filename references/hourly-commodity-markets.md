# Hourly Commodity Markets on Kalshi

Discovered Jul 20, 2026. These are high-frequency commodity markets on Kalshi that expire **every hour** (not daily).

## Prefixes

- `KXGOLDH` — Gold hourly (spot gold price bands)
- `KXSILVERH` — Silver hourly (spot silver price bands)
- `KXWTIH` — WTI Crude Oil hourly

## Key Characteristics

| Property | Hourly (H) | Daily (D) |
|----------|-----------|-----------|
| Expiry | Every hour on the hour | 14:00 UTC daily |
| OI at open | 0 (per-contract) | 0 (per-contract) |
| LP depth | 500 contracts | 500 contracts |
| Spread | 3-4¢ | 3-4¢ |
| Close window | 1-2 hours | 24 hours |
| Volume | ~50-75 | ~50-100 |

## Trading These Markets

1. **Must add prefix to COMMODITY_PREFIXES** — otherwise `get_markets()` filters them out (OI=0, not recognized as commodity)
2. **Price bands**: Each hourly market has a central strike price (e.g. `T57.299` = silver at $57.299/oz). YES bets on price going above, NO below.
3. **Bid-ask cluster**: ~15 strikes per hour, prices form a bell curve around current spot. E.g. silver at $57.05: YES=42¢, NO=54¢ at the nearest strike.
4. **Tradeable range**: YES bids of 30-65¢ and NO bids of 50-80¢ pass existing filters.

## Performance

- Close within 1-2h of entry → very fast resolution
- Good LP (500 contracts at bid/ask) → fills reliable
- Tight spreads (3-4¢) → price improvement from bid-vs-ask is meaningful
- Higher frequency → more signals per day
- Win rate depends on market direction against the hourly price band

## API Note

Like daily commodities, these do NOT appear in `GET /portfolio/positions`. They only show as `status=executed` in `GET /portfolio/orders`. The audit script checks both endpoints.
