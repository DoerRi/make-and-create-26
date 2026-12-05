"""Winter-/Weihnachtsdekor: durchbrochenes Schneeflocken-Raster (wie bei den Referenzbildern),
Pflanzen-Plakette mit Gravurtext, Grifflöcher, Schneepunkte.

Alle Koordinaten in der Aussenansicht (u rechts, v oben) des jeweiligen Panels.
cuts = durchgeschnitten (rot), scores = Linien-Gravur (blau), engraves = Flächen-Gravur (schwarz).
"""
import math
import random
from shapely.geometry import Polygon, Point, LineString, box as sbox
from shapely.ops import unary_union
from shapely import affinity

WEB = 3.5   # Mindeststeg zwischen zwei Durchbrüchen (mm)


# ------------------------------------------------------------------ Motive
def snowflake(cx, cy, R, rot=0.0, w=None):
    w = w or max(1.8, R * 0.17)
    arm = sbox(0, -w / 2, R, w / 2)
    br = []
    for frac, L in ((0.45, 0.24), (0.72, 0.16)):
        for sgn in (1, -1):
            b = affinity.rotate(sbox(0, -w * 0.45, L * R, w * 0.45), sgn * 60, origin=(0, 0))
            br.append(affinity.translate(b, frac * R, 0))
    arm = unary_union([arm] + br)
    hexa = Polygon([(w * 1.5 * math.cos(math.radians(60 * k)), w * 1.5 * math.sin(math.radians(60 * k))) for k in range(6)])
    f = unary_union([affinity.rotate(arm, rot + 60 * k, origin=(0, 0)) for k in range(6)] + [hexa])
    return affinity.translate(f, cx, cy)


def star5(cx, cy, R, ratio=0.42, rot=90.0):
    pts = []
    for k in range(10):
        r = R if k % 2 == 0 else R * ratio
        a = math.radians(rot + 36 * k)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return Polygon(pts)


def pine(cx, base, h, w):
    th, tw = 0.12 * h, 0.14 * w
    us = h - th
    parts = [sbox(cx - tw / 2, base, cx + tw / 2, base + th + 1)]
    for y0f, y1f, hwf in ((0.0, 0.46, 0.5), (0.27, 0.74, 0.38), (0.53, 1.0, 0.26)):
        y0, y1, hw = base + th + y0f * us, base + th + y1f * us, hwf * w
        parts.append(Polygon([(cx - hw, y0), (cx + hw, y0), (cx, y1)]))
    return unary_union(parts)


def stadium(cx, cy, length, width, n=32):
    r = width / 2
    half = max(0.0, length / 2 - r)
    return LineString([(cx - half, cy), (cx + half, cy)]).buffer(r, n)


def text_geom(text, font_path, max_w, max_h):
    from matplotlib.textpath import TextPath
    from matplotlib.font_manager import FontProperties
    fp = FontProperties(fname=font_path) if font_path else FontProperties(family="DejaVu Serif", weight="bold", style="italic")
    path = TextPath((0, 0), text, size=10, prop=fp)
    g = Polygon()
    for ring in path.to_polygons(closed_only=True):
        if len(ring) >= 3:
            g = g.symmetric_difference(Polygon(ring).buffer(0))
    x0, y0, x1, y1 = g.bounds
    s = min(max_w / (x1 - x0), max_h / (y1 - y0))
    g = affinity.scale(g, s, s, origin=(x0, y0))
    x0, y0, x1, y1 = g.bounds
    return affinity.translate(g, -(x0 + x1) / 2, -(y0 + y1) / 2)


# ------------------------------------------------------------------ Raster
def lattice(safe, avoid, R, d, rot=0.0, hex_rows=True):
    """Sechseck-Raster aus Schneeflocken; nur Flocken, die komplett in 'safe' liegen und 'avoid' nicht berühren."""
    x0, y0, x1, y1 = safe.bounds
    dy = d * math.sqrt(3) / 2
    rows = int((y1 - y0 - 2 * R + 1e-6) // dy) + 1
    cols = int((x1 - x0 - 2 * R) // d) + 2
    used_h = (rows - 1) * dy
    base_y = (y0 + y1) / 2 - used_h / 2
    cxm = (x0 + x1) / 2
    flakes = []
    for r in range(rows):
        cy = base_y + r * dy
        off = (d / 2) if (r % 2 and hex_rows) else 0
        for c in range(-cols, cols + 1):
            cx = cxm + c * d + off
            fl = snowflake(cx, cy, R, rot)
            if safe.contains(fl) and (avoid is None or fl.buffer(WEB / 2).disjoint(avoid)):
                flakes.append(fl)
    return flakes


def triangle_dots(flakes, d, R):
    """Kleine runde Löcher im Schwerpunkt dreier benachbarter Flocken (nur wenn Steg >= WEB bleibt)."""
    dots = []
    r = d / math.sqrt(3) - R - WEB
    if r < 1.0:
        return dots
    cents = [f.centroid for f in flakes]
    seen = set()
    for i, a in enumerate(cents):
        for j in range(i + 1, len(cents)):
            b = cents[j]
            if a.distance(b) > d * 1.05:
                continue
            for k in range(j + 1, len(cents)):
                c = cents[k]
                if a.distance(c) > d * 1.05 or b.distance(c) > d * 1.05:
                    continue
                gx, gy = (a.x + b.x + c.x) / 3, (a.y + b.y + c.y) / 3
                key = (round(gx, 1), round(gy, 1))
                if key not in seen:
                    seen.add(key)
                    dots.append(Point(gx, gy).buffer(min(r, 2.0), 16))
    return dots


def wall_flake(safe_h, gap=7.0, rows=3):
    """Flockenradius so, dass genau 'rows' Reihen in die Dekorhöhe passen."""
    k = (rows - 1) * math.sqrt(3) / 2
    R = (safe_h - k * gap) / (2 + 2 * k)
    return R, 2 * R + gap


# ------------------------------------------------------------------ Panels
def _finish(panel, cuts):
    cuts = [c for c in cuts if not c.is_empty]
    panel.cuts = cuts
    panel.cut = panel.view_poly.difference(unary_union(cuts)) if cuts else panel.view_poly
    if panel.cut.geom_type != "Polygon":
        raise RuntimeError(f"Teil {panel.name}: Durchbrüche erzeugen lose Teile")


def decorate(panels, p):
    t = p.thickness
    Hl = p.wall_h
    ov, dx, dy = p.rail_overlap, p.inset_x, p.inset_y
    m = t + 6.0                                  # Rahmen an den senkrechten Nasen (Wand-Koordinaten)
    ih = p.inner_h

    for name in ("bottom", "rail_a", "rail_b", "rail_c"):
        _finish(panels[name], [])

    # ------------------------------- Deckel (Koordinaten zuerst global, dann in die lokale Ansicht verschoben)
    lid = panels["lid"]
    OL, OW = p.outer_l, p.outer_w
    ox, oy = lid.offset
    slot_len, slot_w = p.slot_len_ratio * OL, p.slot_w_ratio * OW
    slot = stadium(OL / 2, OW / 2, slot_len, slot_w)
    ring = slot.buffer(4.5, 32).exterior
    sx0, sx1 = OL / 2 - slot_len / 2, OL / 2 + slot_len / 2
    grip = affinity.rotate(stadium(0, 0, 24.0, 7.0), 90, origin=(0, 0))
    grips = [affinity.translate(grip, (sx0 + dx + t + ov) / 2, OW / 2), affinity.translate(grip, (sx1 + OL) / 2, OW / 2)]
    x_lo, x_hi = dx + t + ov + 4.0, OL - 4.0     # sichtbarer Bereich = Öffnung der Leiste B
    y_lo, y_hi = dy + t + ov + 4.0, OW - dy - t - ov - 4.0
    sy0, sy1 = slot.bounds[1], slot.bounds[3]
    avoid = unary_union([slot.buffer(5.8)] + [g.buffer(WEB) for g in grips])
    flakes, dots = [], []
    for band in (sbox(x_lo, y_lo, x_hi, sy0 - 6.0), sbox(x_lo, sy1 + 6.0, x_hi, y_hi)):
        bh = band.bounds[3] - band.bounds[1]
        R = min(11.0, (bh - WEB) / 2)
        d = 2 * R + 7.0
        fl = lattice(band, avoid, R, d)
        flakes += fl
        dots += [x for x in triangle_dots(fl, d, R) if band.contains(x)]
    sh = lambda g: affinity.translate(g, -ox, -oy)
    lid.scores = [sh(ring)]
    _finish(lid, [sh(g) for g in [slot] + grips + flakes + dots])

    # ------------------------------- lange Wände
    for name in ("front", "back"):
        w = panels[name]
        U = w.U
        mx = dx + t + 6.0                         # Schlitze der kurzen Wände sitzen bei x = dx..dx+t
        zlo, zhi = t + 5.0, Hl - 5.0              # über den Bodennasen, unter Leiste A
        safe = sbox(mx, zlo, U - mx, zhi)
        zc = (zlo + zhi) / 2
        plaque = None
        if name == "front" and p.text.strip():
            pw, ph = min(0.52 * U, 150.0), min(zhi - zlo - 6.0, 34.0)
            plaque = sbox(U / 2 - pw / 2, zc - ph / 2, U / 2 + pw / 2, zc + ph / 2)
        R, d = wall_flake(zhi - zlo)
        avoid_w = plaque.buffer(WEB) if plaque else None
        flakes = lattice(safe, avoid_w, R, d)
        dots = [x for x in triangle_dots(flakes, d, R)
                if safe.contains(x) and (avoid_w is None or x.buffer(WEB / 2).disjoint(avoid_w))]
        if plaque is not None:
            w.scores = [plaque.buffer(1.5, join_style=1).exterior]
            tg = text_geom(p.text, p.font, plaque.bounds[2] - plaque.bounds[0] - 14, (plaque.bounds[3] - plaque.bounds[1]) * 0.55)
            w.engraves = [affinity.translate(tg, U / 2, zc)]
        _finish(w, flakes + dots)

    # ------------------------------- kurze Wände
    for name in ("left", "right"):
        w = panels[name]
        zlo, zhi = t + 5.0, Hl - 5.0              # über der Bodennase, unter Leiste A
        safe = sbox(m, zlo, w.U - m, zhi)
        R, d = wall_flake(zhi - zlo)
        flakes = lattice(safe, None, R, d)
        dots = [x for x in triangle_dots(flakes, d, R) if safe.contains(x)]
        _finish(w, flakes + dots)
