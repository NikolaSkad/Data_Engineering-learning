import os

import psycopg
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

RAW_S3 = "s3a://bluesky/raw"
DELTA_S3 = "s3a://bluesky/delta"
PG_URL = f"jdbc:postgresql://postgres:5432/{os.environ['POSTGRES_DB']}"
PG_PROPS = {
    "user": os.environ["POSTGRES_USER"],
    "password": os.environ["POSTGRES_PASSWORD"],
    "driver": "org.postgresql.Driver",
}


def create_spark_session(app_name: str) -> SparkSession:
    return (
        SparkSession.builder.appName(app_name)
        .config("spark.sql.session.timeZone", "UTC")
        # koliko jezgara imaju workeri, default je 200
        .config("spark.sql.shuffle.partitions", "4")
        .getOrCreate()
    )


def pg_connect() -> psycopg.Connection:
    return psycopg.connect(
        host="postgres",
        port=5432,
        dbname=os.environ["POSTGRES_DB"],
        user=PG_PROPS["user"],
        password=PG_PROPS["password"],
    )


def add_hashtags(df: DataFrame) -> DataFrame:
    features = F.flatten(F.transform("facets", lambda f: f["features"]))
    tags = F.transform(
        F.filter(features, lambda x: x["$type"] == "app.bsky.richtext.facet#tag"),
        lambda x: F.lower(x["tag"]),
    )
    return df.withColumn("hashtags", F.array_distinct(tags)).drop("facets")
