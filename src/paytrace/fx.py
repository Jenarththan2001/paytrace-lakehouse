"""ECB reference rates as a daily table (rate_date, currency, eur_rate).

The ECB publishes rates on working days only, quoted as units of currency per
1 EUR. Weekends and holidays take the last published rate (forward fill).
EUR itself is added with a rate of 1.
"""
from datetime import date

import pandas as pd

from .paths import REF

CALENDAR_END = date(2026, 12, 31)


def load_fx_pandas(end=CALENDAR_END):
    wide = pd.read_csv(REF / "eurofxref-hist.csv", na_values=["N/A"])
    wide = wide.loc[:, ~wide.columns.str.startswith("Unnamed")]
    wide["Date"] = pd.to_datetime(wide["Date"])
    long = wide.melt(id_vars="Date", var_name="currency", value_name="eur_rate").dropna()
    long = long[long["Date"] >= "2020-01-01"]

    days = pd.date_range(long["Date"].min(), pd.Timestamp(end), freq="D")
    frames = []
    for ccy, g in long.groupby("currency"):
        s = g.set_index("Date")["eur_rate"].reindex(days).ffill().dropna()
        frames.append(pd.DataFrame({"rate_date": s.index.date, "currency": ccy, "eur_rate": s.values}))
    eur = pd.DataFrame({"rate_date": days.date, "currency": "EUR", "eur_rate": 1.0})
    return pd.concat(frames + [eur], ignore_index=True)


def fx_rates(spark):
    pdf = load_fx_pandas()
    rows = [(r.rate_date, r.currency, float(r.eur_rate)) for r in pdf.itertuples()]
    return spark.createDataFrame(rows, "rate_date date, currency string, eur_rate double")
