"""Run bronze -> silver -> data quality checks.

    python -m paytrace.run_pipeline
"""
import json
import sys

from .bronze import build_bronze
from .dq import run_checks
from .silver import build_silver
from .spark import get_spark


def main():
    spark = get_spark()
    spark.sparkContext.setLogLevel("ERROR")
    print("bronze rows:", build_bronze(spark))
    print("silver:", build_silver(spark))
    report = run_checks(spark)
    print(json.dumps(report, indent=2, default=str))
    failed = [c for c in report["checks"] if not c["passed"]]
    if failed:
        print(f"{len(failed)} data quality check(s) FAILED")
        return 1
    print("all data quality checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
