# Architecture

This document describes how PayTrace is designed and why, for engineers reviewing or extending it. Individual choices are recorded in [`decisions/`](decisions/README.md). For a teaching walk-through, see the [learning guide](learning/README.md).

## 1. Purpose and scope
**Goal:** a reproducible batch pipeline that turns raw cross-border payment messages in two formats (ISO 20022 `pacs.008` and SWIFT MT103) into trusted analytics tables, with detection rules whose quality is measured.

**In scope:** ingestion, parsing, validation, quarantine, de-duplication, currency conversion, rule-based flagging, reconciliation, data quality checks, dashboards, tests and CI.

**Out of scope:** streaming ingestion, settlement and confirmation messages, real customer data, production-grade fraud models, access control, orchestration.

## 2. Quality attributes (what the design optimises for)
| Attribute | How the design serves it |
|---|---|
| **Correctness** | Every message ends in exactly one place; a reconciliation check proves it each run |
| **Auditability** | Bronze keeps raw text and source file; quarantine keeps the rejection reason |
| **Reproducibility** | Fixed seed, pinned PySpark, explicit Java and Python versions, same commands locally and in CI |
| **Testability** | Parsers are pure Python; rules are SQL files tested on tiny hand-made data |
| **Honesty** | Synthetic data is labelled as such; evaluation results carry their limits |
| **Simplicity** | Plain Parquet, overwrite writes, local Spark; no infrastructure to run it |

## 3. Components
```mermaid
flowchart TD
    subgraph INPUT[Inputs]
        GEN[generator.py<br/>synthetic messages + answer key]
        REF[Reference data<br/>ECB, OFAC, FATF]
    end

    subgraph CORE[Pipeline: PySpark]
        BR[bronze.py<br/>raw ingestion]
        PAR[parsers.py<br/>pure Python, no Spark]
        SI[silver.py<br/>parse, validate, quarantine,<br/>deduplicate, convert]
        FX[fx.py<br/>daily ECB rate table]
        GO[gold.py<br/>runs SQL, writes tables]
        SQL[sql/*.sql<br/>rules and reports]
        DQ[dq.py<br/>quality checks]
    end

    subgraph OUTPUT[Outputs]
        LAKE[(Parquet lake<br/>bronze, silver, gold)]
        EXP[export.py]
        HTML[HTML dashboard]
        CSV[CSV files for Power BI]
    end

    GEN --> BR
    BR --> SI
    PAR -.->|called by a UDF| SI
    FX --> SI
    REF --> FX
    REF --> GO
    SI --> GO
    SQL -.->|rendered with parameters| GO
    GO --> DQ
    BR --> LAKE
    SI --> LAKE
    GO --> LAKE
    LAKE --> EXP
    EXP --> HTML
    EXP --> CSV
```

| Component | Responsibility | Depends on |
|---|---|---|
| `paths.py` | Locations of raw data, reference data and the lake, overridable by `PAYTRACE_RAW` and `PAYTRACE_LAKE` | nothing |
| `spark.py` | Creates the local Spark session (UTC session timezone, 8 shuffle partitions) | PySpark |
| `generator.py` | Writes synthetic messages and `ground_truth.csv` | `paths.py` |
| `parsers.py` | Splits files into messages and parses each into a common 13-field record | standard library |
| `bronze.py` | One row per message, unmodified, with source file and ingestion time | `parsers.split_*` |
| `fx.py` | ECB rates as a forward-filled daily table | pandas |
| `silver.py` | Parse, validate, quarantine, de-duplicate, convert to USD | `parsers.py`, `fx.py` |
| `gold.py` + `sql/` | Four rules, scored payments, reconciliation, corridor and daily tables, evaluation | silver, reference data |
| `dq.py` | Five consistency checks and answer-key scoring | bronze, silver |
| `export.py` | CSV files, JSON and the self-contained HTML dashboard | gold, dq report |

## 4. Data flow and guarantees
```mermaid
flowchart LR
    A[Raw files] -->|"as received"| B[(Bronze)]
    B -->|"typed, valid, unique, in USD"| S[(Silver payments)]
    B -->|"rejected + reason + raw text"| Q[(Quarantine)]
    B -->|"repeat deliveries"| D[(Duplicates)]
    S -->|"rule flags, aggregates"| G[(Gold)]
```

| Layer | Guarantee | Enforced by |
|---|---|---|
| Bronze | Exactly what was received, nothing dropped | No transformation in `bronze.py` |
| Silver | One typed, valid, unique row per payment; every rejected or repeated message accounted for | Validation rules, `row_number()` de-duplication, reconciliation check |
| Gold | Each table answers one named question and is rebuilt from silver | SQL files, parameters in `PARAMS` |

**Invariant:** `bronze rows = silver payments + quarantine + duplicates`. A data quality check and the daily reconciliation table both assert it.

## 5. Data model
| Table | Grain | Key columns |
|---|---|---|
| `bronze/messages` | one received message | `raw_message`, `msg_format`, `source_file`, `ingested_at` |
| `silver/payments` | one unique payment | `payment_id`, `created_ts`, `amount`, `currency`, `amount_usd`, party fields, `payment_date` |
| `silver/quarantine` | one rejected message | `reason`, `payment_id_hint`, `raw_message` |
| `silver/duplicates` | one repeated delivery | `payment_id`, `source_file` |
| `gold/scored_payments` | one payment | four rule booleans, `flag_count` |
| `gold/daily_reconciliation` | file date x format | received, clean, quarantined, duplicates, `balanced` |
| `gold/corridor_stats` | country pair | payments, flagged, flag rate, risk rank |
| `gold/daily_volume` | day | payments, total USD, 7-day average |

## 6. Runtime environments
```mermaid
flowchart LR
    subgraph DEV[Developer machine]
        W[Windows<br/>editor, git, browser]
        L[WSL Ubuntu<br/>Java 17, Python 3.12, Spark]
    end
    subgraph CI[GitHub Actions]
        J1[Job 1: unit tests]
        J2[Job 2: end-to-end small sample]
    end
    W -->|runs commands in| L
    W -->|git push| CI
    J1 --> J2
```
- **Local:** Spark runs in `local[*]` mode inside Linux. The lake is written to a folder outside the synced working directory (`PAYTRACE_LAKE`).
- **CI:** a clean Ubuntu runner, Java 17, Python 3.12, a 4-day, 400-per-day sample, all quality checks.
- The same commands run in both, so a CI failure can be reproduced locally.

## 7. Cross-cutting concerns

### Quality and observability
- Five consistency checks plus the daily reconciliation, written to `dq_report.json`.
- The pipeline exits non-zero if any check fails, so automation can react.
- Rule quality is measured against the answer key (precision, recall, F1) and reported on the dashboard with its caveat.

### Error handling
- A message that cannot be parsed never stops the run. It goes to quarantine with a reason (including unexpected exceptions).
- A missing FX rate quarantines the message instead of producing a zero.

### Privacy and confidentiality
- No data, log format or code from any employer or private system is used.
- Payment data is generated. Reference data is public.
- Exported CSVs exclude party names, because sanctioned beneficiaries are real names from a public list.

### Security
Not applicable at this scale (no secrets, no network services). The only network use is downloading public reference files.

## 8. Scalability: what changes at production size
The code structure carries over. These are the changes I would make, and why.

| Today | At scale | Reason |
|---|---|---|
| Local Spark | Cluster (Kubernetes, YARN or Databricks) | Data volume |
| Plain Parquet, whole-table overwrite | Delta Lake or Iceberg with partition overwrite or `MERGE` | Incremental loads, history, schema enforcement |
| Python UDF for parsing | Parse closer to the source, or use vectorised or built-in XML functions | Avoid JVM to Python round trips |
| One run reads all files | Incremental ingestion by file or watermark | Do not reprocess history |
| Manual or CI trigger | Orchestrator with retries and alerting | Operations |
| Exact-name sanctions match | Fuzzy matching with scoring and a review queue | Real names vary |
| Static dashboard | A BI service reading gold tables directly | Freshness and access control |

## 9. Known limitations
1. The messages are synthetic, and the anomalies and rules were written by the same author, so recall near 1.0 shows the rules work as designed, not that they would catch real fraud.
2. The anomaly rate (about 12% of payments flagged) is far above real fraud rates.
3. `pacs.008` messages are simplified and not schema-validated.
4. The FATF table is hand-maintained and dated June 2025.
5. MT103 timestamps have minute resolution, because the message carries only `HHMM`.
6. Sanctions matching is exact after normalisation.
7. FX rates are forward-filled over weekends and holidays.

## 10. Risks and mitigations
| Risk | Mitigation |
|---|---|
| A change silently drops or duplicates rows | Reconciliation invariant checked every run and per day |
| Timezone shifts move payments to the wrong day | Timestamps pass through Spark as text, session timezone fixed to UTC (decision 0007) |
| Generated data teaches the wrong lesson | Answer key, documented limitations, two generator bugs found and fixed (see the [learning guide](learning/12-bugs-found-and-lessons.md)) |
| Reference sources change or block CI | Public, stable sources; the end-to-end job is the early warning |
| Dependency drift (newer pandas or Python) | PySpark pinned; versions documented; tested on a fresh clone |
