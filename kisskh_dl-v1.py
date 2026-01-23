import os, re, csv, time, json, shutil
import requests
from pathlib import Path
from urllib.parse import urlparse
from bs4 import BeautifulSoup

# ========= EDIT THESE =========
JSON_PATH = "/Users/ingmuyleang/kisskh_dl/vidoe-v1.json"  # your uploaded JSON
PAGE_URL_TEMPLATE = "https://kissdl.eu/Download?id={id}&token={token}"
GLOBAL_TOKEN = "eyJhbGciOiJSUzI1NiIsImtpZCI6IjFjMzIxOTgzNGRhNTBlMjBmYWVhZWE3Yzg2Y2U3YjU1MzhmMTdiZTEiLCJ0eXAiOiJKV1QifQ.eyJuYW1lIjoibXV5bGVhbmcgaW5nIiwicGljdHVyZSI6Imh0dHBzOi8vbGgzLmdvb2dsZXVzZXJjb250ZW50LmNvbS9hL0FDZzhvY0xELUFXX2ZCd0xsVWI4THc4WVVJQlVwOHZreUEyY1ZCc3lDcjdiSDNERXplaz1zOTYtYyIsImlzcyI6Imh0dHBzOi8vc2VjdXJldG9rZW4uZ29vZ2xlLmNvbS9raXNza2gtZGRjZTgiLCJhdWQiOiJraXNza2gtZGRjZTgiLCJhdXRoX3RpbWUiOjE3NjkxMjczNTIsInVzZXJfaWQiOiJMdko5ZmhrUWNjWUU5ZXpGMnZVaDRyRXhFM0YzIiwic3ViIjoiTHZKOWZoa1FjY1lFOWV6RjJ2VWg0ckV4RTNGMyIsImlhdCI6MTc2OTEzMTQyOCwiZXhwIjoxNzY5MTM1MDI4LCJmaXJlYmFzZSI6eyJpZGVudGl0aWVzIjp7Imdvb2dsZS5jb20iOlsiMTAyMDk4NDIzMDIwODU3OTYyMTA5Il19LCJzaWduX2luX3Byb3ZpZGVyIjoiZ29vZ2xlLmNvbSJ9fQ.cv1jeO8cr13pKcrrnjR_zWbhe4OKd6A9kSgaMWjvum7RIdXXgwC_0QnW0zi_NVeajRMWD42GKAmNBttFmyA36c4a9VmUV46f0VdFPhux6tBW5tR-ZKEv4jh4IIDW1wwY5z5Tro4bTOq169VjpYIm1Rfgn6oEOs9O_jFW1loibUBBFNCTj11FJu5bUfGtAfwnC3FTKVGaaltUPIIkWyEv0huv76v7mPj8LDY5iAFjnzV_kdgMvzZ_a15nkO9McVcGY9VwXSWtTRhAApC0H20ZRrU9H4fL6HwJkQPuxSW5xdBa3Z1fW5jzjju5KLbQWv4cNYjFxHHCK7fe4hrRYTvatA"
OUT_CSV = "episode_filenames.csv"
DOWNLOAD_DIR = "downloads/Cyberpunk/"   # where files will be saved
USE_RANGE = False
# START_EP = 1
# END_EP = 29
HEADERS = {"User-Agent": "Mozilla/5.0"}
PAUSE_SEC = 0.5
RETRIES = 5
CHUNK = 256 * 1024
# =============================

def sanitize_filename(name: str, default="download.mp4") -> str:
    name = (name or "").strip()
    name = re.sub(r'[\/\\:\*\?"<>\|\x00-\x1F]', "_", name)
    name = re.sub(r"\s+", " ", name).strip()
    if not name.lower().endswith(".mp4"):
        name += ".mp4"
    return name or default

def extract_filename_from_html(html: str) -> str | None:
    soup = BeautifulSoup(html, "html.parser")
    # Look for "FileName: something.mp4"
    for tag in soup.find_all(["p", "div", "span"]):
        txt = tag.get_text(" ", strip=True)
        m = re.search(r"FileName:\s*(.+?\.mp4)\b", txt, re.IGNORECASE)
        if m:
            return sanitize_filename(m.group(1))
    # Fallback: scan whole page text
    m = re.search(r"FileName:\s*(.+?\.mp4)\b", soup.get_text(" ", strip=True), re.IGNORECASE)
    if m:
        return sanitize_filename(m.group(1))
    return None

def extract_candidate_urls(html: str) -> list[str]:
    # Pull targets from inline scripts like window.open('...'), window.location='...'
    soup = BeautifulSoup(html, "html.parser")
    urls = []
    for script in soup.find_all("script"):
        code = script.string or ""
        urls += re.findall(r"window\.open\(\s*['\"]([^'\"]+)['\"]", code)
        urls += re.findall(r"window\.location\s*=\s*['\"]([^'\"]+)['\"]", code)
    return urls

def choose_media_url(urls: list[str]) -> str | None:
    # Keep this generic. Only pick obvious media extensions.
    media = [u for u in urls if u.lower().endswith((".mp4", ".m3u8", ".bin", ".mp3", ".m4a"))]
    return media[0] if media else None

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

def get_size(url: str) -> int:
    try:
        r = requests.head(url, headers=HEADERS, timeout=10, allow_redirects=True)
        if "Content-Length" in r.headers:
            return int(r.headers["Content-Length"])
    except:
        pass
    return 0

def have_space(bytes_needed: int) -> bool:
    _, _, free = shutil.disk_usage(".")
    return bytes_needed == 0 or free >= bytes_needed

def stream_download(url: str, out_path: str) -> bool:
    size = get_size(url)
    if not have_space(size):
        print(f"❌ Not enough space for {out_path} ({size/1e6:.1f} MB)")
        return False
    for attempt in range(1, RETRIES + 1):
        try:
            with requests.get(url, headers=HEADERS, stream=True, timeout=30) as r:
                r.raise_for_status()
                got = 0
                with open(out_path, "wb") as f:
                    for chunk in r.iter_content(chunk_size=CHUNK):
                        if not chunk:
                            continue
                        f.write(chunk)
                        got += len(chunk)
                        if size:
                            pct = got * 100 // size
                            print(f"\r[{attempt}/{RETRIES}] {Path(out_path).name}  {pct}% ({got/1e6:.1f}/{size/1e6:.1f} MB)", end="")
            print(f"\n✅ Saved: {out_path}")
            return True
        except Exception as e:
            print(f"\n⚠️ Attempt {attempt}/{RETRIES} failed: {e}")
            time.sleep(1.0)
    print(f"❌ Failed: {out_path}")
    return False

def fetch_page(url: str) -> str:
    r = requests.get(url, headers=HEADERS, timeout=15)
    r.raise_for_status()
    return r.text

def main():
    ensure_dir(DOWNLOAD_DIR)
    data = json.loads(Path(JSON_PATH).read_text(encoding="utf-8"))
    episodes = data.get("episodes") or data
    if not isinstance(episodes, list):
        print("JSON format error: expected list under 'episodes' or list root.")
        return

    # Open CSV (append or write new)
    write_header = not Path(OUT_CSV).exists()
    with open(OUT_CSV, "a" if not write_header else "w", newline="", encoding="utf-8") as fcsv:
        w = csv.DictWriter(fcsv, fieldnames=["id", "episode", "url", "scraped_filename", "media_url", "saved_as"])
        if write_header:
            w.writeheader()

        for ep in episodes:
            ep_id = ep.get("id")
            ep_num = ep.get("number")
            token = ep.get("token", GLOBAL_TOKEN)

            if ep_id is None:
                continue
            if USE_RANGE and ep_num is not None:
                try:
                    n = int(ep_num)
                    if n < START_EP or n > END_EP:
                        continue
                except:
                    pass

            # Build page URL
            if "{token}" in PAGE_URL_TEMPLATE and not token:
                print(f"[SKIP] id={ep_id} ep={ep_num}: missing token for template requiring {{token}}")
                continue
            page_url = PAGE_URL_TEMPLATE.format(id=ep_id, token=token)

            try:
                html = fetch_page(page_url)
            except requests.HTTPError as e:
                print(f"[HTTP {getattr(e.response,'status_code','?')}] id={ep_id} ep={ep_num} @ {page_url}")
                w.writerow({"id": ep_id, "episode": ep_num, "url": page_url, "scraped_filename": "", "media_url": "", "saved_as": ""})
                fcsv.flush()
                time.sleep(PAUSE_SEC)
                continue
            except Exception as e:
                print(f"[ERR] id={ep_id} ep={ep_num} @ {page_url}: {e}")
                w.writerow({"id": ep_id, "episode": ep_num, "url": page_url, "scraped_filename": "", "media_url": "", "saved_as": ""})
                fcsv.flush()
                time.sleep(PAUSE_SEC)
                continue

            pretty_name = extract_filename_from_html(html) or ""
            urls = extract_candidate_urls(html)
            media_url = choose_media_url(urls)  # None if nothing obvious

            print(f"[OK] id={ep_id} ep={ep_num} -> name='{pretty_name or '—'}' media='{media_url or '—'}'")

            saved_as = ""
            if media_url:
                # Only download from sites you are authorized to access.
                # Choose filename: prefer scraped pretty name, fallback to URL basename.
                if pretty_name:
                    out_path = Path(DOWNLOAD_DIR) / sanitize_filename(pretty_name)
                else:
                    base = os.path.basename(urlparse(media_url).path) or "download.bin"
                    out_path = Path(DOWNLOAD_DIR) / sanitize_filename(base, default="download.bin")

                out_path = Path(ensure_unique(str(out_path)))
                ok = stream_download(media_url, str(out_path))
                saved_as = str(out_path.name) if ok else ""

            w.writerow({
                "id": ep_id,
                "episode": ep_num,
                "url": page_url,
                "scraped_filename": pretty_name,
                "media_url": media_url or "",
                "saved_as": saved_as
            })
            fcsv.flush()
            time.sleep(PAUSE_SEC)

    print(f"\nDone. CSV written to {OUT_CSV} and files (if any) saved to {DOWNLOAD_DIR}/")

if __name__ == "__main__":
    main()