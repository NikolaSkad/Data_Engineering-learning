import os

import httpx
from atproto import Client
from dotenv import load_dotenv

load_dotenv()

handle = os.environ["BLUESKY_HANDLE"]
app_password = os.environ["BLUESKY_APP_PASSWORD"]
public_api = os.environ["BLUESKY_PUBLIC_API"]
auth_api = os.environ["BLUESKY_AUTH_API"]


def rest_httpx():
    print("____ httpx (HTTP)____")

    # javni poziv, bez tokena
    response = httpx.get(
        f"{public_api}/app.bsky.actor.getProfile",
        params={"actor": "bsky.app"},
    )
    response.raise_for_status()
    profile = response.json()
    print("getProfile:", profile["displayName"], profile["followersCount"])

    # prijava: handle + app password -> accessJwt
    response = httpx.post(
        f"{auth_api}/com.atproto.server.createSession",
        json={"identifier": handle, "password": app_password},
    )
    response.raise_for_status()
    token = response.json()["accessJwt"]
    print("createSession: token dobijen")

    # poziv koji traži prijavu, token u header-u
    response = httpx.get(
        f"{auth_api}/app.bsky.feed.searchPosts",
        params={"q": "serbia", "limit": 5},
        headers={"Authorization": f"Bearer {token}"},
    )
    response.raise_for_status()
    for post in response.json()["posts"]:
        print("searchPosts:", post["record"]["text"][:80].replace("\n", " "))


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
    rest_httpx()
    rest_atproto()
