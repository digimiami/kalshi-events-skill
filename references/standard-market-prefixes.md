# Standard Market Prefix Reference

Standard markets (`GET /markets?status=open&limit=200&mve_filter=exclude`) use **prefix-based routing** — the first segment of the ticker before the first `-` identifies the sport/league/domain.

## Sport Prefixes

| Prefix | Sport | Example | Notes |
|--------|-------|---------|-------|
| `KXMLB*` | MLB | `KXMLBTOTAL-26JUL062210COLLAD-11` | Player props, game totals, innings props |
| `KXNBA*` | NBA | `KXNBASUMMERTOTAL-26JUL06MIAGSG-190` | Summer league totals, player props |
| `KXATP*` | ATP Tennis | `KXATPCHALLENGERMATCH-26JUL06MCDWAL` | Match winner, set betting |
| `KXITF*` | ITF Tennis | `KXITFMATCH-26JUL06GARPER` | Challenger/tour match winner |
| `KXWTA*` | WTA Tennis | `KXWTACHALLENGERMATCH-26JUL06VOLARS` | Women's challenger matches |
| `KXNFL*` | NFL | `KXNFL...` | (observed in prior sessions) |
| `KXSOC*` or `KXFTBL*` | Soccer | — | (may exist, not yet observed) |

## Esport Prefixes

| Prefix | Game | Example | Notes |
|--------|------|---------|-------|
| `KXCS2*` | Counter-Strike 2 | `KXCS2TOTALMAPS-26JUL070900YAWISG-3` | Map totals, map winners, match winners |
| `KXVAL*` | Valorant | `KXVALORANTMAP-26JUL091600SRQOR-2-SR` | Map winners, game winners |
| `KXLOL*` | League of Legends | `KXLOLGAME-26JUL090400BLGHLE-HLE` | Game/match winners |
| `KXOWG*` | Overwatch | `KXOWGAME-26JUL090830TSNE-TS` | Match winners |

## Commodity Prefixes

| Prefix | Asset | Settlement |
|--------|-------|------------|
| `KXBRENTD` | Brent Crude Oil daily | Determined daily 17:00 UTC |
| `KXCOPPERD` | Copper daily | Determined daily 17:00 UTC |
| `KXNATGASD` | Natural Gas daily | Determined daily 17:00 UTC |
| `KXSILVERD` | Silver daily | Determined daily 17:00 UTC |
| `KXGOLDD` | Gold daily | Determined daily 17:00 UTC |

## Liquidity Pattern

**Sports/player props** (KXMLB, KXNBA, KXCS2, etc.):
- **OI is often 0-5** but **ask_size is 100-3,000+** — LP provides deep order books
- Volume may be low early in the day and spike near game start
- The script's `MIN_ASK_SIZE = 100` filter catches these correctly via the commodity-style liquidity check in `get_markets()`

**Commodities** (KXBRENTD etc.):
- OI resets to 0 daily after settlement, climbs through the day
- LP provides 500+ contracts at the ask immediately on open
- Settle status = `determined` (NOT `finalized` or `settled`)

**Event markets** (via `/events` → `/markets?event_ticker=`):
- OI is real (100-40,000+)
- All currently open events are multi-year duration — none close within 5 days
- Only relevant when near-term sub-events appear

## Blocked Prefixes (hardcoded in script)

| Prefix | Why blocked |
|--------|-------------|
| `BTCD`, `ETHD`, `SOLD`, `DOGED`, `XRP` | Crypto events — zero buy-side liquidity, $198 lost |
| `HIGH`, `LOW`, `TEMP` | Weather temperature — $463 lost across 369 trades at 1-4¢; TEMP prefix bypassed old HIGH/LOW filter |
| `MVE` | Multi-event bundles — zero OI and zero bid/ask |
