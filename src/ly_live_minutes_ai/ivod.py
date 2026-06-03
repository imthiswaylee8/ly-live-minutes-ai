"""Legislative Yuan IVOD search via the g0v open API (ly.govapi.tw v2).

Lets users find a recorded hearing by keyword and feed its ``video_url`` (an
HLS ``.m3u8`` playlist the transcription pipeline can consume directly) without
hunting for the link on the IVOD website.
"""

from __future__ import annotations

from typing import Any

import requests

IVOD_API = "https://ly.govapi.tw/v2/ivods"


def normalize(record: dict[str, Any]) -> dict[str, Any]:
    """Reduce a raw IVOD record to the fields the UI needs."""
    return {
        "ivod_id": record.get("IVOD_ID"),
        "date": record.get("日期"),
        "meeting": record.get("會議名稱") or "",
        "speaker": record.get("委員名稱"),
        "duration": record.get("影片長度"),
        "video_url": record.get("video_url"),
        "ivod_url": record.get("IVOD_URL"),
    }


def search_ivod(query: str, limit: int = 20, timeout: float = 15.0) -> list[dict[str, Any]]:
    """Full-text search IVOD clips, returning normalized records (newest first)."""
    params = {"q": query, "limit": max(1, min(limit, 50)), "page": 1}
    response = requests.get(IVOD_API, params=params, timeout=timeout)
    response.raise_for_status()
    data = response.json()
    records = [normalize(item) for item in data.get("ivods", [])]
    return [item for item in records if item.get("video_url")]
