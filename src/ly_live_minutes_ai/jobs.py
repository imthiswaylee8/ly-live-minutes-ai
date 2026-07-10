from __future__ import annotations

import threading
import traceback
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

from . import diarization
from .capture import download_audio, probe_source
from .cleanup import cleanup_outputs
from .live import stream_live_transcription
from .models import Transcript, TranscriptSegment, ensure_output_dir
from .report import write_docx_report
from .storage import save_transcript
from .summarizer import SummaryResult, find_moda_mentions, summarize
from .transcriber import transcribe_audio


def _friendly_summary_error(provider: str, exc: Exception) -> str:
    """Turn a raw summarizer exception into an actionable zh-TW message."""
    text = str(exc)
    tail = "逐字稿與 Word 報告仍已產生，可正常下載。"
    if provider == "ollama":
        if "404" in text:
            return (
                "無法產生 AI 摘要：Ollama 已啟動但找不到指定模型。"
                "請先執行 `ollama pull llama3.1`，或在「摘要模型」欄填入已安裝的模型名稱。" + tail
            )
        if "Connection" in text or "Max retries" in text or "refused" in text:
            return (
                "無法產生 AI 摘要：連不上本機 Ollama（http://127.0.0.1:11434）。"
                "請先安裝並啟動 Ollama，或把「會議摘要」改選「只要逐字稿」。" + tail
            )
        return f"無法產生 AI 摘要（Ollama）：{text}。" + tail
    if provider == "openai":
        if "OPENAI_API_KEY" in text:
            return "無法產生 AI 摘要：未設定 OPENAI_API_KEY。" + tail
        return f"無法產生 AI 摘要（OpenAI）：{text}。" + tail
    return f"無法產生 AI 摘要：{text}。" + tail


@dataclass
class JobParams:
    url: str
    title: str = "立法院直播會議紀錄"
    duration: int | None = 600
    whisper_model: str = "small"
    diarize: str = diarization.ESTIMATE
    summarizer: str = "ollama"  # "ollama", "openai", or "none"
    summary_model: str | None = None
    hf_token: str | None = None
    segment_seconds: int = 20  # live chunk length for rolling transcription


class Job:
    """A single transcription job plus its append-only event log.

    Events are stored in a list guarded by a ``Condition`` so any number of
    Server-Sent-Events consumers can replay the log from the start and then
    block until new events arrive.
    """

    def __init__(self, job_id: str, params: JobParams, output_dir: Path) -> None:
        self.id = job_id
        self.params = params
        self.output_dir = output_dir
        self.events: list[dict[str, Any]] = []
        self.artifacts: dict[str, str] = {}
        self.done = False
        self.cancel_event = threading.Event()
        # Kept so the proofreading endpoint can re-save edits and rebuild the report.
        self.transcript: Any = None
        self.summary: SummaryResult | None = None
        self._cond = threading.Condition()

    def request_stop(self) -> None:
        """Signal a live job to stop recording and wrap up with what it has."""
        self.cancel_event.set()

    def apply_edits(self, edits: list[dict[str, Any]]) -> int:
        """Apply human corrections to the transcript, then re-save it and the report.

        ``edits`` is a list of ``{"index", "text", "speaker"}`` items. Returns the
        number of segments after editing.
        """
        if self.transcript is None:
            raise ValueError("Transcript is not ready yet.")
        segments = self.transcript.segments
        for edit in edits:
            index = edit.get("index")
            if not isinstance(index, int) or not (0 <= index < len(segments)):
                continue
            if "text" in edit:
                segments[index].text = str(edit["text"]).strip()
            if "speaker" in edit:
                speaker = str(edit["speaker"]).strip()
                segments[index].speaker = speaker or None

        # Snapshot the segment list so saving is safe even if a live job is
        # still appending new segments concurrently.
        snapshot = Transcript(
            title=self.transcript.title,
            source_url=self.transcript.source_url,
            language=self.transcript.language,
            created_at=self.transcript.created_at,
            segments=list(segments),
        )
        save_transcript(snapshot, self.output_dir / "transcript.json")
        report_input = self.summary or SummaryResult(
            markdown="（本次未產生 AI 摘要，僅輸出逐字稿。）",
            moda_mentions=find_moda_mentions(snapshot.text()),
        )
        write_docx_report(snapshot, report_input, self.output_dir / "report.docx")
        return len(snapshot.segments)

    def emit(self, event: dict[str, Any]) -> None:
        with self._cond:
            self.events.append(event)
            self._cond.notify_all()

    def emit_status(self, stage: str, message: str) -> None:
        self.emit({"type": "status", "stage": stage, "message": message})

    def finish(self) -> None:
        with self._cond:
            self.done = True
            self._cond.notify_all()

    def stream(self, heartbeat: float = 15.0) -> Iterator[dict[str, Any] | None]:
        """Yield each event in order, then block for new ones until finished.

        Yields ``None`` as a heartbeat when no event arrives within
        ``heartbeat`` seconds so the HTTP connection stays open.
        """
        index = 0
        while True:
            with self._cond:
                while index >= len(self.events) and not self.done:
                    if not self._cond.wait(timeout=heartbeat):
                        yield None  # heartbeat
                pending = self.events[index:]
                index = len(self.events)
                finished = self.done
            for event in pending:
                yield event
            if finished and index >= len(self.events):
                return


class JobManager:
    def __init__(self, base_dir: str | Path = "outputs/web") -> None:
        self.base_dir = Path(base_dir)
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()
        # Serialize the heavy transcription stage so two jobs never load models
        # and saturate CPU/RAM at the same time on a single local machine.
        self._transcribe_lock = threading.Lock()

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def create(self, params: JobParams) -> Job:
        self._cleanup_stale_outputs()
        job_id = uuid.uuid4().hex[:12]
        output_dir = ensure_output_dir(self.base_dir / job_id)
        job = Job(job_id, params, output_dir)
        with self._lock:
            self._jobs[job_id] = job
        thread = threading.Thread(target=self._run, args=(job,), daemon=True)
        thread.start()
        return job

    def _cleanup_stale_outputs(self) -> None:
        """Apply the retention policy, sparing directories of unfinished jobs."""
        with self._lock:
            active = {job_id for job_id, job in self._jobs.items() if not job.done}
        try:
            cleanup_outputs(self.base_dir, skip_names=active)
        except OSError:
            # Cleanup is best-effort; never block a new job on it.
            pass

    def _run(self, job: Job) -> None:
        params = job.params
        try:
            self._process(job, params)
        except Exception as exc:  # noqa: BLE001 - report any failure to the client
            job.emit(
                {
                    "type": "error",
                    "message": str(exc),
                    "detail": traceback.format_exc(),
                }
            )
        finally:
            job.finish()

    def _process(self, job: Job, params: JobParams) -> None:
        output = job.output_dir

        job.emit_status("capturing", "解析連結中…")
        info = probe_source(params.url)
        job.emit(
            {
                "type": "source",
                "is_live": info.is_live,
                "media_title": info.title,
                "duration": info.duration,
                # progress reference: live caps at duration, video uses its own length
                "max_seconds": params.duration if info.is_live else info.duration,
            }
        )

        # pyannote needs the whole audio file, which live streaming never keeps,
        # so a live stream falls back to the incremental pause estimate.
        effective_diarize = params.diarize
        if info.is_live and params.diarize == diarization.PYANNOTE:
            effective_diarize = diarization.ESTIMATE

        # Build the job's transcript live so proofreading can be saved at any
        # time, even while transcription is still streaming.
        job.transcript = Transcript.create(title=params.title, source_url=params.url)
        turn_state = {"prev_end": None, "turn": 0}

        def on_segment(segment: TranscriptSegment, index: int) -> None:
            if effective_diarize == diarization.ESTIMATE:
                turn_state["turn"] = diarization.next_estimated_speaker(
                    segment, turn_state["prev_end"], turn_state["turn"]
                )
                turn_state["prev_end"] = segment.end
            job.transcript.segments.append(segment)
            job.emit(
                {
                    "type": "segment",
                    "index": index,
                    "start": segment.start,
                    "end": segment.end,
                    "speaker": segment.speaker,
                    "text": segment.text,
                }
            )

        if info.is_live:
            # Rolling chunk transcription: text appears within ~segment_seconds
            # instead of after the full recording. The lock is taken per chunk
            # inside stream_live_transcription, not for the whole session.
            cap = f"，最長約 {params.duration} 秒（可隨時按停止）" if params.duration else "（可隨時按停止）"
            job.emit_status(
                "transcribing",
                f"🔴 直播即時轉錄中，約 {params.segment_seconds} 秒後開始逐段顯示{cap}…",
            )
            transcript = stream_live_transcription(
                params.url,
                title=params.title,
                work_dir=output,
                model_size=params.whisper_model,
                segment_seconds=params.segment_seconds,
                max_duration=params.duration,
                stop_event=job.cancel_event,
                on_segment=on_segment,
                on_status=lambda msg: job.emit_status("transcribing", msg),
                transcribe_lock=self._transcribe_lock,
            )
        else:
            job.emit_status("capturing", "下載影片音訊中…")
            audio_path = download_audio(params.url, output / "audio.wav", duration=params.duration)
            if not self._transcribe_lock.acquire(blocking=False):
                job.emit_status("queued", "前一個轉錄任務進行中，排隊等待資源…")
                self._transcribe_lock.acquire()
            try:
                job.emit_status("transcribing", "開始逐字稿轉錄，逐段顯示中…")
                transcript = transcribe_audio(
                    audio_path,
                    title=params.title,
                    source_url=params.url,
                    model_size=params.whisper_model,
                    on_segment=on_segment,
                )
            finally:
                self._transcribe_lock.release()

            if params.diarize == diarization.PYANNOTE:
                job.emit_status("diarizing", "辨識發言者中…")
                diarization.assign_speakers(
                    audio_path,
                    transcript.segments,
                    mode=diarization.PYANNOTE,
                    hf_token=params.hf_token,
                )
                job.emit(
                    {
                        "type": "respeaker",
                        "segments": [
                            {"index": i, "speaker": seg.speaker}
                            for i, seg in enumerate(transcript.segments)
                        ],
                    }
                )

        transcript_path = save_transcript(transcript, output / "transcript.json")
        job.artifacts["transcript"] = str(transcript_path)
        job.transcript = transcript
        job.emit({"type": "transcript_done", "count": len(transcript.segments)})

        result: SummaryResult | None = None
        if params.summarizer != "none":
            job.emit_status("summarizing", "彙整會議紀錄摘要中…")
            try:
                result = summarize(
                    transcript, provider=params.summarizer, model=params.summary_model
                )
                summary_path = output / "summary.md"
                summary_path.write_text(result.markdown, encoding="utf-8")
                job.artifacts["summary"] = str(summary_path)
                job.emit(
                    {
                        "type": "summary",
                        "markdown": result.markdown,
                        "moda_mentions": result.moda_mentions,
                    }
                )
            except Exception as exc:  # noqa: BLE001 - summary is optional, keep transcript
                # A failed summary must NOT discard the finished transcript/report.
                result = None
                job.emit(
                    {
                        "type": "summary_error",
                        "message": _friendly_summary_error(params.summarizer, exc),
                    }
                )

        job.summary = result
        job.emit_status("reporting", "輸出 Word 報告中…")
        report_input = result or SummaryResult(
            markdown="（本次未產生 AI 摘要，僅輸出逐字稿。）",
            moda_mentions=find_moda_mentions(transcript.text()),
        )
        report_path = write_docx_report(transcript, report_input, output / "report.docx")
        job.artifacts["report"] = str(report_path)

        job.emit(
            {
                "type": "done",
                "report": str(report_path),
                "transcript": str(transcript_path),
                "summary": job.artifacts.get("summary"),
            }
        )
