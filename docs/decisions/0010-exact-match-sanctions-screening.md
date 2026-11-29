# 0010. Exact-match sanctions screening

**Status:** Accepted, with known limits

## Context
Payments should be checked against the OFAC SDN list. Names rarely match character for character ("S.A." versus "SA", casing, punctuation). Real screening systems use fuzzy matching and human review of near matches.

## Decision
Normalise both sides (upper case, replace anything outside A to Z and 0 to 9 with a space, collapse spaces, trim) and join on **equality**. Match against the main SDN names and the aliases from `alt.csv`, for both debtor and creditor.

## Alternatives considered
| Option | Why not (for now) |
|---|---|
| Fuzzy matching (edit distance, phonetic or token scores) | Needs threshold tuning, a review queue and labelled data to evaluate; out of scope for this version |
| Use the addresses file as well | Not needed for name screening |
| Skip sanctions | It is a core, widely understood payments control |

## Consequences
- (+) Simple, deterministic, fast to join, easy to test.
- (-) Misses near matches (for example a name with a missing token) and cannot rank match strength.
- (-) Perfect results on the synthetic data are expected, since injected names are exact list names. They say nothing about real-world performance.
- Future work: fuzzy scoring, then measure the precision and recall trade-off (listed in the learning exercises).
