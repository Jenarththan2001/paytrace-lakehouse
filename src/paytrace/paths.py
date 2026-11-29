"""Project paths. The lake (PAYTRACE_LAKE) and the raw message folder (PAYTRACE_RAW) can be moved,
which is useful when the code lives on a synced or slow drive (for example OneDrive)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = Path(os.environ.get("PAYTRACE_RAW", ROOT / "data" / "raw"))
REF = ROOT / "data" / "reference"
LAKE = Path(os.environ.get("PAYTRACE_LAKE", ROOT / "data" / "lake"))
BRONZE = LAKE / "bronze"
SILVER = LAKE / "silver"
GOLD = LAKE / "gold"
