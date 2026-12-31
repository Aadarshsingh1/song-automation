from datetime import datetime, timezone

from src.scheduler import (
    compute_next_publish_slot,
    compute_short_publish_slot,
    format_rfc3339_utc,
    utc_to_ist_display,
)


def test_first_slot_same_day_when_before_evening_ist() -> None:
    # 2026-12-30 09:00 UTC = 14:30 IST -> slot should be 20:00 IST (14:30 UTC) same day
    now = datetime(2026, 12, 30, 9, 0, tzinfo=timezone.utc)
    slot = compute_next_publish_slot(None, upload_gap_days=2, publish_time_ist="20:00", now_utc=now)
    assert format_rfc3339_utc(slot) == "2026-12-30T14:30:00Z"


def test_first_slot_rolls_to_next_day_when_past_cutoff_ist() -> None:
    # 2026-12-30 14:20 UTC = 19:50 IST (<30 min lead before 20:00 IST) -> tomorrow 20:00 IST
    now = datetime(2026, 12, 30, 14, 20, tzinfo=timezone.utc)
    slot = compute_next_publish_slot(None, upload_gap_days=2, publish_time_ist="20:00", now_utc=now)
    assert format_rfc3339_utc(slot) == "2026-12-31T14:30:00Z"


def test_multiple_approvals_maintain_two_day_gap() -> None:
    now = datetime(2026, 12, 30, 4, 0, tzinfo=timezone.utc)  # 09:30 IST
    s1 = compute_next_publish_slot(None, upload_gap_days=2, publish_time_ist="20:00", now_utc=now)
    s2 = compute_next_publish_slot(
        format_rfc3339_utc(s1), upload_gap_days=2, publish_time_ist="20:00", now_utc=now
    )
    s3 = compute_next_publish_slot(
        format_rfc3339_utc(s2), upload_gap_days=2, publish_time_ist="20:00", now_utc=now
    )
    assert format_rfc3339_utc(s1) == "2026-12-30T14:30:00Z"
    assert format_rfc3339_utc(s2) == "2027-01-01T14:30:00Z"
    assert format_rfc3339_utc(s3) == "2027-01-03T14:30:00Z"


def test_daily_gap_one_day_spacing() -> None:
    now = datetime(2026, 12, 30, 4, 0, tzinfo=timezone.utc)
    s1 = compute_next_publish_slot(None, upload_gap_days=1, publish_time_ist="20:00", now_utc=now)
    s2 = compute_next_publish_slot(
        format_rfc3339_utc(s1), upload_gap_days=1, publish_time_ist="20:00", now_utc=now
    )
    assert format_rfc3339_utc(s2) == "2026-12-31T14:30:00Z"


def test_short_slot_moves_late_night_offset_to_lunch_ist() -> None:
    # Full song 20:00 IST (14:30 UTC) + 3h = 23:00 IST (17:30 UTC) stays same night
    full_20 = datetime(2026, 12, 30, 14, 30, tzinfo=timezone.utc)
    short_same = compute_short_publish_slot(full_20, offset_hours=3, now_utc=datetime(2026, 12, 30, 4, 0, tzinfo=timezone.utc))
    assert format_rfc3339_utc(short_same) == "2026-12-30T17:30:00Z"

    # Full song 20:00 IST + 6h = 02:00 IST -> bumped to 13:00 IST (07:30 UTC next day)
    short_bumped = compute_short_publish_slot(full_20, offset_hours=6, now_utc=datetime(2026, 12, 30, 4, 0, tzinfo=timezone.utc))
    assert format_rfc3339_utc(short_bumped) == "2026-12-31T07:30:00Z"
    assert "01:00 PM IST" in utc_to_ist_display(format_rfc3339_utc(short_bumped))
