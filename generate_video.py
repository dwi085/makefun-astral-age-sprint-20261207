#!/usr/bin/env python3
"""Astral Age Sprint — procedural 80s New Age space magic fantasy video.

Generates a 60s vertical (1080x1920, 24fps) MP4, H.264 + AAC, from pure
procedural art: nebula skies, chrome geometry, glowing sigils, and an
original hooded traveller who opens and closes the pilot. No borrowed
assets, no network, no downloaded media. Deterministic (fixed seeds).

Five shots x 12s:
  1. Traveller on a cliff under a ringed planet (hook shot)
  2. Floating chrome pyramid + torus, rotating sigils
  3. Crystal field with chrome monoliths and a ground sigil
  4. Traveller walking through a glowing star gate
  5. Traveller again, arms raised to a rising dawn planet (bookend)

Audio: original synth pad chords (one per shot) + sparkle arpeggio,
synthesised with numpy, encoded AAC.
"""
import math
import os
import subprocess
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

W, H = 1080, 1920
FPS = 24
DUR = 60
SHOT_LEN = 12
N_SHOTS = 5
OUT_DIR = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- helpers
def vnoise(seed, gh, gw, blur):
    """Smooth value-noise field in [0,1], shape (H, W)."""
    rng = np.random.default_rng(seed)
    small = (rng.random((gh, gw)) * 255).astype(np.uint8)
    img = Image.fromarray(small).resize((W, H), Image.BICUBIC)
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    return np.asarray(img).astype(np.float32) / 255.0


def palette_map(t, stops):
    """Map scalar field t in [0,1] through RGB stops. stops: [(pos, (r,g,b))]."""
    pos = np.array([s[0] for s in stops], dtype=np.float32)
    cols = np.array([s[1] for s in stops], dtype=np.float32)
    out = np.zeros(t.shape + (3,), dtype=np.float32)
    for c in range(3):
        out[..., c] = np.interp(t, pos, cols[:, c])
    return out


NEBULA_STOPS = [
    (0.00, (10, 4, 26)),
    (0.30, (38, 12, 74)),
    (0.55, (88, 26, 110)),
    (0.75, (176, 62, 130)),
    (0.90, (255, 120, 110)),
    (1.00, (255, 205, 150)),
]

CYAN_STOPS = [
    (0.00, (6, 8, 34)),
    (0.35, (16, 40, 92)),
    (0.60, (32, 110, 150)),
    (0.85, (90, 210, 220)),
    (1.00, (200, 245, 255)),
]


def nebula_bg(seed, stops=NEBULA_STOPS, glow=None):
    n = vnoise(seed, 90, 50, 55) * 0.65 + vnoise(seed + 1, 220, 120, 26) * 0.45
    n = np.clip(n, 0, 1)
    img = palette_map(n, stops)
    # vertical falloff: darker at the very top/bottom edges
    yy = np.linspace(0, 1, H)[:, None, None]
    img *= (0.82 + 0.18 * np.sin(np.pi * np.clip(yy, 0, 1)))[..., 0:1] if False else 1.0
    if glow:
        cx, cy, r, color, strength = glow
        y, x = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / r
        g = np.clip(1 - d, 0, 1) ** 2 * strength
        for c in range(3):
            img[..., c] += g * color[c]
    return np.clip(img, 0, 255).astype(np.uint8)


def add_stars(img_arr, seed, count, ymax=1920):
    rng = np.random.default_rng(seed)
    xs = rng.integers(0, W, count)
    ys = rng.integers(0, ymax, count)
    ss = rng.random(count)
    out = img_arr.copy()
    for x, y, s in zip(xs, ys, ss):
        v = 150 + int(105 * s)
        r = 1 if s < 0.7 else 2
        col = (v, v, min(255, v + 20)) if s < 0.5 else ((255, 230, 180) if s < 0.8 else (170, 230, 255))
        x0, x1 = max(0, x - r), min(W, x + r + 1)
        y0, y1 = max(0, y - r), min(H, y + r + 1)
        out[y0:y1, x0:x1] = np.maximum(out[y0:y1, x0:x1], np.array(col, dtype=np.uint8))
    return out


def chrome_gradient(mask_img, top=(235, 240, 250), mid=(120, 130, 150), bot=(60, 66, 88)):
    """Fill a PIL mask with a vertical chrome gradient."""
    grad = np.zeros((H, 3), dtype=np.uint8)
    ys = np.linspace(0, 1, H)
    for c in range(3):
        grad[:, c] = np.interp(ys, [0, 0.35, 0.6, 1.0],
                               [top[c], mid[c], 210 if c < 2 else 235, bot[c]])
    full = np.repeat(grad[:, None, :], W, axis=1)
    base = Image.fromarray(full)
    out = Image.new("RGB", (W, H), (0, 0, 0))
    out.paste(base, (0, 0), mask_img)
    return out


def glow_disc(size, color, core=255):
    """Radial glow sprite (RGBA), size x size."""
    s = size
    y, x = np.mgrid[0:s, 0:s].astype(np.float32)
    d = np.sqrt((x - s / 2) ** 2 + (y - s / 2) ** 2) / (s / 2)
    a = np.clip(1 - d, 0, 1) ** 2.2
    arr = np.zeros((s, s, 4), dtype=np.uint8)
    for c in range(3):
        arr[..., c] = color[c]
    arr[..., 3] = (a * core).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def draw_sigil(draw, cx, cy, r, angle, color, width=4):
    """Rotating magic circle: rings, ticks, rune triangles."""
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=width)
    draw.ellipse([cx - r * 0.72, cy - r * 0.72, cx + r * 0.72, cy + r * 0.72],
                 outline=color, width=max(2, width - 1))
    n = 12
    for k in range(n):
        a = angle + k * 2 * math.pi / n
        x0 = cx + math.cos(a) * r * 0.72
        y0 = cy + math.sin(a) * r * 0.72
        x1 = cx + math.cos(a) * r * 0.98
        y1 = cy + math.sin(a) * r * 0.98
        draw.line([x0, y0, x1, y1], fill=color, width=width)
    for k in range(6):
        a = angle * 1.7 + k * 2 * math.pi / 6
        px = cx + math.cos(a) * r * 0.45
        py = cy + math.sin(a) * r * 0.45
        s = r * 0.09
        draw.polygon([(px, py - s), (px + s * 0.8, py + s * 0.6),
                      (px - s * 0.8, py + s * 0.6)], outline=color, width=2)
    draw.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=color)


# ---------------------------------------------------------------- traveller
def traveller_sprite(arms_raised=False):
    """Original hooded traveller, back view, RGBA 620x1080."""
    S = Image.new("RGBA", (620, 1080), (0, 0, 0, 0))
    d = ImageDraw.Draw(S)
    cx = 310
    # staff (behind body, right hand)
    d.line([(cx + 150, 300), (cx + 168, 1010)], fill=(58, 40, 70, 255), width=12)
    d.line([(cx + 146, 300), (cx + 164, 1010)], fill=(150, 120, 170, 255), width=3)
    # cloak: flared hooded robe
    cloak = [(cx - 78, 300), (cx + 78, 300), (cx + 96, 420), (cx + 150, 1060),
             (cx + 60, 1075), (cx, 1040), (cx - 60, 1075), (cx - 150, 1060),
             (cx - 96, 420)]
    d.polygon(cloak, fill=(16, 10, 34, 255))
    # hood: pointed cowl
    d.polygon([(cx - 92, 330), (cx, 150), (cx + 92, 330)], fill=(16, 10, 34, 255))
    d.ellipse([cx - 88, 210, cx + 88, 380], fill=(16, 10, 34, 255))
    # face shadow with two glowing eyes
    d.ellipse([cx - 52, 262, cx + 52, 368], fill=(4, 2, 10, 255))
    d.ellipse([cx - 30, 300, cx - 14, 314], fill=(140, 240, 255, 255))
    d.ellipse([cx + 14, 300, cx + 30, 314], fill=(140, 240, 255, 255))
    # rim light: cyan left edge, magenta right edge
    d.line([(cx - 78, 300), (cx - 96, 420), (cx - 150, 1060)],
           fill=(110, 230, 255, 255), width=5)
    d.line([(cx + 78, 300), (cx + 96, 420), (cx + 150, 1060)],
           fill=(255, 110, 200, 255), width=5)
    d.arc([cx - 92, 210, cx + 92, 380], start=200, end=340,
          fill=(110, 230, 255, 255), width=5)
    if arms_raised:
        # wide sleeves lifted toward the sky
        d.polygon([(cx - 78, 330), (cx - 260, 90), (cx - 215, 55), (cx - 40, 300)],
                  fill=(16, 10, 34, 255))
        d.polygon([(cx + 78, 330), (cx + 260, 90), (cx + 215, 55), (cx + 40, 300)],
                  fill=(16, 10, 34, 255))
        d.line([(cx - 78, 330), (cx - 260, 90)], fill=(110, 230, 255, 255), width=5)
        d.line([(cx + 78, 330), (cx + 260, 90)], fill=(255, 110, 200, 255), width=5)
    # glowing orb on the staff
    orb = glow_disc(220, (150, 235, 255), core=255)
    S.alpha_composite(orb, (cx + 150 - 110 + 9, 300 - 110))
    d.ellipse([cx + 128, 278, cx + 182, 332], fill=(235, 250, 255, 255))
    return S


# ---------------------------------------------------------------- shots
def shot1_bg():
    img = nebula_bg(11, glow=(540, 560, 700, (120, 60, 90), 0.55))
    img = add_stars(img, 21, 420)
    pil = Image.fromarray(img).convert("RGBA")
    d = ImageDraw.Draw(pil, "RGBA")
    # ringed planet, upper third
    planet = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(planet)
    pd.ellipse([300, 180, 780, 660], fill=(216, 130, 150, 255))
    for i, col in enumerate([(240, 170, 170, 255), (170, 90, 120, 255),
                             (230, 150, 130, 255), (120, 60, 100, 255)]):
        y0 = 260 + i * 95
        pd.rectangle([300, y0, 780, y0 + 42], fill=col)
    planet = planet.filter(ImageFilter.GaussianBlur(1))
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([300, 180, 780, 660], fill=255)
    pil.paste(Image.composite(planet, Image.new("RGBA", (W, H), (0, 0, 0, 0)), mask),
              (0, 0), mask)
    # ring: tilted ellipse band
    ring = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring)
    rd.ellipse([120, 330, 960, 560], outline=(255, 210, 170, 220), width=26)
    rd.ellipse([150, 350, 930, 540], outline=(255, 240, 200, 160), width=10)
    pil.alpha_composite(ring)
    # cliff silhouette at the bottom
    d.polygon([(0, 1920), (0, 1620), (220, 1560), (430, 1640), (650, 1580),
               (860, 1660), (1080, 1600), (1080, 1920)], fill=(8, 4, 18, 255))
    # glow behind where the traveller stands
    glow = glow_disc(900, (190, 90, 160), core=110)
    pil.alpha_composite(glow, (90, 1080))
    return np.asarray(pil.convert("RGB"))


def shot2_bg():
    img = nebula_bg(33, stops=CYAN_STOPS, glow=(540, 900, 800, (40, 90, 120), 0.5))
    img = add_stars(img, 44, 500)
    pil = Image.fromarray(img).convert("RGBA")
    # chrome pyramid (three faces)
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.polygon([(540, 520), (300, 1180), (780, 1180)], fill=255)
    chrome = chrome_gradient(mask)
    pil.paste(chrome, (0, 0), mask)
    d = ImageDraw.Draw(pil, "RGBA")
    d.line([(540, 520), (540, 1180)], fill=(255, 255, 255, 200), width=4)
    d.line([(540, 520), (300, 1180)], fill=(200, 220, 255, 160), width=3)
    d.line([(540, 520), (780, 1180)], fill=(255, 180, 220, 160), width=3)
    # floating chrome torus (ring) around the pyramid
    d.ellipse([250, 700, 830, 1060], outline=(230, 240, 255, 230), width=18)
    d.ellipse([290, 740, 790, 1020], outline=(255, 170, 210, 150), width=6)
    # ground glow
    glow = glow_disc(1000, (90, 170, 220), core=90)
    pil.alpha_composite(glow, (40, 1250))
    return np.asarray(pil.convert("RGB"))


def shot3_bg():
    img = nebula_bg(57, glow=(540, 1500, 700, (110, 60, 110), 0.5))
    img = add_stars(img, 68, 380)
    pil = Image.fromarray(img).convert("RGBA")
    d = ImageDraw.Draw(pil, "RGBA")
    # chrome monoliths
    for x0, x1, y0, col in [(90, 190, 900, (200, 210, 235)),
                            (880, 990, 820, (180, 190, 220)),
                            (420, 500, 1050, (210, 220, 245))]:
        mask = Image.new("L", (W, H), 0)
        md = ImageDraw.Draw(mask)
        md.polygon([(x0, y0), (x1, y0), (x1, 1920), (x0, 1920)], fill=255)
        pil.paste(chrome_gradient(mask), (0, 0), mask)
        d.line([(x0, y0), (x0, 1920)], fill=(255, 255, 255, 180), width=3)
    # glowing crystals
    rng = np.random.default_rng(99)
    for _ in range(14):
        cx = int(rng.integers(60, 1020))
        base = int(rng.integers(1500, 1850))
        wdt = int(rng.integers(26, 70))
        hgt = int(rng.integers(120, 320))
        col = [(150, 235, 255), (255, 130, 210), (190, 160, 255)][int(rng.integers(0, 3))]
        glow = glow_disc(260, col, core=120)
        pil.alpha_composite(glow, (cx - 130, base - hgt - 130))
        d.polygon([(cx - wdt, base), (cx, base - hgt), (cx + wdt, base)],
                  fill=col + (235,))
        d.line([(cx, base - hgt), (cx, base)], fill=(255, 255, 255, 220), width=3)
    # ground
    d.polygon([(0, 1920), (0, 1700), (1080, 1700), (1080, 1920)], fill=(10, 5, 22, 255))
    return np.asarray(pil.convert("RGB"))


def shot4_bg():
    img = nebula_bg(77, glow=(540, 950, 900, (100, 50, 120), 0.55))
    img = add_stars(img, 88, 460)
    pil = Image.fromarray(img).convert("RGBA")
    d = ImageDraw.Draw(pil, "RGBA")
    # star gate: giant glowing ring, centre of frame
    for r, col, wdt in [(430, (255, 120, 200, 90), 90), (400, (255, 170, 220, 160), 40),
                        (370, (240, 245, 255, 230), 14)]:
        d.ellipse([540 - r, 950 - r, 540 + r, 950 + r], outline=col, width=wdt)
    # inner swirl glow
    glow = glow_disc(700, (200, 110, 220), core=130)
    pil.alpha_composite(glow, (190, 600))
    # floor reflection
    d.polygon([(0, 1920), (0, 1620), (1080, 1620), (1080, 1920)], fill=(12, 5, 26, 255))
    glow2 = glow_disc(900, (190, 90, 170), core=100)
    pil.alpha_composite(glow2, (90, 1150))
    return np.asarray(pil.convert("RGB"))


def shot5_bg():
    img = nebula_bg(101, glow=(540, 700, 750, (150, 80, 80), 0.55))
    img = add_stars(img, 111, 420)
    pil = Image.fromarray(img).convert("RGBA")
    d = ImageDraw.Draw(pil, "RGBA")
    # rising dawn planet, low on the horizon
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.ellipse([240, 1080, 840, 1680], fill=255)
    sun = Image.new("RGB", (W, H), (0, 0, 0))
    sd = ImageDraw.Draw(sun)
    for i, col in enumerate([(255, 220, 160), (255, 170, 120), (240, 110, 130),
                             (190, 80, 140), (120, 60, 120)]):
        sd.rectangle([240, 1080 + i * 120, 840, 1080 + (i + 1) * 120], fill=col)
    pil.paste(sun, (0, 0), mask)
    d.ellipse([240, 1080, 840, 1680], outline=(255, 230, 180, 220), width=8)
    # halo glow around the planet
    glow = glow_disc(1100, (255, 160, 120), core=110)
    pil.alpha_composite(glow, (-10, 830))
    # ground
    d.polygon([(0, 1920), (0, 1660), (1080, 1660), (1080, 1920)], fill=(10, 4, 20, 255))
    glow2 = glow_disc(900, (200, 100, 150), core=110)
    pil.alpha_composite(glow2, (90, 1100))
    return np.asarray(pil.convert("RGB"))


BG_BUILDERS = [shot1_bg, shot2_bg, shot3_bg, shot4_bg, shot5_bg]

# ---------------------------------------------------------------- per-frame
TRAVELLER = traveller_sprite(arms_raised=False)
TRAVELLER_RAISED = traveller_sprite(arms_raised=True)


def twinkle_stars(overlay_draw, t, seed, count=130):
    rng = np.random.default_rng(seed)
    xs = rng.integers(0, W, count)
    ys = rng.integers(0, H, count)
    ph = rng.random(count) * 2 * math.pi
    for x, y, p in zip(xs, ys, ph):
        a = 0.5 + 0.5 * math.sin(2 * math.pi * t / 3.0 + p)
        if a < 0.55:
            continue
        v = int(140 + 115 * a)
        overlay_draw.ellipse([x - 2, y - 2, x + 2, y + 2],
                             fill=(v, v, min(255, v + 25), int(90 + 165 * a)))


def render_frame(bg, shot, t_in, t_global):
    """One frame: slow zoom on the shot background + animated overlays."""
    zoom = 1.0 + 0.055 * (t_in / SHOT_LEN)
    if shot == 4:  # last shot: slow pull-back instead
        zoom = 1.055 - 0.055 * (t_in / SHOT_LEN)
    cw, ch = int(W / zoom), int(H / zoom)
    x0, y0 = (W - cw) // 2, (H - ch) // 2
    frame = Image.fromarray(bg).crop((x0, y0, x0 + cw, y0 + ch)).resize((W, H), Image.LANCZOS)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    twinkle_stars(od, t_global, 1000 + shot * 17)
    if shot == 1:
        draw_sigil(od, 540, 420, 150, t_global * 0.12, (120, 225, 255, 200), 4)
        draw_sigil(od, 540, 420, 96, -t_global * 0.2, (255, 150, 210, 180), 3)
    elif shot == 2:
        draw_sigil(od, 540, 1450, 190, t_global * 0.15, (255, 190, 120, 200), 4)
        draw_sigil(od, 200, 420, 90, -t_global * 0.25, (140, 235, 255, 170), 3)
        draw_sigil(od, 880, 420, 90, t_global * 0.25, (255, 150, 210, 170), 3)
    elif shot == 3:
        draw_sigil(od, 540, 1560, 210, t_global * 0.1, (190, 170, 255, 200), 4)
    elif shot == 4:
        # gate swirl: rotating arcs
        for k in range(10):
            a0 = t_global * 0.9 + k * math.pi / 5
            r = 300 + 14 * k
            od.arc([540 - r, 950 - r, 540 + r, 950 + r],
                   start=math.degrees(a0), end=math.degrees(a0) + 130,
                   fill=(255, 170, 225, 150), width=5)
    elif shot == 5:
        draw_sigil(od, 540, 1330, 170, t_global * 0.12, (255, 220, 160, 200), 4)
    frame = Image.alpha_composite(frame.convert("RGBA"), overlay)
    # traveller in shots 1, 4 and 5
    if shot in (0, 3, 4):
        bob = int(7 * math.sin(2 * math.pi * t_global / 5.0))
        if shot == 4:
            sprite = TRAVELLER_RAISED
            px, py = 230, 830 + bob
        elif shot == 3:
            sprite = TRAVELLER
            px, py = 380, 760 + bob
        else:
            sprite = TRAVELLER
            px, py = 230, 780 + bob
        frame.alpha_composite(sprite, (px, py))
    return frame.convert("RGB")


# ---------------------------------------------------------------- audio
def synth_pad(path):
    sr = 44100
    chords = [
        [130.81, 164.81, 196.00, 246.94],          # Cmaj7
        [110.00, 130.81, 164.81, 196.00, 246.94],  # Am9
        [87.31, 110.00, 130.81, 164.81],           # Fmaj7
        [98.00, 146.83, 196.00, 220.00],           # Gsus
        [130.81, 164.81, 196.00, 246.94, 293.66],  # Cmaj9
    ]
    total = sr * DUR
    mix = np.zeros(total, dtype=np.float64)
    rng = np.random.default_rng(7)
    for s, freqs in enumerate(chords):
        start = int(s * SHOT_LEN * sr)
        seg = int((SHOT_LEN + 2) * sr)  # 1s overlap each side
        seg = min(seg, total - start)  # last chord must not overrun 60s
        tt = np.arange(seg) / sr
        env = np.minimum(1.0, tt / 1.5) * np.minimum(1.0, (seg / sr - tt) / 1.5)
        env = env ** 1.5
        sig = np.zeros(seg)
        for f in freqs:
            for mult, amp in [(1.0, 0.30), (2.0, 0.12), (3.0, 0.05), (0.5, 0.10)]:
                det = 1.0 + rng.uniform(-0.0015, 0.0015)
                sig += amp * np.sin(2 * np.pi * f * mult * det * tt)
        # slow shimmer LFO
        sig *= 0.9 + 0.1 * np.sin(2 * np.pi * 0.11 * tt)
        mix[start:start + seg] += sig * env * 0.5
    # sparkle arpeggio: pentatonic blips, seeded
    penta = [523.25, 587.33, 659.25, 783.99, 880.00, 1046.50]
    for s in range(N_SHOTS):
        for k in range(10):
            t0 = s * SHOT_LEN + 0.6 + k * 1.15 + rng.uniform(-0.2, 0.2)
            f = penta[int(rng.integers(0, len(penta)))]
            n = int(0.9 * sr)
            tt = np.arange(n) / sr
            blip = np.sin(2 * np.pi * f * tt) * np.exp(-tt * 4.0) * 0.10
            i0 = int(t0 * sr)
            if i0 + n < total:
                mix[i0:i0 + n] += blip
    mix = np.clip(mix, -0.95, 0.95)
    stereo = np.stack([mix, mix], axis=1)
    pcm = (stereo * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


# ---------------------------------------------------------------- main
def main():
    print("building shot backgrounds ...", flush=True)
    bgs = [fn() for fn in BG_BUILDERS]
    print("synthesising audio ...", flush=True)
    wav = os.path.join(OUT_DIR, "pad.wav")
    synth_pad(wav)
    mp4 = os.path.join(OUT_DIR, "video.mp4")
    cmd = [
        "ffmpeg", "-v", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
        "-r", str(FPS), "-i", "-",
        "-i", wav,
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
        "-preset", "medium", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "128k", "-shortest",
        "-movflags", "+faststart", mp4,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total_frames = FPS * DUR
    for f in range(total_frames):
        t = f / FPS
        shot = min(N_SHOTS - 1, int(t // SHOT_LEN))
        frame = render_frame(bgs[shot], shot, t - shot * SHOT_LEN, t)
        try:
            proc.stdin.write(np.asarray(frame, dtype=np.uint8).tobytes())
        except BrokenPipeError:
            break
        if f % 240 == 0:
            print(f"frame {f}/{total_frames} ({t:.1f}s)", flush=True)
    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise SystemExit(f"ffmpeg failed rc={rc}")
    print("wrote", mp4, flush=True)


if __name__ == "__main__":
    main()
