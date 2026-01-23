import os
import re
import csv
import time
import json
import shutil
import requests
from pathlib import Path
from urllib.parse import urlparse, urljoin
from bs4 import BeautifulSoup

# ========= EDIT THESE =========
JSON_PATH = "/Users/ingmuyleang/kisskh_dl/haikyuu_normalized.json"
PAGE_URL_TEMPLATE = "https://kissdl.eu/Download?id={id}&token={token}"   # ← confirm this is correct
GLOBAL_TOKEN = "eyJhbGciOiJSUzI1NiIsImtpZCI6IjFjMzIxOTgzNGRhNTBlMjBmYWVhZWE3Yzg2Y2U3YjU1MzhmMTdiZTEiLCJ0eXAiOiJKV1QifQ.eyJuYW1lIjoibXV5bGVhbmcgaW5nIiwicGljdHVyZSI6Imh0dHBzOi8vbGgzLmdvb2dsZXVzZXJjb250ZW50LmNvbS9hL0FDZzhvY0xELUFXX2ZCd0xsVWI4THc4WVVJQlVwOHZreUEyY1ZCc3lDcjdiSDNERXplaz1zOTYtYyIsImlzcyI6Imh0dHBzOi8vc2VjdXJldG9rZW4uZ29vZ2xlLmNvbS9raXNza2gtZGRjZTgiLCJhdWQiOiJraXNza2gtZGRjZTgiLCJhdXRoX3RpbWUiOjE3NjkxMjczNTIsInVzZXJfaWQiOiJMdko5ZmhrUWNjWUU5ZXpGMnZVaDRyRXhFM0YzIiwic3ViIjoiTHZKOWZoa1FjY1lFOWV6RjJ2VWg0ckV4RTNGMyIsImlhdCI6MTc2OTEzMTQyOCwiZXhwIjoxNzY5MTM1MDI4LCJmaXJlYmFzZSI6eyJpZGVudGl0aWVzIjp7Imdvb2dsZS5jb20iOlsiMTAyMDk4NDIzMDIwODU3OTYyMTA5Il19LCJzaWduX2luX3Byb3ZpZGVyIjoiZ29vZ2xlLmNvbSJ9fQ.cv1jeO8cr13pKcrrnjR_zWbhe4OKd6A9kSgaMWjvum7RIdXXgwC_0QnW0zi_NVeajRMWD42GKAmNBttFmyA36c4a9VmUV46f0VdFPhux6tBW5tR-ZKEv4jh4IIDW1wwY5z5Tro4bTOq169VjpYIm1Rfgn6oEOs9O_jFW1loibUBBFNCTj11FJu5bUfGtAfwnC3FTKVGaaltUPIIkWyEv0huv76v7mPj8LDY5iAFjnzV_kdgMvzZ_a15nkO9McVcGY9VwXSWtTRhAApC0H20ZRrU9H4fL6HwJkQPuxSW5xdBa3Z1fW5jzjju5KLbQWv4cNYjFxHHCK7fe4hrRYTvatA"
OUT_CSV = "episode_filenames.csv"
DOWNLOAD_DIR = "downloads"      # fixed typo
USE_RANGE = False
# START_EP = 1
# END_EP = 2
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
PAUSE_SEC = 0.8                 # slightly longer → kinder to server
RETRIES = 5
CHUNK = 256 * 1024
# =============================

def sanitize_filename(name: str, default="download.mp4") -> str:
    name = (name or "").strip()
    name = re.sub(r'[\/\\:\*\?"<>\|\x00-\x1F]', "_", name)
    name = re.sub(r"\s+", " ", name).strip()
    if not name.lower().endswith((".mp4", ".mkv", ".webm")):
        name += ".mp4"
    return name or default


def extract_filename_from_html(html: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.find_all(["p", "div", "span", "h1", "h2", "strong"]):
        txt = tag.get_text(" ", strip=True)
        m = re.search(r"FileName\s*[:=]\s*(.+?\.(?:mp4|mkv|webm|ts))\b", txt, re.I)
        if m:
            return sanitize_filename(m.group(1))
    # fallback — whole page
    m = re.search(r"FileName\s*[:=]\s*(.+?\.(?:mp4|mkv|webm|ts))\b", soup.get_text(" ", strip=True), re.I)
    if m:
        return sanitize_filename(m.group(1))
    return None


def extract_candidate_urls(html: str, base_url: str = "") -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    urls = []
    for script in soup.find_all("script"):
        if not script.string:
            continue
        code = script.string
        urls += re.findall(r"window\.open\(\s*['\"]([^'\"]+)['\"]", code)
        urls += re.findall(r"window\.location(?:\s*=\s*|\()['\"]([^'\"]+)['\"]", code)
        urls += re.findall(r"(https?://[^\s'\"<>)]+\.(?:mp4|m3u8|ts|mkv))", code)

    # Also look in <a> and <source> tags
    for a in soup.find_all("a", href=True):
        urls.append(a["href"])
    for src in soup.find_all(["source", "video"], src=True):
        urls.append(src["src"])

    # Make relative URLs absolute
    if base_url:
        urls = [urljoin(base_url, u.strip()) for u in urls if u.strip()]

    return list(dict.fromkeys(urls))  # remove duplicates, preserve order


def choose_media_url(urls: list[str]) -> str | None:
    # Prefer direct video files, then HLS
    priorities = [".mp4", ".mkv", ".webm", ".ts", ".m3u8"]
    for ext in priorities:
        for u in urls:
            if u.lower().endswith(ext):
                return u
    return urls[0] if urls else None


def ensure_dir(p: str):
    Path(p).mkdir(parents=True, exist_ok=True)


def ensure_unique(path: str) -> str:
    base = Path(path)
    if not base.exists():
        return str(base)
    stem, ext = base.stem, base.suffix
    i = 1
    while True:
        cand = base.with_name(f"{stem} ({i}){ext}")
        if not cand.exists():
            return str(cand)
        i += 1


def get_size(url: str, session: requests.Session) -> int:
    try:
        r = session.head(url, headers=HEADERS, timeout=10, allow_redirects=True)
        if "Content-Length" in r.headers:
            return int(r.headers["Content-Length"])
    except:
        pass
    return 0


def have_space(bytes_needed: int) -> bool:
    if bytes_needed <= 0:
        return True
    _, _, free = shutil.disk_usage(".")
    return free >= bytes_needed


def stream_download(session: requests.Session, url: str, out_path: str) -> bool:
    size = get_size(url, session)
    if not have_space(size):
        print(f"❌ Not enough disk space for {out_path} (~{size/1e6:.1f} MB needed)")
        return False

    for attempt in range(1, RETRIES + 1):
        try:
            with session.get(url, headers=HEADERS, stream=True, timeout=60, allow_redirects=True) as r:
                r.raise_for_status()
                got = 0
                with open(out_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=CHUNK):
                        if chunk:
                            f.write(chunk)
                            got += len(chunk)
                            if size:
                                pct = got * 100 // size
                                print(f"\r{Path(out_path).name}  {pct:3}%  ({got/1e6:.1f}/{size/1e6:.1f} MB)  attempt {attempt}", end="")
                print()  # newline
            print(f"✓ Saved: {out_path}")
            return True
        except Exception as e:
            print(f"\n⚠ Attempt {attempt}/{RETRIES} failed: {e}")
            if attempt < RETRIES:
                time.sleep(1.5 * attempt)  # backoff

    print(f"✗ Failed after {RETRIES} tries: {out_path}")
    return False


def fetch_page(session: requests.Session, url: str) -> str:
    r = session.get(url, headers=HEADERS, timeout=25, allow_redirects=True)
    r.raise_for_status()
    return r.text


def main():
    ensure_dir(DOWNLOAD_DIR)
    try:
        data = json.loads(Path(JSON_PATH).read_text(encoding="utf-8"))
    except Exception as e:
        print(f"Error reading JSON: {e}")
        return

    # Get franchise and list of items
    if isinstance(data, dict) and "items" in data:
        franchise = data.get("franchise", "Unknown")
        items = data["items"]
    elif isinstance(data, list):
        franchise = "Unknown"
        items = data
    elif isinstance(data, dict):
        franchise = data.get("title", "Unknown")
        items = [data]
    else:
        print("Unsupported JSON structure")
        return

    csv_exists = Path(OUT_CSV).exists()
    with open(OUT_CSV, "a" if csv_exists else "w", newline="", encoding="utf-8") as fcsv:
        fieldnames = [
            "franchise", "kind", "season", "part",
            "episode_id", "episode_number",
            "planned_folder", "planned_filename", "planned_path",
            "media_url", "saved_as"
        ]
        writer = csv.DictWriter(fcsv, fieldnames=fieldnames)
        if not csv_exists:
            writer.writeheader()

        session = requests.Session()
        if GLOBAL_TOKEN:
            session.headers.update({"Authorization": f"Bearer {GLOBAL_TOKEN}"})
            # or try: session.cookies.set("token", GLOBAL_TOKEN)  — depending on the site

        for show in items:
            if not isinstance(show, dict):
                continue

            show_title = show.get("title") or franchise
            kind = show.get("kind") or ("movie" if "movie" in show_title.lower() else "episode")
            season = show.get("season")
            part = show.get("part")
            episodes = show.get("episodes", [])

            for ep in episodes:
                if not isinstance(ep, dict):
                    continue
                ep_id = ep.get("id")
                ep_num = ep.get("number")
                if ep_id is None:
                    continue

                # Range filter
                if USE_RANGE and ep_num is not None:
                    try:
                        n = float(ep_num)
                        if n < START_EP or n > END_EP:
                            continue
                    except (ValueError, TypeError):
                        pass

                # Folder & filename logic
                base_folder = Path(DOWNLOAD_DIR) / sanitize_filename(show_title).replace(".mp4", "")
                if kind.lower() == "movie":
                    folder = base_folder / "Movies"
                    filename = sanitize_filename(show_title, "Movie.mp4")
                else:
                    if season is None:
                        folder = base_folder / "Season Unknown"
                    else:
                        s = f"Season {int(float(season)):02d}"
                        if part:
                            s += f" Part {int(float(part)):02d}"
                        folder = base_folder / s

                    try:
                        ep_i = int(float(ep_num))
                        filename = f"S{int(float(season)):02d}E{ep_i:02d}.mp4"
                    except:
                        filename = f"episode_{ep_id}.mp4"

                ensure_dir(folder)
                planned_path = Path(ensure_unique(str(folder / filename)))

                # Build URL
                page_url = PAGE_URL_TEMPLATE.format(id=ep_id, token=GLOBAL_TOKEN)

                try:
                    html = fetch_page(session, page_url)
                except requests.HTTPError as e:
                    print(f"HTTP error {e.response.status_code} for {page_url}")
                    continue
                except Exception as e:
                    print(f"Failed to fetch page {page_url}: {e}")
                    continue

                pretty_name = extract_filename_from_html(html) or ""
                if pretty_name:
                    planned_path = Path(ensure_unique(str(folder / pretty_name)))

                candidate_urls = extract_candidate_urls(html, page_url)
                media_url = choose_media_url(candidate_urls)

                saved_as = ""
                if media_url:
                    print(f"→ Downloading {planned_path.name}")
                    if stream_download(session, media_url, str(planned_path)):
                        saved_as = planned_path.name
                else:
                    print(f"No media URL found → {planned_path.name}")

                writer.writerow({
                    "franchise": show_title,
                    "kind": kind,
                    "season": season or "",
                    "part": part or "",
                    "episode_id": ep_id,
                    "episode_number": ep_num or "",
                    "planned_folder": str(folder),
                    "planned_filename": planned_path.name,
                    "planned_path": str(planned_path),
                    "media_url": media_url or "",
                    "saved_as": saved_as
                })
                fcsv.flush()

                time.sleep(PAUSE_SEC)

    print(f"\nFinished.")
    print(f"• CSV: {OUT_CSV}")
    print(f"• Downloads: {DOWNLOAD_DIR}/")


if __name__ == "__main__":
    main()