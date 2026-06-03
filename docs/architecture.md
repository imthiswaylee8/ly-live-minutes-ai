# Architecture

## Project Choice

The closest open-source fit for this use case is the live transcription pattern used by OpenTransLive: accept a live media source, transcribe speech, and publish transcript output. This project rebuilds that pattern for a more specific Taiwan Legislative Yuan workflow:

- Legislative Yuan IVOD / Parliamentary TV live sources.
- Traditional Chinese transcription.
- MODA-related policy issue extraction.
- Meeting minutes and follow-up tracking.
- Word report output for manual revision.

The implementation is original and does not copy code from OpenTransLive, Meetily, OpenWhispr, or Millet.

## Data Flow

```text
Live page / m3u8 / media URL
  -> yt-dlp URL resolution
  -> ffmpeg audio recording
  -> faster-whisper transcription
  -> Ollama or OpenAI summarization
  -> Markdown summary
  -> Word report
```

## Modules

- `capture.py`: probes a URL (live vs. normal video) and acquires mono 16 kHz WAV audio — live streams are recorded, normal videos downloaded.
- `transcriber.py`: transcribes audio with faster-whisper, streaming each segment via a callback. Caches loaded models and auto-selects CPU `int8` / GPU `float16`.
- `diarization.py`: speaker labelling — pause-based estimate (default) or optional pyannote.
- `summarizer.py`: builds the Legislative Yuan / MODA prompt and calls Ollama or OpenAI.
- `report.py`: generates a Word document for manual editing.
- `jobs.py`: background job manager with an append-only event log for Server-Sent Events; serializes the heavy transcription stage.
- `web.py`: the single-page live browser UI (served at `/`).
- `cli.py`: command-line workflow plus `serve` to launch the WebUI.
- `api.py`: FastAPI app — job creation, SSE event stream, and artifact downloads.

## Live job flow (WebUI)

```text
POST /jobs            -> create job, start background thread
GET  /jobs/{id}/events -> SSE: status / segment / summary / done events
GET  /jobs/{id}/download/{kind} -> report.docx | transcript.json | summary.md
```

## Roadmap

- Done: live streaming WebUI, background job queue, pause-based speaker estimate, normal-video (YouTube) support, model caching.
- Add concurrent live chunk transcription (transcribe while still recording) for long hearings.
- Add IVOD search integration and metadata import.
- Add report templates for committees, budget reviews, and interpellation sessions.
- Add human correction workflow before final Word export.
- Add automatic cleanup / retention policy for the `outputs/` directory.
