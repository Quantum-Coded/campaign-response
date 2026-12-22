"""Export CSVs for a Power BI dashboard + matplotlib PREVIEW charts (not Power BI)."""
import json
import shutil
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "powerbi" / "data"
PREV = ROOT / "powerbi" / "preview"
ORDER = {"campaign_bucket": [str(i) for i in range(1, 10)] + ["10+"],
         "age_band": ["18-24", "25-34", "35-44", "45-54", "55-64", "65+"]}


def rate_by(df, col):
    t = df.groupby(col).agg(leads=("y", "size"), responders=("y", "sum")).reset_index()
    t["response_rate"] = t["responders"] / t["leads"]
    if col in ORDER:
        t[col] = pd.Categorical(t[col].astype(str), ORDER[col], ordered=True)
        t = t.sort_values(col)
    else:
        t = t.sort_values("response_rate", ascending=False)
    return t


MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


def add_campaign_month(df):
    """The UCI file is documented as ordered by date, May 2008 to November 2010, but has no year.
    Infer the year from row order: it goes up by one each time the month number wraps around."""
    df = df.sort_values("row_idx").reset_index(drop=True)
    m = df["month"].map({k: i + 1 for i, k in enumerate(MONTHS)})
    year = 2008 + (m.diff() < 0).cumsum()
    df["campaign_month"] = pd.to_datetime(dict(year=year, month=m, day=1)).dt.strftime("%Y-%m-%d")
    return df


def export_model_outputs():
    """Per-lead test scores and the champion/challenger metrics table, for the Model Performance page."""
    shutil.copy(ROOT / "reports" / "test_scores.csv", OUT / "scored_leads.csv")
    m = json.loads((ROOT / "reports" / "metrics.json").read_text())
    rows = [{"split": split, "model": model, "test_base_rate": s["test_base_response_rate"],
             "roc_auc": v["roc_auc"], "pr_auc": v["pr_auc"], "top10_lift": v["top10_lift"],
             "top10_share_of_responders": v["top10_share_of_responders"]}
            for split, s in m["splits"].items() for model, v in s["models"].items()]
    pd.DataFrame(rows).to_csv(OUT / "model_metrics.csv", index=False)
    print("Wrote scored_leads.csv and model_metrics.csv")


def main():
    df = pd.read_csv(ROOT / "data" / "processed" / "bank_clean.csv", dtype={"campaign_bucket": str})
    OUT.mkdir(parents=True, exist_ok=True); PREV.mkdir(parents=True, exist_ok=True)
    df = add_campaign_month(df)
    df.to_csv(OUT / "leads_clean.csv", index=False)
    specs = {"contact": "response_by_contact_channel", "job": "response_by_job",
             "age_band": "response_by_age_band", "campaign_bucket": "response_by_calls_in_campaign"}
    for col, name in specs.items():
        t = rate_by(df, col)
        t.to_csv(OUT / f"{name}.csv", index=False)
        fig, ax = plt.subplots(figsize=(7, 4))
        ax.bar(t[col].astype(str), t["response_rate"] * 100, color="#4C72B0")
        ax.axhline(df["y"].mean() * 100, color="k", ls="--", lw=0.8, label="overall rate")
        ax.set(title=f"PREVIEW (matplotlib, not Power BI): response rate by {col}",
               ylabel="Response rate (%)", xlabel=col)
        ax.legend(); plt.xticks(rotation=45, ha="right"); fig.tight_layout()
        fig.savefig(PREV / f"{name}.png", dpi=110); plt.close(fig)
        print(f"Wrote {name}.csv ({len(t)} rows)")
    shutil.copy(ROOT / "reports" / "lift_table.csv", OUT / "decile_lift.csv")
    lt = pd.read_csv(OUT / "decile_lift.csv")
    fig, ax = plt.subplots(figsize=(7, 4))
    for (split, model), g in lt.groupby(["split", "model"]):
        ax.plot(g["decile"], g["lift"], marker="o", label=f"{model} / {split}")
    ax.axhline(1, color="k", ls="--", lw=0.8)
    ax.set(title="PREVIEW (matplotlib, not Power BI): lift by decile", xlabel="Decile (1 = top)",
           ylabel="Lift", xticks=range(1, 11))
    ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(PREV / "decile_lift.png", dpi=110)
    print("Wrote decile_lift.csv and previews")
    export_model_outputs()


if __name__ == "__main__":
    main()
