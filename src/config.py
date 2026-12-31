from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _parse_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # Branding & Schedule
    channel_name: str
    channel_niche: str
    songs_per_day: int
    upload_gap_days: int
    publish_time_ist: str
    short_duration_seconds: int
    short_publish_offset_hours: int
    enable_shorts: bool
    prune_videos_after_days: int
    dry_run: bool

    # Storage / DB backends
    db_backend: str
    local_db_path: Path
    storage_backend: str
    local_storage_dir: Path
    output_dir: Path

    # Gemini (Free Text Tier)
    gemini_api_key: str
    gemini_text_model: str

    # Hugging Face ZeroGPU (ACE-Step)
    hf_token: str
    hf_space_id: str
    hf_fallback_space_id: str
    hf_target_duration_seconds: int
    hf_timeout_seconds: int

    # Cloudflare
    cloudflare_account_id: str
    cloudflare_api_token: str
    cloudflare_d1_database_id: str
    cloudflare_ai_image_model: str
    r2_bucket_name: str
    r2_endpoint_url: str
    r2_access_key_id: str
    r2_secret_access_key: str
    review_base_url: str
    approval_signing_secret: str

    # GitHub Releases storage (card-free $0 default)
    github_token: str
    github_repository: str

    # Email
    email_provider: str
    email_to: str
    email_from: str
    resend_api_key: str
    gmail_user: str
    gmail_app_password: str

    # YouTube Data API v3
    youtube_client_id: str
    youtube_client_secret: str
    youtube_refresh_token: str
    youtube_upload_mode: str  # "scheduled" or "private"
    youtube_contains_synthetic_media: bool


def load_settings(env_file: Path | None = None) -> Settings:
    load_dotenv(env_file or (PROJECT_ROOT / ".env"), override=False)

    cf_account = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
    r2_endpoint = os.getenv("R2_ENDPOINT_URL", "").strip()
    if not r2_endpoint and cf_account:
        r2_endpoint = f"https://{cf_account}.r2.cloudflarestorage.com"

    def _resolve(raw: str, default: str) -> Path:
        p = Path(raw or default)
        return p if p.is_absolute() else PROJECT_ROOT / p

    return Settings(
        channel_name=os.getenv("CHANNEL_NAME", "Raat Lofi Studio").strip(),
        channel_niche=os.getenv(
            "CHANNEL_NICHE", "Hindi Lofi / Late-Night Chill & Romantic"
        ).strip(),
        songs_per_day=int(os.getenv("SONGS_PER_DAY", "5")),
        upload_gap_days=max(1, int(os.getenv("UPLOAD_GAP_DAYS", "2"))),
        publish_time_ist=os.getenv("PUBLISH_TIME_IST", "20:00").strip(),
        short_duration_seconds=int(os.getenv("SHORT_DURATION_SECONDS", "35")),
        short_publish_offset_hours=int(os.getenv("SHORT_PUBLISH_OFFSET_HOURS", "3")),
        enable_shorts=_parse_bool(os.getenv("ENABLE_SHORTS"), default=True),
        prune_videos_after_days=int(os.getenv("PRUNE_VIDEOS_AFTER_DAYS", "7")),
        dry_run=_parse_bool(os.getenv("DRY_RUN"), default=False),
        db_backend=os.getenv("DB_BACKEND", "local").strip().lower(),
        local_db_path=_resolve(os.getenv("LOCAL_DB_PATH", ""), "data/songs.db"),
        storage_backend=os.getenv("STORAGE_BACKEND", "local").strip().lower(),
        local_storage_dir=_resolve(os.getenv("LOCAL_STORAGE_DIR", ""), "data/media"),
        output_dir=_resolve(os.getenv("OUTPUT_DIR", ""), "output"),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_text_model=os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite").strip(),
        hf_token=os.getenv("HF_TOKEN", "").strip(),
        hf_space_id=os.getenv("HF_SPACE_ID", "victor/ace-step-jam").strip(),
        hf_fallback_space_id=os.getenv(
            "HF_FALLBACK_SPACE_ID", "mrfakename/HeartMuLa"
        ).strip(),
        hf_target_duration_seconds=int(os.getenv("HF_TARGET_DURATION_SECONDS", "120")),
        hf_timeout_seconds=int(os.getenv("HF_TIMEOUT_SECONDS", "300")),
        cloudflare_account_id=cf_account,
        cloudflare_api_token=os.getenv("CLOUDFLARE_API_TOKEN", "").strip(),
        cloudflare_d1_database_id=os.getenv("CLOUDFLARE_D1_DATABASE_ID", "").strip(),
        cloudflare_ai_image_model=os.getenv(
            "CLOUDFLARE_AI_IMAGE_MODEL", "@cf/black-forest-labs/flux-1-schnell"
        ).strip(),
        r2_bucket_name=os.getenv("R2_BUCKET_NAME", "song-automation-media").strip(),
        r2_endpoint_url=r2_endpoint,
        r2_access_key_id=os.getenv("R2_ACCESS_KEY_ID", "").strip(),
        r2_secret_access_key=os.getenv("R2_SECRET_ACCESS_KEY", "").strip(),
        review_base_url=os.getenv(
            "REVIEW_BASE_URL", "http://localhost:8787"
        ).strip().rstrip("/"),
        approval_signing_secret=os.getenv(
            "APPROVAL_SIGNING_SECRET", "local-dev-secret-change-me"
        ).strip(),
        github_token=os.getenv("GITHUB_TOKEN", "").strip(),
        github_repository=os.getenv("GITHUB_REPOSITORY", "Aadarshsingh1/song-automation").strip(),
        email_provider=os.getenv("EMAIL_PROVIDER", "file").strip().lower(),
        email_to=os.getenv("EMAIL_TO", "").strip(),
        email_from=os.getenv("EMAIL_FROM", "onboarding@resend.dev").strip(),
        resend_api_key=os.getenv("RESEND_API_KEY", "").strip(),
        gmail_user=os.getenv("GMAIL_USER", "").strip(),
        gmail_app_password=os.getenv("GMAIL_APP_PASSWORD", "").strip(),
        youtube_client_id=os.getenv("YOUTUBE_CLIENT_ID", "").strip(),
        youtube_client_secret=os.getenv("YOUTUBE_CLIENT_SECRET", "").strip(),
        youtube_refresh_token=os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip(),
        youtube_upload_mode=os.getenv("YOUTUBE_UPLOAD_MODE", "scheduled").strip().lower(),
        youtube_contains_synthetic_media=_parse_bool(
            os.getenv("YOUTUBE_CONTAINS_SYNTHETIC_MEDIA"), default=True
        ),
    )
