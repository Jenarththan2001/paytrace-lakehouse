"""Export the gold tables for the dashboards.

Writes, under dashboard/:
  data/*.csv           flat files for Power BI (or any BI tool)
  data/dashboard.json  the same numbers in one JSON document
  index.html           self-contained HTML dashboard (template.html + the JSON)

    python -m paytrace.export
"""
import json

from pyspark.sql import functions as F

from .paths import GOLD, LAKE, ROOT, SILVER
from .spark import get_spark

OUT = ROOT / "dashboard"
DATA = OUT / "data"


def to_pandas(df):
    """Spark DataFrame -> pandas without toPandas (PySpark 3.5 needs distutils, gone in Python 3.12)."""
    import pandas as pd
    return pd.DataFrame([r.asDict() for r in df.collect()], columns=df.columns)


def _pdf(spark, name):
    return to_pandas(spark.read.parquet(str(GOLD / name)))


def main():
    spark = get_spark("paytrace-export")
    spark.sparkContext.setLogLevel("ERROR")
    DATA.mkdir(parents=True, exist_ok=True)

    scored = spark.read.parquet(str(GOLD / "scored_payments"))
    flagged = _pdf(spark, "flagged_payments").sort_values(["created_ts", "payment_id"])
    # Party names are left out: sanctioned beneficiaries are real names from the public OFAC list.
    flagged = flagged.drop(columns=["debtor_name", "creditor_name"])
    daily = _pdf(spark, "daily_volume").sort_values("payment_date")
    recon = _pdf(spark, "daily_reconciliation")
    corridors = _pdf(spark, "corridor_stats").sort_values("risk_rank")
    by_day = to_pandas(
        scored.groupBy("payment_date")
        .agg(F.count("*").alias("payments"),
             *[F.sum(F.col(r).cast("int")).alias(r) for r in ("structuring", "velocity", "sanctioned", "high_risk")])
        .orderBy("payment_date")
    )
    quarantine = to_pandas(spark.read.parquet(str(SILVER / "quarantine")).groupBy("reason").count())
    quarantine.columns = ["reason", "messages"]
    evaluation = json.loads((GOLD / "rule_evaluation.json").read_text())
    eval_rows = [{"rule": k, **v} for k, v in evaluation.items()]
    dq = json.loads((LAKE / "dq_report.json").read_text())

    import pandas as pd
    files = {
        "flagged_payments": flagged, "daily_volume": daily, "daily_reconciliation": recon,
        "corridor_stats": corridors, "flags_by_day": by_day, "quarantine_reasons": quarantine,
        "rule_evaluation": pd.DataFrame(eval_rows),
    }
    for name, df in files.items():
        df.to_csv(DATA / f"{name}.csv", index=False)

    n = int(by_day["payments"].sum())
    total_usd = float(daily["total_usd"].sum())
    n_flagged = int(len(flagged))
    rows = dq["rows"]
    data = {
        "period": [str(by_day["payment_date"].min()), str(by_day["payment_date"].max())],
        "kpis": {
            "payments": n, "total_usd": round(total_usd, 2), "flagged": n_flagged,
            "flagged_rate": n_flagged / n, "quarantined": rows["quarantine"],
            "quarantine_rate": rows["quarantine"] / rows["bronze"], "duplicates": rows["duplicates"],
            "received": rows["bronze"],
        },
        "daily": [{"date": str(r.payment_date), "payments": int(r.payments), "total_usd": float(r.total_usd),
                   "avg7": float(r.total_usd_7d_avg), "flagged": int(r.flagged)} for r in daily.itertuples()],
        "flags_by_day": [{"date": str(r.payment_date), "structuring": int(r.structuring), "velocity": int(r.velocity),
                          "sanctioned": int(r.sanctioned), "high_risk": int(r.high_risk)} for r in by_day.itertuples()],
        "corridors": [{"from": r.debtor_country, "to": r.creditor_country, "payments": int(r.payments),
                       "flagged": int(r.flagged), "rate": float(r.flag_rate), "total_usd": float(r.total_usd)}
                      for r in corridors.head(10).itertuples()],
        "rules": eval_rows,
        "reconciliation": {"days": int(len(recon)), "balanced": int(recon["balanced"].sum())},
        "quarantine": [{"reason": r.reason, "messages": int(r.messages)} for r in quarantine.itertuples()],
        "checks": [{"name": c["check"], "passed": c["passed"], "detail": c["detail"]} for c in dq["checks"]],
        "dq_evaluation": dq["evaluation_vs_ground_truth"],
    }
    (DATA / "dashboard.json").write_text(json.dumps(data, indent=2))
    html = (OUT / "template.html").read_text(encoding="utf-8").replace(
        "/*__DATA__*/null", json.dumps(data).replace("</", "<\\/"))
    (OUT / "index.html").write_text(html, encoding="utf-8")
    print("exported", {k: len(v) for k, v in files.items()})


if __name__ == "__main__":
    main()
