from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from src.config import Settings, load_settings
from src.db import create_repository
from src.email_notifier import build_upload_confirmation_html, send_email
from src.storage import create_storage
from src.youtube_uploader import upload_video_to_youtube


def process_song_upload(settings: Settings, song_id: str) -> dict[str, Any]:
    repo = create_repository(settings)
    storage = create_storage(settings)

    song = repo.get_song(song_id)
    if not song:
        raise ValueError(f"Song not found: {song_id}")

    if not repo.claim_song_for_upload(song_id):
        raise RuntimeError(
            f"Song {song_id} cannot be claimed for upload (current status: {song['status']})."
        )

    work_dir = settings.output_dir / "uploads" / song_id
    work_dir.mkdir(parents=True, exist_ok=True)
    video_local = work_dir / "full.mp4"
    thumb_local = work_dir / "thumb.jpg"
    short_local = work_dir / "short.mp4"

    try:
        if not song.get("video_key"):
            raise RuntimeError(f"Song {song_id} has no video_key in database")
        storage.download_file(song["video_key"], video_local)

        thumb_arg: Path | None = None
        if song.get("thumb_key"):
            storage.download_file(song["thumb_key"], thumb_local)
            thumb_arg = thumb_local

        print(f"Uploading full video for {song_id}: {song['title']}")
        video_id = upload_video_to_youtube(
            settings=settings,
            video_path=video_local,
            thumbnail_path=thumb_arg,
            title=song["title"],
            description=song["description"],
            tags=song.get("tags") or [],
            publish_at_utc=song.get("publish_at_utc"),
            is_short=False,
            duration_seconds=float(song.get("duration_seconds") or 0.0),
        )

        short_id: str | None = None
        if settings.enable_shorts and song.get("short_video_key"):
            storage.download_file(song["short_video_key"], short_local)
            print(f"Uploading 35s Short for {song_id}...")
            short_id = upload_video_to_youtube(
                settings=settings,
                video_path=short_local,
                thumbnail_path=None,
                title=song["title"],
                description=song["description"],
                tags=song.get("tags") or [],
                publish_at_utc=song.get("short_publish_at_utc") or song.get("publish_at_utc"),
                is_short=True,
                related_full_video_id=video_id,
            )

        repo.mark_published(song_id, youtube_video_id=video_id, youtube_short_id=short_id)

        confirm_html = build_upload_confirmation_html(
            settings=settings,
            song=song,
            youtube_video_id=video_id,
            youtube_short_id=short_id,
        )
        send_email(
            settings=settings,
            subject=f"[{settings.channel_name}] Uploaded: {song['title'][:60]}",
            html_body=confirm_html,
            preview_filename=f"{song_id}_uploaded.html",
        )

        # Free cloud storage space immediately once uploaded
        if settings.storage_backend in {"r2", "github"}:
            for key in (song.get("video_key"), song.get("short_video_key")):
                if key:
                    try:
                        storage.delete_object(key)
                    except Exception:  # noqa: BLE001
                        pass
            repo.mark_pruned(song_id)

        return {
            "song_id": song_id,
            "status": "published",
            "youtube_video_id": video_id,
            "youtube_short_id": short_id,
            "publish_at_utc": song.get("publish_at_utc"),
        }
    except Exception as exc:
        repo.mark_failed(song_id, str(exc))
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload an approved song (and its 35s Short) to YouTube.")
    parser.add_argument("--song-id", required=True, help="Song ID to upload")
    parser.add_argument("--dry-run", action="store_true", help="Simulate YouTube upload without API calls")
    args = parser.parse_args()

    settings = load_settings()
    if args.dry_run:
        settings = Settings(**{**settings.__dict__, "dry_run": True})

    res = process_song_upload(settings, song_id=args.song_id)
    print("\n=== UPLOAD COMPLETE ===")
    for k, v in res.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
