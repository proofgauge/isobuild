"""Proof sheet (3x2 showcase of the six architectural presets) and the demo GIF montage."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from isobuild.export import animation_state, encode_frames
from isobuild.presets import PRESET_INFO, PRESET_NAMES, build_scene
from isobuild.render import render

BG = (14, 15, 20)
LINE = (48, 50, 62)
TEXT = (238, 234, 226)
MUTED = (150, 146, 138)
ACCENT = (214, 168, 104)

_SANS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
]
_SANS_BOLD = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
_SERIF = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
]


def font(size: int, kind: str = "sans") -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    paths = {"sans": _SANS, "bold": _SANS_BOLD, "serif": _SERIF}[kind]
    for path in paths:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def tracked(draw: ImageDraw.ImageDraw, xy, text: str, fnt, fill, spacing: float = 2.0) -> float:
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=fnt, fill=fill)
        x += draw.textlength(ch, font=fnt) + spacing
    return x


def build_proof_sheet(output: str | Path, *, cell_width: int = 800, seed: int | None = None,
                      tod: float | None = None, columns: int = 3) -> Path:
    """Render every preset and lay them out as a labelled 3x2 grid."""
    if cell_width < 160:
        raise ValueError("cell_width must be at least 160")
    cw = cell_width
    ch = round(cw * 9 / 16)
    cols = max(1, columns)
    names = list(PRESET_NAMES)
    rows = (len(names) + cols - 1) // cols
    pad = round(cw * 0.045)
    gap = round(cw * 0.025)
    cap_h = round(cw * 0.1)
    header_h = round(cw * 0.18)
    footer_h = round(cw * 0.05)
    width = pad * 2 + cols * cw + (cols - 1) * gap
    height = header_h + rows * (ch + cap_h) + (rows - 1) * gap + footer_h

    canvas = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(canvas)
    s = cw / 800.0
    tracked(d, (pad, pad * 0.6), "ISOBUILD  ·  PROOF SHEET  ·  v1.0.0", font(round(20 * s), "bold"), ACCENT,
            3.0 * s)
    d.text((pad - 2, pad * 0.6 + 30 * s), "Six procedural isometric dioramas", font=font(round(48 * s), "serif"),
           fill=TEXT)
    sub = ("Painter's-algorithm polyhedra  ·  directional sunlight & ambient occlusion  ·  soft ground shadows"
           "  ·  warm window glow  ·  layered construction")
    d.text((pad, header_h - 32 * s), sub, font=font(round(17 * s)), fill=MUTED)
    d.line([(pad, header_h - 8 * s), (width - pad, header_h - 8 * s)], fill=LINE, width=1)

    f_idx = font(round(14 * s), "bold")
    f_name = font(round(26 * s), "serif")
    f_desc = font(round(14 * s))
    for i, name in enumerate(names):
        r, c = divmod(i, cols)
        x = pad + c * (cw + gap)
        y = header_h + r * (ch + cap_h + gap)
        img = render(build_scene(name, seed), cw, ch, tod=tod, supersample=3)
        canvas.paste(img, (x, y))
        d.rectangle([x, y, x + cw - 1, y + ch - 1], outline=LINE, width=1)
        info = PRESET_INFO[name]
        cy = y + ch + 10 * s
        tracked(d, (x + 2, cy + 8 * s), f"{i + 1:02d}", f_idx, ACCENT, 1.5 * s)
        d.text((x + 34 * s, cy - 2 * s), info["title"], font=f_name, fill=TEXT)
        d.text((x + 36 * s, cy + 34 * s), info["subtitle"], font=f_desc, fill=MUTED)

    foot = "proofgauge / isobuild   ·   CPU-only procedural renderer   ·   MIT"
    d.text((pad, height - footer_h + 4 * s), foot, font=font(round(14 * s)), fill=MUTED)
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out, optimize=True)
    return out


def build_demo_gif(output: str | Path, *, width: int = 480, fps: int = 12,
                   seconds_per_preset: float = 3.2, presets: tuple[str, ...] | None = None,
                   seed: int | None = None) -> Path:
    """Animated montage: each preset builds up layer by layer, sweeps to night, cross-fades on."""
    names = list(presets or PRESET_NAMES)
    height = round(width * 9 / 16)
    n = max(4, int(round(seconds_per_preset * fps)))
    fade = max(1, int(round(0.35 * fps)))
    clips: list[list[np.ndarray]] = []
    labels: list[str] = []
    for name in names:
        scene = build_scene(name, seed)
        clip = []
        for i in range(n):
            # Stop the timeline before the return-to-hero segment so each clip ends at night.
            u = 0.86 * i / (n - 1)
            p, t = animation_state(u, scene.hero_tod)
            clip.append(np.asarray(render(scene, width, height, tod=t, progress=p, supersample=2),
                                  dtype=np.float32))
        clips.append(clip)
        labels.append(PRESET_INFO[name]["title"])
    fnt = font(max(11, round(width * 0.03)), "bold")
    frames: list[Image.Image] = []
    k = len(clips)
    for ci, clip in enumerate(clips):
        nxt = clips[(ci + 1) % k]
        for i in range(n):
            f = clip[i]
            label = labels[ci]
            if i >= n - fade:
                a = (i - (n - fade) + 1) / (fade + 1)
                f = f * (1 - a) + nxt[0] * a
                if a > 0.5:
                    label = labels[(ci + 1) % k]
            img = Image.fromarray(np.clip(f + 0.5, 0, 255).astype(np.uint8))
            d = ImageDraw.Draw(img, "RGBA")
            tw = d.textlength(label, font=fnt)
            m = round(width * 0.025)
            d.rounded_rectangle([m, height - m - round(width * 0.055), m + tw + 2 * m,
                                 height - m], radius=6, fill=(10, 10, 14, 170))
            d.text((2 * m, height - m - round(width * 0.048)), label, font=fnt, fill=(240, 232, 216))
            frames.append(img)
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    encode_frames(frames, out, "gif", fps)
    return out
