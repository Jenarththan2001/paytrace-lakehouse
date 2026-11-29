"""Unit tests for the SQL rules, run on tiny hand-made data with local Spark."""
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from paytrace.gold import PARAMS, render  # noqa: E402
from paytrace.spark import get_spark  # noqa: E402

T0 = datetime(2026, 11, 3, 10, 0, 0)


@pytest.fixture(scope="module")
def spark():
    s = get_spark("paytrace-tests")
    s.sparkContext.setLogLevel("ERROR")
    yield s
    s.stop()


def _payments(spark, rows):
    cols = "payment_id string, debtor_account string, created_ts timestamp, amount_usd double, " \
           "creditor_name_norm string, debtor_name_norm string, creditor_country string, debtor_country string"
    spark.createDataFrame(rows, cols).createOrReplaceTempView("payments")


def _flagged(spark, rule, **params):
    return {r["payment_id"] for r in spark.sql(render(rule, **params)).collect()}


def row(pid, acct, ts, amt, cname="ACME", dname="BETA", cc="DE", dc="US"):
    return (pid, acct, ts, amt, cname, dname, cc, dc)


def test_structuring_flags_three_near_threshold_payments(spark):
    _payments(spark, [
        row("a1", "S1", T0, 9500.0), row("a2", "S1", T0 + timedelta(hours=2), 9800.0),
        row("a3", "S1", T0 + timedelta(hours=5), 9100.0),
        row("b1", "S2", T0, 9500.0), row("b2", "S2", T0 + timedelta(hours=1), 9600.0),  # only two
        row("c1", "S3", T0, 500.0),
    ])
    assert _flagged(spark, "rule_structuring", **PARAMS["structuring"]) == {"a1", "a2", "a3"}


def test_structuring_ignores_payments_far_apart(spark):
    _payments(spark, [row(f"p{i}", "S1", T0 + timedelta(days=3 * i), 9500.0) for i in range(3)])
    assert _flagged(spark, "rule_structuring", **PARAMS["structuring"]) == set()


def test_velocity_flags_a_burst_but_not_slow_payments(spark):
    burst = [row(f"v{i}", "S1", T0 + timedelta(seconds=40 * i), 100.0) for i in range(7)]
    slow = [row(f"s{i}", "S2", T0 + timedelta(hours=i), 100.0) for i in range(7)]
    _payments(spark, burst + slow)
    assert _flagged(spark, "rule_velocity", **PARAMS["velocity"]) == {f"v{i}" for i in range(7)}


def test_velocity_splits_sessions_on_a_long_gap(spark):
    a = [row(f"a{i}", "S1", T0 + timedelta(seconds=30 * i), 10.0) for i in range(4)]
    b = [row(f"b{i}", "S1", T0 + timedelta(hours=3, seconds=30 * i), 10.0) for i in range(4)]
    _payments(spark, a + b)  # two bursts of 4, each below the minimum of 6
    assert _flagged(spark, "rule_velocity", **PARAMS["velocity"]) == set()


def test_sanctions_matches_on_normalised_name(spark):
    _payments(spark, [row("x1", "S1", T0, 10.0, cname="BANCO NACIONAL DE CUBA"),
                      row("x2", "S1", T0, 10.0, cname="ALDER TRADING 317")])
    spark.createDataFrame([("BANCO NACIONAL DE CUBA",)], "name_norm string").createOrReplaceTempView("sanctions")
    assert _flagged(spark, "rule_sanctions") == {"x1"}


def test_high_risk_matches_either_side(spark):
    _payments(spark, [row("h1", "S1", T0, 10.0, cc="IR"), row("h2", "S1", T0, 10.0, dc="KP"),
                      row("h3", "S1", T0, 10.0)])
    spark.createDataFrame([("IR", "call_for_action"), ("KP", "call_for_action")],
                          "iso2 string, list string").createOrReplaceTempView("fatf")
    assert _flagged(spark, "rule_high_risk") == {"h1", "h2"}
