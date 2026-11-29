# 02. Lakehouse and Spark theory

## Why we do it: the problem with one big table
If you read raw messages and write straight to a final report table, three things go wrong:
- A bug in your cleaning code **destroys** information, and you cannot rebuild because the raw data is gone.
- You cannot explain a number, because you cannot show where it came from.
- A new requirement (for example a new rule) means starting over.

The fix is to keep the data in **stages** with different promises. That is the medallion (bronze, silver, gold) pattern.

## Data lake, warehouse, lakehouse
| | Data lake | Data warehouse | Lakehouse |
|---|---|---|---|
| Stores | Any files, cheap | Structured tables | Files plus table features |
| Schema | Decided when reading (schema-on-read) | Decided when writing (schema-on-write) | Both, by layer |
| Strength | Flexible, cheap, keeps raw data | Fast SQL, reliable | Combines both |
| Weakness | Easily becomes a mess | Rigid, costlier | More to design |

This project is a small lakehouse: Parquet files on disk organised in layers, queried with Spark SQL.

## The medallion layers
| Layer | Promise | Mutated? | In this repo |
|---|---|---|---|
| **Bronze** | "This is exactly what we received." | Never edited, only appended or replaced whole | `bronze/messages` |
| **Silver** | "This is clean, typed, unique and validated." | Rebuilt from bronze | `silver/payments`, `quarantine`, `duplicates` |
| **Gold** | "This answers a business question." | Rebuilt from silver | `gold/*` |

```mermaid
flowchart LR
    RAW[Raw files<br/>XML and text] --> BR[Bronze<br/>keep everything]
    BR --> SI[Silver<br/>clean and typed]
    SI --> GO[Gold<br/>business tables]
    GO --> BI[Dashboards and reports]
    BR -.->|replay if silver logic changes| SI
    SI -.->|replay if a rule changes| GO
```

The dotted arrows are the whole point: because each layer can be **rebuilt** from the one before, you can fix a bug or change a rule and regenerate everything.

## ELT, not ETL
- **ETL**: transform before loading. Raw data is lost if the transform is wrong.
- **ELT**: load raw first (bronze), then transform inside the platform (silver, gold). This repo does ELT.

## Idempotency
An operation is **idempotent** if running it twice gives the same result as running it once. Pipelines get re-run all the time (a failure, a fix, a retry), so this matters more than speed.

How we achieve it: every write uses `mode("overwrite")`. Running `run_pipeline` again replaces each table with identical content instead of appending duplicates.

```mermaid
flowchart TD
    A[Run 1] --> W1["write mode overwrite"]
    B[Run 2 same input] --> W2["write mode overwrite"]
    W1 --> T[Table with N rows]
    W2 --> T
```

The alternative (append) would double the rows on every re-run unless you add de-duplication logic. Overwrite is the simplest correct choice at this size. At larger scale you would overwrite per partition (for example one day) or use a table format with merge support such as Delta Lake.

## Parquet and partitioning
**Parquet** stores data by column, compressed, with types. Benefits:
- Reading three columns of a 30-column table touches only those columns.
- Types survive (a timestamp is still a timestamp, not text).

**Partitioning** splits files into folders by a column value:
```
silver/payments/payment_date=2026-11-01/part-....parquet
silver/payments/payment_date=2026-11-02/part-....parquet
```
A query filtered to one day reads only that folder (**partition pruning**). We partition bronze by `msg_format` and silver payments by `payment_date`.

## How Spark runs your code
Spark splits work across **executors**. In `local[*]` mode, "executors" are your CPU cores on one machine, but the model is identical to a cluster.

```mermaid
sequenceDiagram
    participant Code as Your Python code
    participant Driver as Spark driver
    participant Plan as Query plan
    participant Ex as Executors (cores)
    participant Disk as Parquet files

    Code->>Driver: df.filter(...).select(...) (transformations)
    Driver->>Plan: record the steps, run nothing yet
    Code->>Driver: df.write.parquet(...) (an action)
    Driver->>Plan: optimise the whole plan
    Plan->>Ex: split into tasks per partition
    Ex->>Disk: read partitions
    Ex->>Ex: filter, join, aggregate
    Ex->>Disk: write output files
    Driver-->>Code: done
```

Key ideas:
- **Lazy evaluation.** Transformations (`filter`, `select`, `join`) only build a plan. **Actions** (`count`, `write`, `show`) trigger execution. This lets Spark optimise the whole plan together.
- **Partitions** are chunks of data processed in parallel.
- **Shuffle.** Operations that need related rows together (a join, `groupBy`, a window with `PARTITION BY`) move data between partitions. Shuffles are the expensive part of Spark jobs.
- **Narrow vs wide.** A `filter` works on one partition at a time (narrow). A join or window needs a shuffle (wide).

Where it shows up here:
- Window functions in the SQL rules partition by `debtor_account`, so all of one sender's payments are brought together (a shuffle).
- `spark.sql.shuffle.partitions` is set to 8 in `spark.py`. The default is 200, which is wasteful for 31,000 rows on one laptop.

## Python UDFs and their cost
A **UDF** (user-defined function) lets Spark call your Python code per row. We use one to parse messages (`_parse` in `silver.py`).

The cost: Spark moves each row from its JVM engine to a Python process and back. That is slower than Spark's built-in functions. We accept it because:
- the parsers are plain Python and easy to unit test,
- 31,601 rows is small,
- the parsing logic (XML and MT text) is awkward to express in built-in functions.

At large scale you would look at pandas UDFs, built-in XML functions or parsing before Spark. Knowing this trade-off is a good interview answer.

## Local mode vs a real cluster
| | This repo | Production |
|---|---|---|
| Spark master | `local[*]` | YARN, Kubernetes or Databricks |
| Storage | Local folder | Cloud object storage (S3, ADLS) |
| Table format | Plain Parquet | Delta Lake or Iceberg |
| Scheduling | You or CI | Airflow, Databricks Workflows |

The transformation code would barely change. That is why practising locally is useful.

## Try it
- In `spark.py`, change `shuffle.partitions` from 8 to 200 and time `run_pipeline`. Does it get slower?
- Run `ls ~/paytrace-lake/silver/payments` and find the partition folders.

## Check yourself
1. Why does overwrite make the pipeline safe to re-run?
2. What is the difference between a transformation and an action?
3. Why do window functions with `PARTITION BY` cause a shuffle?
4. Give one reason to use a Python UDF here and one reason to avoid it at scale.
