#!/usr/bin/env python3
"""Moonlit Mari Instagram feed bot: a free, self-hosted Behold replacement.

Runs on a schedule in GitHub Actions (see .github/workflows/instagram-feed.yml).
Each run it:
  1. Pulls Mari's latest posts from the Instagram Graph API.
  2. Pulls Moon Crew posts: posts that tag @moonlit.mari, plus #stardustedcosplay
     posts if the Meta app has hashtag access (optional, see README).
  3. Downloads every image into images/ig/ (Instagram's own image links expire
     after a few days, so the site serves its own copies).
  4. Writes data/instagram.json and data/moon-crew.json in the same shape the
     site already used with Behold, so the pages barely had to change.

Uses only the Python standard library. Needs two secrets in the environment:
  IG_ACCESS_TOKEN  a Facebook Page access token (never expires, see README)
  IG_USER_ID       the Instagram Business/Creator account id
Optional:
  GRAPH_VERSION    Graph API version, e.g. v23.0
  CREW_HASHTAG     defaults to stardustedcosplay
"""

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
IMG_DIR = ROOT / "images" / "ig"

TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()
USER_ID = os.environ.get("IG_USER_ID", "").strip()
VERSION = (os.environ.get("GRAPH_VERSION") or "v23.0").strip()
HASHTAG = (os.environ.get("CREW_HASHTAG") or "stardustedcosplay").strip().lstrip("#")
GRAPH = f"https://graph.facebook.com/{VERSION}"

OWN_LIMIT = 30     # posts kept for the portfolio / homepage
CREW_LIMIT = 60    # crew posts kept (hashtag results only cover ~24h, so we accumulate)
FIELDS = "id,caption,media_type,media_url,thumbnail_url,permalink,timestamp,username"


def graph_get(path, **params):
    params["access_token"] = TOKEN
    url = f"{GRAPH}/{path}?{urllib.parse.urlencode(params)}"
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        raise RuntimeError(f"Graph API {path} failed ({e.code}): {body[:400]}") from None


def paged(path, limit, **params):
    """Follow 'next' links until we have `limit` items."""
    out, data = [], graph_get(path, limit=min(limit, 50), **params)
    while True:
        out.extend(data.get("data", []))
        nxt = data.get("paging", {}).get("next")
        if len(out) >= limit or not nxt:
            return out[:limit]
        try:
            with urllib.request.urlopen(nxt, timeout=30) as r:
                data = json.load(r)
        except (urllib.error.URLError, TimeoutError) as e:  # keep the pages we already have
            print(f"  ! stopped paging early: {e}", file=sys.stderr)
            return out[:limit]


def hashtags(caption):
    return re.findall(r"#(\w+)", caption or "")


def pruned(caption):
    """Caption without hashtags or extra whitespace, like Behold's prunedCaption."""
    text = re.sub(r"#\w+", "", caption or "")
    return re.sub(r"\s+", " ", text).strip()


def download(media_id, url):
    """Save an image locally and return its site path, or '' on failure."""
    if not url:
        return ""
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    dest = IMG_DIR / f"{media_id}.jpg"
    if dest.exists() and dest.stat().st_size > 0:
        return f"images/ig/{dest.name}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "moonlitmari-feed-bot"})
        with urllib.request.urlopen(req, timeout=60) as r:
            dest.write_bytes(r.read())
        return f"images/ig/{dest.name}"
    except Exception as e:  # one bad image should not stop the run
        print(f"  ! could not download {media_id}: {e}", file=sys.stderr)
        return ""


def to_post(m):
    """Convert a Graph API media object into the Behold-style shape the site reads."""
    src = m.get("thumbnail_url") if m.get("media_type") == "VIDEO" else m.get("media_url")
    if not src and m.get("media_type") == "CAROUSEL_ALBUM":
        src = m.get("media_url")
    local = download(m["id"], src)
    if not local:
        return None
    cap = m.get("caption", "") or ""
    return {
        "id": m["id"],
        "permalink": m.get("permalink", ""),
        "timestamp": m.get("timestamp", ""),
        "username": m.get("username", ""),
        "mediaType": m.get("media_type", ""),
        "caption": cap,
        "prunedCaption": pruned(cap),
        "hashtags": hashtags(cap),
        "thumbnailUrl": local,
        "sizes": {"medium": {"mediaUrl": local}, "large": {"mediaUrl": local}},
    }


def load(name):
    p = DATA_DIR / name
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8")).get("posts", [])
        except json.JSONDecodeError:
            pass
    return []


def save(name, posts):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / name).write_text(
        json.dumps({"posts": posts}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )


def merge(old, new, limit):
    by_id = {p["id"]: p for p in old}
    by_id.update({p["id"]: p for p in new})
    return sorted(by_id.values(), key=lambda p: p.get("timestamp", ""), reverse=True)[:limit]


def crew_media():
    media = []
    try:
        media += paged(f"{USER_ID}/tags", CREW_LIMIT, fields=FIELDS)
        print(f"  tagged posts: {len(media)}")
    except RuntimeError as e:
        print(f"  ! tagged posts unavailable: {e}", file=sys.stderr)
    try:
        found = graph_get("ig_hashtag_search", user_id=USER_ID, q=HASHTAG).get("data", [])
        if found:
            tag_fields = "id,caption,media_type,media_url,permalink,timestamp"
            got = paged(f"{found[0]['id']}/recent_media", 50, user_id=USER_ID, fields=tag_fields)
            print(f"  #{HASHTAG} posts: {len(got)}")
            media += got
    except RuntimeError as e:
        print(f"  (hashtag search skipped: needs Instagram Public Content Access) {str(e)[:120]}")
    return media


def prune_images(keep_paths):
    if not IMG_DIR.exists():
        return
    keep = {Path(p).name for p in keep_paths}
    for f in IMG_DIR.glob("*.jpg"):
        if f.name not in keep:
            f.unlink()


def main():
    if not TOKEN or not USER_ID:
        sys.exit("Set IG_ACCESS_TOKEN and IG_USER_ID (see scripts/README.md).")

    print("Fetching Mari's posts…")
    own_raw = paged(f"{USER_ID}/media", OWN_LIMIT, fields=FIELDS)
    own = [p for p in (to_post(m) for m in own_raw) if p]
    own = merge([], own, OWN_LIMIT)  # own feed: always exactly what's on Instagram now
    print(f"  saved {len(own)} posts")

    print("Fetching Moon Crew posts…")
    own_ids = {p["id"] for p in own}
    crew_new = [p for p in (to_post(m) for m in crew_media()) if p and p["id"] not in own_ids]
    crew = merge(load("moon-crew.json"), crew_new, CREW_LIMIT)
    print(f"  {len(crew)} crew posts on file")

    save("instagram.json", own)
    save("moon-crew.json", crew)
    prune_images([p["thumbnailUrl"] for p in own + crew])
    print("Done.")


if __name__ == "__main__":
    main()
