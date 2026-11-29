# 0009. Public and generated data only

**Status:** Accepted

## Context
A public portfolio project must not contain or imitate any employer's or other private party's confidential data, log formats or code, and should not attach real people's names to fake records.

## Decision
- **No data, logs, formats or code from any employer or private system.** The message structure comes from public standards (ISO 20022 definitions, the public SWIFT MT103 layout).
- Payments are **generated**. Reference data is **public**: ECB rates, the OFAC sanctions list, FATF country lists.
- The README states which parts are real and which are synthetic.
- Exports **exclude party names**, because sanctioned beneficiaries are real names from a public list.

## Alternatives considered
| Option | Why not |
|---|---|
| Use anonymised work logs as a realism source | Still derived from confidential material; the risk outweighs the benefit |
| Publish exports with names for completeness | Unnecessary, and ties real names to fake payments |

## Consequences
- (+) Safe to publish and to discuss openly in an interview.
- (+) Honest about what is real.
- (-) Less realistic than production data, which the README states as a limitation.
