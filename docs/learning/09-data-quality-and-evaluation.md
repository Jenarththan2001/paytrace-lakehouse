# 09. Data quality and evaluation

Code: [`src/paytrace/dq.py`](../../src/paytrace/dq.py) and `evaluate()` in [`src/paytrace/gold.py`](../../src/paytrace/gold.py).

This section covers two different questions:
1. **Data quality:** is the data the pipeline produced internally consistent?
2. **Evaluation:** are the rules finding the right things?

## Why we do it
A pipeline that runs without errors can still produce wrong data: rows silently dropped, duplicates, nulls, a bad join. Nobody notices until a dashboard number is wrong. Quality checks make the pipeline **prove** its own output on every run, and fail loudly when it cannot.

## Dimensions of data quality
| Dimension | Question | Check in this repo |
|---|---|---|
| Completeness | Is anything missing or lost? | Row reconciliation, no nulls in key columns |
| Uniqueness | Any repeated records? | `payment_id` unique in silver |
| Validity | Are values allowed? | All amounts positive, BIC and currency format rules (in silver) |
| Consistency | Do totals agree between layers? | bronze = silver + quarantine + duplicates |
| Timeliness and accuracy | Right dates, right numbers? | Timezone and FX checks by hand and by tests (see [12](12-bugs-found-and-lessons.md)) |

## The five checks
Run by `run_checks` after gold, written to `dq_report.json`.

| # | Check | Passes when | Default run |
|---|---|---|---|
| 1 | Row reconciliation | bronze = payments + quarantine + duplicates | 31,601 = 31,192 + 197 + 212 |
| 2 | `payment_id` unique in silver | distinct ids = rows | 31,192 rows |
| 3 | No nulls in key columns | none of payment_id, created_ts, amount, currency, debtor_account, creditor_account, amount_usd is null | 0 rows |
| 4 | All amounts positive | no `amount <= 0` or `amount_usd <= 0` | 0 rows |
| 5 | Quarantine rate below 5% | quarantined / received < 0.05 | 0.62% |

A sixth check is added by the pipeline runner: **daily reconciliation balanced** (every day and format balances). It fails the run if any day does not.

### Why a quarantine-rate threshold?
A few rejects are normal. If suddenly 30% are rejected, something upstream changed (a new format, a broken feed). The threshold turns a silent disaster into a failed run.

## How a check failure surfaces
```mermaid
sequenceDiagram
    participant RP as run_pipeline
    participant DQ as run_checks
    participant LK as Lake
    participant OS as Operating system or CI

    RP->>DQ: run checks
    DQ->>LK: count rows, uniques, nulls, rates
    DQ->>LK: write dq_report.json
    DQ-->>RP: report with passed true or false per check
    alt every check passed
        RP-->>OS: print "all data quality checks passed", exit 0
    else some check failed
        RP-->>OS: print "N check(s) FAILED", exit 1
        OS->>OS: CI job turns red, scheduler alerts
    end
```
Exit codes are how automation learns about failure. A pipeline that always exits 0 hides problems.

## Reconciliation in depth
The idea comes from accounting: two independent sources of the same total must agree.

```mermaid
flowchart LR
    R["Received<br/>31,601"] --> EQ{"=?"}
    C["Clean 31,192"] --> S["Sum 31,601"]
    Q["Quarantine 197"] --> S
    D["Duplicates 212"] --> S
    S --> EQ
    EQ -->|equal| OK[Balanced]
    EQ -->|not equal| BAD[Rows lost or invented]
```

If a join accidentally multiplied rows, or a filter dropped some, this identity would break immediately. The same test runs per file date and format in the gold `daily_reconciliation` table, so a problem can be traced to a day.

## Evaluation against the answer key
The generator knows which payments are anomalies ([05](05-generator-and-ground-truth.md)). We compare each rule's flags with those labels.

### Confusion counts
| | Really an anomaly | Really normal |
|---|---|---|
| **Flagged** | True positive (TP) | False positive (FP) |
| **Not flagged** | False negative (FN) | True negative (TN) |

### Metrics
```
precision = TP / (TP + FP)     of everything flagged, how much was right?
recall    = TP / (TP + FN)     of all real anomalies, how many were found?
F1        = 2 * precision * recall / (precision + recall)
```
- High **precision**, low recall: the rule is cautious, it misses things.
- High **recall**, low precision: the rule catches things but buries reviewers in false alarms.
- **F1** is a single number balancing both.

Worked example: structuring, default run. TP = 1,278, FP = 19, FN = 0.
- precision = 1278 / (1278 + 19) = **0.9854**
- recall = 1278 / (1278 + 0) = **1.000**
- F1 = 2 x 0.9854 x 1.0 / 1.9854 = **0.9926**

### Why not use accuracy?
Accuracy = correct / total. If only 1% of payments are anomalies, a rule that flags **nothing** is 99% accurate and useless. Precision and recall focus on the rare class that matters.

### The results
| Rule | TP | FP | FN | Precision | Recall | F1 |
|---|---|---|---|---|---|---|
| Structuring | 1,278 | 19 | 0 | 0.985 | 1.000 | 0.993 |
| Velocity | 2,110 | 26 | 0 | 0.988 | 1.000 | 0.994 |
| Sanctions | 140 | 0 | 0 | 1.000 | 1.000 | 1.000 |
| High-risk country | 140 | 0 | 0 | 1.000 | 1.000 | 1.000 |

Also checked in `dq.py`: **malformed messages** (196 injected, 196 quarantined, recall 1.0) and **duplicates** (213 injected, 212 detected, recall 0.9953; the missing one is a copy of a malformed message, see [07](07-silver-layer.md)).

## How to read these numbers honestly
These results look excellent. Be clear about why:
- We **wrote the anomalies and the rules**. The rules are tuned to the shape of the injected anomalies, so finding them is nearly guaranteed. This tests that the rules do what we designed, not that they catch real fraud.
- The anomaly rate is about 12% of payments, far higher than real fraud rates (often well below 1%). With a rare class, precision becomes much harder.
- Labels have noise: the 19 structuring "false positives" are ordinary payments from a sender who also structured nearby. The rule is arguably right to flag them.
- Real evaluation needs labelled real data, fuzzy matching, threshold tuning, and measurement over time.

Saying this plainly in a README and in interviews is a strength, not a weakness. It shows you understand what the measurement means.

## Try it
- Open `~/paytrace-lake/dq_report.json` and read it.
- Force a failure: add `raise` after a line in the quarantine step, or lower the 5% threshold in `dq.py` to `0.001` and re-run. Watch the exit code with `echo $?`.
- Change a rule threshold, re-run, and recompute precision by hand from the TP and FP counts.

## Check yourself
1. Why is "no error was raised" not proof the data is right?
2. If a rule has precision 0.9 and recall 0.5, describe its behaviour in a sentence.
3. Why can accuracy be misleading for fraud rules?
4. Name two reasons our 1.000 recall does not mean the rules would work on real fraud.
