# 11. Dashboards

Code: [`src/paytrace/export.py`](../../src/paytrace/export.py), [`dashboard/template.html`](../../dashboard/template.html), and the Power BI guide in [`../powerbi.md`](../powerbi.md).

## Why we do it
Gold tables are for machines. People read charts and tables. A dashboard answers the questions in one view and shows whether the numbers can be trusted (data quality and rule evaluation sit on the same page as the business figures).

## The export step
Gold lives as Parquet inside Spark's world. BI tools and browsers want simple files.

```mermaid
sequenceDiagram
    participant EX as export.py
    participant GD as gold tables (Parquet)
    participant CSV as dashboard/data/*.csv
    participant J as dashboard.json
    participant T as template.html
    participant H as index.html

    EX->>GD: read flagged payments, daily volume, reconciliation, corridors
    EX->>GD: aggregate flags per day by rule
    EX->>GD: read quarantine reasons, rule evaluation, dq report
    EX->>CSV: write one CSV per table (for Power BI)
    EX->>J: write every number the dashboard needs
    EX->>T: read the template
    EX->>H: replace the data placeholder with the JSON, write index.html
```

Details:
- **One data source, two outputs.** The same numbers feed the HTML page and the Power BI files, so they cannot disagree.
- **Self-contained page.** The JSON is injected into the HTML (`/*__DATA__*/null` is replaced). No server, no external libraries, so you can double-click it.
- **Party names are dropped** from the exported flagged-payments CSV. Sanctioned beneficiaries are real names from a public list, and a public repo does not need them attached to fake payments.
- **No `toPandas`.** PySpark 3.5's `toPandas` needs `distutils`, which Python 3.12 removed. `export.py` builds the DataFrames from collected rows instead.

## What the dashboard shows
| Panel | Question it answers | Chart type and why |
|---|---|---|
| Four key figures | How much, how many flagged, how many rejected? | Large numbers, no chart needed |
| Daily payment value | Is volume stable over time? | Line: change over time |
| Flags per day by rule | Which rules fire and how often? | Stacked columns: parts of a total over days |
| Riskiest corridors | Where is risk concentrated? | Horizontal bars: ranking with labels |
| Detection rules vs answer key | Do the rules work (on synthetic data)? | Table: exact values matter |
| Data quality | Can I trust the numbers? | Table with pass or fail marks |

## Design principles applied
Chosen from established data visualisation practice, not decoration:
- **Match the chart to the data's job.** Line for time, bars for ranking, table for exact values.
- **One colour per category, in a fixed order.** The four rules always use the same blue, orange, aqua and yellow. The palette was checked with a validation script for colour-blind safety and contrast, in light and dark modes.
- **Light mode needs a second channel.** Some colours have low contrast on white, so every chart has a legend, a tooltip and a **table view** (`Table view` under each chart). Nothing depends on colour alone.
- **Status marks use icon plus word** ("✓ Passed"), never colour alone.
- **Thin marks and quiet gridlines.** Bars are capped at 24 px with rounded tops, lines are 2 px, gaps separate stacked segments. The data is the loudest thing on the page.
- **Hover shows the exact values.** Crosshair tooltip on the line chart, per-column tooltip on the stack, per-bar tooltip on corridors.
- **Honest labelling.** The corridor chart explains why the bars are nearly equal. The rules panel states that the data is synthetic.
- **Themeable and built to adapt.** Light and dark themes, a single-column layout rule for narrow screens (checked on desktop widths only), `?theme=dark` or `?theme=light` in the address to force one.
- **Text is built with `textContent`**, never `innerHTML`, so a name or label cannot inject markup.

## Power BI
`docs/powerbi.md` walks through loading the CSVs and building the same report. The model:

```mermaid
erDiagram
    CALENDAR ||--o{ DAILY_VOLUME : "payment_date"
    CALENDAR ||--o{ FLAGS_BY_DAY : "payment_date"
    CALENDAR ||--o{ FLAGGED_PAYMENTS : "payment_date"
    CORRIDOR_STATS
    RULE_EVALUATION
    DAILY_RECONCILIATION
    QUARANTINE_REASONS
```
- `Calendar` is a **dimension table** (a list of dates). Fact tables relate to it so one date slicer filters every visual.
- `corridor_stats`, `rule_evaluation`, `daily_reconciliation` and `quarantine_reasons` stand alone because they are not sliced by date.

The core DAX measures:
```dax
Payments  = SUM ( daily_volume[payments] )
Value USD = SUM ( daily_volume[total_usd] )
Flagged   = SUM ( daily_volume[flagged] )
Flag rate = DIVIDE ( [Flagged], [Payments] )
```
`DIVIDE` returns blank instead of an error when the denominator is zero.

**Star schema** idea: small dimension tables (calendar, countries) around fact tables (payments, flags). It is the standard shape for BI models because filters flow cleanly from dimensions to facts.

## Try it
- Open `dashboard/index.html`, hover every chart, open every "Table view".
- Add `?theme=dark` to the page address.
- Load `dashboard/data/daily_volume.csv` into any spreadsheet and recreate the 7-day average yourself.
- Build the Power BI report from the guide.

## Check yourself
1. Why does the dashboard include the data quality table next to the business charts?
2. Why does every chart have a table view?
3. Why are party names left out of the exported CSV?
4. What is the benefit of a calendar dimension in Power BI?
