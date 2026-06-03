from dataclasses import dataclass

from ly_live_minutes_ai.live import _append_segments
from ly_live_minutes_ai.models import Transcript


@dataclass
class Raw:
    start: float
    end: float
    text: str


def test_append_segments_applies_offset_and_streams_in_order() -> None:
    transcript = Transcript.create("測試", None)
    emitted = []

    # 第一段（chunk 0，offset 0）
    nxt = _append_segments(
        transcript,
        [Raw(0.0, 1.5, "第一句"), Raw(1.5, 3.0, "第二句")],
        offset=0.0,
        start_index=0,
        on_segment=lambda seg, i: emitted.append((i, seg.start, seg.text)),
    )
    # 第二段（chunk 1，offset 20 秒）
    nxt = _append_segments(
        transcript,
        [Raw(0.0, 2.0, "第三句")],
        offset=20.0,
        start_index=nxt,
        on_segment=lambda seg, i: emitted.append((i, seg.start, seg.text)),
    )

    assert nxt == 3
    assert [e[0] for e in emitted] == [0, 1, 2]  # index 連續累加
    assert transcript.segments[2].start == 20.0  # 第二段時間碼已加上 offset
    assert transcript.segments[2].end == 22.0


def test_append_segments_skips_empty_text() -> None:
    transcript = Transcript.create("測試", None)
    nxt = _append_segments(transcript, [Raw(0, 1, "  ")], offset=0.0, start_index=0, on_segment=None)
    assert nxt == 0
    assert transcript.segments == []
