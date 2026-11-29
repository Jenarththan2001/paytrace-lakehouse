"""Bronze layer: raw messages exactly as received, one row per message.

No parsing and no cleaning here. Each row keeps the message text, its format,
the file it came from and when it was ingested. The write overwrites the whole
table, so re-running ingestion never creates duplicates (idempotent).
"""
from pyspark.sql import functions as F

from .parsers import split_mt_messages, split_xml_messages
from .paths import BRONZE, RAW


def build_bronze(spark):
    xml_files = spark.sparkContext.wholeTextFiles(f"{RAW}/pacs008/*.xml")
    mt_files = spark.sparkContext.wholeTextFiles(f"{RAW}/mt103/*.txt")

    xml_rows = xml_files.flatMap(lambda kv: [(kv[0], "pacs.008", m) for m in split_xml_messages(kv[1])])
    mt_rows = mt_files.flatMap(lambda kv: [(kv[0], "MT103", m) for m in split_mt_messages(kv[1])])

    df = (
        spark.createDataFrame(xml_rows.union(mt_rows), ["source_file", "msg_format", "raw_message"])
        .withColumn("source_file", F.regexp_extract("source_file", r"([^/]+)$", 1))
        .withColumn("ingested_at", F.current_timestamp())
    )
    df.write.mode("overwrite").partitionBy("msg_format").parquet(str(BRONZE / "messages"))
    return spark.read.parquet(str(BRONZE / "messages")).count()
