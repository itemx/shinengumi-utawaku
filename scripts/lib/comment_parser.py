from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class SongEntry:
    timestamp: str
    seconds: int
    title_raw: str
    artist_raw: str


_TIMESTAMP_LINE_RE = re.compile(
    r"^\s*(\d{1,2}:\d{2}(?::\d{2})?)\s+(.+)$", re.MULTILINE
)

_RANGE_TIMESTAMP_RE = re.compile(
    r"^\s*(\d{1,2}:\d{2}(?::\d{2})?)\s*[-~～]\s*\d{1,2}:\d{2}(?::\d{2})?\s+(.+)$",
    re.MULTILINE,
)

_NUMBERING_RE = re.compile(r"^(?:\d{1,3}[\.\)](?!\d)\s*|0\d\s+)")

_DECORATION_RE = re.compile(r"[🎵🎶🎤🎸🎹🎼🎧♪♫✦✧●◉◆◇▶►▸▹⏰🔴💜❤️🩵🩷💛💚🧡🤍🖤💙]+")
_STAR_DECORATION_RE = re.compile(
    r"(?:[★☆]{2,}|(?<=^)[★☆]\s+|\s+[★☆](?=$))",
    re.MULTILINE,
)
_HASHTAG_LINE_RE = re.compile(r"^\s*#\S+", re.MULTILINE)

_SEPARATORS = [" / ", " ／ ", " - ", " − ", " ー "]

_SKIP_TITLES = {
    "スタート", "start", "START", "エンディング", "ending", "ENDING",
    "ED", "OP", "オープニング", "opening", "雑談", "トーク",
    "休憩", "break", "開始", "終了", "配信開始", "配信終了",
    "おまけ", "アンコール前MC",
    "オープニングトーク", "エンディングトーク", "MC",
    "はじまり", "始まり",
    "声入り", "開幕", "開演", "閉幕", "前説", "待機",
    "おしゃべり", "フリートーク", "free talk", "Free Talk",
}

_MARKER_NOISE_RE = re.compile(r"\s*[(（][^()（）]*[)）]|[^\w\s]+", re.UNICODE)

_PRACTICE_PREFIX_RE = re.compile(r"^歌練習\s*(?:[(（]Practice[)）])?\s*", re.IGNORECASE)

_MD_TIMESTAMP_LINK_RE = re.compile(r"\[(\d{1,2}:\d{2}(?::\d{2})?)\]\([^)\s]*\)")

_TRANSLATION_PAREN_RE = re.compile(
    r"\s*[(（]([^()（）\u3040-\u30FF\u3400-\u9FFF]*\s[/／]\s[^()（）\u3040-\u30FF\u3400-\u9FFF]*)[)）]\s*$"
)

_VER_ANNOTATION_RE = re.compile(
    r"^(?:[\wぁ-んァ-ヶ・]+\s*)*"
    r"(?:piano|acoustic|ピアノ|弾き語り|full|short|original|アカペラ|a\s*cappella)?"
    r"\s*ver\.?$",
    re.IGNORECASE,
)

_TALK_PATTERNS = re.compile(
    r"(?:の話$|の件|トーク|について|という話|タンク|変更|買おう|休みたい|リアクション|募集|告知|発表|思い出$|ミス)",
)


def _is_likely_song(title: str, has_artist: bool = True) -> bool:
    stripped = title.strip()
    if stripped in _SKIP_TITLES or _MARKER_NOISE_RE.sub("", stripped).strip() in _SKIP_TITLES:
        return False
    if _TALK_PATTERNS.search(stripped):
        return False

    if has_artist:
        if len(re.sub(r"\s*[(（][\x20-\x7E]+[)）]\s*$", "", stripped)) > 50:
            return False
    else:
        if len(stripped) > 20:
            return False
        if re.search(r"[、。！？…!?]", stripped):
            return False
        hiragana_count = len(re.findall(r"[\u3040-\u309F]", stripped))
        if hiragana_count > len(stripped) * 0.6 and len(stripped) > 8:
            return False

    return True


def timestamp_to_seconds(ts: str) -> int:
    parts = ts.split(":")
    if len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
    elif len(parts) == 2:
        return int(parts[0]) * 60 + int(parts[1])
    return 0


_PREFIX_RE = re.compile(
    r"^(?:アンコール|encore|Encore|EN)[：:\s]+\s*", re.IGNORECASE
)


def _split_title_artist(text: str) -> tuple[str, str]:
    text = text.strip()

    text = _PREFIX_RE.sub("", text).strip()

    bracket_match = re.match(r"[「『](.+?)[」』]\s*[/／\-]?\s*(.+)?", text)
    if bracket_match:
        title = bracket_match.group(1).strip()
        artist = (bracket_match.group(2) or "").strip()
        return title, artist

    for sep in _SEPARATORS:
        if sep == " ー " and text.rstrip().endswith("ー"):
            continue
        idx = text.rfind(sep)
        if idx >= 0:
            return text[:idx].strip(), text[idx + len(sep):].strip()

    loose_match = re.search(r"(.+)\s*[/／]\s+(.+)", text)
    if loose_match:
        return loose_match.group(1).strip(), loose_match.group(2).strip()

    tight_match = re.search(r"(.+)\s[/／](\S.*)", text)
    if tight_match:
        return tight_match.group(1).strip(), tight_match.group(2).strip()

    return text, ""


_JP_CHARS_RE = re.compile(r"[぀-ヿ㐀-鿿]")


def _dedupe_by_timestamp(songs: list[SongEntry]) -> list[SongEntry]:
    def jp_score(s: SongEntry) -> int:
        return bool(_JP_CHARS_RE.search(s.title_raw + (s.artist_raw or "")))

    kept: dict[int, SongEntry] = {}
    out: list[SongEntry] = []
    for s in songs:
        if s.seconds == 0:
            out.append(s)
            continue
        prev = kept.get(s.seconds)
        if prev is None:
            kept[s.seconds] = s
            out.append(s)
        elif jp_score(s) > jp_score(prev):
            out[out.index(prev)] = s
            kept[s.seconds] = s
    return out


def parse_comment(
    text: str, min_songs: int = 3, skip_zero: bool = True,
    filter_chatter: bool = True,
) -> list[SongEntry] | None:
    if not text:
        return None

    text = _MD_TIMESTAMP_LINK_RE.sub(r"\1", text)

    cleaned = _HASHTAG_LINE_RE.sub("", text)

    cleaned = _DECORATION_RE.sub("", cleaned)
    cleaned = _STAR_DECORATION_RE.sub(" ", cleaned)

    range_matches = _RANGE_TIMESTAMP_RE.findall(cleaned)
    plain_matches = _TIMESTAMP_LINE_RE.findall(cleaned)
    matches = range_matches if len(range_matches) >= len(plain_matches) * 0.5 and len(range_matches) >= 3 else plain_matches

    if not matches:
        return None

    songs: list[SongEntry] = []
    for ts_str, rest in matches:
        seconds = timestamp_to_seconds(ts_str)

        if skip_zero and seconds == 0:
            continue

        rest = rest.strip()

        rest = _NUMBERING_RE.sub("", rest).strip()

        rest = _TRANSLATION_PAREN_RE.sub("", rest).strip()
        rest = _PRACTICE_PREFIX_RE.sub("", rest).strip()

        title, artist = _split_title_artist(rest)

        if artist and _VER_ANNOTATION_RE.match(artist.strip()):
            artist = ""

        if not title:
            continue

        if filter_chatter and not _is_likely_song(title, has_artist=bool(artist)):
            continue

        songs.append(SongEntry(
            timestamp=ts_str,
            seconds=seconds,
            title_raw=title,
            artist_raw=artist,
        ))

    songs = _dedupe_by_timestamp(songs)

    if len(songs) < min_songs:
        return None

    return songs


def pick_best_comment_with_owner(
    comments: list[dict], channel_owner_id: str = ""
) -> list[SongEntry] | None:
    best_songs: list[SongEntry] | None = None
    best_score = -1

    for comment in comments:
        snippet = comment.get("snippet", {}).get("topLevelComment", {}).get("snippet", {})
        text = snippet.get("textOriginal", "")
        like_count = snippet.get("likeCount", 0)
        author_channel = snippet.get("authorChannelId", {}).get("value", "")

        songs = parse_comment(text)
        if songs is None:
            continue

        score = len(songs) * 2 + like_count
        if channel_owner_id and author_channel == channel_owner_id:
            score += 10

        if score > best_score:
            best_score = score
            best_songs = songs

    return best_songs
