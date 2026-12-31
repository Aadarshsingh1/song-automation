from pathlib import Path

from src.db import SQLiteRepository


def _sample_song(batch_id: str, idx: int, title: str) -> dict:
    return {
        "batch_id": batch_id,
        "batch_date": "2026-12-30",
        "slot_index": idx,
        "title": title,
        "hook_line": "Baarish mein yaad aayi",
        "mood": "Rainy Chill",
        "genre_tags": "hindi lofi",
        "bpm": 76,
        "duration_seconds": 120.0,
        "description": "Test description",
        "tags": ["hindi lofi", "chill"],
        "lyrics": "[Verse 1]\nLine 1",
        "lyria_prompt": "hindi lofi soft vocal",
        "cover_prompt": "rainy balcony",
        "audio_key": f"{batch_id}/song_{idx:02d}.mp3",
        "video_key": f"{batch_id}/song_{idx:02d}_full.mp4",
        "short_video_key": f"{batch_id}/song_{idx:02d}_short.mp4",
        "thumb_key": f"{batch_id}/song_{idx:02d}_thumb.jpg",
    }


def test_atomic_approve_prevents_double_upload(tmp_path: Path) -> None:
    repo = SQLiteRepository(tmp_path / "songs.db")
    batch_id = repo.create_batch("2026-12-30", "Raat Lofi Studio", "secret-tok-123")
    song_id = repo.insert_song(_sample_song(batch_id, 1, "Khoya Tha Main"))

    first = repo.approve_song_atomic(
        song_id,
        publish_at_utc="2026-12-30T14:30:00Z",
        short_publish_at_utc="2026-12-30T17:30:00Z",
        title_override="Khoya Tha Main (Final Title)",
    )
    second = repo.approve_song_atomic(
        song_id,
        publish_at_utc="2027-01-01T14:30:00Z",
        short_publish_at_utc="2027-01-01T17:30:00Z",
    )

    assert first is True
    assert second is False
    song = repo.get_song(song_id)
    assert song is not None
    assert song["status"] == "queued"
    assert song["title"] == "Khoya Tha Main (Final Title)"
    assert song["publish_at_utc"] == "2026-12-30T14:30:00Z"
    assert repo.claim_song_for_upload(song_id) is True
    assert repo.claim_song_for_upload(song_id) is False


def test_recent_titles_and_reject_flow(tmp_path: Path) -> None:
    repo = SQLiteRepository(tmp_path / "songs.db")
    batch_id = repo.create_batch("2026-12-30", "Raat Lofi Studio", "tok-abc")
    s1 = repo.insert_song(_sample_song(batch_id, 1, "Song One"))
    s2 = repo.insert_song(_sample_song(batch_id, 2, "Song Two"))

    titles = repo.get_recent_titles(limit=10)
    assert set(titles) == {"Song One", "Song Two"}

    assert repo.reject_song(s1) is True
    assert repo.reject_song(s1) is False  # Already rejected
    assert repo.get_song(s1)["status"] == "rejected"
    assert repo.get_song(s2)["status"] == "pending_approval"
