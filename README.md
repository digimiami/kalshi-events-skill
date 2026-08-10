# Kalshi Autonomous Event Trader

Fully autonomous Kalshi event contract trader. Scans every hour for near-the-money opportunities and places limit orders automatically. Picks ONE side per ticker (no hedging).

**Version:** 2.0.0 · **Category:** exchange-trading-bots

## How It Works

Every hour the script runs TWO scan paths:

### Source 1: Standard Market Scan (`/markets`)
Fetches open markets from `GET /markets?status=open&limit=200&mve_filter=exclude`. Filters by open interest, blocks known dead zones, checks prices.

### Source 2: Event Markets Scan (`/events` → `/markets?event_ticker=...`)
Two-step fetch: `GET /events?limit=50&status=open` then per-event sub-market fetch. Only produces long-duration opportunities (>5 years) — rarely fires.

### Processing Pipeline
1. Fetch both sources, merge candidates
2. Filter by close time (within `MAX_CLOSE_DAYS = 5`)
3. Check YES price (30-65¢) and NO price (50-80¢)
4. Filter by spread ≤ 15¢, min volume ≥ 100 or ask_size ≥ 100
5. Deduplicate by already-traded tickers (state file)
6. **Pick ONE side per ticker** (best score: closest to 50¢, tightest spread)
7. Place limit orders with post-only protection

## Deployment

- **Script:** `kalshi_auto_trader.py` → `/root/.hermes/scripts/kalshi_auto_trader.py`
- **Cron:** `no_agent` job, hourly (`0 * * * *`)
- **Silent unless it trades** — no spam output
- Credentials loaded at runtime from local files (never embedded)

## References

See `references/` for operational notes: API quirks, event categories, P&L audit workflows, settlement API behavior, and lessons learned from live deployment.

## Disclaimer

For research/educational use. Trading prediction markets involves financial risk. Use at your own risk.
