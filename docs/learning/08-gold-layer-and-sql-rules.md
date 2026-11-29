# 08. Gold layer and SQL rules

Code: [`src/paytrace/gold.py`](../../src/paytrace/gold.py) and the SQL files in [`src/paytrace/sql/`](../../src/paytrace/sql).

## Why we do it
Silver answers "what happened". Gold answers **business questions**:
- Which payments look suspicious, and why?
- Do the records reconcile each day?
- Which country corridors carry the most flagged payments?
- How is daily volume trending?

Gold tables are small, named after the question and ready for dashboards.

## Why the rules are SQL files
- Analysts and compliance staff can read SQL.
- Logic is separate from plumbing (`gold.py` only registers views, fills in thresholds and writes results).
- Window functions are core data engineering skill.
- Thresholds are parameters in `PARAMS` (`gold.py`), not hard-coded in queries.

## How gold runs
```mermaid
sequenceDiagram
    participant GO as build_gold
    participant SP as Spark SQL
    participant FS as Parquet files

    GO->>SP: register views: payments, bronze, quarantine, duplicates
    GO->>SP: register sanctions (OFAC names and aliases, normalised)
    GO->>SP: register fatf (country list)
    GO->>SP: run rule_structuring.sql as view flags_structuring
    GO->>SP: run rule_velocity.sql as view flags_velocity
    GO->>SP: run rule_sanctions.sql as view flags_sanctioned
    GO->>SP: run rule_high_risk.sql as view flags_high_risk
    GO->>SP: run scored_payments.sql joining all four flag views
    SP-->>GO: scored payments
    GO->>SP: daily_reconciliation.sql, corridor_stats.sql, daily_volume.sql
    GO->>FS: write every gold table
    GO->>GO: evaluate rules against the answer key
```

```mermaid
flowchart LR
    P[(silver payments)] --> R1[rule_structuring.sql]
    P --> R2[rule_velocity.sql]
    P --> R3[rule_sanctions.sql]
    P --> R4[rule_high_risk.sql]
    OFAC[(OFAC names)] --> R3
    FATF[(FATF list)] --> R4
    R1 --> SC[scored_payments.sql]
    R2 --> SC
    R3 --> SC
    R4 --> SC
    SC --> OUT[(scored_payments<br/>flagged_payments)]
    SC --> CS[corridor_stats.sql]
    SC --> DV[daily_volume.sql]
```

## Window functions: the theory
A normal `GROUP BY` collapses rows. A **window function** calculates over a set of related rows but **keeps every row**.

```
function() OVER (
    PARTITION BY ...   -- which rows belong together (like GROUP BY, but rows stay)
    ORDER BY ...       -- order inside each group
    frame              -- which neighbours to include
)
```

Frames:
- `ROWS BETWEEN 6 PRECEDING AND CURRENT ROW`: the previous 6 rows plus this one (by position).
- `RANGE BETWEEN 86400 PRECEDING AND 86400 FOLLOWING`: every row whose **ordering value** (here seconds) is within 86,400 either side (by value, not position).

`ROWS` counts rows. `RANGE` counts distance in the ordering value. Use `RANGE` for "within 24 hours".

Other window tools used here: `LAG` (value from the previous row), a running `SUM` (cumulative total), `COUNT` over a partition, `RANK`.

## Rule 1: structuring
**Idea:** one sender makes several payments just under the 10,000 USD threshold within a day or so.

```sql
WITH near_threshold AS (
    SELECT payment_id, debtor_account, created_ts
    FROM payments
    WHERE amount_usd >= 9000 AND amount_usd < 10000
),
counted AS (
    SELECT payment_id,
           COUNT(*) OVER (
               PARTITION BY debtor_account
               ORDER BY unix_timestamp(created_ts)
               RANGE BETWEEN 86400 PRECEDING AND 86400 FOLLOWING
           ) AS near_count
    FROM near_threshold
)
SELECT payment_id, TRUE AS flag FROM counted WHERE near_count >= 3
```

Thresholds: `low 9000`, `threshold 10000`, `min_count 3`, `half_window 86400` seconds (24 hours either side).

Worked example (sender S1 vs S2, only near-threshold payments shown):

| Sender | Time | USD | Payments within ±24 h (including itself) | Flagged? |
|---|---|---|---|---|
| S1 | Mon 09:00 | 9,500 | 3 | yes |
| S1 | Mon 11:00 | 9,800 | 3 | yes |
| S1 | Mon 14:00 | 9,100 | 3 | yes |
| S2 | Mon 09:00 | 9,500 | 2 | no |
| S2 | Mon 10:00 | 9,600 | 2 | no |

Why a **centred** window (24 h before and after)? So every member of a cluster sees the whole cluster and is flagged, not only the third payment onwards.

**Known weakness:** an ordinary payment just under the threshold from a sender who also structured nearby gets flagged too. These are the structuring false positives (19 in the default run). Real systems accept this and send flagged cases for human review.

## Rule 2: velocity (sessionisation)
**Idea:** a burst of many payments from one sender in minutes.

The trick is to split each sender's payments into **sessions**: a gap longer than 10 minutes starts a new session. Then flag sessions with 6 or more payments.

```sql
WITH gaps AS (
    SELECT payment_id, debtor_account, created_ts,
           unix_timestamp(created_ts) - LAG(unix_timestamp(created_ts)) OVER (
               PARTITION BY debtor_account ORDER BY created_ts, payment_id) AS gap_seconds
    FROM payments
),
sessions AS (
    SELECT payment_id, debtor_account,
           SUM(CASE WHEN gap_seconds IS NULL OR gap_seconds > 600 THEN 1 ELSE 0 END) OVER (
               PARTITION BY debtor_account ORDER BY created_ts, payment_id
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS session_id
    FROM gaps
),
sized AS (
    SELECT payment_id,
           COUNT(*) OVER (PARTITION BY debtor_account, session_id) AS session_size
    FROM sessions
)
SELECT payment_id, TRUE AS flag FROM sized WHERE session_size >= 6
```

Worked example for one sender (a new session starts where the gap is NULL or over 600 seconds):

| Time | gap_seconds | new session? | session_id | session size |
|---|---|---|---|---|
| 10:00:00 | NULL | 1 | 1 | 7 |
| 10:00:40 | 40 | 0 | 1 | 7 |
| 10:01:20 | 40 | 0 | 1 | 7 |
| 10:02:05 | 45 | 0 | 1 | 7 |
| 10:02:50 | 45 | 0 | 1 | 7 |
| 10:03:30 | 40 | 0 | 1 | 7 |
| 10:04:15 | 45 | 0 | 1 | 7 |
| 13:00:00 | 10,545 | 1 | 2 | 1 |

Session 1 has 7 payments (at least 6), so all seven are flagged. The 13:00 payment is its own session and is not.

```mermaid
flowchart LR
    A["LAG gives the time since the<br/>previous payment (gap)"] --> B["Gap over 600 s or NULL<br/>marks a new session (1)"]
    B --> C["Running SUM of the markers<br/>gives a session number"]
    C --> D["COUNT per session<br/>gives the session size"]
    D --> E["Size 6 or more: flag"]
```

This **gaps and islands** pattern (lag, mark starts, running sum) is one of the most useful SQL techniques in data engineering.

## Rule 3: sanctions screening
**Idea:** flag a payment if the debtor or creditor name equals a name on the sanctions list.

Names rarely match character for character ("S.A." vs "SA", upper vs lower case), so both sides are **normalised** first:

```
upper case  ->  replace anything not A-Z or 0-9 with a space  ->  collapse spaces  ->  trim
"Banco Nacional de Cuba, S.A."  ->  "BANCO NACIONAL DE CUBA S A"
```

```sql
SELECT DISTINCT p.payment_id, TRUE AS flag
FROM payments p
JOIN sanctions s
  ON s.name_norm = p.creditor_name_norm OR s.name_norm = p.debtor_name_norm
```
`sanctions` is built from the OFAC main names **and aliases** (`alt.csv`).

**Limit:** exact matching after normalisation. "Banco Nacional de Cuba SA" would not match "BANCO NACIONAL DE CUBA S A". Real systems use **fuzzy matching** (edit distance, phonetic and token-based scores) and accept more false positives to avoid missing a true match. Listed as future work.

## Rule 4: high-risk country
```sql
SELECT DISTINCT p.payment_id, TRUE AS flag
FROM payments p
JOIN fatf f ON f.iso2 = p.creditor_country OR f.iso2 = p.debtor_country
WHERE f.list = 'call_for_action'
```
Either side of the payment can trigger it. The country list is a small table you must refresh from the FATF site.

## Combining the rules: `scored_payments`
`scored_payments.sql` left joins the four flag views to every payment. Each payment gets four booleans and a `flag_count`. A payment can carry several flags.

```mermaid
erDiagram
    PAYMENTS ||--o| FLAGS_STRUCTURING : "left join"
    PAYMENTS ||--o| FLAGS_VELOCITY : "left join"
    PAYMENTS ||--o| FLAGS_SANCTIONED : "left join"
    PAYMENTS ||--o| FLAGS_HIGH_RISK : "left join"
```

`COALESCE(flag, FALSE)` turns a missing join row into `false`, so every payment has a definite value for each rule. `flagged_payments` is simply the rows where `flag_count > 0`.

Default run: 1,297 structuring, 2,136 velocity, 140 sanctions, 140 high-risk, **3,694 payments with at least one flag** (11.8%).

## The reporting tables

### `daily_reconciliation`
For each file date and format: messages received, clean payments, quarantined, duplicates and a `balanced` boolean (`received = clean + quarantined + duplicates`). 28 rows (14 days, 2 formats), all balanced.

### `corridor_stats`
Per sender country and receiver country: payments, total and average USD, flagged count and flag rate, ranked with `RANK() OVER (ORDER BY flag rate DESC)`. Corridors with fewer than 20 payments are excluded, so a corridor with one flagged payment out of two cannot top the ranking.

The default data gives a narrow 15 to 16% range because anomalies were injected evenly. On real data this is where concentrated risk would show.

### `daily_volume`
Per day: payments, total USD, flagged. It also uses window functions:
```sql
AVG(total_usd) OVER (ORDER BY payment_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)  -- 7-day average
total_usd / LAG(total_usd) OVER (ORDER BY payment_date) - 1                           -- change vs previous day
```

### `rule_evaluation`
Precision and recall per rule against the answer key. See [09](09-data-quality-and-evaluation.md).

## Try it
- `explore.py` tables 7 and 8 show real structuring and velocity cases.
- In `gold.py` change structuring `min_count` from 3 to 5 and re-run. Watch recall fall.
- Change velocity `max_gap` from 600 to 60. Which bursts are now split?
- Write a query returning the top 5 senders by total USD with `RANK()` (table 9 in `explore.py` has one).

## Check yourself
1. What is the difference between `ROWS` and `RANGE` frames?
2. Why does structuring use a centred window?
3. Walk through the velocity table above: where does `session_id` change and why?
4. Give one false positive and one false negative a name-matching rule can produce.
