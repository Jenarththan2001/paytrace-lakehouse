"""Look inside the lake after a pipeline run.

    PYTHONPATH=src python scripts/explore.py

Prints a few tables you can screenshot. Edit the queries and re-run to explore.
"""
from paytrace.paths import BRONZE, GOLD, SILVER
from paytrace.spark import get_spark

spark = get_spark("paytrace-explore")
spark.sparkContext.setLogLevel("ERROR")

spark.read.parquet(str(BRONZE / "messages")).createOrReplaceTempView("bronze")
spark.read.parquet(str(SILVER / "payments")).createOrReplaceTempView("payments")
spark.read.parquet(str(SILVER / "quarantine")).createOrReplaceTempView("quarantine")
spark.read.parquet(str(GOLD / "scored_payments")).createOrReplaceTempView("scored")
spark.read.parquet(str(GOLD / "daily_reconciliation")).createOrReplaceTempView("recon")


def show(title, sql, n=10, truncate=60):
    print(f"\n=== {title} ===")
    spark.sql(sql).show(n, truncate=truncate)


show("1. Bronze: raw messages exactly as received",
     "SELECT msg_format, source_file, substr(raw_message, 1, 70) AS message_start FROM bronze LIMIT 6")

show("2. Message formats in bronze",
     "SELECT msg_format, COUNT(*) AS messages FROM bronze GROUP BY msg_format")

show("3. Silver: one common schema from both formats",
     "SELECT payment_id, msg_format, created_ts, amount, currency, amount_usd, debtor_country, creditor_country "
     "FROM payments ORDER BY created_ts LIMIT 8")

show("4. Quarantine: rejected messages with the reason",
     "SELECT payment_id_hint, msg_format, reason FROM quarantine LIMIT 8")

show("5. Reconciliation: every message accounted for",
     "SELECT file_date, msg_format, received, clean_payments, quarantined, duplicates, balanced "
     "FROM recon ORDER BY file_date, msg_format", n=8)

show("6. Flagged by rule",
     "SELECT SUM(CAST(structuring AS INT)) AS structuring, SUM(CAST(velocity AS INT)) AS velocity, "
     "SUM(CAST(sanctioned AS INT)) AS sanctioned, SUM(CAST(high_risk AS INT)) AS high_risk, "
     "SUM(CASE WHEN flag_count > 0 THEN 1 ELSE 0 END) AS flagged_payments, COUNT(*) AS all_payments FROM scored")

show("7. A structuring case: one sender, several payments just under 10,000 USD",
     "SELECT debtor_account, created_ts, amount_usd FROM scored WHERE structuring "
     "AND debtor_account = (SELECT debtor_account FROM scored WHERE structuring LIMIT 1) ORDER BY created_ts")

show("8. A velocity burst: one sender, many payments within minutes",
     "SELECT debtor_account, created_ts, amount_usd FROM scored WHERE velocity "
     "AND debtor_account = (SELECT debtor_account FROM scored WHERE velocity LIMIT 1) ORDER BY created_ts", n=15)

show("9. Top 5 senders by value (a window function you can write yourself)",
     "SELECT debtor_account, ROUND(SUM(amount_usd), 2) AS total_usd, COUNT(*) AS payments, "
     "RANK() OVER (ORDER BY SUM(amount_usd) DESC) AS value_rank "
     "FROM payments GROUP BY debtor_account ORDER BY value_rank", n=5)
