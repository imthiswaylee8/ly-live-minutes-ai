"""Retention policy for the ``outputs/`` directory.

Each web job writes its artifacts (audio, transcript, report) into its own
subdirectory under ``outputs/web``, so a long-running server accumulates
gigabytes of stale audio. ``cleanup_outputs`` removes job directories that
are older than a retention window while always keeping the most recent ones,
and never touches directories whose job is still running.

Defaults come from environment variables so both the WebUI and Docker
deployments can tune retention without code changes:

- ``LY_MINUTES_RETENTION_HOURS`` — delete job directories older than this
  many hours (default 72). Zero or negative disables cleanup entirely.
- ``LY_MINUTES_KEEP_LAST`` — always keep at least this many of the most
  recent job directories regardless of age (default 20).
"""

from __future__ import annotations

import os
import shutil
import time
from collections.abc import Iterable
from pathlib import Path

DEFAULT_RETENTION_HOURS = 72.0
DEFAULT_KEEP_LAST = 20

RETENTION_HOURS_ENV = "LY_MINUTES_RETENTION_HOURS"
KEEP_LAST_ENV = "LY_MINUTES_KEEP_LAST"


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def retention_hours_from_env() -> float:
    return _env_float(RETENTION_HOURS_ENV, DEFAULT_RETENTION_HOURS)


def keep_last_from_env() -> int:
    return _env_int(KEEP_LAST_ENV, DEFAULT_KEEP_LAST)


def _last_activity(path: Path) -> float:
    """Newest mtime among the directory and its direct children.

    Proofreading rewrites transcript.json/report.docx without touching the
    directory's own mtime, so a recently edited job must count as fresh.
    """
    newest = path.stat().st_mtime
    try:
        for child in path.iterdir():
            try:
                newest = max(newest, child.stat().st_mtime)
            except OSError:
                continue
    except OSError:
        pass
    return newest


def cleanup_outputs(
    base_dir: str | Path,
    *,
    max_age_hours: float | None = None,
    keep_last: int | None = None,
    skip_names: Iterable[str] = (),
    dry_run: bool = False,
    now: float | None = None,
) -> list[Path]:
    """Delete stale job directories under ``base_dir``; return what was removed.

    A directory is removed only when it is older than ``max_age_hours`` AND
    outside the ``keep_last`` most recently active directories. Names listed
    in ``skip_names`` (e.g. still-running job ids) are never removed. With
    ``dry_run`` the doomed paths are returned but nothing is deleted.
    """
    if max_age_hours is None:
        max_age_hours = retention_hours_from_env()
    if keep_last is None:
        keep_last = keep_last_from_env()
    if max_age_hours <= 0:
        return []

    base = Path(base_dir)
    if not base.is_dir():
        return []

    skip = set(skip_names)
    candidates = [
        (entry, _last_activity(entry))
        for entry in base.iterdir()
        if entry.is_dir() and entry.name not in skip
    ]
    candidates.sort(key=lambda item: item[1], reverse=True)

    cutoff = (time.time() if now is None else now) - max_age_hours * 3600
    removed: list[Path] = []
    for entry, activity in candidates[max(keep_last, 0):]:
        if activity >= cutoff:
            continue
        if not dry_run:
            shutil.rmtree(entry, ignore_errors=True)
        removed.append(entry)
    return removed
