# Databricks notebook source
# MAGIC %md
# MAGIC # Campaign response: Spark prep + champion/challenger (Databricks version)
# MAGIC Same logic as `src/prep_spark.py` and `src/train.py`.
# MAGIC **Status:** written for Databricks but only the local scripts have been run so far.
# MAGIC Upload `bank-full.csv` to a Volume or DBFS and set `RAW_PATH` below.

# COMMAND ----------

# MAGIC %pip install xgboost==2.0.3

# COMMAND ----------

RAW_PATH = "/Volumes/main/default/raw/bank-full.csv"  # change to your upload location
from pyspark.sql import functions as F
from pyspark.sql.types import IntegerType

df = (spark.read.option("header", True).option("sep", ";").option("quote", '"').csv(RAW_PATH))
df = df.coalesce(1).withColumn("row_idx", F.monotonically_increasing_id())
for c in ["age", "balance", "day", "duration", "campaign", "pdays", "previous"]:
    df = df.withColumn(c, F.col(c).cast(IntegerType()))
df = (df.withColumn("y", F.when(F.col("y") == "yes", 1).otherwise(0))
        .drop("duration")  # leakage: known only after the call
        .withColumn("age_band", F.when(F.col("age") < 25, "18-24").when(F.col("age") < 35, "25-34")
                    .when(F.col("age") < 45, "35-44").when(F.col("age") < 55, "45-54")
                    .when(F.col("age") < 65, "55-64").otherwise("65+"))
        .withColumn("previously_contacted", (F.col("pdays") != -1).cast(IntegerType()))
        .withColumn("campaign_bucket", F.when(F.col("campaign") >= 10, "10+").otherwise(F.col("campaign").cast("string"))))
assert df.count() == 45211
df.write.mode("overwrite").saveAsTable("bank_clean")  # Delta table on Databricks
display(df.groupBy("contact").agg(F.count("*").alias("leads"), F.avg("y").alias("response_rate")))

# COMMAND ----------

import numpy as np, pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, average_precision_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBClassifier

CAT = ["job", "marital", "education", "default", "housing", "loan", "contact", "month", "poutcome"]
NUM = ["age", "balance", "day", "campaign", "pdays", "previous", "previously_contacted"]
pdf = spark.table("bank_clean").orderBy("row_idx").toPandas()
X, y = pdf[CAT + NUM], pdf["y"]

def top10_lift(y_true, s):
    k = int(np.ceil(len(s) * 0.1)); idx = np.argsort(-s)[:k]
    return np.asarray(y_true)[idx].mean() / np.mean(y_true)

cut = int(len(pdf) * 0.8)
splits = {"time": (X.iloc[:cut], X.iloc[cut:], y.iloc[:cut], y.iloc[cut:]),
          "random": train_test_split(X, y, test_size=0.2, stratify=y, random_state=42)}
rows = []
for name, (Xtr, Xte, ytr, yte) in splits.items():
    prep = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), CAT), ("num", StandardScaler(), NUM)])
    A, B = prep.fit_transform(Xtr), prep.transform(Xte)
    pos = ytr.mean()
    for mname, m in {"logistic_regression": LogisticRegression(max_iter=2000, class_weight="balanced"),
                     "xgboost": XGBClassifier(n_estimators=400, max_depth=4, learning_rate=0.05, subsample=0.8,
                                              colsample_bytree=0.8, scale_pos_weight=(1 - pos) / pos, random_state=42)}.items():
        s = m.fit(A, ytr).predict_proba(B)[:, 1]
        rows.append({"split": name, "model": mname, "roc_auc": roc_auc_score(yte, s),
                     "pr_auc": average_precision_score(yte, s), "top10_lift": top10_lift(yte, s)})
display(pd.DataFrame(rows))
