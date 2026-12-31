from __future__ import annotations

from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30), name="IST")


def parse_publish_time_ist(publish_time_ist: str) -> tuple[int, int]:
    parts = publish_time_ist.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"Expected HH:MM for PUBLISH_TIME_IST, got: {publish_time_ist!r}")
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"Invalid IST time: {publish_time_ist!r}")
    return hour, minute


def format_rfc3339_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_rfc3339_utc(value: str) -> datetime:
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    dt = datetime.fromisoformat(normalized)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_next_publish_slot(
    latest_scheduled_utc: str | None,
    upload_gap_days: int = 2,
    publish_time_ist: str = "20:00",
    now_utc: datetime | None = None,
    min_lead_minutes: int = 30,
) -> datetime:
    """Compute the next open IST publish slot converted to UTC.

    - If there is no future scheduled song yet, pick today at `publish_time_ist`
      (if at least `min_lead_minutes` away), otherwise tomorrow at `publish_time_ist`.
    - Otherwise, schedule `upload_gap_days` after `latest_scheduled_utc` at `publish_time_ist`.
    """
    hour, minute = parse_publish_time_ist(publish_time_ist)
    ref_utc = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    ref_ist = ref_utc.astimezone(IST)

    earliest_ist = ref_ist.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if earliest_ist < ref_ist + timedelta(minutes=min_lead_minutes):
        earliest_ist += timedelta(days=1)

    if not latest_scheduled_utc:
        return earliest_ist.astimezone(timezone.utc)

    latest_ist = parse_rfc3339_utc(latest_scheduled_utc).astimezone(IST)
    if latest_ist < ref_ist:
        return earliest_ist.astimezone(timezone.utc)

    candidate_ist = (latest_ist + timedelta(days=max(1, upload_gap_days))).replace(
        hour=hour, minute=minute, second=0, microsecond=0
    )
    if candidate_ist < earliest_ist:
        return earliest_ist.astimezone(timezone.utc)
    return candidate_ist.astimezone(timezone.utc)


def compute_short_publish_slot(
    full_song_publish_utc: datetime,
    offset_hours: int = 3,
    now_utc: datetime | None = None,
) -> datetime:
    """Schedule the companion 35s Short shortly after the full song (or next prime slot).

    Default: full song at 20:00 IST -> Short next day if offset crosses midnight,
    or same evening if offset keeps it inside peak hours.
    """
    ref_utc = (now_utc or datetime.now(timezone.utc)).astimezone(timezone.utc)
    candidate = full_song_publish_utc.astimezone(timezone.utc) + timedelta(hours=offset_hours)
    # If offset lands between 01:00 and 11:30 IST, bump to 13:00 IST (lunch discovery slot)
    cand_ist = candidate.astimezone(IST)
    if 1 <= cand_ist.hour < 12:
        cand_ist = cand_ist.replace(hour=13, minute=0, second=0, microsecond=0)
        candidate = cand_ist.astimezone(timezone.utc)
    min_time = ref_utc + timedelta(minutes=30)
    return max(candidate, min_time)


def utc_to_ist_display(utc_iso: str | None) -> str:
    if not utc_iso:
        return "Unscheduled"
    dt_ist = parse_rfc3339_utc(utc_iso).astimezone(IST)
    return dt_ist.strftime("%a, %d %b %Y • %I:%M %p IST")
