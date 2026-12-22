"""PySpark cleaning + feature step.

Reads data/raw/bank-full.csv, casts types, drops `duration` (leakage), builds the
label y (yes=1), an age_band, and keeps the original row order as row_idx
(rows are in date order, May 2008 to Nov 2010).

Output: data/processed/bank_clean.csv
Spark does all the cleaning. The final write is done by pandas after toPandas(),
because Spark's own file writer on Windows needs winutils.exe / HADOOP_HOME.
"""
import os
import sys
from pathlib import Path

os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)
if os.name == "nt":
    # JDK 16+ on Windows opens an AF_UNIX socket under %TEMP% for NIO selectors;
    # it fails when the user path has a space. Point it at a space-free folder.
    _udtmp = os.environ.get("SPARK_UNIXDOMAIN_TMP", r"C:\Users\Public\spark-tmp")
    os.makedirs(_udtmp, exist_ok=True)
    os.environ["JAVA_TOOL_OPTIONS"] = f"-Djdk.net.unixdomain.tmpdir={_udtmp}"

from pyspark.sql import SparkSession, functions as F
from pyspark.sql.types import IntegerType

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "bank-full.csv"
OUT_DIR = ROOT / "data" / "processed"
EXPECTED_ROWS = 45211

NUMERIC = ["age", "balance", "day", "duration", "campaign", "pdays", "previous"]


def build(spark, path):
    df = (spark.read.option("header", True).option("sep", ";")
          .option("quote", '"').csv(str(path)))
    # Keep original file order (date order). Single partition keeps ids consecutive.
    df = df.coalesce(1).withColumn("row_idx", F.monotonically_increasing_id())
    for c in NUMERIC:
        df = df.withColumn(c, F.col(c).cast(IntegerType()))
    df = df.withColumn("y", F.when(F.col("y") == "yes", 1).otherwise(0))
    # Leakage: duration is only known after the call has happened.
    df = df.drop("duration")
    df = df.withColumn(
        "age_band",
        F.when(F.col("age") < 25, "18-24")
        .when(F.col("age") < 35, "25-34")
        .when(F.col("age") < 45, "35-44")
        .when(F.col("age") < 55, "45-54")
        .when(F.col("age") < 65, "55-64")
        .otherwise("65+"))
    df = df.withColumn("previously_contacted", (F.col("pdays") != -1).cast(IntegerType()))
    df = df.withColumn(
        "campaign_bucket",
        F.when(F.col("campaign") >= 10, "10+").otherwise(F.col("campaign").cast("string")))
    return df


def main():
    spark = (SparkSession.builder.master("local[2]").appName("campaign-response-prep")
             .config("spark.ui.enabled", "false").getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    df = build(spark, RAW)
    n = df.count()
    print(f"Spark rows after cleaning: {n}")
    assert n == EXPECTED_ROWS, n
    print("Response rate (Spark):", df.agg(F.avg("y")).first()[0])
    pdf = df.orderBy("row_idx").toPandas()
    spark.stop()
    pdf["row_idx"] = range(len(pdf))  # 0..n-1 in original file order
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pdf.to_csv(OUT_DIR / "bank_clean.csv", index=False)
    print(f"Wrote {OUT_DIR / 'bank_clean.csv'} with {len(pdf)} rows, cols={list(pdf.columns)}")


if __name__ == "__main__":
    main()
