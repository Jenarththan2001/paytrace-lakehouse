# 0007. Pass timestamps through UDFs as text

**Status:** Accepted

## Context
The parsers return Python `datetime` objects without a timezone. When a Spark UDF returned them as timestamps, Spark interpreted them in the machine's local timezone (UTC+05:30) and converted to UTC, shifting every timestamp back 5.5 hours. Early-morning payments landed on the previous day, which would also have corrupted the day-based and time-window rules. It was visible as a partial "Oct 31" on the dashboard; no test or error caught it.

## Decision
The UDF returns `created_ts` as an ISO **text** string. Spark converts it with `to_timestamp` after the UDF, with the session timezone fixed to UTC (`spark.sql.session.timeZone = UTC` in `spark.py`).

## Alternatives considered
| Option | Why not |
|---|---|
| Set the machine or Python process timezone to UTC | Depends on the environment; breaks on another machine |
| Attach a UTC timezone to the Python datetimes | Works, but still crosses the JVM boundary with timezone conversion subtleties |
| Leave as is | Wrong data |

## Consequences
- (+) Timestamps are identical on any machine or timezone.
- (+) The dashboard and rules now agree with the message contents (the data covers exactly 14 days).
- (-) One extra conversion step, and a comment is needed so nobody "simplifies" it back.
- Messages carry no timezone information, so the pipeline treats all message times as UTC. A real system would carry or infer an offset.
