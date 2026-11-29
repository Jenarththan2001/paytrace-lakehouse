"""Gold layer: rule flags, reconciliation and analytics tables.

The logic lives in SQL files under src/paytrace/sql. This module registers the
silver tables as views, fills in the thresholds, runs the SQL and writes:
  scored_payments        every payment with one flag per rule
  flagged_payments       only payments with at least one flag
  daily_reconciliation   received = clean + quarantined + duplicates, per day
  corridor_stats         country corridors ranked by flag rate
  daily_volume           daily totals with a 7-day moving average
  rule_evaluation        precision / recall per rule against the answer key
"""
import json
from pathlib import Path
from string import Template

from pyspark.sql import functions as F

from .paths import BRONZE, GOLD, RAW, REF, SILVER

SQL_DIR = Path(__file__).parent / "sql"

PARAMS = {
    "structuring": {"low": 9000, "threshold": 10000, "min_count": 3, "half_window": 86400},
    "velocity": {"max_gap": 600, "min_count": 6},
    "corridor": {"min_payments": 20},
}


def render(name, **params):
    return Template((SQL_DIR / f"{name}.sql").read_text()).substitute(**params)


def norm(col):
    """Upper case, punctuation removed, spaces collapsed."""
    return F.trim(F.regexp_replace(F.regexp_replace(F.upper(col), "[^A-Z0-9]+", " "), r"\s+", " "))


def register_views(spark):
    payments = (
        spark.read.parquet(str(SILVER / "payments"))
        .withColumn("creditor_name_norm", norm(F.col("creditor_name")))
        .withColumn("debtor_name_norm", norm(F.col("debtor_name")))
    )
    payments.createOrReplaceTempView("payments")
    spark.read.parquet(str(BRONZE / "messages")).createOrReplaceTempView("bronze")
    spark.read.parquet(str(SILVER / "quarantine")).createOrReplaceTempView("quarantine")
    spark.read.parquet(str(SILVER / "duplicates")).createOrReplaceTempView("duplicates")

    opts = {"encoding": "ISO-8859-1", "quote": '"', "escape": '"'}
    sdn = spark.read.options(**opts).csv(str(REF / "ofac_sdn.csv")).select(F.col("_c1").alias("name"))
    alt = spark.read.options(**opts).csv(str(REF / "ofac_alt.csv")).select(F.col("_c3").alias("name"))
    sanctions = (
        sdn.union(alt).withColumn("name_norm", norm(F.col("name")))
        .filter("name_norm != '' and name_norm != '0'").select("name_norm").distinct()
    )
    sanctions.createOrReplaceTempView("sanctions")
    spark.read.option("header", True).csv(str(REF / "fatf_jurisdictions.csv")).createOrReplaceTempView("fatf")


def run_rules(spark):
    for rule, params in (("structuring", PARAMS["structuring"]), ("velocity", PARAMS["velocity"]),
                         ("sanctions", {}), ("high_risk", {})):
        view = {"sanctions": "flags_sanctioned"}.get(rule, f"flags_{rule}")
        spark.sql(render(f"rule_{rule}", **params)).createOrReplaceTempView(view)
    scored = spark.sql(render("scored_payments")).cache()
    scored.createOrReplaceTempView("scored")
    return scored


def evaluate(spark, scored):
    """Precision and recall of each rule against the generator's answer key."""
    gt = spark.read.option("header", True).csv(str(RAW / "ground_truth.csv"))
    labelled = scored.join(gt, "payment_id", "left")
    out = {}
    for rule, label in (("structuring", "structuring"), ("velocity", "velocity"),
                        ("sanctioned", "sanctioned"), ("high_risk", "high_risk")):
        truth = F.coalesce(F.array_contains(F.split("anomaly_type", r"\|"), label), F.lit(False))
        r = labelled.select(F.col(rule).alias("pred"), truth.alias("truth")).agg(
            F.sum(((F.col("pred")) & F.col("truth")).cast("int")).alias("tp"),
            F.sum(((F.col("pred")) & ~F.col("truth")).cast("int")).alias("fp"),
            F.sum((~F.col("pred") & F.col("truth")).cast("int")).alias("fn"),
        ).first()
        tp, fp, fn = r["tp"] or 0, r["fp"] or 0, r["fn"] or 0
        p = tp / (tp + fp) if tp + fp else None
        rc = tp / (tp + fn) if tp + fn else None
        f1 = 2 * p * rc / (p + rc) if p and rc else None
        out[rule] = {"true_positives": tp, "false_positives": fp, "false_negatives": fn,
                     "precision": None if p is None else round(p, 4),
                     "recall": None if rc is None else round(rc, 4),
                     "f1": None if f1 is None else round(f1, 4)}
    return out


def build_gold(spark):
    register_views(spark)
    scored = run_rules(spark)

    outputs = {
        "scored_payments": scored,
        "flagged_payments": scored.filter("flag_count > 0"),
        "daily_reconciliation": spark.sql(render("daily_reconciliation")),
        "corridor_stats": spark.sql(render("corridor_stats", **PARAMS["corridor"])),
        "daily_volume": spark.sql(render("daily_volume")),
    }
    counts = {}
    for name, df in outputs.items():
        df.write.mode("overwrite").parquet(str(GOLD / name))
        counts[name] = spark.read.parquet(str(GOLD / name)).count()

    evaluation = evaluate(spark, scored)
    GOLD.mkdir(parents=True, exist_ok=True)
    (GOLD / "rule_evaluation.json").write_text(json.dumps(evaluation, indent=2))
    unbalanced = spark.read.parquet(str(GOLD / "daily_reconciliation")).filter("not balanced").count()
    return {"tables": counts, "unbalanced_days": unbalanced, "rule_evaluation": evaluation}
