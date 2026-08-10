# Telegram Output Safety for Cron Scripts

Scripts that output text delivered to Telegram must avoid MarkdownV2-reserved characters. The Telegram adapter attempts `parse_mode=MarkdownV2` first on all sends; even though the Jul 1 fix added a `_rich_messages_enabled` guard, the fallback mechanism still exists and can cause "Unsupported message" errors on the first attempt.

## Characters That BREAK Telegram Delivery

```
_ * [ ] ( ) ~ ` > # + - = | { } . !
$ ¢ — (em dash) ✅ ❌ ⚠️ (emoji)
```

## Safe Output Patterns

| Instead of | Use |
|------------|-----|
| `$9.87` | `9.87 USD` |
| `47¢` | `47 cents` or `47c` |
| `[OK] Order ...` | `OK Order ...` |
| `[FAIL]` | `FAIL` |
| `✅ filled` | `filled` |
| `— (em dash)` | `- (hyphen)` |
| `Risk: $48.11 | Cap: $50` | `Risk: 48.11 USD / Cap: 50 USD` |

## The `tg()` Wrapper

In `kalshi_auto_trader.py`, the `tg()` function strips these characters before printing:

```python
def tg(text):
    s = str(text)
    s = s.replace('\u00a2', 'c').replace('\u2014', '-').replace('\u2013', '-')
    s = s.replace('\u2018', "'").replace('\u2019', "'").replace('\u201c', '"').replace('\u201d', '"')
    s = s.replace('\u2026', '...')
    s = s.replace('$', 'USD')
    print(s)
```

## The Cron Delivery Wrapper Problem

Even with clean script output, the cron delivery system in `delivery.py` wraps script stdout with:

```
# Job Name

**Job ID:** abc123
**Run Time:** timestamp
**Mode:** no_agent

---

<script output>
```

This wrapper uses `#` (H1), `**` (bold), `---` (horizontal rule) — all MarkdownV2 characters. The clean script output mitigates parse errors within the body, but the wrapper itself still triggers MarkdownV2 parsing. This is why the adapter-level fix (checking `_rich_messages_enabled` before setting parse_mode) was essential.
