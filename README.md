# isobuild

**Procedural isometric architecture, historical monuments and city-block dioramas.**
Pure CPU Python (NumPy + Pillow + ffmpeg), no GPU, no external assets.

![demo](docs/demo.gif)

`isobuild` draws miniature architectural dioramas in crisp 2:1 isometric projection.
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
  --build-progress P       construction progress 0..1 for stills
  --no-build               animations: skip the construction phase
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

Animations are seamless loops: construction from 0 to 42 %, a hold, a day-to-night
light sweep, a hold at night, then a return to the hero light.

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

## License

MIT © proofgauge
