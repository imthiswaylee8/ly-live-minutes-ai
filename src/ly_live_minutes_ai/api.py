from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from .capture import record_audio
from .models import ensure_output_dir
from .report import write_docx_report
from .storage import save_transcript
from .summarizer import summarize
from .transcriber import transcribe_audio


app = FastAPI(title="ly-live-minutes-ai", version="0.1.0")


class RunRequest(BaseModel):
    url: str
    title: str = "立法院直播會議紀錄"
    duration: int | None = Field(default=600, description="Recording duration in seconds.")
    output: str = "outputs/api-session"
    whisper_model: str = "small"
    summarizer: str = "ollama"
    summary_model: str | None = None


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    return """
<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>ly-live-minutes-ai</title>
  <style>
    body { font-family: "Microsoft JhengHei", system-ui, sans-serif; margin: 32px; color: #18202a; }
    main { max-width: 760px; margin: 0 auto; }
    label { display: block; margin-top: 16px; font-weight: 700; }
    input, select { width: 100%; box-sizing: border-box; padding: 10px; margin-top: 6px; }
    button { margin-top: 20px; padding: 10px 16px; cursor: pointer; }
    pre { background: #f4f6f8; padding: 16px; overflow: auto; }
  </style>
</head>
<body>
<main>
  <h1>ly-live-minutes-ai</h1>
  <form id="job-form">
    <label>直播或影音 URL
      <input name="url" value="https://ivod.ly.gov.tw/" required>
    </label>
    <label>會議標題
      <input name="title" value="立法院數發部相關會議" required>
    </label>
    <label>錄製秒數
      <input name="duration" type="number" value="600" min="10">
    </label>
    <label>Whisper 模型
      <select name="whisper_model">
        <option value="small">small</option>
        <option value="medium">medium</option>
        <option value="large-v3">large-v3</option>
      </select>
    </label>
    <label>摘要服務
      <select name="summarizer">
        <option value="ollama">Ollama</option>
        <option value="openai">OpenAI</option>
      </select>
    </label>
    <button type="submit">開始產生會議紀錄</button>
  </form>
  <h2>結果</h2>
  <pre id="result">尚未執行</pre>
</main>
<script>
document.querySelector("#job-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.currentTarget);
  const payload = Object.fromEntries(form.entries());
  payload.duration = Number(payload.duration);
  document.querySelector("#result").textContent = "處理中，請稍候...";
  const response = await fetch("/jobs/run", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  });
  document.querySelector("#result").textContent = JSON.stringify(await response.json(), null, 2);
});
</script>
</body>
</html>
"""


@app.post("/jobs/run")
def run_job(request: RunRequest) -> dict[str, str]:
    output = ensure_output_dir(request.output)
    audio_path = record_audio(request.url, output / "audio.wav", duration=request.duration)
    transcript = transcribe_audio(
        audio_path,
        title=request.title,
        source_url=request.url,
        model_size=request.whisper_model,
    )
    transcript_path = save_transcript(transcript, output / "transcript.json")
    result = summarize(transcript, provider=request.summarizer, model=request.summary_model)
    summary_path = Path(output) / "summary.md"
    summary_path.write_text(result.markdown, encoding="utf-8")
    report_path = write_docx_report(transcript, result, output / "report.docx")
    return {
        "audio": str(audio_path),
        "transcript": str(transcript_path),
        "summary": str(summary_path),
        "report": str(report_path),
    }
