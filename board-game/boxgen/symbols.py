"""Simple, laser-engravable emblems for the seven Diplomacy powers.
Every function returns a shapely geometry centred on (0,0), about 10 x 10 mm (fills = engraved)."""
import math

from shapely.affinity import rotate, scale, translate
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union


def star(R=5.0, r=2.0, n=5, rot=90):
    pts = []
    for i in range(2 * n):
        a = math.radians(rot + i * 180 / n)
        rr = R if i % 2 == 0 else r
        pts.append((rr * math.cos(a), rr * math.sin(a)))
    return Polygon(pts)


def lens(a, b):
    """pointed oval, half-width a, half-height b"""
    R = (a * a + b * b) / (2 * a)
    return Point(-(R - a), 0).buffer(R, 24).intersection(Point(R - a, 0).buffer(R, 24))


def austria():          # Austrian shield: red-white-red
    sh = Polygon([(-3.7, 4.4), (3.7, 4.4), (3.7, 0.4), (2.7, -1.9), (0, -4.6), (-2.7, -1.9), (-3.7, 0.4)])
    bands = unary_union([box(-5, 1.55, 5, 5), box(-5, -5, 5, -1.45)])
    return unary_union([sh.intersection(bands), sh.boundary.buffer(0.35)])


def england():          # Tudor rose
    petals = unary_union([Point(2.75 * math.cos(math.radians(90 + 72 * k)),
                                2.75 * math.sin(math.radians(90 + 72 * k))).buffer(2.0, 20) for k in range(5)])
    return unary_union([petals.difference(Point(0, 0).buffer(1.25, 20)), Point(0, 0).buffer(0.55, 12)])


def france():           # fleur-de-lis
    c = translate(lens(1.45, 3.6), 0, 1.5)
    side = [translate(rotate(lens(1.25, 3.0), a, origin=(0, 0)), 2.4 * s, 0.7) for a, s in ((58, -1), (-58, 1))]
    band = box(-2.7, -1.5, 2.7, -0.6)
    foot = translate(lens(0.95, 1.7), 0, -2.9)
    return unary_union([c] + side + [band, foot]).buffer(0.05)


def germany():          # Iron cross
    arm = Polygon([(-1.2, 0), (-2.4, 4.6), (2.4, 4.6), (1.2, 0)])
    cross = unary_union([rotate(arm, a, origin=(0, 0)) for a in (0, 90, 180, 270)] + [box(-1.4, -1.4, 1.4, 1.4)])
    return cross


def italy():            # star of Italy
    return star(5.0, 2.1)


def russia():           # imperial crown
    base = box(-4, -3.2, 4, -1.5)
    body = Polygon([(-4, -1.5), (-4, 2.2), (-2, 0.3), (0, 3.0), (2, 0.3), (4, 2.2), (4, -1.5)])
    balls = [Point(-4, 2.8).buffer(0.8, 12), Point(0, 3.8).buffer(0.8, 12), Point(4, 2.8).buffer(0.8, 12)]
    return unary_union([base, body] + balls)


def turkey():           # crescent and star
    cres = Point(-0.6, 0).buffer(4.4, 32).difference(Point(0.9, 0).buffer(3.6, 32))
    st = translate(star(1.9, 0.8), 2.6, 0)
    return unary_union([cres, st])


POWERS = ["Austria", "England", "France", "Germany", "Italy", "Russia", "Turkey"]
FUNCS = {"Austria": austria, "England": england, "France": france, "Germany": germany, "Italy": italy,
         "Russia": russia, "Turkey": turkey}


def symbol(power, size=10.0):
    g = FUNCS[power]()
    b = g.bounds
    k = size / max(b[2] - b[0], b[3] - b[1])
    g = scale(g, k, k, origin=(0, 0))
    b = g.bounds
    return translate(g, -(b[0] + b[2]) / 2, -(b[1] + b[3]) / 2)


def waves(width=9.0, rows=3, pitch=2.6, amp=0.7, lam=3.6, line=0.32):
    out = []
    for r in range(rows):
        y = (r - (rows - 1) / 2) * pitch
        pts = [(x, y + amp * math.sin(2 * math.pi * x / lam)) for x in [i * 0.25 for i in range(int(width / 0.25) + 1)]]
        out.append(LineString(pts).buffer(line, cap_style=1))
    g = unary_union(out)
    b = g.bounds
    return translate(g, -(b[0] + b[2]) / 2, -(b[1] + b[3]) / 2)
