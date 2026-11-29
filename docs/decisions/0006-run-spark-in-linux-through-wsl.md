# 0006. Run Spark in Linux through WSL

**Status:** Accepted

## Context
Spark could read files on Windows but failed to write Parquet: Hadoop's file layer needs `winutils.exe` there. An empty Hadoop home plus a raw local filesystem setting did not fix writes.

## Decision
Run the pipeline in **Ubuntu on WSL** (Java 17, Python 3.12 via `uv`). Keep the code in the Windows working folder and write the lake to Linux's own disk through `PAYTRACE_LAKE`. Document this in the README quick start.

## Alternatives considered
| Option | Why not |
|---|---|
| Download `winutils.exe` and `hadoop.dll` from a third-party repository | Unsigned third-party binaries; a trust decision that should not be made casually |
| Google Colab or Databricks Community | Workable, but clumsy for daily development and not reproducible locally |
| Dual-boot Linux | Leaves the working environment and tooling |

## Consequences
- (+) Spark behaves as it does in production Linux environments; CI uses the same setup.
- (+) No untrusted binaries.
- (-) Windows contributors need WSL (about 20 to 30 minutes once).
- (-) Running on the synced Windows folder is slow, hence the separate lake location.
