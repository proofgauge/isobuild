"""Frame sequences and file export (PNG, GIF, MP4) for isobuild."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import time as _time
from collections.abc import Callable, Iterator
from pathlib import Path

from PIL import Image

from isobuild.presets import build_scene, get_preset
from isobuild.render import render

FORMATS = ("png", "gif", "mp4")


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def _require_ffmpeg() -> None:
    if not ffmpeg_available():
        raise RuntimeError("ffmpeg was not found on PATH; install ffmpeg for GIF/MP4 export")


def infer_format(output: str | Path, fmt: str | None = None) -> str:
    if fmt:
        if fmt not in FORMATS:
            raise ValueError(f"unknown format {fmt!r}; choose from {', '.join(FORMATS)}")
        return fmt
    ext = Path(output).suffix.lower()
    if ext == ".png":
        return "png"
    if ext == ".gif":
        return "gif"
    if ext in (".mp4", ".m4v", ".mov"):
        return "mp4"
    raise ValueError(f"cannot infer format from {output!r}; pass --format png|gif|mp4")


def _check_size(width: int, height: int) -> None:
    if width < 16 or height < 16 or width > 7680 or height > 4320:
        raise ValueError("resolution must be between 16x16 and 7680x4320")


def _smooth(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def animation_state(u: float, hero_tod: float, *, build: bool = True, sweep: bool = True,
                    night_tod: float = 0.86) -> tuple[float, float]:
    """Map a normalised loop position u in [0, 1) to (build progress, time of day).

    Timeline: layer-by-layer construction (0-42%), hold (42-52%), day-to-night sweep
    (52-80%), hold at night (80-88%), then return to the hero light (88-100%) so the
    loop is seamless.
    """
    u = u % 1.0
    progress = _smooth(u / 0.42) if build else 1.0
    if not sweep:
        return progress, hero_tod
    if u < 0.52:
        tod = hero_tod
    elif u < 0.80:
        tod = hero_tod + (night_tod - hero_tod) * _smooth((u - 0.52) / 0.28)
    elif u < 0.88:
        tod = night_tod
    else:
        tod = night_tod + (hero_tod - night_tod) * _smooth((u - 0.88) / 0.12)
    return progress, tod


def frame_count(duration: float, fps: float) -> int:
    if duration <= 0 or fps <= 0:
        raise ValueError("duration and fps must be positive")
    return max(1, int(round(duration * fps)))


def render_still(preset: str = "roman-basilica", *, width: int = 1280, height: int = 720,
                 seed: int | None = None, tod: float | None = None, progress: float = 1.0,
                 supersample: int = 3) -> Image.Image:
    _check_size(width, height)
    scene = build_scene(get_preset(preset), seed)
    return render(scene, width, height, tod=tod, progress=progress, supersample=supersample)


def iter_frames(preset: str = "roman-basilica", *, width: int = 1280, height: int = 720,
                duration: float = 8.0, fps: float = 24.0, seed: int | None = None,
                tod: float | None = None, build: bool = True, sweep: bool = True,
                supersample: int = 2, progress: Callable[[int, int], None] | None = None,
                ) -> Iterator[Image.Image]:
    """Yield frames of one seamless loop: construction, then a day-to-night light sweep."""
    _check_size(width, height)
    n = frame_count(duration, fps)
    scene = build_scene(get_preset(preset), seed)
    hero = scene.hero_tod if tod is None else tod
    for i in range(n):
        p, t = animation_state(i / n, hero, build=build, sweep=sweep)
        yield render(scene, width, height, tod=t, progress=p, supersample=supersample)
        if progress is not None:
            progress(i + 1, n)


def _encode_mp4(seq_dir: Path, out: Path, fps: float) -> None:
    _require_ffmpeg()
    cmd = [
        "ffmpeg", "-v", "error", "-y", "-framerate", f"{fps}", "-i", str(seq_dir / "frame_%05d.png"),
        "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p",
        "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-movflags", "+faststart", str(out),
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def _encode_gif(seq_dir: Path, out: Path, fps: float) -> None:
    _require_ffmpeg()
    vf = ("split[a][b];[a]palettegen=max_colors=256:stats_mode=diff[p];"
          "[b][p]paletteuse=dither=sierra2_4a:diff_mode=rectangle")
    cmd = ["ffmpeg", "-v", "error", "-y", "-framerate", f"{fps}", "-i", str(seq_dir / "frame_%05d.png"),
           "-vf", vf, "-loop", "0", str(out)]
    subprocess.run(cmd, check=True, capture_output=True)


def encode_frames(frames: list[Image.Image], out: Path, kind: str, fps: float) -> None:
    _require_ffmpeg()
    with tempfile.TemporaryDirectory(prefix="isobuild-") as tmp:
        seq = Path(tmp)
        for i, frame in enumerate(frames):
            frame.convert("RGB").save(seq / f"frame_{i:05d}.png", compress_level=1)
        if kind == "mp4":
            _encode_mp4(seq, out, fps)
        else:
            _encode_gif(seq, out, fps)


def render_to_file(output: str | Path, preset: str = "roman-basilica", *, fmt: str | None = None,
                   width: int = 1280, height: int = 720, duration: float = 8.0, fps: float = 24.0,
                   seed: int | None = None, tod: float | None = None, progress: float = 1.0,
                   build: bool = True, sweep: bool = True, supersample: int | None = None,
                   on_frame: Callable[[int, int], None] | None = None) -> dict:
    """Render a still or animation to ``output`` and return a small report dict."""
    out = Path(output)
    kind = infer_format(out, fmt)
    out.parent.mkdir(parents=True, exist_ok=True)
    started = _time.perf_counter()
    if kind == "png":
        img = render_still(preset, width=width, height=height, seed=seed, tod=tod, progress=progress,
                           supersample=supersample or 3)
        img.save(out, optimize=True)
        frames = 1
    else:
        imgs = list(iter_frames(preset, width=width, height=height, duration=duration, fps=fps, seed=seed,
                                tod=tod, build=build, sweep=sweep, supersample=supersample or 2,
                                progress=on_frame))
        encode_frames(imgs, out, kind, fps)
        frames = len(imgs)
    return {
        "preset": get_preset(preset),
        "output": str(out),
        "format": kind,
        "frames": frames,
        "resolution": f"{width}x{height}",
        "fps": fps,
        "duration": duration if kind != "png" else 0.0,
        "seconds": round(_time.perf_counter() - started, 3),
    }


