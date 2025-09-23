#!/usr/bin/env python3
"""
Simple TikTok User Video Downloader
Downloads videos from a specific TikTok user using yt-dlp
"""

import os
import subprocess
import sys
from pathlib import Path

def download_tiktok_user_videos(username, max_videos=10):
    """
    Download videos from a TikTok user
    
    Args:
        username: TikTok username (with or without @)
        max_videos: Maximum number of videos to download
    """
    
    # Clean username (remove @ if present)
    username = username.replace('@', '').strip()
    
    if not username:
        print("❌ Please provide a valid username")
        return False
    
    # Create download directory
    download_dir = Path("tiktok_downloads") / username
    download_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"🎵 Downloading videos from @{username}")
    print(f"📁 Download directory: {download_dir}")
    print(f"📊 Max videos: {max_videos}")
    print("-" * 50)
    
    # TikTok user URL
    user_url = f"https://www.tiktok.com/@{username}"
    
    try:
        # yt-dlp command to download videos
        cmd = [
            'yt-dlp',
            '--output', str(download_dir / '%(upload_date)s_%(title)s.%(ext)s'),
            '--format', 'best[height<=720]/best',  # Prefer 720p or best available
            '--playlist-end', str(max_videos),  # Limit number of videos
            '--write-info-json',  # Save video metadata
            '--embed-thumbnail',  # Embed thumbnail in video
            user_url
        ]
        
        print("🚀 Starting download...")
        print("⏳ This may take a while depending on the number of videos...")
        
        # Run the command
        result = subprocess.run(cmd, check=True)
        
        print("✅ Download completed successfully!")
        print(f"📁 Videos saved to: {download_dir}")
        
        # List downloaded files
        video_files = list(download_dir.glob("*.mp4"))
        if video_files:
            print(f"📹 Downloaded {len(video_files)} videos:")
            for video_file in video_files[:5]:  # Show first 5
                print(f"   • {video_file.name}")
            if len(video_files) > 5:
                print(f"   ... and {len(video_files) - 5} more")
        
        return True
        
    except subprocess.CalledProcessError as e:
        print(f"❌ Download failed with error code {e.returncode}")
        print("💡 Possible issues:")
        print("   • User account might be private")
        print("   • Network connection problems")
        print("   • Username might not exist")
        return False
        
    except FileNotFoundError:
        print("❌ yt-dlp not found!")
        print("📦 Please install yt-dlp first:")
        print("   pip install yt-dlp")
        print("   or")
        print("   pip3 install yt-dlp")
        return False

def check_dependencies():
    """Check if required tools are installed"""
    try:
        result = subprocess.run(['yt-dlp', '--version'], 
                              capture_output=True, text=True, check=True)
        print(f"✅ yt-dlp version: {result.stdout.strip()}")
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        print("❌ yt-dlp is not installed or not working")
        print("📦 Install it with: pip install yt-dlp")
        return False

def main():
    print("🎵 Simple TikTok User Video Downloader")
    print("=" * 50)
    
    # Check dependencies
    if not check_dependencies():
        sys.exit(1)
    
    # Get username from user
    username = input("Enter TikTok username (e.g., chatsparrow): ").strip()
    
    if not username:
        print("❌ No username provided")
        sys.exit(1)
    
    # Get number of videos to download
    try:
        max_videos = input("How many videos to download? (default: 10): ").strip()
        max_videos = int(max_videos) if max_videos else 10
        max_videos = max(1, min(max_videos, 50))  # Limit between 1-50
    except ValueError:
        max_videos = 10
    
    # Download videos
    success = download_tiktok_user_videos(username, max_videos)
    
    if success:
        print("\n🎉 All done! Enjoy your downloaded videos!")
    else:
        print("\n😞 Download failed. Please check the error messages above.")

if __name__ == "__main__":
    main()