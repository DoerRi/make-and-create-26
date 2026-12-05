"""Lid artwork: loads the baked map engravings (assets/maps/*.json, built by tools/build_maps.py),
scales them to the lid and keeps them clear of the thumb notch."""
import json
import os

from shapely import wkt
from shapely.affinity import scale as sh_scale, translate
from shapely.geometry import Point
from shapely.ops import unary_union

from .textgeom import text_geom

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "maps")


def _load(name):
    path = os.path.join(ASSETS, name + ".json")
    if not os.path.exists(path):
        return None
    d = json.load(open(path))
    return d["size"], wkt.loads(d["fills"])


def _fit(d, art_rect, keep_out):
    size, geom = d
    x0, y0, x1, y1 = art_rect
    k = min(1.0, (x1 - x0) / size[0], (y1 - y0) / size[1])
    g = sh_scale(geom, k, k, origin=(0, 0))
    w, h = size[0] * k, size[1] * k
    g = translate(g, (x0 + x1) / 2 - w / 2, (y0 + y1) / 2 - h / 2)
    return g.difference(keep_out)


def apply_lid_art(d):
    """side A (top face, +w)  = Diplomacy ;  side B (underside) = Risk.  Both are drawn as seen from above
    when that side is up in the box (so neither is mirrored)."""
    P = d.P
    cx, cy = d.hole_center
    keep_out = Point(cx, cy).buffer(P.hole_d / 2 + 4)
    dip, risk = _load("diplomacy"), _load("risk")
    for attr, data, label in (("engrave_fill", dip, "DIPLOMACY"), ("engrave_fill_b", risk, "RISK")):
        if data is None:
            x0, y0, x1, y1 = d.art_rect
            g = translate(text_geom(label, 18, "bold", anchor="c"), (x0 + x1) / 2, (y0 + y1) / 2)
        else:
            g = _fit(data, d.art_rect, keep_out)
        setattr(d.lid_part, attr, [g])
