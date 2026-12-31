-- Cloudflare D1 Schema (SQLite) for $0/month Song Automation
-- Also used directly by local SQLite backend in src/db.py

CREATE TABLE IF NOT EXISTS batches (
    id TEXT PRIMARY KEY,
    batch_date TEXT NOT NULL,
    channel_name TEXT NOT NULL,
    batch_token_hash TEXT NOT NULL,
    token_expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS songs (
    id TEXT PRIMARY KEY,
    batch_id TEXT NOT NULL,
    batch_date TEXT NOT NULL,
    slot_index INTEGER NOT NULL,
    title TEXT NOT NULL,
    hook_line TEXT,
    mood TEXT,
    genre_tags TEXT,
    bpm INTEGER DEFAULT 78,
    duration_seconds REAL DEFAULT 0,
    description TEXT NOT NULL,
    tags_json TEXT NOT NULL,
    lyrics TEXT NOT NULL,
    lyria_prompt TEXT NOT NULL,
    cover_prompt TEXT NOT NULL,
    audio_key TEXT,
    video_key TEXT,
    short_video_key TEXT,
    thumb_key TEXT,
    status TEXT NOT NULL DEFAULT 'generating'
        CHECK (status IN ('generating','pending_approval','queued','uploading','published','rejected','failed')),
    publish_at_utc TEXT,
    short_publish_at_utc TEXT,
    youtube_video_id TEXT,
    youtube_short_id TEXT,
    error_message TEXT,
    approved_at TEXT,
    published_at TEXT,
    pruned_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (batch_id) REFERENCES batches(id)
);

CREATE INDEX IF NOT EXISTS idx_songs_batch_id ON songs(batch_id);
CREATE INDEX IF NOT EXISTS idx_songs_status ON songs(status);
CREATE INDEX IF NOT EXISTS idx_songs_publish_at ON songs(publish_at_utc);
CREATE INDEX IF NOT EXISTS idx_songs_created_at ON songs(created_at);
