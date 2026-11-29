"""Data quality checks on the bronze and silver layers.

Each check returns pass/fail with the numbers behind it. The report is printed
and written to <lake>/dq_report.json. The pipeline exits non-zero if a check
fails, so a scheduler or CI job notices.

The last section scores the pipeline against the generator's answer key
(ground_truth.csv): how many malformed and duplicate messages were caught.
"""
import json

from pyspark.sql import functions as F

from .paths import BRONZE, LAKE, RAW, SILVER


def run_checks(spark):
    bronze = spark.read.parquet(str(BRONZE / "messages"))
    pay = spark.read.parquet(str(SILVER / "payments"))
    quar = spark.read.parquet(str(SILVER / "quarantine"))
    dup = spark.read.parquet(str(SILVER / "duplicates"))

    n_b, n_p, n_q, n_d = bronze.count(), pay.count(), quar.count(), dup.count()
    checks = []

    def add(name, ok, detail):
        checks.append({"check": name, "passed": bool(ok), "detail": detail})

    add("row reconciliation: bronze = silver + quarantine + duplicates",
        n_b == n_p + n_q + n_d, f"{n_b} = {n_p} + {n_q} + {n_d}")
    add("payment_id is unique in silver",
        pay.select("payment_id").distinct().count() == n_p, f"{n_p} rows")
    key_nulls = pay.filter(" or ".join(f"{c} is null" for c in
                           ["payment_id", "created_ts", "amount", "currency", "debtor_account",
                            "creditor_account", "amount_usd"])).count()
    add("no nulls in key columns", key_nulls == 0, f"{key_nulls} rows with nulls")
    bad_amt = pay.filter("amount <= 0 or amount_usd <= 0").count()
    add("all amounts positive", bad_amt == 0, f"{bad_amt} rows")
    q_rate = n_q / n_b if n_b else 0
    add("quarantine rate below 5%", q_rate < 0.05, f"{q_rate:.2%}")
    stats = pay.agg(F.min("amount_usd").alias("min"), F.max("amount_usd").alias("max")).first()

    quarantine_reasons = {r["reason"]: r["count"] for r in quar.groupBy("reason").count().collect()}

    # Evaluation against the generator's answer key
    gt = spark.read.option("header", True).csv(str(RAW / "ground_truth.csv"))
    truth_malformed = gt.filter("anomaly_type = 'malformed'").select("payment_id")
    caught = (quar.filter(F.col("reason").isNotNull()).select(F.col("payment_id_hint").alias("payment_id")).distinct())
    tp = truth_malformed.join(caught, "payment_id").count()
    n_truth_m = truth_malformed.count()
    truth_dup = gt.filter("anomaly_type = 'duplicate'").select(
        F.regexp_replace("payment_id", "#dup$", "").alias("payment_id")).distinct()
    found_dup = dup.select("payment_id").distinct()
    tp_d = truth_dup.join(found_dup, "payment_id").count()
    evaluation = {
        "malformed": {"injected": n_truth_m, "quarantined": tp,
                      "recall": round(tp / n_truth_m, 4) if n_truth_m else None},
        "duplicates": {"injected": truth_dup.count(), "detected": tp_d,
                       "recall": round(tp_d / truth_dup.count(), 4) if truth_dup.count() else None},
    }

    report = {
        "rows": {"bronze": n_b, "silver_payments": n_p, "quarantine": n_q, "duplicates": n_d},
        "amount_usd_range": [stats["min"], stats["max"]],
        "quarantine_reasons": quarantine_reasons,
        "checks": checks,
        "evaluation_vs_ground_truth": evaluation,
    }
    LAKE.mkdir(parents=True, exist_ok=True)
    (LAKE / "dq_report.json").write_text(json.dumps(report, indent=2, default=str))
    return report
