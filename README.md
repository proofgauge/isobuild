# isobuild

**Procedural isometric architecture, historical monuments and city-block dioramas.**
Pure CPU Python (NumPy + Pillow + ffmpeg), no GPU, no external assets.

![demo](docs/demo.gif)

`isobuild` draws miniature architectural dioramas in a fixed 30° axonometric projection.
Every building is assembled from polyhedra (boxes, prisms, cylinders, pyramids, gabled
and curved roofs) and painted back-to-front with the painter's algorithm, with
supersampled anti-aliasing, directional sunlight that moves through the day, ambient
occlusion in corners, warm emissive windows at night and soft ground shadows. A
construction timeline raises each diorama layer by layer: foundation, walls, roof, details.

![proof sheet](docs/proof-sheet.png)

## Presets

| Preset | Diorama |
| --- | --- |
| `roman-basilica` | Marble colonnade, terracotta gabled roof, courtyard steps and cypress accents |
| `kyoto-machiya` | Timber lattice townhouse, curved dark kawara tile roof, warm glowing shoji and lantern |
| `medieval-keep` | Crenellated stone castle tower, timber gatehouse, moat and pennant |
| `gothic-cathedral` | Twin spires, flying buttresses, rose window and vaulted nave |
| `modern-skyline` | Glass-and-steel urban block with lit office windows, rooftop helipad and street trees |
| `ziggurat-temple` | Stepped Mesopotamian mudbrick pyramid with grand axial staircases and desert plinth |

## Install

```bash
pip install git+https://github.com/proofgauge/isobuild
# GIF/MP4 export also needs ffmpeg on PATH
```

## Quickstart

```bash
isobuild render -p roman-basilica -o basilica.png
isobuild render -p gothic-cathedral -o cathedral.mp4 --duration 8 --fps 24
isobuild render -p kyoto-machiya -o machiya.gif --resolution 640x360 --build-progress 0.6
isobuild sheet -o proof-sheet.png
isobuild studio --open
```

## CLI reference

```
isobuild render   render a still (PNG) or animation (GIF/MP4)
  -p, --preset NAME        one of the six presets (default roman-basilica)
  -o, --output PATH        .png, .gif or .mp4
  -f, --format FMT         override the format inferred from the extension
  --seed N                 scene seed
  --tod T                  time of day 0..1 (0 = midnight, 0.5 = noon; default: preset hero light)
  --build-progress P       still progress or animation target, 0..1
  --no-build               hold the requested progress throughout the clip
  --loop                   reverse construction over the final 12%
  --no-sweep               animations: keep the lighting fixed
  --duration S --fps F     animation length and frame rate
  --resolution WxH         e.g. 1920x1080
  --supersample N          anti-aliasing factor (default 3 for PNG, 2 otherwise)
  --progress --json        frame progress on stderr / JSON report

isobuild sheet    3x2 proof sheet of all presets (--cell-width, --seed, --tod)
isobuild demo     animated montage GIF of all presets (--width, --fps)
isobuild studio   local dark-mode Web UI (--host, --port, --open)
isobuild list     list presets
```

Construction reaches the target at 42%. Lighting sweeps from 52% to 80%,
holds at night and returns to the original light from 88%. By default the
finished structure stays visible until playback restarts. Use `--loop` for
reverse construction during the lighting return. GIF playback repeats in
either case. Short clips sample fewer stages.

At default zoom the camera fits projected vertices of the finished model and
its base within a 5% margin on every side. This keeps framing fixed as the
building grows. Soft shadows use approximate ground-plane silhouettes.
Fading polygons blend over the underlying layers. The gallery above was
rendered with earlier settings.

### Reproduce the framing and export checks

```sh
python -m pip install -e '.[dev]'
python -m pytest -q tests/test_projection.py
isobuild render -p modern-skyline -o skyline.png --resolution 320x180
isobuild render -p modern-skyline -o stages.mp4 --resolution 321x181 --duration 1 --fps 12 --build-progress 0.6 --loop --json
```

The skyline's top vertex at 320×180 previously projected to y = −14.14 px.
It now projects to y = 9 px. At 321×181 the MP4 encoder pads the right and
bottom edges to 322×182 for 4:2:0 playback. The JSON report includes requested
and encoded dimensions and timing. Timing follows the rounded frame count
and GIF delays use centiseconds. Players can impose their own minimum delay.

Animation export stages PNG frames on disk beside the destination, so leave
space for a full sequence. GIF uses two passes for its shared palette.
The output is replaced after successful encoding. GIF and MP4 checks require
FFmpeg with the corresponding encoders. Studio uses the selected aspect ratio
at preview resolution. Scrubbing affects still exports and leaves the animation
target and initial lighting intact.

### Large renders and reliable files

GIF palette generation counts every source frame. In a two-frame red/blue
check, the earlier difference palette on FFmpeg 7 produced red twice. Both
colors now survive the round trip. The encoder also handles folders containing
`%` without interpreting the folder name as part of the frame pattern.
Sheets and rendered files replace the destination only after success.
Use a regular output file. Symbolic links are rejected.

```sh
python -m pytest -q tests/test_raster_budget.py
isobuild demo --width 320 --fps 8 -o '100% ready/demo.gif'
```

The montage streams frames into the encoder and retains the next scene's
opening image for transitions. Even short montages show the initial
foundation. Use a GIF filename, 1–100 fps and a width of 32–7680 pixels.
Identical consecutive animation states reuse one render while yielding
independent images and reporting progress for every frame.

The vignette uses narrow bands. On a 1920×1080 background, measured peak
Python and NumPy allocations fell from 126.6 to 4.14 MiB with identical
RGB pixels. This excludes Pillow's native canvas, masks, geometry and the
encoder. Supersampling multiplies pixel count by the square of its factor.
A single internal raster is limited to 7680 × 4320 × 9 pixels. Lower
`--supersample` first on machines with limited RAM.

## Python API

```python
from isobuild import build_scene
from isobuild.render import render
from isobuild.export import render_to_file

scene = build_scene("medieval-keep", seed=4)
render(scene, 1280, 720, tod=0.7, progress=1.0).save("keep.png")
render(scene, 1280, 720, progress=0.45).save("keep-half-built.png")

render_to_file("ziggurat.mp4", "ziggurat-temple", duration=8, fps=24)
```

## isobuild studio

`isobuild studio` starts a local Web UI on the standard-library `http.server`
(default `http://127.0.0.1:8765/`). Pick a preset, drag the time-of-day and
build-progress sliders for a live preview, play the build-and-light loop, and export
PNG, GIF or MP4.

**Hero light** restores the preset lighting while keeping your construction
target. **Build & light** previews the timeline in 2% increments at a speed
that depends on rendering time. Pause or scrub to pick a position for a PNG.
Studio renders the PNG at the selected resolution with 3× supersampling.
The smaller 2× preview can differ slightly at edges.

GIF and MP4 always render the full timeline. The browser accepts whole seconds
from 1 to 30 and whole frame rates from 4 to 60 fps. Clear both animation
checkboxes to hold progress and lighting throughout the clip. The Studio API
accepts booleans, `0`/`1` and the strings `"false"`, `"true"`, `"0"` and `"1"`
for `build`, `sweep` and `loop`.

Enter a whole seed from 0 to 9007199254740991 in the browser. Export becomes
available once the current preview loads. If a preview fails, correct the input
or choose **Retry preview** to repeat the request with the same settings.

### Check Studio exports

With the development dependencies installed, run the following from the
repository root. With FFmpeg available it checks a one-second, 4 fps,
96×54 GIF of `ziggurat-temple` at 70% construction for unchanged pixels across
frames when `build` and `sweep` are both `"0"`. With Node.js available it also
exercises pause, retry and late preview responses using a simulated clock.

```sh
python -m pytest -q tests/test_studio_settings.py
```

### Check keyboard access and preview sizing

The check verifies form labels and confirms that the preview and controls fit at eight window widths, including 320 px.

Start Studio on the loopback interface. With Node.js, Playwright and its Chromium
browser installed for testing, run this command in another terminal from the
repository root, substituting the local URL printed by Studio.

```sh
node tests/check-studio.cjs http://127.0.0.1:8000/
```

Set `STUDIO_BROWSER` to `firefox` or `webkit` to run the same test with the
corresponding installed Playwright browser.

## License

MIT © proofgauge
