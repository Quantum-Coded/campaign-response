"""Download UCI Bank Marketing (Moro, Rita and Cortez 2014) and extract bank-full.csv."""
import io
import urllib.request
import zipfile
from pathlib import Path

URL = "https://archive.ics.uci.edu/static/public/222/bank+marketing.zip"
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
EXPECTED_ROWS = 45211


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    out = RAW / "bank-full.csv"
    if not out.exists():
        print(f"Downloading {URL}")
        outer = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(URL, timeout=120).read()))
        inner = zipfile.ZipFile(io.BytesIO(outer.read("bank.zip")))
        out.write_bytes(inner.read("bank-full.csv"))
    n = sum(1 for _ in out.open(encoding="utf-8")) - 1  # minus header
    print(f"bank-full.csv data rows: {n}")
    assert n == EXPECTED_ROWS, f"expected {EXPECTED_ROWS} rows, got {n}"


if __name__ == "__main__":
    main()
