"""Teile der Box mit wenigen Nasen (Zapfen) und Schiebedeckel.

Koordinaten (mm): x = Länge, y = Breite, z = Höhe; Ursprung = untere vordere linke Aussenecke.
Türseite (Deckel wird nach +x herausgezogen) = rechte Kurzwand.

Aufbau von unten nach oben:
  bottom  z 0..t                      Bodenplatte (volle Aussenfläche)
  Wände   z t..wall_h                 lange Wände front/back, kurze Wände left/right
  rail_a  Leiste A (Auflage des Deckels, U-Form, zur Tür offen)
  rail_c  Abstandsleiste C (schmal, bildet den Kanal; trägt Mulden für die Rastnasen)
  rail_b  Leiste B (hält den Deckel nach oben, wie A)
  lid     Deckel, gleitet in Kanal C; Federarme mit Rastnasen an beiden Seiten

Nasen: Jede Kante ist ein Balken (t x t Querschnitt), der in Segmente geteilt wird; ein Segment gehört
einem der beiden Nachbarteile. Teile sind zunächst volle Rechtecke ihrer Ebene, von denen die Segmente
der Nachbarn abgezogen werden -> die Nasen passen per Konstruktion exakt.
"""
import math
from dataclasses import dataclass, field
from shapely.geometry import box as sbox, Polygon
from shapely.ops import unary_union
from shapely import affinity

NAMES = ["bottom", "front", "back", "left", "right", "rail_a", "rail_c", "rail_b", "lid"]
FLIP_U = {"back", "left"}   # Aussenansicht ist an dieser Achse gespiegelt


def plane_axes(axis):
    return [i for i in range(3) if i != axis]


@dataclass
class Seg:
    bar: str
    i: int
    n: int
    axis: int
    lo: tuple
    hi: tuple
    owner: str
    other: str
    tab: bool = False      # True = Nase (Zapfen), False = Gegenstück


@dataclass
class Corner:
    lo: tuple
    hi: tuple
    owner: str
    adjacent: tuple


@dataclass
class Panel:
    name: str
    axis: int
    lo: float
    hi: float
    U: float
    V: float
    flip: bool
    view_poly: Polygon                      # lokale Aussenansicht (u rechts, v oben), Ursprung (0,0)
    offset: tuple = (0.0, 0.0)              # Lage der lokalen Ansicht in den Ebenenkoordinaten
    cuts: list = field(default_factory=list)
    scores: list = field(default_factory=list)
    engraves: list = field(default_factory=list)
    cut: Polygon = None                     # Endkontur (lokale Ansicht) inkl. Durchbrüchen

    def native(self, poly=None):
        poly = self.cut if poly is None else poly
        if self.flip:
            poly = affinity.scale(poly, xfact=-1, yfact=1, origin=(self.U / 2, 0))
        return affinity.translate(poly, *self.offset)

    def sim_poly(self):
        """Kontur ohne Rastnasen (für die Gleit-Simulation)."""
        return self.native(self.cut.intersection(sbox(0, 0, self.U, self.V)))


def _proj(lo, hi, axis):
    a, b = plane_axes(axis)
    return sbox(lo[a], lo[b], hi[a], hi[b])


def cap(u0, v0, chord, h, sign, n=17):
    """Kreissegment: Basis auf v=v0 (Breite chord), Scheitel bei v0 + sign*h."""
    R = (chord ** 2 / 4 + h ** 2) / (2 * h)
    pts = [(u0 - chord / 2, v0)]
    for k in range(n):
        x = -chord / 2 + chord * k / (n - 1)
        pts.append((u0 + x, v0 + sign * (math.sqrt(max(R * R - x * x, 0.0)) - (R - h))))
    pts.append((u0 + chord / 2, v0))
    return Polygon(pts).buffer(0)


def lid_geometry(p, U, V):
    """-> (Deckelkontur lokal, Liste der Rastnasen-Mitten u, Mulden-Tiefe)."""
    a0, La, aw, sw = 4.0, p.arm_len, p.arm_w, p.slit_w
    poly = sbox(0, 0, U, V)
    if p.snap <= 0:
        return poly, [], 0.0
    u_b = a0 + 5.0
    bumps, slits = [], []
    for side in (0, 1):
        slit = unary_union([sbox(a0 - sw, aw, a0 + La, aw + sw), sbox(a0 - sw, -1.0, a0, aw + sw)])
        bump = cap(u_b, 0.0, 6.0, p.snap, -1)
        if side:
            slit = affinity.scale(slit, yfact=-1, origin=(0, V / 2))
            bump = affinity.scale(bump, yfact=-1, origin=(0, V / 2))
        slits.append(slit)
        bumps.append(bump)
    poly = unary_union([poly] + bumps).difference(unary_union(slits))
    return poly, [u_b], p.snap - p.lid_play_y + 0.1


def tab_bar(segs, name, axis, s0, s1, fixed, rest, tab, k, tw, t):
    """Balken mit k Nasen (Besitzer 'tab') in gleichmässigen Lücken (Besitzer 'rest')."""
    L = s1 - s0
    tw = max(2 * t, min(tw, (L - (k + 1) * 1.5 * t) / k))
    g = (L - k * tw) / (k + 1)
    cuts = [s0]
    for _ in range(k):
        cuts += [cuts[-1] + g, cuts[-1] + g + tw]
    cuts.append(s1)
    n = len(cuts) - 1
    for i in range(n):
        lo, hi = [0.0] * 3, [0.0] * 3
        lo[axis], hi[axis] = cuts[i], cuts[i + 1]
        for ax, (l, h) in fixed.items():
            lo[ax], hi[ax] = l, h
        owner, other = (tab, rest) if i % 2 else (rest, tab)
        segs.append(Seg(name, i, n, axis, tuple(lo), tuple(hi), owner, other, tab=bool(i % 2)))


def rail_polys(p, OL, OW):
    """Führungsleisten A/C (in Boxkoordinaten) und Deckel (lokal) für eine Box der Aussenmasse OL x OW.
    -> (A, C, lid_poly, lid_offset, (lidU, lidV))"""
    t, ov, dx, dy = p.thickness, p.rail_overlap, p.inset_x, p.inset_y
    A = sbox(0, 0, OL, OW).difference(sbox(dx + t + ov, dy + t + ov, OL + 1, OW - dy - t - ov))
    ox, oy = dx + t + p.lid_play_x, dy + t + p.lid_play_y
    U, V = OL - ox, OW - 2 * oy
    lid_poly, ubs, depth = lid_geometry(p, U, V)
    holes = [sbox(dx + t, dy + t, OL + 1, OW - dy - t)]
    for ub in ubs:
        xb = ox + ub
        holes += [cap(xb, dy + t, 8.0, depth, -1), cap(xb, OW - dy - t, 8.0, depth, +1)]
    C = sbox(0, 0, OL, OW).difference(unary_union(holes))
    return A, C, lid_poly, (ox, oy), (U, V)


def build_panels(p):
    """-> (panels{name:Panel}, segs, corners)"""
    t = p.thickness
    OL, OW = p.outer_l, p.outer_w
    Hl = p.wall_h
    ov, dx, dy = p.rail_overlap, p.inset_x, p.inset_y
    segs, corners = [], []

    # senkrechte Ecken: eine mittige Nase der kurzen Wand steckt in einem geschlossenen Schlitz der langen Wand
    for xn, xr in (("left", (dx, dx + t)), ("right", (OL - dx - t, OL - dx))):
        for yn, yr in (("front", (dy, dy + t)), ("back", (OW - dy - t, OW - dy))):
            tab_bar(segs, f"{yn}-{xn}", 2, t, Hl, {0: xr, 1: yr}, yn, xn, 1, p.tab_w_v, t)
            corners.append(Corner((xr[0], yr[0], 0), (xr[1], yr[1], t), "bottom", (xn, yn)))
    # Boden: Nasen der langen Wände in geschlossenen Löchern der Bodenplatte (fertiger Wandring wird von oben aufgesetzt)
    tab_bar(segs, "bottom-front", 0, 0, OL, {1: (dy, dy + t), 2: (0, t)}, "bottom", "front", p.tabs_long, p.tab_w_b, t)
    tab_bar(segs, "bottom-back", 0, 0, OL, {1: (OW - dy - t, OW - dy), 2: (0, t)}, "bottom", "back", p.tabs_long, p.tab_w_b, t)
    # Boden: Nasen der kurzen Wände ebenso
    tab_bar(segs, "bottom-left", 1, dy + t, OW - dy - t, {0: (dx, dx + t), 2: (0, t)}, "bottom", "left", p.tabs_short, p.tab_w_b, t)
    tab_bar(segs, "bottom-right", 1, dy + t, OW - dy - t, {0: (OL - dx - t, OL - dx), 2: (0, t)}, "bottom", "right", p.tabs_short, p.tab_w_b, t)

    # Oben: Nasen der langen Wände stecken in (geschlossenen) Schlitzen der Leiste A; Nasenende bündig mit A,
    # Leiste C deckt sie ab -> von aussen unsichtbar
    tab_bar(segs, "top-front", 0, 0, OL, {1: (dy, dy + t), 2: (Hl, Hl + t)}, "rail_a", "front", p.tabs_top, p.tab_w_top, t)
    tab_bar(segs, "top-back", 0, 0, OL, {1: (OW - dy - t, OW - dy), 2: (Hl, Hl + t)}, "rail_a", "back", p.tabs_top, p.tab_w_top, t)

    subs = {n: [] for n in NAMES}
    for s in segs:
        subs[s.other].append((s.lo, s.hi))
        if p.fit > 0:
            h = p.fit / 2
            ax = s.axis
            if s.i > 0:
                hi = list(s.hi); hi[ax] = s.lo[ax] + h
                subs[s.owner].append((s.lo, tuple(hi)))
            if s.i < s.n - 1:
                lo = list(s.lo); lo[ax] = s.hi[ax] - h
                subs[s.owner].append((tuple(lo), s.hi))
    for c in corners:
        for w in c.adjacent:
            subs[w].append((c.lo, c.hi))

    spec = {   # axis, lo, hi, Basis (u0, v0, u1, v1) in globalen Ebenenkoordinaten
        "bottom": (2, 0, t, (0, 0, OL, OW)),
        "front": (1, dy, dy + t, (0, 0, OL, Hl + t)),
        "back": (1, OW - dy - t, OW - dy, (0, 0, OL, Hl + t)),
        "left": (0, dx, dx + t, (dy, 0, OW - dy, Hl)),
        "right": (0, OL - dx - t, OL - dx, (dy, 0, OW - dy, Hl + t)),
        "rail_a": (2, Hl, Hl + t, (0, 0, OL, OW)),
        "rail_c": (2, Hl + t, Hl + 2 * t, (0, 0, OL, OW)),
        "rail_b": (2, Hl + 2 * t, Hl + 3 * t, (0, 0, OL, OW)),
    }
    panels = {}
    for name, (axis, lo, hi, (u0, v0, u1, v1)) in spec.items():
        poly = sbox(u0, v0, u1, v1)
        if subs[name]:
            poly = poly.difference(unary_union([_proj(a, b, axis) for a, b in subs[name]]))
        if name == "right":   # Türwand: erhöhter Mittelteil trägt den Deckel, seitlich Platz für Leisten A
            poly = poly.difference(unary_union([sbox(dy, Hl, dy + t + ov, Hl + t),
                                                sbox(OW - dy - t - ov, Hl, OW - dy, Hl + t)]))
        if name in ("rail_a", "rail_b"):
            poly = rail_polys(p, OL, OW)[0]
            if name == "rail_a" and subs[name]:
                poly = poly.difference(unary_union([_proj(a, b, axis) for a, b in subs[name]]))
        if name in ("left", "right") and p.nose_h > 0:   # gewölbte Nasenenden ausserhalb der langen Wand
            h = p.nose_h
            for sg in segs:
                if sg.axis == 2 and sg.owner == name and sg.other in ("front", "back"):
                    zc, tw = (sg.lo[2] + sg.hi[2]) / 2, sg.hi[2] - sg.lo[2]
                    front = sg.other == "front"
                    c = cap(zc, dy if front else OW - dy, tw, h, -1 if front else +1)
                    poly = poly.union(affinity.affine_transform(c, [0, 1, 1, 0, 0, 0]))   # (z,y) -> (y,z)
        if name == "rail_c":
            poly = rail_polys(p, OL, OW)[1]
        if poly.geom_type != "Polygon":
            raise RuntimeError(f"Teil {name} zerfällt in {len(getattr(poly, 'geoms', []))} Teile")
        U, V = u1 - u0, v1 - v0
        poly = affinity.translate(poly, -u0, -v0)
        flip = name in FLIP_U
        if flip:
            poly = affinity.scale(poly, xfact=-1, yfact=1, origin=(U / 2, 0))
        panels[name] = Panel(name, axis, lo, hi, U, V, flip, poly, offset=(u0, v0))

    # Deckel (liegt im Kanal von C, Oberkante bündig mit Unterkante B)
    _, _, lid_poly, (ox, oy), (U, V) = rail_polys(p, OL, OW)
    panels["lid"] = Panel("lid", 2, Hl + t, Hl + t + p.lid_t, U, V, False, lid_poly, offset=(ox, oy))
    return panels, segs, corners
