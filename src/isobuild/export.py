"""Frame sequences and file export (PNG, GIF, MP4) for isobuild."""

from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
import time as _time
from collections.abc import Callable, Iterable, Iterator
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
    ext = Path(output).suffix.lower()
    known = {".png": "png", ".gif": "gif", ".mp4": "mp4", ".m4v": "mp4", ".mov": "mp4"}.get(ext)
    if fmt is not None:
        if fmt not in FORMATS:
            raise ValueError(f"unknown format {fmt!r}, choose from {', '.join(FORMATS)}")
        if known and fmt != known:
            raise ValueError(f"format {fmt} conflicts with extension {ext}")
        return fmt
    if known:
        return known
    raise ValueError(f"cannot infer format from {output!r}; pass --format png|gif|mp4")


def _check_size(width: int, height: int) -> None:
    if type(width) is not int or type(height) is not int:
        raise ValueError("width and height must be integers")
    if width < 16 or height < 16 or width > 7680 or height > 4320:
        raise ValueError("resolution must be between 16x16 and 7680x4320")


def _check_output(out: Path) -> None:
    if out.is_symlink() or (out.exists() and not out.is_file()):
        raise ValueError("output must be a regular file")
    out.parent.mkdir(parents=True, exist_ok=True)


def _save_image(img: Image.Image, out: Path, fmt: str) -> None:
    _check_output(out)
    with tempfile.TemporaryDirectory(prefix="isobuild-", dir=out.parent) as tmp:
        staged = Path(tmp) / "image"
        img.save(staged, format=fmt, optimize=True)
        staged.replace(out)


def _smooth(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def animation_state(u: float, hero_tod: float, *, build: bool = True, sweep: bool = True,
                    night_tod: float = 0.86, build_progress: float = 1.0,
                    loop: bool = False) -> tuple[float, float]:
    """Sample one cycle. Optional reverse construction closes the loop in its last 12%."""
    if not math.isfinite(u) or not all(0 <= v <= 1 for v in (hero_tod, night_tod, build_progress)):
        raise ValueError("animation phase must be finite and light and progress in [0, 1]")
    u %= 1.0
    progress = build_progress
    if build:
        progress *= _smooth((1 - u) / 0.12) if loop and u > 0.88 else _smooth(u / 0.42)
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
    if duration <= 0 or fps <= 0 or not math.isfinite(duration * fps):
        raise ValueError("duration and fps must be finite and positive")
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
                build_progress: float = 1.0, loop: bool = False,
                supersample: int = 2, progress: Callable[[int, int], None] | None = None,
                ) -> Iterator[Image.Image]:
    """Yield a cycle of construction and changing light without duplicating the endpoint."""
    _check_size(width, height)
    n = frame_count(duration, fps)
    scene = build_scene(get_preset(preset), seed)
    hero = scene.hero_tod if tod is None else tod

    def state(i):
        return animation_state(i / n, hero, build=build, sweep=sweep,
                               build_progress=build_progress, loop=loop)

    current = state(0)
    cached = None
    for i in range(n):
        if cached is None:
            p, t = current
            cached = render(scene, width, height, tod=t, progress=p, supersample=supersample)
        following = state(i + 1) if i + 1 < n else None
        if following == current:
            yield cached.copy()  # callers may draw on or close the image
        else:
            yield cached
            cached = None
        current = following
        if progress is not None:
            progress(i + 1, n)


def _ffmpeg(*args: str) -> None:
    # image2 interprets percent signs anywhere in its input path as sequence
    # syntax. Keep the user-selected parent out of every FFmpeg filename.
    output = Path(args[-1])
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", *args[:-1], output.name],
                       cwd=output.parent, check=True, capture_output=True)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"ffmpeg failed ({exc.returncode}) {exc.stderr.decode(errors='replace').strip()}") from exc


def _gif_ticks(n: int, fps: float) -> int:
    return math.floor(n * 100 / fps + 0.5)


def encode_frames(frames: Iterable[Image.Image], out: Path, kind: str, fps: float) -> int:
    """Spool one frame at a time, then replace the destination after successful encoding."""
    if kind not in ("mp4", "gif"):
        raise ValueError("animation format must be mp4 or gif")
    frame_count(1, fps)
    if kind == "gif" and (fps > 100 or fps < 100 / 65535):
        raise ValueError("GIF frame delays must fit in 1 to 65535 centiseconds")
    _require_ffmpeg()
    out = Path(out)
    infer_format(out, kind)
    _check_output(out)
    with tempfile.TemporaryDirectory(prefix="isobuild-", dir=out.parent) as tmp:
        seq = Path(tmp)
        count = 0
        size = None
        for count, frame in enumerate(frames, start=1):
            if size and frame.size != size:
                raise ValueError("animation frames must have matching sizes")
            size = frame.size
            frame.convert("RGB").save(seq / f"frame_{count:05d}.png", compress_level=1)
        if count == 0:
            raise ValueError("animation requires at least one frame")
        source = ["-framerate", str(fps), "-i", "frame_%05d.png"]
        staged = seq / f"output.{kind}"
        if kind == "mp4":
            _ffmpeg(*source, "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt",
                    "yuv420p", "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-movflags", "+faststart",
                    str(staged))
        else:
            # Two passes keep memory bounded. Count every frame, including
            # colors introduced only on the final frame of a short sequence.
            palette = str(seq / "palette.png")
            _ffmpeg(*source, "-vf", "palettegen=stats_mode=full", "-frames:v", "1", palette)
            delay = _gif_ticks(count, fps) - _gif_ticks(count - 1, fps)
            _ffmpeg(*source, "-i", "palette.png", "-lavfi", "paletteuse=dither=sierra2_4a:diff_mode=rectangle",
                    "-loop", "0", "-final_delay", str(delay), str(staged))
        if not staged.is_file() or staged.stat().st_size == 0:
            raise RuntimeError("ffmpeg produced no video")
        staged.replace(out)
    return count


def render_to_file(output: str | Path, preset: str = "roman-basilica", *, fmt: str | None = None,
                   width: int = 1280, height: int = 720, duration: float = 8.0, fps: float = 24.0,
                   seed: int | None = None, tod: float | None = None, progress: float = 1.0,
                   build: bool = True, sweep: bool = True, loop: bool = False,
                   supersample: int | None = None,
                   on_frame: Callable[[int, int], None] | None = None) -> dict:
    """Render a still or animation to ``output`` and return a small report dict."""
    out = Path(output)
    kind = infer_format(out, fmt)
    _check_output(out)
    started = _time.perf_counter()
    if kind == "png":
        img = render_still(preset, width=width, height=height, seed=seed, tod=tod, progress=progress,
                           supersample=3 if supersample is None else supersample)
        _save_image(img, out, "PNG")
        frames = 1
        actual_duration = 0.0
    else:
        imgs = iter_frames(preset, width=width, height=height, duration=duration, fps=fps, seed=seed,
                           tod=tod, build=build, sweep=sweep, loop=loop, build_progress=progress,
                           supersample=2 if supersample is None else supersample, progress=on_frame)
        frames = encode_frames(imgs, out, kind, fps)
        actual_duration = _gif_ticks(frames, fps) / 100 if kind == "gif" else frames / fps
    size = (width + width % 2, height + height % 2) if kind == "mp4" else (width, height)
    return {
        "preset": get_preset(preset),
        "output": str(out),
        "format": kind,
        "frames": frames,
        "requested_resolution": f"{width}x{height}",
        "resolution": f"{size[0]}x{size[1]}",
        "fps": fps,
        "requested_duration": duration if kind != "png" else 0.0,
        "duration": actual_duration,
        "seconds": round(_time.perf_counter() - started, 3),
    }


