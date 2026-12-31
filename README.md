# Hindi Lofi YouTube Automation — \$0/Month Serverless Stack

Generates **5 original Hindi Lofi / Late-Night Chill songs per day**, renders:
- **1080p full-length MP4** (moody aesthetic cover art + minimal typography + live reacting amber audio waveform + 48 kHz AAC)
- **1280×720 YouTube thumbnail JPG** (`< 2 MB`)
- **35-second vertical 1080×1920 YouTube Short MP4** (automatically picks the highest-energy chorus window via RMS energy scan!)

Emails you a daily review digest. You listen to the 5 songs on your phone or laptop, approve your **favorite 1–2 songs**, and they auto-queue with a **2-day gap at `20:00 IST`** (configurable) and upload to YouTube with `containsSyntheticMedia: true`!

---

## Architecture (\$0/month forever)

| Layer | Free Service | Purpose |
|---|---|---|
| Scheduler & FFmpeg | **GitHub Actions** (Private Repo, 2,000 min/mo) | Daily cron (`08:00 AM IST`), renders MP4 + 35s Short, runs YouTube uploader |
| Concepts & Lyrics | **Gemini API Free Tier** (`gemini-3.5-flash-lite`) | Writes 5 unique Hindi Lofi titles, moods, SEO tags & lyrics (avoids last 30 titles) |
| Music Generation | **Hugging Face ZeroGPU** (`victor/ace-step-jam` + fallback `mrfakename/HeartMuLa`) | Full vocals + music, **no credit card required** |
| Cover Art | **Cloudflare Workers AI** (`@cf/black-forest-labs/flux-1-schnell`) | 10,000 free neurons/day → 5 cinematic 16:9 covers |
| Storage & Database | **Cloudflare R2** (10 GB free, \$0 egress) + **D1** (free SQLite) | Previews + atomic anti-double-upload queue + 7-day auto-prune |
| Daily Email | **Resend** (100/day free) **or Gmail SMTP** (500/day free) | Sends HTML digest linking to safe `POST` review page |
| Review UI | **Cloudflare Workers** (100k req/day free) | `<audio>` player, editable title/time, triggers GitHub `workflow_dispatch` |
| YouTube Upload | **YouTube Data API v3** (\$0 always) | Resumable `videos.insert`, `thumbnails.set`, `publishAt`, Short upload |

---

## 1. Quick Local Test (Zero API Keys Needed!)

```powershell
cd E:\song-automation
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Run unit tests + full FFmpeg end-to-end dry run (generates real ambient MP3, cover art, 1080p MP4, 35s Short, HTML email!)
pytest

# Generate a 1-song or 5-song local dry-run batch
python -m src.daily_generate --dry-run --count 5 --demo-duration 45
```

Look in `output/` for:
- `song_01.mp3` (synthesized ambient lofi audio)
- `song_01_cover.png` / `song_01_thumb.jpg`
- `song_01_full.mp4` (`1920×1080` with live waveform)
- `song_01_short.mp4` (`1080×1920`, auto-cut best 35s hook)
- `<batch_id>_digest.html` (open in browser to preview your email!)

---

## 2. One-Time Free Cloud Setup (Production)

### A. Hugging Face Token (Free, No Card)
1. Create a free account at https://huggingface.co
2. Go to **Settings → Access Tokens** and create a **Read** token → save as `HF_TOKEN`.
3. Optionally check current Space parameters anytime with:
   ```powershell
   python scripts/inspect_hf_space.py ACE-Music/Ace-Step-v1.5
   ```

### B. Google AI Studio (Free Text Tier)
1. Visit https://aistudio.google.com/ and create a free API key → `GEMINI_API_KEY`.

### C. Cloudflare Free Account (R2 + D1 + Workers AI + Review Worker)
1. Create a free account at https://dash.cloudflare.com and copy your **Account ID** (`CLOUDFLARE_ACCOUNT_ID`).
2. Create an API token (`CLOUDFLARE_API_TOKEN`) with permissions: **D1 Edit**, **Workers AI Read**, **R2 Edit**.
3. Run:
   ```powershell
   cd E:\song-automation\worker
   npm install
   npx wrangler login
   npx wrangler d1 create song-automation-db
   npx wrangler r2 bucket create song-automation-media
   ```
4. Paste the D1 `database_id` into `worker/wrangler.toml`, update `GITHUB_OWNER`, `GITHUB_REPO`, `CHANNEL_NAME`, then initialize schema & deploy:
   ```powershell
   npm run db:init
   npx wrangler secret put GITHUB_DISPATCH_TOKEN   # Fine-grained GitHub PAT with Actions: Read & Write
   npm run deploy
   ```
5. In Cloudflare Dashboard → **R2 → Manage R2 API Tokens**, create S3 keys → `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_ENDPOINT_URL`.

### D. Email (Choose One)
- **Resend (easiest)**: Free key at https://resend.com → set `EMAIL_PROVIDER=resend`, `RESEND_API_KEY`, `EMAIL_TO`.
- **Gmail SMTP**: Enable 2FA → create a **Google App Password** → set `EMAIL_PROVIDER=gmail`, `GMAIL_USER`, `GMAIL_APP_PASSWORD`, `EMAIL_TO`.

### E. YouTube Data API v3 (Critical Gotchas!)
1. In Google Cloud Console, enable **YouTube Data API v3**.
2. Go to **OAuth consent screen** and set Publishing Status to **"In production"** *(avoids 7-day refresh token expiration!)*.
3. Create an OAuth Client ID (**Desktop app**), download as `E:\song-automation\client_secret.json`, and run:
   ```powershell
   python scripts/get_youtube_token.py
   ```
4. **Important:** Submit the free **YouTube API Services – Audit and Quota Extension Form** so YouTube lifts the unverified-project `private` lock.
   - Until approved, set GitHub repo variable `YOUTUBE_UPLOAD_MODE=private` (uploads finish privately and email tells you which IST slot to schedule in YouTube Studio).
   - Once approved, set `YOUTUBE_UPLOAD_MODE=scheduled` for 100% hands-free `publishAt` scheduling!

### F. Push to a Private GitHub Repo & Add Secrets
Add these **Repository Secrets**:
`GEMINI_API_KEY`, `HF_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_D1_DATABASE_ID`, `R2_ENDPOINT_URL`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `REVIEW_BASE_URL`, `EMAIL_TO`, `RESEND_API_KEY` (or `GMAIL_USER` + `GMAIL_APP_PASSWORD`), `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`.

Optional **Repository Variables**:
`CHANNEL_NAME`, `SONGS_PER_DAY` (`5`), `UPLOAD_GAP_DAYS` (`2`), `PUBLISH_TIME_IST` (`20:00`), `SHORT_DURATION_SECONDS` (`35`), `EMAIL_PROVIDER` (`resend` or `gmail`), `YOUTUBE_UPLOAD_MODE` (`private` or `scheduled`).
