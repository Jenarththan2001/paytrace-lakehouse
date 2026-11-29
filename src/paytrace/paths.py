"""Project paths. The lake location can be moved with PAYTRACE_LAKE, which is
useful when the code lives on a synced or slow drive (for example OneDrive)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
REF = ROOT / "data" / "reference"
LAKE = Path(os.environ.get("PAYTRACE_LAKE", ROOT / "data" / "lake"))
BRONZE = LAKE / "bronze"
SILVER = LAKE / "silver"
GOLD = LAKE / "gold"
