# P&L Audit: Settlements-Based Reconstruction

The authoritative source of truth for settled positions is the **`/portfolio/settlements?limit=200`** endpoint. The state file (`/tmp/kalshi_auto_trader_state.json`) is secondary — it tracks what the script placed, but doesn't know about outcomes.

## Workflow

1. **Current risk** → state file `total_risk`
2. **Settled positions** → `GET /portfolio/settlements?limit=200`
3. **Current market prices** → `GET /markets?status=open&limit=200&mve_filter=exclude`
4. **Real equity** → Balance() + state.total_risk (approximate)

## Settlement Response Structure

```json
{
  "ticker": "KXBRENTD-26JUL0217-T72",
  "market_result": "yes",       // or "no"
  "revenue": 2100,              // cents — payout * count
  "value": 100,                 // value per contract in cents
  "yes_count_fp": "21.00",     // contracts held
  "yes_total_cost_dollars": "9.870000",
  "settled_time": "2026-07-03T04:27:05.684747Z"
}
```

P&L = `revenue - yes_total_cost_dollars * 100`

## State File Fields

```json
{
  "trades_placed": [
    {
      "ticker": "...",
      "side": "yes",
      "price_cents": 47,
      "contracts": 21,
      "cost": 9.87,
      "time": "2026-07-01 09:25 UTC",
      "success": true,
      "msg": "Order abc12345: 21x YES @ 47¢, fill=21.00 remain=0.00"
    }
  ],
  "total_risk": 49.12,
  "last_scanned": "2026-07-01 10:15 UTC"
}
```

## Unfilled Orders

Kalshi's `/portfolio/events/orders/{id}` endpoints currently return 404. GTC orders at non-marketable prices cannot be cancelled programmatically via the events API. Mitigation: remove unfilled entries from state file so they don't consume the risk cap; the GTC order on Kalshi's side persists and may fill if the market moves.
