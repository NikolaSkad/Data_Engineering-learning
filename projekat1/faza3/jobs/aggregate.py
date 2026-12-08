import argparse

from common import DELTA_S3, create_spark_session
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F


def read_delta(spark: SparkSession, table: str, date: str) -> DataFrame:
    return (
        spark.read.format("delta")
        .load(f"{DELTA_S3}/{table}")
        .filter(F.col("event_date") == date)
    )


def main():
    # parsiranje argumenata
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default="2026-12-07")
    parser.add_argument("--hour", type=int, default=21)
    args = parser.parse_args()
    date = args.date
    # hour = args.hour

    # kreiranje spark sesije
    spark = create_spark_session("aggregate")

    # citanje postova iz delta tabele / ocisceni podatci
    posts = read_delta(spark, "posts", date)
    likes = read_delta(spark, "likes", date)
    reposts = read_delta(spark, "reposts", date)
    deletes = read_delta(spark, "deletes", date)
    quality = read_delta(spark, "quality", date)

    for name, df in [
        ("posts", posts),
        ("likes", likes),
        ("reposts", reposts),
        ("deletes", deletes),
        ("quality", quality),
    ]:
        print(name, df.count())

    spark.stop()


if __name__ == "__main__":
    main()
