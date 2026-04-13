#!/usr/bin/env python3
"""Telegram media downloader helpers and CLI.

This module supports:
- interactive CLI downloads
- programmatic login helpers for a local UI
- scanning a channel/group for photo/video messages
- downloading selected or all media items
"""

import argparse
import asyncio
import json
import mimetypes
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional, Union

from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError


DEFAULT_OUTPUT_DIR = Path("telegram_downloads")
DEFAULT_SESSION_PATH = Path("telegram_session") / "kisskh_dl"
API_CONFIG_NAME = "api_credentials.json"
FALLBACK_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%dT%H:%M",
    "%Y-%m-%dT%H:%M:%S",
    "%m/%d/%Y",
    "%m/%d/%Y %H:%M",
)
INVALID_FILENAME_CHARS = r'[\/\\:\*\?"<>\|\x00-\x1F]'
MESSAGE_URL_RE = re.compile(r"(?:https?://)?t\.me/(?P<chat>[^/\s]+)/(?P<message_id>\d+)")
DATE_ONLY_RE = re.compile(r"^(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})$")


def get_api_config_path(session_path: Union[Path, str] = DEFAULT_SESSION_PATH) -> Path:
    return Path(session_path).expanduser().parent / API_CONFIG_NAME


def sanitize_filename(name: str, fallback: str) -> str:
    cleaned = re.sub(INVALID_FILENAME_CHARS, "_", (name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return cleaned or fallback


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download video and photo messages from a Telegram group or channel.",
    )
    parser.add_argument(
        "links",
        nargs="*",
        help="Telegram post links. Example: https://t.me/channel_name/123",
    )
    parser.add_argument(
        "--chat",
        help="Chat username, invite link, or numeric id (for example @mychannel or https://t.me/mychannel).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Maximum number of matching media messages to download. Use 0 for no limit.",
    )
    parser.add_argument(
        "--scan-limit",
        type=int,
        default=0,
        help="Maximum number of messages to inspect. Use 0 for no limit.",
    )
    parser.add_argument(
        "--since",
        help="Only download messages on/after this ISO date, for example 2026-04-01 or 2026-04-01T12:30:00.",
    )
    parser.add_argument(
        "--until",
        help="Only download messages on/before this date, for example 2026-04-10 or 2026-04-10T23:59:00.",
    )
    parser.add_argument(
        "--out",
        default=str(DEFAULT_OUTPUT_DIR),
        help=f"Download directory. Default: {DEFAULT_OUTPUT_DIR}",
    )
    parser.add_argument(
        "--session",
        default=str(DEFAULT_SESSION_PATH),
        help=f"Telethon session path. Default: {DEFAULT_SESSION_PATH}",
    )
    parser.add_argument(
        "--reverse",
        action="store_true",
        help="Process messages from oldest to newest instead of newest to oldest.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite an existing file for the same message id.",
    )
    parser.add_argument(
        "--media",
        choices=["all", "video", "photo"],
        default="all",
        help="Media type filter. Default: all",
    )
    parser.add_argument(
        "--message-id",
        type=int,
        action="append",
        default=[],
        help="Specific Telegram message id to download. Repeat this option for multiple ids.",
    )
    parser.add_argument(
        "--message-url",
        action="append",
        default=[],
        help="Specific Telegram post URL to download. Repeat this option for multiple URLs.",
    )
    return parser.parse_args()


def parse_date_input(
    value: Optional[str],
    *,
    field_name: str,
    end_of_day: bool = False,
) -> Optional[datetime]:
    if not value:
        return None

    normalized = value.strip().replace("Z", "+00:00")
    is_date_only = bool(DATE_ONLY_RE.fullmatch(normalized))
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        parsed = None

    if parsed is None:
        for fmt in FALLBACK_DATE_FORMATS:
            try:
                parsed = datetime.strptime(normalized, fmt)
                break
            except ValueError:
                continue

    if parsed is None:
        raise RuntimeError(
            f"--{field_name} must look like 2026-01-01, 2026-01-01T00:00, or 01/01/2026"
        )

    if end_of_day and is_date_only:
        parsed = parsed.replace(hour=23, minute=59, second=59, microsecond=999999)

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def parse_since(value: Optional[str]) -> Optional[datetime]:
    return parse_date_input(value, field_name="since")


def parse_until(value: Optional[str]) -> Optional[datetime]:
    return parse_date_input(value, field_name="until", end_of_day=True)


def validate_date_window(
    since: Optional[datetime],
    until: Optional[datetime],
) -> None:
    if since and until and since > until:
        raise RuntimeError("The start date must be earlier than or equal to the end date.")


def load_saved_api_credentials(
    session_path: Union[Path, str] = DEFAULT_SESSION_PATH,
) -> tuple[str, str]:
    config_path = get_api_config_path(session_path)
    if not config_path.exists():
        return "", ""

    payload = json.loads(config_path.read_text(encoding="utf-8"))
    api_id = str(payload.get("api_id", "")).strip()
    api_hash = str(payload.get("api_hash", "")).strip()
    return api_id, api_hash


def save_api_credentials(
    api_id: str,
    api_hash: str,
    session_path: Union[Path, str] = DEFAULT_SESSION_PATH,
) -> Path:
    api_id = str(api_id).strip()
    api_hash = str(api_hash).strip()
    if not api_id or not api_hash:
        raise ValueError("Both api_id and api_hash are required.")

    config_path = get_api_config_path(session_path)
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(
        json.dumps({"api_id": api_id, "api_hash": api_hash}, indent=2),
        encoding="utf-8",
    )
    try:
        os.chmod(config_path, 0o600)
    except OSError:
        pass
    return config_path


def resolve_api_credentials(
    api_id: Optional[str] = None,
    api_hash: Optional[str] = None,
    session_path: Union[Path, str] = DEFAULT_SESSION_PATH,
    prompt_if_missing: bool = True,
    log: Callable[[str], None] = print,
) -> tuple[int, str]:
    resolved_id = str(api_id or os.getenv("TELEGRAM_API_ID", "")).strip()
    resolved_hash = str(api_hash or os.getenv("TELEGRAM_API_HASH", "")).strip()

    if not resolved_id or not resolved_hash:
        saved_id, saved_hash = load_saved_api_credentials(session_path)
        resolved_id = resolved_id or saved_id
        resolved_hash = resolved_hash or saved_hash

    if (not resolved_id or not resolved_hash) and prompt_if_missing:
        log("Telegram API credentials are required once.")
        log("Create them at https://my.telegram.org/apps")
        resolved_id = input("Telegram API ID: ").strip()
        resolved_hash = input("Telegram API Hash: ").strip()
        if resolved_id and resolved_hash:
            saved_path = save_api_credentials(resolved_id, resolved_hash, session_path)
            log(f"Saved Telegram API credentials to {saved_path}")

    if not resolved_id or not resolved_hash:
        raise RuntimeError(
            "Telegram API credentials are required. Create them at https://my.telegram.org/apps"
        )

    try:
        return int(resolved_id), resolved_hash
    except ValueError as exc:
        raise RuntimeError("Telegram API ID must be a number.") from exc


def normalize_message_date(value: Optional[datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def guess_extension(message, media_kind: str) -> str:
    mime_type = ""
    if getattr(message, "file", None):
        mime_type = getattr(message.file, "mime_type", "") or ""

    if media_kind == "photo":
        return ".jpg"

    if mime_type == "video/mp4":
        return ".mp4"
    if mime_type == "image/jpeg":
        return ".jpg"
    if mime_type == "image/png":
        return ".png"

    if mime_type:
        guessed = mimetypes.guess_extension(mime_type)
        if guessed:
            return guessed

    return ".mp4"


def get_media_kind(message) -> Optional[str]:
    if getattr(message, "photo", None):
        return "photo"

    if getattr(message, "video", None):
        return "video"

    document = getattr(message, "document", None)
    mime_type = getattr(document, "mime_type", "") or ""
    if mime_type.startswith("video/"):
        return "video"
    if mime_type.startswith("image/"):
        return "photo"
    return None


def get_chat_name(entity) -> str:
    return (
        getattr(entity, "title", None)
        or getattr(entity, "username", None)
        or str(getattr(entity, "id", "telegram_chat"))
    )


def get_message_caption(message) -> str:
    return (getattr(message, "message", "") or "").strip()


def get_message_file_name(message, media_kind: str) -> str:
    file_name = ""
    if getattr(message, "file", None):
        file_name = getattr(message.file, "name", "") or ""

    extension = Path(file_name).suffix or guess_extension(message, media_kind)
    fallback_name = f"message_{message.id}{extension}"
    return sanitize_filename(file_name, fallback_name)


def build_output_path(base_dir: Union[Path, str], chat_name: str, media_kind: str, message) -> Path:
    base_dir = Path(base_dir).expanduser()
    file_name = get_message_file_name(message, media_kind)
    timestamp = normalize_message_date(message.date) or datetime.now(timezone.utc)
    stamped_name = sanitize_filename(
        f"{timestamp.strftime('%Y%m%d_%H%M%S')}_msg{message.id}_{file_name}",
        file_name,
    )
    folder_name = "Videos" if media_kind == "video" else "Photos"
    return (
        base_dir
        / sanitize_filename(chat_name, "telegram_chat")
        / folder_name
        / stamped_name
    )


def progress_callback(label: str):
    last_percent = {"value": -1}

    def callback(current: int, total: int) -> None:
        if total <= 0:
            return

        percent = int((current * 100) / total)
        if percent == last_percent["value"]:
            return

        last_percent["value"] = percent
        print(
            f"\r{label}  {percent:3d}%  ({current / 1_000_000:.1f}/{total / 1_000_000:.1f} MB)",
            end="",
            flush=True,
        )
        if current >= total:
            print()

    return callback


def extract_targets_from_text(value: str) -> list[tuple[str, int]]:
    targets: list[tuple[str, int]] = []
    for match in MESSAGE_URL_RE.finditer((value or "").strip()):
        chat = match.group("chat")
        if chat == "c":
            raise RuntimeError(
                "Links in the form https://t.me/c/... are not supported by this simplified mode."
            )
        targets.append((chat, int(match.group("message_id"))))
    return targets


def prompt_for_links_if_needed(args: argparse.Namespace) -> None:
    has_explicit_target = bool(args.links or args.message_url or args.message_id or args.chat)
    if has_explicit_target or not sys.stdin.isatty():
        return

    raw_links = input("Paste Telegram post link(s): ").strip()
    if raw_links:
        args.links = [raw_links]


def collect_link_targets(args: argparse.Namespace) -> dict[str, list[int]]:
    grouped: dict[str, list[int]] = {}
    raw_values = list(args.links) + list(args.message_url)
    for raw_value in raw_values:
        matches = extract_targets_from_text(raw_value)
        if not matches:
            raise RuntimeError(f"No valid Telegram post link found in: {raw_value}")
        for chat, message_id in matches:
            grouped.setdefault(chat, []).append(message_id)

    if args.chat:
        grouped.setdefault(args.chat, [])
        grouped[args.chat].extend(args.message_id)

    return {
        chat: list(dict.fromkeys(message_ids))
        for chat, message_ids in grouped.items()
        if message_ids
    }


async def open_client(
    *,
    session_path: Union[Path, str] = DEFAULT_SESSION_PATH,
    api_id: Optional[str] = None,
    api_hash: Optional[str] = None,
    prompt_if_missing: bool = False,
    interactive_login: bool = False,
    log: Callable[[str], None] = print,
) -> TelegramClient:
    resolved_id, resolved_hash = resolve_api_credentials(
        api_id=api_id,
        api_hash=api_hash,
        session_path=session_path,
        prompt_if_missing=prompt_if_missing,
        log=log,
    )
    session_path = Path(session_path).expanduser()
    session_path.parent.mkdir(parents=True, exist_ok=True)

    client = TelegramClient(str(session_path), resolved_id, resolved_hash)
    if interactive_login:
        await client.start()
        return client

    await client.connect()
    return client


async def is_session_authorized(
    *,
    session_path: Union[Path, str] = DEFAULT_SESSION_PATH,
    api_id: Optional[str] = None,
    api_hash: Optional[str] = None,
) -> bool:
    client = await open_client(
        session_path=session_path,
        api_id=api_id,
        api_hash=api_hash,
        prompt_if_missing=False,
        interactive_login=False,
    )
    try:
        return await client.is_user_authorized()
    finally:
        await client.disconnect()


async def send_login_code(
    phone: str,
    *,
    session_path: Union[Path, str] = DEFAULT_SESSION_PATH,
    api_id: Optional[str] = None,
    api_hash: Optional[str] = None,
) -> dict:
    client = await open_client(
        session_path=session_path,
        api_id=api_id,
        api_hash=api_hash,
        prompt_if_missing=False,
        interactive_login=False,
    )
    try:
        if await client.is_user_authorized():
            return {"status": "authorized"}

        sent = await client.send_code_request(phone)
        return {
            "status": "code_sent",
            "phone": phone,
            "phone_code_hash": sent.phone_code_hash,
        }
    finally:
        await client.disconnect()


async def complete_login(
    phone: str,
    *,
    code: Optional[str] = None,
    password: Optional[str] = None,
    phone_code_hash: Optional[str] = None,
    session_path: Union[Path, str] = DEFAULT_SESSION_PATH,
    api_id: Optional[str] = None,
    api_hash: Optional[str] = None,
) -> dict:
    client = await open_client(
        session_path=session_path,
        api_id=api_id,
        api_hash=api_hash,
        prompt_if_missing=False,
        interactive_login=False,
    )
    try:
        if await client.is_user_authorized():
            return {"status": "authorized"}

        try:
            if password:
                await client.sign_in(password=password)
            else:
                await client.sign_in(
                    phone=phone,
                    code=code,
                    phone_code_hash=phone_code_hash,
                )
        except SessionPasswordNeededError:
            return {"status": "password_required"}

        return {"status": "authorized"}
    finally:
        await client.disconnect()


def should_skip_or_stop_for_date_window(
    message_date: Optional[datetime],
    since: Optional[datetime],
    until: Optional[datetime],
    reverse: bool,
) -> tuple[bool, bool, str]:
    if not message_date:
        return False, False, ""
    if not since and not until:
        return False, False, ""

    if reverse:
        if since and message_date < since:
            return True, False, "before_since"
        if until and message_date > until:
            return False, True, "after_until"
        return False, False, ""

    if until and message_date > until:
        return True, False, "after_until"
    if since and message_date < since:
        return False, True, "before_since"
    return False, False, ""


def serialize_message(
    output_dir: Union[Path, str],
    chat_name: str,
    message,
) -> Optional[dict]:
    media_kind = get_media_kind(message)
    if not media_kind:
        return None

    output_path = build_output_path(output_dir, chat_name, media_kind, message)
    date_value = normalize_message_date(message.date)
    return {
        "message_id": message.id,
        "media_kind": media_kind,
        "date": date_value.isoformat() if date_value else "",
        "file_name": get_message_file_name(message, media_kind),
        "caption": get_message_caption(message),
        "target_path": str(output_path),
    }


def build_scan_summary(items: list[dict]) -> dict:
    month_counts: dict[str, dict] = {}
    photo_count = 0
    video_count = 0

    for item in items:
        media_kind = item.get("media_kind", "")
        if media_kind == "photo":
            photo_count += 1
        elif media_kind == "video":
            video_count += 1

        date_value = str(item.get("date", "")).strip()
        month_key = date_value[:7] if len(date_value) >= 7 else "Unknown"
        bucket = month_counts.setdefault(
            month_key,
            {
                "month": month_key,
                "count": 0,
                "photo_count": 0,
                "video_count": 0,
            },
        )
        bucket["count"] += 1
        if media_kind == "photo":
            bucket["photo_count"] += 1
        elif media_kind == "video":
            bucket["video_count"] += 1

    month_ranking = sorted(
        month_counts.values(),
        key=lambda row: (-row["count"], row["month"]),
    )
    return {
        "total_items": len(items),
        "photo_count": photo_count,
        "video_count": video_count,
        "month_ranking": month_ranking,
    }


async def scan_chat_media(
    chat: str,
    *,
    output_dir: Union[Path, str] = DEFAULT_OUTPUT_DIR,
    session_path: Union[Path, str] = DEFAULT_SESSION_PATH,
    api_id: Optional[str] = None,
    api_hash: Optional[str] = None,
    media: str = "all",
    scan_limit: int = 0,
    since: Optional[datetime] = None,
    until: Optional[datetime] = None,
    reverse: bool = False,
    log: Optional[Callable[[str], None]] = None,
) -> dict:
    validate_date_window(since, until)
    client = await open_client(
        session_path=session_path,
        api_id=api_id,
        api_hash=api_hash,
        prompt_if_missing=False,
        interactive_login=False,
    )
    try:
        if not await client.is_user_authorized():
            raise RuntimeError("Telegram session is not logged in.")

        entity = await client.get_entity(chat)
        chat_name = get_chat_name(entity)
        items = []
        scanned = 0
        scan_log: list[str] = []

        def append_scan_log(line: str) -> None:
            scan_log.append(line)
            if log is not None:
                log(line)

        append_scan_log(f"Scanning {chat_name}")
        append_scan_log(f"Output folder: {Path(output_dir).expanduser()}")
        append_scan_log(f"Media filter: {media}")
        append_scan_log(f"Scan limit: {'all messages' if not scan_limit else scan_limit}")
        if since:
            append_scan_log(f"From date: {since.isoformat()}")
        if until:
            append_scan_log(f"To date: {until.isoformat()}")

        async for message in client.iter_messages(entity, reverse=reverse):
            if scan_limit and scanned >= scan_limit:
                append_scan_log(f"Reached scan limit at {scanned} messages.")
                break

            scanned += 1
            if scanned == 1 or scanned % 100 == 0:
                append_scan_log(f"Scanned {scanned} messages...")
            message_date = normalize_message_date(message.date)
            should_continue, should_break, reason = should_skip_or_stop_for_date_window(
                message_date,
                since,
                until,
                reverse,
            )
            if should_break:
                if reason == "before_since":
                    append_scan_log(
                        f"Stopped at message {message.id} because it is older than the selected start date."
                    )
                elif reason == "after_until":
                    append_scan_log(
                        f"Stopped at message {message.id} because it is newer than the selected end date."
                    )
                break
            if should_continue:
                continue

            item = serialize_message(output_dir, chat_name, message)
            if not item:
                continue
            if media != "all" and item["media_kind"] != media:
                continue
            items.append(item)
            append_scan_log(
                f"Found {item['media_kind']} #{item['message_id']}  {item['date']}  {item['file_name']}"
            )

        append_scan_log(
            f"Finished scan. Scanned {scanned} messages and found {len(items)} matching media items."
        )
        summary = build_scan_summary(items)
        return {
            "chat": chat,
            "chat_name": chat_name,
            "output_dir": str(Path(output_dir).expanduser()),
            "scanned": scanned,
            "matched": len(items),
            "items": items,
            "scan_log": scan_log,
            "summary": summary,
        }
    finally:
        await client.disconnect()


async def download_message(
    client: TelegramClient,
    message,
    *,
    output_dir: Union[Path, str],
    chat_name: str,
    media: str = "all",
    overwrite: bool = False,
    show_progress: bool = True,
    log: Callable[[str], None] = print,
) -> Optional[dict]:
    media_kind = get_media_kind(message)
    if not media_kind:
        log(f"Skipping message {message.id}: no photo/video found")
        return None

    if media != "all" and media_kind != media:
        log(f"Skipping message {message.id}: media type is {media_kind}, filter is {media}")
        return None

    target_path = build_output_path(output_dir, chat_name, media_kind, message)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    if target_path.exists() and not overwrite:
        log(f"Skipping existing file: {target_path}")
        return {
            "message_id": message.id,
            "media_kind": media_kind,
            "status": "existing",
            "path": str(target_path),
        }

    log(f"Downloading {media_kind} message {message.id} -> {target_path.name}")
    await client.download_media(
        message,
        file=str(target_path),
        progress_callback=progress_callback(target_path.name) if show_progress else None,
    )
    log(f"Saved: {target_path}")
    return {
        "message_id": message.id,
        "media_kind": media_kind,
        "status": "downloaded",
        "path": str(target_path),
    }


async def apply_download_throttle(
    handled_count: int,
    *,
    delay_seconds: float,
    pause_every: int,
    pause_seconds: float,
    log: Callable[[str], None] = print,
) -> None:
    if handled_count <= 0:
        return

    if delay_seconds > 0:
        log(f"Throttle: waiting {delay_seconds:.1f}s before the next item.")
        await asyncio.sleep(delay_seconds)

    if pause_every > 0 and handled_count % pause_every == 0 and pause_seconds > 0:
        log(
            f"Throttle: handled {handled_count} items, pausing for {pause_seconds:.1f}s."
        )
        await asyncio.sleep(pause_seconds)


async def download_specific_messages(
    chat: str,
    *,
    message_ids: list[int],
    output_dir: Union[Path, str] = DEFAULT_OUTPUT_DIR,
    session_path: Union[Path, str] = DEFAULT_SESSION_PATH,
    api_id: Optional[str] = None,
    api_hash: Optional[str] = None,
    media: str = "all",
    overwrite: bool = False,
    show_progress: bool = True,
    delay_seconds: float = 0.8,
    pause_every: int = 20,
    pause_seconds: float = 6.0,
    log: Callable[[str], None] = print,
) -> dict:
    client = await open_client(
        session_path=session_path,
        api_id=api_id,
        api_hash=api_hash,
        prompt_if_missing=False,
        interactive_login=False,
    )
    try:
        if not await client.is_user_authorized():
            raise RuntimeError("Telegram session is not logged in.")

        entity = await client.get_entity(chat)
        chat_name = get_chat_name(entity)
        results = []
        fetched_messages = await client.get_messages(entity, ids=message_ids)
        messages_by_id = {
            message.id: message
            for message in fetched_messages
            if message is not None
        }

        for message_id in message_ids:
            message = messages_by_id.get(message_id)
            if message is None:
                continue
            result = await download_message(
                client,
                message,
                output_dir=output_dir,
                chat_name=chat_name,
                media=media,
                overwrite=overwrite,
                show_progress=show_progress,
                log=log,
            )
            if result:
                results.append(result)
                await apply_download_throttle(
                    len(results),
                    delay_seconds=delay_seconds,
                    pause_every=pause_every,
                    pause_seconds=pause_seconds,
                    log=log,
                )

        return {
            "chat": chat,
            "chat_name": chat_name,
            "handled": len(results),
            "results": results,
        }
    finally:
        await client.disconnect()


async def download_chat_media(
    chat: str,
    *,
    output_dir: Union[Path, str] = DEFAULT_OUTPUT_DIR,
    session_path: Union[Path, str] = DEFAULT_SESSION_PATH,
    api_id: Optional[str] = None,
    api_hash: Optional[str] = None,
    media: str = "all",
    overwrite: bool = False,
    limit: int = 0,
    scan_limit: int = 0,
    since: Optional[datetime] = None,
    until: Optional[datetime] = None,
    reverse: bool = False,
    interactive_login: bool = False,
    show_progress: bool = True,
    delay_seconds: float = 0.8,
    pause_every: int = 20,
    pause_seconds: float = 6.0,
    log: Callable[[str], None] = print,
) -> dict:
    validate_date_window(since, until)
    client = await open_client(
        session_path=session_path,
        api_id=api_id,
        api_hash=api_hash,
        prompt_if_missing=interactive_login,
        interactive_login=interactive_login,
        log=log,
    )
    try:
        if not interactive_login and not await client.is_user_authorized():
            raise RuntimeError("Telegram session is not logged in.")

        entity = await client.get_entity(chat)
        chat_name = get_chat_name(entity)
        results = []
        scanned = 0

        log(f"Chat: {chat_name}")
        log(f"Output: {output_dir}")
        if since:
            log(f"From date: {since.isoformat()}")
        if until:
            log(f"To date: {until.isoformat()}")

        async for message in client.iter_messages(entity, reverse=reverse):
            if scan_limit and scanned >= scan_limit:
                break

            scanned += 1
            message_date = normalize_message_date(message.date)
            should_continue, should_break, _ = should_skip_or_stop_for_date_window(
                message_date,
                since,
                until,
                reverse,
            )
            if should_break:
                break
            if should_continue:
                continue

            result = await download_message(
                client,
                message,
                output_dir=output_dir,
                chat_name=chat_name,
                media=media,
                overwrite=overwrite,
                show_progress=show_progress,
                log=log,
            )
            if result:
                results.append(result)
                await apply_download_throttle(
                    len(results),
                    delay_seconds=delay_seconds,
                    pause_every=pause_every,
                    pause_seconds=pause_seconds,
                    log=log,
                )
            if limit and len(results) >= limit:
                break

        return {
            "chat": chat,
            "chat_name": chat_name,
            "scanned": scanned,
            "handled": len(results),
            "results": results,
        }
    finally:
        await client.disconnect()


async def download_link_targets(
    link_targets: dict[str, list[int]],
    *,
    output_dir: Union[Path, str] = DEFAULT_OUTPUT_DIR,
    session_path: Union[Path, str] = DEFAULT_SESSION_PATH,
    api_id: Optional[str] = None,
    api_hash: Optional[str] = None,
    media: str = "all",
    overwrite: bool = False,
    limit: int = 0,
    interactive_login: bool = False,
    show_progress: bool = True,
    delay_seconds: float = 0.8,
    pause_every: int = 20,
    pause_seconds: float = 6.0,
    log: Callable[[str], None] = print,
) -> dict:
    client = await open_client(
        session_path=session_path,
        api_id=api_id,
        api_hash=api_hash,
        prompt_if_missing=interactive_login,
        interactive_login=interactive_login,
        log=log,
    )
    try:
        if not interactive_login and not await client.is_user_authorized():
            raise RuntimeError("Telegram session is not logged in.")

        all_results = []
        scanned = 0

        log(f"Output: {output_dir}")
        for chat_ref, message_ids in link_targets.items():
            entity = await client.get_entity(chat_ref)
            chat_name = get_chat_name(entity)
            log(f"Chat: {chat_name}")
            log(f"Target messages: {', '.join(str(message_id) for message_id in message_ids)}")

            messages = await client.get_messages(entity, ids=message_ids)
            for message in messages:
                if message is None:
                    continue
                scanned += 1
                result = await download_message(
                    client,
                    message,
                    output_dir=output_dir,
                    chat_name=chat_name,
                    media=media,
                    overwrite=overwrite,
                    show_progress=show_progress,
                    log=log,
                )
                if result:
                    all_results.append(result)
                    await apply_download_throttle(
                        len(all_results),
                        delay_seconds=delay_seconds,
                        pause_every=pause_every,
                        pause_seconds=pause_seconds,
                        log=log,
                    )
                if limit and len(all_results) >= limit:
                    break
            if limit and len(all_results) >= limit:
                break

        return {
            "scanned": scanned,
            "handled": len(all_results),
            "results": all_results,
        }
    finally:
        await client.disconnect()


async def async_main(args: argparse.Namespace) -> None:
    since = parse_since(args.since)
    until = parse_until(args.until)
    validate_date_window(since, until)
    link_targets = collect_link_targets(args)

    if link_targets:
        result = await download_link_targets(
            link_targets,
            output_dir=args.out,
            session_path=args.session,
            media=args.media,
            overwrite=args.overwrite,
            limit=args.limit,
            interactive_login=True,
            show_progress=True,
        )
        print()
        print(
            f"Done. Scanned {result['scanned']} messages and handled {result['handled']} downloads."
        )
        return

    if not args.chat:
        raise SystemExit(
            "Provide Telegram post links, or use --chat to scan a full channel/group."
        )

    result = await download_chat_media(
        args.chat,
        output_dir=args.out,
        session_path=args.session,
        media=args.media,
        overwrite=args.overwrite,
        limit=args.limit,
        scan_limit=args.scan_limit,
        since=since,
        until=until,
        reverse=args.reverse,
        interactive_login=True,
        show_progress=True,
    )
    print()
    print(
        f"Done. Scanned {result['scanned']} messages and handled {result['handled']} downloads."
    )


def main() -> None:
    args = parse_args()
    prompt_for_links_if_needed(args)
    try:
        asyncio.run(async_main(args))
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
