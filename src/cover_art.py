from __future__ import annotations

import base64
import io
import math
import random
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from src.config import Settings
from src.idea_generator import SongConcept


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _generate_procedural_lofi_bg(width: int, height: int, seed: int) -> Image.Image:
    """Create a moody aesthetic twilight + bokeh lights + rain cover for offline/dry-run mode."""
    rng = random.Random(seed)
    palettes = [
        ((15, 19, 44), (48, 38, 82), (218, 134, 78)),   # Indigo midnight + amber
        ((12, 28, 42), (32, 64, 86), (235, 168, 102)),  # Teal night + golden light
        ((28, 16, 40), (76, 36, 68), (242, 142, 112)),  # Plum dusk + warm peach
        ((14, 30, 30), (36, 66, 60), (222, 178, 104)),  # Monsoon sage + lamp glow
        ((18, 22, 52), (56, 44, 96), (250, 180, 120)),  # Dreamy violet + warm star
    ]
    top, mid, horizon = palettes[seed % len(palettes)]

    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)
    for y in range(height):
        p = y / max(1, height - 1)
        if p < 0.62:
            k = p / 0.62
            r = int(top[0] + (mid[0] - top[0]) * k)
            g = int(top[1] + (mid[1] - top[1]) * k)
            b = int(top[2] + (mid[2] - top[2]) * k)
        else:
            k = (p - 0.62) / 0.38
            r = int(mid[0] + (horizon[0] - mid[0]) * (k ** 1.6) * 0.65)
            g = int(mid[1] + (horizon[1] - mid[1]) * (k ** 1.6) * 0.65)
            b = int(mid[2] + (horizon[2] - mid[2]) * (k ** 1.6) * 0.55)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    # Glowing crescent moon (soft outer halo + crisp crescent)
    halo_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo_layer)
    mx, my = int(width * 0.78), int(height * 0.22)
    mr = int(min(width, height) * 0.068)
    hd.ellipse((mx - mr * 2, my - mr * 2, mx + mr * 2, my + mr * 2), fill=(255, 222, 168, 52))
    halo_layer = halo_layer.filter(ImageFilter.GaussianBlur(radius=26))
    img = Image.alpha_composite(img.convert("RGBA"), halo_layer)

    moon_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    md = ImageDraw.Draw(moon_layer)
    md.ellipse((mx - mr, my - mr, mx + mr, my + mr), fill=(255, 238, 200, 235))
    md.ellipse((mx - int(mr * 0.58), my - int(mr * 1.1), mx + int(mr * 1.15), my + int(mr * 0.85)), fill=(*top, 255))
    moon_layer = moon_layer.filter(ImageFilter.GaussianBlur(radius=1.0))
    img = Image.alpha_composite(img, moon_layer)

    # Stars
    star_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sd = ImageDraw.Draw(star_layer)
    for _ in range(95):
        sx = rng.randint(0, width)
        sy = rng.randint(0, int(height * 0.58))
        sr = rng.choice([1, 1, 2, 2, 3])
        alpha = rng.randint(70, 210)
        sd.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(255, 245, 224, alpha))
    img = Image.alpha_composite(img, star_layer)

    # Soft city skyline silhouette
    sky_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    bd = ImageDraw.Draw(sky_layer)
    x = 0
    while x < width:
        bw = rng.randint(60, 145)
        bh = rng.randint(int(height * 0.14), int(height * 0.34))
        by = height - bh
        bd.rectangle((x, by, x + bw - 6, height), fill=(10, 12, 24, 215))
        for wy in range(by + 16, height - 30, 24):
            for wx in range(x + 12, x + bw - 18, 22):
                if rng.random() < 0.28:
                    bd.rectangle((wx, wy, wx + 8, wy + 11), fill=(255, 200, 120, rng.randint(110, 210)))
        x += bw
    img = Image.alpha_composite(img, sky_layer)

    # Warm blurred bokeh circles
    bokeh = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    kd = ImageDraw.Draw(bokeh)
    for _ in range(28):
        cx = rng.randint(0, width)
        cy = rng.randint(int(height * 0.48), height)
        rad = rng.randint(18, 72)
        color = rng.choice([(255, 190, 108, 42), (255, 145, 120, 32), (120, 190, 255, 28)])
        kd.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=color)
    bokeh = bokeh.filter(ImageFilter.GaussianBlur(radius=14))
    img = Image.alpha_composite(img, bokeh)

    # Diagonal gentle rain streaks
    rain = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rain)
    for _ in range(140):
        rx = rng.randint(0, width)
        ry = rng.randint(0, height)
        ln = rng.randint(24, 64)
        rd.line([(rx, ry), (rx - ln * 0.22, ry + ln)], fill=(220, 232, 255, rng.randint(22, 58)), width=1)
    img = Image.alpha_composite(img, rain)

    # Subtle bottom-right vinyl glow accent
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for i in range(6):
        r = 120 + i * 50
        alpha = max(4, 24 - i * 4)
        gd.ellipse(
            (int(width * 0.22) - r, int(height * 0.72) - r, int(width * 0.22) + r, int(height * 0.72) + r),
            fill=(255, 178, 102, alpha),
        )
    glow = glow.filter(ImageFilter.GaussianBlur(radius=28))
    img = Image.alpha_composite(img, glow)

    return img.convert("RGB")


def _generate_cloudflare_ai_image(settings: Settings, prompt: str) -> Image.Image:
    url = (
        f"https://api.cloudflare.com/client/v4/accounts/{settings.cloudflare_account_id}"
        f"/ai/run/{settings.cloudflare_ai_image_model}"
    )
    headers = {
        "Authorization": f"Bearer {settings.cloudflare_api_token}",
        "Content-Type": "application/json",
    }
    resp = requests.post(
        url,
        headers=headers,
        json={"prompt": prompt, "num_steps": 4},
        timeout=90,
    )
    resp.raise_for_status()
    content_type = resp.headers.get("content-type", "")
    if "application/json" in content_type:
        data = resp.json()
        b64_img = (data.get("result") or {}).get("image")
        if not b64_img:
            raise RuntimeError(f"Cloudflare Workers AI returned no image: {data}")
        img_bytes = base64.b64decode(b64_img)
    else:
        img_bytes = resp.content

    img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    return _crop_fill(img, 1920, 1080)


def _crop_fill(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    src_ratio = img.width / img.height
    dst_ratio = target_w / target_h
    if src_ratio > dst_ratio:
        new_w = int(img.height * dst_ratio)
        left = (img.width - new_w) // 2
        img = img.crop((left, 0, left + new_w, img.height))
    else:
        new_h = int(img.width / dst_ratio)
        top = (img.height - new_h) // 2
        img = img.crop((0, top, img.width, top + new_h))
    return img.resize((target_w, target_h), Image.Resampling.LANCZOS)


def _decorate_cover(
    base_img: Image.Image,
    concept: SongConcept,
    channel_name: str,
) -> Image.Image:
    """Apply cinematic vignette + minimal aesthetic Hindi Lofi title typography."""
    w, h = base_img.size
    rgba = base_img.convert("RGBA")

    # Soft bottom & top gradient scrim for clean readable title without harsh box
    scrim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(scrim)
    for y in range(h):
        if y > int(h * 0.45):
            k = (y - h * 0.45) / (h * 0.55)
            alpha = int(195 * (k ** 1.35))
            sd.line([(0, y), (w, y)], fill=(8, 10, 20, alpha))
        elif y < int(h * 0.22):
            k = 1.0 - (y / (h * 0.22))
            alpha = int(95 * k)
            sd.line([(0, y), (w, y)], fill=(8, 10, 20, alpha))
    rgba = Image.alpha_composite(rgba, scrim)

    draw = ImageDraw.Draw(rgba)
    song_name = concept.title.split("|")[0].strip()

    # Top-left minimal channel pill
    pill_font = _load_font(int(h * 0.025), bold=True)
    pill_text = f"{channel_name.upper()}  •  ORIGINAL LOFI"
    bbox = draw.textbbox((0, 0), pill_text, font=pill_font)
    pw, ph = bbox[2] - bbox[0] + 56, bbox[3] - bbox[1] + 28
    px, py = int(w * 0.045), int(h * 0.055)
    draw.rounded_rectangle(
        (px, py, px + pw, py + ph),
        radius=ph // 2,
        fill=(14, 18, 34, 165),
        outline=(255, 204, 128, 175),
        width=2,
    )
    draw.text((px + pw / 2, py + ph / 2), pill_text, font=pill_font, fill=(255, 232, 195, 255), anchor="mm")

    # Minimal bottom-left title + hook line (space reserved beneath for waveform in MP4!)
    title_font = _load_font(int(h * 0.082), bold=True)
    hook_font = _load_font(int(h * 0.032), bold=False)
    mood_font = _load_font(int(h * 0.024), bold=True)

    tx = int(w * 0.05)
    ty = int(h * 0.56)
    draw.text((tx, ty - int(h * 0.042)), concept.mood.upper(), font=mood_font, fill=(255, 198, 118, 240))
    # Soft drop shadow
    draw.text((tx + 3, ty + 4), song_name, font=title_font, fill=(0, 0, 0, 145))
    draw.text((tx, ty), song_name, font=title_font, fill=(255, 250, 244, 255))
    if concept.hook_line:
        draw.text((tx, ty + int(h * 0.105)), concept.hook_line, font=hook_font, fill=(226, 224, 240, 230))

    return rgba.convert("RGB")


def create_short_canvas_png(
    cover_png: Path,
    output_png: Path,
    concept: SongConcept,
    channel_name: str,
    width: int = 1080,
    height: int = 1920,
) -> Path:
    """Pre-composite the entire static 1080x1920 YouTube Short frame in Pillow.

    Doing blur/crop/shadow/text ONCE here instead of per-frame inside FFmpeg `boxblur`
    makes Short rendering ~50x faster on CPU and GitHub Actions free runners.
    """
    src = Image.open(cover_png).convert("RGB")

    # Full-bleed blurred darkened background
    bg = _crop_fill(src, width, height).filter(ImageFilter.GaussianBlur(radius=34))
    bg_rgba = bg.convert("RGBA")
    darken = Image.new("RGBA", (width, height), (8, 10, 22, 130))
    canvas = Image.alpha_composite(bg_rgba, darken)

    # Centered crisp 16:9 cover card with soft drop shadow
    card_w, card_h = 960, 540
    card_x, card_y = (width - card_w) // 2, 650
    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    shd = ImageDraw.Draw(shadow)
    shd.rounded_rectangle(
        (card_x - 8, card_y + 12, card_x + card_w + 8, card_y + card_h + 24),
        radius=28,
        fill=(0, 0, 0, 140),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=18))
    canvas = Image.alpha_composite(canvas, shadow)

    card = _crop_fill(src, card_w, card_h).convert("RGBA")
    mask = Image.new("L", (card_w, card_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, card_w, card_h), radius=24, fill=255)
    canvas.paste(card, (card_x, card_y), mask)
    ImageDraw.Draw(canvas).rounded_rectangle(
        (card_x, card_y, card_x + card_w, card_y + card_h),
        radius=24,
        outline=(255, 210, 145, 110),
        width=2,
    )

    draw = ImageDraw.Draw(canvas)
    song_name = concept.title.split("|")[0].strip()
    top_font = _load_font(34, bold=True)
    title_font = _load_font(68, bold=True)
    hook_font = _load_font(34, bold=False)
    cta_font = _load_font(32, bold=True)

    # Top pill
    top_text = channel_name.upper()
    tb = draw.textbbox((0, 0), top_text, font=top_font)
    tw, th = tb[2] - tb[0] + 68, tb[3] - tb[1] + 34
    tx = (width - tw) // 2
    ty = 260
    draw.rounded_rectangle(
        (tx, ty, tx + tw, ty + th),
        radius=th // 2,
        fill=(14, 18, 34, 195),
        outline=(255, 204, 128, 190),
        width=2,
    )
    draw.text((tx + tw / 2, ty + th / 2), top_text, font=top_font, fill=(255, 232, 195, 255), anchor="mm")

    # Centered title above card
    s_bbox = draw.textbbox((0, 0), song_name, font=title_font)
    sw = s_bbox[2] - s_bbox[0]
    sx = max(48, (width - sw) // 2)
    draw.text((sx + 3, 393), song_name, font=title_font, fill=(0, 0, 0, 160))
    draw.text((sx, 390), song_name, font=title_font, fill=(255, 250, 244, 255))

    if concept.hook_line:
        hb = draw.textbbox((0, 0), concept.hook_line, font=hook_font)
        hw = hb[2] - hb[0]
        hx = max(40, (width - hw) // 2)
        draw.text((hx, 490), concept.hook_line, font=hook_font, fill=(230, 224, 245, 235))

    # Bottom CTA pill below waveform
    cta = "FULL SONG ON CHANNEL  •  USE HEADPHONES"
    cb = draw.textbbox((0, 0), cta, font=cta_font)
    cw, ch = cb[2] - cb[0] + 76, cb[3] - cb[1] + 38
    cx = (width - cw) // 2
    cy = 1520
    draw.rounded_rectangle(
        (cx, cy, cx + cw, cy + ch),
        radius=ch // 2,
        fill=(245, 168, 76, 235),
    )
    draw.text((cx + cw / 2, cy + ch / 2), cta, font=cta_font, fill=(18, 16, 28, 255), anchor="mm")

    output_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(output_png, format="PNG", optimize=True)
    return output_png


def generate_cover_and_thumbnail(
    settings: Settings,
    concept: SongConcept,
    cover_png_path: Path,
    thumb_jpg_path: Path,
    seed: int = 1,
) -> tuple[Path, Path]:
    """Generate 1920x1080 cover PNG + 1280x720 YouTube thumbnail JPG (<2MB)."""
    use_cf = (
        not settings.dry_run
        and bool(settings.cloudflare_account_id)
        and bool(settings.cloudflare_api_token)
    )
    if use_cf:
        try:
            raw_img = _generate_cloudflare_ai_image(settings, concept.cover_prompt)
        except Exception:  # noqa: BLE001
            raw_img = _generate_procedural_lofi_bg(1920, 1080, seed=seed)
    else:
        raw_img = _generate_procedural_lofi_bg(1920, 1080, seed=seed)

    decorated = _decorate_cover(raw_img, concept, settings.channel_name)

    cover_png_path.parent.mkdir(parents=True, exist_ok=True)
    thumb_jpg_path.parent.mkdir(parents=True, exist_ok=True)
    decorated.save(cover_png_path, format="PNG", optimize=True)

    thumb = decorated.resize((1280, 720), Image.Resampling.LANCZOS)
    quality = 92
    while quality >= 65:
        buf = io.BytesIO()
        thumb.save(buf, format="JPEG", quality=quality, optimize=True)
        if buf.tell() < 1_900_000:
            thumb_jpg_path.write_bytes(buf.getvalue())
            break
        quality -= 7
    else:
        thumb.save(thumb_jpg_path, format="JPEG", quality=60, optimize=True)

    return cover_png_path, thumb_jpg_path
