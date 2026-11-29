# 0005. Quarantine and set aside instead of fix or drop

**Status:** Accepted

## Context
Some messages cannot be parsed, some break validation rules, some have no FX rate, and some are delivered more than once. The pipeline must not crash, must not silently lose records, and must not invent data.

## Decision
- Messages that fail parsing, validation or FX lookup go to **`silver/quarantine`** with a reason, a best-effort id and the raw text.
- Repeat deliveries of a `payment_id` go to **`silver/duplicates`**; the first delivery (by time, then file) is kept.
- Nothing is silently corrected, defaulted or dropped.
- A reconciliation check enforces `bronze = payments + quarantine + duplicates`, per run and per day.

## Alternatives considered
| Option | Why not |
|---|---|
| Fail the whole job on any bad record | One bad message among thousands would block everything |
| Drop bad records | Silent loss, no audit trail |
| Auto-repair (for example default a missing account) | Invents data in a financial context |
| Keep duplicates in the payments table | Double counts value |

## Consequences
- (+) Every record is accounted for; rejected data can be inspected and replayed.
- (+) A rising quarantine rate is a visible signal (check: below 5%).
- (-) Someone has to review the quarantine, which is a process cost.
- (-) "Keep the first delivery" assumes the first copy is the good one.
- Subtlety: a duplicate of a malformed message fails parsing, so the pair lands in quarantine and not in `duplicates` (default run: 213 duplicates injected, 212 in `duplicates`).
