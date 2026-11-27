import json
import os
from pathlib import Path
import requests

PIXABAY_API_KEY = os.environ["PIXABAY_API_KEY"]
MEDIA_DIR = Path("media")


def download_file(url: str, dest: Path) -> bool:
    try:
        resp = requests.get(url, timeout=30, stream=True)
        resp.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
        return True
    except Exception as e:
        print(f"Failed downloading {url}: {e}")
        return False


def fetch_media_for_episode(episode_path: str = "blackfile_episode.json", per_query: int = 2) -> list[str]:
    MEDIA_DIR.mkdir(exist_ok=True)
    with open(episode_path, "r", encoding="utf-8") as f:
        episode = json.load(f)

    queries = episode.get("pixabay_queries", [])
    downloaded = []

    for idx, q in enumerate(queries):
        safe_q = "_".join(q.lower().split())

        # Try Pixabay videos first
        vid_res = requests.get(
            "https://pixabay.com/api/videos/",
            params={"key": PIXABAY_API_KEY, "q": q, "per_page": per_query, "safesearch": "true"},
            timeout=20,
        )
        got_video = False
        if vid_res.ok:
            hits = vid_res.json().get("hits", [])
            for v_i, hit in enumerate(hits):
                videos = hit.get("videos", {})
                candidate = videos.get("large") or videos.get("medium") or videos.get("small")
                if candidate and candidate.get("url"):
                    out_path = MEDIA_DIR / f"{idx}_{safe_q}_v{v_i}.mp4"
                    if download_file(candidate["url"], out_path):
                        downloaded.append(str(out_path))
                        got_video = True

        # Fallback to Pixabay images if no video found
        if not got_video:
            img_res = requests.get(
                "https://pixabay.com/api/",
                params={"key": PIXABAY_API_KEY, "q": q, "image_type": "photo", "per_page": per_query, "safesearch": "true"},
                timeout=20,
            )
            if img_res.ok:
                hits = img_res.json().get("hits", [])
                for i_i, hit in enumerate(hits):
                    img_url = hit.get("largeImageURL") or hit.get("webformatURL")
                    if img_url:
                        out_path = MEDIA_DIR / f"{idx}_{safe_q}_i{i_i}.jpg"
                        if download_file(img_url, out_path):
                            downloaded.append(str(out_path))

    print(f"Downloaded {len(downloaded)} media assets into '{MEDIA_DIR}/'")
    return downloaded


if __name__ == "__main__":
    fetch_media_for_episode()
