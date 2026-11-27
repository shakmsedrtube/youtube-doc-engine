"""Step 2: download one Pixabay clip (or photo) per scene -> output/<channel>/media/ + media.json"""

import os
import time
from pathlib import Path

import requests

from .common import fail, log, read_json, write_json
from .config import channel_dir

VIDEO_API = "https://pixabay.com/api/videos/"
IMAGE_API = "https://pixabay.com/api/"
API_TIMEOUT = 20
DOWNLOAD_TIMEOUT = (10, 60)
MAX_DOWNLOAD_BYTES = 80 * 1024 * 1024
DOWNLOAD_ATTEMPTS = 3
DOWNLOAD_GAP = 1.5               # seconds between downloads (Pixabay CDN rate-limits bursts)
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/124.0 Safari/537.36 youtube-doc-engine"}


def _download(url: str, dest: Path) -> bool:
    for attempt in range(1, DOWNLOAD_ATTEMPTS + 1):
        time.sleep(DOWNLOAD_GAP)
        try:
            with requests.get(url, stream=True, timeout=DOWNLOAD_TIMEOUT, headers=HEADERS) as r:
                if r.status_code == 429 and attempt < DOWNLOAD_ATTEMPTS:
                    try:
                        wait = min(int(r.headers.get("Retry-After", "0")), 20)
                    except ValueError:
                        wait = 0
                    wait = max(wait, 5 * attempt)
                    log(f"[media] 429 from CDN, waiting {wait}s (attempt {attempt}/{DOWNLOAD_ATTEMPTS})")
                    time.sleep(wait)
                    continue
                r.raise_for_status()
                size = 0
                with open(dest, "wb") as f:
                    for chunk in r.iter_content(chunk_size=256 * 1024):
                        size += len(chunk)
                        if size > MAX_DOWNLOAD_BYTES:
                            raise IOError("file too large")
                        f.write(chunk)
            return True
        except (requests.RequestException, IOError) as e:
            log(f"[media] download failed {url[:80]}: {e}")
            dest.unlink(missing_ok=True)
            if attempt < DOWNLOAD_ATTEMPTS:
                time.sleep(3 * attempt)
    return False


def _search(api: str, key: str, query: str, extra: dict) -> list[dict]:
    try:
        r = requests.get(api, params={"key": key, "q": query, "safesearch": "true", "per_page": 10, **extra},
                         timeout=API_TIMEOUT, headers=HEADERS)
        if r.status_code in (401, 403):
            fail("Pixabay rejected the API key (check the PIXABAY_API_KEY secret).")
        r.raise_for_status()
        return r.json().get("hits", [])
    except requests.RequestException as e:
        log(f"[media] search failed for '{query}': {e}")
        return []


def _pick_video(hits: list[dict], used: set) -> tuple[int, str] | None:
    for hit in hits:
        if hit.get("id") in used:
            continue
        v = hit.get("videos", {})
        # medium (~1920) first, then smaller/larger
        for size in ("medium", "large", "small"):
            c = v.get(size) or {}
            if c.get("url"):
                return hit["id"], c["url"]
    return None


def _pick_image(hits: list[dict], used: set) -> tuple[int, str] | None:
    for hit in hits:
        if hit.get("id") in used:
            continue
        url = hit.get("largeImageURL") or hit.get("webformatURL")
        if url:
            return hit["id"], url
    return None


def fetch_scene(key: str, query: str, base: Path, used: set) -> dict | None:
    terms = [query] + ([query.split()[-1]] if len(query.split()) > 1 else [])
    for q in terms:
        pick = _pick_video(_search(VIDEO_API, key, q, {"video_type": "film"}), used)
        if pick:
            dest = base.with_suffix(".mp4")
            if _download(pick[1], dest):
                used.add(pick[0])
                return {"file": dest.name, "type": "video", "query": q}
        pick = _pick_image(_search(IMAGE_API, key, q, {"image_type": "photo", "orientation": "horizontal"}), used)
        if pick:
            dest = base.with_suffix(".jpg")
            if _download(pick[1], dest):
                used.add(pick[0])
                return {"file": dest.name, "type": "image", "query": q}
    return None


def run(channel: str) -> None:
    key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not key:
        fail("PIXABAY_API_KEY is not set")
    out = channel_dir(channel)
    episode = read_json(out / "episode.json")
    media_dir = out / "media"
    media_dir.mkdir(exist_ok=True)

    used: set = set()
    result = {}
    for scene in episode["scenes"]:
        n = scene["n"]
        item = fetch_scene(key, scene["query"], media_dir / f"scene_{n:02d}", used)
        if item:
            log(f"[media] scene {n}: {item['type']} for '{item['query']}'")
            result[str(n)] = item
        else:
            log(f"[media] scene {n}: nothing found for '{scene['query']}' (will use a dark card)")
    write_json(out / "media.json", result)
    log(f"[media] {len(result)}/{len(episode['scenes'])} scenes have media")
