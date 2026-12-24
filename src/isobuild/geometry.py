"""Geometry primitives and scene containers for the isometric architecture renderer."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

# Construction layers (build order).
PLINTH, FOUNDATION, WALLS, ROOF, DETAILS = 0, 1, 2, 3, 4
LAYER_WINDOWS = {
    PLINTH: (-1.0, 0.0),
    FOUNDATION: (0.0, 0.16),
    WALLS: (0.16, 0.56),
    ROOF: (0.56, 0.82),
    DETAILS: (0.82, 1.0),
}

Color = tuple[float, float, float]
Point = tuple[float, float, float]


def hexc(value: str) -> Color:
    value = value.lstrip("#")
    r, g, b = (int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    return (r, g, b)


def tint(c: Color, k: float) -> Color:
    return (min(1.0, c[0] * k), min(1.0, c[1] * k), min(1.0, c[2] * k))


def mix(a: Color, b: Color, t: float) -> Color:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


@dataclass
class Face:
    pts: list[Point]
    color: Color
    kind: str = "plain"  # plain | top | wall | cyl | slope | ground | emissive
    outline: bool = True
    glow: float = 0.0  # night emissive strength
    flat: bool = False  # keep colour (unlit decals)
    ao: float = 1.0
    bias: float = 0.0  # painter depth bias (decals on a surface)


@dataclass
class Element:
    faces: list[Face] = field(default_factory=list)
    layer: int = WALLS
    grow: str = "up"  # up | down | fade | none
    z0: float | None = None
    z1: float | None = None
    shadow: bool = True
    name: str = ""

    def bounds_z(self) -> tuple[float, float]:
        zs = [p[2] for f in self.faces for p in f.pts]
        if not zs:
            return (0.0, 0.0)
        return (self.z0 if self.z0 is not None else min(zs),
                self.z1 if self.z1 is not None else max(zs))


@dataclass
class Scene:
    elements: list[Element] = field(default_factory=list)
    name: str = ""
    title: str = ""
    subtitle: str = ""
    plinth_top: Color = hexc("#d9d2c3")
    plinth_side: Color = hexc("#b3aa99")
    ground_style: str = "paving"
    extent: float = 9.0
    plinth_depth: float = 0.7
    hero_tod: float = 0.42

    def add(self, el: Element) -> Element:
        self.elements.append(el)
        return el

    def put(self, faces: list[Face], layer: int = WALLS, grow: str = "up", **kw) -> Element:
        return self.add(Element(faces=list(faces), layer=layer, grow=grow, **kw))


def _face(pts, color, **kw) -> Face:
    return Face([(float(p[0]), float(p[1]), float(p[2])) for p in pts], color, **kw)


def box(x0, y0, z0, x1, y1, z1, color: Color, *, top: Color | None = None, outline=True,
        ao=1.0) -> list[Face]:
    """Axis-aligned box; only the camera-facing faces (+z, +x, +y) are emitted."""
    x0, x1 = min(x0, x1), max(x0, x1)
    y0, y1 = min(y0, y1), max(y0, y1)
    z0, z1 = min(z0, z1), max(z0, z1)
    top = top if top is not None else color
    return [
        _face([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], top, kind="top",
              outline=outline, ao=ao),
        _face([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], color, kind="wall",
              outline=outline, ao=ao),
        _face([(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)], color, kind="wall",
              outline=outline, ao=ao),
    ]


def prism(poly_xy, z0, z1, color: Color, *, top: Color | None = None, outline=True) -> list[Face]:
    """Vertical extrusion of a convex polygon given counter-clockwise."""
    top = top if top is not None else color
    faces = [_face([(x, y, z1) for x, y in poly_xy], top, kind="top", outline=outline)]
    n = len(poly_xy)
    cx = sum(p[0] for p in poly_xy) / n
    cy = sum(p[1] for p in poly_xy) / n
    for i in range(n):
        (ax, ay), (bx, by) = poly_xy[i], poly_xy[(i + 1) % n]
        nx, ny = by - ay, ax - bx
        mx, my = (ax + bx) / 2 - cx, (ay + by) / 2 - cy
        if nx * mx + ny * my < 0:
            nx, ny = -nx, -ny
        if nx + ny <= 1e-9:
            continue
        faces.append(_face([(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)], color,
                           kind="wall", outline=outline))
    return faces


def cylinder(cx, cy, z0, z1, r, color: Color, *, seg=24, top: Color | None = None,
             r_top: float | None = None, outline=False) -> list[Face]:
    rt = r if r_top is None else r_top
    faces: list[Face] = []
    angs = [2 * math.pi * i / seg for i in range(seg)]
    for i in range(seg):
        a0, a1 = angs[i], angs[(i + 1) % seg]
        am = (a0 + a1) / 2
        if math.cos(am) + math.sin(am) <= -0.02:
            continue
        faces.append(_face([
            (cx + r * math.cos(a0), cy + r * math.sin(a0), z0),
            (cx + r * math.cos(a1), cy + r * math.sin(a1), z0),
            (cx + rt * math.cos(a1), cy + rt * math.sin(a1), z1),
            (cx + rt * math.cos(a0), cy + rt * math.sin(a0), z1),
        ], color, kind="cyl", outline=outline))
    if rt > 1e-6:
        faces.append(_face([(cx + rt * math.cos(a), cy + rt * math.sin(a), z1) for a in angs],
                           top if top is not None else color, kind="top", outline=outline))
    return faces


def cone(cx, cy, z0, z1, r, color: Color, *, seg=24) -> list[Face]:
    return cylinder(cx, cy, z0, z1, r, color, seg=seg, r_top=0.0)


def pyramid(cx, cy, z0, z1, rx, ry, color: Color) -> list[Face]:
    """Rectangular pyramid; emits the +x and +y sloping faces."""
    apex = (cx, cy, z1)
    return [
        _face([(cx + rx, cy - ry, z0), (cx + rx, cy + ry, z0), apex], color, kind="slope"),
        _face([(cx - rx, cy + ry, z0), (cx + rx, cy + ry, z0), apex], color, kind="slope"),
    ]


def gable_roof(x0, y0, x1, y1, ze, zr, color: Color, *, ridge="x", overhang=0.3,
               gable: Color | None = None, thickness=0.12) -> list[Face]:
    """Gabled roof. ridge='x': ridge runs along x and the +y slope faces the camera."""
    gable = gable if gable is not None else color
    faces: list[Face] = []
    fascia = tint(color, 0.72)
    if ridge == "x":
        ya, yb = y0 - overhang, y1 + overhang
        xa, xb = x0 - overhang, x1 + overhang
        ym = (y0 + y1) / 2
        faces.append(_face([(xa, ym, zr), (xb, ym, zr), (xb, yb, ze), (xa, yb, ze)], color, kind="slope"))
        faces.append(_face([(xa, ya, ze), (xb, ya, ze), (xb, ym, zr), (xa, ym, zr)], color, kind="slope"))
        faces.append(_face([(xb, ya, ze), (xb, yb, ze), (xb, ym, zr)], gable, kind="wall"))
        faces.append(_face([(xa, yb, ze - thickness), (xb, yb, ze - thickness), (xb, yb, ze), (xa, yb, ze)],
                           fascia, kind="wall"))
        faces.append(_face([(xb, ya, ze - thickness), (xb, yb, ze - thickness), (xb, yb, ze), (xb, ya, ze)],
                           fascia, kind="wall"))
    else:
        xa, xb = x0 - overhang, x1 + overhang
        ya, yb = y0 - overhang, y1 + overhang
        xm = (x0 + x1) / 2
        faces.append(_face([(xm, ya, zr), (xm, yb, zr), (xb, yb, ze), (xb, ya, ze)], color, kind="slope"))
        faces.append(_face([(xa, ya, ze), (xa, yb, ze), (xm, yb, zr), (xm, ya, zr)], color, kind="slope"))
        faces.append(_face([(xa, yb, ze), (xb, yb, ze), (xm, yb, zr)], gable, kind="wall"))
        faces.append(_face([(xb, ya, ze - thickness), (xb, yb, ze - thickness), (xb, yb, ze), (xb, ya, ze)],
                           fascia, kind="wall"))
        faces.append(_face([(xa, yb, ze - thickness), (xb, yb, ze - thickness), (xb, yb, ze), (xa, yb, ze)],
                           fascia, kind="wall"))
    return faces


def hip_roof(x0, y0, x1, y1, ze, zr, color: Color, *, overhang=0.3,
             ridge_inset: float | None = None) -> list[Face]:
    """Hipped roof with the ridge along x (a pyramid when the footprint is square)."""
    xa, xb, ya, yb = x0 - overhang, x1 + overhang, y0 - overhang, y1 + overhang
    ym = (ya + yb) / 2
    ins = ridge_inset if ridge_inset is not None else (yb - ya) / 2
    rx0, rx1 = xa + ins, xb - ins
    if rx1 < rx0:
        rx0 = rx1 = (xa + xb) / 2
    return [
        _face([(xa, yb, ze), (xb, yb, ze), (rx1, ym, zr), (rx0, ym, zr)], color, kind="slope"),
        _face([(xb, ya, ze), (xb, yb, ze), (rx1, ym, zr)], color, kind="slope"),
        _face([(xa, ya, ze), (xb, ya, ze), (rx1, ym, zr), (rx0, ym, zr)], color, kind="slope"),
    ]


def wall_quad(side: str, c: float, u0, u1, v0, v1, color: Color, *, offset=0.012, glow=0.0,
              outline=False, flat=False) -> Face:
    """Axis-aligned decal on a vertical face. side 'x': plane x=c (u along y); 'y': plane y=c (u along x)."""
    if side == "x":
        pts = [(c + offset, u0, v0), (c + offset, u1, v0), (c + offset, u1, v1), (c + offset, u0, v1)]
    else:
        pts = [(u0, c + offset, v0), (u1, c + offset, v0), (u1, c + offset, v1), (u0, c + offset, v1)]
    return _face(pts, color, kind="emissive" if glow > 0 else "plain", glow=glow, outline=outline,
                 flat=flat, bias=0.6)


def wall_poly(side: str, c: float, uv, color: Color, *, offset=0.012, glow=0.0, outline=False,
              flat=False) -> Face:
    if side == "x":
        pts = [(c + offset, u, v) for u, v in uv]
    else:
        pts = [(u, c + offset, v) for u, v in uv]
    return _face(pts, color, kind="emissive" if glow > 0 else "plain", glow=glow, outline=outline,
                 flat=flat, bias=0.6)


def arch_uv(u0, u1, v0, vspring, *, seg=12):
    """Rectangle topped by a semicircular arch, as (u, v) points."""
    r = (u1 - u0) / 2
    um = (u0 + u1) / 2
    pts = [(u0, v0), (u1, v0), (u1, vspring)]
    for i in range(1, seg):
        a = math.pi * i / seg
        pts.append((um + r * math.cos(a), vspring + r * math.sin(a)))
    pts.append((u0, vspring))
    return pts


def pointed_uv(u0, u1, v0, vspring, apex_h, *, seg=6):
    """Gothic pointed-arch opening."""
    w = u1 - u0
    um = (u0 + u1) / 2
    pts = [(u0, v0), (u1, v0), (u1, vspring)]
    for i in range(1, seg):
        a = (i / seg) * math.radians(60)
        pts.append((u0 + w * math.cos(a), vspring + w * math.sin(a)))
    pts.append((um, vspring + apex_h))
    for i in range(1, seg):
        a = math.radians(120) + (i / seg) * math.radians(60)
        pts.append((u1 + w * math.cos(a), vspring + w * math.sin(a)))
    pts.append((u0, vspring))
    return pts


def circle_uv(uc, vc, r, *, seg=36):
    return [(uc + r * math.cos(2 * math.pi * i / seg),
             vc + r * math.sin(2 * math.pi * i / seg)) for i in range(seg)]


def top_quad(x0, y0, x1, y1, z, color: Color, *, offset=0.012, outline=False, glow=0.0) -> Face:
    return _face([(x0, y0, z + offset), (x1, y0, z + offset), (x1, y1, z + offset), (x0, y1, z + offset)],
                 color, kind="emissive" if glow > 0 else "top", outline=outline, glow=glow, bias=0.6)
