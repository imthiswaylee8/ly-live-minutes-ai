from __future__ import annotations

import os
from pathlib import Path

from .models import TranscriptSegment

# Diarization modes accepted across the app.
OFF = "off"
ESTIMATE = "estimate"
PYANNOTE = "pyannote"
MODES = (OFF, ESTIMATE, PYANNOTE)


def next_estimated_speaker(
    segment: TranscriptSegment,
    prev_end: float | None,
    turn: int,
    gap_threshold: float = 1.2,
) -> int:
    """Return the speaker-turn number for ``segment`` using a pause heuristic.

    This is a lightweight *estimate*, not real speaker identification: the turn
    counter is bumped whenever the silence before a segment is longer than
    ``gap_threshold`` seconds. It can be applied incrementally while the
    transcript is still streaming. For real speaker identity use
    :func:`diarize_with_pyannote`.
    """
    if prev_end is None or (segment.start - prev_end) > gap_threshold:
        turn += 1
    segment.speaker = f"發言者 {turn}"
    return turn


def estimate_speakers_by_pause(
    segments: list[TranscriptSegment], gap_threshold: float = 1.2
) -> list[TranscriptSegment]:
    """Apply the pause-based speaker estimate to a whole transcript."""
    prev_end: float | None = None
    turn = 0
    for segment in segments:
        turn = next_estimated_speaker(segment, prev_end, turn, gap_threshold)
        prev_end = segment.end
    return segments


def diarize_with_pyannote(
    audio_path: str | Path,
    segments: list[TranscriptSegment],
    hf_token: str | None = None,
) -> list[TranscriptSegment]:
    """Assign real speaker labels using pyannote.audio (optional dependency).

    Requires ``pip install ly-live-minutes-ai[diarize]`` and a Hugging Face
    access token with the pyannote model licence accepted.
    """
    from pyannote.audio import Pipeline  # type: ignore

    token = hf_token or os.getenv("HUGGINGFACE_TOKEN") or os.getenv("HF_TOKEN")
    pipeline = Pipeline.from_pretrained(
        "pyannote/speaker-diarization-3.1", use_auth_token=token
    )
    diarization = pipeline(str(audio_path))

    turns: list[tuple[float, float, str]] = [
        (turn.start, turn.end, label)
        for turn, _track, label in diarization.itertracks(yield_label=True)
    ]

    label_names: dict[str, str] = {}

    def display_name(label: str) -> str:
        if label not in label_names:
            label_names[label] = f"發言者 {chr(ord('A') + len(label_names))}"
        return label_names[label]

    for segment in segments:
        midpoint = (segment.start + segment.end) / 2
        match = _label_at(turns, midpoint)
        segment.speaker = display_name(match) if match else None
    return segments


def _label_at(turns: list[tuple[float, float, str]], time: float) -> str | None:
    for start, end, label in turns:
        if start <= time <= end:
            return label
    # Fall back to the nearest turn so every segment still gets a speaker.
    nearest: str | None = None
    best = float("inf")
    for start, end, label in turns:
        distance = min(abs(time - start), abs(time - end))
        if distance < best:
            best = distance
            nearest = label
    return nearest


def assign_speakers(
    audio_path: str | Path,
    segments: list[TranscriptSegment],
    mode: str = ESTIMATE,
    hf_token: str | None = None,
) -> list[TranscriptSegment]:
    """Label ``segments`` with speakers according to ``mode``.

    Falls back to the pause-based estimate if pyannote is unavailable so the
    pipeline never breaks just because the optional dependency is missing.
    """
    if mode == OFF:
        return segments
    if mode == PYANNOTE:
        try:
            return diarize_with_pyannote(audio_path, segments, hf_token)
        except Exception:
            return estimate_speakers_by_pause(segments)
    return estimate_speakers_by_pause(segments)
