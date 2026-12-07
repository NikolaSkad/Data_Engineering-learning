import argparse
from datetime import datetime, timedelta

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from schema import SCHEMA, Kind


def read_raw(kind: Kind, date: str, hour: int):
    start = datetime.strptime(date, "%Y-%m-%d") + timedelta(hours=hour)
    end = start + timedelta(hours=1)
    next_date = end.strftime("%Y-%m-%d")
    next_hour = end.hour

    return (
        spark.read.schema(SCHEMA)
        .json(f"s3a://bluesky/raw/app.bsky.feed.{kind}/")
        .filter(
            ((F.col("date") == date) & (F.col("hour") == hour))
            | ((F.col("date") == next_date) & (F.col("hour") == next_hour))
        )
    )


def flatten(kind: Kind, df):
    common_fields = ["did", "rkey", "collection", "operation", "seq"]
    post_fields = ["text", "langs", "facets"]

    cols = [F.col(f"payload.{f}") for f in common_fields]
    cols.append(F.to_timestamp(F.col("payload.time")).alias("event_time"))

    if kind == "post":
        cols += [F.col(f"payload.record.{f}") for f in post_fields]
        cols.append(F.col("payload.record.reply.parent.uri").alias("reply_parent"))
    else:  # like i repost
        cols.append(F.col("payload.record.subject.uri").alias("subject_uri"))

    return df.select(*cols)


def add_event_time(df):
    return df.withColumn("event_date", F.to_date("event_time")).withColumn(
        "event_hour", F.hour("event_time")
    )


def filter_event_hour(df, date: str, hour: int):
    return df.filter((F.col("event_date") == date) & (F.col("event_hour") == hour))


def add_hashtags(df):
    features = F.flatten(F.transform("facets", lambda f: f["features"]))
    tags = F.transform(
        F.filter(features, lambda x: x["$type"] == "app.bsky.richtext.facet#tag"),
        lambda x: F.lower(x["tag"]),
    )
    return df.withColumn("hashtags", F.array_distinct(tags)).drop("facets")


def clean_hour(kind: Kind, date: str, hour: int):
    content = "text" if kind == "post" else "subject_uri"

    df = read_raw(kind, date, hour)
    df = flatten(kind, df)
    df = add_event_time(df)
    df = filter_event_hour(df, date, hour)
    # cache da svaki count() ne cita json iz minio ponovo
    df = df.cache()
    read = df.count()

    # nepotpuni redovi
    df = df.dropna(subset=["did", "rkey", "event_time"])
    df = df.filter((F.col("operation") != "create") | F.col(content).isNotNull())
    complete = df.count()

    # duplikati
    df = df.dropDuplicates(["did", "rkey", "seq"])
    unique = df.count()

    # hashtagovi
    if kind == "post":
        df = add_hashtags(df)
    df = df.cache()

    stats = {
        "kind": kind,
        "read": read,
        "incomplete": read - complete,
        "duplicates": complete - unique,
        "clean": unique,
        "event_date": date,
        "event_hour": hour,
    }
    return df, stats


def write_delta(df: DataFrame, table: str, date: str, hour: int):
    (
        df.write.format("delta")
        .partitionBy("event_date")
        .mode("overwrite")
        .option("replaceWhere", f"event_date = '{date}' AND event_hour = {hour}")
        .save(f"s3a://bluesky/delta/{table}")
    )


parser = argparse.ArgumentParser()
parser.add_argument("--date", default="2026-12-03")
parser.add_argument("--hour", type=int, default=22)

args = parser.parse_args()
date = args.date
hour = args.hour

spark = SparkSession.builder.appName("clean").getOrCreate()
spark.conf.set("spark.sql.session.timeZone", "UTC")

posts_all, posts_stats = clean_hour("post", date, hour)
likes_all, likes_stats = clean_hour("like", date, hour)
reposts_all, reposts_stats = clean_hour("repost", date, hour)

# tabele sa kontentom
posts = posts_all.filter(F.col("operation").isin("create", "update"))
likes = likes_all.filter(F.col("operation") == "create")
reposts = reposts_all.filter(F.col("operation") == "create")

delete_cols = [
    "did",
    "rkey",
    "collection",
    "operation",
    "seq",
    "event_time",
    "event_date",
    "event_hour",
]
is_delete = F.col("operation") == "delete"
# jedna deletes tabela za sve 3 vrste
deletes = (
    posts_all.filter(is_delete)
    .select(*delete_cols)
    .unionByName(likes_all.filter(is_delete).select(*delete_cols))
    .unionByName(reposts_all.filter(is_delete).select(*delete_cols))
)

for stats in [posts_stats, likes_stats, reposts_stats]:
    print(stats)

write_delta(posts, "posts", date, hour)
write_delta(likes, "likes", date, hour)
write_delta(reposts, "reposts", date, hour)
write_delta(deletes, "deletes", date, hour)

# koliko je upisano u svaku tabelu
posts_stats["written"] = posts.count()
likes_stats["written"] = likes.count()
reposts_stats["written"] = reposts.count()

# brojke za kvalitet - 3 reda po satu (post, like, repost)
quality = spark.createDataFrame([posts_stats, likes_stats, reposts_stats])
quality = quality.withColumn("event_date", F.to_date("event_date"))
write_delta(quality, "quality", date, hour)

spark.read.format("delta").load("s3a://bluesky/delta/posts").groupBy(
    "operation"
).count().show()
spark.sql("DESCRIBE HISTORY delta.`s3a://bluesky/delta/posts`").show()

spark.stop()
