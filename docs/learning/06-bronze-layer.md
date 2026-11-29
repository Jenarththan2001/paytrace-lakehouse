# 06. Bronze layer

Code: [`src/paytrace/bronze.py`](../../src/paytrace/bronze.py).

## Why we do it
Bronze is the **safety net**. It stores every message exactly as received, with a note of where it came from. Everything later is derived from it, so if silver logic has a bug, you fix the code and rebuild without asking the source to send the data again.

Rules for bronze:
1. **No cleaning, no parsing, no dropping.** Even broken messages go in.
2. **Keep lineage.** Record the source file and the ingestion time.
3. **Be rebuildable and re-runnable** (idempotent).

## What it stores
One row per message in `bronze/messages`, partitioned by `msg_format`:

| Column | Meaning |
|---|---|
| `raw_message` | The message text, unchanged |
| `msg_format` | `pacs.008` or `MT103` |
| `source_file` | File name, for example `pacs008_2026-11-01.xml` |
| `ingested_at` | When this run read it |

Result of the default run: **31,601 rows** (22,222 XML, 9,379 MT103).

## How it works
```mermaid
sequenceDiagram
    participant BR as build_bronze
    participant SC as Spark context
    participant FS as data/raw files
    participant PQ as bronze/messages (Parquet)

    BR->>SC: wholeTextFiles("pacs008/*.xml")
    SC->>FS: read each file as (path, full text)
    BR->>SC: flatMap split_xml_messages
    BR->>SC: wholeTextFiles("mt103/*.txt")
    SC->>FS: read each file as (path, full text)
    BR->>SC: flatMap split_mt_messages
    BR->>BR: union both, build a DataFrame
    BR->>BR: file name from path, add ingested_at
    BR->>PQ: write overwrite, partitionBy msg_format
    BR-->>BR: read back and count rows
```

### Why `wholeTextFiles`?
It returns each file as one `(path, content)` pair. MT103 messages span many lines, so reading line by line would cut them into pieces. We read the whole file, then split it into messages ourselves with `split_mt_messages`. For XML the same function works because each message is on one line.

### Why split here if bronze does no parsing?
Splitting a file into messages is not interpretation. It only decides where one message ends and the next begins. A **message** is the unit of lineage, so one bronze row equals one received message.

## Idempotency
The write uses `mode("overwrite")`. Running bronze twice replaces the table with the same rows. One honest detail: `ingested_at` is the current time, so that column differs between runs even though the messages do not. The row **content** is stable; the timestamp records the latest ingestion.

## What bronze does not do
| Not here | Done in |
|---|---|
| Parse fields, convert types | Silver |
| Reject bad messages | Silver (quarantine) |
| Remove duplicates | Silver |
| Enrich with FX or lists | Silver and gold |

Seeing a malformed message in bronze is **correct**. The proof is in the reconciliation: bronze 31,601 = silver payments 31,192 + quarantined 197 + duplicates 212.

## Try it
- `python scripts/explore.py` prints raw message starts from bronze (table 1).
- In Python: `spark.read.parquet(".../bronze/messages").filter("msg_format = 'MT103'").show(3, False)` to read a full raw MT message.
- Run the pipeline twice and confirm the row count stays 31,601.

## Check yourself
1. Why does bronze keep broken messages?
2. Why read whole files instead of lines?
3. Which column breaks the "identical every run" property, and does it matter?
