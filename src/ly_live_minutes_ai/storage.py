from __future__ import annotations

import json
from pathlib import Path

from .models import Transcript, TranscriptSegment


def save_transcript(transcript: Transcript, path: str | Path) -> Path:
    target = Path(path)
    target.write_text(
        json.dumps(transcript.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return target


def load_transcript(path: str | Path) -> Transcript:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    transcript = Transcript(
        title=data["title"],
        source_url=data.get("source_url"),
        language=data.get("language", "zh"),
        created_at=data["created_at"],
        segments=[
            TranscriptSegment(
                start=float(item["start"]),
                end=float(item["end"]),
                text=item["text"],
                speaker=item.get("speaker"),
            )
            for item in data.get("segments", [])
        ],
    )
    return transcript
