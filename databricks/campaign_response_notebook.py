# Databricks notebook source
# MAGIC %md
# MAGIC # Campaign response: Spark prep + Spark ML champion/challenger (Databricks version)
# MAGIC Same cleaning as `src/prep_spark.py`. Models are `pyspark.ml` (LogisticRegression, GBTClassifier),
# MAGIC so the numbers can differ from the local sklearn / xgboost run in `src/train.py`.
# MAGIC Reads `workspace.campaign.bank_full`, writes `workspace.campaign.leads_clean` and
# MAGIC `workspace.campaign.model_metrics` (Delta). Runs on Databricks Free Edition serverless.

# COMMAND ----------

import json
from datetime import datetime, timezone

from pyspark.sql import functions as F
from pyspark.sql.types import IntegerType

SRC = "workspace.campaign.bank_full"
CLEAN = "workspace.campaign.leads_clean"
METRICS = "workspace.campaign.model_metrics"
EXPECTED_ROWS = 45211

df = spark.table(SRC).drop("_rescued_data")
# Keep original file order (date order, May 2008 to Nov 2010). Single partition keeps ids consecutive.
df = df.coalesce(1).withColumn("row_idx", F.monotonically_increasing_id())
for c in ["age", "balance", "day", "campaign", "pdays", "previous"]:
    df = df.withColumn(c, F.col(c).cast(IntegerType()))
df = (df.withColumn("y", F.when(F.col("y") == "yes", 1).otherwise(0))
        .drop("duration")  # leakage: known only after the call
        .withColumn("age_band", F.when(F.col("age") < 25, "18-24").when(F.col("age") < 35, "25-34")
                    .when(F.col("age") < 45, "35-44").when(F.col("age") < 55, "45-54")
                    .when(F.col("age") < 65, "55-64").otherwise("65+"))
        .withColumn("previously_contacted", (F.col("pdays") != -1).cast(IntegerType()))
        .withColumn("campaign_bucket", F.when(F.col("campaign") >= 10, "10+").otherwise(F.col("campaign").cast("string"))))
df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(CLEAN)

clean = spark.table(CLEAN)
n = clean.count()
assert n == EXPECTED_ROWS, n
# Re-number 0..n-1 in original order (ids are consecutive on one partition, this makes it explicit).
from pyspark.sql.window import Window
clean = clean.withColumn("row_idx", F.row_number().over(Window.orderBy("row_idx")) - 1)
first_month = clean.filter("row_idx = 0").first()["month"]
last_month = clean.filter(F.col("row_idx") == n - 1).first()["month"]
print(f"rows={n} response_rate={clean.agg(F.avg('y')).first()[0]:.4f} first_month={first_month} last_month={last_month}")

# COMMAND ----------

from pyspark.ml import Pipeline
from pyspark.ml.classification import GBTClassifier, LogisticRegression
from pyspark.ml.feature import OneHotEncoder, StandardScaler, StringIndexer, VectorAssembler
from pyspark.ml.functions import vector_to_array

CAT = ["job", "marital", "education", "default", "housing", "loan", "contact", "month", "poutcome"]
NUM = ["age", "balance", "day", "campaign", "pdays", "previous", "previously_contacted"]

cut = int(n * 0.8)
train_rand, test_rand = clean.randomSplit([0.8, 0.2], seed=42)
splits = {
    "time": (clean.filter(F.col("row_idx") < cut), clean.filter(F.col("row_idx") >= cut)),
    "random": (train_rand, test_rand),
}


def features():
    idx = [StringIndexer(inputCol=c, outputCol=c + "_idx", handleInvalid="keep") for c in CAT]
    ohe = OneHotEncoder(inputCols=[c + "_idx" for c in CAT], outputCols=[c + "_ohe" for c in CAT], handleInvalid="keep")
    num = VectorAssembler(inputCols=NUM, outputCol="num_raw")
    sc = StandardScaler(inputCol="num_raw", outputCol="num_sc", withMean=True, withStd=True)
    asm = VectorAssembler(inputCols=[c + "_ohe" for c in CAT] + ["num_sc"], outputCol="features")
    return idx + [ohe, num, sc, asm]


import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score


def top10_lift(y_true, s):
    k = int(np.ceil(len(s) * 0.1)); idx = np.argsort(-s)[:k]
    return y_true[idx].mean() / y_true.mean()

# Note: Spark's BinaryClassificationEvaluator is a JVM wrapper that the serverless
# py4j allow-list blocks, so scores (~9k test rows) are pulled to the driver and
# scored with sklearn, the same metric code as src/train.py.

rows = []
for split, (tr, te) in splits.items():
    pos = tr.agg(F.avg("y")).first()[0]
    # Balanced class weights, like class_weight="balanced" / scale_pos_weight locally.
    tr_w = tr.withColumn("w", F.when(F.col("y") == 1, 0.5 / pos).otherwise(0.5 / (1 - pos)))
    models = {
        "spark_logistic_regression": LogisticRegression(labelCol="y", featuresCol="features", weightCol="w", maxIter=200),
        "spark_gbt": GBTClassifier(labelCol="y", featuresCol="features", weightCol="w", maxIter=100, maxDepth=4,
                                   stepSize=0.1, subsamplingRate=0.8, seed=42),
    }
    for mname, est in models.items():
        model = Pipeline(stages=features() + [est]).fit(tr_w)
        pdf = (model.transform(te).withColumn("score", vector_to_array("probability")[1])
               .select("y", "score").toPandas())
        yt, sc = pdf["y"].to_numpy(), pdf["score"].to_numpy()
        r = {"split": split, "model": mname, "train_rows": tr.count(), "test_rows": len(pdf),
             "roc_auc": float(roc_auc_score(yt, sc)), "pr_auc": float(average_precision_score(yt, sc)),
             "top10_lift": float(top10_lift(yt, sc))}
        print(r)
        rows.append(r)

run_ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
for r in rows:
    r["run_ts_utc"] = run_ts
spark.createDataFrame(rows).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(METRICS)

result = {"platform": "Databricks Free Edition (serverless)", "run_ts_utc": run_ts, "source_table": SRC,
          "clean_table": CLEAN, "metrics_table": METRICS, "rows": n, "first_month": first_month,
          "last_month": last_month, "metrics": rows}
print(json.dumps(result, indent=2))
dbutils.notebook.exit(json.dumps(result))
