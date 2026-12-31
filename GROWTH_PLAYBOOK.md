# Raat Lofi Studio — Growth & Audience Playbook (Indian Hindi Lofi)

Settings alone never make a channel go viral. This playbook turns consistent uploads into loyal late-night listeners.

## 1. Publishing Cadence (Configured in `.env` & GitHub Vars)
- **Full song:** Every **2 days at `8:00 PM IST`** (`UPLOAD_GAP_DAYS=2`, `PUBLISH_TIME_IST=20:00`).
  - Why `8:00 PM IST`: catches commute-home, dinner unwind, and study-session starts right before peak late-night browsing (`9 PM – 1 AM IST`).
- **Companion 35s Short:** Auto-scheduled `+3 hours` (`11:00 PM IST`, or `1:00 PM IST` if offset lands overnight).
  - Always open each uploaded Short in **YouTube Studio → Related video** and point it to the full song!

## 2. Quality Gate (Your 3-Minute Daily Review)
From the 5 generated songs each morning, **only approve the best 1–2**:
- Reject tracks with robotic pronunciation, awkward Hindi phrasing, or weak hooks in the first 10 seconds.
- Edit the **Title** inside the review page to lead with an emotion + mood keyword (`Bheegi Raatein | 3 AM Rain Hindi Lofi • Study & Sleep Vibes`).
- Preview the **35s Short** collapsible video inside the review page to verify the auto-picked chorus hook hits immediately.

## 3. First 30-Day Channel Structure (Playlists Build Watch Time)
Create 3 playlists in YouTube Studio once you have 4+ uploads:
1. **3 AM Rain & Overthinking — Hindi Lofi**
2. **Late-Night Study & Coding Flow (No Distractions)**
3. **Monsoon Chai & Romantic Chill**

Add every new upload to its matching playlist so YouTube auto-plays your catalog back-to-back (session watch time is one of the strongest Browse recommendation signals for music channels).

## 4. Pinned Comment Template (First 2 Hours Matter)
Pin a short, warm comment on each full video right when it goes public:
> *Put on your headphones. What city are you listening from tonight, and what's keeping you awake? Drop a 🌙 if you needed this.*

Reply to the first 10–15 comments naturally to boost early engagement velocity.

## 5. Audio & Packaging Standards (Built Into Pipeline)
- **Loudness:** Mastered via FFmpeg `loudnorm=I=-14:TP=-1.5:LRA=11` (YouTube's `-14 LUFS` target) + `48 kHz` stereo `256 kbps` AAC.
- **Video:** `1920×1080` with live amber waveform + smooth bottom progress bar (`-preset veryfast -tune stillimage -crf 25` for crisp static graphics at compact file sizes).
- **Language metadata:** `categoryId=10` (Music), `defaultAudioLanguage=hi`, `defaultLanguage=en-IN`.
- **AI disclosure:** `containsSyntheticMedia=true` enabled on every upload + original disclosure in descriptions (safe for long-term monetization policy compliance).

## 6. Weekly 10-Minute Analytics Check (YouTube Studio → Insights)
- **Impressions CTR < 4%?** Test stronger contrast / shorter 2–3 word song title on cover.
- **30-second retention < 55%?** Tighten intro lyrics so vocals/melody hit inside the first 5–8 seconds.
- **Top-performing mood?** Keep approving more tracks in that sub-mood (e.g., Monsoon Rain vs Highway Night Drive).
- **Milestone check (10–15 videos):** Bundle your top 8 tracks into a **20–30 minute "Late Night Hindi Lofi Mix"** compilation — compilations drive huge background-listening watch hours!
