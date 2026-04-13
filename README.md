# Telegram Media Desk

Simple local tools for scanning Telegram channels or groups and downloading photos or videos with a small web UI.

## Main Files

- `telegram_ui.py`: local Flask UI for login, scanning, filtering, and downloads
- `telegram_downloader.py`: Telegram download engine and CLI
- `requirements.txt`: Python dependencies

## Requirements

- Python 3.9 or newer
- A Telegram `API ID` and `API Hash`
- A Telegram account that can access the target chat

Create your Telegram API credentials here:

- `https://my.telegram.org/apps`

## Install

If the repo is already on your machine, start in the project folder:

```bash
cd /Users/ingmuyleang/kisskh_dl
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

## Run The UI

```bash
cd /Users/ingmuyleang/kisskh_dl
source .venv/bin/activate
python telegram_ui.py --host 127.0.0.1 --port 5080
```

Open:

```text
http://127.0.0.1:5080
```

## First Login

1. Paste your Telegram `API ID` and `API Hash`.
2. Click `Save Credentials`.
3. Enter your phone number.
4. Click `Send Login Code`.
5. Enter the code from Telegram.
6. If your account uses 2FA, enter the password too.
7. Click `Verify Login`.

The local session is stored under `telegram_session/`.

## How To Use The UI

1. Enter a Telegram channel or group.
   Examples: `@channel_name` or `https://t.me/channel_name`
2. Pick a download folder.
3. Set `From Date` and `To Date` if needed.
4. Click `Refresh Media List`.
5. Use `From Item` and `To Item` if you only want part of the visible list.
6. Pick one of:
   - `Download From-To`
   - `Download Selected`
   - `Download All Listed`

Live logs appear:

- in the page itself
- in the browser developer console

## Date Range Example

To scan media from January 1, 2026 through January 10, 2026:

- `From Date`: `2026-01-01`
- `To Date`: `2026-01-10`

If you type only a date for `To Date`, the app treats it as the end of that day.

## Slow Download Settings

Use these fields to reduce speed and lower the chance of Telegram throttling:

- `Delay Each`: wait between downloaded items
- `Pause Every`: pause after this many handled items
- `Pause Time`: how long that pause lasts

Safe starting example:

- `Delay Each`: `1.5`
- `Pause Every`: `10`
- `Pause Time`: `8`

## CLI Example

You can also use the downloader without the UI:

```bash
cd /Users/ingmuyleang/kisskh_dl
source .venv/bin/activate
python telegram_downloader.py \
  --chat @channel_name \
  --since 2026-01-01 \
  --until 2026-01-10 \
  --media all \
  --out telegram_downloads
```

## Troubleshooting

If `flask` or `telethon` cannot be imported:

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
```

If the UI does not open, make sure the server is running and then visit:

```text
http://127.0.0.1:5080
```

If Telegram login fails, verify:

- your `API ID` and `API Hash` are correct
- your phone number is in international format
- your account has access to the target chat

## Git Ignore

The included `.gitignore` skips:

- virtual environments
- Telegram session files
- downloaded media
- caches and logs
- local output folders
