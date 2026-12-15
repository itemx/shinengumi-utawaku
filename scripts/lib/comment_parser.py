"""留言 / セトリ文字解析器。

從 YouTube 留言中擷取含 timestamp 的歌曲列表。
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class SongEntry:
    timestamp: str      # 原始格式 "1:03:25" or "03:25"
    seconds: int        # 換算秒數
    title_raw: str      # 原始解析曲名
    artist_raw: str     # 原始解析歌手名


# Timestamp 行正則: 開頭可選空白 + timestamp + 空白 + 剩餘文字
_TIMESTAMP_LINE_RE = re.compile(
    r"^\s*(\d{1,2}:\d{2}(?::\d{2})?)\s+(.+)$", re.MULTILINE
)

# 帶結束時間的格式: "00:02:30 - 00:06:47 01. sweet timer - iLiFE!"
# 也支援 ~ 或 ～ 分隔: "00:02:30 ~ 00:06:47 01. title"
_RANGE_TIMESTAMP_RE = re.compile(
    r"^\s*(\d{1,2}:\d{2}(?::\d{2})?)\s*[-~～]\s*\d{1,2}:\d{2}(?::\d{2})?\s+(.+)$",
    re.MULTILINE,
)

# 編號前綴: "01. " "1. " "1) " (帶點/括號)，或零補位曲序 "08 " (0X + 空白)
# 點後面緊接數字時不算編號 —— 曲名本身就是小數的情況 (例: "8.32 / *Luna")
_NUMBERING_RE = re.compile(r"^(?:\d{1,3}[\.\)](?!\d)\s*|0\d\s+)")

# 用於清理裝飾符號
# 音樂/愛心 emoji: 無條件移除
_DECORATION_RE = re.compile(r"[🎵🎶🎤🎸🎹🎼🎧♪♫✦✧●◉◆◇▶►▸▹⏰🔴💜❤️🩵🩷💛💚🧡🤍🖤💙]+")
# ★/☆: 只在「2+ 連續」或「行首/行尾單獨出現」時才移除 (避免吃掉曲名中的單個 ☆ 例如 "七転八起☆至上主義!")
_STAR_DECORATION_RE = re.compile(
    r"(?:[★☆]{2,}|(?<=^)[★☆]\s+|\s+[★☆](?=$))",
    re.MULTILINE,
)
_HASHTAG_LINE_RE = re.compile(r"^\s*#\S+", re.MULTILINE)

# 曲名/歌手分隔符 (依優先序)
_SEPARATORS = [" / ", " ／ ", " - ", " − ", " ー "]

# 非歌曲的 timestamp 項目 (配信標記)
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

# 「おしゃべり (Free Talk)🫧」「エンディング (ED)」のように、配信標記に
# 英訳の括弧や絵文字が付いていても標記と判定するため、比較前に落とす部分
_MARKER_NOISE_RE = re.compile(r"\s*[(（][^()（）]*[)）]|[^\w\s]+", re.UNICODE)

# 「歌練習 (Practice) VAMPY / HIMEHINA」: 練習と書かれていても一曲通して歌っていることがある
# （2026-12 の渉海よひら 歌枠で確認）ので、曲としては残して前置きだけ落とす
_PRACTICE_PREFIX_RE = re.compile(r"^歌練習\s*(?:[(（]Practice[)）])?\s*", re.IGNORECASE)

# YouTube の画面からコピーすると時間が Markdown のリンクになる:
# "[0:06:48](https://www.youtube.com/watch?v=…&t=408s)" → "0:06:48"
_MD_TIMESTAMP_LINK_RE = re.compile(r"\[(\d{1,2}:\d{2}(?::\d{2})?)\]\([^)\s]*\)")

# 行末の英訳・ローマ字の括弧: "あやふや / ロクデナシ (Ambiguous / Rokudenashi)"。
# 中身に " / " があり、日本語を含まないものだけ。中の / で曲名と歌手を切り間違えるうえ、
# 行が長くなって雑談扱い（50 字超）されて曲ごと落ちていた。
# "ryo (supercell)" のように / の無い括弧は歌手名の一部なので残す。
_TRANSLATION_PAREN_RE = re.compile(
    r"\s*[(（]([^()（）\u3040-\u30FF\u3400-\u9FFF]*\s[/／]\s[^()（）\u3040-\u30FF\u3400-\u9FFF]*)[)）]\s*$"
)

# 分割後若「歌手」其實是版本標註 (Piano Ver. 等)，應丟棄並視為標準版
_VER_ANNOTATION_RE = re.compile(
    r"^(?:[\wぁ-んァ-ヶ・]+\s*)*"
    r"(?:piano|acoustic|ピアノ|弾き語り|full|short|original|アカペラ|a\s*cappella)?"
    r"\s*ver\.?$",
    re.IGNORECASE,
)

# 雜談 timestamp 特徵 (含「話」「の件」等)
_TALK_PATTERNS = re.compile(
    r"(?:の話$|の件|トーク|について|という話|タンク|変更|買おう|休みたい|リアクション|募集|告知|発表|思い出$|ミス)",
)


def _is_likely_song(title: str, has_artist: bool = True) -> bool:
    """判斷 timestamp 項目是否為歌曲（非雜談/配信標記）。

    Args:
        title: 解析出的標題。
        has_artist: 是否有 artist 分隔符。無歌手時判定更嚴格。
    """
    stripped = title.strip()
    # 完全符合跳過清單（括弧の英訳や絵文字を落とした形でも見る）
    if stripped in _SKIP_TITLES or _MARKER_NOISE_RE.sub("", stripped).strip() in _SKIP_TITLES:
        return False
    # 含雜談關鍵字
    if _TALK_PATTERNS.search(stripped):
        return False

    if has_artist:
        # 有歌手的情況: 寬鬆判定 (只排除超長標題)。行末の英訳括弧は長さに数えない
        # （"それがあなたの幸せとしても (Sorega anata no shiawase to shitemo)"）
        if len(re.sub(r"\s*[(（][\x20-\x7E]+[)）]\s*$", "", stripped)) > 50:
            return False
    else:
        # 無歌手的情況: 嚴格判定
        # 超過 20 字的無歌手項目很可能是雜談描述
        if len(stripped) > 20:
            return False
        # 包含句讀符號通常是雜談 (如「ありがとうねー!」「本当に...?」)
        if re.search(r"[、。！？…!?]", stripped):
            return False
        # 含平假名句子 (非曲名常見模式)
        hiragana_count = len(re.findall(r"[\u3040-\u309F]", stripped))
        if hiragana_count > len(stripped) * 0.6 and len(stripped) > 8:
            return False

    return True


def timestamp_to_seconds(ts: str) -> int:
    """將 timestamp 字串轉換為秒數。

    >>> timestamp_to_seconds("1:03:25")
    3805
    >>> timestamp_to_seconds("03:25")
    205
    """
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
    """嘗試分離曲名與歌手。

    依序嘗試分隔符，若找到則分離，否則 artist 為空。
    也處理「」括號格式和各種變體分隔符。
    """
    text = text.strip()

    # 移除「アンコール:」等前綴
    text = _PREFIX_RE.sub("", text).strip()

    # 「曲名」歌手 或 「曲名」/ 歌手
    bracket_match = re.match(r"[「『](.+?)[」』]\s*[/／\-]?\s*(.+)?", text)
    if bracket_match:
        title = bracket_match.group(1).strip()
        artist = (bracket_match.group(2) or "").strip()
        return title, artist

    # 嘗試各種分隔符 — 用最後一個分割 (曲名可能含 "/")
    for sep in _SEPARATORS:
        # ー 收尾為裝飾括號 (例: 1/6 ー out of the gravity ー)，不當分隔符
        if sep == " ー " and text.rstrip().endswith("ー"):
            continue
        idx = text.rfind(sep)
        if idx >= 0:
            return text[:idx].strip(), text[idx + len(sep):].strip()

    # 寬鬆 "/" 匹配 — 最後一個 / 分割
    loose_match = re.search(r"(.+)\s*[/／]\s+(.+)", text)
    if loose_match:
        return loose_match.group(1).strip(), loose_match.group(2).strip()

    # 「曲名 /【初音ミク】歌手」: / の後ろに空白がない。前に空白があれば区切りとみなす
    # （ハロ/ハワユ のように前後とも空白なしの / は曲名の一部）
    tight_match = re.search(r"(.+)\s[/／](\S.*)", text)
    if tight_match:
        return tight_match.group(1).strip(), tight_match.group(2).strip()

    return text, ""


_JP_CHARS_RE = re.compile(r"[぀-ヿ㐀-鿿]")


def _dedupe_by_timestamp(songs: list[SongEntry]) -> list[SongEntry]:
    """同一時間に複数曲がある場合は 1 曲に絞る。

    配信者が 1 つのコメントに日本語セトリとローマ字／英訳セトリを併記することがあり
    (例: "00:35:15 ミカヅキ / さユり" の後に "00:35:15 Mikazuki / Sayuri")、
    そのまま取り込むと同じ時間に 2 曲入って重複する。

    日本語を含む方を原題として優先し、決まらなければ先に出てきた方を残す。
    0:00 は配信開始マーカー等で複数あり得るので対象外。
    """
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
    """解析留言文字，擷取歌曲列表。

    Args:
        text: 留言原始文字。
        min_songs: 最少需要解析出幾首歌才視為有效 setlist (預設 3)。
            對於 cover/original 投稿，可設為 1。
        skip_zero: 是否跳過 0:00 timestamp (預設 True，因為通常是配信開始標記)。
            對於 cover/original 投稿，應設為 False。
        filter_chatter: 是否過濾雜談/配信標記 (預設 True)。
            cover/original/short 為單曲投稿，標題即曲名，應設為 False。

    Returns:
        解析出的歌曲列表，若非セトリ留言則返回 None。
    """
    if not text:
        return None

    # Markdown リンクになった時間をただの時間に戻す
    text = _MD_TIMESTAMP_LINK_RE.sub(r"\1", text)

    # 移除 hashtag 行
    cleaned = _HASHTAG_LINE_RE.sub("", text)

    # 移除裝飾 emoji (但保留文字)
    cleaned = _DECORATION_RE.sub("", cleaned)
    # 移除星號裝飾 (僅 header 風格使用，保留曲名中單個 ☆/★)
    cleaned = _STAR_DECORATION_RE.sub(" ", cleaned)

    # 先嘗試帶結束時間的格式 (00:02:30 - 00:06:47 01. title - artist)
    range_matches = _RANGE_TIMESTAMP_RE.findall(cleaned)
    # 若帶結束時間的比較多，優先使用
    plain_matches = _TIMESTAMP_LINE_RE.findall(cleaned)
    matches = range_matches if len(range_matches) >= len(plain_matches) * 0.5 and len(range_matches) >= 3 else plain_matches

    if not matches:
        return None

    songs: list[SongEntry] = []
    for ts_str, rest in matches:
        seconds = timestamp_to_seconds(ts_str)

        # 跳過 0:00 (通常是配信開始標記，但 cover/original 不跳過)
        if skip_zero and seconds == 0:
            continue

        # 清理 rest
        rest = rest.strip()

        # 移除編號前綴 (01. 02. 等)
        rest = _NUMBERING_RE.sub("", rest).strip()

        # 行末の英訳括弧を落としてから曲名と歌手を分ける
        rest = _TRANSLATION_PAREN_RE.sub("", rest).strip()
        rest = _PRACTICE_PREFIX_RE.sub("", rest).strip()

        # 分離曲名與歌手
        title, artist = _split_title_artist(rest)

        # 「歌手」其實是版本標註 (曲名 - Piano Ver.) → 丟棄，視為標準版
        if artist and _VER_ANNOTATION_RE.match(artist.strip()):
            artist = ""

        if not title:
            continue

        # 過濾非歌曲項目 (配信標記、雜談)
        # 無歌手時判定更嚴格，但不完全排除 (保留可能的原創曲)
        if filter_chatter and not _is_likely_song(title, has_artist=bool(artist)):
            continue

        songs.append(SongEntry(
            timestamp=ts_str,
            seconds=seconds,
            title_raw=title,
            artist_raw=artist,
        ))

    songs = _dedupe_by_timestamp(songs)

    # 至少 min_songs 曲才視為有效 setlist
    if len(songs) < min_songs:
        return None

    return songs


def pick_best_comment_with_owner(
    comments: list[dict], channel_owner_id: str = ""
) -> list[SongEntry] | None:
    """從多則留言中選出最佳セトリ (含頻道擁有者加分)。"""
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
