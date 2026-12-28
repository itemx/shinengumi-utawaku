from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path


@dataclass
class NormalizeResult:
    title: str
    artist: str
    matched: bool


_TAIL_ANNOTATION_RE = re.compile(
    r"\s*[\(（]"
    r"(?:cover|カバー|short\s*ver\.?|short|acoustic|弾き語り\s*ver\.?|piano\s*ver\.?|ピアノ|"
    r"full|フル|original\s*ver\.?|THE FIRST TAKE|[A-Z]+ [Vv]er\.?|"
    r"M@STER\s*VERSION|long\s*ver[:\.]?|[A-Z]{2,}\s+ver\.?|"
    r"アカペラ\??|a\s*cappella\??|"
    r"一部|[一1１]番(?:のみ|だけ)|サビ(?:のみ|だけ)|ワンコーラス|"
    r"[^()（）]*(?<![A-Za-z])[Vv]er\.?|"
    r".+\s+[Cc]over)"
    r"[\)）]\s*$",
    re.IGNORECASE,
)

_DASH_VER_RE = re.compile(
    r"\s*[-–—~〜]\s*(?:[\w\s]*?\s+)?(?:Piano|Acoustic|弾き語り|ピアノ|original|final)\s*Ver\.?\s*[-–—~〜]?\s*$",
    re.IGNORECASE,
)

_DASH_FIRST_TAKE_RE = re.compile(r"\s*[-–—]\s*(?:From\s+)?THE FIRST TAKE\s*$", re.IGNORECASE)

_TILDE_VER_RE = re.compile(r"\s*[~〜][^~〜]*?(?<![A-Za-z])Ver\.?\s*[~〜]\s*$", re.IGNORECASE)

_BRACKET_VER_RE = re.compile(
    r"\s*\[(?:[\w\s]*?\s+)?(?:Piano|Acoustic|弾き語り|ピアノ|original)\s*Ver\.?\]\s*$",
    re.IGNORECASE,
)

_SPACE_VER_RE = re.compile(
    r"\s+(?:Piano|Acoustic|弾き語り|ピアノ)\s+Ver\.?\s*$",
    re.IGNORECASE,
)

_MEDIA_SOURCE_RE = re.compile(
    r"\s*[\(（](?:"
    r"(?:TVアニメ|TV|アニメ|映画|劇場版|ゲーム).+?"
    r"|.+?\s+(?:OP|ED|挿入歌|主題歌)"
    r"|ウタ\s+from\s+.+?"
    r")[\)）]\s*$",
)

_ROMANIZATION_PAREN_RE = re.compile(
    r"\s*[\(（]([A-Za-z0-9\u00C0-\u024F][A-Za-z0-9\u00C0-\u024F\s,.\-'’!?&♯#★☆]+)[\)）]\s*$",
)
_HAS_JAPANESE_RE = re.compile(r"[\u3000-\u9FFF\u30A0-\u30FF\u3040-\u309F]")

_MEDIA_PREFIX_RE = re.compile(
    r"^(?:アニメ|TVアニメ|映画|劇場版|ゲーム)[『「].+?[』」].*?(?:OP|ED|挿入歌|主題歌)[　\s]+",
)

_PAREN_SPACING_RE = re.compile(r"([^\s(（])([(（])")

_FEAT_TAIL = r"(?:\s+|(?<=[^\x00-\x28\x2A-\x7F]))(?:feat|ft)(?:\.\s*|\s+).+$"
_FEAT_IN_TITLE_RE = re.compile(_FEAT_TAIL, re.IGNORECASE)

_FEAT_PAREN_RE = re.compile(
    r"\s*[\(（]feat\.?\s+.+?[\)）]\s*$", re.IGNORECASE,
)

_QUOTE_CHARS = "「」『』""''\u300c\u300d\u300e\u300f"


def load_aliases(path: Path | str) -> dict[str, dict[str, str]]:
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)

    result: dict[str, dict[str, str]] = {"songs": {}, "artists": {}}
    for category in ("songs", "artists"):
        for canonical, aliases in raw.get(category, {}).items():
            for alias in aliases:
                result[category][alias.lower()] = canonical
                cleaned = _clean_text(alias, is_title=(category == "songs")).lower()
                result[category].setdefault(cleaned, canonical)

    result["song_artists"] = {}
    for title, table in raw.get("song_artists", {}).items():
        inner = result["song_artists"].setdefault(title.lower(), {})
        for variant, canonical in table.items():
            inner[variant.lower()] = canonical
            inner.setdefault(_clean_text(variant).lower(), canonical)
    return result


def _clean_text(text: str, is_title: bool = False) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[\u200B-\u200D\uFEFF\u00AD\u2060\u180E]", "", text)
    text = text.replace("\u301C", "~").replace("\uFF5E", "~")
    text = text.strip()
    text = re.sub(r"\s+", " ", text)
    if len(text) >= 2 and text[0] in _QUOTE_CHARS and text[-1] in _QUOTE_CHARS:
        text = text.strip(_QUOTE_CHARS)
    text = _TAIL_ANNOTATION_RE.sub("", text)
    text = _DASH_VER_RE.sub("", text)
    text = _DASH_FIRST_TAKE_RE.sub("", text)
    text = _TILDE_VER_RE.sub("", text)
    text = _BRACKET_VER_RE.sub("", text)
    text = _SPACE_VER_RE.sub("", text)
    if is_title:
        text = _MEDIA_SOURCE_RE.sub("", text)
        text = _MEDIA_PREFIX_RE.sub("", text)
        if _HAS_JAPANESE_RE.search(text):
            text = _ROMANIZATION_PAREN_RE.sub("", text)
        text = _FEAT_PAREN_RE.sub("", text)
        text = _FEAT_IN_TITLE_RE.sub("", text)
    if not is_title:
        text = re.sub(r"^【[^】]*】\s*", "", text)
        text = re.sub(r"^[(（]([^()（）]+)[)）]$", r"\1", text)
        text = re.sub(_FEAT_TAIL, "", text, flags=re.IGNORECASE)
        text = _PAREN_SPACING_RE.sub(r"\1 \2", text)
        if _HAS_JAPANESE_RE.search(text):
            text = _ROMANIZATION_PAREN_RE.sub("", text)
    return text.strip()


def normalize(
    title_raw: str, artist_raw: str, aliases: dict[str, dict[str, str]]
) -> NormalizeResult:
    title = _clean_text(title_raw, is_title=True)
    artist = _clean_text(artist_raw, is_title=False)

    title_matched = False
    artist_matched = False

    songs_lookup = aliases.get("songs", {})
    canonical_title = songs_lookup.get(title.lower())
    if canonical_title:
        title = canonical_title
        title_matched = True

    artists_lookup = aliases.get("artists", {})
    canonical_artist = artists_lookup.get(artist.lower())
    if canonical_artist:
        artist = canonical_artist
        artist_matched = True

    per_song = aliases.get("song_artists", {}).get(title.lower(), {})
    if artist.lower() in per_song:
        artist = per_song[artist.lower()]
        artist_matched = True

    return NormalizeResult(
        title=title,
        artist=artist,
        matched=title_matched or artist_matched,
    )


def load_known_songs(path: Path | str) -> dict[str, str]:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

    title_artists: dict[str, set[str]] = {}
    for entry in data.get("songs", []):
        title = entry.get("title", "").strip()
        artist = entry.get("artist", "").strip()
        if title and artist:
            key = title.lower()
            if key not in title_artists:
                title_artists[key] = set()
            title_artists[key].add(artist)

    return {
        k: next(iter(v))
        for k, v in title_artists.items()
        if len(v) == 1
    }


def split_bare_slash(
    title: str, artist: str, known: dict[str, str], aliases: dict | None = None
) -> tuple[str, str]:
    if artist or not re.search(r"[/／]", title):
        return title, artist
    left, right = re.split(r"\s*[/／]\s*(?=[^/／]*$)", title, maxsplit=1)
    if not (left.strip() and right.strip() in set(known.values())):
        return title, artist
    if aliases is None:
        return left.strip(), right.strip()
    nr = normalize(left.strip(), right.strip(), aliases)
    return nr.title, nr.artist


def fill_missing_artist(
    title: str, artist: str, known: dict[str, str]
) -> str:
    if artist:
        return artist
    return known.get(title.lower(), "")
