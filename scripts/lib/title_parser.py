from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class CoverInfo:
    title: str
    artist: str
    is_short: bool


def parse_cover_title(video_title: str) -> CoverInfo | None:
    title = video_title.strip()

    if not re.search(r"歌ってみた|[Cc]over", title):
        return None

    is_short = bool(re.search(r"#shorts|#Shorts", title))

    song = ""
    artist = ""

    m = re.match(r"^神の眷属が\s*(.+?)\s*(?:を\s*)?(?:#?歌ってみた|歌ってみた)", title)
    if m:
        song = _clean_song_name(m.group(1))
        is_short = True

    if not song:
        m = re.match(
            r"^(?:【[^】]*】\s*)?([^/【】]+?)\s*/\s*([^#/【】]+?)\s*(?:【[^】]*】\s*)?#?歌ってみた",
            title,
        )
        if m:
            song = _clean_song_name(m.group(1))
            artist = m.group(2).strip()

    if not song:
        m = re.search(r"【\s*#?歌ってみた\s*】\s*(.+?)\s*【", title)
        if m:
            song = _clean_song_name(m.group(1))
            if " / covered by" in song.lower() or " / cover" in song.lower():
                song = song.split("/")[0].strip()

    if not song:
        m = re.search(r"【\s*#?\w+\s*】\s+(.+?)\s+【", title)
        if m and "歌ってみた" in title:
            song = _clean_song_name(m.group(1))
            if "-" in song and not song.startswith("-"):
                parts = song.split("-", 1)
                artist = parts[1].strip()
                song = parts[0].strip()

    if not song:
        m = re.match(r"^(?:【[^】]*】\s*)?([^/【】]+?)\s*/\s*[Cc]overed\s+by\b", title)
        if m:
            song = _clean_song_name(m.group(1))

    if not song:
        m = re.match(r"^(?:【[^】]*】\s*)?(.+?)\s*/\s*(.+?)\s+[Cc]overed", title)
        if m:
            song = _clean_song_name(m.group(1))
            artist = m.group(2).strip()
            artist = re.sub(r"\s*[Cc]overed.*$", "", artist).strip()

    if not song:
        m = re.match(r"^【[^】]*】\s*(.+?)\s*[-/]\s*.+?cover", title, re.IGNORECASE)
        if m:
            song = _clean_song_name(m.group(1))

    if not song:
        m = re.match(r"^(.+?)\s+cover\s+#", title, re.IGNORECASE)
        if m:
            song = _clean_song_name(m.group(1))
            is_short = True

    if not song:
        m = re.match(r"^(.+?)/cover\s+#", title, re.IGNORECASE)
        if m:
            song = _clean_song_name(m.group(1))
            is_short = True

    if not song:
        song, artist = _split_hashtag_cover(title)

    if not song:
        return None

    if not artist:
        artist = _extract_artist_from_hashtags(title, song_title=song)

    return CoverInfo(title=song, artist=artist, is_short=is_short)


def _split_hashtag_cover(title: str) -> tuple[str, str]:
    body = re.sub(r"#\S+", "", title)
    body = re.sub(r"歌ってみた", "", body).strip()
    parts = [p.strip() for p in body.split(" / ")]
    if len(parts) < 2:
        parts = [p.strip() for p in body.split("/", 1)]
    if len(parts) < 2 or not parts[0] or not parts[1]:
        return "", ""
    return _clean_song_name(parts[0]), parts[1]


def parse_original_song(
    video_title: str, description: str = "", duration_iso: str = ""
) -> CoverInfo | None:
    title = video_title.strip()

    if re.search(r"歌ってみた|cover\b", title, re.IGNORECASE):
        return None

    m = re.search(r"[Oo]riginal\s*[Ss]ong\s*[『「]\s*(.+?)\s*[』」]", title)
    if m:
        return CoverInfo(
            title=m.group(1).strip(), artist="",
            is_short=bool(re.search(r"#shorts|#Shorts", title)),
        )

    m = re.match(r"^【[^】]*[Oo]riginal\s*[Ss]ong[^】]*】\s*(.+?)(?:\s*/\s*.+)?$", title)
    if m:
        song = m.group(1).strip()
        song = re.sub(r"\s*(?:Official\s*MV|MV|Music\s*Video).*$", "", song, flags=re.IGNORECASE).strip()
        if song:
            return CoverInfo(title=song, artist="", is_short=False)

    if duration_iso:
        import re as _re
        m = _re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", duration_iso)
        if m:
            hours = int(m.group(1) or 0)
            minutes = int(m.group(2) or 0)
            total_min = hours * 60 + minutes
            if total_min >= 10:
                return None

    desc_lower = description.lower()
    if not re.search(r"オリジナル|original", desc_lower):
        return None

    song = title

    song = re.sub(r"\s*[\(（【\[]?(?:MV|Music\s*Video|Lyric\s*Video|Full\s*ver\.?)[\)）】\]]?\s*$", "", song, flags=re.IGNORECASE)
    song = re.sub(r"\s*!+\s*.+(?:Ver\.|ver\.|版)$", "", song)
    song = re.sub(r"\s*/\s*[^/]+$", "", song)
    song = re.sub(r"\s*【[^】]+】\s*$", "", song)

    song = song.strip()
    if not song:
        return None

    is_short = bool(re.search(r"#shorts|#Shorts", title))

    return CoverInfo(title=song, artist="", is_short=is_short)


def _clean_song_name(name: str) -> str:
    name = re.sub(r"\s*#\S+", "", name)
    name = re.sub(r"\s+", " ", name).strip()
    return name


def _extract_artist_from_hashtags(title: str, song_title: str = "") -> str:
    exclude = {
        "歌ってみた", "shorts", "short", "cover", "covered", "新人vtuber",
        "vtuber", "vsinger", "ボカロ", "karaoke", "歌枠", "深淵組", "超かぐや姫",
        "プロセカ", "シャニマス", "学マス", "初見歓迎",
        "渉海よひら", "涼風しとら", "小滝らいり", "春雨ゆに", "社ねる",
    }

    tags = re.findall(r"#([^\s#【】（）()、,／]+)", title)

    candidates = []
    exclude_lower = {e.lower() for e in exclude}
    for tag in tags:
        tag_clean = tag.rstrip("】）)")
        sub_tags = re.split(r"[/／]", tag_clean)
        for st in sub_tags:
            st = st.strip().rstrip("】）)")
            if not st:
                continue
            if st.lower() in exclude_lower:
                continue
            candidates.append(st)

    if not candidates:
        return ""

    if song_title:
        song_lower = song_title.lower()
        candidates = [c for c in candidates if c.lower() != song_lower]

    if not candidates:
        return ""

    return candidates[-1]


if __name__ == "__main__":
    cases = [
        ("IRIS OUT / 米津玄師 歌ってみた #vsinger #cover", "IRIS OUT", "米津玄師"),
        ("Bunny Girl / AKASAKI 歌ってみた #vsinger #cover", "Bunny Girl", "AKASAKI"),
        ("パレード / ヨルシカ 歌ってみた【涼風しとら】#vsinger #cover", "パレード", "ヨルシカ"),
        ("一体いつから/月村手毬 #歌ってみた #shorts #cover", "一体いつから", "月村手毬"),
        ("アイ・アイ・ア/ Ado #歌ってみた #shorts #cover", "アイ・アイ・ア", "Ado"),
        ("セレナーデ/なとり 歌ってみた【涼風しとら】#vsinger #cover", "セレナーデ", "なとり"),
        ("【#歌ってみた】ジャンキーダウン / covered by 小滝らいり【深淵組/Vtuber】",
         "ジャンキーダウン", ""),
        ("ジャンキーダウン / covered by 小滝らいり\u3000#shorts #short #cover #歌ってみた #vtuber",
         "ジャンキーダウン", ""),
    ]
    for title, want_song, want_artist in cases:
        r = parse_cover_title(title)
        assert r is not None, f"None: {title}"
        assert r.title == want_song, f"{title}: song {r.title!r} != {want_song!r}"
        assert r.artist == want_artist, f"{title}: artist {r.artist!r} != {want_artist!r}"
    print("OK", len(cases), "cases")
