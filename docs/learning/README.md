# PayTrace learning guide

This guide explains the project section by section: **why** each step exists, the **theory** behind it, **how this repo does it**, and what to try yourself. It is written for someone learning data engineering through this codebase.

## Reading order

| # | Section | You will learn |
|---|---|---|
| 01 | [Overview and architecture](01-overview-and-architecture.md) | The whole system on one page, how a run flows, what every table holds |
| 02 | [Lakehouse and Spark theory](02-lakehouse-and-spark-theory.md) | Medallion layers, ELT, idempotency, Parquet, how Spark executes |
| 03 | [Payments domain](03-payments-domain.md) | Cross-border payments, ISO 20022 vs SWIFT MT, AML ideas, the reference data |
| 04 | [Message formats and parsing](04-message-formats-and-parsing.md) | Anatomy of `pacs.008` and MT103, and how the parsers read them |
| 05 | [Generator and ground truth](05-generator-and-ground-truth.md) | Why we generate data, injected anomalies, the answer key |
| 06 | [Bronze layer](06-bronze-layer.md) | Raw ingestion, why nothing is cleaned here, idempotent writes |
| 07 | [Silver layer](07-silver-layer.md) | Parse, validate, quarantine, deduplicate, convert to USD |
| 08 | [Gold layer and SQL rules](08-gold-layer-and-sql-rules.md) | Window functions, the four rules, analytics tables |
| 09 | [Data quality and evaluation](09-data-quality-and-evaluation.md) | Reconciliation, quality checks, precision and recall |
| 10 | [Testing and CI](10-testing-and-ci.md) | What the tests prove, the GitHub Actions workflow |
| 11 | [Dashboards](11-dashboards.md) | Export step, HTML dashboard design, Power BI model |
| 12 | [Bugs found and lessons](12-bugs-found-and-lessons.md) | Every real bug in this project, its cause and the lesson |
| 13 | [Glossary and exercises](13-glossary-and-exercises.md) | Terms in plain words and hands-on tasks |

## How to use it
1. Skim 01 for the big picture.
2. Read 02 and 03 for background, then 04 to 09 in order while you read the matching code.
3. Do the **Try it** and **Check yourself** parts at the end of each section.
4. Run the project (see the main [README](../../README.md)) so the numbers in these pages are numbers you can reproduce.

## Numbers used in these pages
All numbers come from the default run: `python -m paytrace.generator --days 14 --per-day 2000 --seed 7`. The same seed always gives the same data, so your run should match exactly.

| Item | Value |
|---|---|
| Messages received (bronze) | 31,601 (22,222 `pacs.008` XML, 9,379 MT103) |
| Clean unique payments (silver) | 31,192 |
| Quarantined messages | 197 |
| Duplicates set aside | 212 |
| Flagged payments (gold) | 3,694 (11.8%) |
| Rule flags | structuring 1,297, velocity 2,136, sanctions 140, high-risk country 140 |

## Honest limits
The payment messages are synthetic and the rules were scored against anomalies injected by the same author. Every page says where that matters. Reference data (ECB, OFAC, FATF) is real and public.
