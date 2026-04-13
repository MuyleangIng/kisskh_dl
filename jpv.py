import shutil
import subprocess


M3U8_URL = "https://t26.cdn2020.com/video/m3u8/2023/11/15/50aeadd1/index.m3u8"
OUTPUT_FILE = "jpv.mp4"
REFERER = "https://khanime.co/"
ORIGIN = "https://khanime.co"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


def main() -> None:
    ffmpeg_path = shutil.which("ffmpeg")
    if not ffmpeg_path:
        raise SystemExit("ffmpeg not found. Install it first.")

    headers = (
        f"Referer: {REFERER}\r\n"
        f"Origin: {ORIGIN}\r\n"
        f"User-Agent: {USER_AGENT}\r\n"
    )

    command = [
        ffmpeg_path,
        "-y",
        "-headers",
        headers,
        "-i",
        M3U8_URL,
        "-c",
        "copy",
        "-bsf:a",
        "aac_adtstoasc",
        OUTPUT_FILE,
    ]

    print(f"Downloading only this link: {M3U8_URL}")
    print(f"Saving to: {OUTPUT_FILE}")
    subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
