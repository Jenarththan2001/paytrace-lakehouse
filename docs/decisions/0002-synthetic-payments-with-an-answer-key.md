# 0002. Synthetic payments with an answer key

**Status:** Accepted

## Context
Real payment data is confidential. Public fraud datasets exist but are widely used and carry their own quirks (one commonly used set has a known shortcut in its fraud labels). The project needs data in two message formats and a way to **measure** whether detection rules work.

## Decision
Generate the payment messages with a seeded generator, in the public `pacs.008` and MT103 structures, and inject known anomalies (structuring, velocity, sanctioned beneficiary, high-risk country, malformed messages, duplicates). Write an **answer key** (`ground_truth.csv`) that only evaluation code reads.

## Alternatives considered
| Option | Why not |
|---|---|
| A public Kaggle fraud dataset | Overused, not in message formats, no control over anomalies |
| Real or employer-derived logs | Confidential, not allowed (see [0009](0009-public-and-generated-data-only.md)) |
| Generated data with no labels | Rules could not be measured |

## Consequences
- (+) Safe, reproducible, controllable, and rules get precision and recall.
- (+) Both message formats, with realistic quirks (comma decimals, minute-resolution times).
- (-) The same author wrote the anomalies and the rules, so near-perfect recall proves the rules work as designed, not that they work on real fraud. The README and dashboard say so.
- (-) The generator can contain bugs of its own. Two were found (BIC and country mismatch, same-country corridors) and fixed; see the [bug log](../learning/12-bugs-found-and-lessons.md).
- (-) The anomaly rate is much higher than real life.
