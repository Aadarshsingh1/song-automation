"""Generate cohesive, supersampled YouTube channel branding assets for Raat Lofi Studio.

Outputs:
  - branding/raat_lofi_avatar_800.png   (800x800, circular-safe emblem)
  - branding/raat_lofi_banner_2560.png  (2560x1440, text centered inside 1546x423 safe area)
  - branding/raat_lofi_watermark_150.png (150x150, subtle transparent subscribe mark)
"""
from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "branding"


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _radial_gradient(size: int, center: tuple[float, float], inner: tuple[int, int, int], outer: tuple[int, int, int]) -> Image.Image:
    """Create smooth radial gradient square image."""
    w = h = size
    img = Image.new("RGB", (w, h))
    px = img.load()
    cx, cy = center
    max_d = math.hypot(max(cx, w - cx), max(cy, h - cy))
    for y in range(h):
        dy = y - cy
        for x in range(w):
            d = math.hypot(x - cx, dy) / max_d
            t = min(1.0, max(0.0, d ** 1.15))
            px[x, y] = (
                int(inner[0] + (outer[0] - inner[0]) * t),
                int(inner[1] + (outer[1] - inner[1]) * t),
                int(inner[2] + (outer[2] - inner[2]) * t),
            )
    return img


def make_avatar(out_path: Path) -> None:
    """Create an iconic 800x800 circular-safe logo (rendered at 1600x1600 and downsampled)."""
    s = 1600
    bg = _radial_gradient(s, (s * 0.5, s * 0.42), (48, 34, 82), (10, 12, 28)).convert("RGBA")

    # Warm ambient backlight halo behind emblem
    halo = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    hd.ellipse((s * 0.18, s * 0.16, s * 0.82, s * 0.80), fill=(255, 180, 96, 56))
    hd.ellipse((s * 0.28, s * 0.14, s * 0.72, s * 0.56), fill=(255, 224, 165, 48))
    halo = halo.filter(ImageFilter.GaussianBlur(radius=95))
    canvas = Image.alpha_composite(bg, halo)

    # Bokeh & subtle stars in outer corners
    rng = random.Random(42)
    stars = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stars)
    for _ in range(55):
        ang = rng.uniform(0, math.tau)
        dist = rng.uniform(s * 0.28, s * 0.48)
        sx = s / 2 + math.cos(ang) * dist
        sy = s / 2 + math.sin(ang) * dist
        sr = rng.choice([2, 3, 4, 6])
        sd.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(255, 240, 210, rng.randint(80, 190)))
    canvas = Image.alpha_composite(canvas, stars)

    # Subtle golden circular ring framing emblem (stays comfortably inside YouTube circle crop)
    ring = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring)
    pad = int(s * 0.115)
    rd.ellipse((pad, pad, s - pad, s - pad), outline=(255, 198, 118, 115), width=6)
    canvas = Image.alpha_composite(canvas, ring)

    # Vinyl record emblem lower-center
    cx, cy = s // 2, int(s * 0.545)
    vr = int(s * 0.235)
    vinyl = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vinyl)
    # Soft drop shadow
    vd.ellipse((cx - vr - 12, cy - vr + 16, cx + vr + 12, cy + vr + 32), fill=(0, 0, 0, 130))
    vinyl = vinyl.filter(ImageFilter.GaussianBlur(radius=22))
    canvas = Image.alpha_composite(canvas, vinyl)

    vinyl_fg = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vinyl_fg)
    vd.ellipse((cx - vr, cy - vr, cx + vr, cy + vr), fill=(20, 22, 38, 255), outline=(255, 206, 135, 195), width=7)
    # Fine vinyl grooves
    for r_frac in (0.86, 0.78, 0.70, 0.62, 0.54):
        gr = int(vr * r_frac)
        vd.ellipse((cx - gr, cy - gr, cx + gr, cy + gr), outline=(92, 86, 130, 88), width=3)
    # Record highlight sheen arcs
    vd.arc((cx - int(vr * 0.84), cy - int(vr * 0.84), cx + int(vr * 0.84), cy + int(vr * 0.84)), start=205, end=248, fill=(255, 232, 195, 70), width=18)
    vd.arc((cx - int(vr * 0.84), cy - int(vr * 0.84), cx + int(vr * 0.84), cy + int(vr * 0.84)), start=25, end=68, fill=(255, 232, 195, 55), width=16)

    # Warm amber center label
    lr = int(vr * 0.36)
    vd.ellipse((cx - lr, cy - lr, cx + lr, cy + lr), fill=(246, 174, 86, 255))
    vd.ellipse((cx - int(lr * 0.78), cy - int(lr * 0.78), cx + int(lr * 0.78), cy + int(lr * 0.78)), outline=(255, 238, 206, 150), width=4)
    # Spindle hole
    hr = int(lr * 0.20)
    vd.ellipse((cx - hr, cy - hr, cx + hr, cy + hr), fill=(18, 18, 34, 255))
    canvas = Image.alpha_composite(canvas, vinyl_fg)

    # Glowing crescent moon nestled above the vinyl (clean iconic silhouette)
    moon_glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    mg = ImageDraw.Draw(moon_glow)
    mx, my = cx, int(s * 0.295)
    mr = int(s * 0.105)
    mg.ellipse((mx - mr * 1.9, my - mr * 1.9, mx + mr * 1.9, my + mr * 1.9), fill=(255, 218, 148, 85))
    moon_glow = moon_glow.filter(ImageFilter.GaussianBlur(radius=42))
    canvas = Image.alpha_composite(canvas, moon_glow)

    # Crisp masked crescent moon
    moon_mask = Image.new("L", (s, s), 0)
    mm = ImageDraw.Draw(moon_mask)
    mm.ellipse((mx - mr, my - mr, mx + mr, my + mr), fill=255)
    mm.ellipse((mx - int(mr * 0.30), my - int(mr * 1.12), mx + int(mr * 1.48), my + int(mr * 0.68)), fill=0)
    moon_fill = Image.new("RGBA", (s, s), (255, 236, 194, 255))
    canvas.paste(moon_fill, (0, 0), moon_mask)

    # Minimal soundwave arc bars below vinyl
    wave = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    wd = ImageDraw.Draw(wave)
    heights = [20, 42, 68, 48, 84, 58, 92, 58, 84, 48, 68, 42, 20]
    bar_w = 18
    gap = 18
    total_w = len(heights) * bar_w + (len(heights) - 1) * gap
    bx0 = (s - total_w) // 2
    by_center = int(s * 0.815)
    for i, bh in enumerate(heights):
        bx = bx0 + i * (bar_w + gap)
        alpha = 205 if 3 <= i <= 9 else 145
        wd.rounded_rectangle((bx, by_center - bh // 2, bx + bar_w, by_center + bh // 2), radius=bar_w // 2, fill=(255, 196, 112, alpha))
    canvas = Image.alpha_composite(canvas, wave)

    # Subtle angled rain lines across outer backdrop
    rain = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    rld = ImageDraw.Draw(rain)
    for _ in range(38):
        rx = rng.randint(60, s - 60)
        ry = rng.randint(60, s - 60)
        ln = rng.randint(50, 120)
        rld.line([(rx, ry), (rx - ln * 0.24, ry + ln)], fill=(220, 232, 255, 36), width=3)
    canvas = Image.alpha_composite(canvas, rain)

    # Small clean monogram subtitle? Better: keep avatar pure iconic (crisp at 48x48!)
    out = canvas.convert("RGB").resize((800, 800), Image.Resampling.LANCZOS)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out.save(out_path, format="PNG", optimize=True)


def make_banner(out_path: Path) -> None:
    """Create 2560x1440 YouTube banner with crisp branding inside 1546x423 safe area."""
    w, h = 2560, 1440
    # Smooth twilight sky gradient
    img = Image.new("RGB", (w, h))
    draw = ImageDraw.Draw(img)
    top = (11, 14, 34)
    mid = (36, 26, 66)
    horizon = (128, 74, 62)
    for y in range(h):
        p = y / (h - 1)
        if p < 0.60:
            k = p / 0.60
            r = int(top[0] + (mid[0] - top[0]) * k)
            g = int(top[1] + (mid[1] - top[1]) * k)
            b = int(top[2] + (mid[2] - top[2]) * k)
        else:
            k = (p - 0.60) / 0.40
            r = int(mid[0] + (horizon[0] - mid[0]) * (k ** 1.45) * 0.72)
            g = int(mid[1] + (horizon[1] - mid[1]) * (k ** 1.45) * 0.62)
            b = int(mid[2] + (horizon[2] - mid[2]) * (k ** 1.45) * 0.55)
        draw.line([(0, y), (w, y)], fill=(r, g, b))

    canvas = img.convert("RGBA")
    rng = random.Random(108)

    # Stars across upper sky (denser outside center band)
    stars = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stars)
    for _ in range(180):
        sx = rng.randint(0, w)
        sy = rng.randint(0, int(h * 0.68))
        sr = rng.choice([1, 2, 2, 3, 4])
        sd.ellipse((sx - sr, sy - sr, sx + sr, sy + sr), fill=(255, 244, 218, rng.randint(75, 215)))
    canvas = Image.alpha_composite(canvas, stars)

    # Subtle dark center vignette strip strictly to boost text legibility across all devices
    scrim = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(scrim).rounded_rectangle(
        (w // 2 - 660, h // 2 - 195, w // 2 + 660, h // 2 + 195),
        radius=48,
        fill=(10, 12, 28, 130),
    )
    scrim = scrim.filter(ImageFilter.GaussianBlur(radius=38))
    canvas = Image.alpha_composite(canvas, scrim)

    # Bright crescent moon perched cleanly outside the text strip (inside desktop band)
    mx, my, mr = int(w * 0.775), int(h * 0.43), 62
    m_halo = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(m_halo).ellipse((mx - mr * 2.5, my - mr * 2.5, mx + mr * 2.5, my + mr * 2.5), fill=(255, 214, 148, 66))
    m_halo = m_halo.filter(ImageFilter.GaussianBlur(radius=46))
    canvas = Image.alpha_composite(canvas, m_halo)
    moon_mask = Image.new("L", (w, h), 0)
    mm = ImageDraw.Draw(moon_mask)
    mm.ellipse((mx - mr, my - mr, mx + mr, my + mr), fill=255)
    mm.ellipse((mx - int(mr * 0.30), my - int(mr * 1.12), mx + int(mr * 1.48), my + int(mr * 0.68)), fill=0)
    canvas.paste(Image.new("RGBA", (w, h), (255, 238, 198, 255)), (0, 0), moon_mask)

    # Warm vinyl glow accent on far left
    lg = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(lg).ellipse((int(w * 0.14) - 240, int(h * 0.56) - 240, int(w * 0.14) + 240, int(h * 0.56) + 240), fill=(255, 168, 86, 52))
    lg = lg.filter(ImageFilter.GaussianBlur(radius=75))
    canvas = Image.alpha_composite(canvas, lg)

    # Subtle city skyline silhouette along lower third (visible on TV & desktop bottom edge)
    sky = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(sky)
    x = 0
    while x < w:
        bw = rng.randint(75, 165)
        bh = rng.randint(int(h * 0.18), int(h * 0.34))
        by = h - bh
        bd.rectangle((x, by, x + bw - 8, h), fill=(10, 12, 26, 220))
        for wy in range(by + 20, h - 40, 28):
            for wx in range(x + 14, x + bw - 24, 24):
                if rng.random() < 0.25:
                    bd.rectangle((wx, wy, wx + 9, wy + 13), fill=(255, 198, 118, rng.randint(90, 190)))
        x += bw
    canvas = Image.alpha_composite(canvas, sky)

    # Warm bokeh circles scattered organically
    bokeh = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    kd = ImageDraw.Draw(bokeh)
    for _ in range(44):
        cx = rng.randint(0, w)
        cy = rng.randint(int(h * 0.25), h)
        rad = rng.randint(24, 96)
        col = rng.choice([(255, 190, 108, 38), (255, 140, 112, 28), (120, 185, 255, 24)])
        kd.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=col)
    bokeh = bokeh.filter(ImageFilter.GaussianBlur(radius=22))
    canvas = Image.alpha_composite(canvas, bokeh)

    # Diagonal gentle rain streaks
    rain = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rain)
    for _ in range(210):
        rx = rng.randint(0, w)
        ry = rng.randint(0, h)
        ln = rng.randint(36, 86)
        rd.line([(rx, ry), (rx - ln * 0.22, ry + ln)], fill=(220, 232, 255, rng.randint(18, 48)), width=2)
    canvas = Image.alpha_composite(canvas, rain)

    # Subtle dark center vignette already placed above before the crescent moon

    # Typography strictly inside YouTube mobile-safe zone: 1546x423 centered (x: 507..2053, y: 508..931)
    draw = ImageDraw.Draw(canvas)
    center_x = w // 2

    tag_font = _load_font(28, bold=True)
    title_font = _load_font(104, bold=True)
    sub_font = _load_font(34, bold=False)
    sched_font = _load_font(27, bold=True)

    # Top pill inside safe zone
    tag = "ORIGINAL  •  HINDI LOFI  •  LATE-NIGHT VIBES"
    tb = draw.textbbox((0, 0), tag, font=tag_font)
    tw, th = tb[2] - tb[0] + 66, tb[3] - tb[1] + 28
    ty = 556
    draw.rounded_rectangle(
        (center_x - tw // 2, ty, center_x + tw // 2, ty + th),
        radius=th // 2,
        fill=(14, 18, 36, 200),
        outline=(255, 200, 120, 185),
        width=2,
    )
    draw.text((center_x, ty + th / 2), tag, font=tag_font, fill=(255, 224, 174, 255), anchor="mm")

    # Main brand name
    brand = "RAAT LOFI STUDIO"
    draw.text((center_x + 4, 704), brand, font=title_font, fill=(0, 0, 0, 165), anchor="mm")
    draw.text((center_x, 700), brand, font=title_font, fill=(255, 250, 244, 255), anchor="mm")

    # Tagline
    sub = "Rain, Nostalgia & Midnight Chill Melodies"
    draw.text((center_x, 782), sub, font=sub_font, fill=(230, 226, 244, 238), anchor="mm")

    # Schedule highlight line (amber accent)
    sched = "NEW TRACK EVERY 2 DAYS  •  8:00 PM IST"
    draw.text((center_x, 846), sched, font=sched_font, fill=(255, 198, 118, 248), anchor="mm")

    # Subtle decorative waveform accents flanking bottom inside safe zone
    bars = [10, 18, 26, 16, 30, 20, 12]
    for side in (-1, 1):
        base_x = center_x + side * 380
        for i, bh in enumerate(bars):
            bx = base_x + side * (i * 16)
            draw.rounded_rectangle((bx - 3, 846 - bh // 2, bx + 3, 846 + bh // 2), radius=3, fill=(255, 198, 118, 165))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, format="PNG", optimize=True)


def make_watermark(out_path: Path) -> None:
    """Create 150x150 transparent corner watermark badge."""
    s = 300
    canvas = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle((12, 12, s - 12, s - 12), radius=64, fill=(14, 18, 36, 195), outline=(255, 198, 118, 210), width=8)
    # Crescent mark
    moon_mask = Image.new("L", (s, s), 0)
    mm = ImageDraw.Draw(moon_mask)
    mm.ellipse((92, 62, 208, 178), fill=255)
    mm.ellipse((134, 48, 232, 152), fill=0)
    canvas.paste(Image.new("RGBA", (s, s), (255, 224, 168, 255)), (0, 0), moon_mask)
    f = _load_font(40, bold=True)
    d.text((s // 2, 226), "LOFI", font=f, fill=(255, 248, 236, 255), anchor="mm")
    out = canvas.resize((150, 150), Image.Resampling.LANCZOS)
    out.save(out_path, format="PNG", optimize=True)


def main() -> None:
    make_avatar(OUT / "raat_lofi_avatar_800.png")
    make_banner(OUT / "raat_lofi_banner_2560.png")
    make_watermark(OUT / "raat_lofi_watermark_150.png")
    for p in sorted(OUT.glob("*.png")):
        print(f"Wrote {p} ({p.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
