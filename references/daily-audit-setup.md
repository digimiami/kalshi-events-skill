# Daily Bug Audit — Setup & Reference

Deployed Jul 10, 2026. Script at `/root/.hermes/scripts/kalshi_daily_audit.py`.

## What It Checks

1. **Total equity** — `balance` (cash) + `portfolio_value` (open position market value). Alerts if <$50.
2. **Phantom risk** — compares state file tickers against Kalshi's `/portfolio/positions` AND `/portfolio/orders`.
3. **Unfilled orders** — GTC orders with `status != executed`.
4. **Recent P&L** — queries each market for `result` + `settlement_value_dollars`.
5. **Win rate** — flags if <45% over last 30 settled.

## Known False Positives Handled

- **Commodity markets** (KXWTI, KXBRENTD, KXCOPPERD, KXNATGASD, KXSILVERD, KXGOLDD) do NOT appear in `/portfolio/positions`. They only show in `/portfolio/orders` with `status=executed`. The audit checks both.
- **Long-term prediction markets** (KXEARTHQUAKECALIFORNIA, KXTVSEASONRELEASE, etc.) appear as executed orders but are not tracked by the state file. The audit filters these by checking market status — only flags if `status not in ('finalized','settled','determined','closed')`.

## Cron

```
Job ID: 702cf25955d0
Schedule: 0 8 * * * (daily at 8:00 UTC)
Type: no_agent script
Delivery: origin (Telegram)
```

## Running Manually

```bash
python3 /root/.hermes/scripts/kalshi_daily_audit.py
```

## State File Reference

`/tmp/kalshi_auto_trader_state.json`:

```json
{
  "trades_placed": [
    {
      "ticker": "KXWTI-26JUL1014-T74.49",
      "side": "yes",
      "price_cents": 51,
      "contracts": 39,
      "cost": 19.89,
      "time": "2026-07-08 23:57 UTC",
      "success": true,
      "msg": "Order a361817e: 39x YES @ 51c, fill=39.00 remain=0.00"
    }
  ],
  "total_risk": 39.89,
  "last_scanned": "2026-07-14 10:00 UTC"
}
```

## Phantom Risk Cleanup

When audit flags phantom trades in state but not on Kalshi:

```python
import json
with open('/tmp/kalshi_auto_trader_state.json') as f:
    state = json.load(f)
settled_tickers = set()
# ... check each ticker's market status ...
state['trades_placed'] = [t for t in state['trades_placed'] if t['ticker'] not in settled_tickers]
state['total_risk'] = sum(t.get('cost', 0) for t in state['trades_placed'])
with open('/tmp/kalshi_auto_trader_state.json', 'w') as f:
    json.dump(state, f, indent=2)
```
