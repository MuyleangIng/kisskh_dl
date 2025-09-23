import yt_dlp
import sys

def download_youtube_video():
    url = input("Enter the YouTube video URL: ").strip()
    
    try:
        # yt-dlp options for info extraction
        ydl_opts_info = {
            'quiet': True,
            'no_warnings': True,
            'cookiefile': None,  # Auto-use browser cookies if needed
        }
        with yt_dlp.YoutubeDL(ydl_opts_info) as ydl:
            info = ydl.extract_info(url, download=False)
            print(f"\nVideo Title: {info.get('title', 'Unknown')}")
            
            # Filter MP4 formats with resolution
            formats = [f for f in info['formats'] 
                      if f.get('ext') == 'mp4' and f.get('height') and f.get('vcodec') != 'none']
            
            # Remove duplicates based on format_id and sort by height
            seen_format_ids = set()
            unique_formats = []
            for fmt in formats:
                if fmt['format_id'] not in seen_format_ids:
                    seen_format_ids.add(fmt['format_id'])
                    unique_formats.append(fmt)
            
            formats = sorted(unique_formats, key=lambda x: x.get('height', 0), reverse=True)
            
            if not formats:
                print("No MP4 video formats found. The video may be restricted or unavailable.")
                return
            
            # Display resolutions (dropdown-like)
            print("\nAvailable resolutions:")
            for i, fmt in enumerate(formats, 1):
                height = fmt.get('height', 'Unknown')
                fps = fmt.get('fps', 'Unknown')
                print(f"{i}. {height}p at {fps}fps (Format ID: {fmt['format_id']})")
            
            # User choice
            try:
                choice = int(input("\nEnter the number of your preferred resolution: ")) - 1
                if choice < 0 or choice >= len(formats):
                    print("Invalid choice. Exiting.")
                    return
            except ValueError:
                print("Invalid input. Please enter a number. Exiting.")
                return
            
            selected_fmt = formats[choice]
            selected_id = selected_fmt['format_id']
            print(f"\nSelected: {selected_fmt.get('height', 'Unknown')}p")
            
            # Download options
            ydl_opts = {
                'format': f'{selected_id}+bestaudio[ext=m4a]/best[ext=mp4]/best',
                'merge_output_format': 'mp4',
                'outtmpl': '%(title)s.%(ext)s',
            }
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                print("Downloading... Please wait.")
                ydl.download([url])
                print(f"Download completed! Saved as {info.get('title', 'video')}.mp4")
                
    except yt_dlp.utils.DownloadError as e:
        print(f"Download error: {e}")
        print("Possible causes: Invalid URL, video unavailable, or region-restricted.")
        print("Try: (1) Check URL, (2) Use --cookies-from-browser safari, (3) Update yt-dlp.")
    except Exception as e:
        print(f"An error occurred: {e}")
        print("Ensure FFmpeg is installed (`brew install ffmpeg`) and yt-dlp is updated (`pip install --upgrade yt-dlp`).")

if __name__ == "__main__":
    download_youtube_video()