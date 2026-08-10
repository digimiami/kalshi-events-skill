---
name: kalshi-autonomous-event-trader
description: Fully autonomous Kalshi event contract trader — scans every hour for near-the-money opportunities and places limit orders automatically. Picks ONE side per ticker (no hedging fixed Jul 8). Silent unless it trades.
version: 2.0.0
author: Hermes Agent
category: exchange-trading-bots
tags: [kalshi, events, autonomous, trading, cron]
---

# Kalshi Autonomous Event Trader

Deployed at `/root/.hermes/scripts/kalshi_auto_trader.py` as `no_agent` cron `6715588abdaf`, **hourly** (`0 * * * *`).

## How It Works

Every hour the script runs TWO scan paths:

### Source 1: Standard Market Scan (`/markets`)
Fetches open markets from `GET /markets?status=open&limit=200&mve_filter=exclude`. Filters by OI, blocks known dead zones, checks prices.

### Source 2: Event Markets Scan (`/events` → `/markets?event_ticker=...`)
Two-step fetch: `GET /events?limit=50&status=open` then per-event sub-market fetch. Only produces long-duration opportunities (>5 years) — rarely fires.

### Processing Pipeline
1. Fetch both sources, merge candidates
2. Filter by close time (within `MAX_CLOSE_DAYS = 5`)
3. Check YES price (30-65¢) and NO price (50-80¢)
4. Filter by spread ≤ 15¢, min volume ≥ 100 or ask_size ≥ 100
5. Deduplicate by already-traded tickers (state file)
6. **Pick ONE side per ticker** (best score: closest to 50¢, tightest spread)
7. Sort all candidates by score (closest to 50¢ = max uncertainty)
8. Cap total exposure at $100
9. Place orders via `POST /portfolio/events/orders`
10. Update state file with new trades

## ⚠️ CRITICAL: Cash-Proportional Exposure (Fixed Jul 31)

**Bug (Jul 31):** `MAX_TOTAL_EXPOSURE=100` was a fixed constant. With only $18.89 cash, the bot fired **16 orders totalling ~$95** — Kalshi accepted them, 3 filled (real risk $18.25), 13 got auto-canceled. Exposure cap meant nothing vs actual cash.

**Fix (Jul 31):** In `main()`, caps now scale with spendable cash every cycle:
```python
globals()['MAX_TOTAL_EXPOSURE'] = max(round(bal * 0.7, 1), 10)   # 70% of cash total
globals()['MAX_BET_PER_MARKET'] = max(min(round(bal * 0.25, 1), old_max), 3)  # 25% of cash per market
```
Both restored to module defaults at end of cycle.

## ⚠️ CRITICAL: Phantom Risk Counted SETTLED Orders (Fixed Aug 7)

**Bug (Aug 7):** `get_live_orders()` counted ALL executed orders in the last 48h as risk — including orders whose markets had ALREADY settled. The 3 MLB HRR trades (lost Aug 6) + TEMPLAX (won) = $44 phantom risk. State showed $70.95 risk when only $26.75 (cricket) was actually open → `current_risk + cost <= MAX_TOTAL_EXPOSURE` never passed → **bot permanently blocked, "No tradeable opportunities" every hour for 24h+**.

**Fix (Aug 7):** Before counting an executed order as risk, fetch `/markets/{ticker}` and skip if `status in ('finalized', 'settled')`. Status cached per ticker to avoid redundant calls.

## ⚠️ CRITICAL: Event-Level Hedging (Fixed Aug 7)

**Bug (Aug 7):** `find_trades()` deduped by TICKER only. The bot bought NO on BOTH AVL and BMU in "Aston Villa vs Bayern" (KXCLUBFGAME-26AUG07AVLBMU) — NO-BMU @ 51¢ + NO-AVL @ 71¢ = $26.75. That position only profits on a draw; it's a guaranteed loss in 2/3 outcomes (Bayern win: -$7.75, AVL win: -$0.75).

**Fix (Aug 7):** Group candidates by `event_ticker` (added to both market sources), pick ONE bet per event. `event_chosen` set blocks second trades on the same event.

## ⚠️ CRITICAL: Exposure Cap Must Use EQUITY not CASH (Fixed Aug 7)

**Bug (Aug 7):** `MAX_TOTAL_EXPOSURE = max(bal * 0.7, 10)` with $3.17 cash = $10 cap, but the $10 floor was 315% of cash. Even worse, the cash-based cap ($2.22) was BELOW the $26.75 already sitting in open positions → still blocked.

**Fix (Aug 7):** `get_balance()` now returns `(cash, portfolio_value)`. Caps scale with EQUITY (cash + portfolio value = $86):
```python
equity = bal + portfolio_value
globals()['MAX_TOTAL_EXPOSURE'] = max(round(equity * 0.7, 1), min(10, equity))
globals()['MAX_BET_PER_MARKET'] = max(min(round(equity * 0.25, 1), old_max), min(3, equity))
```
Kalshi still enforces the cash requirement at order time (insufficient_balance rejection handled gracefully).

## New Hourly Commodities (Added Aug 7)

- `KXPLATINUMH` — Platinum hourly, closes every hour
- `KXPALLADIUMH` — Palladium hourly, closes every hour

Both added to `COMMODITY_PREFIXES` (Jul 20 fix pattern: hourly commodities open with 0 OI but have LP depth).

## ⚠️ CRITICAL: State/Reality Desync — Fills After Placement (Fixed Jul 31)

**Bug:** `place_trade()` records `fill_count` from the order response. A GTC order placed at bid that fills **minutes later** stays `fill_count=0` in state forever → bot reports $0 risk while actually holding positions, and `already_traded` (filter `fill_count>0`) fails → **bot re-buys the same ticker next cycle**.

**Fix (Jul 31):** `get_live_orders()` reconciles from Kalshi order book each run:
- Returns `(executed_risk, live_ticker_set)` — risk = sum of `maker_fill_cost_dollars + taker_fill_cost_dollars` for executed orders in last **48h** (older executed orders are settled history — counting them blocks trading permanently)
- `live_ticker_set` = tickers with status resting/executed/pending
- `already_traded` in `find_trades()` now ALSO blocks any ticker with a live order on Kalshi
- `main()` sets `state['total_risk'] = live_risk` and marks matching state entries filled

**v2 field names (all different from v1/docs):**
- `fill_count_fp` / `initial_count_fp` / `remaining_count_fp` (NOT `count`/`fill_count`/`remaining_count`)
- `yes_price_dollars` / `no_price_dollars` (NOT `price`)
- `maker_fill_cost_dollars` + `taker_fill_cost_dollars` = real fill cost
- Cancel endpoint: `DELETE /portfolio/events/orders/{order_id}` — v1 `/orders/{id}` returns **404**, `/portfolio/orders/{id}` returns **410 deprecated**

## ⚠️ CRITICAL: Audit Phantom Detection Used Wrong Key (Fixed Jul 31)

`GET /portfolio/positions` returns `market_positions` and `event_positions` — **NOT** `positions`. The audit read `pos_data.get('positions', [])` → always empty → phantom detection was blind. Fixed to `market_positions`.

## ⚠️ CRITICAL: Buying at ASK = Overpaying 10% (Fixed Jul 20)

**Bug (discovered Jul 10, fixed Jul 20):** `find_trades()` used `ya` (yes_ask) and `na` (no_ask) as the price to pay:

```python
yes_price_cents = int(ya * 100)   # pays the ASK, not the BID
```

Every trade crossed the spread and paid maximum price. On a market with Bid=48¢ Ask=52¢, the bot bought at **52¢** — overpaying by 4¢ per contract (8% worse entry).

**Fix (Jul 20):** Changed to use BID price in `find_trades()`:

```python
yes_price_cents = int(yb * 100) if yb > 0 else 0  # use BID, not ASK
```

And in `place_trade()`, keep `post_only=False` (Kalshi v2 rejects post_only=True with "post only cross" error). With `post_only=False` and price at the current best bid, the order fills immediately at the bid price as a taker matching the standing bid. No trade-off — saves 2-5¢ per contract.

**Critical detail:** Kalshi v2 API rejects all attempts at maker orders:
- `post_only=True` + any `time_in_force` value → `"post only cross"` error
- The v2 API does not support true limit order placement at the current market level
- Workaround: set price to bid level with `post_only=False` — fills at bid as a taker
- This is effectively buying at the bid, just executed as taker order

## ⚠️ CRITICAL: No Hedging (Fixed Jul 8)

**Bug:** `find_trades()` evaluated YES and NO independently for the same ticker, adding BOTH sides. This guaranteed a loss — e.g., buy YES@48¢ (20x) + NO@53¢ (18x) = $19.14 cost, max $20 payout = max $0.86 profit, with spread risk making EV negative.

**Fix (Jul 8):** `find_trades()` now groups candidates by ticker. For each ticker, it evaluates both YES and NO, picks the ONE with the best `_score` (closest to 50¢ with tightest spread bonus), and adds only that one. No more hedging.

**Scoring formula:** `_score = abs(price_cents - 50) - spread_cents * 0.5`
Lower is better. Spread bonus rewards tighter markets.

## TEMP Weather (Removed Jul 8)

TEMP weather was enabled on Jul 6 then REMOVED on Jul 8. All 5 TEMP markets settled NO (0% hit rate). **Do not re-enable unless new data shows positive EV.**

## KXWTI WTI Crude Oil & Hourly Commodities (Added Jul 8, Hourly Variants Jul 20)

Daily commodities (`KXBRENTD`, `KXCOPPERD`, `KXNATGASD`, `KXSILVERD`, `KXGOLDD`, `KXWTI`):
- Daily expiry at 14:00 UTC
- 0 OI at open but deep LP bid/ask (500+ contracts)
- Near-the-money trades work well

Hourly commodities (`KXGOLDH`, `KXSILVERH`, `KXWTIH`) — added Jul 20:
- Expire every hour (not daily)
- Same LP depth (500 contracts) but OI=0 per individual contract
- `KXGOLDH`: Gold hourly, price range near spot gold
- `KXSILVERH`: Silver hourly  
- `KXWTIH`: WTI Crude hourly
- Key difference: close in 1-2h (not 24h) — faster resolution, tighter spreads
- Must be added to `COMMODITY_PREFIXES` list to pass the OI filter

## Brotli Decompression Crash (Fixed Jul 10)

**Bug:** httpx + brotlicffi crash with `DecodingError` on large Kalshi API responses.

**Fix (line 114):** Override Accept-Encoding to reject Brotli:
```python
cl = httpx.Client(timeout=20, headers={'Accept-Encoding': 'gzip, deflate'})
```

## Phantom Risk: Failed Orders & Unfilled GTC Trades (Discovered Jul 10)

**Bug:** `place_trade()` returns `success=True` even when `fill_count=0` or API returns `insufficient_balance`. State adds `cost` to `total_risk` regardless.

Example: a trade that returned `"Failed: insufficient_balance"` blocked **$19.60** of the $100 cap.

**Mitigation:** Only count toward `total_risk` when `fill_count > 0`. The daily audit catches residual phantom risk.

## Daily Bug Audit + Auto-Fix (Deployed Jul 10, Auto-Fix Jul 20)

Scans every **8:00 UTC** for issues and auto-fixes them. Script at `/root/.hermes/scripts/kalshi_daily_audit.py`, cron ID `e0bfc4dbd22d`.

**Auto-Fixes (Jul 20 upgrade):**
1. **Unfilled orders** → cancel them via DELETE /orders/{id}
2. **Phantom risk** → remove phantom trades from state.json, recalculate risk
3. **Settled trades** → clean from state.json, free risk cap
4. **Failed orders** → remove from state (success=False)

**Checks (reporting only):**
1. Balance vs equity — total equity = balance (cash) + portfolio_value (position market value)
2. Win rate — alerts if <45% over last 30 settlements
3. Balance trend — warns if equity dropping

**Commodity API quirk:** WTI, Brent, Copper, NatGas, Silver do NOT appear in `GET /portfolio/positions`. They only appear in `GET /portfolio/orders` with `status=executed`. The audit checks both.

## Balance vs Equity Distinction

`GET /portfolio/balance` returns:
- `balance` — cash (spendable)
- `portfolio_value` — market value of open positions (locked, NOT spendable)

**`get_balance()` returns CASH ONLY** (not total equity). Pending settlements / portfolio value is locked and cannot be used for new orders — attempting to trade against it returns `insufficient_balance`.

**Key distinction:** Equity = cash + portfolio_value. Available = cash. The bot checks `if bal < 3: return` (threshold lowered Jul 21 from $5 to $3).

## V2 API Details

Legacy `POST /portfolio/orders` → `410 deprecated_v1_order_endpoint`. All event code MUST use `POST /portfolio/events/orders`.

Key differences:
- Prices in **dollars as strings** (`"0.1100"`) not cents integers
- Side is `"bid"` (buy YES) or `"ask"` (sell YES = buy NO), never `"yes"`/`"no"`
- `self_trade_prevention_type` and `post_only` are REQUIRED
- `post_only: True` with marketable price returns `"post only cross"` — **always use `False`** (Kalshi v2 does not support maker orders)
- `post_only=False` with price at current best bid fills immediately at the bid price (effectively same as limit order at bid)
- Count is string (`"10"`) not int
- Fill response uses `fill_count` (string) not `fill_filled` (int)

- **NO pricing:** Buy NO at 86¢ → place `ask` order at `1.0 - 0.86 = 0.14` (sell YES at 14¢).
- **fill_count is a decimal string** (`"0.00"`) not integer. Must parse as `int(float(str))`.
- **time_in_force** must be `"good_till_canceled"` (lowercase, underscore). `"GTC"` and `"DAY"` are rejected.

## Near-The-Money Strategy

- **YES buys**: 30-65¢ range, spread ≤ 15¢, ask_size ≥ 100 or volume ≥ 100
- **NO buys**: 50-80¢ range, same liquidity checks
- **Pick best side per ticker**: evaluate both, keep the one closer to 50¢ with tighter spread
- **Sort:** by `_score` (closeness to 50¢ minus spread bonus)
- **Position sizing:** `min($20 * 100, max(OI, ask_size * 0.5) * 0.1 * 100)` cents → `int(cents / price_cents)` contracts

### Low-Cash Scaling (Added Jul 21)

When cash balance < $20, the bot scales down MAX_BET_PER_MARKET proportionally:

```python
if bal < 20:
    MAX_BET_PER_MARKET = max(round(bal / 3, 1), 3)  # ~33% of cash per trade
```

This prevents `insufficient_balance` errors on small accounts. The original $20 value is restored after each cycle. Minimum floor of $3 prevents absurdly small orders.

## P&L Audit Technique (Jul 8 Discovery)

**`/portfolio/settlements` returns misleading data.** Every entry shows `payment: 0.00` regardless of actual outcome. This endpoint is useless for P&L.

**Correct method:** Query each market individually via `GET /markets/{ticker}`:
```python
m = kget(f'/markets/{ticker}')
market = m.get('market', m)
result = market.get('result', '?')           # 'yes' or 'no'
settlement_val = market.get('settlement_value_dollars', 0)
# P&L = (qty * settlement_val) - (qty * entry_price)
```

### Performance Analysis (Jul 10)

| Metric | Value |
|--------|-------|
| Win rate (last 30 settled) | 50% (15Y / 15N) |
| Break-even needed | ~51% (at ~50¢ entry, 1¢ spread) |
| Primary loss driver (historical) | Hedging — fixed Jul 8 |
| Current state | Break-even before spread |

| Market Type | Games | Hit Rate | Verdict |
|-------------|-------|----------|---------|
| HR props (KXMLBHR/RR) | 8 | 62% | Best |
| Run spread (KXMLBSPREAD) | 8 | 62% | Strong |
| Strikeout props (KXMLBKS) | 10 | 50% | Random |
| Outs props (KXMLBOUTS) | 4 | 50% | Random |
| Total runs (KXMLBTOTAL) | 7 | 43% | Below avg |
| TEMP weather (KXTEMP) | 5 | 0% | Removed |

## Bug History

| Date | Bug | Fix |
|------|-----|-----|
| Jun 24 | MIN_OI=500 too restrictive | Lowered to MIN_OI=150 |
| Jun 30 | Edge-based → near-the-money | 30-65¢ YES, 50-80¢ NO, no edge calc |
| Jul 1 | Cents vs dollars unit mismatch | Both sides work in cents |
| Jul 3 | `determined` status not recognized | 3-method cleanup chain |
| Jul 3 | Stale state file via closed markets | Use /portfolio/settlements |
| **Jul 8** | **Hedging: buys both YES and NO** | **One side per ticker, scoring system** |
| **Jul 8** | **TEMP weather 0/5 winners** | **Removed from pipeline** |
| **Jul 8** | **Sort tiebreaker bug (breaks at 0)** | **Fixed by scoring system** |
| **Jul 8** | **Missing KXWTI commodity** | **Added to COMMODITY_PREFIXES** |
| **Jul 8** | **ya+na>0.95 filter wrongly blocked good WTI trades** | **Removed — combined cost >$1 is normal** |
| **Jul 10** | **Brotli DecodingError crash** | **Accept-Encoding: gzip, deflate** |
| **Jul 10** | **Failed orders phantom risk** | **Check fill_count > 0; daily audit** |
| **Jul 10** | **Commodities missing from positions** | **Check /portfolio/orders too** |
| **Jul 10** | **Buying at ask = overpaying spread** | **Discovered — not yet fixed (use bid + post_only)** |
| **Jul 20** | **Buying at ask = overpaying 10%** | **Changed price source from ASK to BID; post_only=False at bid fills instantly** |
| **Jul 20** | **Hourly commodities missing** | **Added KXGOLDH, KXSILVERH, KXWTIH to COMMODITY_PREFIXES** |
| **Jul 20** | **MIN_OI=150 too high for current market** | **Lowered to MIN_OI=30** |
| **Jul 20** | **Audit was report-only** | **Upgraded to auto-fix: cancels unfilled orders, removes phantom risk, cleans settled trades** |
| **Jul 20** | **Bot went silent when no fills** | **Always-print heartbeat — shows "no trades" or "orders placed at bid" every cycle** |
| **Jul 20** | **fill_count int('0.00') crash** | **Changed to int(float(...)) for decimal string parsing** |
| **Jul 20** | **post_only=True rejected by Kalshi v2** | **Keep post_only=False; bid price + taker order = immediate fill at bid** |
| **Jul 21** | **Low-cash insufficient_balance errors** | **Scaled MAX_BET_PER_MARKET to bal/3 when cash < $20** |
| **Jul 21** | **get_balance included locked portfolio_value as spendable** | **Changed to cash-only; $55 portfolio_value was NOT available for new orders** |
| **Jul 21** | **Min balance threshold $5 too aggressive** | **Lowered to $3; accounts with $4 cash can still trade scaled-down** |
| **Jul 31** | **$100 exposure cap vs $18 cash — 16 orders ($95) fired, 13 auto-canceled** | **Exposure = 70% of cash, per-market = 25% of cash, every cycle** |
| **Jul 31** | **Fills after placement invisible in state (GTC fills later) → $0 risk reported, re-buy same ticker** | **get_live_orders() reconciles risk from order book; already_traded blocks live tickers** |
| **Jul 31** | **v2 field names wrong (count/price don't exist)** | **Use fill_count_fp, yes_price_dollars, maker_fill_cost_dollars** |
| **Jul 31** | **Cancel endpoint 404/410** | **DELETE /portfolio/events/orders/{id}** |
| Jul 31 | **Audit phantom detection blind (read 'positions' key)** | **Use market_positions** |
| **Aug 7** | **Phantom risk counted SETTLED orders → bot blocked 24h+** | **Skip executed orders whose market is finalized/settled** |
| **Aug 7** | **Event-level hedging: NO on both AVL+BMU (same match)** | **One bet per event_ticker, not per ticker** |
| **Aug 7** | **Exposure cap cash-based ($2.22) < open risk ($26.75) → blocked** | **Equity-based caps: get_balance returns (cash, portfolio_value)** |
| **Aug 7** | **KXPLATINUMH/KXPALLADIUMH missing** | **Added to COMMODITY_PREFIXES** |
| **Aug 7** | **Hourly scan missed fresh commodity windows** | **Cron 0 * * * * → */30 * * * *** |

## Debugging Pattern

When silent but edges exist:
1. Run directly: `python3 ~/.hermes/scripts/kalshi_auto_trader.py`
2. Check `/tmp/kalshi_auto_trader_state.json` for already-traded tickers
3. Check `total_risk` — if high but markets are settled, run daily audit
4. Run daily audit: `python3 ~/.hermes/scripts/kalshi_daily_audit.py`

## State Tracking

State in `/tmp/kalshi_auto_trader_state.json`:
- `trades_placed`: list of past trade tickers
- `total_risk`: current dollars at risk (capped at $100)
- `last_scanned`: timestamp of last scan

## Cron Info

| Cron | ID | Schedule | Type |
|------|----|----------|------|
| Event Trader | `6715588abdaf` | `*/30 * * * *` | no_agent script |
| Daily Audit + Auto-Fix | `e0bfc4dbd22d` | `0 8 * * *` | no_agent script |

## User Preferences

| Rule | Config | Why |
|------|--------|-----|
| No events closing beyond 5 days | `MAX_CLOSE_DAYS = 5` | $997 lost on long-dated events |
| TEMP weather | REMOVED (was enabled Jul 6, removed Jul 8) | 0/5 winners proven |
| No crypto events | Prefix block: BTCD, ETHD, SOLD, DOGED, XRP | $198 lost, zero liquidity |
| No multi-event bundles | Prefix block: MVE | Zero OI and bid/ask |
| No hedging | `find_trades()` picks ONE side per ticker | Guaranteed loss bug fixed |
| Always-print heartbeat | Output printed every cycle even with no trades | "Nothing happening" confusion fixed Jul 20 |
| Limit orders at bid price | Price from yes_bid/no_bid, not yes_ask/no_ask | Saves 2-5¢ per contract |
| MIN_OI=30 | Reduced from 150 Jul 20 | Adapt to low-liquidity market periods |
| Hourly commodities | KXGOLDH, KXSILVERH, KXWTIH added Jul 20 | Liquid hourly gold/silver/WTI markets |
| $20 max per market, $100 max total | `MAX_BET_PER_MARKET=20`, `MAX_TOTAL_EXPOSURE=100` | Increased Jul 8 |
| Cash-proportional exposure | Total = 70% of cash, per-market = 25% of cash (min $3), every cycle | $100 cap was meaningless on $18 cash Jul 31 |
| Low-cash bet scaling | `MAX_BET_PER_MARKET = max(bal/3, 3)` when cash < $20 | Prevents insufficient_balance on small accounts Jul 21 |
| Min balance $3 | `if bal < 3: return` (was $5) | $4.19 cash could still trade scaled-down Jul 21 |
| Cash-only balance | `get_balance()` returns only `balance`, not `balance + portfolio_value` | Locked settlements NOT spendable Jul 21 |
| KXWTI crude oil enabled | Added to COMMODITY_PREFIXES Jul 8 | Daily commodity, good liquidity |
| Brotli disabled | `Accept-Encoding: gzip, deflate` | Fix DecodingError crash Jul 10 |
| Daily audit | `kalshi_daily_audit.py` at 8:00 UTC | Catch issues early |

## Related

- `references/standard-market-prefixes.md` — Complete prefix reference for all Kalshi standard markets- `references/mlb-game-props-jul6.md` — MLB game props session detail (now historical)
- `references/kalshi-event-pnl-audit.md` — P&L audit workflow
- `references/kalshi-event-categories.md` — Kalshi event categories reference
- `references/crypto-futures-strategy-backtest-2026.md` — 49-strategy backtest results on BTC/USDT (EMA crossover best validated)
- `kalshi-perpetual-futures` — SUI/LTC perps bot
- `prediction-markets` — general Kalshi/Polymarket info
- `exchange-trading-bots` — umbrella skill covering all exchange bots (incl. AI Hedge Fund adapter, Alpaca patterns)
