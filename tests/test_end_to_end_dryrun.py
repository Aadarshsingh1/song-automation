from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from src.config import Settings, load_settings
from src.daily_generate import run_daily_batch
from src.db import SQLiteRepository
from src.process_upload import process_song_upload
from src.scheduler import compute_next_publish_slot, compute_short_publish_slot, format_rfc3339_utc
from src.video_renderer import get_audio_duration


def test_full_end_to_end_dry_run(tmp_path: Path) -> None:
    base = load_settings()
    settings = Settings(
        **{
            **base.__dict__,
            "dry_run": True,
            "db_backend": "local",
            "local_db_path": tmp_path / "data" / "songs.db",
            "storage_backend": "local",
            "local_storage_dir": tmp_path / "data" / "media",
            "output_dir": tmp_path / "output",
            "email_provider": "file",
            "enable_shorts": True,
            "short_duration_seconds": 35,
            "upload_gap_days": 2,
            "publish_time_ist": "20:00",
        }
    )

    # 1. Generate 2 songs (42s each so RMS hook detector genuinely selects a 35s chorus window)
    summary = run_daily_batch(settings, count=2, dry_run_duration=42.0)
    assert summary["songs_created"] == 2
    assert len(summary["song_ids"]) == 2
    assert Path(summary["email_result"]).exists()

    digest_html = Path(summary["email_result"]).read_text(encoding="utf-8")
    assert "/review?batch=" in digest_html
    assert "/approve" not in digest_html

    repo = SQLiteRepository(settings.local_db_path)
    song1_id, song2_id = summary["song_ids"]
    song1 = repo.get_song(song1_id)
    assert song1 is not None

    # Verify rendered media artifacts exist and have valid specs
    full_mp4 = settings.local_storage_dir / song1["video_key"]
    short_mp4 = settings.local_storage_dir / song1["short_video_key"]
    thumb_jpg = settings.local_storage_dir / song1["thumb_key"]
    audio_mp3 = settings.local_storage_dir / song1["audio_key"]

    for p in (full_mp4, short_mp4, thumb_jpg, audio_mp3):
        assert p.exists() and p.stat().st_size > 10_000, f"Missing or tiny output: {p}"

    with Image.open(thumb_jpg) as img:
        assert img.size == (1280, 720)
    assert thumb_jpg.stat().st_size < 2_000_000

    full_dur = get_audio_duration(full_mp4)
    short_dur = get_audio_duration(short_mp4)
    assert 40.0 <= full_dur <= 44.0, f"Unexpected full MP4 duration: {full_dur}"
    assert 33.5 <= short_dur <= 36.5, f"Unexpected Short MP4 duration: {short_dur}"

    # 2. Approve both songs with automatic +2-day queue spacing
    now = datetime(2026, 12, 30, 4, 0, tzinfo=timezone.utc)
    slot1 = compute_next_publish_slot(None, upload_gap_days=2, publish_time_ist="20:00", now_utc=now)
    short1 = compute_short_publish_slot(slot1, offset_hours=3, now_utc=now)
    assert repo.approve_song_atomic(song1_id, format_rfc3339_utc(slot1), format_rfc3339_utc(short1))

    latest = repo.get_latest_scheduled_publish_at()
    slot2 = compute_next_publish_slot(latest, upload_gap_days=2, publish_time_ist="20:00", now_utc=now)
    short2 = compute_short_publish_slot(slot2, offset_hours=3, now_utc=now)
    assert repo.approve_song_atomic(song2_id, format_rfc3339_utc(slot2), format_rfc3339_utc(short2))

    # Confirm exact 2-day spacing
    assert format_rfc3339_utc(slot1) == "2026-12-30T14:30:00Z"
    assert format_rfc3339_utc(slot2) == "2027-01-01T14:30:00Z"

    # 3. Upload both via process_upload (dry-run YouTube IDs + confirmation HTML emails)
    up1 = process_song_upload(settings, song1_id)
    up2 = process_song_upload(settings, song2_id)
    assert up1["status"] == "published"
    assert up1["youtube_video_id"].startswith("DRY_")
    assert up1["youtube_short_id"].startswith("DRY_")
    assert up2["youtube_video_id"] != up1["youtube_video_id"]
    assert (settings.output_dir / f"{song1_id}_uploaded.html").exists()
