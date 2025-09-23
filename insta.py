# insta_link_downloader.py
import instaloader
import os
import re

# Always save into "instagram/" folder
BASE_DIR = "instagram"
os.makedirs(BASE_DIR, exist_ok=True)

def download_from_link(url):
    # Extract shortcode from any Instagram URL
    match = re.search(r"/(p|reel|tv)/([A-Za-z0-9_-]+)/", url)
    if not match:
        print("❌ Could not find shortcode in URL")
        return

    shortcode = match.group(2)

    L = instaloader.Instaloader(
        dirname_pattern=os.path.join(BASE_DIR, "{target}"),
        quiet=False
    )

    try:
        post = instaloader.Post.from_shortcode(L.context, shortcode)
        L.download_post(post, target=shortcode)
        print(f"✅ Downloaded into {BASE_DIR}/{shortcode}/")
    except Exception as e:
        print("❌ Error:", e)

if __name__ == "__main__":
    url = input("Paste Instagram post/reel URL: ").strip()
    download_from_link(url)
