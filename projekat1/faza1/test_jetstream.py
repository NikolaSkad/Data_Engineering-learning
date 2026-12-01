import asyncio
import json
import os
import time
from collections import Counter

import websockets
from dotenv import load_dotenv

load_dotenv()

jetstream_url = os.environ["JETSTREAM_URL"]

collections = ["app.bsky.feed.post", "app.bsky.feed.like", "app.bsky.feed.repost"]
filters = "&".join(f"collections={c}" for c in collections) + "&kinds=commit"
url = f"{jetstream_url}?{filters}"

duration = 10  # sekundi


async def read_jetstream():
    print("____ Jetstream v2 (WebSocket) ____")

    counts = Counter()
    sample_post = None

    async with websockets.connect(url) as ws:
        print("konektovan, prima poruke", duration, "s...")

        start = time.time()
        while time.time() - start < duration:
            # bez timeout-a recv ceka zauvek ako poruke prestanu da stizu
            try:
                message = await asyncio.wait_for(ws.recv(), timeout=5)
            except TimeoutError:
                print("nema poruka 5 s, prekidam")
                break
            event = json.loads(message)["payload"]

            counts[event["collection"]] += 1

            # prvi novi post cuvamo kao primer
            if (
                sample_post is None
                and event["collection"] == "app.bsky.feed.post"
                and event["operation"] == "create"
            ):
                sample_post = event

    print("____ primer posta ____")
    if sample_post:
        record = sample_post["record"]
        print("text:", record["text"][:80].replace("\n", " "))
        print("langs:", record.get("langs"))  # moze da fali
        print("time:", sample_post["time"])

    print("____ poruka po kolekciji ____")
    for collection, count in counts.most_common():
        print(f"{collection}: {count} ({count / duration:.0f}/s)")


if __name__ == "__main__":
    asyncio.run(read_jetstream())
