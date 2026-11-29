"""Silver layer: parsed, validated, de-duplicated payments in USD.

Flow:  bronze -> parse -> validate -> drop duplicates -> convert to USD
Outputs (all under the silver folder):
  payments     clean, unique payments with amount_usd
  quarantine   every message rejected, with the reason and the raw text
  duplicates   repeat deliveries of an already seen payment_id
Nothing is silently dropped: bronze rows = payments + quarantine + duplicates.
"""
from pyspark.sql import Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

from .fx import fx_rates
from .parsers import FIELDS, ParseError, parse_message
from .paths import BRONZE, SILVER

PARSED_SCHEMA = T.StructType(
    [
        T.StructField("payment_id", T.StringType()),
        T.StructField("msg_format", T.StringType()),
        T.StructField("created_ts", T.StringType()),
        T.StructField("amount", T.DoubleType()),
    ]
    + [T.StructField(f, T.StringType()) for f in FIELDS[4:]]
    + [T.StructField("error", T.StringType())]
)

BIC_RE = r"^[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?$"


def _parse(raw, fmt):
    try:
        r = parse_message(raw, fmt)
        # Passed as text and cast in Spark: a naive datetime returned from a UDF
        # would be shifted by the machine's local timezone.
        r["created_ts"] = r["created_ts"].isoformat(sep=" ")
        return tuple(r[f] for f in FIELDS) + (None,)
    except ParseError as e:
        return tuple([None] * len(FIELDS)) + (str(e),)
    except Exception as e:  # never let one bad message fail the whole job
        return tuple([None] * len(FIELDS)) + (f"unexpected: {type(e).__name__}",)


def _id_hint(col):
    """Best-effort payment id from a message that failed parsing (for reporting)."""
    xml = F.regexp_extract(col, r'MsgId="([^"]+)"', 1)
    mt = F.regexp_extract(col, r":20:(\S+)", 1)
    return F.when(F.length(xml) > 0, xml).when(F.length(mt) > 0, mt)


def build_silver(spark):
    bronze = spark.read.parquet(str(BRONZE / "messages"))
    parse = F.udf(_parse, PARSED_SCHEMA)
    parsed = bronze.withColumn("p", parse("raw_message", "msg_format"))

    q_cols = ["source_file", "msg_format", "payment_id_hint", "reason", "raw_message"]

    # 1) parse failures
    parse_failed = parsed.filter(F.col("p.error").isNotNull()).select(
        "source_file", "msg_format", _id_hint(F.col("raw_message")).alias("payment_id_hint"),
        F.col("p.error").alias("reason"), "raw_message")

    ok = (parsed.filter(F.col("p.error").isNull()).select("p.*", "source_file", "raw_message").drop("error")
          .withColumn("created_ts", F.to_timestamp("created_ts")))

    # 2) validation rules
    reason = (
        F.when(F.col("amount") <= 0, "non-positive amount")
        .when(~F.col("debtor_bic").rlike(BIC_RE), "invalid debtor BIC")
        .when(~F.col("creditor_bic").rlike(BIC_RE), "invalid creditor BIC")
        .when(~F.col("currency").rlike(r"^[A-Z]{3}$"), "invalid currency code")
    )
    checked = ok.withColumn("reason", reason)
    invalid = checked.filter(F.col("reason").isNotNull()).select(
        "source_file", "msg_format", F.col("payment_id").alias("payment_id_hint"), "reason", "raw_message")
    valid = checked.filter(F.col("reason").isNull()).drop("reason")

    # 3) duplicates: keep the first delivery of each payment_id
    w = Window.partitionBy("payment_id").orderBy("created_ts", "source_file")
    ranked = valid.withColumn("rn", F.row_number().over(w))
    duplicates = ranked.filter("rn > 1").select(
        "payment_id", "msg_format", "source_file", "created_ts", "amount", "currency")
    unique = ranked.filter("rn = 1").drop("rn")

    # 4) convert to USD with the ECB rate of the payment date
    rates = fx_rates(spark)
    usd = rates.filter("currency = 'USD'").select("rate_date", F.col("eur_rate").alias("usd_per_eur"))
    joined = (
        unique.withColumn("rate_date", F.to_date("created_ts"))
        .join(rates, ["rate_date", "currency"], "left")
        .join(usd, "rate_date", "left")
        .withColumn("amount_usd", F.round(F.col("amount") / F.col("eur_rate") * F.col("usd_per_eur"), 2))
    )
    no_fx = joined.filter(F.col("amount_usd").isNull()).select(
        "source_file", "msg_format", F.col("payment_id").alias("payment_id_hint"),
        F.lit("no FX rate for currency/date").alias("reason"), "raw_message")
    payments = (
        joined.filter(F.col("amount_usd").isNotNull())
        .withColumn("payment_date", F.col("rate_date"))
        .drop("rate_date", "eur_rate", "usd_per_eur", "raw_message")
    )

    quarantine = parse_failed.select(*q_cols).unionByName(invalid.select(*q_cols)).unionByName(no_fx.select(*q_cols))

    payments.write.mode("overwrite").partitionBy("payment_date").parquet(str(SILVER / "payments"))
    quarantine.write.mode("overwrite").parquet(str(SILVER / "quarantine"))
    duplicates.write.mode("overwrite").parquet(str(SILVER / "duplicates"))
    return {
        "payments": spark.read.parquet(str(SILVER / "payments")).count(),
        "quarantine": spark.read.parquet(str(SILVER / "quarantine")).count(),
        "duplicates": spark.read.parquet(str(SILVER / "duplicates")).count(),
    }
