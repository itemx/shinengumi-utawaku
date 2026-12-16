from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DATA_DIR = Path(__file__).parent.parent.parent / "data"


def _songs_dir(data_dir: Path = DATA_DIR) -> Path:
    d = data_dir / "songs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _channel_path(channel_id: str, data_dir: Path = DATA_DIR) -> Path:
    return _songs_dir(data_dir) / f"{channel_id}.json"


def _channels_path(data_dir: Path = DATA_DIR) -> Path:
    return data_dir / "channels.json"


def read_channel_data(channel_id: str, data_dir: Path = DATA_DIR) -> dict | None:
    path = _channel_path(channel_id, data_dir)
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_channel_data(data: dict, data_dir: Path = DATA_DIR) -> None:
    channel_id = data["channelId"]
    path = _channel_path(channel_id, data_dir)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def new_channel_data(channel_id: str, channel_name: str) -> dict:
    return {
        "channelId": channel_id,
        "channelName": channel_name,
        "lastFetched": datetime.now(timezone.utc).isoformat(),
        "videos": [],
    }


def merge_video(channel_data: dict, video: dict) -> dict:
    existing_videos: list[dict] = channel_data.get("videos", [])
    video_id = video["videoId"]

    incoming_songs: list[dict] = []
    seen_seconds: set[int] = set()
    for song in video.get("songs", []):
        if song["seconds"] in seen_seconds:
            continue
        seen_seconds.add(song["seconds"])
        incoming_songs.append(song)
    video["songs"] = incoming_songs

    for i, existing in enumerate(existing_videos):
        if existing["videoId"] == video_id:
            if video.get("title"):
                existing["title"] = video["title"]
            if not existing.get("publishedAt") and video.get("publishedAt"):
                existing["publishedAt"] = video["publishedAt"]
            new_type = video.get("type")
            if new_type and new_type != "stream":
                if existing.get("type") in (None, "", "stream"):
                    existing["type"] = new_type
            elif not existing.get("type") and new_type:
                existing["type"] = new_type
            new_sid = video.get("sourceCommentId", "")
            if new_sid and not existing.get("sourceCommentId"):
                existing["sourceCommentId"] = new_sid
            existing_seconds = {s["seconds"] for s in existing.get("songs", [])}
            for song in incoming_songs:
                if song["seconds"] not in existing_seconds:
                    existing["songs"].append(song)
            existing_videos[i] = existing
            channel_data["videos"] = existing_videos
            channel_data["lastFetched"] = datetime.now(timezone.utc).isoformat()
            return channel_data

    existing_videos.append(video)
    channel_data["videos"] = existing_videos
    channel_data["lastFetched"] = datetime.now(timezone.utc).isoformat()
    return channel_data


def get_existing_video_ids(channel_id: str, data_dir: Path = DATA_DIR) -> set[str]:
    data = read_channel_data(channel_id, data_dir)
    if data is None:
        return set()
    return {v["videoId"] for v in data.get("videos", [])}


def read_channels_registry(data_dir: Path = DATA_DIR) -> list[dict]:
    path = _channels_path(data_dir)
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_channels_registry(channels: list[dict], data_dir: Path = DATA_DIR) -> None:
    path = _channels_path(data_dir)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(channels, f, ensure_ascii=False, indent=2)


def find_channel(channel_id: str, data_dir: Path = DATA_DIR) -> dict | None:
    for ch in read_channels_registry(data_dir):
        if ch["channelId"] == channel_id:
            return ch
    return None


def upsert_channel(
    channel_id: str,
    name: str,
    data_dir: Path = DATA_DIR,
    **kwargs: Any,
) -> None:
    channels = read_channels_registry(data_dir)

    for ch in channels:
        if ch["channelId"] == channel_id:
            ch["name"] = name
            ch.update(kwargs)
            write_channels_registry(channels, data_dir)
            return

    entry: dict[str, Any] = {
        "channelId": channel_id,
        "name": name,
        "keywords": ["歌枠", "singing", "karaoke", "歌ってみた"],
    }
    entry.update(kwargs)
    channels.append(entry)
    write_channels_registry(channels, data_dir)
