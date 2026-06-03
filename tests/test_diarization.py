from ly_live_minutes_ai.diarization import estimate_speakers_by_pause, next_estimated_speaker
from ly_live_minutes_ai.models import TranscriptSegment


def test_pause_estimate_starts_a_new_speaker_after_a_gap() -> None:
    segments = [
        TranscriptSegment(start=0.0, end=2.0, text="主席宣布開會。"),
        TranscriptSegment(start=2.3, end=4.0, text="繼續同一段發言。"),
        TranscriptSegment(start=8.0, end=9.5, text="另一位委員發言。"),
    ]
    estimate_speakers_by_pause(segments, gap_threshold=1.2)
    assert segments[0].speaker == "發言者 1"
    assert segments[1].speaker == "發言者 1"  # 0.3s 停頓，視為同一人
    assert segments[2].speaker == "發言者 2"  # 4.0s 停頓，換人


def test_next_estimated_speaker_is_incremental() -> None:
    seg = TranscriptSegment(start=0.0, end=1.0, text="第一句")
    turn = next_estimated_speaker(seg, prev_end=None, turn=0)
    assert turn == 1 and seg.speaker == "發言者 1"
