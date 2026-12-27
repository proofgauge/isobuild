"""Preview, pause and export should describe the same scene and settings."""

import io
import shutil
import subprocess
from types import SimpleNamespace

import pytest
from PIL import Image, ImageChops, ImageStat

from isobuild import studio


@pytest.mark.parametrize("value", [1.8, -1, True, None, float("inf")])
def test_invalid_seed_cannot_select_another_scene(value):
    with pytest.raises(ValueError, match="seed"):
        studio.render_preview({"seed": [str(value)]})
    with pytest.raises(ValueError, match="seed"):
        studio.export_bytes({"seed": value, "resolution": "96x54"})


@pytest.mark.parametrize("off,on", [(False, True), (0, 1), ("0", "1"), ("false", "true")])
def test_preview_and_animation_use_the_same_switches(monkeypatch, off, on):
    opts = dict(build=off, sweep=off, loop=on, progress=0.37, tod=0.3, u=0.94)
    scene = SimpleNamespace(hero_tod=0.7)
    assert studio._sample(scene, opts) == (0.37, 0.3)
    settings = {}

    def capture(out, preset, **kwargs):
        settings.update(kwargs)
        out.write_bytes(b"test")

    monkeypatch.setattr(studio, "render_to_file", capture)
    studio.export_bytes({**opts, "format": "mp4"})
    assert settings["build"] is False and settings["sweep"] is False
    assert settings["loop"] is True
    assert settings["progress"] == 0.37 and settings["tod"] == 0.3


@pytest.mark.parametrize("key", ["build", "sweep", "loop"])
def test_unknown_switch_never_starts_an_animation(monkeypatch, key):
    def unexpected(*args, **kwargs):
        pytest.fail("encoding started")

    monkeypatch.setattr(studio, "render_to_file", unexpected)
    with pytest.raises(ValueError, match=key):
        studio.export_bytes({"format": "gif", key: "unknown"})


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_held_construction_and_light_stay_fixed_in_saved_gif(monkeypatch):
    monkeypatch.setattr(studio, "PREVIEW_W", 96)
    monkeypatch.setattr(studio, "PREVIEW_H", 54)
    opts = dict(preset="ziggurat-temple", resolution="96x54", seed=1,
                build="0", sweep="0", loop="0", progress=0.7)
    query = {key: [str(value)] for key, value in {**opts, "u": 0.25}.items()}
    png, _ = studio.render_preview(query)
    data, filename, mime = studio.export_bytes({**opts, "format": "gif", "duration": 1, "fps": 4})
    assert (filename, mime) == ("ziggurat-temple.gif", "image/gif")
    with Image.open(io.BytesIO(png)) as preview, Image.open(io.BytesIO(data)) as gif:
        assert gif.size == preview.size == (96, 54)
        first = gif.convert("RGB")
        # The palette may quantize colors, but every frame uses the same lighting.
        delta = ImageChops.difference(first, preview.convert("RGB"))
        assert max(ImageStat.Stat(delta).mean) < 8
        total_ms = 0
        for i in range(gif.n_frames):
            gif.seek(i)
            total_ms += gif.info["duration"]
            assert gif.convert("RGB").tobytes() == first.tobytes()
        assert total_ms == 1000


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js for the embedded controls")
def test_studio_controls_pause_and_recover_without_saving_a_stale_frame():
    # A local fake clock and DOM exercise the embedded handlers without a browser or server.
    script = studio._STUDIO_HTML.split("<script>")[1].split("</script>")[0]
    controls = r"""
const assert = require("node:assert/strict");
const timers = new Map(), nodes = {}, posts = [];
let serial = 0, release, failNext = false;
function element(id) {
  return {id, dataset:{}, classList:{toggle(){}, add(){}, remove(){}}, src:"",
    value:({seed:"1", build:"1", dur:"8", fps:"24", fmt:"png", res:"96x54"})[id] || "",
    get valueAsNumber() { return +this.value; },
    checkValidity() { return Number.isInteger(this.valueAsNumber); },
    reportValidity() { return this.checkValidity() && (id !== "fps" || +this.value <= 60); },
    async decode(){}, click(){}, appendChild(){}, removeAttribute(k) { delete this[k]; }};
}
const get = id => nodes[id] ??= element(id);
const context = {
  document:{getElementById:get, createElement:element, querySelectorAll:()=>[]},
  URLSearchParams, URL:{createObjectURL:()=>"blob:" + ++serial, revokeObjectURL(){}},
  setTimeout(fn, ms) { timers.set(fn, ms); return fn; },
  clearTimeout(fn) { timers.delete(fn); },
  async fetch(path, options) {
    if (path === "/api/meta") return {json:async()=>({presets:[{name:"roman-basilica",hero_tod:0.44}]})};
    if (new URLSearchParams(path.split("?")[1]).get("seed") === "7") {
      await new Promise(resolve => { release = resolve; });
      throw new Error("superseded frame");
    }
    if (failNext) { failNext = false; return {ok:false, text:async()=>"offline"}; }
    if (options) posts.push(JSON.parse(options.body));
    return {ok:true, blob:async()=>({}), headers:{get:()=>"day"}};
  }
};
async function tick(delay) {
  const calls = [...timers.keys()].filter(f => timers.get(f) === delay);
  assert.equal(calls.length, 1);
  timers.delete(calls[0]);
  await calls[0]();
}
function edit(id, value) { get(id).value = value; get(id).oninput(); }
(async()=>{
  require("node:vm").runInNewContext(require("node:fs").readFileSync(0,"utf8"), context);
  await new Promise(setImmediate);
  await tick(60);
  edit("build", "0.37"); edit("tod", "0.30");
  assert.equal(get("v_tod").textContent, "07:12");
  get("reset").onclick(); await tick(60);
  assert.equal(+get("build").value, 0.37);
  assert.equal(+get("tod").value, 0.44);
  get("play").onclick(); await tick(60); await tick(100); await tick(60);
  get("play").onclick(); await tick(60);
  await get("export").onclick();
  assert.equal(posts[0].u, 0.02);
  assert.equal(+get("time").value, posts[0].u);
  edit("time", "0.995");
  assert.equal(get("tlabel").textContent, "loop 99.5%");
  edit("seed","1.8");
  assert.equal(get("export").disabled, true);
  await tick(60);
  assert.ok(!get("view").src);
  await get("export").onclick();
  assert.equal(posts.length, 1);
  edit("seed","7"); const stale = tick(60);
  failNext = true;
  edit("seed","2"); await tick(60);
  assert.equal(get("retry").hidden, false);
  assert.equal(get("export").disabled, true);
  get("retry").onclick(); await tick(60);
  const frame = get("view").src;
  release(); await stale;
  assert.ok(frame && frame === get("view").src);
  assert.equal(get("retry").hidden, true);
  assert.equal(get("export").disabled, false);
  await get("export").onclick();
  assert.equal(posts[1].seed, 2);
  assert.equal(posts[1].u, 0.995);
  get("fmt").value = "gif"; get("fps").value = "240";
  await get("export").onclick();
  assert.equal(posts.length, 2);
})().catch(e => { console.error(e); process.exitCode = 1; });
"""
    subprocess.run(["node", "-e", controls], input=script, text=True, check=True, timeout=30)
