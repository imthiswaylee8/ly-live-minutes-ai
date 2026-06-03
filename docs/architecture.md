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

- `capture.py`: resolves a web page or media URL and records mono 16 kHz WAV audio.
- `transcriber.py`: transcribes audio with faster-whisper.
- `summarizer.py`: builds the Legislative Yuan / MODA prompt and calls Ollama or OpenAI.
- `report.py`: generates a Word document for manual editing.
- `cli.py`: command-line workflow.
- `api.py`: FastAPI app and minimal browser UI.

## Roadmap

- Add speaker diarization with pyannote or WhisperX.
- Add live chunk transcription for long-running hearings.
- Add job queue and resumable background tasks.
- Add IVOD search integration and metadata import.
- Add report templates for committees, budget reviews, and interpellation sessions.
- Add human correction workflow before final Word export.
