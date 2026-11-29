# Power BI report guide

The gold tables are exported as flat CSV files in [`dashboard/data/`](../dashboard/data). This guide builds the same report as the HTML dashboard in Power BI Desktop (free, Windows). Allow 45 to 60 minutes.

Regenerate the files at any time with `python -m paytrace.export`.

## 1. Load the data
**Home > Get data > Text/CSV**, then load these files from `dashboard/data/`:

| File | Rows | Used for |
|---|---|---|
| `daily_volume.csv` | 14 | KPI tiles and the daily value line |
| `flags_by_day.csv` | 14 | Flags per day by rule |
| `corridor_stats.csv` | ~130 | Corridor risk ranking |
| `flagged_payments.csv` | ~3,700 | Drill-down table of flagged payments |
| `daily_reconciliation.csv` | 28 | Reconciliation status |
| `rule_evaluation.csv` | 4 | Precision and recall table |
| `quarantine_reasons.csv` | 1+ | Data quality table |

In Power Query set `payment_date` (in `daily_volume`, `flags_by_day`, `flagged_payments`) and `file_date` (in `daily_reconciliation`) to type **Date**.

## 2. Model
Create a date table (**Modeling > New table**):

```dax
Calendar = CALENDAR ( MIN ( daily_volume[payment_date] ), MAX ( daily_volume[payment_date] ) )
```

Relationships (many-to-one, single direction, from the fact table to `Calendar[Date]`):
- `daily_volume[payment_date]` to `Calendar[Date]`
- `flags_by_day[payment_date]` to `Calendar[Date]`
- `flagged_payments[payment_date]` to `Calendar[Date]`

`corridor_stats`, `rule_evaluation`, `daily_reconciliation` and `quarantine_reasons` stay unrelated.

## 3. Measures
```dax
Payments       = SUM ( daily_volume[payments] )
Value USD      = SUM ( daily_volume[total_usd] )
Flagged        = SUM ( daily_volume[flagged] )
Flag rate      = DIVIDE ( [Flagged], [Payments] )
Avg daily USD  = DIVIDE ( [Value USD], DISTINCTCOUNT ( Calendar[Date] ) )
7-day avg USD  = AVERAGE ( daily_volume[total_usd_7d_avg] )
Corridor rate  = DIVIDE ( SUM ( corridor_stats[flagged] ), SUM ( corridor_stats[payments] ) )
Balanced days  = COUNTROWS ( FILTER ( daily_reconciliation, daily_reconciliation[balanced] = TRUE() ) )
```

## 4. Page layout (match the HTML dashboard)
| Visual | Fields |
|---|---|
| Four **Card** visuals | `Payments`, `Value USD`, `Flagged` (show `Flag rate` as its subtitle), quarantined count (sum of `quarantine_reasons[messages]`) |
| **Line chart** | X: `Calendar[Date]`. Y: `Value USD` and `7-day avg USD` |
| **Stacked column chart** | X: `Calendar[Date]`. Y: `structuring`, `velocity`, `sanctioned`, `high_risk` from `flags_by_day` |
| **Clustered bar chart** | Y: `debtor_country` and `creditor_country` (a hierarchy). X: `Corridor rate`. Filter: Top N = 10 by `Corridor rate`, and `payments` >= 20 |
| **Table** | `rule_evaluation`: rule, precision, recall, f1, TP, FP, FN |
| **Table** | `flagged_payments`: payment_id, payment_date, debtor_country, creditor_country, amount_usd, and the four rule flags |
| **Slicer** | `Calendar[Date]` (between), placed in one row above the visuals |

Use the same four series colours in the same order (Format > Visual > Columns/Lines): blue `#257de0`, orange `#f47230`, aqua `#00b894`, yellow `#f2a600`.

## 5. Finish
- Rename the page "Overview" and add the caveat as a text box: the data is synthetic, and the rules were scored against labels injected by the same author.
- Save as `dashboard/paytrace.pbix`, and add a screenshot to `docs/powerbi.png`.
