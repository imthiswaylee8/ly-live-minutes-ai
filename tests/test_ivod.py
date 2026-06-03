from ly_live_minutes_ai import ivod


class FakeResp:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def test_normalize_maps_chinese_fields():
    raw = {
        "IVOD_ID": 169771,
        "日期": "2026-06-03",
        "會議名稱": "內政委員會",
        "委員名稱": "蘇巧慧",
        "影片長度": 724,
        "video_url": "https://cdn/playlist.m3u8",
        "IVOD_URL": "https://ivod.ly.gov.tw/Play/Clip/1M/169771",
    }
    n = ivod.normalize(raw)
    assert n["ivod_id"] == 169771
    assert n["date"] == "2026-06-03"
    assert n["speaker"] == "蘇巧慧"
    assert n["video_url"].endswith(".m3u8")


def test_search_drops_records_without_video(monkeypatch):
    payload = {
        "ivods": [
            {"IVOD_ID": 1, "video_url": "https://a.m3u8", "會議名稱": "有影片"},
            {"IVOD_ID": 2, "會議名稱": "無影片"},  # 沒有 video_url，應被濾掉
        ]
    }
    monkeypatch.setattr(
        ivod.requests, "get", lambda url, params=None, timeout=None: FakeResp(payload)
    )
    results = ivod.search_ivod("資安")
    assert len(results) == 1
    assert results[0]["ivod_id"] == 1
