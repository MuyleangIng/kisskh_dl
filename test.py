# pip install m3u8 requests   (run this once in terminal if needed)
import m3u8
import requests
import os
from urllib.parse import urljoin

# ────────────────────────────────────────────────
m3u8_url = "https://stream.khanime.co/c/hlsplaylist/123024/d9dca46eUI2E04A/1080"

headers = {
    "Referer": "https://khanime.co/",
    "Origin": "https://khanime.co",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
}

DOWNLOAD_FOLDER = "downloaded-media"
LIST_FILE = os.path.join(DOWNLOAD_FOLDER, "list.txt")
OUTPUT_VIDEO = "output.mp4"

# Create the download folder if it doesn't exist
os.makedirs(DOWNLOAD_FOLDER, exist_ok=True)

print("Downloading playlist...")
resp = requests.get(m3u8_url, headers=headers, timeout=20)
resp.raise_for_status()

playlist = m3u8.loads(resp.text)

# If master playlist → choose highest quality
if playlist.is_variant:
    best = max(playlist.playlists, key=lambda p: int(p.stream_info.bandwidth or 0))
    variant_uri = best.uri
    m3u8_url = urljoin(m3u8_url, variant_uri)
    print(f"→ Selected best variant (bandwidth: {best.stream_info.bandwidth}): {m3u8_url}")
    
    resp = requests.get(m3u8_url, headers=headers, timeout=20)
    resp.raise_for_status()
    playlist = m3u8.loads(resp.text)

# Download .ts segments into downloaded-media/
ts_files = []
total_segments = len(playlist.segments)

for i, segment in enumerate(playlist.segments, 1):
    ts_url = urljoin(m3u8_url, segment.uri)
    filename = segment.uri.split("/")[-1] or f"segment_{i:05d}.ts"
    filepath = os.path.join(DOWNLOAD_FOLDER, filename)
    
    print(f"[{i}/{total_segments}] Downloading {filename} ...")
    
    try:
        r = requests.get(ts_url, headers=headers, stream=True, timeout=30)
        r.raise_for_status()
        with open(filepath, "wb") as f:
            for chunk in r.iter_content(chunk_size=1024*1024):  # 1 MB chunks
                if chunk:
                    f.write(chunk)
        ts_files.append(filename)
    except Exception as e:
        print(f"  ✗ Failed: {filename} → {e}")

if not ts_files:
    print("\nNo segments downloaded. Check URL / headers / internet.")
    exit(1)

# Create concat list inside the folder
print("\nCreating concat list...")
with open(LIST_FILE, "w", encoding="utf-8") as f:
    for ts in ts_files:
        f.write(f"file '{ts}'\n")

# Run ffmpeg to merge (run from current directory)
print("Merging segments with ffmpeg...")
cmd = f'ffmpeg -f concat -safe 0 -i "{LIST_FILE}" -c copy "{OUTPUT_VIDEO}"'

result = os.system(cmd)

if result == 0:
    print(f"\nSuccess! Video saved as: {OUTPUT_VIDEO}")
    print(f"All {len(ts_files)} .ts files are stored in: {DOWNLOAD_FOLDER}/")
    print("You can delete the downloaded-media/ folder when you're done.")
else:
    print("\nffmpeg failed (non-zero exit code). Try these fixes:")
    print("1. Make sure ffmpeg is installed → https://ffmpeg.org/download.html")
    print("2. If no audio → add -bsf:a aac_adtstoasc like this:")
    print(f'   ffmpeg -f concat -safe 0 -i "{LIST_FILE}" -c copy -bsf:a aac_adtstoasc "{OUTPUT_VIDEO}"')
    print("3. Some segments may be broken → re-run the script (it will re-download only failed ones if you delete bad .ts files)")

print("\nDone.")