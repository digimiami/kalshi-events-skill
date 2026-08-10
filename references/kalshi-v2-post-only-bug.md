# Kalshi V2 API: post_only Behavior (Discovered Jul 20)

## The Bug

Attempting `post_only=True` on **any** order via `POST /portfolio/events/orders` returns:

```
"error": {
  "code": "invalid_order",
  "message": "invalid order", 
  "details": "post only cross"
}
```

This happens **regardless** of price. Tested:
- `post_only=True` + price at current bid → "post only cross"
- `post_only=True` + price 1¢ below current bid → "post only cross"
- `post_only=True` + any `time_in_force` value → "post only cross"
- `post_only=True` + no `time_in_force` → "missing parameters"

**Conclusion:** The Kalshi v2 events API does NOT support maker/post-only orders. All orders are taker orders.

## The Workaround

Use `post_only=False` with the price set to the **current best bid**:

```python
{
  'side': 'bid',
  'price': '0.46',           # Current best bid ($0.46)
  'post_only': False,         # Taker (crosses to bid)
}
```

This fills **immediately** at $0.46 (the bid price), not $0.50 (the ask). Even though it's technically a taker order, the price is the bid level, so you save the spread.

## Why It Works

On Kalshi v2, a `bid` order with `post_only=False` and price at the current best bid is treated as matching the standing bid. The system fills it instantly against the bid queue, giving you the bid price as your entry.

## Test Code

```python
# This works — fills at bid price
order = {
    'ticker': 'KXGOLDH-26JUL2014-T4013.99',
    'client_order_id': str(uuid.uuid4()),
    'side': 'bid',
    'count': '1',
    'price': '0.46',                    # current best bid
    'time_in_force': 'good_till_canceled',
    'post_only': False,                 # MUST be False
    'cancel_order_on_pause': False,
    'reduce_only': False,
    'subaccount': 0,
}
r = post('/portfolio/events/orders', json=order)
# → status=201, fill_count="1.00"
```

## Alternative Attempted

`time_in_force` values tested and ALL rejected:
- `"GTC"`, `"DAY"`, `"IOC"`, `"FOK"`, `"gtc"`, `"day"`, `"good_till_day"`
- Only `"good_till_canceled"` (the original value) works
