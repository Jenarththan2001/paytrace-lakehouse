# 0003. Pure Python parsers called from a Spark UDF

**Status:** Accepted

## Context
Two message formats (XML and MT text) must become one record. MT103 is multi-line text with tags, which is awkward to express in Spark's built-in functions. Parsing logic needs fast, thorough unit tests.

## Decision
Implement the parsers in plain Python (`parsers.py`, standard library only). Spark applies them through a Python UDF in the silver layer. A failing message returns an error string instead of raising, so one bad row cannot stop the job.

## Alternatives considered
| Option | Why not |
|---|---|
| Spark built-in functions and regular expressions only | Hard to read and test for nested XML and tagged text |
| Spark XML data source | Handles XML only, an extra dependency, nothing for MT |
| Parse before Spark and load only clean data | Would lose the raw text and the reasons for rejection that bronze and quarantine keep |
| Pandas UDF | Faster, but adds Arrow set-up for little gain at this size |

## Consequences
- (+) Parsers are unit tested in milliseconds, without Spark.
- (+) The same code could be reused in another runtime.
- (-) A Python UDF moves every row between the JVM and a Python process, which is slower than built-in functions. Acceptable for 31,601 rows; at scale this would change (see [architecture](../architecture.md)).
