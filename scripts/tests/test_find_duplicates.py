from scripts.find_duplicates import find, fold


def row(title, artist, title_raw=None, artist_raw=None):
    return {"title": title, "artist": artist,
            "titleRaw": title if title_raw is None else title_raw,
            "artistRaw": artist if artist_raw is None else artist_raw,
            "videoId": "v", "date": "2026-01-01"}


def pairs(rows, kinds=("stale", "variant")):
    return {frozenset((c["a"], c["b"])) for c in find(rows, set()) if c["kind"] in kinds}


def kind_of(rows, a, b):
    return next((c["kind"] for c in find(rows, set()) if {c["a"], c["b"]} == {a, b}), None)


def test_fold_ignores_kana_width_case_and_marks():
    assert fold("丸の内サディスティック") == fold("丸ノ内サディスティック")
    assert fold("ヒカリへ") == fold("ヒカリヘ")
    assert fold("Sweets Parade") == fold("sweets parade")
    assert fold("I'm Your") == fold("I’m Your")
    assert fold("美少女無罪♡パイレーツ") == fold("美少女無罪パイレーツ")
    assert fold("träumerei") == fold("traumerei")
    assert fold("が") != fold("か")


def test_variant_needs_related_artist():
    rows = [row("丸の内サディスティック", "椎名林檎"), row("丸ノ内サディスティック", "椎名林檎"),
            row("ゴメンねメディスン", "紫咲シオ"), row("ゴメンねメディスン", "紫咲シオン"),
            row("Lemon", "米津玄師"), row("Lemon", "別の歌手")]
    got = pairs(rows)
    assert frozenset((("丸の内サディスティック", "椎名林檎"), ("丸ノ内サディスティック", "椎名林檎"))) in got
    assert frozenset((("ゴメンねメディスン", "紫咲シオ"), ("ゴメンねメディスン", "紫咲シオン"))) in got
    assert not any(("Lemon", "米津玄師") in p for p in got)
    assert kind_of(rows, ("Lemon", "米津玄師"), ("Lemon", "別の歌手")) == "other_artist"


def test_stale_only_when_renormalize_just_strips():
    rows = [
        row("千本桜 feat.初音ミク", "黒うさP"), row("千本桜", "黒うさP"),
        row("Pray", "水樹奈々", "Pray", "Tommy heavenly6"), row("Pray", "Tommy heavenly6"),
    ]
    got = pairs(rows)
    assert frozenset((("千本桜 feat.初音ミク", "黒うさP"), ("千本桜", "黒うさP"))) in got
    assert not any(("Pray", "水樹奈々") in p for p in got)
    assert kind_of(rows, ("Pray", "水樹奈々"), ("Pray", "Tommy heavenly6")) == "other_artist"
