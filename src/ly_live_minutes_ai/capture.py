from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


class CaptureError(RuntimeError):
    pass


@dataclass
class SourceInfo:
    url: str
    is_live: bool = False
    title: str | None = None
    duration: float | None = None


SourceCallback = Callable[[SourceInfo], None]


def _require_ffmpeg() -> str:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise CaptureError("ffmpeg was not found. Install ffmpeg before capturing audio.")
    return ffmpeg


def probe_source(url: str) -> SourceInfo:
    """Inspect a URL with yt-dlp to learn whether it is a live stream."""
    try:
        import yt_dlp
    except ImportError:
        return SourceInfo(url=url)

    options = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "format": "bestaudio/best",
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception:
        return SourceInfo(url=url)

    if not info:
        return SourceInfo(url=url)

    duration = info.get("duration")
    return SourceInfo(
        url=url,
        is_live=bool(info.get("is_live")),
        title=info.get("title"),
        duration=float(duration) if duration else None,
    )


def resolve_stream_url(url: str) -> str:
    """Resolve a page URL to a direct media URL when yt-dlp supports it."""
    try:
        import yt_dlp
    except ImportError:
        return url

    options = {
        "quiet": True,
        "no_warnings": True,
        "format": "bestaudio/best",
        "skip_download": True,
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception:
        return url

    if not info:
        return url

    if info.get("url"):
        return str(info["url"])

    formats = info.get("formats") or []
    hls_formats = [
        item
        for item in formats
        if item.get("url") and ("m3u8" in item.get("protocol", "") or ".m3u8" in item["url"])
    ]
    if hls_formats:
        return str(hls_formats[-1]["url"])

    audio_formats = [item for item in formats if item.get("url") and item.get("acodec") != "none"]
    if audio_formats:
        return str(audio_formats[-1]["url"])

    return url


def record_audio(source_url: str, output_path: str | Path, duration: int | None = None) -> Path:
    """Record a (live) stream to a mono 16 kHz WAV with ffmpeg."""
    ffmpeg = _require_ffmpeg()

    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    direct_url = resolve_stream_url(source_url)
    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        direct_url,
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
    ]
    if duration:
        command.extend(["-t", str(duration)])
    command.extend(["-f", "wav", str(target)])

    result = subprocess.run(command, check=False)
    if result.returncode != 0:
        raise CaptureError(f"ffmpeg failed to record audio from: {source_url}")
    return target


def download_audio(source_url: str, output_path: str | Path, duration: int | None = None) -> Path:
    """Download a non-live video/audio (e.g. a normal YouTube video) to WAV.

    yt-dlp fetches the best audio track, then ffmpeg converts it to the mono
    16 kHz WAV that faster-whisper expects.
    """
    try:
        import yt_dlp
    except ImportError as exc:
        raise CaptureError("Install yt-dlp to download audio from video URLs.") from exc

    ffmpeg = _require_ffmpeg()
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    download_stem = target.with_name(target.stem + ".src")
    options = {
        "quiet": True,
        "no_warnings": True,
        "format": "bestaudio/best",
        "outtmpl": str(download_stem) + ".%(ext)s",
        "noplaylist": True,
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            ydl.download([source_url])
    except Exception as exc:  # noqa: BLE001 - surface a clean capture error
        raise CaptureError(f"yt-dlp failed to download audio from: {source_url}") from exc

    downloaded = next(iter(target.parent.glob(download_stem.name + ".*")), None)
    if downloaded is None:
        raise CaptureError(f"No audio file was produced for: {source_url}")

    command = [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(downloaded),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
    ]
    if duration:
        command.extend(["-t", str(duration)])
    command.extend(["-f", "wav", str(target)])

    result = subprocess.run(command, check=False)
    downloaded.unlink(missing_ok=True)
    if result.returncode != 0:
        raise CaptureError(f"ffmpeg failed to convert audio from: {source_url}")
    return target


def acquire_audio(
    source_url: str,
    output_path: str | Path,
    duration: int | None = None,
    on_source: SourceCallback | None = None,
) -> Path:
    """Fetch audio from any supported URL, choosing the right strategy.

    Live streams are recorded for ``duration`` seconds; non-live videos (a
    normal YouTube clip, an MP4, etc.) are downloaded in full and trimmed to
    ``duration`` when provided.
    """
    info = probe_source(source_url)
    if on_source is not None:
        on_source(info)

    if info.is_live:
        return record_audio(source_url, output_path, duration=duration)
    return download_audio(source_url, output_path, duration=duration)
