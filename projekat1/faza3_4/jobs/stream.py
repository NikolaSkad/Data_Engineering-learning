from common import add_hashtags, add_is_old, pg_connect
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from schema import SCHEMA

UPSERT_ACTIVITY = """
    INSERT INTO live.activity_minute (event_minute, collection, operation, events)
    VALUES (%s, %s, %s, %s)
    ON CONFLICT (event_minute, collection, operation)
    DO UPDATE SET events = EXCLUDED.events
"""

UPSERT_HASHTAGS = """
    INSERT INTO live.hashtag_trending (window_start, hashtag, posts, authors)
    VALUES (%s, %s, %s, %s)
    ON CONFLICT (window_start, hashtag)
    DO UPDATE SET posts = EXCLUDED.posts, authors = EXCLUDED.authors
"""

UPSERT_LANGS = """
    INSERT INTO live.lang_minute (event_minute, lang, posts)
    VALUES (%s, %s, %s)
    ON CONFLICT (event_minute, lang)
    DO UPDATE SET posts = EXCLUDED.posts
"""


# svaki mikro batch upisuje u postgres, isti red se samo azurira
def upsert(sql: str, batch_df: DataFrame):
    rows = batch_df.collect()
    if not rows:
        return
    conn = pg_connect()
    try:
        conn.cursor().executemany(sql, [tuple(r) for r in rows])
        conn.commit()
    finally:
        conn.close()


# foreachBatch salje (df, batch_id), pa svaka tabela ima svoju malu funkciju
def write_activity(batch_df: DataFrame, _batch_id: int):
    upsert(UPSERT_ACTIVITY, batch_df)


def write_hashtags(batch_df: DataFrame, _batch_id: int):
    upsert(UPSERT_HASHTAGS, batch_df)


def write_langs(batch_df: DataFrame, _batch_id: int):
    upsert(UPSERT_LANGS, batch_df)


# pokrece jedan upit, checkpoint se zove isto kao tabela
def start(df: DataFrame, write, name: str):
    df.writeStream.foreachBatch(write).outputMode("update").option(
        "checkpointLocation", f"s3a://bluesky/checkpoints/{name}"
    ).trigger(processingTime="30 seconds").start()


# kafka -> json -> kolone, bez starih zapisa
def read_events(spark: SparkSession) -> DataFrame:
    df = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", "kafka:29092")
        .option("subscribe", "bluesky-posts,bluesky-likes,bluesky-reposts")
        # prvi put cita samo nove poruke, ne sve iz kafke od pre 24h
        # posle nastavlja od offseta iz checkpointa
        .option("startingOffsets", "latest")
        .load()
    )

    # raspakivanje poruke iz kafke
    parsed = df.select(
        F.from_json(F.col("value").cast("string"), SCHEMA).alias("data"),
        "topic",
    )

    # izvlacenje kolona iz data
    events = parsed.select(
        F.col("data.payload.did").alias("did"),
        F.col("data.payload.rkey").alias("rkey"),
        F.col("data.payload.collection").alias("collection"),
        F.col("data.payload.operation").alias("operation"),
        F.to_timestamp(F.col("data.payload.time")).alias("event_time"),
        F.col("data.payload.record.facets").alias("facets"),
        F.col("data.payload.record.langs").alias("langs"),
    )

    # bez starih zapisa (seljenje naloga, uvoz), isto kao batch
    return add_is_old(events).filter(~F.col("is_old"))


# broj dogadjaja po minutu, zakasneli do 2 min se jos racunaju
def activity_minute(events: DataFrame) -> DataFrame:
    return (
        events.withWatermark("event_time", "2 minutes")
        .groupBy(F.window("event_time", "1 minute"), "collection", "operation")
        .count()
        .select(
            F.col("window.start").alias("event_minute"),
            "collection",
            "operation",
            F.col("count").alias("events"),
        )
    )


# trending hashtagovi, klizni prozor 5 min koji se pomera svaki minut
def hashtag_trending(posts: DataFrame) -> DataFrame:
    return (
        add_hashtags(posts)
        .select("event_time", "did", F.explode("hashtags").alias("hashtag"))
        .filter(F.col("hashtag") != "")
        .withWatermark("event_time", "2 minutes")
        .groupBy(F.window("event_time", "5 minutes", "1 minute"), "hashtag")
        .agg(
            F.count("*").alias("posts"), F.approx_count_distinct("did").alias("authors")
        )
        .select(
            F.col("window.start").alias("window_start"),
            "hashtag",
            "posts",
            "authors",
        )
    )


# jezici novih postova po minutu
def lang_minute(posts: DataFrame) -> DataFrame:
    # en-US -> en, bez duplikata u istom postu
    langs = F.array_distinct(
        F.transform("langs", lambda x: F.lower(F.split(x, "-")[0]))
    )

    return (
        posts.select("event_time", F.explode_outer(langs).alias("lang"))
        # post bez jezika -> unknown
        .withColumn("lang", F.coalesce("lang", F.lit("unknown")))
        .withWatermark("event_time", "2 minutes")
        .groupBy(F.window("event_time", "1 minute"), "lang")
        .count()
        .select(
            F.col("window.start").alias("event_minute"),
            "lang",
            F.col("count").alias("posts"),
        )
    )


def main():
    spark = (
        SparkSession.builder.appName("stream")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "4")
        # stream drzi samo jedan worker (2 jezgra), drugi je slobodan za batch u :15
        .config("spark.cores.max", "2")
        .config("spark.executor.cores", "2")
        .getOrCreate()
    )

    events = read_events(spark)
    # samo novi postovi, za hashtagove i jezike
    posts = events.filter(
        (F.col("collection") == "app.bsky.feed.post") & (F.col("operation") == "create")
    )

    # stvarno pokrece stream - writeStream nije lenja fn
    # upis u bazu
    start(activity_minute(events), write_activity, "activity_minute")
    start(hashtag_trending(posts), write_hashtags, "hashtag_trending")
    start(lang_minute(posts), write_langs, "lang_minute")

    # radi dok god radi bilo koji upit, ako jedan pukne gasi se sve
    spark.streams.awaitAnyTermination()


if __name__ == "__main__":
    main()
