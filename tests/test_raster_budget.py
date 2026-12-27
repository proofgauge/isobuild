"""Check streaming, file safety and exact rendering math."""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from isobuild import export, sheet
from isobuild.geometry import Scene
from isobuild.render import _background, lighting_for, render


@pytest.mark.parametrize("size,tod", [((139, 809), 0.18), ((512, 259), 0.51), ((177, 1), 0.86)])
def test_bands_match_full_vignette(size, tod):
    w, h = size
    light = lighting_for(tod)
    yy, xx = np.mgrid[:h, :w]
    r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    gradient = np.linspace(0, 1, h)[:, None]
    color = (1 - gradient) * light.bg_top + gradient * light.bg_bottom
    expected = color[:, None, :] * (1 - 0.18 * np.clip(r - 0.3, 0, 1) ** 1.5)[..., None]
    np.testing.assert_array_equal(_background(w, h, light), expected.clip(0, 255).astype("uint8"))


def test_repeated_frames_are_independent_and_reported(monkeypatch):
    calls = []
    updates = []

    def draw(*args, **kw):
        calls.append(kw)
        return Image.new("RGB", (32, 32), "blue")

    monkeypatch.setattr(export, "render", draw)
    frames = export.iter_frames(width=32, height=32, build=False, sweep=False, duration=1, fps=8,
                                progress=lambda i, n: updates.append((i, n)))
    for frame in frames:
        assert frame.getpixel((0, 0)) == (0, 0, 255)
        frame.putpixel((0, 0), (255, 0, 0))
        frame.close()
    assert len(calls) == 1
    assert updates == [(i, 8) for i in range(1, 9)]


def test_montage_streams_and_wraps_with_a_short_transition(tmp_path, monkeypatch):
    draws = []
    colors = []

    def draw(scene, w, h, **kwargs):
        if scene not in draws:
            draws.append(scene)
        return Image.new("RGB", (w, h), "red" if scene.name == "kyoto-machiya" else "blue")

    def encode(frames, out, kind, fps):
        assert not draws
        for frame in frames:
            colors.append(frame.getpixel((0, 0)))
            if len(colors) == 1:
                assert len(draws) == 1

    monkeypatch.setattr(sheet, "build_scene", lambda name, seed: SimpleNamespace(name=name, hero_tod=.5))
    monkeypatch.setattr(sheet, "render", draw)
    monkeypatch.setattr(sheet, "encode_frames", encode)
    sheet.build_demo_gif(tmp_path / "demo.gif", width=160, fps=24, seconds_per_preset=.1,
                         presets=("KYOTO_MACHIYA", "ziggurat-temple"))
    assert colors[0] == (255, 0, 0) and colors[4] == (0, 0, 255)
    assert colors[3] == (64, 0, 191) and colors[-1] == (191, 0, 64)


@pytest.mark.parametrize("kwargs", [dict(width=0), dict(presets=()), dict(seconds_per_preset=-1),
                                     dict(fps=101)])
def test_reject_invalid_montage(tmp_path, kwargs):
    with pytest.raises(ValueError):
        sheet.build_demo_gif(tmp_path / "demo.gif", **kwargs)
    assert not list(tmp_path.iterdir())


def test_render_budget_precedes_allocation():
    with pytest.raises(ValueError, match="raster budget"):
        render(Scene(), 1920, 1080, supersample=1000)


def test_failed_sheet_keeps_previous_output(monkeypatch, tmp_path):
    out = tmp_path / "sheet.png"
    out.write_bytes(b"original")

    def failed(self, path, **kwargs):
        Path(path).write_bytes(b"incomplete")
        raise OSError("interrupted")

    monkeypatch.setattr(Image.Image, "save", failed)
    monkeypatch.setattr(sheet, "render", lambda scene, w, h, **kw: Image.new("RGB", (w, h)))
    with pytest.raises(OSError, match="interrupted"):
        sheet.build_proof_sheet(out, cell_width=160)
    assert list(tmp_path.iterdir()) == [out]
    assert out.read_bytes() == b"original"


def test_empty_encoder_output_keeps_original(monkeypatch, tmp_path):
    out = tmp_path / "keep.mp4"
    out.write_bytes(b"original")
    monkeypatch.setattr(export, "_require_ffmpeg", lambda: None)
    monkeypatch.setattr(export, "_ffmpeg", lambda *args: Path(args[-1]).touch())
    with pytest.raises(RuntimeError, match="no video"):
        export.encode_frames([Image.new("RGB", (16, 16))], out, "mp4", 24)
    assert out.read_bytes() == b"original"


@pytest.mark.skipif(not export.ffmpeg_available(), reason="FFmpeg required")
def test_percent_directory_round_trip(tmp_path):
    out = tmp_path / "100% ready" / "frame.gif"
    images = [Image.new("RGB", (32, 32), color) for color in ("red", "blue")]
    assert export.encode_frames(images, out, "gif", 8) == 2
    with Image.open(out) as clip:
        assert clip.n_frames == 2
        for i, expected in enumerate(images):
            clip.seek(i)
            np.testing.assert_array_equal(clip.convert("RGB"), expected)
