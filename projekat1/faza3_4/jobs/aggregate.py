import argparse

from common import (
    DELTA_S3,
    PG_PROPS,
    PG_URL,
    create_spark_session,
    only_new,
    pg_connect,
)
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F


def read_delta(spark: SparkSession, table: str, date: str) -> DataFrame:
    return (
        spark.read.format("delta")
        .load(f"{DELTA_S3}/{table}")
        .filter(F.col("event_date") == date)
    )


def activity_hourly(
    posts: DataFrame, likes: DataFrame, reposts: DataFrame, deletes: DataFrame
) -> DataFrame:
    cols = ["event_date", "event_hour", "collection", "operation"]
    return (
        posts.select(cols)
        .unionByName(likes.select(cols))
        .unionByName(reposts.select(cols))
        .unionByName(deletes.select(cols))
        .groupBy(cols)
        .count()
        .withColumnRenamed("count", "events")
    )


def lang_daily(posts: DataFrame) -> DataFrame:
    # samo novi postovi, update je isti post
    posts = posts.filter(F.col("operation") == "create")

    # en-US -> en - bez duplikata u istom postu
    langs = F.array_distinct(
        F.transform("langs", lambda x: F.lower(F.split(x, "-")[0]))
    )
    return (
        # explode_outer pravi red za svaki jezik, post bez jezika ostane sa NULL
        posts.select("event_date", F.explode_outer(langs).alias("lang"))
        # coalesce NULL pretvori u unknown
        .withColumn("lang", F.coalesce("lang", F.lit("unknown")))
        .groupBy("event_date", "lang")
        .count()
        .withColumnRenamed("count", "posts")
    )


def hashtag_daily(posts: DataFrame) -> DataFrame:
    return (
        posts.filter(F.col("operation") == "create")
        # jedan red po hashtagu, post bez hashtaga otpada
        .select("event_date", "did", F.explode("hashtags").alias("hashtag"))
        .filter(F.col("hashtag") != "")
        .groupBy("event_date", "hashtag")
        .agg(
            F.count("*").alias("posts"),
            # razliciti nalozi, bot sa 1000 postova se broji jednom
            F.countDistinct("did").alias("authors"),
        )
    )


def top_accounts_daily(
    posts: DataFrame,
    likes: DataFrame,
    reposts: DataFrame,
    deletes: DataFrame,
    n: int = 100,
) -> DataFrame:
    cols = ["event_date", "did"]

    return (
        posts.select(cols)
        .unionByName(likes.select(cols))
        .unionByName(reposts.select(cols))
        .unionByName(deletes.select(cols))
        .groupBy(cols)
        .count()
        .withColumnRenamed("count", "events")
        # samo n najaktivnijih naloga u danu
        .orderBy(F.desc("events"))
        .limit(n)
    )


def dq_batch_hourly(quality: DataFrame, deletes: DataFrame) -> DataFrame:
    # (like/repost zna da ima update, koji nije ni upisan ni obrisan)
    deleted = (
        deletes.withColumn("kind", F.substring_index("collection", ".", -1))
        # u quality je event_hour long
        .withColumn("event_hour", F.col("event_hour").cast("long"))
        .groupBy("event_date", "event_hour", "kind")
        .agg(F.count("*").alias("deleted"))
    )
    return quality.join(deleted, ["event_date", "event_hour", "kind"], "left").fillna(
        # old je NULL za sate obradjene pre is_old kolone
        0,
        subset=["deleted", "old"],
    )


def write_pg(df: DataFrame, table: str, date: str):
    # prvo brisanje dana, da ponovno pokretanje ne napravi duplikate
    delete_day(table, date)
    df.write.jdbc(PG_URL, f"history.{table}", mode="append", properties=PG_PROPS)


def delete_day(table: str, date: str):
    # with sam uradi commit i zatvori konekciju
    with pg_connect() as conn:
        cur = conn.execute(
            f"DELETE FROM history.{table} WHERE event_date = %s", (date,)
        )
        print(table, "obrisano", cur.rowcount)


def main():
    # parsiranje argumenata
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", default="2026-12-07")
    args = parser.parse_args()
    date = args.date

    # kreiranje spark sesije
    spark = create_spark_session("aggregate")

    # citanje postova iz delta tabele / ocisceni podatci
    # bez starih zapisa (is_old), to nije aktivnost tog sata
    posts = only_new(read_delta(spark, "posts", date))
    likes = only_new(read_delta(spark, "likes", date))
    reposts = only_new(read_delta(spark, "reposts", date))
    deletes = read_delta(spark, "deletes", date)
    quality = read_delta(spark, "quality", date)

    activity_h = activity_hourly(posts, likes, reposts, deletes)
    langs_by_day = lang_daily(posts)
    hashtags_by_day = hashtag_daily(posts)
    top_accounts = top_accounts_daily(posts, likes, reposts, deletes)
    dq = dq_batch_hourly(quality, deletes)

    write_pg(activity_h, "activity_hourly", date)
    write_pg(langs_by_day, "lang_daily", date)
    write_pg(hashtags_by_day, "hashtag_daily", date)
    write_pg(top_accounts, "top_accounts_daily", date)
    write_pg(dq, "dq_batch_hourly", date)

    spark.stop()


if __name__ == "__main__":
    main()
