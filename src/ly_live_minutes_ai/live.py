"""Rolling chunk transcription for live streams.

Instead of recording the whole stream before transcribing (which means the
first words only appear after ``duration`` seconds), ffmpeg writes short WAV
segments while the stream plays and each finished segment is transcribed and
streamed out immediately. The first text typically appears within one
``segment_seconds`` window (~20s) and then keeps rolling.
"""

from __future__ import annotations

import subprocess
import threading
import time
import wave
from pathlib import Path
from typing import Any, Callable

from .capture import CaptureError, _require_ffmpeg, resolve_stream_url
from .models import Transcript, TranscriptSegment
from .transcriber import load_model

SegmentCallback = Callable[[TranscriptSegment, int], None]
StatusCallback = Callable[[str], None]


def _wav_duration(path: Path) -> float:
    """Exact duration of a WAV file, used to keep the running time offset accurate."""
    try:
        with wave.open(str(path), "rb") as handle:
            rate = handle.getframerate()
            return handle.getnframes() / float(rate) if rate else 0.0
    except Exception:
        return 0.0


def _append_segments(
    transcript: Transcript,
    raw_segments: Any,
    offset: float,
    start_index: int,
    on_segment: SegmentCallback | None,
) -> int:
    """Append chunk-local whisper segments at a global time ``offset``.

    Kept separate so the offset/indexing logic is unit-testable without ffmpeg
    or a real model. Returns the next segment index.
    """
    index = start_index
    for raw in raw_segments:
        text = str(raw.text).strip()
        if not text:
            continue
        item = TranscriptSegment(
            start=float(raw.start) + offset,
            end=float(raw.end) + offset,
            text=text,
        )
        transcript.segments.append(item)
        if on_segment is not None:
            on_segment(item, index)
        index += 1
    return index


def stream_live_transcription(
    source_url: str,
    title: str,
    work_dir: str | Path,
    *,
    source_for_record: str | None = None,
    model_size: str = "small",
    device: str = "auto",
    compute_type: str = "auto",
    language: str = "zh",
    segment_seconds: int = 20,
    max_duration: int | None = None,
    stop_event: threading.Event | None = None,
    on_segment: SegmentCallback | None = None,
    on_status: StatusCallback | None = None,
    transcribe_lock: "threading.Lock | None" = None,
) -> Transcript:
    ffmpeg = _require_ffmpeg()
    chunks_dir = Path(work_dir) / "chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)

    direct_url = source_for_record or resolve_stream_url(source_url)
    pattern = str(chunks_dir / "chunk_%05d.wav")
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        direct_url,
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-f",
        "segment",
        "-segment_time",
        str(segment_seconds),
        "-reset_timestamps",
        "1",
        pattern,
    ]

    model = load_model(model_size, device, compute_type)
    transcript = Transcript.create(title=title, source_url=source_url, language=language)

    proc = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    offset = 0.0
    seg_index = 0
    chunk_idx = 0

    def should_stop() -> bool:
        if stop_event is not None and stop_event.is_set():
            return True
        if max_duration is not None and offset >= max_duration:
            return True
        return False

    def terminate() -> None:
        if proc.poll() is None:
            # Ask ffmpeg to quit gracefully ("q") so it finalizes the current
            # segment; an abrupt kill leaves a half-written, undecodable WAV.
            try:
                if proc.stdin:
                    proc.stdin.write(b"q")
                    proc.stdin.flush()
            except Exception:
                pass
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except Exception:
                    proc.kill()

    try:
        while True:
            if should_stop():
                terminate()

            target = chunks_dir / f"chunk_{chunk_idx:05d}.wav"
            nxt = chunks_dir / f"chunk_{chunk_idx + 1:05d}.wav"

            # Wait until this chunk is finalized: ffmpeg opens the *next* file,
            # or the process exits (then the current file is the last one).
            while not nxt.exists():
                if proc.poll() is not None:
                    break
                if should_stop():
                    terminate()
                    break
                time.sleep(0.3)

            if not target.exists():
                break

            if on_status is not None:
                on_status(f"轉錄第 {chunk_idx + 1} 段（約 {int(offset)} 秒處）…")

            decoded = True
            if transcribe_lock is not None:
                transcribe_lock.acquire()
            try:
                raw_segments, _info = model.transcribe(
                    str(target),
                    language=language,
                    vad_filter=True,
                    beam_size=5,
                    condition_on_previous_text=False,
                )
                seg_index = _append_segments(
                    transcript, raw_segments, offset, seg_index, on_segment
                )
            except Exception:
                # A partial/corrupt chunk (typical for the final segment when the
                # user presses stop) must not abort the whole job — skip it.
                decoded = False
                if on_status is not None:
                    on_status(f"略過無法解析的片段（chunk {chunk_idx}）")
            finally:
                if transcribe_lock is not None:
                    transcribe_lock.release()

            if decoded:
                offset += _wav_duration(target)
            target.unlink(missing_ok=True)
            chunk_idx += 1

            # No more chunks coming and none waiting -> done.
            if proc.poll() is not None and not (
                chunks_dir / f"chunk_{chunk_idx:05d}.wav"
            ).exists():
                break
    finally:
        terminate()
        for leftover in chunks_dir.glob("chunk_*.wav"):
            leftover.unlink(missing_ok=True)

    if not transcript.segments and proc.returncode not in (0, None):
        raise CaptureError(f"ffmpeg 無法擷取直播音訊：{source_url}")
    return transcript
