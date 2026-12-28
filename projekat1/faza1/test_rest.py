import os

from atproto import Client
from dotenv import load_dotenv

load_dotenv()

handle = os.environ["BLUESKY_HANDLE"]
app_password = os.environ["BLUESKY_APP_PASSWORD"]
public_api = os.environ["BLUESKY_PUBLIC_API"] + "/xrpc"
auth_api = os.environ["BLUESKY_AUTH_API"] + "/xrpc"


def rest_atproto():
    print("____ atproto (SDK) ____")

    # javni poziv, bez login-a
    public_client = Client(public_api)
    profile = public_client.app.bsky.actor.get_profile({"actor": "bsky.app"})
    print("get_profile:", profile.display_name, profile.followers_count)

    # login (SDK sam pozove createSession i cuva token)
    client = Client()
    client.login(handle, app_password)
    print("login: uspesan")

    result = client.app.bsky.feed.search_posts({"q": "serbia", "limit": 5})
    for post in result.posts:
        print("search_posts:", post.record.text[:80].replace("\n", " "))


if __name__ == "__main__":
    rest_atproto()
