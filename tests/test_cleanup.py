"""Tests for the outputs/ retention policy (cleanup module + JobManager wiring)."""

import os
import time
from pathlib import Path

from ly_live_minutes_ai.cleanup import cleanup_outputs

DAY = 24 * 3600


def make_job_dir(base: Path, name: str, age_seconds: float, now: float) -> Path:
    path = base / name
    path.mkdir(parents=True)
    (path / "transcript.json").write_text("{}", encoding="utf-8")
    stamp = now - age_seconds
    os.utime(path / "transcript.json", (stamp, stamp))
    os.utime(path, (stamp, stamp))
    return path


def test_removes_only_directories_older_than_retention(tmp_path):
    now = time.time()
    old = make_job_dir(tmp_path, "old", age_seconds=10 * DAY, now=now)
    fresh = make_job_dir(tmp_path, "fresh", age_seconds=1 * 3600, now=now)

    removed = cleanup_outputs(tmp_path, max_age_hours=72, keep_last=0, now=now)

    assert removed == [old]
    assert not old.exists()
    assert fresh.exists()


def test_keep_last_preserves_newest_even_if_old(tmp_path):
    now = time.time()
    oldest = make_job_dir(tmp_path, "oldest", age_seconds=10 * DAY, now=now)
    newer = make_job_dir(tmp_path, "newer", age_seconds=9 * DAY, now=now)

    removed = cleanup_outputs(tmp_path, max_age_hours=72, keep_last=1, now=now)

    assert removed == [oldest]
    assert newer.exists()


def test_skip_names_protects_active_jobs(tmp_path):
    now = time.time()
    active = make_job_dir(tmp_path, "active", age_seconds=10 * DAY, now=now)

    removed = cleanup_outputs(
        tmp_path, max_age_hours=72, keep_last=0, skip_names={"active"}, now=now
    )

    assert removed == []
    assert active.exists()


def test_zero_retention_disables_cleanup(tmp_path):
    now = time.time()
    old = make_job_dir(tmp_path, "old", age_seconds=30 * DAY, now=now)

    assert cleanup_outputs(tmp_path, max_age_hours=0, keep_last=0, now=now) == []
    assert old.exists()


def test_dry_run_reports_without_deleting(tmp_path):
    now = time.time()
    old = make_job_dir(tmp_path, "old", age_seconds=10 * DAY, now=now)

    removed = cleanup_outputs(tmp_path, max_age_hours=72, keep_last=0, dry_run=True, now=now)

    assert removed == [old]
    assert old.exists()


def test_recently_edited_artifact_keeps_directory_alive(tmp_path):
    # Proofreading rewrites transcript.json inside an old directory; the
    # freshest file mtime must count, not just the directory's own mtime.
    now = time.time()
    edited = make_job_dir(tmp_path, "edited", age_seconds=10 * DAY, now=now)
    (edited / "transcript.json").write_text('{"edited": true}', encoding="utf-8")

    removed = cleanup_outputs(tmp_path, max_age_hours=72, keep_last=0, now=now)

    assert removed == []
    assert edited.exists()


def test_missing_base_dir_is_a_noop(tmp_path):
    assert cleanup_outputs(tmp_path / "nope", max_age_hours=72, keep_last=0) == []


def test_env_defaults_are_used(tmp_path, monkeypatch):
    now = time.time()
    old = make_job_dir(tmp_path, "old", age_seconds=10 * DAY, now=now)
    monkeypatch.setenv("LY_MINUTES_RETENTION_HOURS", "48")
    monkeypatch.setenv("LY_MINUTES_KEEP_LAST", "0")

    removed = cleanup_outputs(tmp_path, now=now)

    assert removed == [old]


def test_job_manager_runs_cleanup_on_create(monkeypatch, tmp_path):
    from ly_live_minutes_ai import jobs
    from ly_live_minutes_ai.capture import SourceInfo
    from ly_live_minutes_ai.models import Transcript

    def fake_probe(url):
        return SourceInfo(url=url, is_live=False, title="測試", duration=10.0)

    def fake_download(url, output_path, duration=None):
        Path(output_path).write_bytes(b"RIFF")
        return Path(output_path)

    def fake_transcribe(audio_path, title, source_url=None, model_size="small", on_segment=None, **kwargs):
        return Transcript.create(title=title, source_url=source_url)

    monkeypatch.setattr(jobs, "probe_source", fake_probe)
    monkeypatch.setattr(jobs, "download_audio", fake_download)
    monkeypatch.setattr(jobs, "transcribe_audio", fake_transcribe)
    monkeypatch.setenv("LY_MINUTES_RETENTION_HOURS", "72")
    monkeypatch.setenv("LY_MINUTES_KEEP_LAST", "0")

    base = tmp_path / "web"
    now = time.time()
    stale = make_job_dir(base, "stalejob00001", age_seconds=10 * DAY, now=now)

    manager = jobs.JobManager(base_dir=base)
    job = manager.create(jobs.JobParams(url="https://youtu.be/x", title="測試", summarizer="none"))
    list(job.stream())  # run to completion

    assert not stale.exists()  # 過期任務目錄已被回收
    assert Path(job.artifacts["transcript"]).exists()  # 新任務不受影響
