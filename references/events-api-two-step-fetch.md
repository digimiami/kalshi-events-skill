# Kalshi Events API: Two-Step Market Fetch

## Problem

The `GET /markets?status=open&limit=200&mve_filter=exclude` endpoint **only returns MVE multi-event bundles** (KXMVESPORTSMULTIGAMEEXTENDED, KXMVECROSSCATEGORY). It does NOT return real individual event contracts like:

- KXELONMARS-99 (Will Elon Musk visit Mars?)
- KXNEWPOPE-70 (Who will the next Pope be?)
- KXWARMING-50 (2 degrees Celsius)
- KXOAIANTH-40 (OpenAI vs Anthropic IPO)
- KXNEXTDNCCHAIR-45 (Next DNC Chair)

These real events have thousands of dollars in actual open interest but are invisible to the standard markets endpoint.

## Fix: Two-Step Fetch

### Step 1: Get events

```
GET /events?limit=50&status=open
```

Returns real events with categories, close times, and event_tickers.

### Step 2: Get sub-markets per event

```
GET /markets?event_ticker={event_ticker}&limit=50
```

Each event has 1-34 sub-markets (depending on if it's a single binary or a multi-candidate event).

### Combined in script

```python
def get_events_markets():
    candidates = []
    h = sign('GET', '/events?limit=50&status=open')
    r = cl.get(BASE + '/events?limit=50&status=open', ...)
    events = r.json().get('events', [])
    for ev in events:
        event_ticker = ev.get('event_ticker', '')
        h2 = sign('GET', f'/markets?event_ticker={event_ticker}&limit=50')
        r2 = cl.get(BASE + f'/markets?event_ticker={event_ticker}&limit=50', ...)
        for m in r2.json().get('markets', []):
            candidates.append(m)
    return candidates
```

## Event Categories (as of Jun 26, 2026)

| Category | Count | Examples |
|----------|-------|---------|
| Sports | 12 | KXNFLRETIRE, KXPGAFUTURE, KXNFLENDSTREAK |
| Elections | 9 | KXNEWPOPE, KXXISUCCESSOR, KXNEXTROMANIAPM |
| Politics | 4 | KXNEXTDNCCHAIR, KXG7LEADEROUT |
| Science & Tech | 7 | KXMOONMAN, KXROBOTMARS, KXFUSION, KXCOLONIZEMARS |
| Climate & Weather | 5 | KXWARMING, KXERUPTSUPER, KXEARTHQUAKECALIFORNIA |
| Financials | 4 | KXOAIANTH, KXRAMPBREX, KXDEELRIP |
| Entertainment | 3 | KXJOHNNYDEPP, KXPERFORMBONDSONG, KXACTORSONNYCROCKETT |
| Economics | 2 | KXGDPYEAR, KXNEXTTRILLIONAIRE |
| World | 1 | KXELONMARS |
| Companies | 1 | KXNEWROLEJP |
| Health | 1 | KXFDATYPE1DIABETES |
| Social | 1 | KXPOPCHANGESTATE10 |

## Close Times

Most real events have multi-year close times (2030, 2045, 2050, 2099). They're not short-term tradeable. The script's MAX_CLOSE_DAYS filter (5 days) rejects them all. They're useful as a scanning source for when SHORT-TERM events appear in these categories.
