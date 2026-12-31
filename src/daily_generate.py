from __future__ import annotations

import argparse
import secrets
from datetime import datetime
from pathlib import Path
from typing import Any

from src.config import Settings, load_settings
from src.cover_art import generate_cover_and_thumbnail
from src.db import BaseRepository, create_repository
from src.email_notifier import build_daily_digest_html, send_email
from src.idea_generator import generate_song_concepts
from src.music_generator import generate_song_audio
from src.scheduler import IST
from src.storage import BaseStorage, create_storage
from src.video_renderer import get_audio_duration, render_full_video, render_short_video


def prune_old_media(settings: Settings, repo: BaseRepository, storage: BaseStorage) -> int:
    pruned = 0
    for row in repo.get_prunable_songs(settings.prune_videos_after_days):
        for col in ("video_key", "short_video_key"):
            key = row.get(col)
            if key:
                try:
                    storage.delete_object(key)
                except Exception:  # noqa: BLE001
                    pass
        repo.mark_pruned(row["id"])
        pruned += 1
    return pruned


def run_daily_batch(
    settings: Settings,
    count: int | None = None,
    dry_run_duration: float = 45.0,
) -> dict[str, Any]:
    repo = create_repository(settings)
    storage = create_storage(settings)

    n_songs = count if count is not None else settings.songs_per_day
    today_ist = datetime.now(IST).strftime("%Y-%m-%d")
    raw_batch_token = secrets.token_urlsafe(24)

    batch_id = repo.create_batch(
        batch_date=today_ist,
        channel_name=settings.channel_name,
        raw_token=raw_batch_token,
        expires_days=14,
    )
    recent_titles = repo.get_recent_titles(limit=30)
    concepts = generate_song_concepts(
        settings=settings,
        count=n_songs,
        recent_titles=recent_titles,
        force_fallback=settings.dry_run,
    )

    work_dir = settings.output_dir / batch_id
    work_dir.mkdir(parents=True, exist_ok=True)
    saved_songs: list[dict[str, Any]] = []

    for idx, concept in enumerate(concepts, start=1):
        stem = f"song_{idx:02d}"
        audio_path = work_dir / f"{stem}.mp3"
        cover_path = work_dir / f"{stem}_cover.png"
        thumb_path = work_dir / f"{stem}_thumb.jpg"
        video_path = work_dir / f"{stem}_full.mp4"
        short_path = work_dir / f"{stem}_short.mp4"

        print(f"[{idx}/{n_songs}] Generating audio: {concept.title}")
        generate_song_audio(
            settings=settings,
            concept=concept,
            output_mp3=audio_path,
            seed=idx + int(today_ist.replace("-", "")) % 997,
            dry_run_duration=dry_run_duration,
        )
        duration = get_audio_duration(audio_path)

        print(f"[{idx}/{n_songs}] Generating cover art & thumbnail...")
        generate_cover_and_thumbnail(
            settings=settings,
            concept=concept,
            cover_png_path=cover_path,
            thumb_jpg_path=thumb_path,
            seed=idx + int(today_ist.replace("-", "")) % 997,
        )

        print(f"[{idx}/{n_songs}] Rendering 1080p full MP4 with waveform...")
        render_full_video(cover_png=cover_path, audio_mp3=audio_path, output_mp4=video_path)

        short_key: str | None = None
        if settings.enable_shorts:
            print(f"[{idx}/{n_songs}] Auto-cutting {settings.short_duration_seconds}s vertical YouTube Short...")
            render_short_video(
                cover_png=cover_path,
                audio_mp3=audio_path,
                output_short_mp4=short_path,
                concept=concept,
                channel_name=settings.channel_name,
                clip_duration=float(settings.short_duration_seconds),
            )
            short_key = storage.upload_file(short_path, f"{batch_id}/{stem}_short.mp4", "video/mp4")

        audio_key = storage.upload_file(audio_path, f"{batch_id}/{stem}.mp3", "audio/mpeg")
        thumb_key = storage.upload_file(thumb_path, f"{batch_id}/{stem}_thumb.jpg", "image/jpeg")
        video_key = storage.upload_file(video_path, f"{batch_id}/{stem}_full.mp4", "video/mp4")

        song_record: dict[str, Any] = {
            "batch_id": batch_id,
            "batch_date": today_ist,
            "slot_index": idx,
            "title": concept.title,
            "hook_line": concept.hook_line,
            "mood": concept.mood,
            "genre_tags": concept.genre_tags,
            "bpm": concept.bpm,
            "duration_seconds": round(duration, 2),
            "description": concept.description,
            "tags": concept.tags,
            "lyrics": concept.lyrics,
            "lyria_prompt": concept.lyria_prompt,
            "cover_prompt": concept.cover_prompt,
            "audio_key": audio_key,
            "video_key": video_key,
            "short_video_key": short_key,
            "thumb_key": thumb_key,
            "status": "pending_approval",
        }
        song_id = repo.insert_song(song_record)
        song_record["id"] = song_id
        saved_songs.append(song_record)

    review_url = f"{settings.review_base_url}/review?batch={batch_id}&token={raw_batch_token}"
    email_html = build_daily_digest_html(
        settings=settings,
        batch_date=today_ist,
        batch_id=batch_id,
        review_url=review_url,
        songs=saved_songs,
    )
    email_result = send_email(
        settings=settings,
        subject=f"[{settings.channel_name}] {len(saved_songs)} Songs Ready for Review ({today_ist})",
        html_body=email_html,
        preview_filename=f"{batch_id}_digest.html",
    )

    pruned_count = prune_old_media(settings, repo, storage)

    return {
        "batch_id": batch_id,
        "batch_date": today_ist,
        "review_url": review_url,
        "email_result": email_result,
        "songs_created": len(saved_songs),
        "song_ids": [s["id"] for s in saved_songs],
        "pruned_old_items": pruned_count,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate daily Hindi Lofi batch and send approval email.")
    parser.add_argument("--dry-run", action="store_true", help="Run offline with synthetic lofi audio & local storage/db")
    parser.add_argument("--count", type=int, default=None, help="Override SONGS_PER_DAY")
    parser.add_argument("--demo-duration", type=float, default=45.0, help="Dry-run audio duration in seconds")
    args = parser.parse_args()

    settings = load_settings()
    if args.dry_run:
        settings = Settings(**{**settings.__dict__, "dry_run": True})

    summary = run_daily_batch(settings, count=args.count, dry_run_duration=args.demo_duration)
    print("\n=== DAILY BATCH COMPLETE ===")
    for k, v in summary.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
