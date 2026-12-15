"""normalizer 測試。"""

import json
import pytest
from pathlib import Path
from scripts.lib.normalizer import normalize, load_aliases, NormalizeResult


@pytest.fixture
def aliases(tmp_path):
    """建立測試用 aliases.json。"""
    data = {
        "songs": {
            "夜に駆ける": ["夜に駆ける", "yoru ni kakeru", "Racing into the Night", "夜にかける"],
            "うっせぇわ": ["うっせぇわ", "usseewa", "うっせえわ"],
            "シャルル": ["シャルル", "Charles", "charles"],
        },
        "artists": {
            "YOASOBI": ["YOASOBI", "yoasobi", "Yoasobi"],
            "Ado": ["Ado", "ado", "アド"],
        },
    }
    path = tmp_path / "aliases.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return load_aliases(path)


class TestLoadAliases:
    def test_reverse_lookup(self, aliases):
        assert aliases["songs"]["yoru ni kakeru"] == "夜に駆ける"
        assert aliases["songs"]["夜にかける"] == "夜に駆ける"
        assert aliases["artists"]["yoasobi"] == "YOASOBI"

    def test_case_insensitive(self, aliases):
        assert aliases["songs"]["charles"] == "シャルル"
        assert aliases["artists"]["ado"] == "Ado"


class TestNormalize:
    def test_exact_match(self, aliases):
        r = normalize("夜に駆ける", "YOASOBI", aliases)
        assert r == NormalizeResult("夜に駆ける", "YOASOBI", True)

    def test_alias_match(self, aliases):
        r = normalize("yoru ni kakeru", "yoasobi", aliases)
        assert r == NormalizeResult("夜に駆ける", "YOASOBI", True)

    def test_title_only_match(self, aliases):
        r = normalize("うっせえわ", "Unknown Artist", aliases)
        assert r.title == "うっせぇわ"
        assert r.artist == "Unknown Artist"
        assert r.matched is True

    def test_artist_only_match(self, aliases):
        r = normalize("Unknown Song", "アド", aliases)
        assert r.title == "Unknown Song"
        assert r.artist == "Ado"
        assert r.matched is True

    def test_no_match(self, aliases):
        r = normalize("Some Random Song", "Random Artist", aliases)
        assert r.title == "Some Random Song"
        assert r.artist == "Random Artist"
        assert r.matched is False

    def test_nfkc_normalization(self, aliases):
        """全形英數轉半形。"""
        r = normalize("ＹＯＡＳＯＢＩ", "", {"songs": {}, "artists": {}})
        assert r.title == "YOASOBI"

    def test_strip_quotes(self, aliases):
        r = normalize("「夜に駆ける」", "YOASOBI", aliases)
        assert r.title == "夜に駆ける"
        assert r.matched is True

    def test_strip_cover_annotation(self, aliases):
        r = normalize("うっせぇわ(cover)", "Ado", aliases)
        assert r.title == "うっせぇわ"

    def test_strip_short_ver(self, aliases):
        r = normalize("シャルル (short ver.)", "", aliases)
        assert r.title == "シャルル"

    def test_strip_katakana_cover(self, aliases):
        r = normalize("シャルル（カバー）", "", aliases)
        assert r.title == "シャルル"

    def test_whitespace_normalization(self, aliases):
        r = normalize("  夜に駆ける  ", "  YOASOBI  ", aliases)
        assert r.title == "夜に駆ける"
        assert r.artist == "YOASOBI"

    def test_empty_strings(self, aliases):
        r = normalize("", "", aliases)
        assert r.title == ""
        assert r.artist == ""
        assert r.matched is False


def test_feat_without_space_after_period():
    """"feat." の直後に空白が無い書き方も歌手欄から除去する。

    実例: "ジミーサムP feat.初音ミク" が別歌手として取り込まれ、
    既存 27 行の "ジミーサムP" から Calc. が分離した。
    """
    from scripts.lib.normalizer import normalize

    aliases = {"songs": {}, "artists": {}}
    assert normalize("Calc.", "ジミーサムP feat.初音ミク", aliases).artist == "ジミーサムP"
    # 従来どおり空白ありも通る
    assert normalize("X", "19's Sound Factory feat. 初音ミク", aliases).artist == "19's Sound Factory"
    # "feature" で始まる語を誤って切り落とさない
    assert normalize("X", "feature artist", aliases).artist == "feature artist"


def test_artist_paren_gets_a_space():
    """歌手欄の「名前(補足)」は「名前 (補足)」に寄せる。

    曲庫は 52 種が空白あり・12 種が空白なしで、同じ人物が 2 項目に割れていた
    (koyori(電ポルP) / koyori (電ポルP) など)。
    """
    from scripts.lib.normalizer import normalize

    aliases = {"songs": {}, "artists": {}}
    assert normalize("X", "koyori(電ポルP)", aliases).artist == "koyori (電ポルP)"
    # 全角括弧は半角に寄せたうえで空白が入る
    assert normalize("X", "千石撫子（花澤香菜）", aliases).artist == "千石撫子 (花澤香菜)"
    # すでに空白があるものは変えない
    assert normalize("X", "ryo (supercell)", aliases).artist == "ryo (supercell)"
    # 曲名側には掛けない（空白なしが正式表記のものがある）
    assert (
        normalize("我只在乎你(時の流れに身をまかせ)", "", aliases).title
        == "我只在乎你(時の流れに身をまかせ)"
    )


def test_tail_notes_partial_and_any_version_are_stripped():
    al = {"songs": {}, "artists": {}}
    t = lambda x: normalize(x, "", al).title
    assert t("Deep Resonance(一部)") == "Deep Resonance"
    assert t("ファイトソング(一番のみ)") == "ファイトソング"
    assert t("ワールドイズマイン(かぐや&月見ヤチヨ ver.)") == "ワールドイズマイン"
    assert t("&ME (ME:I Ver.)") == "&ME"
    assert t("会いにKiTE! (2026ver.)") == "会いにKiTE!"
    assert t("ひとりごつ~バンドVer.~") == "ひとりごつ"
    assert t("AXIA ~ダイスキでダイキライ~") == "AXIA ~ダイスキでダイキライ~"   # 副題は残す
    # 全角アポストロフィの英訳も落とす
    assert t("女子校戦争(Girls’ School War)") == "女子校戦争"


def test_official_parentheses_are_kept():
    al = {"songs": {}, "artists": {}}
    t = lambda x: normalize(x, "", al).title
    for keep in ["BEYOND THE TIME (メビウスの宇宙を越えて)", "Why? (Keep Your Head Down)",
                 "娘々スペシャルサービスメドレー(特盛り)", "被害妄想携帯女子(笑)", "奏(かなで)",
                 "Poison (日本語版)", "Love (Forever)", "Hi (Silver)"]:
        assert t(keep) == keep, keep


def test_feat_without_space_after_japanese():
    al = {"songs": {}, "artists": {}}
    assert normalize("ヤミタイガール", "れるりりfeat.GUMI", al).artist == "れるりり"
    assert normalize("x", "Aimer", al).artist == "Aimer"            # 英字の途中は feat にしない
    assert normalize("x", "Swiftfeat", al).artist == "Swiftfeat"


def test_split_bare_slash_only_for_known_artist():
    from scripts.lib.normalizer import split_bare_slash
    known = {"花泡沫": "ロクデナシ"}
    assert split_bare_slash("あやふや/ロクデナシ", "", known) == ("あやふや", "ロクデナシ")
    assert split_bare_slash("1/6", "", known) == ("1/6", "")          # 曲名の / は切らない
    assert split_bare_slash("あやふや/ロクデナシ", "誰か", known) == ("あやふや/ロクデナシ", "誰か")


def test_song_artist_alias_only_touches_that_song():
    al = {"songs": {}, "artists": {},
          "song_artists": {"マーメイドシアター": {"royal scandal": "奏音69"}}}
    assert normalize("マーメイドシアター", "Royal Scandal", al).artist == "奏音69"
    assert normalize("REVOLVER", "Royal Scandal", al).artist == "Royal Scandal"   # 他の曲はそのまま


def test_vocaloid_bracket_and_numeric_translation():
    al = {"songs": {}, "artists": {}}
    assert normalize("心拍数♯0822 (Heart Beat ♯0822)", "【初音ミク】蝶々P", al).title == "心拍数♯0822"
    assert normalize("心拍数♯0822", "【初音ミク】蝶々P", al).artist == "蝶々P"
    assert normalize("からくりピエロ", "【初音ミク40㍍】 (40mP)", al).artist == "40mP"
    assert normalize("366日 (366 Days)", "HY", al).title == "366日"
