"""Run the whole pipeline in order."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for step in ["download_data", "prep_spark", "train", "export_powerbi", "write_results_md"]:
    print(f"\n=== {step} ===", flush=True)
    subprocess.run([sys.executable, str(ROOT / "src" / f"{step}.py")], check=True, cwd=ROOT)
