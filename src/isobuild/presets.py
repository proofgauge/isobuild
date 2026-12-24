"""The six curated architectural diorama presets."""

from __future__ import annotations

import math

import numpy as np

from isobuild.geometry import (
    DETAILS,
    FOUNDATION,
    ROOF,
    WALLS,
    Color,
    Face,
    Scene,
    arch_uv,
    box,
    circle_uv,
    cone,
    cylinder,
    gable_roof,
    hexc,
    hip_roof,
    pointed_uv,
    pyramid,
    tint,
    top_quad,
    wall_poly,
    wall_quad,
)

PRESET_NAMES = (
    "roman-basilica",
    "kyoto-machiya",
    "medieval-keep",
    "gothic-cathedral",
    "modern-skyline",
    "ziggurat-temple",
)


# ------------------------------------------------------------------------------------------
# shared props
# ------------------------------------------------------------------------------------------

def column(cx, cy, z0, h, r, color: Color, *, seg=18) -> list[Face]:
    """Classical column: base, slightly tapered shaft, capital."""
    base_h = h * 0.06
    cap_h = h * 0.07
    faces = box(cx - r * 1.35, cy - r * 1.35, z0, cx + r * 1.35, cy + r * 1.35, z0 + base_h, tint(color, 0.94))
    faces += cylinder(cx, cy, z0 + base_h, z0 + h - cap_h, r, color, seg=seg, r_top=r * 0.86)
    faces += box(cx - r * 1.4, cy - r * 1.4, z0 + h - cap_h, cx + r * 1.4, cy + r * 1.4, z0 + h,
                 tint(color, 1.02))
    return faces


def cypress(cx, cy, z0, h, r, rng) -> list[Face]:
    dark = hexc("#2f4a33")
    mid = hexc("#3d5e3c")
    faces = cylinder(cx, cy, z0, z0 + h * 0.12, r * 0.18, hexc("#5a4330"), seg=8)
    faces += cylinder(cx, cy, z0 + h * 0.08, z0 + h * 0.55, r, dark, seg=14, r_top=r * 0.8)
    faces += cone(cx, cy, z0 + h * 0.5, z0 + h, r * 0.82, mid, seg=14)
    return faces


def round_tree(cx, cy, z0, h, r, rng, color: Color | None = None) -> list[Face]:
    leaf = color or hexc("#4f7a3e")
    faces = cylinder(cx, cy, z0, z0 + h * 0.45, r * 0.16, hexc("#5e4632"), seg=8)
    faces += cylinder(cx, cy, z0 + h * 0.35, z0 + h * 0.75, r, tint(leaf, 0.85), seg=16, r_top=r * 0.95)
    faces += cylinder(cx, cy, z0 + h * 0.7, z0 + h * 0.9, r * 0.9, leaf, seg=16, r_top=r * 0.6)
    faces += cone(cx, cy, z0 + h * 0.86, z0 + h, r * 0.62, tint(leaf, 1.1), seg=16)
    return faces


def stairs(x0, x1, y_top, z_top, n, depth, color: Color, *, direction="y") -> list[Face]:
    """Flight of n steps descending from y_top (or x) outward along +direction."""
    faces: list[Face] = []
    rise = z_top / n
    for i in range(n):
        z1 = z_top - rise * i
        if direction == "y":
            ya = y_top + depth * i
            faces += box(x0, ya, 0.0, x1, ya + depth, z1, tint(color, 1.0 - 0.02 * i), top=tint(color, 1.06))
        else:
            xa = x_top = y_top + depth * i
            faces += box(xa, x0, 0.0, xa + depth, x1, z1, tint(color, 1.0 - 0.02 * i), top=tint(color, 1.06))
            _ = x_top
    return faces


def paving(extent: float, color: Color, step: float, *, margin=0.4, width=0.035) -> list[Face]:
    """Grid of thin joint lines on the ground."""
    faces: list[Face] = []
    e = extent - margin
    line = tint(color, 0.86)
    k = -e
    while k <= e + 1e-6:
        faces.append(top_quad(k - width, -e, k + width, e, 0.0, line))
        faces.append(top_quad(-e, k - width, e, k + width, 0.0, line))
        k += step
    return faces


def roof_tile_lines_x(x0, y0, x1, y1, ze, zr, *, ridge="x", overhang=0.3, spacing=0.45,
                      color: Color, rows=0) -> list[Face]:
    """Thin tile-course lines on the camera-facing roof slope (ridge along x or y)."""
    faces: list[Face] = []
    if ridge == "x":
        ym = (y0 + y1) / 2
        yb = y1 + overhang
        xa, xb = x0 - overhang, x1 + overhang
        x = xa + spacing
        while x < xb - 0.05:
            pts = [(x - 0.025, ym, zr + 0.01), (x + 0.025, ym, zr + 0.01),
                   (x + 0.025, yb, ze + 0.01), (x - 0.025, yb, ze + 0.01)]
            faces.append(Face(pts, color, kind="slope", outline=False, bias=0.6))
            x += spacing
        for r in range(1, rows + 1):
            t = r / (rows + 1)
            y = ym + (yb - ym) * t
            z = zr + (ze - zr) * t + 0.01
            pts = [(xa, y - 0.03, z), (xb, y - 0.03, z), (xb, y + 0.03, z), (xa, y + 0.03, z)]
            faces.append(Face(pts, color, kind="slope", outline=False, bias=0.6))
    else:
        xm = (x0 + x1) / 2
        xb = x1 + overhang
        ya, yb = y0 - overhang, y1 + overhang
        y = ya + spacing
        while y < yb - 0.05:
            pts = [(xm, y - 0.025, zr + 0.01), (xm, y + 0.025, zr + 0.01),
                   (xb, y + 0.025, ze + 0.01), (xb, y - 0.025, ze + 0.01)]
            faces.append(Face(pts, color, kind="slope", outline=False, bias=0.6))
            y += spacing
    return faces


# ------------------------------------------------------------------------------------------
# 1. roman-basilica
# ------------------------------------------------------------------------------------------

def build_roman_basilica(rng) -> Scene:
    s = Scene(name="roman-basilica", title="Roman Basilica",
              subtitle="Marble colonnade, terracotta roof, courtyard steps",
              plinth_top=hexc("#d8cfbd"), plinth_side=hexc("#b3a891"), extent=8.6, hero_tod=0.44)
    marble = hexc("#ece6d8")
    marble_d = hexc("#d9d1c0")
    terra = hexc("#b85a3a")
    terra_d = hexc("#8e4229")
    s.put(paving(s.extent, s.plinth_top, 1.2), FOUNDATION, "none", shadow=False)

    # stepped podium (crepidoma)
    podium = []
    for i in range(3):
        k = 0.22 * i
        podium += box(-5.3 + k, -3.9 + k, 0.0 + 0.2 * i, 5.3 - k, 3.9 - k, 0.2 * (i + 1), marble_d,
                      top=marble)
    s.put(podium, FOUNDATION, "up")
    base = 0.6

    # cella
    cx0, cx1, cy0, cy1 = -3.7, 3.7, -2.3, 2.3
    cella = box(cx0, cy0, base, cx1, cy1, base + 3.0, marble, top=marble_d)
    # door on +y face
    cella.append(wall_poly("y", cy1, arch_uv(-0.55, 0.55, base, base + 1.7), hexc("#4a3526")))
    cella.append(wall_poly("y", cy1, arch_uv(-0.42, 0.42, base, base + 1.62), hexc("#2c1f17"), offset=0.02))
    # engaged pilasters on cella walls
    for x in np.arange(cx0 + 0.6, cx1 - 0.3, 1.25):
        cella.append(wall_quad("y", cy1, x - 0.12, x + 0.12, base, base + 3.0, tint(marble, 0.95), offset=0.015))
    for y in np.arange(cy0 + 0.6, cy1 - 0.3, 1.15):
        cella.append(wall_quad("x", cx1, y - 0.12, y + 0.12, base, base + 3.0, tint(marble, 0.93), offset=0.015))
    s.put(cella, WALLS, "up")

    # peristyle colonnade
    col_h = 3.25
    xs = list(np.linspace(-4.75, 4.75, 9))
    ys = list(np.linspace(-3.35, 3.35, 6))[1:-1]
    for x in xs:
        for y in (-3.35, 3.35):
            s.put(column(x, y, base, col_h, 0.2, marble), WALLS, "up")
    for y in ys:
        s.put(column(4.75, y, base, col_h, 0.2, marble), WALLS, "up")
        s.put(column(-4.75, y, base, col_h, 0.2, marble), WALLS, "up")

    # entablature ring
    top = base + col_h
    ent = []
    ent += box(-5.15, 3.1, top, 5.15, 3.6, top + 0.42, marble, top=marble)
    ent += box(4.5, -3.6, top, 5.0, 3.6, top + 0.42, marble, top=marble)
    ent += box(-5.15, -3.6, top, 5.15, -3.1, top + 0.42, marble, top=marble)
    ent += box(-5.0, -3.6, top, -4.5, 3.6, top + 0.42, marble, top=marble)
    # triglyph marks
    for x in np.arange(-4.9, 5.0, 0.6):
        ent.append(wall_quad("y", 3.6, x - 0.07, x + 0.07, top + 0.08, top + 0.34, marble_d, offset=0.01))
    for y in np.arange(-3.4, 3.5, 0.6):
        ent.append(wall_quad("x", 5.0, y - 0.07, y + 0.07, top + 0.08, top + 0.34, marble_d, offset=0.01))
    s.put(ent, WALLS, "up")

    # roof + pediments
    ze = top + 0.42
    zr = ze + 1.45
    roof = gable_roof(-5.0, -3.45, 5.0, 3.45, ze, zr, terra, ridge="x", overhang=0.25, gable=marble,
                      thickness=0.14)
    roof += roof_tile_lines_x(-5.0, -3.45, 5.0, 3.45, ze, zr, ridge="x", overhang=0.25, spacing=0.38,
                              color=terra_d, rows=4)
    # ridge cap covering the seam between the two slopes
    roof += box(-5.25, -0.13, zr - 0.08, 5.25, 0.13, zr + 0.12, tint(terra, 0.9), top=tint(terra, 1.08))
    # pediment relief on +x gable
    xm = 5.0 + 0.25
    roof.append(wall_poly("x", xm, [(-0.0 + 3.45 * 0 - 1.4, ze + 0.18), (1.4, ze + 0.18), (0.0, zr - 0.35)],
                          tint(marble, 0.9), offset=0.0))
    s.put(roof, ROOF, "up", z0=ze, z1=zr)

    # courtyard steps on +y side
    st = stairs(-1.8, 1.8, 3.9, 0.6, 3, 0.42, marble_d, direction="y")
    s.put(st, FOUNDATION, "up")

    # cypress accents
    for (x, y, h) in [(-7.2, 5.6, 3.6), (-6.3, 6.6, 3.0), (6.8, -6.4, 3.8), (7.4, 2.8, 3.2), (-7.3, -5.8, 3.4)]:
        s.put(cypress(x, y, 0.0, h, 0.42, rng), DETAILS, "up")
    # statue bases flanking the steps
    for x in (-2.6, 2.6):
        b = box(x - 0.35, 4.6, 0.0, x + 0.35, 5.3, 0.7, marble_d, top=marble)
        b += cylinder(x, 4.95, 0.7, 1.9, 0.2, marble, seg=12, r_top=0.16)
        b += cylinder(x, 4.95, 1.9, 2.15, 0.17, marble, seg=12)
        s.put(b, DETAILS, "up")
    return s


# ------------------------------------------------------------------------------------------
# 2. kyoto-machiya
# ------------------------------------------------------------------------------------------

def curved_roof(x0, y0, x1, y1, ze, zr, color: Color, *, ridge="x", overhang=0.55, strips=9,
                kick=0.16, tile: Color | None = None, spacing=0.32) -> list[Face]:
    """Gabled roof with a concave kawara profile and slightly upturned eaves."""
    faces: list[Face] = []
    tile = tile if tile is not None else tint(color, 0.78)

    def prof(t):
        # t: 0 at ridge, 1 at eave; concave curve + kick at the eave
        z = zr - (zr - ze) * (t ** 1.55)
        if t > 0.8:
            z += kick * ((t - 0.8) / 0.2) ** 2
        return z

    if ridge == "x":
        ym = (y0 + y1) / 2
        xa, xb = x0 - overhang * 0.6, x1 + overhang * 0.6
        for sgn, ye in ((1, y1 + overhang), (-1, y0 - overhang)):
            for i in range(strips):
                t0, t1 = i / strips, (i + 1) / strips
                ya, yb = ym + (ye - ym) * t0, ym + (ye - ym) * t1
                za, zb = prof(t0), prof(t1)
                shade_k = 0.92 + 0.08 * t1
                faces.append(Face([(xa, ya, za), (xb, ya, za), (xb, yb, zb), (xa, yb, zb)],
                                  tint(color, shade_k), kind="slope", outline=False))
            # tile ribs
            x = xa + spacing
            while x < xb - 0.05:
                for i in range(strips):
                    t0, t1 = i / strips, (i + 1) / strips
                    ya, yb = ym + (ye - ym) * t0, ym + (ye - ym) * t1
                    faces.append(Face([(x - 0.03, ya, prof(t0) + 0.012), (x + 0.03, ya, prof(t0) + 0.012),
                                       (x + 0.03, yb, prof(t1) + 0.012), (x - 0.03, yb, prof(t1) + 0.012)],
                                      tile, kind="slope", outline=False, bias=0.6))
                x += spacing
            # fascia at eave
            zk = prof(1.0)
            if sgn > 0:
                faces.append(Face([(xa, ye, zk - 0.16), (xb, ye, zk - 0.16), (xb, ye, zk), (xa, ye, zk)],
                                  tint(color, 0.6), kind="wall"))
            else:
                pass
        # gable ends (+x visible): fill with stepped polygon following profile
        pts = [(xb, ym, zr)]
        for i in range(strips + 1):
            t = i / strips
            pts.append((xb, ym + (y1 + overhang - ym) * t, prof(t)))
        for i in range(strips, -1, -1):
            t = i / strips
            pts.append((xb, ym + (y0 - overhang - ym) * t, prof(t)))
        faces.append(Face(pts, hexc("#e8e0cf"), kind="wall"))
        # ridge cap
        faces += box(xa - 0.05, ym - 0.16, zr - 0.05, xb + 0.05, ym + 0.16, zr + 0.2, tint(color, 1.12))
    return faces


def build_kyoto_machiya(rng) -> Scene:
    s = Scene(name="kyoto-machiya", title="Kyoto Machiya",
              subtitle="Timber lattice townhouse, curved kawara roof, glowing shoji",
              plinth_top=hexc("#b9b2a4"), plinth_side=hexc("#8f887b"), extent=8.2, hero_tod=0.69)
    wood = hexc("#4a3426")
    wood_l = hexc("#6b4c36")
    plaster = hexc("#e9e1cf")
    kawara = hexc("#3b414c")
    s.put(paving(s.extent, s.plinth_top, 0.9), FOUNDATION, "none", shadow=False)
    # stone street strip
    street = [top_quad(-s.extent + 0.3, 4.6, s.extent - 0.3, s.extent - 0.3, 0.0, hexc("#9d968a"))]
    s.put(street, FOUNDATION, "none", shadow=False)

    # ---- main machiya (two storeys) ----
    x0, x1, y0, y1 = -4.6, 1.4, -2.6, 2.2
    found = box(x0 - 0.15, y0 - 0.15, 0.0, x1 + 0.15, y1 + 0.15, 0.35, hexc("#7d766b"), top=hexc("#8d867a"))
    s.put(found, FOUNDATION, "up")
    z0 = 0.35
    z1 = z0 + 2.3  # first floor top
    z2 = z1 + 1.9  # second floor top
    walls: list[Face] = []
    # ground floor: timber lattice (koshi) over dark interior, plaster only at far end
    walls += box(x0, y0, z0, x1, y1, z1, wood, top=wood)
    # +y facade (street front)
    walls.append(wall_quad("y", y1, x0, x1, z0, z1, hexc("#2a211b"), offset=0.01))
    # lattice verticals & horizontals
    for x in np.arange(x0 + 0.18, x1 - 0.05, 0.2):
        walls.append(wall_quad("y", y1, x - 0.035, x + 0.035, z0 + 0.1, z1 - 0.35, wood_l, offset=0.02))
    for z in np.arange(z0 + 0.35, z1 - 0.35, 0.45):
        walls.append(wall_quad("y", y1, x0 + 0.05, x1 - 0.05, z - 0.03, z + 0.03, wood_l, offset=0.022))
    # entrance doorway with noren
    dx0, dx1 = -1.3, -0.2
    walls.append(wall_quad("y", y1, dx0, dx1, z0, z0 + 1.7, hexc("#1b1410"), offset=0.026))
    walls.append(wall_quad("y", y1, dx0 - 0.05, dx1 + 0.05, z0 + 1.25, z0 + 1.72, hexc("#233a5e"), offset=0.03))
    for k in range(3):
        u = dx0 + (dx1 - dx0) * (k + 1) / 4
        walls.append(wall_quad("y", y1, u - 0.012, u + 0.012, z0 + 1.25, z0 + 1.72, hexc("#1a2c48"), offset=0.032))
    # beam above ground floor
    walls.append(wall_quad("y", y1, x0, x1, z1 - 0.32, z1, wood, offset=0.024))
    # +x facade ground floor
    walls.append(wall_quad("x", x1, y0, y1, z0, z1, plaster, offset=0.01))
    for y in np.arange(y0 + 0.1, y1, 1.2):
        walls.append(wall_quad("x", x1, y - 0.06, y + 0.06, z0, z1, wood, offset=0.02))
    walls.append(wall_quad("x", x1, y0, y1, z0, z0 + 0.5, wood, offset=0.02))

    # second floor plaster with shoji windows and timber frame
    walls += box(x0 - 0.05, y0 - 0.05, z1, x1 + 0.05, y1 + 0.05, z2, plaster, top=plaster)
    for (a, b) in [(-4.2, -2.9), (-2.5, -1.2), (-0.8, 0.9)]:
        walls.append(wall_quad("y", y1 + 0.05, a, b, z1 + 0.35, z2 - 0.35, hexc("#f6ecd4"), offset=0.012, glow=0.9))
        # shoji grid
        for u in np.linspace(a, b, 4)[1:-1]:
            walls.append(wall_quad("y", y1 + 0.05, u - 0.02, u + 0.02, z1 + 0.35, z2 - 0.35, wood_l, offset=0.016))
        walls.append(wall_quad("y", y1 + 0.05, a, b, (z1 + z2) / 2 - 0.02, (z1 + z2) / 2 + 0.02, wood_l, offset=0.016))
        walls.append(wall_quad("y", y1 + 0.05, a - 0.06, b + 0.06, z1 + 0.29, z1 + 0.35, wood, offset=0.014))
    # timber posts on second floor
    for x in (x0 - 0.05, -3.0, -1.1, x1 + 0.05):
        walls.append(wall_quad("y", y1 + 0.05, x - 0.07, x + 0.07, z1, z2, wood, offset=0.018))
    walls.append(wall_quad("y", y1 + 0.05, x0 - 0.05, x1 + 0.05, z2 - 0.16, z2, wood, offset=0.018))
    walls.append(wall_quad("y", y1 + 0.05, x0 - 0.05, x1 + 0.05, z1, z1 + 0.14, wood, offset=0.018))
    # +x second floor: small mushiko windows
    for (a, b) in [(-2.1, -1.0), (0.2, 1.3)]:
        walls.append(wall_quad("x", x1 + 0.05, a, b, z1 + 0.55, z2 - 0.45, hexc("#f6ecd4"), offset=0.012, glow=0.85))
        for u in np.linspace(a, b, 5)[1:-1]:
            walls.append(wall_quad("x", x1 + 0.05, u - 0.025, u + 0.025, z1 + 0.55, z2 - 0.45, wood_l, offset=0.016))
    for y in (y0 - 0.05, y1 + 0.05):
        walls.append(wall_quad("x", x1 + 0.05, y - 0.08, y + 0.08, z1, z2, wood, offset=0.018))
    s.put(walls, WALLS, "up", z0=z0, z1=z2)

    roof = curved_roof(x0 - 0.05, y0 - 0.05, x1 + 0.05, y1 + 0.05, z2 + 0.05, z2 + 1.75, kawara,
                       ridge="x", overhang=0.75)
    s.put(roof, ROOF, "down", z0=z2, z1=z2 + 1.95)

    # ---- neighbouring smaller machiya on the right ----
    nx0, nx1, ny0, ny1 = 2.3, 5.6, -3.4, 1.2
    nb = box(nx0 - 0.1, ny0 - 0.1, 0.0, nx1 + 0.1, ny1 + 0.1, 0.3, hexc("#7d766b"))
    s.put(nb, FOUNDATION, "up")
    nz1 = 0.3 + 2.2
    nw = box(nx0, ny0, 0.3, nx1, ny1, nz1, plaster, top=plaster)
    nw.append(wall_quad("y", ny1, nx0, nx1, 0.3, nz1, wood, offset=0.01))
    for x in np.arange(nx0 + 0.2, nx1 - 0.05, 0.2):
        nw.append(wall_quad("y", ny1, x - 0.035, x + 0.035, 0.45, nz1 - 0.3, wood_l, offset=0.02))
    nw.append(wall_quad("y", ny1, nx0 + 1.2, nx0 + 2.1, 0.3, 1.9, hexc("#1b1410"), offset=0.026))
    nw.append(wall_quad("x", nx1, -2.6, -1.4, 1.0, 2.0, hexc("#f6ecd4"), offset=0.012, glow=0.9))
    nw.append(wall_quad("x", nx1, ny0, ny1, 0.3, 0.75, wood, offset=0.012))
    s.put(nw, WALLS, "up", z0=0.3, z1=nz1)
    nroof = curved_roof(nx0, ny0, nx1, ny1, nz1 + 0.05, nz1 + 1.35, kawara, ridge="x", overhang=0.6)
    s.put(nroof, ROOF, "down", z0=nz1, z1=nz1 + 1.5)

    # ---- details: lanterns, plants, stone path ----
    def lantern(cx, cy, z, scale=1.0):
        f = cylinder(cx, cy, z, z + 0.1 * scale, 0.22 * scale, hexc("#2b2622"), seg=12)
        f += cylinder(cx, cy, z + 0.1 * scale, z + 0.62 * scale, 0.2 * scale, hexc("#f4c77a"), seg=14)
        f.append(Face([(cx + 0.2 * scale * math.cos(a), cy + 0.2 * scale * math.sin(a), z + 0.62 * scale)
                       for a in np.linspace(0, 2 * math.pi, 14, endpoint=False)],
                      hexc("#2b2622"), kind="top", outline=False))
        f += cone(cx, cy, z + 0.62 * scale, z + 0.82 * scale, 0.27 * scale, hexc("#2b2622"), seg=12)
        for fc in f:
            if fc.color == hexc("#f4c77a"):
                fc.glow = 1.0
        return f

    for (x, y) in [(-1.7, 2.55), (0.2, 2.55), (3.3, 1.5)]:
        s.put(lantern(x, y, 1.75 if x < 2 else 1.6, 1.0), DETAILS, "fade", shadow=False)
    # standing stone lantern (toro)
    toro = cylinder(6.4, 3.6, 0.0, 0.25, 0.42, hexc("#8d867a"), seg=8)
    toro += cylinder(6.4, 3.6, 0.25, 1.3, 0.13, hexc("#9a938a"), seg=8)
    toro += cylinder(6.4, 3.6, 1.3, 1.75, 0.3, hexc("#f2c98a"), seg=6)
    toro += cone(6.4, 3.6, 1.75, 2.1, 0.5, hexc("#7d766b"), seg=6)
    for fc in toro:
        if fc.color == hexc("#f2c98a"):
            fc.glow = 1.0
    s.put(toro, DETAILS, "up")
    # potted plants & small maple
    for (x, y) in [(-5.2, 2.9), (1.9, 2.2)]:
        pot = cylinder(x, y, 0.0, 0.35, 0.26, hexc("#6e4a36"), seg=12, r_top=0.3)
        pot += cylinder(x, y, 0.35, 1.0, 0.42, hexc("#4c7038"), seg=12, r_top=0.3)
        pot += cone(x, y, 0.9, 1.35, 0.32, hexc("#5b8242"), seg=12)
        s.put(pot, DETAILS, "up")
    maple = cylinder(-6.2, -4.6, 0.0, 1.6, 0.14, hexc("#4a3426"), seg=8)
    maple += cylinder(-6.2, -4.6, 1.3, 2.4, 1.25, hexc("#b8452e"), seg=14, r_top=0.9)
    maple += cone(-6.2, -4.6, 2.3, 3.0, 0.95, hexc("#cf5536"), seg=14)
    s.put(maple, DETAILS, "up")
    # stepping stones
    stones = []
    for i, y in enumerate(np.arange(2.9, 6.6, 0.75)):
        cx = -0.75 + 0.12 * math.sin(i)
        stones.append(top_quad(cx - 0.32, y - 0.25, cx + 0.32, y + 0.25, 0.0, hexc("#8b8478")))
    s.put(stones, FOUNDATION, "none", shadow=False)
    return s


# ------------------------------------------------------------------------------------------
# 3. medieval-keep
# ------------------------------------------------------------------------------------------

def crenellations(x0, y0, x1, y1, z, h, t, color: Color, *, step=0.7) -> list[Face]:
    """Merlons around the parapet of a rectangular tower (only visible sides strictly needed)."""
    faces: list[Face] = []
    # +y side (front)
    x = x0
    while x < x1 - 0.05:
        faces += box(x, y1 - t, z, min(x + step * 0.55, x1), y1, z + h, color)
        x += step
    # +x side
    y = y0
    while y < y1 - t - 0.05:
        faces += box(x1 - t, y, z, x1, min(y + step * 0.55, y1), z + h, color)
        y += step
    # far sides for silhouette
    x = x0
    while x < x1 - 0.05:
        faces += box(x, y0, z, min(x + step * 0.55, x1), y0 + t, z + h, color)
        x += step
    y = y0
    while y < y1 - 0.05:
        faces += box(x0, y, z, x0 + t, min(y + step * 0.55, y1), z + h, color)
        y += step
    return faces


def stone_courses(side, c, u0, u1, z0, z1, color: Color, rng, *, course=0.42, offset=0.01) -> list[Face]:
    faces: list[Face] = []
    z = z0 + course
    row = 0
    while z < z1 - 0.05:
        faces.append(wall_quad(side, c, u0, u1, z - 0.018, z + 0.018, color, offset=offset))
        u = u0 + (0.45 if row % 2 else 0.0) + 0.3
        while u < u1 - 0.1:
            faces.append(wall_quad(side, c, u - 0.015, u + 0.015, z - course + 0.02, z - 0.02, color,
                                   offset=offset))
            u += 0.9
        z += course
        row += 1
    return faces


def build_medieval_keep(rng) -> Scene:
    s = Scene(name="medieval-keep", title="Medieval Keep",
              subtitle="Crenellated stone tower, timber gatehouse, moat and pennant",
              plinth_top=hexc("#7f8f5a"), plinth_side=hexc("#6b6149"), extent=8.6, hero_tod=0.4)
    stone = hexc("#a9a394")
    stone_d = hexc("#8b8578")
    joint = hexc("#8a8478")
    timber = hexc("#6a4a30")
    water = hexc("#3f6f86")

    # grass patches
    grass = []
    for _ in range(40):
        x, y = rng.uniform(-8.2, 8.2, 2)
        if max(abs(x), abs(y)) < 6.3:
            continue
        grass.append(top_quad(x - 0.25, y - 0.12, x + 0.25, y + 0.12, 0.0, hexc("#73864f")))
    s.put(grass, FOUNDATION, "none", shadow=False)

    # moat: square ring, slightly sunken
    m_out, m_in = 6.0, 4.3
    moat = []
    wz = 0.012
    moat.append(top_quad(-m_out, -m_out, m_out, -m_in, wz, water))
    moat.append(top_quad(-m_out, m_in, m_out, m_out, wz, water))
    moat.append(top_quad(-m_out, -m_in, -m_in, m_in, wz, water))
    moat.append(top_quad(m_in, -m_in, m_out, m_in, wz, water))
    # stone edging
    edge = hexc("#8f887a")
    for (a, b, c, d) in [(-m_out - 0.2, -m_out - 0.2, m_out + 0.2, -m_out), (-m_out - 0.2, m_out, m_out + 0.2, m_out + 0.2),
                         (-m_out - 0.2, -m_out, -m_out, m_out), (m_out, -m_out, m_out + 0.2, m_out)]:
        moat.append(top_quad(a, b, c, d, wz + 0.004, edge))
    for (a, b, c, d) in [(-m_in, -m_in, m_in, -m_in + 0.18), (-m_in, m_in - 0.18, m_in, m_in),
                         (-m_in, -m_in, -m_in + 0.18, m_in), (m_in - 0.18, -m_in, m_in, m_in)]:
        moat.append(top_quad(a, b, c, d, wz + 0.004, edge))
    # ripples
    for _ in range(26):
        side = rng.integers(0, 4)
        t = rng.uniform(-m_out + 0.4, m_out - 0.4)
        u = rng.uniform(m_in + 0.3, m_out - 0.3)
        if side == 0:
            x, y = t, u
        elif side == 1:
            x, y = t, -u
        elif side == 2:
            x, y = u, t
        else:
            x, y = -u, t
        ln = rng.uniform(0.3, 0.8)
        moat.append(top_quad(x - ln, y - 0.025, x + ln, y + 0.025, wz + 0.006, hexc("#6f9db0")))
    s.put(moat, FOUNDATION, "none", shadow=False)

    # inner bailey ground
    bailey = [top_quad(-m_in + 0.18, -m_in + 0.18, m_in - 0.18, m_in - 0.18, 0.004, hexc("#9a9272"))]
    s.put(bailey, FOUNDATION, "none", shadow=False)

    # keep
    kx0, kx1, ky0, ky1 = -2.6, 2.0, -2.6, 2.0
    base = box(kx0 - 0.35, ky0 - 0.35, 0.0, kx1 + 0.35, ky1 + 0.35, 0.7, stone_d, top=stone)
    s.put(base, FOUNDATION, "up")
    kz = 7.2
    walls = box(kx0, ky0, 0.7, kx1, ky1, kz, stone, top=stone_d)
    walls += stone_courses("y", ky1, kx0, kx1, 0.7, kz, joint, rng)
    walls += stone_courses("x", kx1, ky0, ky1, 0.7, kz, joint, rng)
    # arrow slits and windows
    slit = hexc("#221f1c")
    for z in (2.4, 4.4):
        for u in (-1.6, -0.3, 1.0):
            walls.append(wall_poly("y", ky1, arch_uv(u - 0.12, u + 0.12, z, z + 0.75, seg=8), slit, offset=0.02))
        for u in (-1.7, -0.3, 1.1):
            walls.append(wall_poly("x", kx1, arch_uv(u - 0.12, u + 0.12, z, z + 0.75, seg=8), slit, offset=0.02))
    for u in (-1.5, 0.9):
        walls.append(wall_quad("y", ky1, u - 0.28, u + 0.28, 5.9, 6.7, hexc("#f0c27a"), offset=0.02, glow=0.9))
        walls.append(wall_quad("x", kx1, u - 0.28, u + 0.28, 5.9, 6.7, hexc("#f0c27a"), offset=0.02, glow=0.9))
    # corbels under parapet
    for u in np.arange(kx0 + 0.2, kx1, 0.45):
        walls.append(wall_quad("y", ky1, u - 0.09, u + 0.09, kz - 0.45, kz - 0.15, stone_d, offset=0.03))
    for u in np.arange(ky0 + 0.2, ky1, 0.45):
        walls.append(wall_quad("x", kx1, u - 0.09, u + 0.09, kz - 0.45, kz - 0.15, stone_d, offset=0.03))
    s.put(walls, WALLS, "up", z0=0.7, z1=kz)

    # parapet + crenellations + roof
    par = box(kx0 - 0.2, ky0 - 0.2, kz, kx1 + 0.2, ky1 + 0.2, kz + 0.35, stone, top=stone_d)
    par += crenellations(kx0 - 0.2, ky0 - 0.2, kx1 + 0.2, ky1 + 0.2, kz + 0.35, 0.55, 0.22, stone, step=0.72)
    s.put(par, ROOF, "up")
    inner_roof = hip_roof(kx0 + 0.3, ky0 + 0.3, kx1 - 0.3, ky1 - 0.3, kz + 0.1, kz + 1.5, hexc("#5b4a52"),
                          overhang=0.0)
    s.put(inner_roof, ROOF, "up")

    # corner turrets
    for (tx, ty) in [(kx1 + 0.2, ky1 + 0.2), (kx0 - 0.2, ky1 + 0.2), (kx1 + 0.2, ky0 - 0.2)]:
        t = cylinder(tx, ty, kz - 1.2, kz + 0.9, 0.62, stone, seg=16)
        for i in range(8):
            a0 = 2 * math.pi * i / 8
            if i % 2 == 0:
                px, py = tx + 0.5 * math.cos(a0), ty + 0.5 * math.sin(a0)
                t += box(px - 0.16, py - 0.16, kz + 0.9, px + 0.16, py + 0.16, kz + 1.3, stone)
        t += cone(tx, ty, kz + 1.0, kz + 2.5, 0.72, hexc("#5a4650"), seg=16)
        s.put(t, ROOF, "up", z0=kz - 1.2, z1=kz + 2.5)

    # pennant pole
    pole = cylinder(-0.3, -0.3, kz + 1.5, kz + 3.6, 0.05, hexc("#3b2e24"), seg=8)
    flag = [Face([(-0.3, -0.25, kz + 3.55), (1.3, -0.25, kz + 3.25), (-0.3, -0.25, kz + 2.95)],
                 hexc("#b8302c"), kind="plain", flat=True)]
    pole += flag
    s.put(pole, DETAILS, "up", shadow=False)

    # timber gatehouse on +y side of keep
    gx0, gx1 = -1.5, 0.9
    gy0, gy1 = ky1 + 0.3, ky1 + 1.9
    gh = box(gx0, gy0, 0.0, gx1, gy1, 2.6, timber, top=hexc("#5a3e28"))
    # plaster infill panels with timber framing on +y
    gh.append(wall_quad("y", gy1, gx0, gx1, 1.3, 2.6, hexc("#ddd2ba"), offset=0.01))
    for x in (gx0, (gx0 + gx1) / 2, gx1):
        gh.append(wall_quad("y", gy1, x - 0.07 if x > gx0 else x, x + 0.07 if x < gx1 else x, 1.3, 2.6, timber,
                            offset=0.02))
    gh.append(wall_quad("y", gy1, gx0, gx1, 1.25, 1.38, timber, offset=0.02))
    gh.append(wall_quad("y", gy1, gx0, gx1, 2.48, 2.6, timber, offset=0.02))
    # gate arch with iron-banded door
    gm = (gx0 + gx1) / 2
    gh.append(wall_poly("y", gy1, arch_uv(gm - 0.55, gm + 0.55, 0.0, 1.0), hexc("#3a2a1e"), offset=0.02))
    for z in (0.35, 0.9):
        gh.append(wall_quad("y", gy1, gm - 0.55, gm + 0.55, z - 0.04, z + 0.04, hexc("#2a2a2c"), offset=0.025))
    # +x side of gatehouse
    gh.append(wall_quad("x", gx1, gy0 + 0.3, gy1 - 0.3, 1.6, 2.2, hexc("#f0c27a"), offset=0.012, glow=0.9))
    s.put(gh, WALLS, "up", z0=0.0, z1=2.6)
    groot = gable_roof(gx0, gy0, gx1, gy1, 2.6, 3.6, hexc("#54434a"), ridge="y", overhang=0.25,
                       gable=hexc("#ddd2ba"))
    s.put(groot, ROOF, "up")

    # drawbridge from gatehouse across moat to outer bank
    bw = 0.75
    bridge = box(gm - bw, gy1, 0.02, gm + bw, m_out + 0.5, 0.2, hexc("#7a5838"), top=hexc("#8c6844"))
    for y in np.arange(gy1 + 0.25, m_out + 0.4, 0.35):
        bridge.append(top_quad(gm - bw, y - 0.025, gm + bw, y + 0.025, 0.2, hexc("#5e4229")))
    s.put(bridge, DETAILS, "fade")
    # chains
    for x in (gm - bw + 0.08, gm + bw - 0.08):
        ch = [Face([(x, gy1 + 0.01, 2.3), (x + 0.03, gy1 + 0.01, 2.3), (x + 0.03, m_out + 0.4, 0.22),
                    (x, m_out + 0.4, 0.22)], hexc("#2e2c2a"), kind="plain", outline=False, bias=0.3)]
        s.put(ch, DETAILS, "fade", shadow=False)

    # outer curtain wall segments with round towers at plinth corners? small wall on far side
    for (x, y) in [(-7.2, 6.9), (7.3, -7.0)]:
        s.put(round_tree(x, y, 0.0, 2.6, 0.9, rng, hexc("#4b6b3a")), DETAILS, "up")
    return s


# ------------------------------------------------------------------------------------------
# 4. gothic-cathedral
# ------------------------------------------------------------------------------------------

def flying_buttress(yw, x, z_low, z_high, reach, pier_w, color: Color) -> list[Face]:
    """Pier beyond the aisle wall y = yw, with an arched flyer rising back to the clerestory."""
    faces: list[Face] = []
    py0, py1 = yw + reach - pier_w, yw + reach
    faces += box(x - pier_w / 2, py0, 0.0, x + pier_w / 2, py1, z_low + 0.4, color)
    # stepped setback and pinnacle
    faces += box(x - pier_w / 2 + 0.06, py0 + 0.06, z_low + 0.4, x + pier_w / 2 - 0.06, py1 - 0.06,
                 z_low + 0.75, tint(color, 0.97))
    faces += box(x - 0.17, py0 + pier_w / 2 - 0.17, z_low + 0.75, x + 0.17, py0 + pier_w / 2 + 0.17,
                 z_low + 1.35, color)
    faces += pyramid(x, py0 + pier_w / 2, z_low + 1.35, z_low + 2.1, 0.2, 0.2, tint(color, 1.04))
    x0, x1 = x - 0.14, x + 0.14
    ay = py0 + 0.08  # outer end at the pier
    by = yw - 0.1  # inner end at the clerestory
    n = 14
    top = []
    bot = []
    for i in range(n + 1):
        t = i / n
        y = ay + (by - ay) * t
        zt = (z_low - 0.05) + (z_high - z_low + 0.05) * t
        # underside: concave arch, springing from the pier and rising to the wall
        zb_ = (z_low - 0.55) + (z_high - 0.25 - (z_low - 0.55)) * t - 0.75 * math.sin(math.pi * t) * 0.6
        zb_ = min(zb_, zt - 0.16)
        top.append((y, zt))
        bot.append((y, zb_))
    shade = tint(color, 0.86)
    for i in range(n):
        (ya, ta), (yb_, tb) = top[i], top[i + 1]
        (yc, bc), (yd, bd) = bot[i], bot[i + 1]
        # +x side of the flyer
        faces.append(Face([(x1, ya, bc), (x1, yb_, bd), (x1, yb_, tb), (x1, ya, ta)], color, kind="wall",
                          outline=False))
        # top surface
        faces.append(Face([(x0, ya, ta), (x0, yb_, tb), (x1, yb_, tb), (x1, ya, ta)], tint(color, 1.06),
                          kind="slope", outline=False))
        # underside
        faces.append(Face([(x0, yc, bc), (x1, yc, bc), (x1, yd, bd), (x0, yd, bd)], shade, kind="plain",
                          outline=False))
    # crisp outlines along the top and the arch
    for i in range(n):
        (ya, ta), (yb_, tb) = top[i], top[i + 1]
        faces.append(Face([(x1, ya, ta - 0.025), (x1, yb_, tb - 0.025), (x1, yb_, tb + 0.01),
                           (x1, ya, ta + 0.01)], tint(color, 0.7), kind="plain", outline=False, bias=0.3))
        (yc, bc), (yd, bd) = bot[i], bot[i + 1]
        faces.append(Face([(x1, yc, bc - 0.01), (x1, yd, bd - 0.01), (x1, yd, bd + 0.025),
                           (x1, yc, bc + 0.025)], tint(color, 0.7), kind="plain", outline=False, bias=0.3))
    return faces


def spire(cx, cy, z0, z1, r, color: Color) -> list[Face]:
    faces = pyramid(cx, cy, z0, z1, r, r, color)
    # crocket ridges: thin lines along edges
    return faces


def build_gothic_cathedral(rng) -> Scene:
    s = Scene(name="gothic-cathedral", title="Gothic Cathedral",
              subtitle="Twin spires, flying buttresses, rose window and vaulted nave",
              plinth_top=hexc("#c9c3b4"), plinth_side=hexc("#9e988a"), extent=9.0, hero_tod=0.62)
    stone = hexc("#d6cfbf")
    stone_d = hexc("#b8b1a1")
    lead = hexc("#56606e")
    glass = hexc("#2f3f78")
    s.put(paving(s.extent, s.plinth_top, 1.3), FOUNDATION, "none", shadow=False)

    # nave runs along x; west front (facade with towers) at +x end.
    nx0, nx1 = -6.2, 2.6
    ny0, ny1 = -2.0, 2.0
    found = box(nx0 - 0.3, ny0 - 0.3, 0.0, nx1 + 2.9, ny1 + 0.3, 0.4, stone_d, top=stone)
    s.put(found, FOUNDATION, "up")
    zb = 0.4
    nave_top = 5.4
    nave = box(nx0, ny0, zb, nx1, ny1, nave_top, stone, top=stone_d)
    # clerestory pointed windows on +y
    for x in np.arange(nx0 + 0.9, nx1 - 0.4, 1.25):
        nave.append(wall_poly("y", ny1, pointed_uv(x - 0.3, x + 0.3, 3.5, 4.4, 0.55), glass, offset=0.012, glow=0.8))
        nave.append(wall_poly("y", ny1, pointed_uv(x - 0.3, x + 0.3, 3.5, 4.4, 0.55), hexc("#c9a24a"), offset=0.014,
                              outline=True))
    s.put(nave, WALLS, "up", z0=zb, z1=nave_top)

    # side aisles (lower) on +y and -y
    aisle_top = 3.0
    for (ay0, ay1) in [(ny1, ny1 + 1.5), (ny0 - 1.5, ny0)]:
        aisle = box(nx0, ay0, zb, nx1, ay1, aisle_top, stone, top=stone_d)
        if ay1 > ny1:
            for x in np.arange(nx0 + 0.9, nx1 - 0.4, 1.25):
                aisle.append(wall_poly("y", ay1, pointed_uv(x - 0.32, x + 0.32, 0.9, 1.9, 0.6), glass,
                                       offset=0.012, glow=0.8))
        # lean-to roof
        if ay1 > ny1:
            aisle.append(Face([(nx0, ay0, aisle_top + 0.9), (nx1, ay0, aisle_top + 0.9), (nx1, ay1 + 0.15, aisle_top),
                               (nx0, ay1 + 0.15, aisle_top)], lead, kind="slope"))
        aisle_el = s.put(aisle, WALLS, "up", z0=zb, z1=aisle_top + 0.9)
        if ay1 > ny1:
            front_aisle = aisle_el

    # nave roof (steep gable, ridge along x)
    roof = gable_roof(nx0, ny0, nx1, ny1, nave_top, nave_top + 2.6, lead, ridge="x", overhang=0.2,
                      gable=stone, thickness=0.12)
    s.put(roof, ROOF, "up", z0=nave_top, z1=nave_top + 2.6)

    # flying buttresses on +y side
    # Buttresses stand in front of the aisle on the +y side; they join the aisle element so the
    # painter order of the long aisle never hides them.
    for x in np.arange(nx0 + 0.9, nx1 - 0.4, 1.25):
        for fc in flying_buttress(ny1 + 1.5, x, aisle_top + 0.9, nave_top - 0.3, 1.35, 0.55, stone):
            fc.bias += 40.0
            front_aisle.faces.append(fc)

    # west front: twin towers at +x end
    tx0, tx1 = nx1, nx1 + 2.3
    tower_top = 9.2
    for (ty0, ty1) in [(ny1 + 1.15, ny1 + 3.45), (ny0 - 3.45, ny0 - 1.15)]:
        tw = box(tx0, ty0, zb, tx1, ty1, tower_top, stone, top=stone_d)
        for z in (3.2, 5.6):
            tw.append(wall_poly("x", tx1, pointed_uv((ty0 + ty1) / 2 - 0.35, (ty0 + ty1) / 2 + 0.35, z, z + 1.0, 0.6),
                                glass, offset=0.012, glow=0.75))
            tw.append(wall_poly("y", ty1, (tx0 + tx1) / 2 - 0.35, (tx0 + tx1) / 2 + 0.35, z, z + 1.0, 0.6 * 0 + z)
                      if False else wall_poly("y", ty1, pointed_uv((tx0 + tx1) / 2 - 0.35, (tx0 + tx1) / 2 + 0.35,
                                                                  z, z + 1.0, 0.6), glass, offset=0.012, glow=0.75))
        # belfry openings near top
        for z in (7.3,):
            tw.append(wall_poly("x", tx1, pointed_uv((ty0 + ty1) / 2 - 0.45, (ty0 + ty1) / 2 + 0.45, z, z + 0.9, 0.6),
                                hexc("#2a2622"), offset=0.012))
            tw.append(wall_poly("y", ty1, pointed_uv((tx0 + tx1) / 2 - 0.45, (tx0 + tx1) / 2 + 0.45, z, z + 0.9, 0.6),
                                hexc("#2a2622"), offset=0.012))
        # string courses
        for z in (2.8, 5.3, 7.0):
            tw.append(wall_quad("x", tx1, ty0, ty1, z, z + 0.1, stone_d, offset=0.012))
            tw.append(wall_quad("y", ty1, tx0, tx1, z, z + 0.1, stone_d, offset=0.012))
        # corner buttresses
        for (bx, by) in [(tx1, ty1)]:
            tw += box(bx - 0.35, by - 0.0, zb, bx + 0.25, by + 0.3, tower_top - 1.2, stone_d)
        s.put(tw, WALLS, "up", z0=zb, z1=tower_top)
        # spire
        cx, cy = (tx0 + tx1) / 2, (ty0 + ty1) / 2
        sp = box(tx0 - 0.1, ty0 - 0.1, tower_top, tx1 + 0.1, ty1 + 0.1, tower_top + 0.3, stone_d)
        # corner pinnacles
        for (px, py) in [(tx1 - 0.15, ty1 - 0.15), (tx1 - 0.15, ty0 + 0.15), (tx0 + 0.15, ty1 - 0.15)]:
            sp += box(px - 0.16, py - 0.16, tower_top + 0.3, px + 0.16, py + 0.16, tower_top + 1.0, stone)
            sp += pyramid(px, py, tower_top + 1.0, tower_top + 1.9, 0.18, 0.18, lead)
        sp += pyramid(cx, cy, tower_top + 0.3, tower_top + 4.6, 1.0, 1.0, lead)
        s.put(sp, ROOF, "up", z0=tower_top, z1=tower_top + 4.6)

    # central west facade between towers
    fx0 = nx1
    facade = box(fx0, ny0 - 0.1, zb, tx1, ny1 + 0.1, nave_top + 0.4, stone, top=stone_d)
    # rose window
    rc_u, rc_v, rr = (ny0 + ny1) / 2, 4.35, 1.0
    facade.append(wall_poly("x", tx1, circle_uv(rc_u, rc_v, rr + 0.14), stone_d, offset=0.012))
    cols = ["#b8323a", "#2d4f9e", "#d8a93a", "#3c7f5a", "#7a3f8f", "#c8642e"]
    for i in range(12):
        a0 = 2 * math.pi * i / 12
        a1 = 2 * math.pi * (i + 1) / 12
        pts = [(rc_u, rc_v)]
        for k in range(5):
            a = a0 + (a1 - a0) * k / 4
            pts.append((rc_u + rr * math.cos(a), rc_v + rr * math.sin(a)))
        facade.append(wall_poly("x", tx1, pts, hexc(cols[i % len(cols)]), offset=0.016, glow=0.85))
    facade.append(wall_poly("x", tx1, circle_uv(rc_u, rc_v, 0.3), hexc("#f1d27a"), offset=0.02, glow=0.9))
    # spokes
    for i in range(12):
        a = 2 * math.pi * (i + 0.5) / 12
        du, dv = math.cos(a), math.sin(a)
        pu, pv = -dv * 0.025, du * 0.025
        facade.append(wall_poly("x", tx1, [(rc_u + pu, rc_v + pv), (rc_u + rr * du + pu, rc_v + rr * dv + pv),
                                                (rc_u + rr * du - pu, rc_v + rr * dv - pv), (rc_u - pu, rc_v - pv)],
                                stone_d, offset=0.022))
    # portal
    facade.append(wall_poly("x", tx1, pointed_uv(rc_u - 0.85, rc_u + 0.85, zb, 2.2, 1.1), stone_d, offset=0.012))
    facade.append(wall_poly("x", tx1, pointed_uv(rc_u - 0.62, rc_u + 0.62, zb, 2.15, 0.85), hexc("#3b2a20"),
                            offset=0.016))
    # gable above facade
    facade.append(wall_poly("x", tx1, [(ny0 - 0.1, nave_top + 0.4), (ny1 + 0.1, nave_top + 0.4),
                                            (rc_u, nave_top + 2.6)], stone, offset=0.012))
    s.put(facade, WALLS, "up", z0=zb, z1=nave_top + 2.6)

    # portal steps
    st = []
    for i in range(3):
        st += box(tx1 + 0.0, rc_u - 1.3, 0.0, tx1 + 0.35 * (3 - i), rc_u + 1.3, 0.13 * (i + 1),
                  stone_d, top=stone)
    s.put(st, FOUNDATION, "up")

    # trees around
    for (x, y, h) in [(-7.6, 6.4, 3.0), (7.4, -6.8, 2.8), (-7.8, -6.0, 2.6)]:
        s.put(round_tree(x, y, 0.0, h, 0.95, rng), DETAILS, "up")
    return s


# ------------------------------------------------------------------------------------------
# 5. modern-skyline
# ------------------------------------------------------------------------------------------

def tower_windows(x0, y0, x1, y1, z0, z1, rng, *, floor_h=0.62, bay=0.55, lit=0.42,
                  glass: Color | None = None, frame: Color | None = None) -> list[Face]:
    glass = hexc("#2c4158") if glass is None else glass
    frame = hexc("#9aa6b2") if frame is None else frame
    faces: list[Face] = []
    z = z0 + 0.25
    while z + floor_h * 0.7 < z1 - 0.1:
        y = y0 + 0.18
        while y + bay * 0.65 < y1 - 0.1:
            on = rng.random() < lit
            col = hexc("#ffd28a") if on else glass
            faces.append(wall_quad("x", x1, y, y + bay * 0.66, z, z + floor_h * 0.66, col, offset=0.012,
                                   glow=0.95 if on else 0.0))
            y += bay
        x = x0 + 0.18
        while x + bay * 0.65 < x1 - 0.1:
            on = rng.random() < lit
            col = hexc("#ffd28a") if on else glass
            faces.append(wall_quad("y", y1, x, x + bay * 0.66, z, z + floor_h * 0.66, col, offset=0.012,
                                   glow=0.95 if on else 0.0))
            x += bay
        # floor slab line
        faces.append(wall_quad("x", x1, y0, y1, z + floor_h * 0.74, z + floor_h * 0.8, frame, offset=0.011))
        faces.append(wall_quad("y", y1, x0, x1, z + floor_h * 0.74, z + floor_h * 0.8, frame, offset=0.011))
        z += floor_h
    return faces


def build_modern_skyline(rng) -> Scene:
    s = Scene(name="modern-skyline", title="Modern Skyline",
              subtitle="Glass-and-steel block, lit offices, rooftop helipad, street trees",
              plinth_top=hexc("#8d9197"), plinth_side=hexc("#5f636a"), extent=8.6, hero_tod=0.8)
    road = hexc("#4a4d53")
    sidewalk = hexc("#a9adb2")
    # streets
    g = []
    g.append(top_quad(-s.extent, 4.4, s.extent, s.extent, 0.004, road))
    g.append(top_quad(4.4, -s.extent, s.extent, 4.4, 0.004, road))
    g.append(top_quad(-s.extent, 4.1, s.extent, 4.4, 0.006, sidewalk))
    g.append(top_quad(4.1, -s.extent, 4.4, 4.1, 0.006, sidewalk))
    # lane markings
    for x in np.arange(-8.0, 8.4, 1.4):
        g.append(top_quad(x, 6.45, x + 0.7, 6.55, 0.008, hexc("#d8d3b0")))
    for y in np.arange(-8.0, 4.0, 1.4):
        g.append(top_quad(6.45, y, 6.55, y + 0.7, 0.008, hexc("#d8d3b0")))
    # crosswalk
    for y in np.arange(4.6, 8.4, 0.45):
        g.append(top_quad(4.6, y, 5.6, y + 0.24, 0.008, hexc("#e4e2da")))
    # plaza paving joints
    k = -8.4
    while k < 4.1:
        g.append(top_quad(k, -8.4, k + 0.03, 4.1, 0.005, hexc("#7f838a")))
        g.append(top_quad(-8.4, k, 4.1, k + 0.03, 0.005, hexc("#7f838a")))
        k += 1.0
    s.put(g, FOUNDATION, "none", shadow=False)

    steel = hexc("#b7c0c9")
    towers = [
        # x0, y0, x1, y1, height, glass colour, lit ratio
        (-3.6, -3.8, -0.6, -0.8, 11.5, hexc("#33506c"), 0.45),
        (-0.2, -6.6, 3.0, -3.6, 8.6, hexc("#3a5874"), 0.4),
        (-7.0, -2.4, -4.4, 0.6, 6.4, hexc("#3d5468"), 0.5),
        (-3.2, 0.0, -0.4, 3.0, 5.0, hexc("#405a70"), 0.5),
        (0.4, -2.8, 3.4, 0.4, 7.2, hexc("#365470"), 0.42),
    ]
    for idx, (x0, y0, x1, y1, h, glass, lit) in enumerate(towers):
        podium_h = 0.9
        body = box(x0 - 0.15, y0 - 0.15, 0.0, x1 + 0.15, y1 + 0.15, podium_h, hexc("#6d737b"), top=hexc("#7b818a"))
        s.put(body, FOUNDATION, "up")
        t = box(x0, y0, podium_h, x1, y1, h, glass, top=hexc("#5b6570"))
        # curtain-wall vertical mullions
        for y in np.arange(y0, y1 + 0.01, 0.55):
            t.append(wall_quad("x", x1, y - 0.025, y + 0.025, podium_h, h, steel, offset=0.01))
        for x in np.arange(x0, x1 + 0.01, 0.55):
            t.append(wall_quad("y", y1, x - 0.025, x + 0.025, podium_h, h, steel, offset=0.01))
        t += tower_windows(x0, y0, x1, y1, podium_h, h, rng, lit=lit)
        # ground floor lobby glow
        t.append(wall_quad("y", y1, x0 + 0.3, x1 - 0.3, 0.05, podium_h - 0.1, hexc("#ffd9a0"), offset=0.012, glow=0.8))
        t.append(wall_quad("x", x1, y0 + 0.3, y1 - 0.3, 0.05, podium_h - 0.1, hexc("#ffd9a0"), offset=0.012, glow=0.8))
        s.put(t, WALLS, "up", z0=podium_h, z1=h)
        # roof parapet & plant
        rp = box(x0 - 0.05, y0 - 0.05, h, x1 + 0.05, y1 + 0.05, h + 0.22, steel, top=hexc("#6a727c"))
        rp.append(top_quad(x0 + 0.1, y0 + 0.1, x1 - 0.1, y1 - 0.1, h + 0.22, hexc("#5d646d")))
        if idx != 0:
            rp += box(x0 + 0.4, y0 + 0.4, h + 0.22, x0 + 1.3, y0 + 1.1, h + 0.75, hexc("#8b939c"))
        if idx == 0:
            # helipad
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            hp = cylinder(cx, cy, h + 0.22, h + 0.3, 1.25, hexc("#4a505a"), seg=36, top=hexc("#555c66"))
            ring = []
            for i in range(36):
                a0 = 2 * math.pi * i / 36
                a1 = 2 * math.pi * (i + 0.6) / 36
                ring.append(top_quad(cx + 1.05 * math.cos(a0) - 0.05, cy + 1.05 * math.sin(a0) - 0.05,
                                     cx + 1.05 * math.cos(a0) + 0.05, cy + 1.05 * math.sin(a0) + 0.05, h + 0.3,
                                     hexc("#f6cf55"), glow=0.55))
                _ = a1
            hp += ring
            zh = h + 0.31
            yellow = hexc("#f2c744")
            hp.append(top_quad(cx - 0.5, cy - 0.55, cx - 0.32, cy + 0.55, zh, yellow, glow=0.55))
            hp.append(top_quad(cx + 0.32, cy - 0.55, cx + 0.5, cy + 0.55, zh, yellow, glow=0.55))
            hp.append(top_quad(cx - 0.32, cy - 0.09, cx + 0.32, cy + 0.09, zh, yellow, glow=0.55))
            rp += hp
        s.put(rp, ROOF, "up")
        if idx == 0:
            # antenna
            ant = cylinder(x0 + 0.45, y0 + 0.45, h + 0.22, h + 2.4, 0.05, hexc("#d0d4d8"), seg=8)
            ant += cylinder(x0 + 0.45, y0 + 0.45, h + 2.3, h + 2.45, 0.1, hexc("#e0403a"), seg=8)
            for fc in ant[-2:]:
                fc.glow = 0.8
            s.put(ant, DETAILS, "up", shadow=False)

    # street trees along sidewalks
    for x in np.arange(-7.4, 3.8, 2.2):
        s.put(round_tree(x, 3.6, 0.0, 2.3, 0.62, rng, hexc("#4f7d40")), DETAILS, "up")
    for y in np.arange(-7.2, 3.0, 2.2):
        s.put(round_tree(3.6, y, 0.0, 2.3, 0.62, rng, hexc("#4f7d40")), DETAILS, "up")
    # street lamps
    for (x, y) in [(-5.0, 4.25), (-0.6, 4.25), (4.25, -1.0), (4.25, -5.4)]:
        lamp = cylinder(x, y, 0.0, 2.4, 0.05, hexc("#2f3338"), seg=8)
        lamp += cylinder(x, y, 2.3, 2.45, 0.16, hexc("#ffe0a0"), seg=10)
        for fc in lamp:
            if fc.color == hexc("#ffe0a0"):
                fc.glow = 1.0
        s.put(lamp, DETAILS, "up", shadow=False)
    return s


# ------------------------------------------------------------------------------------------
# 6. ziggurat-temple
# ------------------------------------------------------------------------------------------

def build_ziggurat_temple(rng) -> Scene:
    s = Scene(name="ziggurat-temple", title="Ziggurat Temple",
              subtitle="Stepped mudbrick pyramid, grand axial staircases, desert plinth",
              plinth_top=hexc("#d8b985"), plinth_side=hexc("#b08f5e"), extent=8.8, hero_tod=0.34)
    brick = hexc("#c69a62")
    brick_d = hexc("#a87c4a")
    mortar = hexc("#a27a4c")
    # sand ripples
    sand = []
    for _i in range(34):
        y = rng.uniform(-8.4, 8.4)
        x = rng.uniform(-8.0, 7.0)
        ln = rng.uniform(0.5, 1.6)
        if abs(x) < 6.0 and abs(y) < 6.0:
            continue
        sand.append(top_quad(x - ln, y - 0.035, x + ln, y + 0.035, 0.004, hexc("#c9a874")))
    s.put(sand, FOUNDATION, "none", shadow=False)

    tiers = [
        (-5.4, -5.0, 5.4, 5.0, 0.0, 1.7),
        (-4.2, -3.9, 4.2, 3.9, 1.7, 3.3),
        (-3.1, -2.9, 3.1, 2.9, 3.3, 4.8),
        (-2.1, -2.0, 2.1, 2.0, 4.8, 6.2),
    ]
    for i, (x0, y0, x1, y1, z0, z1) in enumerate(tiers):
        k = 1.0 - 0.025 * i
        t = box(x0, y0, z0, x1, y1, z1, tint(brick, k), top=tint(brick, 1.08 * k))
        # mudbrick courses
        z = z0 + 0.28
        while z < z1 - 0.05:
            t.append(wall_quad("y", y1, x0, x1, z - 0.015, z + 0.015, mortar, offset=0.01))
            t.append(wall_quad("x", x1, y0, y1, z - 0.015, z + 0.015, mortar, offset=0.01))
            z += 0.28
        # recessed vertical panels (ziggurat buttresses)
        step = 0.95
        u = x0 + 0.35
        while u < x1 - 0.5:
            t.append(wall_quad("y", y1, u, u + 0.42, z0 + 0.12, z1 - 0.12, tint(brick_d, k), offset=0.012))
            u += step
        u = y0 + 0.35
        while u < y1 - 0.5:
            t.append(wall_quad("x", x1, u, u + 0.42, z0 + 0.12, z1 - 0.12, tint(brick_d, k), offset=0.012))
            u += step
        # parapet lip on terrace edge
        t += box(x0, y1 - 0.18, z1, x1, y1, z1 + 0.22, tint(brick, 1.02 * k))
        t += box(x1 - 0.18, y0, z1, x1, y1 - 0.18, z1 + 0.22, tint(brick, 1.02 * k))
        s.put(t, FOUNDATION if i == 0 else WALLS, "up", z0=z0, z1=z1 + 0.22)

    # grand axial staircase on +y face, from ground to top tier
    def stair_y(xa, xb, y_base, z_top, n, run):
        faces: list[Face] = []
        rise = z_top / n
        for i in range(n):
            # i = 0 bottom step
            y_front = y_base + run * (n - i)
            zt = rise * (i + 1)
            faces += box(xa, y_base - 0.01, 0.0, xb, y_front, zt, tint(brick, 0.98), top=tint(brick, 1.1))
        return faces

    top_z = tiers[-1][5]
    s.put(stair_y(-1.1, 1.1, 5.0, top_z, 26, 0.2), WALLS, "up", z0=0.0, z1=top_z)
    # side staircases along the +y face, climbing from the corners toward the centre of tier 2
    def side_stair(sign):
        faces: list[Face] = []
        n = 12
        z_top2 = tiers[1][5]
        rise = z_top2 / n
        run = 0.3
        for i in range(n):
            zt = rise * (i + 1)
            if sign > 0:
                xa = 5.4 - run * (i + 1)
                faces += box(xa, 5.0, 0.0, 5.4, 5.75, zt, tint(brick, 0.97), top=tint(brick, 1.1))
            else:
                xb = -5.4 + run * (i + 1)
                faces += box(-5.4, 5.0, 0.0, xb, 5.75, zt, tint(brick, 0.97), top=tint(brick, 1.1))
        return faces
    s.put(side_stair(1), WALLS, "up", z0=0.0, z1=tiers[1][5])
    s.put(side_stair(-1), WALLS, "up", z0=0.0, z1=tiers[1][5])
    # staircase on +x face
    def stair_x(ya, yb, x_base, z_top, n, run):
        faces: list[Face] = []
        rise = z_top / n
        for i in range(n):
            x_front = x_base + run * (n - i)
            zt = rise * (i + 1)
            faces += box(x_base - 0.01, ya, 0.0, x_front, yb, zt, tint(brick, 0.96), top=tint(brick, 1.08))
        return faces
    s.put(stair_x(-0.9, 0.9, 5.4, tiers[1][5], 12, 0.26), WALLS, "up", z0=0.0, z1=tiers[1][5])

    # summit temple
    sx0, sx1, sy0, sy1 = -1.4, 1.4, -1.3, 1.3
    temple = box(sx0, sy0, top_z, sx1, sy1, top_z + 1.6, hexc("#e2d3b0"), top=hexc("#cdbb96"))
    temple.append(wall_quad("y", sy1, -0.4, 0.4, top_z, top_z + 1.15, hexc("#3a2a1c"), offset=0.012, glow=0.6))
    temple.append(wall_quad("x", sx1, -0.9, -0.45, top_z + 0.7, top_z + 1.2, hexc("#3a2a1c"), offset=0.012))
    temple.append(wall_quad("x", sx1, 0.45, 0.9, top_z + 0.7, top_z + 1.2, hexc("#3a2a1c"), offset=0.012))
    for u in np.arange(sx0 + 0.2, sx1, 0.4):
        temple.append(wall_quad("y", sy1, u - 0.05, u + 0.05, top_z + 1.38, top_z + 1.6, hexc("#3f6f9e"), offset=0.012))
        temple.append(wall_quad("x", sx1, u - 0.05 + (sy0 - sx0), u + 0.05 + (sy0 - sx0), top_z + 1.38, top_z + 1.6,
                                hexc("#3f6f9e"), offset=0.012))
    s.put(temple, ROOF, "up", z0=top_z, z1=top_z + 1.6)
    troof = box(sx0 - 0.15, sy0 - 0.15, top_z + 1.6, sx1 + 0.15, sy1 + 0.15, top_z + 1.8, hexc("#cdbb96"))
    s.put(troof, ROOF, "up")

    # palms and braziers
    def palm(cx, cy, h):
        f = cylinder(cx, cy, 0.0, h, 0.13, hexc("#8a6840"), seg=8, r_top=0.09)
        leaf = hexc("#4f7a3a")
        for k in range(7):
            a = 2 * math.pi * k / 7 + 0.3
            ex, ey = cx + 1.1 * math.cos(a), cy + 1.1 * math.sin(a)
            px, py = -math.sin(a) * 0.16, math.cos(a) * 0.16
            f.append(Face([(cx + px, cy + py, h), (cx - px, cy - py, h), (ex - px * 0.3, ey - py * 0.3, h - 0.45),
                           (ex + px * 0.3, ey + py * 0.3, h - 0.45)], leaf if k % 2 else tint(leaf, 0.85),
                          kind="plain", outline=False, bias=0.2))
        return f
    for (x, y, h) in [(-7.0, 6.6, 3.0), (7.0, -6.8, 3.3), (-7.2, -6.4, 2.7), (6.6, 7.0, 2.8)]:
        s.put(palm(x, y, h), DETAILS, "up")
    for (x, y) in [(-2.0, 5.0 + 26 * 0.2 + 0.5), (2.0, 5.0 + 26 * 0.2 + 0.5)]:
        b = box(x - 0.28, y - 0.28, 0.0, x + 0.28, y + 0.28, 0.9, brick_d)
        b += cylinder(x, y, 0.9, 1.05, 0.36, hexc("#5a4636"), seg=12)
        flame = cone(x, y, 1.05, 1.7, 0.24, hexc("#ffb347"), seg=10)
        for fc in flame:
            fc.glow = 1.0
            fc.flat = True
        b += flame
        s.put(b, DETAILS, "up")
    return s


# ------------------------------------------------------------------------------------------
# registry
# ------------------------------------------------------------------------------------------

_BUILDERS = {
    "roman-basilica": build_roman_basilica,
    "kyoto-machiya": build_kyoto_machiya,
    "medieval-keep": build_medieval_keep,
    "gothic-cathedral": build_gothic_cathedral,
    "modern-skyline": build_modern_skyline,
    "ziggurat-temple": build_ziggurat_temple,
}

PRESET_INFO = {
    name: {"title": fn(np.random.default_rng(0)).title, "subtitle": fn(np.random.default_rng(0)).subtitle}
    for name, fn in _BUILDERS.items()
}


def get_preset(name: str) -> str:
    key = name.strip().lower().replace("_", "-")
    if key not in _BUILDERS:
        raise ValueError("unknown preset " + repr(name) + "; choose from " + ", ".join(PRESET_NAMES))
    return key


def build_scene(preset: str = "roman-basilica", seed: int | None = None) -> Scene:
    key = get_preset(preset)
    rng = np.random.default_rng(0 if seed is None else int(seed))
    return _BUILDERS[key](rng)
