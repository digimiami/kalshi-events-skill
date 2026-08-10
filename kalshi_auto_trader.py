#!/usr/bin/env python3
"""
Kalshi Autonomous Event Trader — scans every 2h for real edges WITH liquidity
and places trades automatically. No report unless it trades or finds nothing.

Rules:
- OI >= 150 (real liquidity), TEMP/Commodity markets use bid/ask depth instead
- YES buys: 30-65¢ (near-the-money), NO buys: 50-80¢
- MAX bet: $10 per market
- MAX total exposure: $50
- NEVER buy at 1¢ — proven dead money
- NEVER buy crypto events — zero liquidity proven
- TEMP weather: now enabled via bid/ask depth (like commodities)
- Track past trades to avoid re-entering same market
"""
import os, sys, json, time, base64, uuid, re
from datetime import datetime, timezone
sys.path.insert(0, os.path.expanduser("~/.hermes/scripts"))
from cryptography.hazmat.primitives import serialization, hashes
from cryptography.hazmat.primitives.asymmetric import padding
import httpx

# Telegram-safe output: strip special MarkdownV2 characters that cause "Unsupported message"
def tg(text):
    """Print text stripped of Telegram MarkdownV2-special characters."""
    s = str(text)
    # Strip only the actual Telegram MarkdownV2 special chars that break parse
    # These are: _ * [ ] ( ) ~ ` > # + - = | { } . !
    # But NOT: ., :, /, -, @ which are safe in plain text
    # Safe approach: strip Unicode symbols + known breakers
    s = s.replace('\u00a2', 'c').replace('\u2014', '-').replace('\u2013', '-')
    s = s.replace('\u2018', "'").replace('\u2019', "'").replace('\u201c', '"').replace('\u201d', '"')
    s = s.replace('\u2026', '...')
    # Strip dollar sign to be safe
    s = s.replace('$', 'USD')
    print(s)

# === CONFIG ===
MIN_OI = 30              # Reduced from 150 — market currently has low liquidity
MIN_COMMODITY_OI = 0     # Commodity daily markets use bid/ask depth instead

# For daily-expiry commodities (Brent, Copper, NatGas, Silver, Gold):
# These open fresh every day with 0 OI but have real bid/ask depth
# with LP-provided sizes of 500+ contracts. Use ask_size >= threshold.
MIN_ASK_SIZE = 100       # Minimum contracts at the ask to consider liquid

# For event markets (Sports, Elections, etc.), keep using OI
MIN_EVENT_OI = 100

# Strategy: trade near-the-money where market is uncertain

# Strategy: trade near-the-money where market is uncertain
# Buying YES at 30-65¢ means the event is plausible but not priced in
# Buying NO at 50-80¢ means the event is less likely than the market thinks
# Avoid extremes: single-digit YES (<20¢) = lottery tickets, >85¢ NO = free money that everyone prices in

# YES: minimum 30¢ (event has real chance), maximum 65¢ (still room to run up)
MIN_YES_PRICE_CENTS = 30
MAX_YES_PRICE_CENTS = 65

# NO: minimum 50¢ (event not overwhelmingly likely), maximum 80¢ (pays decent if right)
MIN_NO_PRICE_CENTS = 50
MAX_NO_PRICE_CENTS = 80

MAX_BET_PER_MARKET = 20     # $20 max (was $10)
MAX_TOTAL_EXPOSURE = 100    # $100 total (was $50)
MAX_CLOSE_DAYS = 5          # Only trade events closing within 5 days
STATE_FILE = "/tmp/kalshi_auto_trader_state.json"
CATEGORY_FILTERS = {
    # Key = category keyword to allow, value = min OI for that category
    # Sports, elections, politics = real liquidity when events are near
    "Sports": 100,
    "Elections": 100,
    "Politics": 100,
    "Climate and Weather": 100,
    "Science and Technology": 100,
    "Financials": 100,
    "Economics": 100,
    "World": 100,
    "Companies": 100,
    "Entertainment": 100,
    "Social": 100,
    "Health": 100,
}
BLOCKED_CATEGORIES = ["Crypto"]

# === AUTH ===
env = {}
with open('/tmp/kalshi-crypto-trader/.env') as f:
    for l in f:
        l = l.strip()
        if l and not l.startswith('#') and '=' in l:
            k, v = l.split('=', 1)
            env[k.strip()] = v.strip()

ak = env.get('KALSHI_PROD_API_KEY_ID', '')
pkp = env.get('KALSHI_PROD_PRIVATE_KEY_PATH', '')
BASE = 'https://api.elections.kalshi.com/trade-api/v2'

with open(pkp, 'rb') as f:
    pk = serialization.load_pem_private_key(f.read(), password=None)

def sign(method, path):
    ts = str(int(time.time() * 1000))
    fp = path.split('?')[0]
    if not fp.startswith('/trade-api/v2'):
        fp = '/trade-api/v2' + fp
    sig = pk.sign(f'{ts}{method}{fp}'.encode(),
        padding.PSS(mgf=padding.MGF1(hashes.SHA256()), salt_length=padding.PSS.DIGEST_LENGTH),
        hashes.SHA256())
    return {'KALSHI-ACCESS-KEY': ak, 'KALSHI-ACCESS-TIMESTAMP': ts,
            'KALSHI-ACCESS-SIGNATURE': base64.b64encode(sig).decode()}

cl = httpx.Client(timeout=20, headers={'Accept-Encoding': 'gzip, deflate'})

def load_state():
    default = {"trades_placed": [], "total_risk": 0, "last_scanned": ""}
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE) as f:
                return {**default, **json.load(f)}
        except:
            pass
    return default

def save_state(state):
    with open(STATE_FILE, 'w') as f:
        json.dump(state, f, indent=2)

def clean_settled_trades(state):
    """Remove finalized/settled trades from state to free up risk cap.
    
    Uses the /portfolio/settlements endpoint to find ACTUALLY settled trades,
    since event markets often resolve via settlement rather than market status changes.
    """
    if not state.get('trades_placed'):
        return state, 0
    
    # Get settled/determined tickers
    settled_tickers = set()

    # Method 1: Check the markets API for each known trade ticker (one by one)
    # This catches 'determined' status which settlements API may miss
    known_tickers = [t['ticker'] for t in state['trades_placed']]
    for ticker in known_tickers:
        h = sign('GET', f'/markets/{ticker}')
        r = cl.get(BASE + f'/markets/{ticker}',
                   headers={**h, 'Content-Type': 'application/json'})
        if r.status_code == 200:
            mkt = r.json().get('market', {})
            status = mkt.get('status', '')
            if status in ('finalized', 'settled', 'determined'):
                settled_tickers.add(ticker)
                # Save the result for P&L tracking
                result = mkt.get('result', '')
                if result:
                    tg(f"[RESULT] {ticker}: {status} -> {result}")

    # Method 2: also check settlements endpoint
    if not settled_tickers:
        h = sign('GET', '/portfolio/settlements?limit=200')
        r = cl.get(BASE + '/portfolio/settlements?limit=200',
                   headers={**h, 'Content-Type': 'application/json'})
        if r.status_code == 200:
            for s in r.json().get('settlements', []):
                ticker = s.get('ticker', '')
                if ticker:
                    settled_tickers.add(ticker)
        else:
            # Method 3: fallback to closed markets scan
            h = sign('GET', '/markets?status=closed&limit=200&mve_filter=exclude')
            r = cl.get(BASE + '/markets?status=closed&limit=200&mve_filter=exclude',
                       headers={**h, 'Content-Type': 'application/json'})
            if r.status_code == 200:
                for m in r.json().get('markets', []):
                    ticker = m.get('ticker', '')
                    status = m.get('status', '')
                    if status in ('finalized', 'settled', 'determined'):
                        settled_tickers.add(ticker)
    
    # Filter out settled trades
    original_count = len(state['trades_placed'])
    state['trades_placed'] = [
        t for t in state['trades_placed']
        if t['ticker'] not in settled_tickers
    ]
    removed = original_count - len(state['trades_placed'])
    if removed > 0:
        state['total_risk'] = sum(t.get('cost', 0) for t in state['trades_placed'])
        tg(f"[CLEAN] Removed {removed} settled trades, risk reset to {state['total_risk']:.2f}")
    return state, removed

def get_balance():
    """Return (cash, portfolio_value) in dollars.

    cash = spendable balance. portfolio_value = market value of open
    positions (locked, not spendable). equity = cash + portfolio_value.
    """
    h = sign('GET', '/portfolio/balance')
    r = cl.get(BASE + '/portfolio/balance', headers={**h, 'Content-Type': 'application/json'})
    if r.status_code != 200:
        return 0, 0
    data = r.json()
    cash = float(data.get('balance', 0)) / 100
    pv = float(data.get('portfolio_value', 0)) / 100
    return cash, pv

def get_live_orders():
    """Return (executed_risk_dollars, live_ticker_set) from Kalshi.

    Fixes Jul 31 bug: GTC orders placed at bid can fill AFTER the script saves
    state (fill_count=0 in state), so the bot thought it had $0 risk and $100
    free — while actually holding 3 filled positions. The real risk must come
    from Kalshi's order book, not from the local state file.

    Only executed orders from the last 48h count as risk — older executed
    orders (settled long ago) would permanently block trading otherwise.
    """
    h = sign('GET', '/portfolio/orders?limit=200')
    r = cl.get(BASE + '/portfolio/orders?limit=200',
               headers={**h, 'Content-Type': 'application/json'})
    if r.status_code != 200:
        return None, set()
    risk = 0.0
    live = set()
    cutoff = time.time() - 48 * 3600
    status_cache = {}  # ticker -> market status (avoid re-fetching)
    for o in r.json().get('orders', []):
        status = o.get('status', '')
        ticker = o.get('ticker', '')
        if status == 'executed':
            # Only count recent fills as current risk
            try:
                created = o.get('created_time', '')
                if created:
                    created_ts = datetime.fromisoformat(created.replace('Z', '+00:00')).timestamp()
                    if created_ts < cutoff:
                        continue
            except Exception:
                pass
            # CRITICAL (Aug 7): skip orders whose market has ALREADY SETTLED.
            # Settled markets return real cash (won) or are gone (lost) — they
            # are NOT at risk. Counting them inflated risk to $70.95 when only
            # $26.75 was open, so the exposure cap blocked ALL new trades.
            mstatus = status_cache.get(ticker)
            if mstatus is None:
                try:
                    h2 = sign('GET', f'/markets/{ticker}')
                    r2 = cl.get(BASE + f'/markets/{ticker}',
                                headers={**h2, 'Content-Type': 'application/json'})
                    m2 = r2.json().get('market', {})
                    mstatus = m2.get('status', '')
                except Exception:
                    mstatus = ''
                status_cache[ticker] = mstatus
            if mstatus in ('finalized', 'settled'):
                continue  # already resolved — not live risk
            # v2 field names: maker_fill_cost_dollars / taker_fill_cost_dollars
            # are the REAL fill costs. count/price fields don't exist in v2
            # (Jul 31 bug: reading o['count']*o['price'] returned 0 → risk=0).
            try:
                cost = float(o.get('maker_fill_cost_dollars', 0) or 0) \
                     + float(o.get('taker_fill_cost_dollars', 0) or 0)
            except Exception:
                cost = 0.0
            risk += cost
            live.add(ticker)
        elif status in ('resting', 'pending'):
            live.add(ticker)
    return risk, live

def get_markets():
    """Fetch open markets with OI >= MIN_OI."""
    h = sign('GET', f'/markets?status=open&limit=200&mve_filter=exclude')
    r = cl.get(BASE + f'/markets?status=open&limit=200&mve_filter=exclude',
               headers={**h, 'Content-Type': 'application/json'})
    if r.status_code != 200:
        return []

    candidates = []
    COMMODITY_PREFIXES = ['KXBRENTD', 'KXCOPPERD', 'KXNATGASD', 'KXSILVERD', 'KXGOLDD', 'KXWTI',
                            'KXGOLDH', 'KXSILVERH', 'KXWTIH', 'KXPLATINUMH', 'KXPALLADIUMH']  # Hourly variants
    TEMP_PREFIXES = []  # TEMP weather removed — 0/5 winners proven
    for m in r.json().get('markets', []):
        ticker = m.get('ticker', '')
        prefix = ticker.split('-')[0].upper()
        
        # Skip blocked domains
        if any(b in prefix for b in ['BTCD', 'ETHD', 'SOLD', 'DOGED', 'XRP', 'HIGH', 'LOW', 'MVE']):
            continue
        
        oi = float(m.get('open_interest_fp', '0') or 0)
        yes_bid = float(m.get('yes_bid_dollars', 0) or 0)
        yes_ask = float(m.get('yes_ask_dollars', 0) or 0)
        no_bid = float(m.get('no_bid_dollars', 0) or 0)
        no_ask = float(m.get('no_ask_dollars', 0) or 0)
        yes_ask_size = float(m.get('yes_ask_size_fp', '0') or 0)
        no_ask_size = float(m.get('no_ask_size_fp', '0') or 0)  
        yes_bid_size = float(m.get('yes_bid_size_fp', '0') or 0)
        no_bid_size = float(m.get('no_bid_size_fp', '0') or 0)
        
        # Liquidity check: commodities use ask/bid depth, events use OI
        is_commodity = prefix in COMMODITY_PREFIXES
        is_temp = prefix in TEMP_PREFIXES
        if is_commodity or is_temp:
            # Commodity/TEMP daily markets open with 0 OI but have LP depth
            # Accept if there's meaningful size at the bid or ask
            max_size = max(yes_ask_size, no_ask_size, yes_bid_size, no_bid_size)
            if max_size < MIN_ASK_SIZE and oi < MIN_OI:
                continue
        elif oi < MIN_OI:
            continue

        if yes_bid == 0 and yes_ask == 0 and no_bid == 0 and no_ask == 0:
            continue

        candidates.append({
            'ticker': ticker,
            'event_ticker': m.get('event_ticker', ''),
            'oi': oi,
            'volume': float(m.get('volume_fp', '0') or 0),
            'yes_bid': yes_bid,
            'yes_ask': yes_ask,
            'no_bid': no_bid,
            'no_ask': no_ask,
            'yes_ask_size': yes_ask_size,
            'yes_bid_size': yes_bid_size,
            'no_ask_size': no_ask_size,
            'no_bid_size': no_bid_size,
            'close_time': m.get('close_time', ''),
        })
    return candidates

def get_events_markets():
    """Fetch real event markets from the events API, not just MVE bundles."""
    candidates = []
    h = sign('GET', '/events?limit=50&status=open')
    r = cl.get(BASE + '/events?limit=50&status=open',
               headers={**h, 'Content-Type': 'application/json'})
    if r.status_code != 200:
        return candidates
    events = r.json().get('events', [])
    for ev in events:
        cat = ev.get('category', '')
        # Skip blocked categories
        if any(b.lower() in cat.lower() for b in BLOCKED_CATEGORIES):
            continue
        ct = ev.get('close_time', '')
        if ct:
            try:
                clean = ct.replace('Z', '+00:00')
                if '+' not in clean:
                    clean += '+00:00'
                close_dt = datetime.fromisoformat(clean)
                hours_left = (close_dt - datetime.now(timezone.utc)).total_seconds() / 3600
                if hours_left > MAX_CLOSE_DAYS * 24 or hours_left < 0:
                    continue
            except:
                pass
        event_ticker = ev.get('event_ticker', '')
        min_oi = CATEGORY_FILTERS.get(cat, 100)
        h2 = sign('GET', f'/markets?event_ticker={event_ticker}&limit=50')
        r2 = cl.get(BASE + f'/markets?event_ticker={event_ticker}&limit=50',
                    headers={**h2, 'Content-Type': 'application/json'})
        if r2.status_code != 200:
            continue
        for m in r2.json().get('markets', []):
            oi = float(m.get('open_interest_fp', '0') or 0)
            if oi < min_oi:
                continue
            ticker = m.get('ticker', '')
            yes_bid = float(m.get('yes_bid_dollars', 0) or 0)
            yes_ask = float(m.get('yes_ask_dollars', 0) or 0)
            no_bid = float(m.get('no_bid_dollars', 0) or 0)
            no_ask = float(m.get('no_ask_dollars', 0) or 0)
            if yes_bid == 0 and yes_ask == 0 and no_bid == 0 and no_ask == 0:
                continue
            candidates.append({
                'ticker': ticker,
                'event_ticker': event_ticker,
                'oi': oi,
                'volume': float(m.get('volume_fp', '0') or 0),
                'yes_bid': yes_bid,
                'yes_ask': yes_ask,
                'no_bid': no_bid,
                'no_ask': no_ask,
                'close_time': m.get('close_time', ct),
                'event_title': ev.get('title', ''),
                'category': cat,
            })
    return candidates

def find_trades(markets, state):
    """Find tradeable opportunities — picks ONE side per ticker (no hedging).
    
    Uses LIMIT ORDERS at the BID price (not ASK) — saves 2-5¢ per trade by
    being a maker instead of a taker.
    """
    already_traded = {t['ticker'] for t in state.get('trades_placed', []) if t.get('fill_count', 0) > 0}
    # ALSO block any ticker with a LIVE order on Kalshi (resting/executed/pending).
    # Fixes Jul 31: GTC orders that fill AFTER placement stay fill_count=0 in state,
    # so the bot would re-buy the same market next cycle (double exposure).
    try:
        h = sign('GET', '/portfolio/orders?limit=200')
        r = cl.get(BASE + '/portfolio/orders?limit=200',
                   headers={**h, 'Content-Type': 'application/json'})
        if r.status_code == 200:
            for o in r.json().get('orders', []):
                if o.get('status') in ('resting', 'executed', 'pending'):
                    already_traded.add(o.get('ticker', ''))
    except Exception:
        pass
    candidates_by_ticker = {}  # ticker -> list of possible trades (YES/NO)
    
    now = datetime.now(timezone.utc)

    for m in markets:
        ticker = m['ticker']
        if ticker in already_traded:
            continue
        
        # Filter: only events closing within MAX_CLOSE_DAYS
        close_str = m.get('close_time', '')
        if close_str:
            try:
                clean = close_str.replace('Z', '+00:00')
                if '+' not in clean and not clean.endswith('Z'):
                    clean += '+00:00'
                close_dt = datetime.fromisoformat(clean)
                hours_left = (close_dt - now).total_seconds() / 3600
                if hours_left > MAX_CLOSE_DAYS * 24 or hours_left < 0:
                    continue
            except:
                continue
        
        yb = m['yes_bid']; ya = m['yes_ask']
        nb = m['no_bid']; na = m['no_ask']

        # Use BID price for limit orders (maker, saves spread cost)
        yes_price_cents = int(yb * 100) if yb > 0 else 0
        no_price_cents = int(nb * 100) if nb > 0 else 0  # NO bid = YES 1-bid
        
        vol = m.get('volume', 0)
        possible_trades = []

        # === BUY YES — use BID price (limit order) ===
        if MIN_YES_PRICE_CENTS <= yes_price_cents <= MAX_YES_PRICE_CENTS:
            spread = ya - yb
            if spread <= 0.15 and yb > 0:
                if vol >= 100 or max(m.get('yes_ask_size', 0), m.get('yes_bid_size', 0)) >= 100:
                    size_ref = max(m['oi'], m.get('yes_ask_size', 0) * 0.5)
                    max_bet_cents = min(MAX_BET_PER_MARKET * 100, size_ref * 0.1 * 100)
                    if max_bet_cents >= yes_price_cents:
                        c = int(max_bet_cents / yes_price_cents)
                        if c >= 1:
                            possible_trades.append({
                                'ticker': ticker,
                                'side': 'yes',
                                'price_cents': yes_price_cents,
                                'contracts': min(c, 100),
                                'spread': spread,
                                'reason': f"YES limit at {yes_price_cents}¢ (bid)",
                                '_score': abs(yes_price_cents - 50) - spread * 100 * 0.5,
                            })

        # === BUY NO — use BID price (sell YES at 1-NO_bid) ===
        if MIN_NO_PRICE_CENTS <= no_price_cents <= MAX_NO_PRICE_CENTS:
            spread = na - nb
            if spread <= 0.15 and nb > 0:
                if vol >= 100 or max(m.get('no_ask_size', 0), m.get('no_bid_size', 0)) >= 100:
                    size_ref = max(m['oi'], m.get('no_ask_size', 0) * 0.5)
                    max_bet_cents = min(MAX_BET_PER_MARKET * 100, size_ref * 0.1 * 100)
                    if max_bet_cents >= no_price_cents:
                        c = int(max_bet_cents / no_price_cents)
                        if c >= 1:
                            possible_trades.append({
                                'ticker': ticker,
                                'side': 'no',
                                'price_cents': no_price_cents,
                                'contracts': min(c, 100),
                                'spread': spread,
                                'reason': f"NO limit at {no_price_cents}¢ (bid)",
                                '_score': abs(no_price_cents - 50) - spread * 100 * 0.5,
                            })

        # Pick best side per ticker (lowest score = closest to 50¢ with tightest spread)
        if possible_trades:
            possible_trades.sort(key=lambda t: t['_score'])
            best = possible_trades[0]
            candidates_by_ticker[ticker] = best

    if not candidates_by_ticker:
        return []

    # Sort all candidates by score (closest to 50¢ = most uncertainty = best)
    sorted_candidates = sorted(candidates_by_ticker.values(), key=lambda t: t['_score'])

    # EVENT-LEVEL DEDUP (Aug 7): only ONE bet per event. The old per-ticker
    # dedup let the bot buy NO on BOTH sides of the same match (AVL + BMU in
    # Aston Villa vs Bayern) — that only profits on a draw, guaranteed loss
    # in 2/3 outcomes. Group by event_ticker, keep only the single best trade.
    event_chosen = set()
    final_trades = []
    current_risk = state.get('total_risk', 0)
    for t in sorted_candidates:
        ev = t.get('event_ticker', '')
        if ev and ev in event_chosen:
            continue  # already have a trade on this event
        cost = t['contracts'] * t['price_cents'] / 100.0
        if current_risk + cost <= MAX_TOTAL_EXPOSURE:
            t['cost'] = cost
            final_trades.append(t)
            current_risk += cost
            if ev:
                event_chosen.add(ev)

    return final_trades

def place_trade(trade):
    """Place a LIMIT ORDER at the BID price (maker). Only counts if filled."""
    if trade['side'] == 'yes':
        side = 'bid'
        price_dollars = trade['price_cents'] / 100.0
    else:
        side = 'ask'
        price_dollars = 1.0 - (trade['price_cents'] / 100.0)
    dollar_price = '{:.4f}'.format(price_dollars)
    order = {
        'ticker': trade['ticker'],
        'client_order_id': str(uuid.uuid4()),
        'side': side,
        'count': str(int(trade['contracts'])),
        'price': dollar_price,
        'time_in_force': 'good_till_canceled',
        'self_trade_prevention_type': 'taker_at_cross',
        'post_only': False,  # Fills at bid price (not ask) — saves 2-5c spread
        'cancel_order_on_pause': False,
        'reduce_only': False,
        'subaccount': 0,
    }
    h = sign('POST', '/portfolio/events/orders')
    r = cl.post(BASE + '/portfolio/events/orders', headers={**h, 'Content-Type': 'application/json'}, json=order)
    resp = r.json()
    if r.status_code in (200, 201):
        fill = int(float(resp.get('fill_count', '0') or 0))
        remaining = int(float(resp.get('remaining_count', '0') or 0))
        oid = resp.get('order_id', '')[:8]
        return fill > 0, 'Order {}: {}x {} @ {}c, fill={} remain={}'.format(
            oid, trade['contracts'], trade['side'].upper(), trade['price_cents'], fill, remaining)
    else:
        err = resp.get('error', {}).get('code', 'unknown')
        detail = str(resp.get('error', {}))[:200]
        return False, 'Failed: {} - {}'.format(err, detail)

def main():
    now = time.strftime('%Y-%m-%d %H:%M UTC')
    state = load_state()

    # Auto-clean settled trades from state so risk cap isn't blocked by stale entries
    original_risk = state['total_risk']
    state, settled_count = clean_settled_trades(state)
    if settled_count > 0:
        tg(f"[CLEAN] {now} - freed {original_risk - state['total_risk']:.2f} USD risk cap")
        save_state(state)
    
    state['last_scanned'] = now

    bal, portfolio_value = get_balance()
    if bal < 3:
        tg(f"[LOW BALANCE] {bal:.2f} USD - no trades possible")
        return
    # REAL risk from Kalshi order book (fills after placement are invisible in
    # local state — Jul 31 bug). Reconcile: use live executed risk as the base.
    live_risk, live_tickers = get_live_orders()
    if live_risk is not None:
        state['total_risk'] = live_risk
        # Mark any state trades whose ticker now has a live order as filled
        for t in state.get('trades_placed', []):
            if t.get('ticker') in live_tickers:
                t['success'] = True
                t['fill_count'] = t.get('contracts', 0)
        save_state(state)

    # Scale down bet sizes AND total exposure proportionally to EQUITY.
    # Jul 31 lesson: $100 exposure cap meant nothing with $18 cash — 16 orders
    # totalling $95 were fired against $19 available. Now total risk is capped
    # at 70% of EQUITY (cash + portfolio value), per-market at 25% of equity.
    # Aug 7: cash-only cap of $2.22 blocked all trades while $26.75 sat in
    # open positions — equity-based cap lets the bot use its real buying power
    # while Kalshi still enforces the cash requirement at order time.
    old_max = MAX_BET_PER_MARKET
    old_expo = MAX_TOTAL_EXPOSURE
    equity = bal + portfolio_value
    globals()['MAX_TOTAL_EXPOSURE'] = max(round(equity * 0.7, 1), min(10, equity))
    globals()['MAX_BET_PER_MARKET'] = max(min(round(equity * 0.25, 1), old_max), min(3, equity))

    # Scan two sources: MVE-excluded markets + real event markets
    all_markets = []
    
    # Source 1: standard market scan (MVE-excluded, filters by OI)
    mkt = get_markets()
    if mkt:
        all_markets.extend(mkt)
    
    # Source 2: real event markets (Sports, Elections, Politics, etc.)
    evt = get_events_markets()
    if evt:
        all_markets.extend(evt)

    if not all_markets:
        tg(f"[SILENT] {now} - no markets found")
        return

    # Find tradeable edges
    trades = find_trades(all_markets, state)

    if not trades:
        # Save last_scanned so we know the bot is running
        save_state(state)
        tg("== KALSHI AUTO TRADER - " + now + " ==")
        tg("Balance: " + format(bal, '.2f') + " USD | Risk: " + format(state['total_risk'], '.2f') + " USD")
        tg("No tradeable opportunities found (" + str(len(all_markets)) + " markets scanned)")
        globals()['MAX_BET_PER_MARKET'] = old_max
        globals()['MAX_TOTAL_EXPOSURE'] = old_expo
        return

    # Execute trades
    results = []
    for t in trades:
        success, msg = place_trade(t)
        entry = {
            'ticker': t['ticker'],
            'side': t['side'],
            'price_cents': t['price_cents'],
            'contracts': t['contracts'],
            'cost': t['cost'],
            'time': now,
            'success': success,
            'msg': msg,
            'fill_count': t.get('contracts', 0) if success else 0,
        }
        state['trades_placed'].append(entry)
        state['total_risk'] += t['cost'] if success else 0
        results.append(entry)

    save_state(state)

    # Always print report
    tg("== KALSHI AUTO TRADER - " + now + " ==")
    tg("Balance: " + format(bal, '.2f') + " USD | Risked: " + format(state['total_risk'], '.2f') + " USD | Avail: " + format(MAX_TOTAL_EXPOSURE - state['total_risk'], '.2f') + " USD")
    for t in results:
        icon = "FILLED" if t['success'] else "LIMIT"
        tg(icon + " " + t['msg'])
    tg("Position count: " + str(len(state['trades_placed'])) + " | Markets scanned: " + str(len(all_markets)))
    if not any(t['success'] for t in results):
        tg("Orders placed at bid - waiting for fills (saving 2-5c spread)")
    
    # Restore original caps for next cycle
    globals()['MAX_BET_PER_MARKET'] = old_max
    globals()['MAX_TOTAL_EXPOSURE'] = old_expo

if __name__ == '__main__':
    main()
