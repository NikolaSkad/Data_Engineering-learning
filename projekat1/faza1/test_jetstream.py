import json
import os

from dotenv import load_dotenv
from websockets.sync.client import connect

load_dotenv()

collections = ["app.bsky.feed.post", "app.bsky.feed.like", "app.bsky.feed.repost"]
filters = "&".join(f"collections={c}" for c in collections) + "&kinds=commit"
url = f"{os.environ['JETSTREAM_URL']}?{filters}"

# otvori vezu i ispise prvih 5 dogadjaja
with connect(url) as ws:
    print("konektovan na Jetstream")
    for _ in range(5):
        event = json.loads(ws.recv(timeout=5))["payload"]
        print(event["time"], event["collection"], event["operation"])
