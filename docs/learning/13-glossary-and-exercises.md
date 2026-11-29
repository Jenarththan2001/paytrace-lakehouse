# 13. Glossary and exercises

## Glossary
| Term | Plain meaning |
|---|---|
| **AML** | Anti-money laundering: rules and checks to stop illegal money flowing through the system |
| **Answer key / ground truth** | The labels saying which records are really anomalies, used only to score the rules |
| **Bronze, silver, gold** | The three layers: raw, clean, business-ready |
| **BIC** | Bank Identifier Code. Characters 5 and 6 are the country. |
| **Corridor** | A sender country to receiver country pair |
| **CI** | Continuous integration: tests run automatically on every push |
| **Creditor / debtor** | The payee / the payer |
| **DAX** | Power BI's formula language |
| **Dead-letter queue (quarantine)** | A place where records that cannot be processed are kept with a reason |
| **Deduplication** | Keeping one copy of repeated records |
| **ELT** | Extract, load, then transform inside the platform |
| **ECB** | European Central Bank, source of the FX reference rates |
| **FATF** | The international body that publishes high-risk jurisdiction lists |
| **Forward fill** | Filling a missing value with the last known one |
| **FX** | Foreign exchange |
| **Frame (window)** | Which neighbouring rows a window function looks at |
| **Idempotent** | Safe to run twice: same result as running once |
| **ISO 20022** | The modern XML standard for financial messages (`pacs.008` is a credit transfer) |
| **Lakehouse** | Files in a lake plus table-like structure and SQL |
| **Lazy evaluation** | Spark builds a plan and runs it only when you ask for a result |
| **Lineage** | Knowing where a record came from (the source file here) |
| **Medallion architecture** | The bronze, silver, gold pattern |
| **MT103** | The older SWIFT text message for a customer credit transfer |
| **OFAC / SDN** | The US sanctions office and its list of Specially Designated Nationals |
| **Parquet** | A compressed, typed, columnar file format |
| **Partition (data)** | A folder or chunk of a table split by a column such as date |
| **Partition (window)** | The group of rows a window function works within |
| **Precision** | Of the items flagged, the share that were right |
| **Recall** | Of the real anomalies, the share that were found |
| **F1** | One score balancing precision and recall |
| **Reconciliation** | Proving two totals agree |
| **Sessionisation** | Grouping events into bursts separated by a gap |
| **Shuffle** | Moving data between partitions, the expensive part of Spark |
| **Structuring** | Splitting a large payment into smaller ones to avoid a threshold |
| **UDF** | User-defined function: your code called per row by Spark |
| **Velocity** | How fast an account makes payments |
| **Window function** | A calculation across related rows that keeps every row |

## Exercises
Work through them in order. Each one touches a different part of the project.

### Level 1: read and run
1. Run the whole pipeline and write down the row counts at each layer. Check that the reconciliation identity holds.
2. Open one XML and one MT103 message from `data/raw` and label each element with the common field it becomes (use [04](04-message-formats-and-parsing.md)).
3. Run `scripts/explore.py`. Match each table to a box in the architecture diagram.
4. Open `dashboard/index.html`. Find the number of flagged payments on the page, then find the same number in `dashboard/data/flagged_payments.csv` (count the rows).

### Level 2: change and observe
5. Raise structuring `min_count` from 3 to 5. Predict what happens to recall, then run and check.
6. Lower velocity `max_gap` from 600 to 60 seconds. Which bursts are split? What changes in the false negatives?
7. Add a message with amount `-5` to a raw XML file. Which quarantine reason appears?
8. Generate data with a different seed. Which results change and which stay the same?
9. Compute one payment's `amount_usd` by hand from the ECB file and compare.

### Level 3: extend the pipeline
10. **New rule: round amounts.** Flag payments whose `amount_usd` is a multiple of 1,000 and above 5,000. Write the SQL file, add it to `scored_payments.sql`, add a unit test, and evaluate it (you will need to inject matching anomalies in the generator).
11. **New currency.** Add `SEK` to the generator's currency list. Does silver convert it without any code change? Why?
12. **Stricter validation.** Reject payments whose debtor and creditor countries are equal. Where in `silver.py` does the rule go, and what should the quarantine reason say?
13. **Fuzzy sanctions matching.** Replace the exact name match with a similarity score (for example token overlap or edit distance). Measure how precision and recall change. Why does recall usually rise and precision fall?
14. **Late-arriving data.** Add a message dated an earlier day than its file. What happens to the daily reconciliation, and which design would handle it properly?

### Level 4: engineering and scale
15. **Incremental load.** Change bronze so that re-running only ingests new files instead of overwriting everything. What do you need to track?
16. **Partition overwrite.** Make silver overwrite only the `payment_date` partitions that changed. Which Spark setting controls this?
17. **Table format.** Read about Delta Lake. Which of this repo's weaknesses (no merge, no history, no schema enforcement) would it address?
18. **Scheduling.** Sketch how Airflow or Databricks Workflows would run the four stages daily, with retries and an alert on a failed quality check.
19. **Scale test.** Generate `--per-day 100000`. Where does time go? (Use the Spark UI at `http://localhost:4040` while it runs.) Which step would you optimise first?

### Level 5: explain it
20. Explain the pipeline to a friend in five minutes using only the architecture diagram.
21. Write three honest sentences about what the evaluation results do and do not prove.
22. Pick any bug from [12](12-bugs-found-and-lessons.md) and describe how you would have found it without the dashboard.

## How to know you have learned it
You can, without notes:
- draw the three layers and say what is guaranteed at each,
- explain why a message can never silently disappear,
- write the velocity sessionisation query from scratch,
- compute precision and recall from three numbers,
- explain why recall of 1.000 here is not a claim about real fraud.
