from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone

from googleapiclient.discovery import build

JST = timezone(timedelta(hours=9))


def to_jst(timestamp: str) -> str:
    if not timestamp:
        return ""
    return datetime.fromisoformat(timestamp.replace("Z", "+00:00")).astimezone(JST).isoformat()


def started_at_jst(item: dict) -> str:
    live = item.get("liveStreamingDetails", {})
    return to_jst(live.get("actualStartTime") or item.get("snippet", {}).get("publishedAt", ""))


def _is_short_duration(duration_iso: str) -> bool:
    if not duration_iso:
        return False
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", duration_iso)
    if not m:
        return False
    hours = int(m.group(1) or 0)
    minutes = int(m.group(2) or 0)
    seconds = int(m.group(3) or 0)
    total = hours * 3600 + minutes * 60 + seconds
    return total <= 60


class YouTubeClient:

    def __init__(self, api_key: str | None = None):
        key = api_key or os.environ.get("YOUTUBE_API_KEY", "")
        if not key:
            raise ValueError("未設定 YOUTUBE_API_KEY")
        self._service = build("youtube", "v3", developerKey=key)
        self._units = 0

    @property
    def units_consumed(self) -> int:
        return self._units

    def resolve_handle(self, handle: str) -> str:
        clean = handle.lstrip("@")
        resp = self._service.channels().list(
            part="id", forHandle=clean, maxResults=1
        ).execute()
        self._units += 1
        items = resp.get("items", [])
        if not items:
            raise ValueError(f"找不到頻道: @{clean}")
        return items[0]["id"]

    def get_channel_info(self, channel_id: str) -> dict:
        resp = self._service.channels().list(
            part="snippet", id=channel_id
        ).execute()
        self._units += 1
        items = resp.get("items", [])
        if not items:
            raise ValueError(f"找不到頻道: {channel_id}")
        snippet = items[0]["snippet"]
        return {
            "channelId": channel_id,
            "name": snippet.get("title", ""),
            "avatar": snippet.get("thumbnails", {}).get("default", {}).get("url", ""),
        }

    def get_video_info(self, video_id: str) -> dict:
        resp = self._service.videos().list(
            part="snippet,contentDetails,liveStreamingDetails,status", id=video_id
        ).execute()
        self._units += 1
        items = resp.get("items", [])
        if not items:
            raise ValueError(f"找不到影片: {video_id}")
        snippet = items[0]["snippet"]
        content = items[0].get("contentDetails", {})
        live = items[0].get("liveStreamingDetails", {})
        status = items[0].get("status", {})
        duration_iso = content.get("duration", "")
        broadcast = snippet.get("liveBroadcastContent", "none")
        return {
            "videoId": video_id,
            "channelId": snippet.get("channelId", ""),
            "title": snippet.get("title", ""),
            "publishedAt": started_at_jst(items[0]),
            "description": snippet.get("description", ""),
            "duration": duration_iso,
            "isShort": _is_short_duration(duration_iso),
            "isUpcoming": broadcast == "upcoming",
            "isLive": broadcast == "live",
            "privacyStatus": status.get("privacyStatus", "public"),
        }

    def search_singing_streams(
        self, channel_id: str, keywords: list[str] | None = None,
        published_after: str | None = None,
    ) -> list[str]:
        if keywords is None:
            keywords = ["歌枠", "singing", "karaoke", "歌ってみた"]

        query = " | ".join(keywords)
        video_ids: list[str] = []
        page_token = None

        while True:
            params = dict(
                part="id",
                channelId=channel_id,
                q=query,
                type="video",
                maxResults=50,
                order="date",
                pageToken=page_token,
            )
            if published_after:
                params["publishedAfter"] = published_after
            resp = self._service.search().list(**params).execute()
            self._units += 100

            for item in resp.get("items", []):
                vid = item.get("id", {}).get("videoId")
                if vid:
                    video_ids.append(vid)

            page_token = resp.get("nextPageToken")
            if not page_token:
                break

        return video_ids

    def get_playlist_items(self, playlist_id: str) -> list[str]:
        video_ids: list[str] = []
        page_token = None

        while True:
            resp = self._service.playlistItems().list(
                part="contentDetails",
                playlistId=playlist_id,
                maxResults=50,
                pageToken=page_token,
            ).execute()
            self._units += 1

            for item in resp.get("items", []):
                vid = item.get("contentDetails", {}).get("videoId")
                if vid:
                    video_ids.append(vid)

            page_token = resp.get("nextPageToken")
            if not page_token:
                break

        return video_ids

    def get_comments(self, video_id: str, max_results: int = 100) -> list[dict]:
        comments: list[dict] = []
        page_token = None
        fetched = 0

        while fetched < max_results:
            per_page = min(100, max_results - fetched)
            try:
                resp = self._service.commentThreads().list(
                    part="snippet",
                    videoId=video_id,
                    maxResults=per_page,
                    order="relevance",
                    pageToken=page_token,
                ).execute()
            except Exception:
                break
            self._units += 1

            items = resp.get("items", [])
            comments.extend(items)
            fetched += len(items)

            page_token = resp.get("nextPageToken")
            if not page_token or not items:
                break

        return comments

    def check_availability(self, video_ids: list[str]) -> dict[str, tuple[str, str]]:
        result: dict[str, tuple[str, str]] = {}
        for i in range(0, len(video_ids), 50):
            batch = video_ids[i:i + 50]
            resp = self._service.videos().list(
                part="status,snippet,liveStreamingDetails", id=",".join(batch)
            ).execute()
            self._units += 1
            found = {
                item["id"]: (item.get("status", {}).get("privacyStatus", "public"), started_at_jst(item))
                for item in resp.get("items", [])
            }
            for vid in batch:
                result[vid] = found.get(vid, ("unavailable", ""))
        return result
