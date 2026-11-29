# 10. Testing and CI

Code: [`tests/`](../../tests) and [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml).

## Why we do it
Two different questions:
- **Tests:** does each piece of code do what I think it does?
- **Data quality checks:** is this run's data consistent? ([09](09-data-quality-and-evaluation.md))

Tests protect the **code** (they run on small hand-made inputs). Data checks protect the **data** (they run on every real run). A good project needs both.

## What the tests cover
12 tests, in two files.

### `tests/test_parsers.py` (6 tests, pure Python, milliseconds)
| Test | What it proves |
|---|---|
| `test_pacs008_parses_all_fields` | Every field of an XML message is extracted correctly, including the escaped `&amp;` in a name |
| `test_pacs008_missing_creditor_account_is_rejected` | A missing mandatory element raises `ParseError` naming the field |
| `test_pacs008_invalid_xml_is_rejected` | Truncated XML is rejected |
| `test_mt103_parses_all_fields` | Header BICs, tags, comma decimal, date and time are decoded |
| `test_mt103_missing_tag_is_rejected` | A missing `:32A:` raises `ParseError` |
| `test_split_helpers` | Files are split into the right number of messages |

### `tests/test_rules_sql.py` (6 tests, tiny local Spark)
Each test builds a few payments by hand, runs the **real SQL file** and checks exactly which payments are flagged.

| Test | What it proves |
|---|---|
| Structuring flags three near-threshold payments | Three in 24 h flag, two do not, a small payment is ignored |
| Structuring ignores payments far apart | Three payments three days apart are not a cluster |
| Velocity flags a burst, not slow payments | 7 payments 40 s apart flag, 7 payments an hour apart do not |
| Velocity splits sessions on a long gap | Two bursts of 4 separated by 3 hours are not one burst of 8 |
| Sanctions matches on a normalised name | A listed name flags, an unrelated name does not |
| High-risk matches either side | Creditor or debtor in a listed country flags |

These tests are valuable because they pin down **edge cases** (the long-gap and far-apart cases) that a bug would break first.

```mermaid
flowchart TD
    subgraph FAST[Fast, no Spark]
        T1[Parser tests]
    end
    subgraph MED[Slower, small Spark session]
        T2[SQL rule tests]
    end
    subgraph SLOW[Slowest, whole pipeline]
        T3[End-to-end run in CI<br/>plus data quality checks]
    end
    T1 --> T2 --> T3
```
The pyramid idea: many fast tests at the bottom, fewer slow ones at the top.

## Running them
```bash
export PYTHONPATH=src
python -m pytest -q tests          # 12 passed in about 20 to 30 seconds (most of it Spark start-up)
python -m pytest tests/test_parsers.py -v    # just the parser tests, with names
```
The Spark session in the rule tests is created once per file (a `module`-scoped fixture), because starting Spark is the slow part.

## Continuous integration (CI)
**CI** means every push to GitHub automatically runs the tests on a clean machine. Benefits:
- A change that breaks something is caught immediately.
- "Works on my machine" stops being an excuse: the CI machine has nothing of yours.
- A green check on the repo tells visitors the project works.

### The workflow
Two jobs; the second runs only if the first passes.

```mermaid
sequenceDiagram
    actor Dev as You
    participant GH as GitHub
    participant R1 as Runner 1 (tests)
    participant R2 as Runner 2 (pipeline)

    Dev->>GH: git push
    GH->>R1: start job "Unit tests"
    R1->>R1: checkout, install Java 17 and Python 3.12
    R1->>R1: pip install requirements
    R1->>R1: pytest (12 tests)
    R1-->>GH: pass or fail
    alt tests passed
        GH->>R2: start job "End-to-end pipeline"
        R2->>R2: checkout, install Java and Python, pip install
        R2->>R2: download ECB and OFAC data
        R2->>R2: generate 4 days x 400 payments
        R2->>R2: run bronze, silver, gold and quality checks
        R2->>GH: upload dq_report.json as an artifact
        R2-->>GH: pass or fail
    end
    GH-->>Dev: green tick or red cross on the commit
```

### Job 1: unit tests
```yaml
- uses: actions/checkout@v4
- uses: actions/setup-java@v4        # Spark needs Java
  with: { distribution: temurin, java-version: "17" }
- uses: actions/setup-python@v5
  with: { python-version: "3.12", cache: pip }
- run: pip install -r requirements.txt
- run: python -m pytest -q tests
  env: { PYTHONPATH: src }
```

### Job 2: end-to-end on a small sample
Downloads the public ECB and OFAC files, generates 4 days of 400 payments, runs `run_pipeline` (which includes the data quality checks) and uploads `dq_report.json`. If any quality check fails, `run_pipeline` exits with 1 and the job fails.

Why a small sample? It proves the whole chain works on a clean machine in about two minutes, without processing the full dataset.

### Reproducibility ingredients
| Ingredient | Where |
|---|---|
| Pinned PySpark | `requirements.txt` |
| Fixed random seed | generator `--seed 7` |
| Explicit Python and Java versions | `ci.yml` |
| Paths set by environment variables | `PAYTRACE_RAW`, `PAYTRACE_LAKE` in `paths.py` |
| Same commands locally and in CI | README quick start equals the workflow steps |

One honest limit: the end-to-end job downloads from the ECB and the US Treasury. If either site blocked GitHub's servers, that job would fail for a reason unrelated to the code. Caching the reference files in the repo would remove that risk.

## Try it
- Break a parser on purpose (rename an element in `parse_pacs008`), run the tests and read the failure.
- Open the Actions tab on GitHub, click a run, and expand a step.
- Download the `dq-report` artifact from a run and compare it to your local `dq_report.json`.

## Check yourself
1. What is the difference between a unit test and a data quality check?
2. Why does the workflow install Java?
3. Why are the SQL tests worth writing even though the end-to-end run exists?
4. Why does job 2 wait for job 1?
