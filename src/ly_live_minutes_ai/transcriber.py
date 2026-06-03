from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Callable

from .models import Transcript, TranscriptSegment


class TranscriptionError(RuntimeError):
    pass


SegmentCallback = Callable[[TranscriptSegment, int], None]

# Loaded WhisperModel instances are cached so repeated local runs reuse the
# already-loaded weights instead of paying the multi-second load cost again.
_model_cache: dict[tuple[str, str, str], Any] = {}
_model_lock = threading.Lock()


def _resolve_compute(device: str, compute_type: str) -> tuple[str, str]:
    """Pick sensible device/compute defaults for the local machine.

    ``auto`` resolves to CUDA + float16 when a GPU is present, otherwise CPU +
    int8 — the fastest, lowest-memory option for a typical local CPU box.
    """
    if device != "auto" and compute_type != "auto":
        return device, compute_type
    try:
        import ctranslate2

        has_cuda = ctranslate2.get_cuda_device_count() > 0
    except Exception:
        has_cuda = False
    if device == "auto":
        device = "cuda" if has_cuda else "cpu"
    if compute_type == "auto":
        compute_type = "float16" if device == "cuda" else "int8"
    return device, compute_type


def load_model(model_size: str = "small", device: str = "auto", compute_type: str = "auto") -> Any:
    """Return a cached WhisperModel, loading it on first use (thread-safe)."""
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise TranscriptionError("Install faster-whisper to transcribe audio.") from exc

    device, compute_type = _resolve_compute(device, compute_type)
    key = (model_size, device, compute_type)
    with _model_lock:
        model = _model_cache.get(key)
        if model is None:
            model = WhisperModel(model_size, device=device, compute_type=compute_type)
            _model_cache[key] = model
    return model


def transcribe_audio(
    audio_path: str | Path,
    title: str,
    source_url: str | None = None,
    model_size: str = "small",
    device: str = "auto",
    compute_type: str = "auto",
    language: str = "zh",
    on_segment: SegmentCallback | None = None,
) -> Transcript:
    """Transcribe audio with faster-whisper.

    ``on_segment`` is invoked with each finished ``TranscriptSegment`` and its
    index as soon as the model yields it, which lets callers stream the
    transcript to a browser while transcription is still running.
    """
    model = load_model(model_size, device, compute_type)
    segments, _info = model.transcribe(
        str(audio_path),
        language=language,
        vad_filter=True,
        beam_size=5,
        condition_on_previous_text=False,
    )

    transcript = Transcript.create(title=title, source_url=source_url, language=language)
    for index, segment in enumerate(segments):
        item = TranscriptSegment(
            start=float(segment.start),
            end=float(segment.end),
            text=segment.text.strip(),
        )
        transcript.segments.append(item)
        if on_segment is not None:
            on_segment(item, index)
    return transcript
