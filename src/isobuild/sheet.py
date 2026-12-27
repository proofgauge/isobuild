"""Proof sheet (3x2 showcase of the six architectural presets) and the demo GIF montage."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from isobuild.export import _check_output, _save_image, animation_state, encode_frames, frame_count
from isobuild.presets import PRESET_INFO, PRESET_NAMES, build_scene, get_preset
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
    out = Path(output)
    fmt = Image.registered_extensions().get(out.suffix.lower())
    if fmt not in Image.SAVE:
        raise ValueError("expected a writable image extension")
    if type(cell_width) is not int or not 160 <= cell_width <= 7680:
        raise ValueError("cell_width must be an integer between 160 and 7680")
    if type(columns) is not int or not 1 <= columns <= len(PRESET_NAMES):
        raise ValueError("columns must be between 1 and the number of presets")
    _check_output(out)
    cw = cell_width
    ch = round(cw * 9 / 16)
    cols = columns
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
    _save_image(canvas, out, fmt)
    return out


def build_demo_gif(output: str | Path, *, width: int = 480, fps: int = 12,
                   seconds_per_preset: float = 3.2, presets: tuple[str, ...] | None = None,
                   seed: int | None = None) -> Path:
    """Animated montage: each preset builds up layer by layer, sweeps to night, cross-fades on."""
    names = [get_preset(name) for name in (PRESET_NAMES if presets is None else presets)]
    if not names:
        raise ValueError("demo requires at least one preset")
    if type(width) is not int or not 32 <= width <= 7680:
        raise ValueError("demo width must be between 32 and 7680")
    if type(fps) is not int or not 1 <= fps <= 100:
        raise ValueError("demo fps must be an integer between 1 and 100")
    n = max(4, frame_count(seconds_per_preset, fps))
    fade = min(n - 1, max(1, round(0.35 * fps)))
    out = Path(output)
    if out.suffix.lower() != ".gif":
        raise ValueError("demo output must have a .gif extension")
    encode_frames(_demo_frames(names, width, n, fade, seed), out, "gif", fps)
    return out


def _demo_frames(names: list[str], width: int, n: int, fade: int,
                 seed: int | None) -> Iterator[Image.Image]:
    """Hold the current scene and a single transition image for the next preset."""
    height = round(width * 9 / 16)
    fnt = font(max(11, round(width * 0.03)), "bold")
    scene = build_scene(names[0], seed)
    head = None
    for ci, name in enumerate(names):
        next_name = names[(ci + 1) % len(names)]
        for i in range(n):
            # End each scene at night and cross-fade into the next foundation.
            u = 0.86 * i / (n - 1)
            p, t = animation_state(u, scene.hero_tod)
            if i == 0 and head is not None:
                img = head
            else:
                img = render(scene, width, height, tod=t, progress=p, supersample=2)
            label = PRESET_INFO[name]["title"]
            if i == n - fade:
                following = build_scene(next_name, seed)
                head = render(following, width, height, tod=following.hero_tod,
                              progress=0, supersample=2)
                target = np.asarray(head, dtype=np.float32)
            if i >= n - fade:
                a = (i - (n - fade) + 1) / (fade + 1)
                f = np.asarray(img, dtype=np.float32) * (1 - a) + target * a
                img = Image.fromarray(np.clip(f + 0.5, 0, 255).astype(np.uint8))
                del f
                if a > 0.5:
                    label = PRESET_INFO[next_name]["title"]
            d = ImageDraw.Draw(img, "RGBA")
            tw = d.textlength(label, font=fnt)
            m = round(width * 0.025)
            d.rounded_rectangle([m, height - m - round(width * 0.055), m + tw + 2 * m,
                                 height - m], radius=6, fill=(10, 10, 14, 170))
            d.text((2 * m, height - m - round(width * 0.048)), label, font=fnt, fill=(240, 232, 216))
            yield img
        del target
        scene = following
