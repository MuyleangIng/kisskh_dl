import sys
import urllib.error
import urllib.request


VIDEO_URL = "https://rr13---sn-n3cgv5qc5oq-bh2d7.googlevideo.com/videoplayback?expire=1776035608&ei=l7bbaePrPOfB2O8Pjuu36Qo&ip=116.93.252.210&id=1dc6f9a25e02aa6b&itag=18&source=blogger&requiressl=yes&xpc=Egho7Zf3LnoBAQ==&cps=0&met=1776006807,&mh=hO&mm=31&mn=sn-n3cgv5qc5oq-bh2d7&ms=au&mv=m&mvi=13&pl=24&rms=au,au&susc=bl&svpuc=1&eaua=4FkrhQB4E18&mime=video/mp4&vprv=1&rqh=1&dur=480.792&lmt=1732179900381473&mt=1776006299&txp=1311224&sparams=expire,ei,ip,id,itag,source,requiressl,xpc,susc,svpuc,eaua,mime,vprv,rqh,dur,lmt&sig=AHEqNM4wRQIhAL6a4Yx95Tk9tbInmkwmQvFUqrtA2D8vh30cuaM4IKwhAiB0G7FunaO5r6ecnaOEBI4hzo76JaLEEUENhgafxmCVqg==&lsparams=cps,met,mh,mm,mn,ms,mv,mvi,pl,rms&lsig=APaTxxMwRAIgZWtNiDynS7GD0E22fpMlMSSyzcsWdyQngStcMKWQvyUCIEye7jWndddVhsciiVgaeNV4WV9fVHCJRaXl-XThdQi1&cpn=JsRryTT_CyhsK60v&c=WEB_EMBEDDED_PLAYER&cver=1.20260407.04.00"
OUTPUT_FILE = "googlevideo.mp4"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)
CHUNK_SIZE = 1024 * 1024


def main() -> None:
    request = urllib.request.Request(
        VIDEO_URL,
        headers={"User-Agent": USER_AGENT},
    )

    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            total_header = response.headers.get("Content-Length", "")
            total_size = int(total_header) if total_header.isdigit() else 0
            downloaded = 0

            with open(OUTPUT_FILE, "wb") as file_handle:
                while True:
                    chunk = response.read(CHUNK_SIZE)
                    if not chunk:
                        break

                    file_handle.write(chunk)
                    downloaded += len(chunk)

                    if total_size:
                        print(
                            f"\r{downloaded / 1_000_000:.1f} / "
                            f"{total_size / 1_000_000:.1f} MB",
                            end="",
                            flush=True,
                        )

        if total_size:
            print()
        print(f"Saved to {OUTPUT_FILE}")
    except urllib.error.HTTPError as error:
        raise SystemExit(
            f"HTTP {error.code}. This direct link may have expired."
        ) from error
    except urllib.error.URLError as error:
        raise SystemExit(f"Download failed: {error}") from error


if __name__ == "__main__":
    sys.exit(main())
