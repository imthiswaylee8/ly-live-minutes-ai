from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass
class TranscriptSegment:
    start: float
    end: float
    text: str
    speaker: str | None = None


@dataclass
class Transcript:
    title: str
    source_url: str | None
    language: str
    created_at: str
    segments: list[TranscriptSegment] = field(default_factory=list)

    @classmethod
    def create(cls, title: str, source_url: str | None, language: str = "zh") -> "Transcript":
        return cls(
            title=title,
            source_url=source_url,
            language=language,
            created_at=datetime.now().isoformat(timespec="seconds"),
        )

    def text(self) -> str:
        lines = []
        for item in self.segments:
            content = item.text.strip()
            if not content:
                continue
            stamp = f"[{format_seconds(item.start)}-{format_seconds(item.end)}]"
            speaker = f" {item.speaker}：" if item.speaker else " "
            lines.append(f"{stamp}{speaker}{content}")
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["segments"] = [asdict(segment) for segment in self.segments]
        return data


def format_seconds(seconds: float) -> str:
    total = max(0, int(seconds))
    hours = total // 3600
    minutes = (total % 3600) // 60
    secs = total % 60
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def ensure_output_dir(path: str | Path) -> Path:
    output = Path(path)
    output.mkdir(parents=True, exist_ok=True)
    return output
