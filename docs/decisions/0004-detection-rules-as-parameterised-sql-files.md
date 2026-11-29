# 0004. Detection rules as parameterised SQL files

**Status:** Accepted

## Context
The rules (structuring, velocity, sanctions, high-risk country) are business logic that compliance staff and analysts should be able to read and review. The same logic also needs unit tests and tunable thresholds.

## Decision
Write each rule as a standalone `.sql` file in `src/paytrace/sql/`, using Spark SQL window functions. Thresholds are placeholders (for example `${min_count}`) filled from one dictionary (`PARAMS` in `gold.py`). `gold.py` only registers views, renders the SQL, runs it and writes results.

## Alternatives considered
| Option | Why not |
|---|---|
| Rules written with the DataFrame API in Python | Harder for non-engineers to read; logic mixed with plumbing |
| SQL strings inside Python | Hard to review and diff, no syntax highlighting |
| A rules engine or ML model | Overkill, and harder to explain; ML would need real labelled data |

## Consequences
- (+) Logic is readable, diffable and independently testable (six SQL tests run the real files on tiny hand-made data).
- (+) Thresholds can be changed in one place.
- (+) Showcases window functions: centred `RANGE` frames and sessionisation with `LAG` plus a running `SUM`.
- (-) Templating with string substitution is simple but not type-checked.
- (-) Rules are fixed thresholds, not adaptive. They would need tuning on real data.
