from __future__ import annotations

import base64
import inspect
import math
import re
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any

import numpy as np

from src.config import Settings
from src.idea_generator import SongConcept
from src.video_renderer import get_ffmpeg_exe


def _extract_audio_path_from_result(result: Any, temp_dir: Path | None = None) -> tuple[Path | None, bool]:
    """Walk nested Gradio return payloads (filepath, base64 data URI, dict, tuple, list).

    Returns `(path, is_temp)` so callers can delete temporary decoded files after conversion.
    """
    if isinstance(result, str):
        if result.startswith("data:audio/") and ";base64," in result:
            match = re.match(r"data:audio/([a-zA-Z0-9.+-]+);base64,(.*)", result, re.DOTALL)
            if match:
                subtype = match.group(1).lower()
                ext_map = {"wav": ".wav", "x-wav": ".wav", "mpeg": ".mp3", "mp3": ".mp3", "flac": ".flac", "ogg": ".ogg"}
                ext = ext_map.get(subtype, ".wav")
                out_dir = temp_dir or Path(".")
                out_dir.mkdir(parents=True, exist_ok=True)
                tmp_path = out_dir / f"_hf_decoded_audio{ext}"
                tmp_path.write_bytes(base64.b64decode(match.group(2)))
                return tmp_path, True
        p = Path(result)
        if p.exists() and p.suffix.lower() in {".mp3", ".wav", ".flac", ".ogg", ".m4a"}:
            return p, False
    elif isinstance(result, dict):
        for key in ("path", "name", "value"):
            if key in result:
                found, is_temp = _extract_audio_path_from_result(result[key], temp_dir=temp_dir)
                if found:
                    return found, is_temp
    elif isinstance(result, (list, tuple)):
        for item in result:
            found, is_temp = _extract_audio_path_from_result(item, temp_dir=temp_dir)
            if found:
                return found, is_temp
    return None, False


def _convert_to_mp3(src_path: Path, dst_mp3: Path, bitrate: str = "192k", master_for_youtube: bool = True) -> Path:
    """Convert audio to 48kHz stereo MP3 and master to YouTube loudness (-14 LUFS)."""
    dst_mp3.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = get_ffmpeg_exe()
    af_chain = "highpass=f=30,loudnorm=I=-14:TP=-1.5:LRA=11"
    if src_path.resolve() == dst_mp3.resolve():
        tmp_dst = dst_mp3.with_suffix(".master.mp3")
    else:
        tmp_dst = dst_mp3

    def _run(use_filter: bool) -> subprocess.CompletedProcess[str]:
        cmd = [ffmpeg, "-y", "-i", str(src_path)]
        if use_filter:
            cmd += ["-af", af_chain]
        cmd += ["-ar", "48000", "-ac", "2", "-c:a", "libmp3lame", "-b:a", bitrate, str(tmp_dst)]
        return subprocess.run(cmd, capture_output=True, text=True)

    proc = _run(use_filter=master_for_youtube)
    if proc.returncode != 0 and master_for_youtube:
        proc = _run(use_filter=False)
    if proc.returncode != 0:
        if tmp_dst != dst_mp3 and tmp_dst.exists():
            tmp_dst.unlink()
        raise RuntimeError(f"FFmpeg MP3 conversion failed: {proc.stderr[-500:]}")
    if tmp_dst != dst_mp3:
        shutil.move(str(tmp_dst), str(dst_mp3))
    return dst_mp3


def generate_lofi_demo_mp3(
    output_mp3: Path,
    duration_seconds: float = 48.0,
    bpm: int = 76,
    seed: int = 1,
) -> Path:
    """Synthesize a pleasant, warm ambient lofi chord + soft vinyl + mellow lead MP3 for dry-run tests.

    This avoids fake empty files so FFmpeg waveform, Short peak-energy detection,
    and audio playback work end-to-end with zero network calls.
    """
    sample_rate = 44100
    n_samples = int(sample_rate * duration_seconds)
    t = np.linspace(0.0, duration_seconds, n_samples, endpoint=False, dtype=np.float32)

    rng = np.random.default_rng(seed)

    # Lush minor-9th / major-7th chord progression inspired by mellow Hindi lofi keys (in Hz)
    progressions = [
        [(220.00, 261.63, 329.63, 392.00, 493.88),  # Am9
         (174.61, 220.00, 261.63, 329.63, 392.00),  # Fmaj9
         (196.00, 246.94, 293.66, 392.00, 440.00),  # G6
         (164.81, 196.00, 246.94, 293.66, 392.00)], # Em7
        [(293.66, 349.23, 440.00, 523.25, 659.25),  # Dm9
         (233.08, 293.66, 349.23, 440.00, 523.25),  # Bbmaj9
         (196.00, 233.08, 293.66, 349.23, 440.00),  # Gm9
         (220.00, 261.63, 329.63, 392.00, 440.00)], # Am7
    ]
    chords = progressions[seed % len(progressions)]
    beat_sec = 60.0 / max(60, bpm)
    bar_sec = beat_sec * 4.0

    left = np.zeros(n_samples, dtype=np.float32)
    right = np.zeros(n_samples, dtype=np.float32)

    total_bars = int(math.ceil(duration_seconds / bar_sec))
    for bar_idx in range(total_bars):
        start_s = bar_idx * bar_sec
        end_s = min((bar_idx + 1) * bar_sec, duration_seconds)
        i0 = int(start_s * sample_rate)
        i1 = int(end_s * sample_rate)
        if i1 <= i0:
            continue
        tb = t[i0:i1] - start_s
        bar_len = end_s - start_s

        # Soft Rhodes-like attack/decay envelope
        env = (1.0 - np.exp(-tb * 9.0)) * np.exp(-tb * 0.45)
        if bar_len > 0.2:
            tail = np.clip((bar_len - tb) / 0.2, 0.0, 1.0)
            env *= tail

        chord = chords[bar_idx % len(chords)]
        # Make middle chorus section fuller so the RMS Short selector picks the chorus!
        is_chorus = 0.28 <= (start_s / max(1.0, duration_seconds)) <= 0.72
        amp_mult = 1.45 if is_chorus else 0.90

        for j, freq in enumerate(chord):
            detune = (j - 2) * 0.35
            tone_l = np.sin(2.0 * np.pi * (freq + detune) * tb) * (0.14 / len(chord))
            tone_r = np.sin(2.0 * np.pi * (freq - detune) * tb) * (0.14 / len(chord))
            left[i0:i1] += tone_l * env * amp_mult
            right[i0:i1] += tone_r * env * amp_mult

        # Warm sub bass root note
        root = chord[0] * 0.5
        bass = np.sin(2.0 * np.pi * root * tb) * 0.16 * env * amp_mult
        left[i0:i1] += bass
        right[i0:i1] += bass

        # Gentle boom-bap soft kick on beats 0 and 2.5
        for kick_beat in (0.0, 2.5):
            k_start = start_s + kick_beat * beat_sec
            if k_start >= end_s:
                continue
            ki0 = int(k_start * sample_rate)
            ki1 = min(int((k_start + 0.18) * sample_rate), n_samples)
            tk = t[ki0:ki1] - k_start
            kick_env = np.exp(-tk * 24.0)
            kick_freq = 48.0 + 75.0 * np.exp(-tk * 38.0)
            kick = np.sin(2.0 * np.pi * kick_freq * tk) * kick_env * (0.24 if is_chorus else 0.14)
            left[ki0:ki1] += kick
            right[ki0:ki1] += kick

        # Soft dreamy melody pluck during chorus
        if is_chorus:
            for step in range(4):
                m_start = start_s + step * beat_sec + 0.15
                if m_start >= end_s:
                    continue
                mi0 = int(m_start * sample_rate)
                mi1 = min(int((m_start + 0.9) * sample_rate), n_samples)
                tm = t[mi0:mi1] - m_start
                m_freq = chord[(step + bar_idx) % len(chord)] * 2.0
                m_env = (1.0 - np.exp(-tm * 28.0)) * np.exp(-tm * 3.2)
                lead = np.sin(2.0 * np.pi * m_freq * tm) * m_env * 0.08
                pan = 0.35 if step % 2 == 0 else 0.65
                left[mi0:mi1] += lead * (1.0 - pan * 0.5)
                right[mi0:mi1] += lead * (0.5 + pan * 0.5)

    # Very subtle warm vinyl hiss / rain bed
    noise = rng.normal(0.0, 0.008, size=n_samples).astype(np.float32)
    left += noise
    right += np.roll(noise, 11)

    # Gentle fade-in and fade-out
    fade_samples = min(int(1.2 * sample_rate), n_samples // 4)
    fade_in = np.linspace(0.0, 1.0, fade_samples, dtype=np.float32)
    fade_out = np.linspace(1.0, 0.0, fade_samples, dtype=np.float32)
    left[:fade_samples] *= fade_in
    right[:fade_samples] *= fade_in
    left[-fade_samples:] *= fade_out
    right[-fade_samples:] *= fade_out

    stereo = np.stack([left, right], axis=1)
    peak = float(np.max(np.abs(stereo))) or 1.0
    stereo = np.clip(stereo / max(peak, 1.0) * 0.88, -1.0, 1.0)
    pcm16 = (stereo * 32767.0).astype(np.int16)

    tmp_wav = output_mp3.with_suffix(".tmp.wav")
    tmp_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(tmp_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())

    try:
        _convert_to_mp3(tmp_wav, output_mp3, bitrate="192k")
    finally:
        if tmp_wav.exists():
            tmp_wav.unlink()

    return output_mp3


def _call_acestep_jam(client: Any, concept: SongConcept, duration_seconds: int, temp_dir: Path) -> tuple[Path, bool]:
    """Call live `victor/ace-step-jam` ZeroGPU Space (ACE-Step Turbo, 8 steps, returns base64 WAV)."""
    result = client.predict(
        prompt=concept.lyria_prompt,
        lyrics=concept.lyrics,
        audio_duration=float(duration_seconds),
        infer_step=8,
        guidance_scale=7.0,
        seed=-1,
        lora_name_or_path="",
        lora_weight=0.8,
        api_name="/generate",
    )
    audio_path, is_temp = _extract_audio_path_from_result(result, temp_dir=temp_dir)
    if not audio_path:
        raise RuntimeError(f"ace-step-jam Space returned no usable audio: {str(result)[:200]!r}")
    return audio_path, is_temp


def _call_heartmula(client: Any, concept: SongConcept, duration_seconds: int, temp_dir: Path) -> tuple[Path, bool]:
    """Call live `mrfakename/HeartMuLa` ZeroGPU Space as fallback."""
    tags = concept.genre_tags or "hindi, lofi, chill, acoustic guitar, soft vocals, rain"
    result = client.predict(
        lyrics=concept.lyrics,
        tags=tags,
        max_duration_seconds=float(duration_seconds),
        temperature=1.0,
        topk=50,
        cfg_scale=1.5,
        api_name="/generate_music",
    )
    audio_path, is_temp = _extract_audio_path_from_result(result, temp_dir=temp_dir)
    if not audio_path:
        raise RuntimeError(f"HeartMuLa Space returned no usable audio: {str(result)[:200]!r}")
    return audio_path, is_temp


def _call_acestep_v15(client: Any, concept: SongConcept, duration_seconds: int, temp_dir: Path) -> tuple[Path, bool]:
    """Call live ACE-Music/Ace-Step-v1.5 `/generation_wrapper` endpoint with Hindi vocal support."""
    result = client.predict(
        "acestep-v15-xl-turbo",   # selected_model
        "custom",                 # generation_mode
        "",                       # simple_query_input
        "hi",                     # simple_vocal_language
        concept.lyria_prompt,     # param_4: captions
        concept.lyrics,           # param_5: lyrics
        float(concept.bpm),       # param_6: bpm
        "",                       # param_7: key_scale
        "4",                      # param_8: time_signature
        "hi",                     # param_9: vocal_language (Hindi!)
        8,                        # param_10: inference_steps
        7.0,                      # param_11: guidance_scale
        True,                     # param_12: random_seed_checkbox
        "-1",                     # param_13: seed
        None,                     # param_14: reference_audio
        float(duration_seconds),  # param_15: audio_duration
        1,                        # param_16: batch_size_input (1 saves ZeroGPU quota)
        None,                     # param_17: src_audio
        "",                       # param_18: text2music_audio_code_string
        0.0,                      # param_19: repainting_start
        -1,                       # param_20: repainting_end
        "Fill the audio semantic mask based on the given conditions:",  # param_21: instruction
        1.0,                      # param_22: audio_cover_strength
        "text2music",             # param_23: task_type
        False,                    # param_24: use_adg
        0.0,                      # param_25: cfg_interval_start
        1.0,                      # param_26: cfg_interval_end
        3.0,                      # param_27: shift
        "ode",                    # param_28: infer_method
        "",                       # param_29: custom_timesteps
        "mp3",                    # param_30: audio_format
        0.85,                     # param_31: lm_temperature
        True,                     # param_32: think_checkbox
        2.0,                      # param_33: lm_cfg_scale
        0,                        # param_34: lm_top_k
        0.9,                      # param_35: lm_top_p
        "NO USER INPUT",          # param_36: lm_negative_prompt
        True,                     # param_37: use_cot_metas
        True,                     # param_38: use_cot_caption
        True,                     # param_39: use_cot_language
        False,                    # param_41: constrained_decoding_debug
        True,                     # param_42: allow_lm_batch
        False,                    # param_43: auto_score
        False,                    # param_44: auto_lrc
        0.5,                      # param_45: score_scale
        8,                        # param_46: lm_batch_chunk_size
        "vocals",                 # param_47: track_name
        [],                       # param_48: complete_track_classes
        False,                    # param_49: autogen
        api_name="/generation_wrapper",
    )
    # First element is `_generated_music_sample_1`
    audio_path, is_temp = _extract_audio_path_from_result(result, temp_dir=temp_dir)
    if not audio_path:
        raise RuntimeError(f"ACE-Step v1.5 Space returned no usable audio file: {result!r}")
    return audio_path, is_temp


def _call_acestep_v1(client: Any, concept: SongConcept, duration_seconds: int, temp_dir: Path) -> tuple[Path, bool]:
    """Call live ACE-Step/ACE-Step `/__call__` endpoint."""
    result = client.predict(
        audio_duration=float(duration_seconds),
        prompt=concept.lyria_prompt,
        lyrics=concept.lyrics,
        infer_step=60,
        guidance_scale=15.0,
        scheduler_type="euler",
        cfg_type="apg",
        omega_scale=10.0,
        manual_seeds=None,
        guidance_interval=0.5,
        guidance_interval_decay=0.0,
        min_guidance_scale=3.0,
        use_erg_tag=True,
        use_erg_lyric=False,
        use_erg_diffusion=True,
        oss_steps=None,
        guidance_scale_text=0.0,
        guidance_scale_lyric=0.0,
        audio2audio_enable=False,
        ref_audio_strength=0.5,
        ref_audio_input=None,
        lora_name_or_path="none",
        api_name="/__call__",
    )
    audio_path, is_temp = _extract_audio_path_from_result(result, temp_dir=temp_dir)
    if not audio_path:
        raise RuntimeError(f"ACE-Step v1 Space returned no usable audio file: {result!r}")
    return audio_path, is_temp


def generate_song_audio(
    settings: Settings,
    concept: SongConcept,
    output_mp3: Path,
    seed: int = 1,
    dry_run_duration: float = 48.0,
) -> Path:
    """Generate full Hindi Lofi audio via Hugging Face ZeroGPU (ACE-Step) with fallback Space.

    In `DRY_RUN=true` mode, synthesizes a local ambient lofi MP3 so the full FFmpeg
    rendering pipeline can be verified without GPUs or tokens.
    """
    if settings.dry_run:
        return generate_lofi_demo_mp3(
            output_mp3=output_mp3,
            duration_seconds=dry_run_duration,
            bpm=concept.bpm,
            seed=seed,
        )

    from gradio_client import Client

    spaces_to_try = [settings.hf_space_id]
    if settings.hf_fallback_space_id and settings.hf_fallback_space_id != settings.hf_space_id:
        spaces_to_try.append(settings.hf_fallback_space_id)

    errors: list[str] = []
    client_sig = inspect.signature(Client.__init__).parameters
    for space_id in spaces_to_try:
        try:
            init_kwargs: dict[str, Any] = {}
            if settings.hf_token:
                if "token" in client_sig:
                    init_kwargs["token"] = settings.hf_token
                elif "hf_token" in client_sig:
                    init_kwargs["hf_token"] = settings.hf_token
            client = Client(space_id, **init_kwargs)
            low = space_id.lower()
            if "ace-step-jam" in low:
                raw_audio, is_temp = _call_acestep_jam(client, concept, settings.hf_target_duration_seconds, output_mp3.parent)
            elif "heartmula" in low:
                raw_audio, is_temp = _call_heartmula(client, concept, settings.hf_target_duration_seconds, output_mp3.parent)
            elif "v1.5" in low:
                raw_audio, is_temp = _call_acestep_v15(client, concept, settings.hf_target_duration_seconds, output_mp3.parent)
            else:
                raw_audio, is_temp = _call_acestep_v1(client, concept, settings.hf_target_duration_seconds, output_mp3.parent)
            try:
                return _convert_to_mp3(raw_audio, output_mp3, bitrate="192k")
            finally:
                if is_temp and raw_audio.exists():
                    raw_audio.unlink()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{space_id}: {exc}")

    raise RuntimeError(
        "All Hugging Face ZeroGPU Spaces failed. Verify HF_TOKEN and run "
        "`python scripts/inspect_hf_space.py` to check current endpoint names.\n"
        + "\n".join(errors)
    )
