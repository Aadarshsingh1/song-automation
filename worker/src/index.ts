export interface Env {
  DB: D1Database;
  MEDIA?: R2Bucket;
  CHANNEL_NAME: string;
  UPLOAD_GAP_DAYS: string;
  PUBLISH_TIME_IST: string;
  SHORT_PUBLISH_OFFSET_HOURS: string;
  GITHUB_OWNER: string;
  GITHUB_REPO: string;
  GITHUB_WORKFLOW_FILE: string;
  GITHUB_REF: string;
  GITHUB_DISPATCH_TOKEN: string;
}

interface BatchRow {
  id: string;
  batch_date: string;
  channel_name: string;
  batch_token_hash: string;
  token_expires_at: string;
}

interface SongRow {
  id: string;
  batch_id: string;
  batch_date: string;
  slot_index: number;
  title: string;
  hook_line: string;
  mood: string;
  bpm: number;
  duration_seconds: number;
  description: string;
  lyrics: string;
  audio_key: string | null;
  thumb_key: string | null;
  short_video_key: string | null;
  status: string;
  publish_at_utc: string | null;
  short_publish_at_utc: string | null;
  youtube_video_id: string | null;
  youtube_short_id: string | null;
  error_message: string | null;
}

const IST_OFFSET_MS = 5.5 * 60 * 60 * 1000;

async function sha256Hex(input: string): Promise<string> {
  const bytes = new TextEncoder().encode(input);
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

function constantTimeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) {
    diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  }
  return diff === 0;
}

function esc(value: unknown): string {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function formatUtcToIstLabel(utcIso: string | null): string {
  if (!utcIso) return "";
  const ms = Date.parse(utcIso);
  if (Number.isNaN(ms)) return utcIso;
  const ist = new Date(ms + IST_OFFSET_MS);
  const y = ist.getUTCFullYear();
  const m = String(ist.getUTCMonth() + 1).padStart(2, "0");
  const d = String(ist.getUTCDate()).padStart(2, "0");
  const hh = String(ist.getUTCHours()).padStart(2, "0");
  const mm = String(ist.getUTCMinutes()).padStart(2, "0");
  return `${y}-${m}-${d} ${hh}:${mm} IST`;
}

function parseIstDateTimeInputToUtcIso(raw: string): string | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  // Expected from <input type="datetime-local">: "YYYY-MM-DDTHH:MM"
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(trimmed);
  if (!m) return null;
  const utcMs =
    Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]), Number(m[4]), Number(m[5])) -
    IST_OFFSET_MS;
  return new Date(utcMs).toISOString().replace(/\.\d{3}Z$/, "Z");
}

function computeNextSlotUtc(
  latestScheduledUtc: string | null,
  gapDays: number,
  publishTimeIst: string
): string {
  const [hhStr, mmStr] = publishTimeIst.split(":");
  const hh = Number(hhStr || 20);
  const mm = Number(mmStr || 0);
  const nowMs = Date.now();
  const nowIst = new Date(nowMs + IST_OFFSET_MS);

  let earliestUtcMs =
    Date.UTC(nowIst.getUTCFullYear(), nowIst.getUTCMonth(), nowIst.getUTCDate(), hh, mm) -
    IST_OFFSET_MS;
  if (earliestUtcMs < nowMs + 30 * 60 * 1000) {
    earliestUtcMs += 24 * 60 * 60 * 1000;
  }

  if (!latestScheduledUtc) {
    return new Date(earliestUtcMs).toISOString().replace(/\.\d{3}Z$/, "Z");
  }

  const latestMs = Date.parse(latestScheduledUtc);
  if (Number.isNaN(latestMs) || latestMs < nowMs) {
    return new Date(earliestUtcMs).toISOString().replace(/\.\d{3}Z$/, "Z");
  }

  const latestIst = new Date(latestMs + IST_OFFSET_MS);
  const candidateUtcMs =
    Date.UTC(
      latestIst.getUTCFullYear(),
      latestIst.getUTCMonth(),
      latestIst.getUTCDate() + Math.max(1, gapDays),
      hh,
      mm
    ) - IST_OFFSET_MS;

  return new Date(Math.max(candidateUtcMs, earliestUtcMs)).toISOString().replace(/\.\d{3}Z$/, "Z");
}

function computeShortSlotUtc(fullUtcIso: string, offsetHours: number): string {
  const fullMs = Date.parse(fullUtcIso);
  let candMs = fullMs + offsetHours * 60 * 60 * 1000;
  const candIst = new Date(candMs + IST_OFFSET_MS);
  if (candIst.getUTCHours() >= 1 && candIst.getUTCHours() < 12) {
    candMs =
      Date.UTC(candIst.getUTCFullYear(), candIst.getUTCMonth(), candIst.getUTCDate(), 13, 0) -
      IST_OFFSET_MS;
  }
  const minMs = Date.now() + 30 * 60 * 1000;
  return new Date(Math.max(candMs, minMs)).toISOString().replace(/\.\d{3}Z$/, "Z");
}

async function verifyBatch(env: Env, batchId: string, token: string): Promise<BatchRow | null> {
  if (!batchId || !token) return null;
  const batch = await env.DB.prepare("SELECT * FROM batches WHERE id = ?")
    .bind(batchId)
    .first<BatchRow>();
  if (!batch) return null;
  if (Date.parse(batch.token_expires_at) < Date.now()) return null;
  const actualHash = await sha256Hex(token);
  if (!constantTimeEqual(actualHash, batch.batch_token_hash)) return null;
  return batch;
}

async function triggerGitHubUpload(env: Env, songId: string): Promise<void> {
  if (!env.GITHUB_DISPATCH_TOKEN || env.GITHUB_OWNER === "YOUR_GITHUB_USERNAME") {
    throw new Error("GitHub dispatch token/repo not configured in Cloudflare Worker secrets.");
  }
  const url = `https://api.github.com/repos/${env.GITHUB_OWNER}/${env.GITHUB_REPO}/actions/workflows/${env.GITHUB_WORKFLOW_FILE}/dispatches`;
  const resp = await fetch(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${env.GITHUB_DISPATCH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "Content-Type": "application/json",
      "User-Agent": "song-review-worker",
      "X-GitHub-Api-Version": "2022-11-28",
    },
    body: JSON.stringify({
      ref: env.GITHUB_REF || "main",
      inputs: { song_id: songId },
    }),
  });
  if (!resp.ok) {
    const text = await resp.text();
    throw new Error(`GitHub dispatch failed (${resp.status}): ${text}`);
  }
}

const SECURITY_HEADERS: Record<string, string> = {
  "x-content-type-options": "nosniff",
  "referrer-policy": "no-referrer",
  "x-frame-options": "DENY",
};

function renderReviewPage(
  batch: BatchRow,
  songs: SongRow[],
  token: string,
  env: Env,
  flash: string | null,
  nextSlotUtc: string
): string {
  const cards = songs
    .map((s) => {
      const thumbUrl = s.thumb_key
        ? `/media?batch=${encodeURIComponent(batch.id)}&token=${encodeURIComponent(token)}&key=${encodeURIComponent(s.thumb_key)}`
        : "";
      const audioUrl = s.audio_key
        ? `/media?batch=${encodeURIComponent(batch.id)}&token=${encodeURIComponent(token)}&key=${encodeURIComponent(s.audio_key)}`
        : "";
      const shortUrl = s.short_video_key
        ? `/media?batch=${encodeURIComponent(batch.id)}&token=${encodeURIComponent(token)}&key=${encodeURIComponent(s.short_video_key)}`
        : "";
      const durMin = Math.floor((s.duration_seconds || 0) / 60);
      const durSec = String(Math.floor((s.duration_seconds || 0) % 60)).padStart(2, "0");
      const statusBadgeColor: Record<string, string> = {
        pending_approval: "#f59e0b",
        queued: "#38bdf8",
        uploading: "#818cf8",
        published: "#22c55e",
        rejected: "#64748b",
        failed: "#ef4444",
      };
      const badgeColor = statusBadgeColor[s.status] || "#94a3b8";

      const actionsHtml =
        s.status === "pending_approval"
          ? `
          <form method="POST" action="/api/songs/${encodeURIComponent(s.id)}/approve" class="actions">
            <input type="hidden" name="batch" value="${esc(batch.id)}">
            <input type="hidden" name="token" value="${esc(token)}">
            <label class="field-label">YouTube Title</label>
            <input class="field-input" type="text" name="title" maxlength="100" value="${esc(s.title)}" required>
            <label class="field-label">Description (chapters &amp; Short full-song link are added automatically)</label>
            <textarea class="field-input field-textarea" name="description" rows="4" maxlength="4500">${esc(s.description)}</textarea>
            <label class="field-label">Optional Custom Publish Time (IST) — blank = ${esc(formatUtcToIstLabel(nextSlotUtc))}</label>
            <input class="field-input" type="datetime-local" name="publish_at_ist">
            <div class="btn-row">
              <button type="submit" class="btn btn-approve">Approve &amp; Schedule (+35s Short)</button>
            </div>
          </form>
          <form method="POST" action="/api/songs/${encodeURIComponent(s.id)}/reject" class="reject-form">
            <input type="hidden" name="batch" value="${esc(batch.id)}">
            <input type="hidden" name="token" value="${esc(token)}">
            <button type="submit" class="btn btn-reject">Reject</button>
          </form>`
          : s.status === "failed"
          ? `<div class="meta-note">Status: <b>failed</b>${
              s.publish_at_utc ? ` • Slot: ${esc(formatUtcToIstLabel(s.publish_at_utc))}` : ""
            }${s.error_message ? `<br><span style="color:#f87171">${esc(s.error_message)}</span>` : ""}
            <form method="POST" action="/api/songs/${encodeURIComponent(s.id)}/retry" class="reject-form">
              <input type="hidden" name="batch" value="${esc(batch.id)}">
              <input type="hidden" name="token" value="${esc(token)}">
              <button type="submit" class="btn btn-approve">Retry Upload</button>
            </form></div>`
          : s.status === "published" && s.youtube_video_id
          ? `<div class="meta-note">Published: <a href="https://www.youtube.com/watch?v=${esc(s.youtube_video_id)}" target="_blank" rel="noopener noreferrer">Watch Full Video</a>${
              s.youtube_short_id
                ? ` • <a href="https://www.youtube.com/shorts/${esc(s.youtube_short_id)}" target="_blank" rel="noopener noreferrer">Watch 35s Short</a>`
                : ""
            }<br>Scheduled: ${esc(formatUtcToIstLabel(s.publish_at_utc))}<br><small style="color:#9db0e8">Tip: Open the Short in YouTube Studio and set &ldquo;Related video&rdquo; to the full song.</small></div>`
          : `<div class="meta-note">Status: <b>${esc(s.status)}</b>${
              s.publish_at_utc ? ` • Slot: ${esc(formatUtcToIstLabel(s.publish_at_utc))}` : ""
            }${s.error_message ? `<br><span style="color:#f87171">${esc(s.error_message)}</span>` : ""}</div>`;

      return `
      <article class="card">
        <div class="card-top">
          ${thumbUrl ? `<img class="thumb" src="${esc(thumbUrl)}" alt="${esc(s.title)}" loading="lazy">` : ""}
          <div class="card-info">
            <span class="badge" style="background:${badgeColor}22;color:${badgeColor};border-color:${badgeColor}55">${esc(s.status.replaceAll("_", " "))}</span>
            <h2>${esc(s.title)}</h2>
            <p class="sub">${esc(s.mood)} • ${esc(s.bpm)} BPM • ${durMin}:${durSec}</p>
            <p class="hook">&ldquo;${esc(s.hook_line)}&rdquo;</p>
          </div>
        </div>
        ${audioUrl ? `<audio controls preload="none" src="${esc(audioUrl)}" class="player"></audio>` : ""}
        ${shortUrl ? `<details class="lyrics"><summary>Preview 35s YouTube Short</summary><video controls preload="none" playsinline src="${esc(shortUrl)}" class="short-player"></video></details>` : ""}
        <details class="lyrics">
          <summary>View Lyrics &amp; Description</summary>
          <pre>${esc(s.lyrics)}</pre>
          <p class="desc">${esc(s.description)}</p>
        </details>
        ${actionsHtml}
      </article>`;
    })
    .join("");

  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>${esc(batch.channel_name)} — Daily Review (${esc(batch.batch_date)})</title>
  <style>
    :root { color-scheme: dark; }
    * { box-sizing: border-box; }
    body { margin: 0; padding: 20px 14px 60px; background: #0d1122; color: #f5f2eb; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
    .wrap { max-width: 820px; margin: 0 auto; }
    header { margin-bottom: 20px; padding: 20px 22px; border-radius: 16px; background: linear-gradient(135deg, #1b2242, #2b2042); border: 1px solid #2f3659; }
    header .brand { font-size: 11px; letter-spacing: 1.6px; color: #ffbe6b; font-weight: 700; text-transform: uppercase; }
    header h1 { margin: 6px 0 4px; font-size: 22px; }
    header p { margin: 0; font-size: 13px; color: #c4cae0; }
    .flash { margin-bottom: 16px; padding: 12px 16px; border-radius: 10px; background: #143228; border: 1px solid #22c55e66; color: #bbf7d0; font-size: 13px; }
    .card { background: #161b33; border: 1px solid #2b3252; border-radius: 16px; padding: 18px; margin-bottom: 16px; }
    .card-top { display: flex; gap: 16px; align-items: flex-start; flex-wrap: wrap; }
    .thumb { width: 220px; aspect-ratio: 16/9; object-fit: cover; border-radius: 10px; border: 1px solid #394066; }
    .card-info { flex: 1; min-width: 220px; }
    .badge { display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: 11px; font-weight: 700; text-transform: uppercase; border: 1px solid; margin-bottom: 8px; }
    h2 { margin: 0 0 6px; font-size: 17px; line-height: 1.3; }
    .sub { margin: 0 0 6px; font-size: 12px; color: #ffbe6b; }
    .hook { margin: 0; font-size: 13px; color: #c8cde0; font-style: italic; }
    .player { width: 100%; margin: 14px 0 8px; border-radius: 8px; }
    .short-player { width: 100%; max-width: 280px; border-radius: 12px; border: 1px solid #353d63; margin-top: 8px; display: block; }
    .field-textarea { resize: vertical; font-family: inherit; line-height: 1.45; }
    .slot-pill { display: inline-block; margin-top: 10px; padding: 5px 12px; border-radius: 999px; background: #ffbe6b1f; border: 1px solid #ffbe6b66; color: #ffdca8; font-size: 12px; }
    .lyrics summary { cursor: pointer; font-size: 12px; color: #9db0e8; margin: 6px 0; }
    .lyrics pre { white-space: pre-wrap; font-family: inherit; font-size: 13px; color: #e2e6f5; background: #101428; padding: 12px; border-radius: 8px; border: 1px solid #252b48; }
    .desc { font-size: 12px; color: #b7bdd6; white-space: pre-wrap; }
    .actions { margin-top: 12px; padding-top: 12px; border-top: 1px solid #272e4c; }
    .field-label { display: block; font-size: 11px; color: #aeb6d1; margin: 8px 0 4px; }
    .field-input { width: 100%; padding: 9px 11px; border-radius: 8px; border: 1px solid #353d63; background: #0f1428; color: #fffaf3; font-size: 13px; }
    .btn-row { margin-top: 12px; display: flex; gap: 10px; flex-wrap: wrap; }
    .reject-form { margin-top: 8px; }
    .btn { cursor: pointer; border: none; border-radius: 999px; padding: 10px 18px; font-size: 13px; font-weight: 700; }
    .btn-approve { background: #ffbe6b; color: #16182c; }
    .btn-reject { background: transparent; color: #cbd5e1; border: 1px solid #475569; }
    .meta-note { margin-top: 12px; font-size: 13px; color: #c8d2ec; padding: 10px 12px; background: #10152a; border-radius: 8px; }
    .meta-note a { color: #ffbe6b; }
    @media (max-width: 600px) { .thumb { width: 100%; } }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div class="brand">${esc(batch.channel_name)}</div>
      <h1>Daily Song Review • ${esc(batch.batch_date)}</h1>
      <p>Listen to all ${songs.length} tracks and approve your favorite 1–2 songs. Auto-gap: +${esc(env.UPLOAD_GAP_DAYS)} days at ${esc(env.PUBLISH_TIME_IST)} IST.</p>
      <div class="slot-pill">Next free YouTube slot: <b>${esc(formatUtcToIstLabel(nextSlotUtc))}</b></div>
    </header>
    ${flash ? `<div class="flash">${esc(flash)}</div>` : ""}
    ${cards}
  </div>
</body>
</html>`;
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);

    if (url.pathname === "/health") {
      return Response.json({ ok: true, channel: env.CHANNEL_NAME });
    }

    if (url.pathname === "/media" && request.method === "GET") {
      const batchId = url.searchParams.get("batch") || "";
      const token = url.searchParams.get("token") || "";
      const key = url.searchParams.get("key") || "";
      const batch = await verifyBatch(env, batchId, token);
      if (!batch) {
        return new Response("Forbidden", { status: 403, headers: SECURITY_HEADERS });
      }

      if (key.startsWith("gh:")) {
        // Verify this asset key actually belongs to a song in THIS batch
        const ownSong = await env.DB.prepare(
          `SELECT id FROM songs
           WHERE batch_id = ? AND (audio_key = ? OR thumb_key = ? OR short_video_key = ?)
           LIMIT 1`
        )
          .bind(batchId, key, key, key)
          .first<{ id: string }>();
        if (!ownSong) {
          return new Response("Forbidden", { status: 403, headers: SECURITY_HEADERS });
        }
        const parts = key.split(":");
        if (parts.length < 3 || !/^\d+$/.test(parts[1])) {
          return new Response("Invalid key", { status: 400, headers: SECURITY_HEADERS });
        }
        const assetId = parts[1];
        const filename = parts.slice(2).join(":").toLowerCase();
        const ghUrl = `https://api.github.com/repos/${env.GITHUB_OWNER}/${env.GITHUB_REPO}/releases/assets/${assetId}`;
        const first = await fetch(ghUrl, {
          method: "GET",
          redirect: "manual",
          headers: {
            Authorization: `Bearer ${env.GITHUB_DISPATCH_TOKEN}`,
            Accept: "application/octet-stream",
            "User-Agent": "song-review-worker",
            "X-GitHub-Api-Version": "2022-11-28",
          },
        });
        const location = first.headers.get("location");
        if (!location) {
          if (first.status === 404) return new Response("Not Found", { status: 404, headers: SECURITY_HEADERS });
          if (!first.ok) return new Response(`GitHub media error (${first.status})`, { status: 502, headers: SECURITY_HEADERS });
        }
        const upstreamHeaders = new Headers();
        const rangeHdr = request.headers.get("range");
        if (rangeHdr) upstreamHeaders.set("range", rangeHdr);
        const mediaResp = location ? await fetch(location, { headers: upstreamHeaders }) : first;
        if (!mediaResp.ok && mediaResp.status !== 206) {
          return new Response("Media fetch failed", { status: mediaResp.status, headers: SECURITY_HEADERS });
        }
        const ctype = filename.endsWith(".mp3")
          ? "audio/mpeg"
          : filename.endsWith(".mp4")
          ? "video/mp4"
          : filename.endsWith(".jpg") || filename.endsWith(".jpeg")
          ? "image/jpeg"
          : filename.endsWith(".png")
          ? "image/png"
          : mediaResp.headers.get("content-type") || "application/octet-stream";
        const headers = new Headers(SECURITY_HEADERS);
        headers.set("content-type", ctype);
        headers.set("accept-ranges", "bytes");
        headers.set("cache-control", "private, max-age=3600");
        const cr = mediaResp.headers.get("content-range");
        const cl = mediaResp.headers.get("content-length");
        if (cr) headers.set("content-range", cr);
        if (cl) headers.set("content-length", cl);
        return new Response(mediaResp.body, {
          status: mediaResp.status,
          headers,
        });
      }

      if (!env.MEDIA || !key.startsWith(`${batchId}/`) || key.includes("..")) {
        return new Response("Forbidden", { status: 403, headers: SECURITY_HEADERS });
      }
      const obj = await env.MEDIA.get(key, {
        range: request.headers.get("range") ? request.headers : undefined,
      });
      if (!obj) return new Response("Not Found", { status: 404, headers: SECURITY_HEADERS });
      const headers = new Headers(SECURITY_HEADERS);
      obj.writeHttpMetadata(headers);
      headers.set("etag", obj.httpEtag);
      headers.set("accept-ranges", "bytes");
      headers.set("cache-control", "private, max-age=3600");
      return new Response(obj.body, {
        status: obj.range ? 206 : 200,
        headers,
      });
    }

    if (url.pathname === "/review" && request.method === "GET") {
      const batchId = url.searchParams.get("batch") || "";
      const token = url.searchParams.get("token") || "";
      const flash = url.searchParams.get("msg");
      const batch = await verifyBatch(env, batchId, token);
      if (!batch) {
        return new Response("Invalid or expired review link.", { status: 403, headers: SECURITY_HEADERS });
      }
      const { results } = await env.DB.prepare(
        "SELECT * FROM songs WHERE batch_id = ? ORDER BY slot_index ASC"
      )
        .bind(batchId)
        .all<SongRow>();
      const latest = await env.DB.prepare(
        `SELECT publish_at_utc FROM songs
         WHERE status IN ('queued','uploading','published') AND publish_at_utc IS NOT NULL
         ORDER BY publish_at_utc DESC LIMIT 1`
      ).first<{ publish_at_utc: string }>();
      const nextSlotUtc = computeNextSlotUtc(
        latest?.publish_at_utc || null,
        Number(env.UPLOAD_GAP_DAYS || "2"),
        env.PUBLISH_TIME_IST || "20:00"
      );
      return new Response(renderReviewPage(batch, results || [], token, env, flash, nextSlotUtc), {
        headers: { "content-type": "text/html; charset=utf-8", ...SECURITY_HEADERS },
      });
    }

    const approveMatch = /^\/api\/songs\/([^/]+)\/approve$/.exec(url.pathname);
    if (approveMatch && request.method === "POST") {
      const songId = decodeURIComponent(approveMatch[1]);
      const form = await request.formData();
      const batchId = String(form.get("batch") || "");
      const token = String(form.get("token") || "");
      const titleOverride = String(form.get("title") || "").trim().slice(0, 100);
      const descOverride = String(form.get("description") || "").trim().slice(0, 4500);
      const customIst = String(form.get("publish_at_ist") || "").trim();

      const batch = await verifyBatch(env, batchId, token);
      if (!batch) return new Response("Forbidden", { status: 403, headers: SECURITY_HEADERS });

      const song = await env.DB.prepare("SELECT * FROM songs WHERE id = ? AND batch_id = ?")
        .bind(songId, batchId)
        .first<SongRow>();
      if (!song) return new Response("Song not found", { status: 404, headers: SECURITY_HEADERS });

      const latest = await env.DB.prepare(
        `SELECT publish_at_utc FROM songs
         WHERE status IN ('queued','uploading','published') AND publish_at_utc IS NOT NULL
         ORDER BY publish_at_utc DESC LIMIT 1`
      ).first<{ publish_at_utc: string }>();

      const gapDays = Number(env.UPLOAD_GAP_DAYS || "2");
      const publishAtUtc =
        parseIstDateTimeInputToUtcIso(customIst) ||
        computeNextSlotUtc(latest?.publish_at_utc || null, gapDays, env.PUBLISH_TIME_IST || "20:00");
      const shortPublishAtUtc = computeShortSlotUtc(
        publishAtUtc,
        Number(env.SHORT_PUBLISH_OFFSET_HOURS || "3")
      );
      const nowIso = new Date().toISOString().replace(/\.\d{3}Z$/, "Z");

      const updateRes = await env.DB.prepare(
        `UPDATE songs
         SET status = 'queued',
             publish_at_utc = ?,
             short_publish_at_utc = ?,
             title = ?,
             description = ?,
             approved_at = ?,
             updated_at = ?
         WHERE id = ? AND batch_id = ? AND status = 'pending_approval'`
      )
        .bind(
          publishAtUtc,
          shortPublishAtUtc,
          titleOverride || song.title,
          descOverride || song.description,
          nowIso,
          nowIso,
          songId,
          batchId
        )
        .run();

      if ((updateRes.meta?.changes || 0) === 0) {
        return Response.redirect(
          `${url.origin}/review?batch=${encodeURIComponent(batchId)}&token=${encodeURIComponent(token)}&msg=${encodeURIComponent("Already processed — duplicate upload prevented.")}`,
          303
        );
      }

      try {
        await triggerGitHubUpload(env, songId);
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        await env.DB.prepare("UPDATE songs SET status = 'failed', error_message = ?, updated_at = ? WHERE id = ?")
          .bind(msg.slice(0, 900), nowIso, songId)
          .run();
        return Response.redirect(
          `${url.origin}/review?batch=${encodeURIComponent(batchId)}&token=${encodeURIComponent(token)}&msg=${encodeURIComponent("Upload trigger failed: " + msg)}`,
          303
        );
      }

      return Response.redirect(
        `${url.origin}/review?batch=${encodeURIComponent(batchId)}&token=${encodeURIComponent(token)}&msg=${encodeURIComponent("Approved! Upload triggered for " + formatUtcToIstLabel(publishAtUtc))}`,
        303
      );
    }

    const retryMatch = /^\/api\/songs\/([^/]+)\/retry$/.exec(url.pathname);
    if (retryMatch && request.method === "POST") {
      const songId = decodeURIComponent(retryMatch[1]);
      const form = await request.formData();
      const batchId = String(form.get("batch") || "");
      const token = String(form.get("token") || "");
      const batch = await verifyBatch(env, batchId, token);
      if (!batch) return new Response("Forbidden", { status: 403, headers: SECURITY_HEADERS });

      const nowIso = new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
      const upd = await env.DB.prepare(
        "UPDATE songs SET status = 'queued', error_message = NULL, updated_at = ? WHERE id = ? AND batch_id = ? AND status = 'failed'"
      )
        .bind(nowIso, songId, batchId)
        .run();
      if ((upd.meta?.changes || 0) === 0) {
        return Response.redirect(
          `${url.origin}/review?batch=${encodeURIComponent(batchId)}&token=${encodeURIComponent(token)}&msg=${encodeURIComponent("Song is not in failed state.")}`,
          303
        );
      }
      try {
        await triggerGitHubUpload(env, songId);
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err);
        await env.DB.prepare("UPDATE songs SET status = 'failed', error_message = ?, updated_at = ? WHERE id = ?")
          .bind(msg.slice(0, 900), nowIso, songId)
          .run();
        return Response.redirect(
          `${url.origin}/review?batch=${encodeURIComponent(batchId)}&token=${encodeURIComponent(token)}&msg=${encodeURIComponent("Retry failed: " + msg)}`,
          303
        );
      }
      return Response.redirect(
        `${url.origin}/review?batch=${encodeURIComponent(batchId)}&token=${encodeURIComponent(token)}&msg=${encodeURIComponent("Retry dispatched to GitHub Actions.")}`,
        303
      );
    }

    const rejectMatch = /^\/api\/songs\/([^/]+)\/reject$/.exec(url.pathname);
    if (rejectMatch && request.method === "POST") {
      const songId = decodeURIComponent(rejectMatch[1]);
      const form = await request.formData();
      const batchId = String(form.get("batch") || "");
      const token = String(form.get("token") || "");
      const batch = await verifyBatch(env, batchId, token);
      if (!batch) return new Response("Forbidden", { status: 403, headers: SECURITY_HEADERS });

      const nowIso = new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
      await env.DB.prepare(
        "UPDATE songs SET status = 'rejected', updated_at = ? WHERE id = ? AND batch_id = ? AND status = 'pending_approval'"
      )
        .bind(nowIso, songId, batchId)
        .run();

      return Response.redirect(
        `${url.origin}/review?batch=${encodeURIComponent(batchId)}&token=${encodeURIComponent(token)}&msg=${encodeURIComponent("Song rejected. Draft will be pruned automatically.")}`,
        303
      );
    }

    return new Response("Not Found", { status: 404 });
  },
};
