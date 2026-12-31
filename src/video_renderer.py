from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import numpy as np

from src.cover_art import create_short_canvas_png
from src.idea_generator import SongConcept


def get_ffmpeg_exe() -> str:
    sys_ffmpeg = shutil.which("ffmpeg")
    if sys_ffmpeg:
        return sys_ffmpeg
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(
            "FFmpeg not found. Install system ffmpeg or run `pip install imageio-ffmpeg`."
        ) from exc


def get_audio_duration(audio_path: Path) -> float:
    """Return duration in seconds using ffprobe if available, else ffmpeg stderr."""
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        proc = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(audio_path),
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return float(proc.stdout.strip())

    ffmpeg = get_ffmpeg_exe()
    proc = subprocess.run([ffmpeg, "-i", str(audio_path)], capture_output=True, text=True)
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
    if not match:
        raise RuntimeError(f"Unable to parse audio duration for {audio_path}")
    hours, minutes, seconds = int(match.group(1)), int(match.group(2)), float(match.group(3))
    return hours * 3600 + minutes * 60 + seconds


def find_best_chorus_start(audio_path: Path, clip_duration: float = 35.0) -> tuple[float, float]:
    """Scan RMS energy to pick the most energetic/lush `clip_duration`-second hook window."""
    total_duration = get_audio_duration(audio_path)
    if total_duration <= clip_duration:
        return 0.0, total_duration

    ffmpeg = get_ffmpeg_exe()
    sample_rate = 8000
    proc = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-i",
            str(audio_path),
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-f",
            "s16le",
            "-",
        ],
        capture_output=True,
    )
    if proc.returncode != 0 or not proc.stdout:
        return max(0.0, total_duration * 0.28), clip_duration

    samples = np.frombuffer(proc.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    win_samples = int(clip_duration * sample_rate)
    step_samples = sample_rate  # 1-second stride

    if len(samples) <= win_samples:
        return 0.0, total_duration

    # Avoid very start/end fades if the track is comfortably longer than clip_duration
    min_start = int(min(total_duration * 0.10, max(0.0, (total_duration - clip_duration) * 0.4)) * sample_rate)
    max_start = len(samples) - win_samples
    if max_start <= min_start:
        return 0.0, clip_duration

    best_idx = min_start
    best_energy = -1.0
    for start in range(min_start, max_start + 1, step_samples):
        seg = samples[start : start + win_samples]
        energy = float(np.mean(seg * seg))
        if energy > best_energy:
            best_energy = energy
            best_idx = start

    return round(best_idx / sample_rate, 2), clip_duration


def render_full_video(
    cover_png: Path,
    audio_mp3: Path,
    output_mp4: Path,
    width: int = 1920,
    height: int = 1080,
) -> Path:
    """Render 1080p full-song MP4 with cover art + live reacting warm waveform + 48kHz AAC."""
    ffmpeg = get_ffmpeg_exe()
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    audio_dur = get_audio_duration(audio_mp3)
    wave_w = int(width * 0.88)
    wave_h = int(height * 0.14)
    wave_x = (width - wave_w) // 2
    wave_y = int(height * 0.78)

    filter_complex = (
        f"[1:a]showwaves=s={wave_w}x{wave_h}:mode=cline:colors=#ffbe6b@0.92:rate=25,format=rgba[wave];"
        f"color=c=#ffbe6b@0.92:s={width}x8:r=25:d={audio_dur:.2f}[bar];"
        f"[0:v][wave]overlay=x={wave_x}:y={wave_y}:format=auto,"
        f"drawbox=x=0:y={height - 8}:w={width}:h=8:color=#ffffff@0.16:t=fill[bg];"
        f"[bg][bar]overlay=x='-w+w*t/{max(audio_dur, 0.1):.2f}':y={height - 8}:shortest=1,"
        "format=yuv420p[v]"
    )
    cmd = [
        ffmpeg,
        "-y",
        "-loop",
        "1",
        "-framerate",
        "25",
        "-i",
        str(cover_png),
        "-i",
        str(audio_mp3),
        "-filter_complex",
        filter_complex,
        "-map",
        "[v]",
        "-map",
        "1:a",
        "-t",
        f"{audio_dur:.2f}",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-tune",
        "stillimage",
        "-g",
        "50",
        "-crf",
        "25",
        "-c:a",
        "aac",
        "-b:a",
        "256k",
        "-ar",
        "48000",
        "-movflags",
        "+faststart",
        str(output_mp4),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg full video render failed:\n{proc.stderr[-800:]}")
    return output_mp4


def render_short_video(
    cover_png: Path,
    audio_mp3: Path,
    output_short_mp4: Path,
    concept: SongConcept,
    channel_name: str,
    clip_duration: float = 35.0,
) -> tuple[Path, float, float]:
    """Auto-cut the highest-energy 35s chorus into a vertical 1080x1920 YouTube Short MP4."""
    ffmpeg = get_ffmpeg_exe()
    output_short_mp4.parent.mkdir(parents=True, exist_ok=True)
    start_sec, actual_dur = find_best_chorus_start(audio_mp3, clip_duration=clip_duration)
    canvas_png = output_short_mp4.with_suffix(".canvas.png")
    create_short_canvas_png(cover_png, canvas_png, concept, channel_name)

    fade_out_start = max(0.0, actual_dur - 1.2)
    filter_complex = (
        f"[1:a]afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out_start:.2f}:d=1.2,asplit=2[aout][awave];"
        "[awave]showwaves=s=920x150:mode=cline:colors=#ffbe6b@0.95:rate=25,format=rgba[wave];"
        "[0:v][wave]overlay=x=80:y=1275:format=auto,format=yuv420p[v]"
    )
    cmd = [
        ffmpeg,
        "-y",
        "-loop",
        "1",
        "-framerate",
        "25",
        "-i",
        str(canvas_png),
        "-ss",
        f"{start_sec:.2f}",
        "-t",
        f"{actual_dur:.2f}",
        "-i",
        str(audio_mp3),
        "-filter_complex",
        filter_complex,
        "-map",
        "[v]",
        "-map",
        "[aout]",
        "-t",
        f"{actual_dur:.2f}",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-tune",
        "stillimage",
        "-g",
        "50",
        "-crf",
        "25",
        "-c:a",
        "aac",
        "-b:a",
        "256k",
        "-ar",
        "48000",
        "-movflags",
        "+faststart",
        str(output_short_mp4),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg Short render failed:\n{proc.stderr[-800:]}")
    finally:
        if canvas_png.exists():
            canvas_png.unlink()

    return output_short_mp4, start_sec, actual_dur
