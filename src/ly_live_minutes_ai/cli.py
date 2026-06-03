from __future__ import annotations

import argparse
from pathlib import Path

from .models import ensure_output_dir


def add_common_summary_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--summarizer", choices=["ollama", "openai"], default="ollama")
    parser.add_argument("--summary-model", default=None)


def command_record(args: argparse.Namespace) -> None:
    from .capture import record_audio

    output = ensure_output_dir(args.output)
    audio_path = record_audio(args.url, output / "audio.wav", duration=args.duration)
    print(audio_path)


def command_transcribe(args: argparse.Namespace) -> None:
    from .storage import save_transcript
    from .transcriber import transcribe_audio

    output = ensure_output_dir(args.output)
    transcript = transcribe_audio(
        args.audio,
        title=args.title,
        source_url=args.url,
        model_size=args.model,
        device=args.device,
        compute_type=args.compute_type,
    )
    print(save_transcript(transcript, output / "transcript.json"))


def command_summarize(args: argparse.Namespace) -> None:
    from .report import write_docx_report
    from .storage import load_transcript
    from .summarizer import summarize

    output = ensure_output_dir(args.output)
    transcript = load_transcript(args.transcript)
    result = summarize(transcript, provider=args.summarizer, model=args.summary_model)
    summary_path = output / "summary.md"
    summary_path.write_text(result.markdown, encoding="utf-8")
    print(summary_path)
    print(write_docx_report(transcript, result, output / "report.docx"))


def command_run(args: argparse.Namespace) -> None:
    from .capture import record_audio
    from .report import write_docx_report
    from .storage import save_transcript
    from .summarizer import summarize
    from .transcriber import transcribe_audio

    output = ensure_output_dir(args.output)
    audio_path = record_audio(args.url, output / "audio.wav", duration=args.duration)
    transcript = transcribe_audio(
        audio_path,
        title=args.title,
        source_url=args.url,
        model_size=args.model,
        device=args.device,
        compute_type=args.compute_type,
    )
    transcript_path = save_transcript(transcript, output / "transcript.json")
    result = summarize(transcript, provider=args.summarizer, model=args.summary_model)
    (output / "summary.md").write_text(result.markdown, encoding="utf-8")
    report_path = write_docx_report(transcript, result, output / "report.docx")
    print(f"audio={audio_path}")
    print(f"transcript={transcript_path}")
    print(f"report={report_path}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ly-minutes",
        description="Legislative Yuan live transcription and meeting-minutes assistant.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    record = subparsers.add_parser("record")
    record.add_argument("--url", required=True)
    record.add_argument("--duration", type=int, default=None)
    record.add_argument("--output", default="outputs/session")
    record.set_defaults(func=command_record)

    transcribe = subparsers.add_parser("transcribe")
    transcribe.add_argument("--audio", type=Path, required=True)
    transcribe.add_argument("--title", required=True)
    transcribe.add_argument("--url", default=None)
    transcribe.add_argument("--model", default="small")
    transcribe.add_argument("--device", default="auto")
    transcribe.add_argument("--compute-type", default="auto")
    transcribe.add_argument("--output", default="outputs/session")
    transcribe.set_defaults(func=command_transcribe)

    summary = subparsers.add_parser("summarize")
    summary.add_argument("--transcript", type=Path, required=True)
    summary.add_argument("--output", default="outputs/session")
    add_common_summary_args(summary)
    summary.set_defaults(func=command_summarize)

    run = subparsers.add_parser("run")
    run.add_argument("--url", required=True)
    run.add_argument("--title", required=True)
    run.add_argument("--duration", type=int, default=None)
    run.add_argument("--model", default="small")
    run.add_argument("--device", default="auto")
    run.add_argument("--compute-type", default="auto")
    run.add_argument("--output", default="outputs/session")
    add_common_summary_args(run)
    run.set_defaults(func=command_run)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
