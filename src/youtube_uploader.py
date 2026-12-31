from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Any

from src.config import Settings


def format_mmss(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    return f"{total // 60:02d}:{total % 60:02d}"


def append_chapters_to_description(description: str, duration_seconds: float) -> str:
    """Append clean YouTube timestamp chapters scaled to the actual track length."""
    clean = description.strip()
    if duration_seconds < 60 or "00:00" in clean:
        return clean
    c1 = duration_seconds * 0.16
    c2 = duration_seconds * 0.42
    c3 = duration_seconds * 0.72
    chapters = (
        "\n\nChapters:\n"
        f"00:00 Intro & Atmosphere\n"
        f"{format_mmss(c1)} First Verse\n"
        f"{format_mmss(c2)} Chorus Hook\n"
        f"{format_mmss(c3)} Outro & Late-Night Fade"
    )
    if len(clean) + len(chapters) > 5000:
        return clean
    return f"{clean}{chapters}"


def build_youtube_video_body(
    title: str,
    description: str,
    tags: list[str],
    publish_at_utc: str | None,
    upload_mode: str = "scheduled",
    contains_synthetic_media: bool = True,
    is_short: bool = False,
    related_full_video_id: str | None = None,
    duration_seconds: float = 0.0,
) -> dict[str, Any]:
    clean_title = title.strip()
    clean_tags = [t.strip() for t in tags if t and t.strip()]
    clean_desc = description.strip()

    if is_short:
        base_name = clean_title.split("|")[0].strip()
        clean_title = f"{base_name} #Shorts | Hindi Lofi Chill"
        if related_full_video_id:
            full_url = f"https://www.youtube.com/watch?v={related_full_video_id}"
            clean_desc = f"Listen to the full song here: {full_url}\n\n{clean_desc}"
        if "#shorts" not in clean_desc.lower():
            clean_desc = f"{clean_desc}\n\n#Shorts #HindiLofi"
        if "shorts" not in [t.lower() for t in clean_tags]:
            clean_tags.append("shorts")
    else:
        clean_desc = append_chapters_to_description(clean_desc, duration_seconds)
        if "comments" not in clean_desc.lower() and len(clean_desc) < 4860:
            clean_desc = (
                f"{clean_desc}\n\n"
                "Rate this vibe 1-10 in the comments & tell us which city you're listening from."
            )

    # Enforce YouTube API rules:
    # - Whenever `publishAt` is set, `privacyStatus` MUST be "private".
    # - In "private" mode (before API Compliance Audit completes), omit publishAt.
    status_body: dict[str, Any] = {
        "privacyStatus": "private",
        "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": bool(contains_synthetic_media),
    }
    if upload_mode == "scheduled" and publish_at_utc:
        status_body["publishAt"] = publish_at_utc
    elif upload_mode == "public":
        status_body["privacyStatus"] = "public"

    return {
        "snippet": {
            "title": clean_title[:100],
            "description": clean_desc[:5000],
            "tags": clean_tags[:20],
            "categoryId": "10",  # Music
            "defaultLanguage": "en-IN",
            "defaultAudioLanguage": "hi",
        },
        "status": status_body,
    }


def _build_youtube_client(settings: Settings) -> Any:
    if not (
        settings.youtube_client_id
        and settings.youtube_client_secret
        and settings.youtube_refresh_token
    ):
        raise ValueError(
            "YouTube upload requires YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, and YOUTUBE_REFRESH_TOKEN. "
            "Run `python scripts/get_youtube_token.py` once to obtain a refresh token."
        )
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials(
        token=None,
        refresh_token=settings.youtube_refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.youtube_client_id,
        client_secret=settings.youtube_client_secret,
        scopes=["https://www.googleapis.com/auth/youtube.upload"],
    )
    creds.refresh(Request())
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def _is_retryable_youtube_error(exc: Exception) -> bool:
    status = getattr(getattr(exc, "resp", None), "status", None)
    if status in {408, 429, 500, 502, 503, 504}:
        return True
    msg = str(exc).lower()
    return any(tok in msg for tok in ("timeout", "timed out", "connection reset", "temporarily unavailable"))


def upload_video_to_youtube(
    settings: Settings,
    video_path: Path,
    thumbnail_path: Path | None,
    title: str,
    description: str,
    tags: list[str],
    publish_at_utc: str | None,
    is_short: bool = False,
    related_full_video_id: str | None = None,
    duration_seconds: float = 0.0,
) -> str:
    """Upload MP4 via resumable `videos.insert` (with backoff retry) + optional `thumbnails.set`.

    Returns the YouTube video ID (or a deterministic mock ID in `DRY_RUN=true`).
    """
    body = build_youtube_video_body(
        title=title,
        description=description,
        tags=tags,
        publish_at_utc=publish_at_utc,
        upload_mode=settings.youtube_upload_mode,
        contains_synthetic_media=settings.youtube_contains_synthetic_media,
        is_short=is_short,
        related_full_video_id=related_full_video_id,
        duration_seconds=duration_seconds,
    )

    if settings.dry_run:
        digest = hashlib.sha1(f"{video_path.name}:{is_short}:{title}".encode("utf-8")).hexdigest()
        return f"DRY_{digest[:8]}"

    from googleapiclient.http import MediaFileUpload

    youtube = _build_youtube_client(settings)
    media = MediaFileUpload(
        str(video_path),
        mimetype="video/mp4",
        chunksize=8 * 1024 * 1024,
        resumable=True,
    )
    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
        notifySubscribers=not is_short,
    )
    response = None
    attempt = 0
    while response is None:
        try:
            _, response = request.next_chunk()
            attempt = 0
        except Exception as exc:  # noqa: BLE001
            if attempt >= 4 or not _is_retryable_youtube_error(exc):
                raise
            attempt += 1
            time.sleep(min(30, 2 ** attempt))

    video_id = str(response["id"])

    if thumbnail_path and thumbnail_path.exists() and not is_short:
        for thumb_attempt in range(3):
            try:
                youtube.thumbnails().set(
                    videoId=video_id,
                    media_body=MediaFileUpload(str(thumbnail_path), mimetype="image/jpeg"),
                ).execute()
                break
            except Exception as exc:  # noqa: BLE001
                if thumb_attempt >= 2 or not _is_retryable_youtube_error(exc):
                    raise
                time.sleep(2 ** (thumb_attempt + 1))

    return video_id
