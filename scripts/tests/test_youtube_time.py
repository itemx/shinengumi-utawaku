from scripts.lib.youtube_api import started_at_jst, to_jst


def test_stream_uses_actual_start_in_jst():
    item = {
        "snippet": {"publishedAt": "2026-12-13T05:24:52Z"},
        "liveStreamingDetails": {"actualStartTime": "2026-12-12T15:58:36Z"},
    }
    assert started_at_jst(item) == "2026-12-13T00:58:36+09:00"


def test_upload_falls_back_to_published_at():
    assert started_at_jst({"snippet": {"publishedAt": "2026-12-13T09:00:00Z"}}) == "2026-12-13T18:00:00+09:00"


def test_empty_stays_empty():
    assert to_jst("") == ""
