from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.shared import Pt

from .models import Transcript, format_seconds
from .summarizer import SummaryResult


def write_docx_report(
    transcript: Transcript,
    summary: SummaryResult,
    output_path: str | Path,
) -> Path:
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    document = Document()
    normal = document.styles["Normal"]
    normal.font.name = "Microsoft JhengHei"
    normal.font.size = Pt(11)

    document.add_heading(transcript.title, level=0)
    document.add_paragraph(f"來源：{transcript.source_url or '未提供'}")
    document.add_paragraph(f"建立時間：{transcript.created_at}")
    if summary.moda_mentions:
        document.add_paragraph("數發部相關關鍵字：" + "、".join(summary.moda_mentions))

    document.add_heading("會議紀錄摘要", level=1)
    for line in summary.markdown.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("### "):
            document.add_heading(stripped[4:], level=3)
        elif stripped.startswith("## "):
            document.add_heading(stripped[3:], level=2)
        elif stripped.startswith("# "):
            document.add_heading(stripped[2:], level=1)
        else:
            document.add_paragraph(stripped)

    document.add_page_break()
    document.add_heading("逐字稿", level=1)
    for segment in transcript.segments:
        text = segment.text.strip()
        if not text:
            continue
        stamp = f"[{format_seconds(segment.start)}-{format_seconds(segment.end)}]"
        speaker = f" {segment.speaker}：" if segment.speaker else " "
        document.add_paragraph(f"{stamp}{speaker}{text}")

    document.save(target)
    return target
