# 0008. Static HTML dashboard and CSV export for Power BI

**Status:** Accepted

## Context
Results need to be visible to a reviewer in seconds, with no server or install. The role the project targets also uses Power BI. The export must come from one source so the two cannot disagree.

## Decision
`export.py` reads the gold tables once and writes:
- **CSV files** for Power BI (documented in `docs/powerbi.md`),
- a **JSON** document, injected into a template to produce a **single self-contained HTML file** with no dependencies, light and dark themes, tooltips and a table view for every chart.

Chart choices follow established practice: a validated colour-blind-safe palette in fixed order, no dual axes, thin marks, a legend and table view so nothing relies on colour alone.

## Alternatives considered
| Option | Why not |
|---|---|
| A Power BI report only | A `.pbix` cannot be viewed in a repository or browser without the tool |
| A hosted dashboard (Streamlit, Dash) | Needs a running server |
| A charting library from a CDN | Adds a dependency and an offline failure mode |
| Screenshots only | Not interactive, not reproducible |

## Consequences
- (+) Double-click to view; the page and the CSVs always show the same numbers.
- (+) Accessible: tooltips, table views, status marks with icon and text.
- (-) The page is a snapshot of one run; it has no live data.
- (-) Hand-written SVG charts need care when changed.
- The Power BI report itself is built from the guide and is not committed as a `.pbix`.
