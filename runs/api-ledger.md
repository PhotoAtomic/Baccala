# Anthropic API ledger

Computed from the API usage at list prices (Console billing is the authority).

| Run | Model (served ID) | Date | Track | Stopped by | Requests | Output tokens | USD | Wall min | API min | Tool min |
|---|---|---|---|---|---|---|---|---|---|---|
| 20261228-claude-fable-5-2-1 | claude-fable-5-2 (not recorded) | 2026-12-28 | strict | finished | 40 | 184,958 | 8.02 | 49.7 | 31.5 | 18.2 |
| 20261228-claude-opus-5-6-1 | claude-opus-5-6 (not recorded) | 2026-12-28 | strict | finished | 27 | 99,439 | 6.91 | 219.1 | 13.7 | 205.4 |
| 20261229-claude-fable-5-2-max-1 | claude-fable-5-2 (claude-fable-5-2) | 2026-12-29 | max | time budget | 59 | 246,080 | 16.68 | 247.6 | 42.4 | 205.2 |
| 20261229-claude-opus-5-6-max-1 | claude-opus-5-6 (claude-opus-5-6) | 2026-12-29 | max | agent exit 124 | 158 | 338,724 | 16.99 | 255.0 | 47.1 | 207.9 |
| 20261228-claude-fable-5-2-1-usage-limit (discarded) | claude-fable-5-2 (not recorded) | 2026-12-28 | strict | server error (ConnectionError: BadReques | 5 | 92,689 | 3.88 | 16.8 | 14.8 | 2.0 |

Total: 52.48 USD, 13.1 hours of generation.
