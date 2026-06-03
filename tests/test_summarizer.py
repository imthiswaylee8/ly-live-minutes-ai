from ly_live_minutes_ai.models import Transcript, TranscriptSegment
from ly_live_minutes_ai.summarizer import build_summary_prompt, find_moda_mentions


def test_find_moda_mentions_detects_policy_terms() -> None:
    text = "數位發展部說明資安、AI與個資治理進度。"
    assert find_moda_mentions(text) == ["數位發展部", "資安", "個資", "AI"]


def test_build_summary_prompt_contains_tracking_table_instruction() -> None:
    transcript = Transcript.create("測試會議", "https://ivod.ly.gov.tw/")
    transcript.segments.append(TranscriptSegment(start=0, end=10, text="數發部報告打詐進度。"))
    prompt = build_summary_prompt(transcript)
    assert "後續追蹤事項" in prompt
    assert "負責單位" in prompt
    assert "數發部" in prompt
