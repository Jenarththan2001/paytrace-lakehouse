# 07. Silver layer

Code: [`src/paytrace/silver.py`](../../src/paytrace/silver.py) and [`src/paytrace/fx.py`](../../src/paytrace/fx.py).

## Why we do it
Bronze is faithful but unusable: text blobs in two formats, bad rows, repeats and amounts in nine currencies. Silver turns it into **one clean, typed, unique table** that everyone can trust, and records **everything it rejected, with a reason**.

## The promise of silver
| Promise | How |
|---|---|
| One schema | Both formats parsed into 13 common fields |
| Correct types | Amount is a double, time is a timestamp |
| Valid | Basic rules enforced (amount, BIC format, currency code) |
| Unique | One row per `payment_id` |
| Comparable | Every amount also in USD |
| Nothing lost | Rejected rows kept in `quarantine`, repeats kept in `duplicates` |

## The flow
```mermaid
flowchart TD
    B[(Bronze messages)] --> P[Parse with the UDF<br/>both formats]
    P --> PF{Parsed?}
    PF -->|no| Q1[Quarantine<br/>reason = parse error]
    PF -->|yes| V{Passes validation?}
    V -->|no| Q2[Quarantine<br/>reason = rule broken]
    V -->|yes| DD{First delivery<br/>of payment_id?}
    DD -->|no| D[(Duplicates)]
    DD -->|yes| FX{ECB rate found?}
    FX -->|no| Q3[Quarantine<br/>reason = no FX rate]
    FX -->|yes| OK[(Payments with amount_usd)]
```

## Step by step

### 1. Parse
A Spark UDF calls `parse_message` for every row. It returns the 13 fields plus an `error` field. If parsing fails, the fields are empty and `error` holds the reason.

```mermaid
sequenceDiagram
    participant S as Spark (JVM)
    participant PY as Python worker
    participant PM as parse_message

    S->>PY: raw_message, msg_format (one row)
    PY->>PM: call parser
    alt ok
        PM-->>PY: record
        PY-->>S: fields + error NULL
    else ParseError
        PM-->>PY: raise
        PY-->>S: fields NULL + error text
    end
```

Two details:
- `created_ts` is passed **as text** (ISO format) and turned into a timestamp by Spark afterwards. Passing a Python `datetime` out of a UDF shifted times by the machine's timezone. See [12](12-bugs-found-and-lessons.md).
- Any unexpected exception is caught too (`unexpected: <type>`), so one odd message cannot crash the job.

### 2. Quarantine (the dead-letter pattern)
Rejected messages go to `silver/quarantine` with:

| Column | Meaning |
|---|---|
| `reason` | Why it was rejected |
| `payment_id_hint` | Best-effort id pulled out of the raw text (`MsgId="..."` or `:20:`) so we can still trace it |
| `raw_message` | The original text |
| `source_file`, `msg_format` | Lineage |

This is the **dead-letter queue** pattern from messaging systems: bad records are parked, not lost and not allowed to block the good ones. In the default run, 197 messages were quarantined, all for the same reason: `missing field CdtTrfTxInf/CdtrAcct/Id/Othr/Id`.

### 3. Validation rules
After a message parses, these rules apply (first failure wins):

| Rule | Reason text |
|---|---|
| `amount <= 0` | non-positive amount |
| BIC not matching `^[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?$` (debtor or creditor) | invalid debtor BIC, invalid creditor BIC |
| currency not three capital letters | invalid currency code |

The generator never produces these cases, so the default run quarantines none for these reasons. They are there as guards, and you can add a bad message to see them work.

### 4. De-duplicate
Payment systems often deliver a message more than once. We keep the **first** delivery and set the rest aside.

```sql
row_number() OVER (PARTITION BY payment_id ORDER BY created_ts, source_file) AS rn
```
- `rn = 1`: the payment, kept.
- `rn > 1`: written to `silver/duplicates`.

The default run found 212 duplicates. One subtlety: the generator re-sent 213 messages, but one was a copy of a malformed message. Both copies fail parsing, so that pair ends in quarantine (this is also why quarantine is 197 and not 196, the number of injected malformed messages).

### 5. Convert to USD
Amounts arrive in nine currencies, so totals and rules need one currency.

**The ECB quotes rates as "units of currency per 1 EUR".** To convert an amount from currency X to USD:

```
amount_usd = amount / rate(X per EUR) * rate(USD per EUR)
```
Divide by the X rate to get euros, then multiply by the USD rate to get dollars. EUR itself has a rate of 1.

Worked example with illustrative round numbers (not real rates): 1,000 INR when 1 EUR = 100 INR and 1 EUR = 1.10 USD:
`1000 / 100 * 1.10 = 11.00 USD`.

```mermaid
flowchart LR
    A[1000 INR] -->|divide by 100 INR per EUR| E[10 EUR]
    E -->|multiply by 1.10 USD per EUR| U[11.00 USD]
```

How `fx.py` prepares the rates:
1. Read `eurofxref-hist.csv` (one row per working day, one column per currency). `N/A` means no rate.
2. Reshape to long form: `(date, currency, eur_rate)`.
3. Build a **daily calendar** from 2020-01-01 to 2026-12-31 and **forward fill** each currency, so weekends and holidays use the last working-day rate.
4. Add `EUR` with rate 1.

Spark then **left joins** each payment to the rate for its currency and date, and the USD rate for the same date. If there is no rate, the message is quarantined with `no FX rate for currency/date`. A missing rate is never silently turned into zero.

### 6. Write
Three tables, all overwritten on each run:
- `silver/payments` (partitioned by `payment_date`): 31,192 rows
- `silver/quarantine`: 197 rows
- `silver/duplicates`: 212 rows

## The reconciliation identity
```
bronze rows = payments + quarantine + duplicates
31,601     = 31,192   + 197        + 212
```
A data quality check proves this every run ([09](09-data-quality-and-evaluation.md)).

## Design choices and trade-offs
| Choice | Reason | Trade-off |
|---|---|---|
| Python UDF for parsing | Reuses tested parsers | Slower than built-in functions; fine at this size |
| Keep the first duplicate by time then file | Deterministic result | Assumes the first delivery is the good one |
| Quarantine instead of fixing | Honest and auditable | Someone must review the quarantine |
| Forward-filled FX | Weekend payments still convert | A holiday uses a stale rate |
| Rates from the payment's own date | Fair historical conversion | Needs a rate table covering the dates |

## Try it
- `explore.py` table 4 shows quarantine rows. Table 3 shows the silver schema.
- Add a fake message with amount `-5` to a raw file and see which reason appears.
- Compute one conversion by hand from `eurofxref-hist.csv` and compare to `amount_usd`.

## Check yourself
1. Why is `created_ts` passed to Spark as text?
2. Why keep a `payment_id_hint` for rejected messages?
3. A payment is dated on a Sunday. Which rate does it use, and why?
4. Why is the duplicate count 212 when 213 were injected?
