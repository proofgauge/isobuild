"""Local dark-mode Web UI for isobuild (``isobuild studio``), stdlib http.server only."""

from __future__ import annotations

import io
import json
import math
import tempfile
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from isobuild.export import animation_state, render_to_file
from isobuild.presets import PRESET_INFO, PRESET_NAMES, build_scene
from isobuild.render import lighting_for, render

PREVIEW_W, PREVIEW_H = 960, 540

_STUDIO_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>isobuild studio — Isometric Architecture Dioramas</title>
<style>
  :root { --bg:#0b0b0e; --panel:#131318; --card:#1a1a21; --border:#2c2b35; --text:#efeae1;
          --muted:#9c968b; --accent:#d6a868; --accent2:#f0d3a4; }
  * { box-sizing:border-box; }
  body { margin:0; font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
         background:var(--bg); color:var(--text); }
  header { display:flex; justify-content:space-between; align-items:center; padding:16px 26px;
           background:var(--panel); border-bottom:1px solid var(--border); }
  .brand { display:flex; align-items:baseline; gap:12px; }
  h1 { margin:0; font-size:19px; letter-spacing:.22em; font-weight:600; }
  .brand small { color:var(--muted); font-size:12px; letter-spacing:.04em; }
  .badge { font-size:12px; color:var(--accent2); background:#241d12; padding:5px 12px; border-radius:999px;
           border:1px solid #5a4526; letter-spacing:.04em; }
  main { display:grid; grid-template-columns: 320px 1fr; gap:20px; padding:20px 26px; max-width:1520px; margin:0 auto; }
  .panel { background:var(--panel); border:1px solid var(--border); border-radius:14px; padding:16px; }
  h2 { margin:0 0 10px; font-size:11px; letter-spacing:.16em; color:var(--muted); text-transform:uppercase; font-weight:600; }
  .plist { display:flex; flex-direction:column; gap:6px; margin-bottom:18px; }
  .pbtn { text-align:left; padding:9px 12px; border-radius:9px; border:1px solid var(--border); background:var(--card);
          color:var(--text); cursor:pointer; font-size:13px; display:flex; gap:10px; align-items:center; }
  .pbtn .n { color:var(--accent); font-variant-numeric: tabular-nums; font-size:11px; width:18px; }
  .pbtn:hover { border-color:#4a4656; }
  .pbtn.active { border-color:var(--accent); background:#241d12; box-shadow: inset 0 0 0 1px #5a4526; }
  .control { margin-bottom:13px; }
  .control label { display:flex; justify-content:space-between; font-size:12px; color:var(--muted); margin-bottom:5px; }
  .control label strong { color:var(--text); font-weight:600; font-variant-numeric: tabular-nums; }
  select, input[type=number] { width:100%; padding:8px 10px; border-radius:8px; border:1px solid var(--border);
           background:var(--card); color:var(--text); font-size:13px; }
  .row2 { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
  input[type=range] { width:100%; accent-color:var(--accent); }
  .stage { position:relative; background:#060608; border:1px solid var(--border); border-radius:14px; overflow:hidden; }
  .stage img { display:block; width:100%; aspect-ratio:16/9; object-fit:contain; background:#060608; }
  .hud { position:absolute; left:14px; top:12px; display:flex; gap:8px; }
  .chip { font-size:11px; padding:4px 9px; border-radius:6px; background:rgba(8,8,10,.72); border:1px solid rgba(214,168,104,.4);
          color:var(--accent2); letter-spacing:.06em; }
  .busy { position:absolute; right:14px; top:12px; font-size:11px; color:var(--muted); opacity:0; transition:opacity .2s; }
  .busy.on { opacity:1; }
  .transport { display:flex; align-items:center; gap:12px; margin-top:14px; padding:12px 16px; }
  .btn { padding:9px 16px; border-radius:9px; border:1px solid var(--border); background:var(--card); color:var(--text);
         cursor:pointer; font-size:13px; }
  .btn:hover { border-color:#4a4656; }
  .btn.primary { background:linear-gradient(180deg,#9a7136,#74531f); border-color:#b98a48; color:#fff; font-weight:600; }
  .btn:disabled { opacity:.5; cursor:progress; }
  .transport input[type=range] { flex:1; }
  .time { font-variant-numeric: tabular-nums; color:var(--muted); font-size:12px; width:80px; }
  .export { margin-top:14px; display:grid; grid-template-columns: 1fr 1fr 1fr 1fr auto; gap:12px; align-items:end; }
  .desc { margin:14px 4px 0; color:var(--muted); font-size:13px; }
  .status { margin-top:8px; font-size:12px; color:var(--accent2); min-height:16px; }
  @media (max-width: 980px) { main { grid-template-columns: 1fr; } .export { grid-template-columns: 1fr 1fr; } }

:root { color-scheme: dark; }
input:focus-visible, select:focus-visible, textarea:focus-visible,
button:focus-visible, a:focus-visible {
  outline: 3px solid #88dbff;
  outline-offset: 2px;
}
@media (forced-colors: active) {
  :focus-visible { outline-color: Highlight; }
}
</style>
</head>
<body>
<header>
  <div class="brand"><h1>ISOBUILD</h1><small>studio · isometric architecture, monuments &amp; city-block dioramas</small></div>
  <div class="badge">CPU · NumPy · v1.0.0</div>
</header>
<main>
  <aside class="panel">
    <h2>Presets</h2>
    <div class="plist" id="presets"></div>
    <h2>Light &amp; construction</h2>
    <div class="control"><label for="tod">Time of day <strong id="v_tod">hero</strong></label><input type="range" id="tod" min="0" max="1" step="0.01" value="0.45"></div>
    <div class="control"><label for="build">Build progress <strong id="v_build">100%</strong></label><input type="range" id="build" min="0" max="1" step="0.01" value="1"></div>
    <div class="row2">
      <div class="control"><label for="seed">Seed</label><input type="number" id="seed" value="1" min="0" max="9007199254740991" step="1" required></div>
      <div class="control"><span aria-hidden="true">&nbsp;</span><button class="btn" id="reset" disabled style="width:100%">Hero light</button></div>
    </div>
    <label style="font-size:12px;color:var(--muted)"><input type="checkbox" id="anim_build" checked> animate construction on export</label><br>
    <label style="font-size:12px;color:var(--muted)"><input type="checkbox" id="anim_sweep" checked> animate day-to-night sweep on export</label><br>
    <label style="font-size:12px;color:var(--muted)"><input type="checkbox" id="anim_loop"> reverse construction at the end</label>
  </aside>
  <section>
    <div class="stage">
      <img id="view" alt="isometric diorama preview" />
      <div class="hud"><span class="chip" id="chip_preset">roman-basilica</span><span class="chip" id="chip_light">day</span></div>
      <div class="busy" id="busy">rendering…</div>
    </div>
    <div class="panel transport">
      <button class="btn" id="play">▶ Build &amp; light</button>
      <input type="range" id="time" aria-label="Loop position" min="0" max="1" step="0.005" value="1">
      <span class="time" id="tlabel">loop 100%</span>
    </div>
    <div class="panel export">
      <div class="control"><label for="fmt">Format</label><select id="fmt"><option value="png">PNG still</option><option value="mp4">MP4 (H.264)</option><option value="gif">GIF loop</option></select></div>
      <div class="control"><label for="res">Resolution</label><select id="res"><option>640x360</option><option selected>1280x720</option><option>1920x1080</option><option>1080x1080</option><option>1080x1920</option></select></div>
      <div class="control"><label for="dur">Duration (s)</label><input type="number" id="dur" value="8" min="1" max="30" step="1" required></div>
      <div class="control"><label for="fps">FPS</label><input type="number" id="fps" value="24" min="4" max="60" step="1" required></div>
      <button class="btn primary" id="export" disabled>Export</button>
    </div>
    <div class="desc" id="desc"></div>
    <div class="status" id="status" role="status" aria-live="polite"></div>
    <button class="btn" id="retry" hidden>Retry preview</button>
  </section>
</main>
<script>
let meta = null, preset = "roman-basilica", heroMode = true, seq = 0, phase = null, playing = false;
let previewReady = false, exporting = false;
const $ = (id) => document.getElementById(id);
function updateExport() {
  $("export").disabled = exporting || !previewReady;
}
function seedValue() {
  const seed = $("seed").valueAsNumber;
  if (!$("seed").checkValidity() || !Number.isSafeInteger(seed)) {
    throw new Error("Use a whole seed from 0 to 9007199254740991.");
  }
  return seed;
}
function params() {
  const q = new URLSearchParams({preset, seed: seedValue(), progress: $("build").value});
  if (!heroMode) q.set("tod", $("tod").value);
  q.set("resolution", $("res").value);
  if (phase !== null) {
    q.set("u", phase);
    for (const key of ["build", "sweep", "loop"]) q.set(key, +$("anim_" + key).checked);
  }
  return q;
}
let pending = null;
function refresh() {
  clearTimeout(pending);
  $("retry").hidden = true;
  previewReady = false;
  updateExport();
  const my = ++seq;
  pending = setTimeout(() => doRefresh(my), 60);
}
async function doRefresh(my) {
  $("busy").classList.add("on");
  try {
    const r = await fetch("/api/frame?" + params().toString());
    if (!r.ok) throw new Error(await r.text());
    const blob = await r.blob();
    if (my !== seq) return;
    const old = $("view").src;
    $("view").src = URL.createObjectURL(blob);
    if (old?.startsWith("blob:")) URL.revokeObjectURL(old);
    await $("view").decode();
    if (my !== seq) return;
    $("chip_light").textContent = r.headers.get("X-Light");
    previewReady = true;
    if ($("status").dataset.previewError) {
      $("status").textContent = "";
      delete $("status").dataset.previewError;
    }
    if (playing && phase < 1) {
      // Leave the slider on the displayed frame until the next step starts.
      pending = setTimeout(() => {
        if (!playing || my !== seq) return;
        $("time").value = Math.min(1, phase + 0.02);
        step();
      }, 100);
    } else stop();
  } catch (err) {
    if (my === seq) {
      stop();
      const old = $("view").src;
      $("view").removeAttribute("src");
      if (old?.startsWith("blob:")) URL.revokeObjectURL(old);
      $("chip_light").textContent = "Unavailable";
      $("status").dataset.previewError = "1";
      $("status").textContent = "Preview failed. " + err.message;
      $("retry").hidden = false;
    }
  } finally {
    if (my === seq) { $("busy").classList.remove("on"); updateExport(); }
  }
}
function stop() {
  clearTimeout(pending);
  playing = false;
  $("play").textContent = "▶ Build & light";
}
function still() {
  stop();
  phase = null;
  $("time").value = 1;
  $("tlabel").textContent = "still";
  refresh();
}
function heroLight() {
  const info = meta.presets.find(x => x.name === preset);
  heroMode = true; $("v_tod").textContent = "hero"; $("tod").value = info.hero_tod.toFixed(2);
  still();
}
function setPreset(p) {
  preset = p;
  document.querySelectorAll(".pbtn").forEach(b => b.classList.toggle("active", b.dataset.p === p));
  $("chip_preset").textContent = p;
  const info = meta.presets.find(x => x.name === p);
  $("desc").textContent = info.title + " — " + info.subtitle;
  $("build").value = 1; $("v_build").textContent = "100%";
  heroLight();
}
fetch("/api/meta").then(r => r.json()).then(m => {
  meta = m;
  m.presets.forEach((p, i) => {
    const b = document.createElement("button");
    b.className = "pbtn"; b.dataset.p = p.name;
    b.innerHTML = '<span class="n">' + String(i + 1).padStart(2, "0") + '</span><span>' + p.title + '</span>';
    b.onclick = () => setPreset(p.name);
    $("presets").appendChild(b);
  });
  setPreset(preset);
  $("reset").disabled = false;
}).catch(err => {
  $("status").textContent = "Could not load presets. Reload Studio to try again. " + err.message;
});
$("tod").oninput = () => { heroMode = false; $("v_tod").textContent = todLabel(+$("tod").value); still(); };
$("build").oninput = () => { $("v_build").textContent = Math.round($("build").value * 100) + "%"; still(); };
$("seed").oninput = refresh;
for (const key of ["res", "anim_loop", "anim_build", "anim_sweep"]) $(key).onchange = refresh;
$("reset").onclick = heroLight;
$("retry").onclick = refresh;
function todLabel(t) {
  // Slider ticks are whole seconds. Avoid losing a minute to fractional-hour roundoff.
  const minutes = Math.floor(Math.round(t * 86400) / 60);
  return String(Math.floor(minutes / 60)).padStart(2, "0") + ":" + String(minutes % 60).padStart(2, "0");
}
function step() {
  phase = +$("time").value;
  $("tlabel").textContent = "loop " + Math.round(phase * 1000) / 10 + "%";
  refresh();
}
$("time").oninput = () => { stop(); step(); };
$("play").onclick = () => {
  if (playing) { stop(); refresh(); return; }
  playing = true;
  $("play").textContent = "❚❚ Pause";
  if (phase === null || phase >= 1) $("time").value = 0;
  step();
};
$("export").onclick = async () => {
  if (!previewReady || exporting) return;
  if ($("fmt").value !== "png" && (!$("dur").reportValidity() || !$("fps").reportValidity())) return;
  stop();
  exporting = true; updateExport();
  $("status").textContent = "Rendering export… this can take a minute for animations.";
  try {
    const body = {preset, seed: seedValue(), format: $("fmt").value, resolution: $("res").value,
      duration: +$("dur").value, fps: +$("fps").value, progress: +$("build").value,
      build: $("anim_build").checked, sweep: $("anim_sweep").checked, loop: $("anim_loop").checked};
    if (phase !== null && body.format === "png") body.u = phase;
    if (!heroMode) body.tod = +$("tod").value;
    const r = await fetch("/api/export", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
    if (!r.ok) throw new Error(await r.text());
    const blob = await r.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = body.preset + "." + body.format; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
    $("status").textContent = "Exported " + a.download;
  } catch (e) { $("status").textContent = "Export failed: " + e.message; }
  exporting = false; updateExport();
};
</script>
</body>
</html>
"""


def meta() -> dict:
    presets = []
    for name in PRESET_NAMES:
        scene = build_scene(name, 0)
        presets.append({"name": name, "title": PRESET_INFO[name]["title"],
                        "subtitle": PRESET_INFO[name]["subtitle"], "hero_tod": scene.hero_tod})
    return {"presets": presets, "version": "1.0.0"}


def _q(query: dict, key: str, default=None):
    vals = query.get(key)
    return vals[0] if vals else default


def _seed(value: object) -> int:
    """The query and JSON paths must never select different scenes by rounding."""
    message = "seed must be a nonnegative integer"
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(message)
    try:
        seed = int(value)
    except (ValueError, OverflowError) as exc:
        raise ValueError(message) from exc
    if seed < 0 or (isinstance(value, float) and value != seed):
        raise ValueError(message)
    return seed


def _animation_options(settings: dict) -> dict[str, bool]:
    """Accept the same switches in query strings and JSON, including explicit zeros."""
    options = {}
    for key, default in (("build", True), ("sweep", True), ("loop", False)):
        value = settings.get(key, default)
        if isinstance(value, str):
            value = value.strip().lower()
        if value in (True, "true", "1"):
            options[key] = True
        elif value in (False, "false", "0"):
            options[key] = False
        else:
            raise ValueError(f"{key} must be true, false, 1 or 0")
    return options


def _sample(scene, settings: dict) -> tuple[float, float]:
    tod = settings.get("tod")
    tod = scene.hero_tod if tod in (None, "") else float(tod)
    progress = float(settings.get("progress", 1.0))
    if "u" not in settings:
        return progress, tod
    u = float(settings["u"])
    if not 0 <= u <= 1:
        raise ValueError("timeline position must be in [0, 1]")
    # The scrubber includes the endpoint while animation_state wraps at 1.
    return animation_state(min(u, math.nextafter(1.0, 0.0)), tod, build_progress=progress,
                           **_animation_options(settings))


def render_preview(query: dict) -> tuple[bytes, str]:
    scene = build_scene(_q(query, "preset", "roman-basilica"), _seed(_q(query, "seed", 1)))
    progress, tod = _sample(scene, {key: _q(query, key) for key in query})
    w, h = map(int, _q(query, "resolution", "1280x720").lower().split("x"))
    if not (16 <= w <= 7680 and 16 <= h <= 4320):
        raise ValueError("invalid preview resolution")
    ratio = min(PREVIEW_W / w, PREVIEW_H / h)
    img = render(scene, max(1, round(w * ratio)), max(1, round(h * ratio)),
                 tod=tod, progress=progress, supersample=2)
    label = lighting_for(tod).label
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue(), label


def export_bytes(body: dict) -> tuple[bytes, str, str]:
    preset = str(body.get("preset", "roman-basilica"))
    fmt = str(body.get("format", "png"))
    if fmt not in ("png", "gif", "mp4"):
        raise ValueError("format must be png, gif or mp4")
    w, h = (int(v) for v in str(body.get("resolution", "1280x720")).lower().split("x"))
    seed = _seed(body.get("seed", 1))
    tod = body.get("tod")
    progress = float(body.get("progress", 1.0))
    if fmt == "png" and "u" in body:
        progress, tod = _sample(build_scene(preset, seed), body)
    with tempfile.TemporaryDirectory(prefix="isobuild-studio-") as tmp:
        out = Path(tmp) / f"export.{fmt}"
        render_to_file(out, preset, fmt=fmt, width=w, height=h, duration=float(body.get("duration", 8)),
                       fps=float(body.get("fps", 24)), seed=seed,
                       tod=None if tod in (None, "") else float(tod), progress=progress,
                       **_animation_options(body))
        data = out.read_bytes()
    ctype = {"png": "image/png", "gif": "image/gif", "mp4": "video/mp4"}[fmt]
    return data, f"{preset}.{fmt}", ctype


def create_studio_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args) -> None:  # quiet
            pass

        def _send(self, data: bytes, ctype: str, status: HTTPStatus = HTTPStatus.OK,
                  filename: str | None = None, extra: dict | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            url = urlparse(self.path)
            try:
                if url.path in ("/", "/index.html"):
                    self._send(_STUDIO_HTML.encode("utf-8"), "text/html; charset=utf-8")
                elif url.path == "/api/meta":
                    self._send(json.dumps(meta()).encode(), "application/json")
                elif url.path == "/api/frame":
                    with lock:
                        png, label = render_preview(parse_qs(url.query))
                    self._send(png, "image/png", extra={"X-Light": label})
                else:
                    self._send(b"not found", "text/plain", HTTPStatus.NOT_FOUND)
            except (ValueError, KeyError) as exc:
                self._send(f"bad request: {exc}".encode(), "text/plain", HTTPStatus.BAD_REQUEST)

        def do_POST(self) -> None:
            url = urlparse(self.path)
            if url.path != "/api/export":
                self._send(b"not found", "text/plain", HTTPStatus.NOT_FOUND)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length) or b"{}")
                with lock:
                    data, filename, ctype = export_bytes(body)
                self._send(data, ctype, filename=filename)
            except (ValueError, KeyError, RuntimeError) as exc:
                self._send(f"bad request: {exc}".encode(), "text/plain", HTTPStatus.BAD_REQUEST)

    return ThreadingHTTPServer((host, port), Handler)


def serve(host: str = "127.0.0.1", port: int = 8765, open_browser: bool = False) -> None:
    server = create_studio_server(host, port)
    url = f"http://{host}:{server.server_address[1]}/"
    print(f"isobuild studio: {url}  (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
