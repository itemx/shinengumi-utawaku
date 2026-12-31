#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import requests

from scripts.lib.comment_parser import parse_comment
from scripts.lib.url_parser import _VIDEO_ID_RE
from scripts.lib.normalizer import load_aliases, normalize, load_known_songs, fill_missing_artist, split_bare_slash
from scripts.lib.data_store import (
    read_channel_data,
    write_channel_data,
    new_channel_data,
    merge_video,
    find_channel,
    DATA_DIR,
)


def fetch_issue(issue_number: int) -> dict:
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    token = os.environ.get("GITHUB_TOKEN", "")

    url = f"https://api.github.com/repos/{repo}/issues/{issue_number}"
    headers = {"Authorization": f"token {token}"} if token else {}
    resp = requests.get(url, headers=headers, timeout=30)
    resp.raise_for_status()
    return resp.json()


def parse_frontmatter(body: str) -> tuple[dict, str]:
    parts = body.split("---", 2)
    if len(parts) < 3:
        return {}, body

    fm_text = parts[1].strip()
    setlist_text = parts[2].strip()

    metadata: dict = {}
    for line in fm_text.split("\n"):
        line = line.strip()
        if ":" in line:
            key, val = line.split(":", 1)
            metadata[key.strip()] = val.strip()

    return metadata, setlist_text


def main():
    if len(sys.argv) < 2:
        print("用法: python scripts/ingest_issue.py <issue_number>")
        sys.exit(1)

    issue_number = int(sys.argv[1])
    print(f"處理 Issue #{issue_number}")

    issue = fetch_issue(issue_number)
    body = issue.get("body", "")
    print(f"  作者: {issue.get('user', {}).get('login', '')}")

    metadata, setlist_text = parse_frontmatter(body)
    video_id = metadata.get("video_id", "")
    video_title = metadata.get("video_title", "")

    if not _VIDEO_ID_RE.match(video_id):
        print(f"  ❌ video_id の形式が不正: {video_id!r}")
        sys.exit(1)

    print(f"  影片: {video_id}")

    vid_type = metadata.get("type", "stream")
    if vid_type not in ("stream", "cover", "original", "short"):
        print(f"  ❌ type が不正: {vid_type!r}")
        sys.exit(1)
    if vid_type in ("cover", "original", "short"):
        min_songs = 1
        songs = parse_comment(setlist_text, min_songs=1, skip_zero=False, filter_chatter=False)
    else:
        min_songs = 1 if metadata.get("source") == "manual" else 3
        songs = parse_comment(setlist_text, min_songs=min_songs)
    if songs is None:
        found = parse_comment(setlist_text, min_songs=1, filter_chatter=False) or []
        print(
            f"  ❌ 無法解析セトリ: 取得 {len(found)} 曲、需要至少 {min_songs} 曲。"
            "請確認每行格式為「時間 曲名 / 歌手」，時間後面要有半形空白。"
        )
        sys.exit(1)

    print(f"  解析: {len(songs)} 曲")

    aliases = load_aliases(DATA_DIR / "aliases.json")
    known = load_known_songs(DATA_DIR / "known_songs.json")

    song_entries = []
    for s in songs:
        nr = normalize(s.title_raw, s.artist_raw, aliases)
        title, artist = split_bare_slash(nr.title, nr.artist, known, aliases)
        artist = fill_missing_artist(title, artist, known)
        song_entries.append({
            "timestamp": s.timestamp,
            "seconds": s.seconds,
            "title": title,
            "titleRaw": s.title_raw,
            "artist": artist,
            "artistRaw": s.artist_raw,
            "url": f"https://youtu.be/{video_id}?t={s.seconds}",
        })

    channels = json.loads((DATA_DIR / "channels.json").read_text(encoding="utf-8"))
    channel_id = metadata.get("channel_id", "")
    if channel_id and channel_id not in {c["channelId"] for c in channels}:
        print(f"  ❌ 未登録の channel_id: {channel_id!r}")
        sys.exit(1)

    if not channel_id and len(channels) == 1:
        channel_id = channels[0]["channelId"]

    if not channel_id:
        title_lower = video_title.lower()
        for ch in channels:
            ch_name = ch.get("name", "")
            parts = ch_name.split()
            for part in parts:
                if len(part) >= 3 and part.lower() in title_lower:
                    channel_id = ch["channelId"]
                    print(f"  ℹ 從影片標題比對到頻道: {ch_name}")
                    break
            if channel_id:
                break

    if not channel_id:
        print("  ❌ 無法判斷頻道")
        sys.exit(1)

    ch_data = read_channel_data(channel_id)
    if ch_data is None:
        ch_info = find_channel(channel_id)
        name = ch_info["name"] if ch_info else channel_id
        ch_data = new_channel_data(channel_id, name)

    existing_ids = {v["videoId"] for v in ch_data.get("videos", [])}
    if video_id in existing_ids:
        existing_video = next(v for v in ch_data["videos"] if v["videoId"] == video_id)
        existing_songs = len(existing_video.get("songs", []))
        print(f"  ⚠ 此影片已收錄 ({existing_songs} 曲)")

    published_at = ""
    yt_api_key = os.environ.get("YOUTUBE_API_KEY", "")
    if yt_api_key:
        info = None
        try:
            from scripts.lib.youtube_api import YouTubeClient
            info = YouTubeClient(yt_api_key).get_video_info(video_id)
        except Exception as e:
            print(f"  ⚠ 無法取得影片資訊: {type(e).__name__}")
        if info:
            if info["channelId"] != channel_id:
                print(f"  ❌ 影片 {video_id} 不屬於頻道 {channel_id}，請確認網址是否貼錯")
                sys.exit(1)
            published_at = info.get("publishedAt", "")
            video_title = info.get("title") or video_title
            print(f"  📅 發布日期: {published_at}")

    video_entry = {
        "videoId": video_id,
        "title": video_title,
        "publishedAt": published_at,
        "songs": song_entries,
        "sourceCommentId": f"issue#{issue_number}",
        "type": vid_type,
    }

    merge_video(ch_data, video_entry)
    write_channel_data(ch_data)

    print(f"  ✓ 已寫入 {channel_id}.json: {len(song_entries)} 曲")

    unmatched = [s["title"] for s in song_entries if not s["artist"]]
    if unmatched:
        print(f"  ⚠ 歌手未匹配 {len(unmatched)} 曲: " + "、".join(unmatched))


if __name__ == "__main__":
    main()
