from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class CaptureError(RuntimeError):
    pass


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
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise CaptureError("ffmpeg was not found. Install ffmpeg before recording live streams.")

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
