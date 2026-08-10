# Kalshi Event P&L Audit — Orders-API Reconstruction

## The Problem

Kalshi's event account has no single P&L endpoint. `GET /portfolio/balance` returns current balance only. `GET /portfolio/settled` returns inconsistent data. The only reliable way to compute all-time realized P&L is to reconstruct it from the order history.

## Audit Method

```python
# 1. Fetch ALL executed orders
GET /portfolio/orders?limit=500&status=executed

# 2. Group by market ticker (each unique ticker = one event market)
bets = {}
for o in orders:
    ticker = o['ticker']
    fill_cost = float(o.get('taker_fill_cost_dollars', '0'))
    maker_cost = float(o.get('maker_fill_cost_dollars', '0'))
    fees = float(o.get('taker_fees_dollars', '0')) + float(o.get('maker_fees_dollars', '0'))
    action = o['action']
    if ticker not in bets:
        bets[ticker] = {'buy_cost': 0.0, 'sell_proceeds': 0.0, 'fees': 0.0}
    if action == 'buy':
        bets[ticker]['buy_cost'] += fill_cost + maker_cost
    else:
        bets[ticker]['sell_proceeds'] += fill_cost + maker_cost
    bets[ticker]['fees'] += fees

# 3. P&L per market
pnl = bets[ticker]['sell_proceeds'] - bets[ticker]['buy_cost'] - bets[ticker]['fees']
# pnl > 0 = winner, pnl < 0 = loser, pnl == 0 = breakeven

# 4. Categorize by ticker prefix
def categorize(ticker):
    t = ticker.upper()
    if any(x in t for x in ['BTCD','ETHD','SOLD','DOGED','BNB']): return 'Crypto Settlement'
    if any(x in t for x in ['HIGH','LOW','TEMP','RAIN']):          return 'Weather'
    if any(x in t for x in ['MLB','NFL','NBA','NHL','WC']):       return 'Sports'
    if any(x in t for x in ['NATGAS','BRENT','COPPER']):           return 'Commodities'
    return 'Other'
```

## Metrics to Report

| Metric | How |
|--------|-----|
| Total markets traded | `len(bets)` |
| Winners / Losers | Count markets with pnl > 0 / pnl < 0 |
| Win rate | `winners / total * 100` |
| Total wins | Sum of all positive P&Ls |
| Total losses | Sum of all negative P&Ls |
| Net P&L | Sum of all P&Ls |
| Total fees | Sum of all `fees` across all markets |
| By category | Group by `categorize(ticker)` |
| Loss severity tiers | Big (>$10), Medium ($1-$10), Micro (<$1) |
| Top 10 biggest losers | Sort ascending, take first 10 |

## Example: Ticker-to-Friendly-Name Mapping

For readable output without knowing the Kalshi event title:

```python
CITIES = {
    'NY': 'NYC', 'CHI': 'Chicago', 'LAX': 'LA', 'MIA': 'Miami',
    'PHIL': 'Philly', 'DEN': 'Denver', 'BOS': 'Boston', 'NOLA': 'New Orleans',
    'SFO': 'SF', 'SEA': 'Seattle', 'MIN': 'Minneapolis',
    'DAL': 'Dallas', 'HOU': 'Houston', 'SATX': 'San Antonio',
    'TLV': 'Las Vegas', 'ATL': 'Atlanta', 'AUS': 'Austin',
}

def friendly_name(ticker):
    t = ticker.upper()
    # Crypto settlement
    if 'BTCD' in t:
        parts = ticker.split('-')
        return f'BTC {parts[1]} ≥${parts[-1].lstrip("T")}'
    if 'ETHD' in t:
        parts = ticker.split('-')
        return f'ETH {parts[1]} ≥${parts[-1].lstrip("T")}'
    if 'SOLD' in t:
        parts = ticker.split('-')
        return f'SOL {parts[1]} ≥${parts[-1].lstrip("T")}'
    # Weather
    import re
    m = re.search(r'KX(HIGH|LOW|TEMP|RAIN)([A-Z]+)', ticker)
    if m:
        act, cc = m.group(1), m.group(2)
        city = CITIES.get(cc, cc)
        dp = ticker.split('-')[-1].replace('B','≥').replace('T','=')
        if dp == 'T0': dp = 'Rain'
        return f'{city} {act} {dp}'
    # MLB
    if 'MLB' in t:
        return f'MLB {ticker[-20:]}'
    # Other
    return ticker[:35]
```

## Real Example Output (Jun 27, 2026)

From a live audit of 500 orders across the Kalshi event account:

```
Total markets traded: 218
Winners: 11 (5.0%)
Losers:  207
Total wins:      +$30.41
Total losses:    -$2,177.17
Net P&L:        -$2,146.76
Total fees:     $71.02

By category:
  Crypto Settlement: 54 markets, -$1,267.65
  Weather:          120 markets,  -$766.76
  Other:             21 markets,   -$43.04
  Sports:            19 markets,   -$39.48
  Commodities:        4 markets,   -$29.83

Loss severity:
  Big (>$10):     42 markets, -$1,741.65
  Medium ($1-10): 97 markets,   -$405.06
  Micro (<$1):    68 markets,    -$30.46
```

## Key Insights from the Audit

1. **Two categories account for 93% of all losses** — Crypto Settlement ($1,268) + Weather ($767). Both are now blocked in the auto-trader.

2. **54 crypto settlement bets with ZERO winners** — buying BTC/ETH strikes at 1-5¢ when price was moving in the wrong direction. Every single one expired worthless or was never fillable.

3. **11 winners total, 10 of them weather** — all small wins ($2-10 each), from weather bets that happened to land near the actual temperature. The win rate was so low (5%) that winners barely dented the loss total.

4. **68 micro losses ($30 total)** — mostly 1¢ "throwaway" bets that never filled. These are noise but add up: 68 failed entries, zero profitable.

5. **Current balance of $66.57** matches the approximate trajectory from a ~$2,200 starting balance minus $2,146 in losses.

## Limitations

- 500-order limit: may miss very old trades. Paginate with `cursor` if needed.
- `maker_fill_cost_dollars` and `taker_fill_cost_dollars` are treated symmetrically: for BUY orders, they represent money spent; for SELL orders, money received. This is correct per Kalshi's API docs.
- Only covers filled orders. Unfilled limit orders have no P&L impact.
- No direct deposit/withdrawal tracking. The balance cross-check is approximate.
