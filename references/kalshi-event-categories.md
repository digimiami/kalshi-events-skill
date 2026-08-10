# Kalshi Event Categories (Discovered Jun 26, 2026)

## Two API Tiers

Kalshi has a two-tier market structure that's not obvious from the API:

### Tier 1: `/markets` endpoint
`GET /markets?status=open&limit=200` returns ~200 markets, but these are **MVE multi-event bundles** (multi-leg combos like "Over 2.5 runs + Over 158.5 points + Over 1.5 goals"). The `mve_filter=exclude` parameter does NOT help — the non-MVE markets from this endpoint are weather (KXTEMP), NBA player stats (KXWNBA), etc. with low OI.

### Tier 2: `/events` → `/markets?event_ticker=` (the real markets)
Real event contracts live here. Two steps:
1. `GET /events?limit=50&status=open` → get event tickers + categories
2. `GET /markets?event_ticker={event_ticker}&limit=50` → get individual markets for each event

## Real Event Categories (all found live Jun 26, 2026)

| Category | Event Examples | OI Range | Typical Pricing |
|---|---|---|---|
| World | KXELONMARS (Will Elon Musk visit Mars?) | ~40k | YES 12/13, NO 87/88 |
| Elections | KXNEWPOPE (Who will the next Pope be?), KXNEXTISRAELPM, KXPERSONPRESMAM | 3k-22k | YES 2-20, NO 80-98 |
| Politics | KXG7LEADEROUT (Which G7 leader leaves next?), KXNEXTDNCCHAIR | 5k-11k | YES 0-97 (!), NO 1-99 |
| Science & Tech | KXMOONMAN (Moon landing), KXROBOTMARS, KXFUSION, KXCOLONIZEMARS | 10k-31k | YES 30-60, NO 40-70 |
| Financials | KXOAIANTH (OpenAI vs Anthropic IPO), KXRAMPBREX, KXDEELRIP | 1k-41k | YES 3-92, NO 8-97 |
| Sports | KXNFLRETIRE, KXPGAFUTURE (Golf majors), KXNFLENDSTREAK | 200-1.5k | YES 2-77, NO 23-98 |
| Climate & Weather | KXWARMING (+2°C), KXERUPTSUPER (supervolcano), KXEARTHQUAKECALIFORNIA | 1k-13k | YES 23-76, NO 19-73 |
| Entertainment | KXJOHNNYDEPP, KXPERFORMBONDSONG (Bond theme), KXACTORSONNYCROCKETT | 1k-10k | YES 13-60, NO 40-87 |
| Economics | KXGDPYEAR, KXNEXTTRILLIONAIRE | 500-1.5k | YES 5-19, NO 81-95 |
| Companies | KXNEWROLEJP (JPMorgan CEO succession) | 200-700 | YES 4-38, NO 62-96 |
| Health | KXFDATYPE1DIABETES (Type 1 diabetes cure) | ~4.7k | YES 36/46, NO 54/64 |
| Social | KXPOPCHANGESTATE10 | ~2k | YES 17/25, NO 75/83 |

## Critical Finding

The `GET /markets` endpoint does NOT return individual event contract markets (like KXELONMARS-99). Those only appear via the events sub-market query. The auto trader's original `get_markets()` function was only finding MVE bundles and weather/NBA markets. Adding `get_events_markets()` was necessary to surface the real tradeable events.

## Event Market Ticker Patterns

- Simple binary: `{SERIES_TICKER}-{years_to_expiry}` e.g. `KXELONMARS-99`
- Multi-outcome: `{SERIES_TICKER}-{years_to_expiry}-{SHORTCODE}` e.g. `KXNEWPOPE-70-MZUP`
- Year-specific: `{SERIES_TICKER}-{years_to_expiry}JAN01` e.g. `KXG7LEADEROUT-45JAN01-KSTA`

Most event markets have NO close_time set (returns null/empty in the API). The `get_events_markets()` function handles this by catching the parse exception and passing through.
