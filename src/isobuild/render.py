"""Painter's-algorithm isometric renderer: supersampling, directional light, AO and soft shadows."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from isobuild.geometry import FOUNDATION, LAYER_WINDOWS, PLINTH, Element, Face, Scene, box, hexc

COS30 = math.cos(math.radians(30.0))

@dataclass(frozen=True)
class Lighting:
    sun_dir: tuple[float, float, float]
    sun_color: tuple[float, float, float]
    sun_strength: float
    sky_color: tuple[float, float, float]
    ambient: float
    night: float
    daylight: float
    bg_top: tuple[int, int, int]
    bg_bottom: tuple[int, int, int]
    shadow_alpha: float
    label: str


def _mix(a, b, t):
    t = min(1.0, max(0.0, t))
    return tuple(x + (y - x) * t for x, y in zip(a, b, strict=True))


def _smooth(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def lighting_for(tod: float) -> Lighting:
    """Map time-of-day tod in [0, 1] (0 = midnight, 0.5 = noon) to a lighting state."""
    tod = float(tod) % 1.0
    elev_raw = -math.cos(2 * math.pi * tod)  # -1 midnight, 0 at 06/18h, +1 noon
    elev = max(elev_raw, 0.0) * 0.62  # cap noon sun near 38 degrees for readable facades
    daylight = _smooth((elev_raw + 0.16) / 0.42)
    night = 1.0 - daylight
    low = 1.0 - _smooth(elev / 0.42)

    # Sun azimuth sweeps over the day but stays on the camera side, so the +x facade is sunlit
    # in the morning and the +y facade takes over toward evening; the other stays in shade.
    phase = min(1.0, max(0.0, (tod - 0.25) / 0.5))
    az = math.radians(-12) + math.radians(114) * phase
    horiz = math.sqrt(max(0.0, 1.0 - elev * elev))
    sx, sy = math.cos(az) * horiz, math.sin(az) * horiz
    sz = max(elev, 0.10)
    n = math.sqrt(sx * sx + sy * sy + sz * sz)
    sun_dir = (sx / n, sy / n, sz / n)

    sun_color = _mix((1.0, 0.965, 0.90), (1.0, 0.72, 0.46), low)
    sun_strength = 1.02 * daylight * (0.78 + 0.22 * elev)
    if daylight < 0.6:
        moon = (0.6 - daylight) / 0.6
        sun_color = _mix(sun_color, (0.60, 0.70, 1.0), moon)
        sun_strength += 0.22 * moon * night
    sky_color = _mix((0.42, 0.47, 0.66), (0.86, 0.89, 0.97), daylight)
    ambient = 0.40 + 0.24 * daylight

    day_top, day_bot = (206, 222, 236), (236, 233, 224)
    gold_top, gold_bot = (240, 200, 162), (250, 228, 198)
    dusk_top, dusk_bot = (88, 80, 120), (212, 148, 126)
    night_top, night_bot = (12, 16, 32), (34, 40, 64)
    warm_top, warm_bot = _mix(day_top, gold_top, low), _mix(day_bot, gold_bot, low)
    if daylight >= 0.999:
        bg_top, bg_bot = warm_top, warm_bot
    elif daylight <= 0.001:
        bg_top, bg_bot = night_top, night_bot
    elif daylight > 0.5:
        k = (daylight - 0.5) * 2
        bg_top, bg_bot = _mix(dusk_top, warm_top, k), _mix(dusk_bot, warm_bot, k)
    else:
        k = daylight * 2
        bg_top, bg_bot = _mix(night_top, dusk_top, k), _mix(night_bot, dusk_bot, k)
    bg_top = tuple(int(round(c)) for c in bg_top)
    bg_bot = tuple(int(round(c)) for c in bg_bot)

    if night > 0.6:
        label = "night"
    elif daylight < 0.95:
        label = "dawn" if tod < 0.5 else "dusk"
    elif low > 0.55:
        label = "morning" if tod < 0.5 else "golden hour"
    else:
        label = "day"
    return Lighting(sun_dir, tuple(sun_color), sun_strength, tuple(sky_color), ambient, night, daylight,
                    bg_top, bg_bot, 0.20 + 0.20 * daylight, label)

# ------------------------------------------------------------------------------------------
# construction animation
# ------------------------------------------------------------------------------------------

def clip_z(pts, zc: float, keep_below: bool = True):
    out = []
    n = len(pts)
    for i in range(n):
        a = pts[i]
        b = pts[(i + 1) % n]
        ina = a[2] <= zc + 1e-9 if keep_below else a[2] >= zc - 1e-9
        inb = b[2] <= zc + 1e-9 if keep_below else b[2] >= zc - 1e-9
        if ina:
            out.append(a)
        if ina != inb:
            t = (zc - a[2]) / (b[2] - a[2])
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, zc))
    return out if len(out) >= 3 else []


def element_progress(el: Element, progress: float) -> float:
    if progress >= 1.0:
        return 1.0
    lo, hi = LAYER_WINDOWS[el.layer]
    if hi <= lo:
        return 1.0
    return min(1.0, max(0.0, (progress - lo) / (hi - lo)))


def _clone(f: Face, pts) -> Face:
    return Face(list(pts), f.color, f.kind, f.outline, f.glow, f.flat, f.ao, f.bias)


def visible_faces(el: Element, p: float) -> list[tuple[Face, float]]:
    if p <= 0.0:
        return []
    if p >= 1.0 or el.grow == "none":
        return [(f, 1.0) for f in el.faces]
    if el.grow == "fade":
        return [(f, _smooth(p)) for f in el.faces]
    z0, z1 = el.bounds_z()
    res = []
    if el.grow == "down":
        zc = z1 - (z1 - z0) * _smooth(p)
        for f in el.faces:
            c = clip_z(f.pts, zc, keep_below=False)
            if c:
                res.append((_clone(f, c), 1.0))
        return res
    zc = z0 + (z1 - z0) * _smooth(p)
    for f in el.faces:
        c = clip_z(f.pts, zc, keep_below=True)
        if c:
            res.append((_clone(f, c), 1.0))
    return res


# ------------------------------------------------------------------------------------------
# projection & shading
# ------------------------------------------------------------------------------------------

def project(p, scale: float, ox: float, oy: float) -> tuple[float, float]:
    x, y, z = p
    return (ox + (x - y) * COS30 * scale, oy + (x + y) * 0.5 * scale - z * scale)


def face_normal(pts) -> tuple[float, float, float]:
    nx = ny = nz = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0, z0 = pts[i]
        x1, y1, z1 = pts[(i + 1) % n]
        nx += (y0 - y1) * (z0 + z1)
        ny += (z0 - z1) * (x0 + x1)
        nz += (x0 - x1) * (y0 + y1)
    ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    nx, ny, nz = nx / ln, ny / ln, nz / ln
    if nx + ny + nz < 0:
        nx, ny, nz = -nx, -ny, -nz
    return nx, ny, nz


WARM = hexc("#ffc46b")


def shade(face: Face, light: Lighting) -> tuple[float, float, float]:
    base = face.color
    if face.flat:
        rgb = tuple(base)
    else:
        nx, ny, nz = face_normal(face.pts)
        ndl = max(0.0, nx * light.sun_dir[0] + ny * light.sun_dir[1] + nz * light.sun_dir[2])
        sky = 0.5 + 0.5 * max(nz, 0.0)
        amb = light.ambient * (0.70 + 0.30 * sky)
        rgb = tuple(
            base[i] * (light.sky_color[i] * amb + light.sun_color[i] * light.sun_strength * ndl)
            for i in range(3)
        )
    rgb = tuple(c * face.ao for c in rgb)
    if face.glow > 0:
        g = face.glow
        if light.night < 0.35:
            k = 0.10 * light.night / 0.35
            rgb = tuple(rgb[i] * (1 - k) + WARM[i] * k for i in range(3))
        else:
            k = 0.35 + 0.6 * light.night
            rgb = tuple(rgb[i] * (1 - k * g) + WARM[i] * min(1.0, 0.75 + 0.3 * light.night) * k * g
                        for i in range(3))
    return rgb  # type: ignore[return-value]


def to_rgb8(rgb) -> tuple[int, int, int]:
    return tuple(int(round(255 * min(1.0, max(0.0, c)))) for c in rgb)  # type: ignore[return-value]

# ------------------------------------------------------------------------------------------
# ambient occlusion via a coarse occupancy grid
# ------------------------------------------------------------------------------------------

class OcclusionGrid:
    def __init__(self, elements: list[Element], cell: float = 0.22, extent: float = 12.0, zmax: float = 24.0):
        self.cell = cell
        self.extent = extent
        n = int(2 * extent / cell) + 1
        nz = int(zmax / cell) + 2
        self.grid = np.zeros((n, n, nz), dtype=bool)
        self.n, self.nz = n, nz
        for el in elements:
            if el.layer == PLINTH or not el.shadow:
                continue
            for f in el.faces:
                pts = np.array(f.pts)
                lo = pts.min(axis=0)
                hi = pts.max(axis=0)
                i0, j0, k0 = self._idx(*lo)
                i1, j1, k1 = self._idx(*hi)
                i0, j0, k0 = max(i0, 0), max(j0, 0), max(k0, 0)
                i1 = min(i1, self.n - 1)
                j1 = min(j1, self.n - 1)
                k1 = min(k1, self.nz - 1)
                if i1 >= i0 and j1 >= j0 and k1 >= k0:
                    self.grid[i0:i1 + 1, j0:j1 + 1, k0:k1 + 1] = True

    def _idx(self, x, y, z):
        return (int((x + self.extent) / self.cell), int((y + self.extent) / self.cell),
                int(max(z, 0.0) / self.cell) + 1)

    def occupied(self, x, y, z) -> bool:
        if z < 0:
            return True
        i, j, k = self._idx(x, y, z)
        if 0 <= i < self.n and 0 <= j < self.n and 0 <= k < self.nz:
            return bool(self.grid[i, j, k])
        return False

    def factor(self, face: Face) -> float:
        if face.kind not in ("wall", "cyl", "top", "ground"):
            return 1.0
        nx, ny, nz = face_normal(face.pts)
        pts = np.array(face.pts)
        c = pts.mean(axis=0)
        samples = [c] + [c + (p - c) * 0.75 for p in pts]
        occ = 0.0
        total = 0.0
        horiz = [(1, 0), (-1, 0), (0, 1), (0, -1), (0.7, 0.7), (-0.7, 0.7), (0.7, -0.7), (-0.7, -0.7)]
        for s in samples:
            px, py, pz = s[0] + nx * 0.15, s[1] + ny * 0.15, s[2] + nz * 0.15
            for d in (0.35, 0.8, 1.5):
                if face.kind in ("top", "ground"):
                    for dx, dy in horiz:
                        total += 1
                        if self.occupied(px + dx * d, py + dy * d, pz + 0.25):
                            occ += 1
                else:
                    total += 2
                    if self.occupied(px + nx * d, py + ny * d, pz):
                        occ += 1
                    if self.occupied(px + nx * d * 0.5, py + ny * d * 0.5, pz + d * 0.7):
                        occ += 1
        if total == 0:
            return 1.0
        frac = occ / total
        strength = 0.34 if face.kind in ("wall", "cyl") else 0.26
        return max(0.58, 1.0 - strength * frac)


# ------------------------------------------------------------------------------------------
# shadows
# ------------------------------------------------------------------------------------------

def _hull(points):
    pts = sorted(set((round(x, 2), round(y, 2)) for x, y in points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: list = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def shadow_mask(scene: Scene, progress: float, light: Lighting, scale: float, ox: float, oy: float,
                size: tuple[int, int]) -> Image.Image:
    mask = Image.new("L", size, 0)
    draw = ImageDraw.Draw(mask)
    lx, ly, lz = light.sun_dir
    lz = max(lz, 0.22)
    silhouettes = []
    for el in scene.elements:
        if not el.shadow or el.layer == PLINTH:
            continue
        p = element_progress(el, progress)
        if p <= 0:
            continue
        faces = visible_faces(el, p)
        pts = [pt for face, _ in faces for pt in face.pts]
        if not pts:
            continue
        proj = []
        foot = []
        for x, y, z in pts:
            h = max(0.0, z)
            proj.append(project((x - lx / lz * h, y - ly / lz * h, 0.0), scale, ox, oy))
            foot.append(project((x, y, 0.0), scale, ox, oy))
        hull = _hull(proj + foot)
        if len(hull) >= 3:
            silhouettes.append((round(255 * faces[0][1]), hull))
    # Draw strongest last so a fading object cannot erase a solid shadow.
    for opacity, hull in sorted(silhouettes, key=lambda pair: pair[0]):
        draw.polygon(hull, fill=opacity)
    return mask


def _background(w: int, h: int, light: Lighting) -> Image.Image:
    """Draw the vignette in bands, keeping float buffers off the full canvas."""
    t = np.linspace(0, 1, h)[:, None]
    top = np.array(light.bg_top, dtype=float)
    bot = np.array(light.bg_bottom, dtype=float)
    col = top[None, :] * (1 - t) + bot[None, :] * t
    x2 = ((np.arange(w) - w / 2) / (w / 2)) ** 2
    y2 = ((np.arange(h) - h / 2) / (h / 2)) ** 2
    canvas = Image.new("RGB", (w, h))
    rows = max(1, 65536 // w)
    for y in range(0, h, rows):
        r = np.sqrt(x2[None, :] + y2[y:y+rows, None])
        scale = 1 - 0.18 * np.clip(r - 0.3, 0, 1) ** 1.5
        band = col[y:y+rows, None, :] * scale[..., None]
        np.clip(band, 0, 255, out=band)
        canvas.paste(Image.fromarray(band.astype(np.uint8)), (0, y))
    return canvas


def plinth_faces(scene: Scene) -> list[Face]:
    e = scene.extent
    d = scene.plinth_depth
    return box(-e, -e, -d, e, e, 0.0, scene.plinth_side, top=scene.plinth_top)


def painter_order(elements: list[Element]) -> list[int]:
    """Order elements back-to-front by their front-most corner (max x + max y, then max z).

    The front-most corner is a stabler key than the centroid for large roofs that overlap
    small objects standing behind them.
    """
    keys = []
    for k, el in enumerate(elements):
        pts = np.array([p for f in el.faces for p in f.pts]) if el.faces else np.zeros((1, 3))
        hi = pts.max(axis=0)
        keys.append((float(hi[0] + hi[1]) + 0.35 * float(hi[2]), k))
    return [k for _, k in sorted(keys)]


# ------------------------------------------------------------------------------------------
# main render
# ------------------------------------------------------------------------------------------

def fit_projection(scene: Scene, width: int, height: int, zoom: float = 1.0,
                   ground: list[Face] | None = None) -> tuple[float, float, float]:
    """Fit the finished model once in camera space, independent of build progress."""
    if not math.isfinite(zoom) or zoom <= 0:
        raise ValueError("zoom must be finite and positive")
    faces = plinth_faces(scene) + list(ground or [])
    faces.extend(f for el in scene.elements for f in el.faces)
    xy = [project(pt, 1.0, 0, 0) for face in faces for pt in face.pts]
    xs, ys = zip(*xy, strict=True)
    left, right = min(xs), max(xs)
    top, bottom = min(ys), max(ys)
    scale = 0.90 * min(width / (right - left), height / (bottom - top)) * zoom
    return scale, (width - (left + right) * scale) / 2, (height - (top + bottom) * scale) / 2


def render(scene: Scene, width: int = 1280, height: int = 720, *, tod: float | None = None,
           progress: float = 1.0, supersample: int = 3, zoom: float = 1.0, ao: bool = True,
           ground: list[Face] | None = None) -> Image.Image:
    """Render a scene to a PIL RGB image."""
    for value in (width, height, supersample):
        if type(value) is not int or value < 1:
            raise ValueError("width, height and supersample must be positive integers")
    hero = scene.hero_tod if tod is None else tod
    if not (0 <= hero <= 1 and 0 <= progress <= 1):
        raise ValueError("tod and progress must be in [0, 1]")
    ss = supersample
    W, H = width * ss, height * ss
    if W * H > 7680 * 4320 * 9:
        raise ValueError("supersampled image exceeds the 8K at 3x raster budget")
    scale, ox, oy = fit_projection(scene, W, H, zoom, ground)
    light = lighting_for(hero)
    e = scene.extent
    groups: list[tuple[Element, bool]] = [
        (Element(plinth_faces(scene), layer=PLINTH, grow="none", shadow=False), True)]
    if ground:
        groups.append((Element(list(ground), layer=PLINTH, grow="none", shadow=False), True))
    for k in painter_order(scene.elements):
        el = scene.elements[k]
        flat_ground = el.layer == FOUNDATION and el.grow == "none" and not el.shadow
        groups.append((el, flat_ground))

    complete = [el for el in scene.elements if element_progress(el, progress) >= 0.999]
    grid = OcclusionGrid(complete, extent=e + 3) if ao else None

    items: list[tuple[float, int, Face, float, bool, int, int]] = []
    order = 0
    for elem_rank, (el, is_base) in enumerate(groups, start=1):
        p = 1.0 if is_base else element_progress(el, progress)
        for face_index, (f, alpha) in enumerate(visible_faces(el, p)):
            c = np.mean(np.array(f.pts), axis=0)
            depth = -1e6 + float(c[2]) if is_base else float(c[0] + c[1] + c[2]) + f.bias
            if not is_base:
                depth += 0.0004 * face_index
            items.append((depth, order, f, alpha, is_base, 0 if is_base else elem_rank, face_index))
            order += 1

    shadow = shadow_mask(scene, progress, light, scale, ox, oy, (W, H))
    top_mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(top_mask).polygon(
        [project(c, scale, ox, oy) for c in [(-e, -e, 0), (e, -e, 0), (e, e, 0), (-e, e, 0)]], fill=255)
    blur = max(1.0, scale * (0.08 + 0.22 * (1 - light.sun_dir[2])))
    shadow = shadow.filter(ImageFilter.GaussianBlur(blur))
    shadow = ImageChops.multiply(shadow, top_mask).point(lambda v: round(v * light.shadow_alpha))
    # Pillow blends RGBA drawing on RGB. Drawing on RGBA would replace pixels,
    # losing the fade when the final image drops the alpha channel.
    del top_mask
    img = _background(W, H, light)
    shadow_pending = True

    items.sort(key=lambda it: (it[5], it[0], it[6]))
    draw = ImageDraw.Draw(img, "RGBA")
    lw = max(1, int(round(ss * 0.5)))
    for _, _, f, alpha, is_base, _rank, _fi in items:
        if shadow_pending and not is_base:
            img.paste((35, 36, 58), (0, 0, W, H), shadow)
            shadow_pending = False
        rgb = shade(f, light)
        if grid is not None and not f.flat and f.bias < 0.5:
            rgb = tuple(c * grid.factor(f) for c in rgb)
        col = to_rgb8(rgb)
        pts = [project(p, scale, ox, oy) for p in f.pts]
        a8 = int(round(255 * alpha))
        if f.outline:
            edge = tuple(int(c * 0.66) for c in col)
            draw.polygon(pts, fill=col + (a8,), outline=edge + (a8,), width=lw)
        else:
            draw.polygon(pts, fill=col + (a8,))
    out = img
    if ss > 1:
        out = out.resize((width, height), Image.LANCZOS)
    return out
