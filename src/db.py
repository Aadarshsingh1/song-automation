from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from src.config import PROJECT_ROOT, Settings

SCHEMA_PATH = PROJECT_ROOT / "worker" / "schema.sql"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class BaseRepository:
    def init_schema(self) -> None:
        raise NotImplementedError

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        raise NotImplementedError

    def query_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        raise NotImplementedError

    def query_one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        rows = self.query_all(sql, params)
        return rows[0] if rows else None

    def create_batch(
        self, batch_date: str, channel_name: str, raw_token: str, expires_days: int = 14
    ) -> str:
        batch_id = f"batch_{batch_date}_{uuid.uuid4().hex[:8]}"
        now = utc_now_iso()
        expires = (datetime.now(timezone.utc) + timedelta(days=expires_days)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        self.execute(
            """
            INSERT INTO batches (id, batch_date, channel_name, batch_token_hash, token_expires_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (batch_id, batch_date, channel_name, hash_token(raw_token), expires, now),
        )
        return batch_id

    def insert_song(self, song: dict[str, Any]) -> str:
        song_id = song.get("id") or f"song_{song['batch_date'].replace('-', '')}_{uuid.uuid4().hex[:8]}"
        now = utc_now_iso()
        self.execute(
            """
            INSERT INTO songs (
                id, batch_id, batch_date, slot_index, title, hook_line, mood, genre_tags,
                bpm, duration_seconds, description, tags_json, lyrics, lyria_prompt, cover_prompt,
                audio_key, video_key, short_video_key, thumb_key, status,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                song_id,
                song["batch_id"],
                song["batch_date"],
                int(song["slot_index"]),
                song["title"],
                song.get("hook_line", ""),
                song.get("mood", ""),
                song.get("genre_tags", ""),
                int(song.get("bpm", 78)),
                float(song.get("duration_seconds", 0.0)),
                song["description"],
                json.dumps(song.get("tags", []), ensure_ascii=False),
                song["lyrics"],
                song["lyria_prompt"],
                song["cover_prompt"],
                song.get("audio_key"),
                song.get("video_key"),
                song.get("short_video_key"),
                song.get("thumb_key"),
                song.get("status", "pending_approval"),
                now,
                now,
            ),
        )
        return song_id

    def get_recent_titles(self, limit: int = 30) -> list[str]:
        rows = self.query_all(
            "SELECT title FROM songs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        )
        return [r["title"] for r in rows if r.get("title")]

    def get_song(self, song_id: str) -> dict[str, Any] | None:
        row = self.query_one("SELECT * FROM songs WHERE id = ?", (song_id,))
        if row and row.get("tags_json"):
            try:
                row["tags"] = json.loads(row["tags_json"])
            except json.JSONDecodeError:
                row["tags"] = []
        return row

    def get_songs_by_batch(self, batch_id: str) -> list[dict[str, Any]]:
        return self.query_all(
            "SELECT * FROM songs WHERE batch_id = ? ORDER BY slot_index ASC",
            (batch_id,),
        )

    def get_latest_scheduled_publish_at(self) -> str | None:
        row = self.query_one(
            """
            SELECT publish_at_utc FROM songs
            WHERE status IN ('queued', 'uploading', 'published')
              AND publish_at_utc IS NOT NULL
            ORDER BY publish_at_utc DESC
            LIMIT 1
            """
        )
        return row["publish_at_utc"] if row else None

    def approve_song_atomic(
        self,
        song_id: str,
        publish_at_utc: str,
        short_publish_at_utc: str | None,
        title_override: str | None = None,
        description_override: str | None = None,
    ) -> bool:
        """Atomically move a song from pending_approval -> queued (prevents double-upload)."""
        now = utc_now_iso()
        if title_override and description_override:
            changes = self.execute(
                """
                UPDATE songs
                SET status = 'queued', publish_at_utc = ?, short_publish_at_utc = ?,
                    title = ?, description = ?, approved_at = ?, updated_at = ?
                WHERE id = ? AND status = 'pending_approval'
                """,
                (publish_at_utc, short_publish_at_utc, title_override, description_override, now, now, song_id),
            )
        elif title_override:
            changes = self.execute(
                """
                UPDATE songs
                SET status = 'queued', publish_at_utc = ?, short_publish_at_utc = ?,
                    title = ?, approved_at = ?, updated_at = ?
                WHERE id = ? AND status = 'pending_approval'
                """,
                (publish_at_utc, short_publish_at_utc, title_override, now, now, song_id),
            )
        else:
            changes = self.execute(
                """
                UPDATE songs
                SET status = 'queued', publish_at_utc = ?, short_publish_at_utc = ?,
                    approved_at = ?, updated_at = ?
                WHERE id = ? AND status = 'pending_approval'
                """,
                (publish_at_utc, short_publish_at_utc, now, now, song_id),
            )
        return changes > 0

    def reject_song(self, song_id: str) -> bool:
        now = utc_now_iso()
        changes = self.execute(
            """
            UPDATE songs
            SET status = 'rejected', updated_at = ?
            WHERE id = ? AND status = 'pending_approval'
            """,
            (now, song_id),
        )
        return changes > 0

    def claim_song_for_upload(self, song_id: str) -> bool:
        now = utc_now_iso()
        changes = self.execute(
            """
            UPDATE songs
            SET status = 'uploading', updated_at = ?
            WHERE id = ? AND status = 'queued'
            """,
            (now, song_id),
        )
        return changes > 0

    def mark_published(
        self, song_id: str, youtube_video_id: str, youtube_short_id: str | None = None
    ) -> None:
        now = utc_now_iso()
        self.execute(
            """
            UPDATE songs
            SET status = 'published', youtube_video_id = ?, youtube_short_id = ?,
                published_at = ?, error_message = NULL, updated_at = ?
            WHERE id = ?
            """,
            (youtube_video_id, youtube_short_id, now, now, song_id),
        )

    def mark_failed(self, song_id: str, error_message: str) -> None:
        now = utc_now_iso()
        self.execute(
            """
            UPDATE songs
            SET status = 'failed', error_message = ?, updated_at = ?
            WHERE id = ?
            """,
            (error_message[:1000], now, song_id),
        )

    def get_prunable_songs(self, older_than_days: int = 7) -> list[dict[str, Any]]:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=older_than_days)).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        return self.query_all(
            """
            SELECT id, video_key, short_video_key, audio_key
            FROM songs
            WHERE pruned_at IS NULL
              AND (
                (status IN ('published', 'rejected', 'failed') AND updated_at < ?)
                OR (status = 'pending_approval' AND created_at < ?)
              )
            """,
            (cutoff, cutoff),
        )

    def mark_pruned(self, song_id: str) -> None:
        now = utc_now_iso()
        self.execute(
            "UPDATE songs SET pruned_at = ?, video_key = NULL, short_video_key = NULL, updated_at = ? WHERE id = ?",
            (now, now, song_id),
        )


class SQLiteRepository(BaseRepository):
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def init_schema(self) -> None:
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        with self._connect() as conn:
            conn.executescript(schema_sql)
            conn.commit()

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        with self._connect() as conn:
            cur = conn.execute(sql, params)
            conn.commit()
            return cur.rowcount

    def query_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]


class CloudflareD1Repository(BaseRepository):
    def __init__(self, account_id: str, api_token: str, database_id: str) -> None:
        if not (account_id and api_token and database_id):
            raise ValueError(
                "Cloudflare D1 requires CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN, and CLOUDFLARE_D1_DATABASE_ID"
            )
        self.endpoint = (
            f"https://api.cloudflare.com/client/v4/accounts/{account_id}/d1/database/{database_id}/query"
        )
        self.headers = {
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json",
        }

    def _request(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any]:
        payload: dict[str, Any] = {"sql": sql, "params": list(params)}
        resp = requests.post(self.endpoint, headers=self.headers, json=payload, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        if not data.get("success"):
            raise RuntimeError(f"Cloudflare D1 query failed: {data.get('errors')}")
        results = data.get("result") or []
        return results[0] if results else {}

    def init_schema(self) -> None:
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        for stmt in schema_sql.split(";"):
            clean = stmt.strip()
            if clean and not all(line.strip().startswith("--") for line in clean.splitlines() if line.strip()):
                self._request(clean)

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        res = self._request(sql, params)
        return int((res.get("meta") or {}).get("changes", 0))

    def query_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        res = self._request(sql, params)
        return list(res.get("results") or [])


def create_repository(settings: Settings) -> BaseRepository:
    if settings.db_backend == "d1":
        repo = CloudflareD1Repository(
            account_id=settings.cloudflare_account_id,
            api_token=settings.cloudflare_api_token,
            database_id=settings.cloudflare_d1_database_id,
        )
        repo.init_schema()
        return repo
    return SQLiteRepository(settings.local_db_path)
