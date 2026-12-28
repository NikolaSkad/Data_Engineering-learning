import argparse
from datetime import datetime, timedelta

from common import DELTA_S3, RAW_S3, add_hashtags, add_is_old, create_spark_session
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from schema import SCHEMA, Kind

# polja koja imaju sve tri vrste
COMMON_FIELDS = ["did", "rkey", "collection", "operation", "seq"]
EVENT_FIELDS = ["event_time", "event_date", "event_hour"]


def read_raw(spark: SparkSession, kind: Kind, date: str, hour: int) -> DataFrame:
    start = datetime.strptime(date, "%Y-%m-%d") + timedelta(hours=hour)
    # citam i folder sledeceg sata jer neki kasni dogadjaji zavrse tamo, visak izbaci filter_event_hour
    # preko timedelta da za 23h dobijem sledeci dan i hour=0, a ne hour=24
    end = start + timedelta(hours=1)
    next_date = end.strftime("%Y-%m-%d")
    next_hour = end.hour

    return (
        spark.read.schema(SCHEMA)
        .json(f"{RAW_S3}/app.bsky.feed.{kind}/")
        .filter(
            ((F.col("date") == date) & (F.col("hour") == hour))
            | ((F.col("date") == next_date) & (F.col("hour") == next_hour))
        )
    )


# izvlaci polja iz jsona u tabelu
# bira kolone po kind
# pretvara vreme iz stringa u timestamp event_time
def flatten(kind: Kind, df: DataFrame) -> DataFrame:
    post_fields = ["text", "langs", "facets"]

    cols = [F.col(f"payload.{f}") for f in COMMON_FIELDS]
    cols.append(F.to_timestamp(F.col("payload.time")).alias("event_time"))

    if kind == "post":
        cols += [F.col(f"payload.record.{f}") for f in post_fields]
    else:  # like i repost
        cols.append(F.col("payload.record.subject.uri").alias("subject_uri"))

    return df.select(*cols)


def add_event_time(df: DataFrame) -> DataFrame:
    return df.withColumn("event_date", F.to_date("event_time")).withColumn(
        "event_hour", F.hour("event_time")
    )


def filter_event_hour(df: DataFrame, date: str, hour: int) -> DataFrame:
    return df.filter((F.col("event_date") == date) & (F.col("event_hour") == hour))


def clean_hour(spark: SparkSession, kind: Kind, date: str, hour: int):
    content = "text" if kind == "post" else "subject_uri"

    df = read_raw(spark, kind, date, hour)
    df = flatten(kind, df)
    df = add_event_time(df)
    df = filter_event_hour(df, date, hour)
    df = add_is_old(df)
    # cache da svaki count() ne cita json iz minio ponovo
    raw = df.cache()
    read = raw.count()

    # nepotpuni redovi
    df = raw.dropna(subset=["did", "rkey", "event_time"])
    # create mora da ima sadrzaj (text ili subject_uri), delete ga nikad nema pa ostaje
    df = df.filter((F.col("operation") != "create") | F.col(content).isNotNull())
    complete = df.count()

    # duplikati, bez seq jer isti zapis zna da stigne vise puta sa drugim seq
    df = df.dropDuplicates(["did", "collection", "rkey", "operation"])

    # hashtagovi
    if kind == "post":
        df = add_hashtags(df)

    # gotov df treba za upis i za deletes, pa i on u cache, a prvi vise ne treba
    df = df.cache()
    unique = df.count()
    raw.unpersist()

    stats = {
        "kind": kind,
        "read": read,
        "incomplete": read - complete,
        "duplicates": complete - unique,
        "clean": unique,
        # stari zapisi (seljenje naloga, uvoz), ostaju u tabeli ali se ne broje u agregacijama
        "old": df.filter("is_old").count(),
    }
    return df, stats


def write_delta(df: DataFrame, table: str, date: str, hour: int):
    (
        df.write.format("delta")
        .partitionBy("event_date")
        .mode("overwrite")
        .option("replaceWhere", f"event_date = '{date}' AND event_hour = {hour}")
        .save(f"{DELTA_S3}/{table}")
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default="2026-12-07")
    parser.add_argument("--hour", type=int, default=21)
    args = parser.parse_args()
    date = args.date
    hour = args.hour

    spark = create_spark_session("clean")

    posts_all, posts_stats = clean_hour(spark, "post", date, hour)
    likes_all, likes_stats = clean_hour(spark, "like", date, hour)
    reposts_all, reposts_stats = clean_hour(spark, "repost", date, hour)

    # tabele sa sadrzajem
    posts = posts_all.filter(F.col("operation").isin("create", "update"))
    likes = likes_all.filter(F.col("operation") == "create")
    reposts = reposts_all.filter(F.col("operation") == "create")

    # jedna deletes tabela za sve 3 vrste
    delete_cols = COMMON_FIELDS + EVENT_FIELDS
    is_delete = F.col("operation") == "delete"
    deletes = (
        posts_all.filter(is_delete)
        .select(*delete_cols)
        .unionByName(likes_all.filter(is_delete).select(*delete_cols))
        .unionByName(reposts_all.filter(is_delete).select(*delete_cols))
    )

    write_delta(posts, "posts", date, hour)
    write_delta(likes, "likes", date, hour)
    write_delta(reposts, "reposts", date, hour)
    write_delta(deletes, "deletes", date, hour)

    # koliko je upisano u svaku tabelu
    posts_stats["written"] = posts.count()
    likes_stats["written"] = likes.count()
    reposts_stats["written"] = reposts.count()

    for stats in [posts_stats, likes_stats, reposts_stats]:
        print(stats)

    # brojke za kvalitet - 3 reda po satu (post, like, repost)
    quality = (
        spark.createDataFrame([posts_stats, likes_stats, reposts_stats])
        .withColumn("event_date", F.to_date(F.lit(date)))
        # long, isti tip kao u postojecoj quality tabeli
        .withColumn("event_hour", F.lit(hour).cast("long"))
    )
    write_delta(quality, "quality", date, hour)

    spark.stop()


if __name__ == "__main__":
    main()
