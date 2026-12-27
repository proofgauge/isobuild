import io
import json
import shutil
import threading
import urllib.error
import urllib.request

import numpy as np
import pytest
from PIL import Image

from isobuild import PRESET_NAMES, __version__, build_scene
from isobuild.cli import main
from isobuild.export import animation_state, infer_format, render_still, render_to_file
from isobuild.geometry import FOUNDATION, box, gable_roof, pointed_uv
from isobuild.render import lighting_for, painter_order, render
from isobuild.sheet import build_proof_sheet
from isobuild.studio import create_studio_server, export_bytes, meta, render_preview

EXPECTED = ["roman-basilica", "kyoto-machiya", "medieval-keep", "gothic-cathedral", "modern-skyline",
            "ziggurat-temple"]


def test_version():
    assert __version__ == "1.0.0"


def test_preset_names():
    assert list(PRESET_NAMES) == EXPECTED


@pytest.mark.parametrize("name", EXPECTED)
def test_scene_builds(name):
    scene = build_scene(name, 1)
    assert scene.name == name
    assert len(scene.elements) > 5
    assert all(len(f.pts) >= 3 for el in scene.elements for f in el.faces)
    layers = {el.layer for el in scene.elements}
    assert FOUNDATION in layers


def test_unknown_preset():
    with pytest.raises(ValueError):
        build_scene("castle-in-the-sky")


def test_preset_alias_underscore():
    assert build_scene("kyoto_machiya").name == "kyoto-machiya"


def test_seed_determinism():
    a = render_still("medieval-keep", width=160, height=90, seed=3, supersample=1)
    b = render_still("medieval-keep", width=160, height=90, seed=3, supersample=1)
    assert np.array_equal(np.asarray(a), np.asarray(b))


@pytest.mark.parametrize("name", EXPECTED)
def test_render_size_and_content(name):
    img = render(build_scene(name, 1), 240, 135, supersample=1)
    assert img.size == (240, 135)
    arr = np.asarray(img, dtype=float)
    assert arr.std() > 8.0


def test_progress_changes_image():
    scene = build_scene("roman-basilica", 1)
    a = np.asarray(render(scene, 200, 120, supersample=1, progress=0.1), dtype=float)
    b = np.asarray(render(scene, 200, 120, supersample=1, progress=1.0), dtype=float)
    assert np.abs(a - b).mean() > 2.0


def test_tod_changes_image():
    scene = build_scene("gothic-cathedral", 1)
    day = np.asarray(render(scene, 200, 120, supersample=1, tod=0.5), dtype=float)
    night = np.asarray(render(scene, 200, 120, supersample=1, tod=0.0), dtype=float)
    assert day.mean() > night.mean() + 20


def test_lighting_labels():
    assert lighting_for(0.5).daylight > 0.9
    assert lighting_for(0.0).night > 0.9
    assert lighting_for(0.5).label == "day"


def test_painter_order_permutation():
    scene = build_scene("gothic-cathedral", 1)
    order = painter_order(scene.elements)
    assert sorted(order) == list(range(len(scene.elements)))


def test_box_faces():
    faces = box(0, 0, 0, 1, 1, 1, (0.5, 0.5, 0.5))
    assert len(faces) == 3
    assert {f.kind for f in faces} == {"top", "wall"}


def test_gable_roof():
    faces = gable_roof(-1, -1, 1, 1, 1.0, 2.0, (0.6, 0.3, 0.2))
    assert len(faces) >= 4
    assert max(p[2] for f in faces for p in f.pts) == pytest.approx(2.0)


def test_pointed_arch_shape():
    pts = pointed_uv(0, 1, 0, 1, 0.6)
    assert max(v for _, v in pts) > 1.3


def test_animation_state_phases():
    p0, t0 = animation_state(0.0, 0.45)
    assert p0 == 0.0 and t0 == 0.45
    p1, t1 = animation_state(0.5, 0.45)
    assert p1 == 1.0 and t1 == 0.45
    _, tn = animation_state(0.84, 0.45)
    assert tn == pytest.approx(0.86)
    p_end, t_end = animation_state(0.9999, 0.45)
    assert p_end == 1.0 and t_end == pytest.approx(0.45, abs=1e-3)


def test_animation_no_build_no_sweep():
    assert animation_state(0.1, 0.4, build=False)[0] == 1.0
    assert animation_state(0.7, 0.4, sweep=False)[1] == 0.4


def test_infer_format():
    assert infer_format("a.png") == "png"
    assert infer_format("a.gif") == "gif"
    assert infer_format("a.mp4") == "mp4"
    assert infer_format("a.bin", "gif") == "gif"
    with pytest.raises(ValueError):
        infer_format("a.bin")


def test_render_still_png(tmp_path):
    out = tmp_path / "s.png"
    rep = render_to_file(out, "ziggurat-temple", width=160, height=90, supersample=1)
    assert out.exists() and rep["frames"] == 1
    with Image.open(out) as img:
        assert img.size == (160, 90)


def test_small_resolution_rejected():
    with pytest.raises(ValueError):
        render_still("roman-basilica", width=8, height=8)


needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg missing")


@needs_ffmpeg
@pytest.mark.parametrize("ext", ["gif", "mp4"])
def test_animation_export(tmp_path, ext):
    out = tmp_path / f"a.{ext}"
    rep = render_to_file(out, "kyoto-machiya", width=128, height=72, duration=0.5, fps=8, supersample=1)
    assert out.stat().st_size > 500
    assert rep["frames"] == 4


def test_cli_list(capsys):
    assert main(["list"]) == 0
    out = capsys.readouterr().out
    for name in EXPECTED:
        assert name in out


def test_cli_render_png(tmp_path):
    out = tmp_path / "r.png"
    assert main(["render", "-p", "modern-skyline", "-o", str(out), "--resolution", "160x90",
                 "--supersample", "1", "--build-progress", "0.6", "--tod", "0.8", "--json"]) == 0
    with Image.open(out) as img:
        assert img.size == (160, 90)


def test_cli_render_progress_out_of_range():
    with pytest.raises(SystemExit):
        main(["render", "--build-progress", "1.5"])


def test_cli_sheet(tmp_path):
    out = tmp_path / "sheet.png"
    assert main(["sheet", "-o", str(out), "--cell-width", "200"]) == 0
    with Image.open(out) as img:
        assert img.width > 600 and img.height > 300


def test_proof_sheet_rejects_tiny(tmp_path):
    with pytest.raises(ValueError):
        build_proof_sheet(tmp_path / "x.png", cell_width=100)


def test_studio_meta():
    m = meta()
    assert [p["name"] for p in m["presets"]] == EXPECTED


def test_studio_preview():
    png, label = render_preview({"preset": ["medieval-keep"], "tod": ["0.2"], "progress": ["0.5"]})
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    assert label


def test_studio_export_png():
    data, filename, ctype = export_bytes({"preset": "roman-basilica", "format": "png", "resolution": "160x90"})
    assert filename == "roman-basilica.png" and ctype == "image/png"
    assert Image.open(io.BytesIO(data)).size == (160, 90)


def test_studio_export_bad_format():
    with pytest.raises(ValueError):
        export_bytes({"format": "exe"})


@pytest.fixture
def server():
    srv = create_studio_server("127.0.0.1", 0)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()


def test_studio_http_index_and_meta(server):
    html = urllib.request.urlopen(server + "/").read().decode()
    assert "ISOBUILD" in html
    m = json.loads(urllib.request.urlopen(server + "/api/meta").read())
    assert len(m["presets"]) == 6


def test_studio_http_frame(server):
    with urllib.request.urlopen(server + "/api/frame?preset=ziggurat-temple&progress=0.7") as r:
        assert r.headers["Content-Type"] == "image/png"
        assert r.headers["X-Light"]


def test_studio_http_bad_preset(server):
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(server + "/api/frame?preset=nope")
    exc.value.close()
    assert exc.value.code == 400


def test_studio_http_export(server):
    req = urllib.request.Request(server + "/api/export", data=json.dumps(
        {"preset": "kyoto-machiya", "format": "png", "resolution": "160x90"}).encode(),
        headers={"Content-Type": "application/json"})
    r = urllib.request.urlopen(req)
    assert r.headers["Content-Type"] == "image/png"
    assert len(r.read()) > 1000


def test_studio_http_404(server):
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(server + "/missing")
    exc.value.close()
    assert exc.value.code == 404
