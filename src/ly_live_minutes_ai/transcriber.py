from __future__ import annotations

from pathlib import Path

from .models import Transcript, TranscriptSegment


class TranscriptionError(RuntimeError):
    pass


def transcribe_audio(
    audio_path: str | Path,
    title: str,
    source_url: str | None = None,
    model_size: str = "small",
    device: str = "auto",
    compute_type: str = "auto",
    language: str = "zh",
) -> Transcript:
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise TranscriptionError("Install faster-whisper to transcribe audio.") from exc

    model = WhisperModel(model_size, device=device, compute_type=compute_type)
    segments, _info = model.transcribe(
        str(audio_path),
        language=language,
        vad_filter=True,
        beam_size=5,
        condition_on_previous_text=False,
    )

    transcript = Transcript.create(title=title, source_url=source_url, language=language)
    for segment in segments:
        transcript.segments.append(
            TranscriptSegment(
                start=float(segment.start),
                end=float(segment.end),
                text=segment.text.strip(),
            )
        )
    return transcript
