"""Download the public reference data used by PayTrace.

Sources (all public, no login):
  - ECB euro foreign exchange reference rates (daily, since 1999)
  - US Treasury OFAC SDN sanctions list (SDN, ADD and ALT files)

FATF high-risk jurisdictions are a small hand-maintained table
(data/reference/fatf_jurisdictions.csv), because FATF publishes them as web pages.

Usage:
    python scripts/download_reference_data.py
"""
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "reference"

ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip"
OFAC_URLS = {
    "sdn.csv": "https://www.treasury.gov/ofac/downloads/sdn.csv",
    "add.csv": "https://www.treasury.gov/ofac/downloads/add.csv",
    "alt.csv": "https://www.treasury.gov/ofac/downloads/alt.csv",
}


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "paytrace-lakehouse/0.1"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)

    print("ECB reference rates ...")
    data = fetch(ECB_URL)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extract("eurofxref-hist.csv", OUT)
    print("  saved eurofxref-hist.csv")

    for name, url in OFAC_URLS.items():
        print(f"OFAC {name} ...")
        (OUT / f"ofac_{name}").write_bytes(fetch(url))
        print(f"  saved ofac_{name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
