"""End-to-end test of the streaming job pipeline with the heavy stages faked.

faster-whisper / ffmpeg / yt-dlp are replaced so the test runs anywhere and
verifies the event stream, speaker estimation, and artifact wiring.
"""

from pathlib import Path

import pytest

from ly_live_minutes_ai import jobs
from ly_live_minutes_ai.capture import SourceInfo
from ly_live_minutes_ai.models import Transcript, TranscriptSegment
from ly_live_minutes_ai.summarizer import SummaryResult


@pytest.fixture
def fake_pipeline(monkeypatch, tmp_path):
    def fake_probe(url):
        return SourceInfo(url=url, is_live=False, title="測試影片", duration=120.0)

    def fake_download(url, output_path, duration=None):
        Path(output_path).write_bytes(b"RIFF")  # placeholder wav
        return Path(output_path)

    def fake_transcribe(audio_path, title, source_url=None, model_size="small", on_segment=None, **kwargs):
        transcript = Transcript.create(title=title, source_url=source_url)
        rows = [
            TranscriptSegment(start=0.0, end=2.0, text="主席宣布開會。"),
            TranscriptSegment(start=5.0, end=7.0, text="數位發展部報告資安進度。"),
        ]
        for index, seg in enumerate(rows):
            transcript.segments.append(seg)
            if on_segment:
                on_segment(seg, index)
        return transcript

    def fake_summarize(transcript, provider="ollama", model=None):
        return SummaryResult(markdown="## 摘要\n- 重點一", moda_mentions=["資安"])

    monkeypatch.setattr(jobs, "probe_source", fake_probe)
    monkeypatch.setattr(jobs, "download_audio", fake_download)
    monkeypatch.setattr(jobs, "transcribe_audio", fake_transcribe)
    monkeypatch.setattr(jobs, "summarize", fake_summarize)
    return tmp_path


def test_job_streams_segments_and_produces_artifacts(fake_pipeline):
    manager = jobs.JobManager(base_dir=fake_pipeline / "web")
    params = jobs.JobParams(url="https://youtu.be/demo", title="測試會議", summarizer="ollama")
    job = manager.create(params)

    types = []
    segments = []
    done_event = None
    for event in job.stream():
        if event is None:
            continue
        types.append(event["type"])
        if event["type"] == "segment":
            segments.append(event)
        if event["type"] == "done":
            done_event = event

    assert "source" in types
    assert types.count("segment") == 2
    assert "summary" in types
    assert done_event is not None

    # 發言者估計：兩段相隔 3 秒（>1.2s 門檻），應判為不同發言者
    assert segments[0]["speaker"] == "發言者 1"
    assert segments[1]["speaker"] == "發言者 2"

    # 產出檔案確實存在
    assert Path(job.artifacts["report"]).exists()
    assert Path(job.artifacts["transcript"]).exists()
    assert Path(job.artifacts["summary"]).exists()


def test_job_can_skip_summary(monkeypatch, fake_pipeline):
    manager = jobs.JobManager(base_dir=fake_pipeline / "web2")
    params = jobs.JobParams(url="https://youtu.be/demo", title="測試", summarizer="none")
    job = manager.create(params)

    types = [e["type"] for e in job.stream() if e is not None]
    assert "summary" not in types
    assert "done" in types
    assert "summary" not in job.artifacts


def test_summary_failure_keeps_transcript_and_report(monkeypatch, fake_pipeline):
    def boom(transcript, provider="ollama", model=None):
        raise RuntimeError("404 Client Error: Not Found for url: .../api/generate")

    monkeypatch.setattr(jobs, "summarize", boom)

    manager = jobs.JobManager(base_dir=fake_pipeline / "sumfail")
    job = manager.create(jobs.JobParams(url="https://youtu.be/x", title="測試", summarizer="ollama"))

    events = [e for e in job.stream() if e is not None]
    types = [e["type"] for e in events]

    assert "summary_error" in types  # 有發出友善警告
    assert "summary" not in types
    assert "done" in types  # 任務仍正常結束
    assert Path(job.artifacts["report"]).exists()  # 逐字稿與 Word 仍產生
    assert Path(job.artifacts["transcript"]).exists()
    msg = next(e["message"] for e in events if e["type"] == "summary_error")
    assert "ollama pull" in msg.lower() or "404" in msg


def test_apply_edits_updates_transcript_and_report(fake_pipeline):
    import json

    manager = jobs.JobManager(base_dir=fake_pipeline / "edit")
    job = manager.create(jobs.JobParams(url="https://youtu.be/x", title="測試", summarizer="none"))
    list(job.stream())  # 跑到完成

    count = job.apply_edits([{"index": 0, "text": "已校對的內容", "speaker": "主席"}])
    assert count == 2

    data = json.loads(Path(job.artifacts["transcript"]).read_text(encoding="utf-8"))
    assert data["segments"][0]["text"] == "已校對的內容"
    assert data["segments"][0]["speaker"] == "主席"
    assert Path(job.artifacts["report"]).exists()


def test_live_job_uses_streaming_path(monkeypatch, tmp_path):
    captured = {}

    def fake_probe(url):
        return SourceInfo(url=url, is_live=True, title="立法院直播", duration=600.0)

    def fake_stream(source_url, title, work_dir, *, on_segment=None, stop_event=None, **kwargs):
        captured["stop_event"] = stop_event
        t = Transcript.create(title=title, source_url=source_url)
        rows = [TranscriptSegment(0.0, 2.0, "直播第一段"), TranscriptSegment(20.0, 22.0, "直播第二段")]
        for i, seg in enumerate(rows):
            t.segments.append(seg)
            if on_segment:
                on_segment(seg, i)
        return t

    monkeypatch.setattr(jobs, "probe_source", fake_probe)
    monkeypatch.setattr(jobs, "stream_live_transcription", fake_stream)

    manager = jobs.JobManager(base_dir=tmp_path / "live")
    job = manager.create(jobs.JobParams(url="https://ivod.ly.gov.tw/live", title="直播測試", summarizer="none"))

    events = [e for e in job.stream() if e is not None]
    segments = [e for e in events if e["type"] == "segment"]
    source = next(e for e in events if e["type"] == "source")

    assert source["is_live"] is True
    assert len(segments) == 2
    assert segments[1]["start"] == 20.0  # 跨段時間碼 offset 保留
    assert segments[0]["speaker"] == "發言者 1"
    assert segments[1]["speaker"] == "發言者 2"  # 18 秒停頓 → 換發言者
    # 停止旗標已正確接到串流引擎
    assert captured["stop_event"] is job.cancel_event
