# 01. Overview and architecture

## Why this project exists
Banks and payment companies receive huge numbers of payment messages in different formats. Before anyone can analyse them, a data pipeline has to:
1. collect the messages exactly as they arrive,
2. turn different formats into one clean structure,
3. reject or set aside bad data without losing track of it,
4. enrich the data (here: convert currencies, screen against sanctions and risk lists),
5. produce tables that analysts, compliance teams and dashboards can trust.

PayTrace does all five on synthetic cross-border payments, using real public reference data. The point is to practise the **engineering** around data: structure, quality, testing and reproducibility.

## The system on one page
```mermaid
flowchart LR
    subgraph SRC[Sources]
        G[Message generator<br/>pacs.008 XML + MT103 text<br/>with injected anomalies]
        ECB[ECB FX rates]
        OFAC[OFAC SDN list]
        FATF[FATF country list]
    end

    subgraph BRONZE[Bronze: raw]
        B[(messages<br/>as received)]
    end

    subgraph SILVER[Silver: clean]
        P[(payments<br/>USD, unique)]
        Q[(quarantine<br/>+ reason)]
        D[(duplicates)]
    end

    subgraph GOLD[Gold: analytics]
        S[(scored payments<br/>4 SQL rules)]
        R[(daily<br/>reconciliation)]
        C[(corridor stats)]
        V[(daily volume)]
        E[(rule evaluation)]
    end

    G --> B
    B -->|parse both formats,<br/>validate, dedupe| P
    B --> Q
    B --> D
    ECB -->|convert to USD| P
    P --> S
    OFAC -->|sanctions screening| S
    FATF -->|high-risk countries| S
    P --> R
    Q --> R
    D --> R
    S --> C
    S --> V
    S --> E
    G -.->|answer key| E
    S --> X[CSV export]
    X --> H[HTML dashboard]
    X --> PB[Power BI report]
```

## What happens in one run
`python -m paytrace.run_pipeline` calls the layers in order.

```mermaid
sequenceDiagram
    actor U as You
    participant RP as run_pipeline.py
    participant BR as bronze.py
    participant SI as silver.py
    participant GO as gold.py
    participant DQ as dq.py
    participant LK as Lake (Parquet files)

    U->>RP: python -m paytrace.run_pipeline
    RP->>BR: build_bronze(spark)
    BR->>LK: read raw files, write bronze/messages
    BR-->>RP: 31,601 rows
    RP->>SI: build_silver(spark)
    SI->>LK: read bronze, write payments, quarantine, duplicates
    SI-->>RP: 31,192 / 197 / 212
    RP->>GO: build_gold(spark)
    GO->>LK: read silver, run SQL rules, write gold tables
    GO-->>RP: table counts and rule evaluation
    RP->>DQ: run_checks(spark)
    DQ->>LK: read bronze, silver, ground truth
    DQ-->>RP: report with pass or fail per check
    RP-->>U: exit code 0 if every check passed, else 1
```

After that, `python -m paytrace.export` turns the gold tables into CSV files and the HTML dashboard.

## The lifecycle of one message
Every message ends in exactly one of three places. This is the most important rule in the pipeline, and a data quality check enforces it.

```mermaid
stateDiagram-v2
    [*] --> Received: file read into bronze
    Received --> ParseFailed: cannot be parsed
    Received --> Invalid: parsed but breaks a rule
    Received --> Parsed: parsed and valid
    Parsed --> Duplicate: payment_id already seen
    Parsed --> NoFX: no ECB rate for currency and date
    Parsed --> Clean: first delivery with a rate
    ParseFailed --> Quarantine
    Invalid --> Quarantine
    NoFX --> Quarantine
    Duplicate --> DuplicatesTable
    Clean --> Payments
    Quarantine --> [*]
    DuplicatesTable --> [*]
    Payments --> Scored: gold rules applied
    Scored --> [*]
```

## Repository layout
```
src/paytrace/
  paths.py          where raw data, reference data and the lake live
  spark.py          creates the Spark session
  generator.py      synthetic messages plus ground_truth.csv
  parsers.py        pure Python parsers for pacs.008 and MT103
  bronze.py         raw ingestion
  fx.py             ECB rates as a daily table
  silver.py         parse, validate, quarantine, deduplicate, convert
  gold.py           runs the SQL rules and builds analytics tables
  sql/*.sql         the rules and reports, written in SQL
  dq.py             data quality checks and answer-key evaluation
  run_pipeline.py   runs bronze -> silver -> gold -> checks
  export.py         CSV files and the HTML dashboard
scripts/            reference data download, explore queries
tests/              parser tests and SQL rule tests
dashboard/          template, generated page and CSV exports
docs/               Power BI guide and this learning guide
.github/workflows/  CI
```

## What each table holds
```mermaid
erDiagram
    BRONZE_MESSAGES {
        string raw_message
        string msg_format
        string source_file
        timestamp ingested_at
    }
    SILVER_PAYMENTS {
        string payment_id
        timestamp created_ts
        double amount
        string currency
        double amount_usd
        string debtor_account
        string debtor_country
        string creditor_name
        string creditor_country
        date payment_date
    }
    SILVER_QUARANTINE {
        string payment_id_hint
        string reason
        string raw_message
        string source_file
    }
    SILVER_DUPLICATES {
        string payment_id
        string source_file
        timestamp created_ts
    }
    GOLD_SCORED_PAYMENTS {
        string payment_id
        boolean structuring
        boolean velocity
        boolean sanctioned
        boolean high_risk
        int flag_count
    }
    BRONZE_MESSAGES ||--o{ SILVER_PAYMENTS : "parsed into"
    BRONZE_MESSAGES ||--o{ SILVER_QUARANTINE : "rejected into"
    BRONZE_MESSAGES ||--o{ SILVER_DUPLICATES : "repeat of"
    SILVER_PAYMENTS ||--|| GOLD_SCORED_PAYMENTS : "scored as"
```

Other gold tables: `flagged_payments` (scored payments with at least one flag), `daily_reconciliation`, `corridor_stats`, `daily_volume`, and `rule_evaluation.json`.

## Technology choices and why
| Choice | Why |
|---|---|
| **PySpark** | The standard engine for large data. It is what the data engineering role asks for, and the same code scales from a laptop to a cluster. |
| **Parquet files** | Columnar, compressed, typed. Fast to read only the columns you need. |
| **Plain Python parsers** | No Spark needed to test them. They run in milliseconds in unit tests. |
| **Rules in SQL files** | Analysts can read and review SQL. Window functions show real SQL skill. |
| **pytest** | Standard Python testing. Parser tests need no Spark, rule tests use a tiny local Spark session. |
| **GitHub Actions** | Runs the tests and a full small pipeline on every push, so the repo cannot silently break. |
| **Static HTML dashboard** | One file, no server, easy to open and screenshot. |

## Try it
- Run `python scripts/explore.py` and match each printed table to a box in the diagram above.
- Find where `exit code 1` is decided in `run_pipeline.py`.

## Check yourself
1. Name the three places a received message can end up, and the check that proves none is lost.
2. Why is the answer key (ground truth) drawn with a dotted line to rule evaluation only?
3. Which stage would you change first if a new message format appeared?
