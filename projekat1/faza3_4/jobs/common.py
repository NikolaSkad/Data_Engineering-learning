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


def add_is_old(df: DataFrame) -> DataFrame:
    # rkey je TID: base32 (234567a-z), prvih 11 znakova = mikrosekunde kad je zapis napravljen
    # bez python udf-a, on je bio prespor
    tid_us = F.expr(
        "aggregate(sequence(1, 11), 0L,"
        " (acc, i) -> acc * 32 + instr('234567abcdefghijklmnopqrstuvwxyz', substr(rkey, i, 1)) - 1)"
    )
    tid_time = F.when(F.length("rkey") == 13, F.timestamp_micros(tid_us))
    # stari zapis = napravljen vise od 1 dan pre nego sto je stigao (seljenje naloga, uvoz, bridgy)
    age = F.unix_timestamp("event_time") - F.unix_timestamp(tid_time)
    # samo create: update starog posta (izmena) je prava aktivnost
    is_old = (F.col("operation") == "create") & (age > 86400)
    # rkey koji nije TID -> ne znamo, racuna se kao nov
    return df.withColumn("is_old", F.coalesce(is_old, F.lit(False)))


def only_new(df: DataFrame) -> DataFrame:
    # ostavi samo nove zapise, stare (is_old true) izbaci
    # stari redovi iz delta tabele nemaju is_old pa je null, coalesce ga pretvori u false da ostanu
    return df.filter(~F.coalesce(F.col("is_old"), F.lit(False)))


# iz facets izvuce sve features u jednu listu
# ostavi samo tagove i spusti ih u mala slova
# bez ponavljanja u koloni hashtags, facets vise ne treba
def add_hashtags(df: DataFrame) -> DataFrame:
    features = F.flatten(F.transform("facets", lambda f: f["features"]))
    tags = F.transform(
        F.filter(features, lambda x: x["$type"] == "app.bsky.richtext.facet#tag"),
        lambda x: F.lower(x["tag"]),
    )
    return df.withColumn("hashtags", F.array_distinct(tags)).drop("facets")
