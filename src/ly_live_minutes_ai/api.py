from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

from .ivod import search_ivod
from .jobs import JobManager, JobParams
from .web import INDEX_HTML

app = FastAPI(title="ly-live-minutes-ai", version="0.3.2")
manager = JobManager()


class RunRequest(BaseModel):
    url: str
    title: str = "立法院直播會議紀錄"
    duration: int | None = Field(default=600, description="Live max seconds; ignored for normal videos.")
    whisper_model: str = "small"
    diarize: str = "estimate"
    summarizer: str = "ollama"
    summary_model: str | None = None
    hf_token: str | None = None
    segment_seconds: int = Field(default=20, ge=5, le=120, description="Live chunk length in seconds.")


class SegmentEdit(BaseModel):
    index: int
    text: str | None = None
    speaker: str | None = None


class TranscriptEdit(BaseModel):
    segments: list[SegmentEdit]


_DOWNLOADS = {
    "report": ("report.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    "transcript": ("transcript.json", "application/json"),
    "summary": ("summary.md", "text/markdown"),
}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return INDEX_HTML


@app.post("/jobs")
def create_job(request: RunRequest) -> dict[str, str]:
    params = JobParams(
        url=request.url,
        title=request.title,
        duration=request.duration,
        whisper_model=request.whisper_model,
        diarize=request.diarize,
        summarizer=request.summarizer,
        summary_model=request.summary_model,
        hf_token=request.hf_token,
        segment_seconds=request.segment_seconds,
    )
    job = manager.create(params)
    return {"job_id": job.id}


@app.post("/jobs/{job_id}/stop")
def stop_job(job_id: str) -> dict[str, str]:
    job = manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    job.request_stop()
    return {"status": "stopping"}


@app.post("/jobs/{job_id}/transcript")
def save_transcript_edits(job_id: str, edits: TranscriptEdit) -> dict[str, object]:
    job = manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.transcript is None:
        raise HTTPException(status_code=409, detail="Transcript not ready")
    payload = [edit.model_dump(exclude_none=True) for edit in edits.segments]
    count = job.apply_edits(payload)
    return {"status": "saved", "count": count}


@app.get("/ivod/search")
def ivod_search(q: str, limit: int = 20) -> dict[str, object]:
    if not q.strip():
        raise HTTPException(status_code=400, detail="Empty query")
    try:
        return {"results": search_ivod(q, limit=limit)}
    except Exception as exc:  # noqa: BLE001 - surface a clean error to the UI
        raise HTTPException(status_code=502, detail=f"IVOD 查詢失敗：{exc}") from exc


@app.get("/jobs/{job_id}/events")
def job_events(job_id: str) -> StreamingResponse:
    job = manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    def event_stream():
        for event in job.stream():
            if event is None:
                yield ": ping\n\n"
            else:
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(event_stream(), media_type="text/event-stream", headers=headers)


@app.get("/jobs/{job_id}/download/{kind}")
def download_artifact(job_id: str, kind: str) -> FileResponse:
    job = manager.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if kind not in _DOWNLOADS:
        raise HTTPException(status_code=400, detail="Unknown artifact")
    path = job.artifacts.get(kind)
    if not path or not Path(path).exists():
        raise HTTPException(status_code=404, detail="Artifact not ready")
    filename, media_type = _DOWNLOADS[kind]
    return FileResponse(path, media_type=media_type, filename=f"{job_id}-{filename}")
