from __future__ import annotations

import html
import smtplib
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import requests

from src.config import Settings
from src.scheduler import utc_to_ist_display


def build_daily_digest_html(
    settings: Settings,
    batch_date: str,
    batch_id: str,
    review_url: str,
    songs: list[dict[str, Any]],
) -> str:
    """Build mobile-friendly HTML digest email (NO direct GET approve links!)."""
    cards: list[str] = []
    for song in songs:
        title = html.escape(str(song.get("title", "Untitled")))
        mood = html.escape(str(song.get("mood", "")))
        hook = html.escape(str(song.get("hook_line", "")))
        bpm = int(song.get("bpm", 76))
        dur = float(song.get("duration_seconds", 0))
        dur_str = f"{int(dur // 60)}:{int(dur % 60):02d}" if dur > 0 else "—"
        cards.append(
            f"""
            <tr>
              <td style="padding:14px 16px;border-bottom:1px solid #2a2f4a;">
                <div style="font-size:15px;font-weight:700;color:#fff7ee;margin-bottom:4px;">{title}</div>
                <div style="font-size:12px;color:#ffbe6b;margin-bottom:6px;">{mood} • {bpm} BPM • {dur_str} • +35s Short Ready</div>
                <div style="font-size:13px;color:#cbd1e6;font-style:italic;">&ldquo;{hook}&rdquo;</div>
              </td>
            </tr>
            """
        )

    safe_channel = html.escape(settings.channel_name)
    safe_review = html.escape(review_url, quote=True)
    safe_date = html.escape(batch_date)
    noun = "Song" if len(songs) == 1 else "Songs"

    return f"""<!doctype html>
<html>
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:24px;background:#0e1224;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:620px;margin:0 auto;background:#161b33;border-radius:16px;overflow:hidden;border:1px solid #2a2f4a;">
    <tr>
      <td style="padding:26px 24px;background:linear-gradient(135deg,#1d2444,#2c2246);">
        <div style="font-size:11px;letter-spacing:1.6px;color:#ffbe6b;font-weight:700;text-transform:uppercase;">{safe_channel}</div>
        <h1 style="margin:8px 0 4px;font-size:22px;color:#fffaf3;">{len(songs)} Fresh Hindi Lofi {noun} Ready</h1>
        <p style="margin:0;font-size:13px;color:#c7cde0;">Batch {safe_date} • Pick your favorite 1–2 songs to schedule on YouTube (+{settings.upload_gap_days}-day gap at {html.escape(settings.publish_time_ist)} IST).</p>
      </td>
    </tr>
    <tr>
      <td style="padding:22px 24px;text-align:center;">
        <a href="{safe_review}" style="display:inline-block;padding:13px 28px;border-radius:999px;background:#ffbe6b;color:#14172a;font-size:14px;font-weight:700;text-decoration:none;">
          Listen &amp; Review Today&rsquo;s {len(songs)} {noun}
        </a>
        <p style="margin:10px 0 0;font-size:11px;color:#8c95b2;">For security, approving requires clicking a button on the review page (prevents email scanner auto-uploads).</p>
      </td>
    </tr>
    {''.join(cards)}
    <tr>
      <td style="padding:16px 24px;font-size:11px;color:#7f88a6;background:#12162b;">
        Batch ID: {html.escape(batch_id)} • Unapproved drafts auto-prune after {settings.prune_videos_after_days} days.
      </td>
    </tr>
  </table>
</body>
</html>"""


def build_upload_confirmation_html(
    settings: Settings,
    song: dict[str, Any],
    youtube_video_id: str,
    youtube_short_id: str | None,
) -> str:
    title = html.escape(str(song.get("title", "")))
    watch_url = f"https://www.youtube.com/watch?v={html.escape(youtube_video_id)}"
    sched = html.escape(utc_to_ist_display(song.get("publish_at_utc")))
    mode_note = (
        "Uploaded as <b>Private (manual schedule in YouTube Studio)</b> while API audit is pending."
        if settings.youtube_upload_mode == "private"
        else f"Scheduled automatically for <b>{sched}</b> (AI synthetic-media disclosure enabled)."
    )
    short_block = ""
    if youtube_short_id:
        short_url = f"https://www.youtube.com/shorts/{html.escape(youtube_short_id)}"
        short_sched = html.escape(utc_to_ist_display(song.get("short_publish_at_utc")))
        short_block = f"""
        <p style="font-size:13px;color:#d6dcf0;margin-top:12px;">
          <b>Companion 35s Short:</b> <a href="{short_url}" style="color:#ffbe6b;">{short_url}</a> ({short_sched})
        </p>
        <p style="font-size:12px;color:#9db0e8;margin-top:8px;">
          <b>Growth tip:</b> Open the Short in YouTube Studio &rarr; set <b>Related video</b> to the full song so Shorts viewers flow directly into your long-form track.
        </p>"""
    return f"""<!doctype html>
<html>
<body style="margin:0;padding:24px;background:#0e1224;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#eef1fb;">
  <div style="max-width:580px;margin:0 auto;background:#161b33;border-radius:14px;padding:24px;border:1px solid #2a2f4a;">
    <div style="font-size:11px;letter-spacing:1.4px;color:#ffbe6b;font-weight:700;">{html.escape(settings.channel_name.upper())}</div>
    <h2 style="margin:8px 0 12px;color:#fffaf3;">Uploaded to YouTube</h2>
    <p style="font-size:15px;font-weight:600;margin:0 0 8px;">{title}</p>
    <p style="font-size:13px;color:#cbd1e6;margin:0 0 12px;">{mode_note}</p>
    <p style="font-size:13px;color:#d6dcf0;margin:0;">
      <b>Full Video:</b> <a href="{watch_url}" style="color:#ffbe6b;">{watch_url}</a>
    </p>
    {short_block}
  </div>
</body>
</html>"""


def send_email(
    settings: Settings,
    subject: str,
    html_body: str,
    preview_filename: str = "last_email.html",
) -> str:
    """Send email via Resend, Gmail SMTP, or write HTML preview file in `file` / dry-run mode."""
    provider = "file" if settings.dry_run else settings.email_provider

    if provider == "file":
        preview_path = settings.output_dir / preview_filename
        preview_path.parent.mkdir(parents=True, exist_ok=True)
        preview_path.write_text(html_body, encoding="utf-8")
        return str(preview_path)

    if not settings.email_to:
        raise ValueError("EMAIL_TO is required when EMAIL_PROVIDER is not 'file'")

    if provider == "resend":
        if not settings.resend_api_key:
            raise ValueError("RESEND_API_KEY is required for EMAIL_PROVIDER=resend")
        resp = requests.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {settings.resend_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "from": settings.email_from,
                "to": [settings.email_to],
                "subject": subject,
                "html": html_body,
            },
            timeout=30,
        )
        resp.raise_for_status()
        return f"resend:{resp.json().get('id', 'sent')}"

    if provider == "gmail":
        if not (settings.gmail_user and settings.gmail_app_password):
            raise ValueError("GMAIL_USER and GMAIL_APP_PASSWORD are required for EMAIL_PROVIDER=gmail")
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = settings.gmail_user
        msg["To"] = settings.email_to
        msg.set_content("Open this email in an HTML-capable client to review today's songs.")
        msg.add_alternative(html_body, subtype="html")
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as smtp:
            smtp.login(settings.gmail_user, settings.gmail_app_password)
            smtp.send_message(msg)
        return "gmail:sent"

    raise ValueError(f"Unsupported EMAIL_PROVIDER: {provider!r} (use resend, gmail, or file)")
