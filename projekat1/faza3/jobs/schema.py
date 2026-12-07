from typing import Literal

from pyspark.sql.types import (  # type: ignore
    ArrayType,
    LongType,
    StringType,
    StructField,
    StructType,
)

type Kind = Literal["post", "like", "repost"]

# za like i repost
subject = StructType(
    [
        StructField("uri", StringType()),
        StructField("cid", StringType()),
    ]
)

# za odgovore
reply_ref = StructType([StructField("uri", StringType())])

# hashtagovi (facet#tag)
feature = StructType(
    [
        StructField("$type", StringType()),
        StructField("tag", StringType()),
    ]
)
facet = StructType([StructField("features", ArrayType(feature))])

record = StructType(
    [
        StructField("createdAt", StringType()),
        StructField("text", StringType()),
        StructField("langs", ArrayType(StringType())),
        StructField("facets", ArrayType(facet)),
        StructField(
            "reply",
            StructType(
                [
                    StructField("root", reply_ref),
                    StructField("parent", reply_ref),
                ]
            ),
        ),
        StructField("subject", subject),
    ]
)

payload = StructType(
    [
        StructField("did", StringType()),
        StructField("rkey", StringType()),
        StructField("collection", StringType()),
        StructField("operation", StringType()),
        StructField("seq", LongType()),
        StructField("time", StringType()),  # string, u timestamp u clean.py
        StructField("record", record),
    ]
)

SCHEMA = StructType([StructField("payload", payload)])
