from src.config import load_settings
from src.email_notifier import build_daily_digest_html
from src.youtube_uploader import build_youtube_video_body


def test_email_digest_links_to_review_page_not_direct_approve() -> None:
    settings = load_settings()
    review_url = "https://example.workers.dev/review?batch=batch_1&token=tok123"
    html = build_daily_digest_html(
        settings=settings,
        batch_date="2026-12-30",
        batch_id="batch_1",
        review_url=review_url,
        songs=[
            {
                "title": "Khoya Tha Main | Hindi Lofi",
                "mood": "Rainy Night",
                "hook_line": "Baarish ki boondein",
                "bpm": 74,
                "duration_seconds": 152,
            }
        ],
    )
    assert "token=tok123" in html
    assert "/approve" not in html
    assert "Khoya Tha Main | Hindi Lofi" in html


def test_youtube_body_enforces_private_when_scheduled_and_synthetic_disclosure() -> None:
    body = build_youtube_video_body(
        title="Khoya Tha Main | Late Night Hindi Lofi",
        description="Chill vibes",
        tags=["hindi lofi", "chill"],
        publish_at_utc="2027-01-01T14:30:00Z",
        upload_mode="scheduled",
        contains_synthetic_media=True,
        is_short=False,
        duration_seconds=120.0,
    )
    assert body["snippet"]["categoryId"] == "10"
    assert body["snippet"]["defaultLanguage"] == "en-IN"
    assert body["snippet"]["defaultAudioLanguage"] == "hi"
    assert "00:00 Intro & Atmosphere" in body["snippet"]["description"]
    assert "Chorus Hook" in body["snippet"]["description"]
    assert "comments" in body["snippet"]["description"].lower()
    assert body["status"]["privacyStatus"] == "private"
    assert body["status"]["publishAt"] == "2027-01-01T14:30:00Z"
    assert body["status"]["containsSyntheticMedia"] is True
    assert body["status"]["selfDeclaredMadeForKids"] is False


def test_youtube_private_mode_omits_publish_at() -> None:
    body = build_youtube_video_body(
        title="Adhoori Baatein | Sad Hindi Lofi",
        description="Night drive",
        tags=["sad lofi"],
        publish_at_utc="2027-01-01T14:30:00Z",
        upload_mode="private",
        contains_synthetic_media=True,
        is_short=True,
        related_full_video_id="ABC123xyz",
    )
    assert body["status"]["privacyStatus"] == "private"
    assert "publishAt" not in body["status"]
    assert "#Shorts" in body["snippet"]["title"]
    assert "shorts" in body["snippet"]["tags"]
    assert "https://www.youtube.com/watch?v=ABC123xyz" in body["snippet"]["description"]


def test_youtube_chapters_skipped_for_short_audio_or_existing_timestamps() -> None:
    short_body = build_youtube_video_body(
        title="Mini Track",
        description="Short vibe",
        tags=["lofi"],
        publish_at_utc=None,
        upload_mode="private",
        duration_seconds=42.0,
    )
    assert "Chapters:" not in short_body["snippet"]["description"]

    custom_body = build_youtube_video_body(
        title="Custom Chapters Track",
        description="00:00 Start\n01:00 Drop",
        tags=["lofi"],
        publish_at_utc=None,
        upload_mode="private",
        duration_seconds=180.0,
    )
    assert custom_body["snippet"]["description"].count("00:00") == 1
