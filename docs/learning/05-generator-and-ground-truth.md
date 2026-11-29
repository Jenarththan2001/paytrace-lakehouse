# 05. Generator and ground truth

Code: [`src/paytrace/generator.py`](../../src/paytrace/generator.py).

## Why generate data at all?
Real payment data is confidential, so it cannot go in a public repo. Public fraud datasets exist, but they are widely used and have their own quirks. Generating our own gives something better for learning:

| Benefit | Explanation |
|---|---|
| **Safe** | No real customer, employer or bank data |
| **An answer key** | We know exactly which payments are anomalies, so we can **measure** the rules |
| **Controllable** | Change a seed or a count and get new data |
| **Reproducible** | The same seed always gives the same data |

The cost: the data is only as realistic as we make it, and we wrote both the anomalies and the rules. [09](09-data-quality-and-evaluation.md) explains why that limits what the results prove.

## What it produces
```mermaid
flowchart LR
    G[generator.py<br/>seed, days, per-day] --> X[data/raw/pacs008/<br/>one XML file per day]
    G --> M[data/raw/mt103/<br/>one text file per day]
    G --> T[data/raw/ground_truth.csv<br/>payment_id, anomaly_type]
```

Run: `python -m paytrace.generator --days 14 --per-day 2000 --seed 7`

## How a day is generated
```mermaid
sequenceDiagram
    participant Main as generate()
    participant Rng as Seeded random generator
    participant Day as One day of payments
    participant Files as Output files

    Main->>Rng: Random(seed)
    Main->>Rng: make 400 senders (name, account, country, BIC)
    loop for each day
        Main->>Day: 2000 normal payments
        Main->>Day: add structuring groups
        Main->>Day: add velocity bursts
        Main->>Day: tag some as sanctioned
        Main->>Day: tag some as high-risk country
        Main->>Day: split into XML (70%) and MT (30%)
        Main->>Day: damage about 1% of clean XML (malformed)
        Main->>Day: re-send about 1% of XML (duplicates)
        Day->>Files: write the XML file, the MT file
    end
    Main->>Files: write ground_truth.csv
```

## The normal payments
- 400 invented senders, each with an account number and a country.
- Amount: drawn from a **log-normal** distribution (capped at 500,000). Real payment amounts are skewed: many small, few large. Log-normal captures that.
- Currency and receiver country are random, and the receiver is always in a different country (cross-border).
- Timestamp: a random second within the day.
- Identifier: `PT` plus eight digits, for example `PT00000217`.

## The injected anomalies
| Anomaly | How it is created | Label |
|---|---|---|
| **Structuring** | 20 groups per day (2000 / 100): one sender, 3 to 6 payments in USD between 9,000 and 9,900 | `structuring` |
| **Velocity** | 13 groups per day (2000 / 150): one sender, 8 to 15 payments spaced 20 to 90 seconds apart | `velocity` |
| **Sanctioned** | 10 payments per day (2000 / 200): beneficiary name replaced by a name from the OFAC list | `sanctioned` |
| **High-risk country** | 10 payments per day: beneficiary country set to KP, IR or MM, and the BIC changed to match | `high_risk` |
| **Malformed** | About 1% of clean XML messages lose the creditor account element | `malformed` |
| **Duplicate** | About 1% of XML messages are re-sent (same id) | `duplicate` (id ends in `#dup`) |

A payment can carry more than one label, written with a bar: `structuring|sanctioned`.

## The ground truth file
```
payment_id,anomaly_type
PT00000001,clean
PT00001452,sanctioned
PT00004210,structuring|sanctioned
PT00000431,malformed
PT00000431#dup,duplicate
```
- One row per payment, plus one row per duplicate delivery (id with `#dup`).
- This file is **never read by the pipeline logic**. Only evaluation code (`dq.py` and `gold.py`) reads it, to score the results.

## Why the answer key matters
A rule that flags 3,000 payments sounds impressive, but is it right? Without labels you cannot tell. With labels you can count:
- **True positives**: flagged and really an anomaly,
- **False positives**: flagged but normal,
- **False negatives**: an anomaly the rule missed.

That gives precision and recall (see [09](09-data-quality-and-evaluation.md)).

## Realism limits and how they showed up
Generating data by hand embeds your assumptions. Two real examples from this project:
1. The first version flagged **same-country** corridors as 100% risky, because only injected payments could have the same sender and receiver country. A pattern the generator accidentally created, not a real insight. Fixed by re-routing.
2. High-risk recall was 73.6% at first. MT103 takes its country from the BIC, and the generator changed the country without changing the BIC. The pipeline was right; the **data** was inconsistent. Fixed in the generator.

See [12](12-bugs-found-and-lessons.md). Lesson: when a result looks suspicious, check the data generator as well as the pipeline.

## Try it
- Generate a tiny dataset: `python -m paytrace.generator --days 1 --per-day 50 --seed 1` and open the output files.
- Change `--seed` and compare `ground_truth.csv`.
- Count labels: `cut -d, -f2 data/raw/ground_truth.csv | sort | uniq -c`.

## Check yourself
1. Why is the answer key not used inside the pipeline?
2. Why are amounts drawn from a log-normal distribution?
3. What is the difference between a bug in the pipeline and a bug in the generator? How did you tell them apart in the high-risk case?
