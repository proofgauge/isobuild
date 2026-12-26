"""Geometry, compositing, animation sampling and on-disk checks."""

import io
import shutil

import numpy as np
import pytest
from PIL import Image

from isobuild import export, studio
from isobuild.geometry import Scene, box, hexc
from isobuild.presets import PRESET_NAMES, build_scene
from isobuild.render import fit_projection, plinth_faces, project, render


@pytest.mark.parametrize("name", PRESET_NAMES)
@pytest.mark.parametrize("size", [(320, 180), (180, 320)])
def test_full_model_in_frame(name, size):
    scene = build_scene(name)
    faces = plinth_faces(scene) + [f for el in scene.elements for f in el.faces]
    camera = fit_projection(scene, *size)
    xy = np.asarray([project(p, *camera) for face in faces for p in face.pts]) / size
    assert xy.min() >= 0.05 - 1e-10
    assert xy.max() <= 0.95 + 1e-10
    assert np.allclose(xy.min(axis=0) + xy.max(axis=0), 1)


def test_fade_blends_a_decal_with_its_background():
    scene = Scene()
    face = box(-2, -2, 0, 2, 2, 1, hexc("#0b1636"), outline=False)[0]
    face.flat = True
    scene.put([face], grow="fade", shadow=False)
    x, y = map(round, project((0, 0, 1), *fit_projection(scene, 160, 90)))
    start, middle, end = [
        np.array(render(scene, 160, 90, progress=p, supersample=1, ao=False).getpixel((x, y)))
        for p in (0.16, 0.36, 0.56)]
    assert np.max(abs(start - end)) > 50
    assert np.allclose((start + end) / 2, middle, atol=1)


def test_shadows_reach_the_ground_only():
    scene = Scene()
    tower = scene.put(box(-1, -1, 0, 1, 1, 6, hexc("#cccccc")))
    a = np.asarray(render(scene, 240, 180, supersample=1, ao=False))
    tower.shadow = False
    b = np.asarray(render(scene, 240, 180, supersample=1, ao=False))
    assert np.count_nonzero(a != b) > 100
    assert np.array_equal(a[:10], b[:10])
    assert np.array_equal(a[-10:], b[-10:])


def test_timeline_holds_target_and_can_reverse_construction():
    phase = export.animation_state
    assert phase(0.5, 0.4, build_progress=0.6) == (0.6, 0.4)
    assert phase(0.94, 0.4, build_progress=0.6, loop=True)[0] == pytest.approx(0.3)
    assert phase(0.99, 0.4, build=False, build_progress=0.6, loop=True)[0] == 0.6
    assert phase(0.999999, 0.4, loop=True) == pytest.approx((0, 0.4), abs=1e-8)


def test_animation_target_matches_still():
    kwargs = dict(width=100, height=65, supersample=1)
    still = export.render_still(progress=0.32, **kwargs)
    frames = export.iter_frames(**kwargs, duration=1, fps=2, build_progress=0.32, sweep=False)
    first, second = list(frames)
    assert first != still
    assert second == still


def test_preview_and_export_scrub_same_phase(monkeypatch):
    monkeypatch.setattr(studio, "PREVIEW_W", 160)
    monkeypatch.setattr(studio, "PREVIEW_H", 160)
    settings = dict(resolution="90x160", progress=0.6, tod=0.4, u=0.94, loop=1, sweep=0)
    data, _ = studio.render_preview({k: [str(v)] for k, v in settings.items()})
    still, _, _ = studio.export_bytes(settings)
    for raw, ss in [(data, 2), (still, 3)]:
        with Image.open(io.BytesIO(raw)) as img:
            expected = export.render_still(width=90, height=160, progress=0.3, tod=0.4,
                                           seed=1, supersample=ss)
            assert np.array_equal(img, expected)


@pytest.mark.parametrize("kwargs", [dict(progress=-0.1), dict(tod=float("nan")), dict(zoom=0),
                                    dict(supersample=0), dict(supersample=1.2)])
def test_invalid_settings(kwargs):
    with pytest.raises(ValueError):
        render(Scene(), 100, 100, **kwargs)


def test_file_survives_interrupted_encode(tmp_path, monkeypatch):
    dest = tmp_path / "test.mp4"
    dest.write_bytes(b"original")
    monkeypatch.setattr(export, "_require_ffmpeg", lambda: None)

    def fail(*cmd):
        from pathlib import Path
        Path(cmd[-1]).write_bytes(b"partial")
        raise RuntimeError("interrupted")

    monkeypatch.setattr(export, "_ffmpeg", fail)
    with pytest.raises(RuntimeError, match="interrupted"):
        export.encode_frames(iter([Image.new("RGB", (64, 32))]), dest, "mp4", 20)
    assert dest.read_bytes() == b"original"
    assert list(tmp_path.iterdir()) == [dest]


def test_conflicting_suffix(tmp_path):
    with pytest.raises(ValueError, match="conflicts"):
        export.render_to_file(tmp_path / "wrong.png", fmt="mp4")


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="requires ffmpeg")
@pytest.mark.parametrize("fmt", ["mp4", "gif"])
def test_delivered_dimensions_and_duration(tmp_path, fmt):
    output = tmp_path / f"clip.{fmt}"
    result = export.render_to_file(output, width=101, height=67, progress=0.5,
                                   duration=0.17, fps=24, supersample=1, loop=True)
    assert result["frames"] == 4
    if fmt == "gif":
        assert result["resolution"] == "101x67"
        with Image.open(output) as img:
            total = 0
            for i in range(img.n_frames):
                img.seek(i)
                total += img.info["duration"]
        assert total == 170 == result["duration"] * 1000
    else:
        assert result["resolution"] == "102x68"
        assert result["duration"] == pytest.approx(4 / 24)
