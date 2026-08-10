# Kalshi Daily Commodity Markets

These markets (Brent Oil, Copper, NatGas, Silver, Gold) refresh every day.

## Key Properties

| Property | Value |
|----------|-------|
| **Prefixes** | `KXBRENTD`, `KXCOPPERD`, `KXNATGASD`, `KXSILVERD`, `KXGOLDD` |
| **Open time** | ~09:00 UTC daily (but can be delayed — see seasonal gap below) |
| **Close time** | Next day 21:00 UTC (resolves at 5pm ET) |
| **Day-1 OI** | 0 — no open interest until trades settle |
| **LP depth** | 500+ contracts at each strike's bid/ask (provided by Kalshi LP) |
| **Strike range** | ~20 strikes bracketing current spot price, $0.25-$2.00 increments |
| **Resolution** | Based on 1-min candlestick close at 5pm ET via Pyth oracle |
| **Terminal status** | `determined` (NOT `finalized` or `settled` — critical for cleanup logic) |

## LP Bid/Ask Behavior

At market open, every strike has:
- YES: bid ~spot - spread, ask ~spot + small premium
- NO: 1 - YES prices effectively

Example Brent at $73/bbl spot:
- T72: YES 43/47¢, NO 53/57¢ (spread 4¢, size 500+)
- T72.50: YES 32/36¢, NO 64/68¢ (spread 4¢, size 500+)

## Trading Strategy

Only trade strikes in the **30-65¢ YES range** (near the money). The closer the strike is to 50¢ the more uncertainty the market reflects. Tight spreads (≤4¢) and large ask sizes (500+) make these ideal for the near-the-money event strategy.

Use **commodity detection** in code — these markets always have 0 OI at open but have LP-provided bid/ask depth. Check `ask_size >= 100` as a liquidity signal instead of OI.

## ⚠️ Seasonal Gap — Markets Can Stay Closed for Hours

Between the previous day's settlement (17:00 UTC) and the next day's open (~09:00 UTC next morning), **no daily commodity markets exist in any status**. You cannot buy Silver, Brent, Gold, Copper, or NatGas during this ~16h window.

**Observations (Jul 2-3, 2026):**
- Jul 2 Silver/Brent closed at 17:00 UTC → marked `determined`
- Jul 3 daily batch had NOT opened by 09:47 UTC (checked across all prefixes — zero results)
- The auto-trader scanned hourly and found nothing until the next batch opened

**Why it matters:** If the state file has stale trades from the previous day (because cleanup didn't work), the scanner may look dead for 12+ hours even though the markets themselves are simply closed. The fix is:
1. Fix cleanup to handle `determined` status (so trades are removed promptly at 17:00 UTC)
2. Understand that 00:00-09:00 UTC is the dead zone for daily commodities — the scanner isn't broken, the markets just aren't open
3. The scanner continues to scan other market types (MLB events, sports, etc.) during this window

## Weekly/Monthly Commodities

Kalshi also runs weekly and monthly commodity series:
- Weekly: `KXBRENTW`, `KXSILVERW`, `KXGOLDW`, `KXCOPPERW`, `KXNATGASW`, `KXOILW`
- Monthly: `KXBRENTMON`, `KXSILVERMON`, `KXGOLDMON`, `KXCOPPERMON`, `KXNATGASMON`, `KXOIL`, `KXGOLD`

These have OI 30-400 and trade continuously (no daily reset gap). However, they expire at month-end (e.g. Jul 31) so the 5-day `MAX_CLOSE_DAYS` filter typically rejects them. Check individual strikes — near-expiry weekly series may become tradeable in the final week.

## Checking Positions After Scan

The `/markets` API only returns 200 results. After ~100+ markets populate, your Silver/Gold strikes may rotate off the list. To check a specific ticker:

```python
h = sign('GET', f'/markets?ticker={ticker}')
r = cl.get(BASE + f'/markets?ticker={ticker}', ...)
```

This returns ALL markets with that ticker prefix across all dates — filter by event_ticker for the correct expiry.
