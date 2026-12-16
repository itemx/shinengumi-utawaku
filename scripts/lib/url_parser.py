from __future__ import annotations

import re
from typing import NamedTuple
from urllib.parse import urlparse, parse_qs


class UrlParseResult(NamedTuple):
    type: str
    id: str


_VIDEO_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{11}$")


def parse(url_or_id: str) -> UrlParseResult:
    text = url_or_id.strip()
    if not text:
        raise ValueError("空字串")

    parsed = urlparse(text)
    if parsed.scheme in ("http", "https"):
        return _parse_url(parsed)

    return _parse_bare(text)


def _parse_url(parsed) -> UrlParseResult:
    host = (parsed.hostname or "").lower().replace("www.", "")
    path = parsed.path.rstrip("/")
    qs = parse_qs(parsed.query)

    if host not in ("youtube.com", "youtu.be", "m.youtube.com", "music.youtube.com"):
        raise ValueError(f"非 YouTube 網域: {host}")

    if host == "youtu.be":
        video_id = path.lstrip("/").split("/")[0]
        if _VIDEO_ID_RE.match(video_id):
            return UrlParseResult("video", video_id)
        raise ValueError(f"無效的 youtu.be 影片 ID: {video_id}")

    if path == "/watch" and "v" in qs:
        video_id = qs["v"][0]
        if _VIDEO_ID_RE.match(video_id):
            return UrlParseResult("video", video_id)
        raise ValueError(f"無效的影片 ID: {video_id}")

    if path.startswith("/live/"):
        video_id = path.split("/")[2]
        if _VIDEO_ID_RE.match(video_id):
            return UrlParseResult("video", video_id)
        raise ValueError(f"無效的 live 影片 ID: {video_id}")

    if path.startswith("/shorts/"):
        video_id = path.split("/")[2]
        if _VIDEO_ID_RE.match(video_id):
            return UrlParseResult("video", video_id)
        raise ValueError(f"無效的 shorts 影片 ID: {video_id}")

    if path == "/playlist" and "list" in qs:
        return UrlParseResult("playlist", qs["list"][0])

    if path.startswith("/channel/"):
        channel_id = path.split("/")[2]
        return UrlParseResult("channel", channel_id)

    if path.startswith("/@"):
        handle = path.split("/")[1]
        return UrlParseResult("channel", handle)

    if path.startswith("/c/"):
        custom = path.split("/")[2]
        return UrlParseResult("channel", f"@{custom}")

    raise ValueError(f"無法辨識的 YouTube URL 路徑: {path}")


def _parse_bare(text: str) -> UrlParseResult:
    if text.startswith("@"):
        return UrlParseResult("channel", text)

    if text.startswith("UC") and len(text) == 24:
        return UrlParseResult("channel", text)

    if text.startswith("PL"):
        return UrlParseResult("playlist", text)

    if text.startswith("UU") and len(text) == 24:
        return UrlParseResult("playlist", text)

    if _VIDEO_ID_RE.match(text):
        return UrlParseResult("video", text)

    raise ValueError(f"無法辨識的 ID 格式: {text}")
