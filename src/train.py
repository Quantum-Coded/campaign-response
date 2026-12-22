"""Champion (logistic regression) vs challenger (XGBoost) on two splits.

Splits:
  time   : first 80% of rows (file is in date order) train, last 20% test
  random : stratified 80/20, seed 42
Metrics: ROC-AUC, PR-AUC, test base rate, top-10% lift, decile lift table.
Outputs: reports/metrics.json, reports/lift_table.csv, reports/test_scores.csv, reports/*.png
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score, roc_curve
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "processed" / "bank_clean.csv"
REPORTS = ROOT / "reports"
SEED = 42

CATEGORICAL = ["job", "marital", "education", "default", "housing", "loan",
               "contact", "month", "poutcome"]
NUMERIC = ["age", "balance", "day", "campaign", "pdays", "previous", "previously_contacted"]


def preprocessor():
    return ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
        ("num", StandardScaler(), NUMERIC),
    ])


class PrepThenModel:
    """Preprocess then fit. Used for XGBoost instead of sklearn Pipeline because
    xgboost 2.0.3 + scikit-learn 1.6 break Pipeline.predict_proba (__sklearn_tags__)."""

    def __init__(self, prep, model):
        self.prep, self.model = prep, model

    def fit(self, X, y):
        self.model.fit(self.prep.fit_transform(X), y)
        return self

    def predict_proba(self, X):
        return self.model.predict_proba(self.prep.transform(X))


def make_models(y_train):
    pos = y_train.mean()
    return {
        "logistic_regression": Pipeline([
            ("prep", preprocessor()),
            ("clf", LogisticRegression(max_iter=2000, class_weight="balanced")),
        ]),
        "xgboost": PrepThenModel(preprocessor(), XGBClassifier(n_estimators=400, max_depth=4, learning_rate=0.05,
                                  subsample=0.8, colsample_bytree=0.8,
                                  scale_pos_weight=(1 - pos) / pos,
                                  eval_metric="logloss", random_state=SEED, n_jobs=4)),
    }


def score_deciles(y_true, score):
    """Rank-based deciles, decile 1 = highest scores."""
    df = pd.DataFrame({"y": np.asarray(y_true), "score": score})
    order = df["score"].rank(method="first", ascending=False)
    df["decile"] = np.ceil(order / len(df) * 10).astype(int)
    return df


def decile_table(y_true, score):
    df = score_deciles(y_true, score)
    base = df["y"].mean()
    t = df.groupby("decile").agg(leads=("y", "size"), responders=("y", "sum"),
                                 response_rate=("y", "mean")).reset_index()
    t["lift"] = t["response_rate"] / base
    t["cum_responders_pct"] = t["responders"].cumsum() / t["responders"].sum()
    return t, base


def splits(df):
    X, y = df[CATEGORICAL + NUMERIC], df["y"]
    cut = int(len(df) * 0.8)
    yield "time", X.iloc[:cut], X.iloc[cut:], y.iloc[:cut], y.iloc[cut:]
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, stratify=y, random_state=SEED)
    yield "random", Xtr, Xte, ytr, yte


def main():
    df = pd.read_csv(DATA).sort_values("row_idx").reset_index(drop=True)
    assert len(df) == 45211
    REPORTS.mkdir(exist_ok=True)
    metrics = {"n_rows": int(len(df)), "overall_response_rate": float(df["y"].mean()),
               "features": CATEGORICAL + NUMERIC, "dropped": ["duration"], "splits": {}}
    lift_rows, score_frames = [], []
    fig_roc, axes_roc = plt.subplots(1, 2, figsize=(11, 4.5))
    fig_lift, axes_lift = plt.subplots(1, 2, figsize=(11, 4.5))
    for i, (name, Xtr, Xte, ytr, yte) in enumerate(splits(df)):
        split_m = {"n_train": int(len(Xtr)), "n_test": int(len(Xte)),
                   "train_response_rate": float(ytr.mean()),
                   "test_base_response_rate": float(yte.mean()), "models": {}}
        for mname, model in make_models(ytr).items():
            model.fit(Xtr, ytr)
            s = model.predict_proba(Xte)[:, 1]
            t, base = decile_table(yte, s)
            sc = score_deciles(yte, s)
            sc.insert(0, "row_idx", df.loc[Xte.index, "row_idx"].to_numpy())
            sc.insert(0, "model", mname); sc.insert(0, "split", name)
            score_frames.append(sc)
            top10 = float(t.loc[t["decile"] == 1, "lift"].iloc[0])
            split_m["models"][mname] = {
                "roc_auc": float(roc_auc_score(yte, s)),
                "pr_auc": float(average_precision_score(yte, s)),
                "top10_response_rate": float(t.loc[t["decile"] == 1, "response_rate"].iloc[0]),
                "top10_lift": top10,
                "top10_share_of_responders": float(t.loc[t["decile"] == 1, "cum_responders_pct"].iloc[0]),
            }
            for _, r in t.iterrows():
                lift_rows.append({"split": name, "model": mname, **r.to_dict()})
            fpr, tpr, _ = roc_curve(yte, s)
            axes_roc[i].plot(fpr, tpr, label=f"{mname} (AUC {split_m['models'][mname]['roc_auc']:.3f})")
            axes_lift[i].plot(t["decile"], t["lift"], marker="o", label=mname)
            print(f"[{name}] {mname}: ROC-AUC={split_m['models'][mname]['roc_auc']:.4f} "
                  f"PR-AUC={split_m['models'][mname]['pr_auc']:.4f} top10 lift={top10:.3f}")
        lr, xg = split_m["models"]["logistic_regression"], split_m["models"]["xgboost"]
        split_m["winner_by_pr_auc"] = "xgboost" if xg["pr_auc"] > lr["pr_auc"] else "logistic_regression"
        split_m["winner_by_top10_lift"] = "xgboost" if xg["top10_lift"] > lr["top10_lift"] else "logistic_regression"
        metrics["splits"][name] = split_m
        print(f"[{name}] test base rate={split_m['test_base_response_rate']:.4f} "
              f"winner(PR-AUC)={split_m['winner_by_pr_auc']} winner(top10 lift)={split_m['winner_by_top10_lift']}")
        axes_roc[i].plot([0, 1], [0, 1], "k--", lw=0.8)
        axes_roc[i].set(title=f"ROC - {name} split", xlabel="False positive rate", ylabel="True positive rate")
        axes_roc[i].legend(loc="lower right")
        axes_lift[i].axhline(1, color="k", ls="--", lw=0.8)
        axes_lift[i].set(title=f"Lift by decile - {name} split", xlabel="Decile (1 = highest score)",
                         ylabel="Lift vs test base rate", xticks=range(1, 11))
        axes_lift[i].legend()
    fig_roc.tight_layout(); fig_roc.savefig(REPORTS / "roc_curves.png", dpi=120)
    fig_lift.tight_layout(); fig_lift.savefig(REPORTS / "lift_chart.png", dpi=120)
    pd.DataFrame(lift_rows).to_csv(REPORTS / "lift_table.csv", index=False)
    pd.concat(score_frames).to_csv(REPORTS / "test_scores.csv", index=False)
    (REPORTS / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print("Wrote reports/metrics.json, reports/lift_table.csv, reports/roc_curves.png, reports/lift_chart.png")


if __name__ == "__main__":
    main()
