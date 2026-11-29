# 12. Bugs found and lessons

Every real problem hit while building this project, why it happened, how it was found and what it teaches. Reading this is the fastest way to learn what actually goes wrong in data pipelines.

## Summary
| # | Problem | Where | Found by | Root cause in one line |
|---|---|---|---|---|
| 1 | Spark could not write files on Windows | Environment | First write test | Hadoop needs `winutils` on Windows |
| 2 | PySpark failed on the newest Python | Environment | Install and `toPandas` | Library and Python versions must be compatible |
| 3 | Payments landed on the wrong day | Silver (code) | Looking at the dashboard | A timezone shift when a Python datetime left a UDF |
| 4 | High-risk rule had 73.6% recall | Generator (data) | Reading the evaluation | The generator changed a country but not the BIC |
| 5 | Same-country corridors looked 100% risky | Generator (data) | Looking at the chart | Only injected payments could have the same sender and receiver country |
| 6 | Real names in a public CSV | Export | Reviewing the export | Party names were exported unnecessarily |
| 7 | Anomaly rate unrealistically high | Generator (data) | Reviewing the sample | Velocity bursts are about 7% of payments (documented, not changed) |

## 1. Spark cannot write files on Windows
**Symptom:** reading worked, but writing Parquet failed with `Could not locate Hadoop executable ... winutils.exe`.

**Cause:** Spark uses Hadoop's file layer. On Windows, Hadoop expects a helper program (`winutils.exe`). A workaround using an empty Hadoop folder and a raw local filesystem setting still failed on write.

**Options weighed:** download unsigned third-party binaries (rejected for trust reasons), use Colab or Databricks, or run Linux. We installed **WSL (Ubuntu)** and ran Spark there, which is also closer to production.

**Lesson:** environment problems are real engineering work. Pick the fix that does not weaken trust or portability, and document it (the README quick start says to use WSL on Windows).

## 2. Python version compatibility
**Symptom:** Ubuntu's default Python was 3.14, newer than PySpark 3.5 supports. Also, on Python 3.12, `DataFrame.toPandas()` failed with `No module named 'distutils'`.

**Cause:** PySpark 3.5 imports `distutils`, which was removed in Python 3.12.

**Fix:** use Python 3.12 (installed with `uv`) and avoid `toPandas`: build pandas frames from collected rows in `export.py`.

**Lesson:** pin and document versions. "Latest" is not always compatible.

## 3. Payments on the wrong day (timezone shift)
**Symptom:** the dashboard showed a partial "Oct 31" even though the data starts on Nov 1.

**Cause:** the parser returned Python `datetime` objects without a timezone. Spark treated them as local time (UTC+05:30 on this machine) and converted to UTC, shifting every timestamp back 5.5 hours. Early-morning payments moved to the previous day, which also would have corrupted the structuring and velocity windows.

**Fix:** pass the time as an ISO **text** string out of the UDF and cast it in Spark with the session timezone fixed to UTC:
```python
r["created_ts"] = r["created_ts"].isoformat(sep=" ")
...
.withColumn("created_ts", F.to_timestamp("created_ts"))
```

**Lesson:** timezones are the classic silent data bug. Always make timezone handling explicit, and **look at your own output** (the bug was visible in a chart, not in any test or error).

## 4. High-risk recall of 73.6%
**Symptom:** the high-risk rule missed 37 of 140 injected cases, all MT103.

**Diagnosis:** a query showed every miss was MT103. MT103 has no country field, so country is taken from the BIC. The generator updated `bene_country` but not `bene_bic`, so the MT message still said the old country.

**Fix:** the generator now creates a matching BIC for the new country. Recall became 1.000.

**Lesson:** when a metric looks wrong, find out **which bucket** is wrong before changing anything. Here the pipeline was correct and the test data was inconsistent. Fixing the rule would have been the wrong move.

## 5. Same-country corridors at 100% flagged
**Symptom:** the corridor chart ranked SG to SG, IN to IN and similar as 100% risky.

**Cause:** normal payments always go to a different country. Injected structuring and velocity payments had their sender swapped in afterwards, so the receiver sometimes ended up in the sender's country. Only anomalies could be "same-country", so same-country corridors were purely anomalous.

**Fix:** a `reroute` step keeps the receiver in a different country. The chart now shows a flat 15 to 16%, and its description says so.

**Lesson:** a surprising pattern in the output may be an artefact of how you built the data. Do not present an artefact as an insight.

## 6. Real names in a public export
**Symptom:** the flagged-payments CSV contained beneficiary names, and sanctioned payments carry real names from the public OFAC list.

**Fix:** drop `debtor_name` and `creditor_name` from the exported CSV.

**Lesson:** privacy and reputation review applies to synthetic data derived from real lists. Export only what the consumer needs.

## 7. A known realism limit (not fixed)
About 7% of generated payments belong to velocity bursts, and about 12% of payments are flagged overall. Real anomaly rates are far lower. This is documented in the README and in [09](09-data-quality-and-evaluation.md) rather than hidden.

**Lesson:** you cannot fix every limitation, but you can state it. An honest limitation is better than an unexplained number.

## Subtleties that are not bugs
- **212 duplicates found, 213 injected.** One duplicated message was a copy of a malformed one. Both fail parsing, so the pair is quarantined (this also explains 197 quarantined vs 196 injected malformed).
- **MT103 timestamps have no seconds**, because the message only carries `HHMM`.
- **Structuring "false positives"** are ordinary near-threshold payments from a sender who also structured. Arguably correct flags, counted as false because of how labels were assigned.

## Patterns to remember
1. **Look at the output, not only at the exit code.** Bugs 3, 4 and 5 were found by reading results.
2. **Localise before you fix.** Break a wrong number down by format, day or rule.
3. **Test data is code.** The generator had two real bugs.
4. **Make assumptions explicit** (timezone, versions, thresholds, caveats).
5. **Keep an answer key.** It turned "this looks right" into "this is measured" and exposed bug 4.
