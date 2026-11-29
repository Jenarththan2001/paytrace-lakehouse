# 0001. Medallion layers on Parquet with overwrite writes

**Status:** Accepted

## Context
The pipeline must keep a faithful record of what arrived, produce clean data, and answer business questions. Re-runs are frequent (fixes, retries). It must run on a laptop and in CI without extra infrastructure.

## Decision
- Three layers: **bronze** (raw), **silver** (clean, typed, unique), **gold** (business tables).
- Store each table as **Parquet** files; bronze partitioned by `msg_format`, silver payments by `payment_date`.
- Every write uses **`overwrite`**, so each layer is rebuilt from the one before and re-running is idempotent.

## Alternatives considered
| Option | Why not |
|---|---|
| One transformation straight to reporting tables | Loses raw data; a bug cannot be fixed by replaying |
| Append-only writes | Duplicates on every re-run unless extra logic is added |
| Delta Lake or Iceberg now | Adds a dependency and set-up cost with no benefit at 31,000 rows; listed as the scaling path |
| A database (Postgres) | Not the skill or tool the project is meant to practise |

## Consequences
- (+) Any layer can be rebuilt after a bug fix or a rule change.
- (+) Simple and fast to run anywhere.
- (-) Each run rewrites whole tables, which is wasteful at scale (see the scalability section of [architecture](../architecture.md)).
- (-) `ingested_at` differs between runs, so bronze is identical in content but not byte for byte.
- (-) No table history or merge, which a table format would give.
