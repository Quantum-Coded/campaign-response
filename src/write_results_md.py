"""Print a markdown results table from reports/metrics.json (pasted into README)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def table():
    m = json.loads((ROOT / "reports" / "metrics.json").read_text())
    lines = ["| Split | Model | ROC-AUC | PR-AUC | Test base rate | Top-10% response rate | Top-10% lift |",
             "|---|---|---|---|---|---|---|"]
    for split, s in m["splits"].items():
        for model, r in s["models"].items():
            lines.append(f"| {split} | {model} | {r['roc_auc']:.3f} | {r['pr_auc']:.3f} | "
                         f"{s['test_base_response_rate']:.1%} | {r['top10_response_rate']:.1%} | {r['top10_lift']:.2f}x |")
    return "\n".join(lines)


if __name__ == "__main__":
    out = table()
    (ROOT / "reports" / "results_table.md").write_text(out + "\n")
    print(out)
