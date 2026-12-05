"""Text -> shapely polygons (outline font, so it can be laser engraved / cut without any font installed)."""
from __future__ import annotations

import os
from functools import lru_cache

from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from shapely.affinity import scale, translate
from shapely.geometry import Polygon
from shapely.ops import unary_union

_FONT_DIR = os.path.join(os.path.dirname(__file__), "..", "assets", "fonts")
FONTS = {"regular": "DejaVuSans.ttf", "bold": "DejaVuSans-Bold.ttf"}


class _Pen(BasePen):
    def __init__(self, glyphset):
        super().__init__(glyphset)
        self.contours, self._cur = [], []

    def _moveTo(self, p):
        self._cur = [p]

    def _lineTo(self, p):
        self._cur.append(p)

    def _curveToOne(self, p1, p2, p3):
        p0 = self._cur[-1]
        for i in range(1, 9):
            t = i / 8
            a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
            self._cur.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                              a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))

    def _qCurveToOne(self, p1, p2):
        p0 = self._cur[-1]
        for i in range(1, 7):
            t = i / 6
            a, b, c = (1 - t) ** 2, 2 * (1 - t) * t, t ** 2
            self._cur.append((a * p0[0] + b * p1[0] + c * p2[0], a * p0[1] + b * p1[1] + c * p2[1]))

    def _closePath(self):
        if len(self._cur) > 2:
            self.contours.append(self._cur)
        self._cur = []

    _endPath = _closePath


@lru_cache(maxsize=None)
def _font(style):
    return TTFont(os.path.join(_FONT_DIR, FONTS[style]))


@lru_cache(maxsize=None)
def _glyph(style, ch):
    f = _font(style)
    cmap = f.getBestCmap()
    name = cmap.get(ord(ch)) or cmap.get(ord("?"))
    gs = f.getGlyphSet()
    pen = _Pen(gs)
    gs[name].draw(pen)
    geom = None
    for c in pen.contours:
        pg = Polygon(c).buffer(0)
        geom = pg if geom is None else geom.symmetric_difference(pg)
    return geom, gs[name].width


def text_geom(text, height, style="bold", anchor="ll"):
    """Polygon of `text` whose capital height is `height` mm.  anchor: 'll' lower-left, 'c' centred."""
    f = _font(style)
    upm = f["head"].unitsPerEm
    cap = getattr(f["OS/2"], "sCapHeight", 0.73 * upm) or 0.73 * upm
    k = height / cap
    x, parts = 0.0, []
    for ch in text:
        if ch == " ":
            x += 0.3 * upm
            continue
        g, adv = _glyph(style, ch)
        if g is not None and not g.is_empty:
            parts.append(translate(g, x, 0))
        x += adv
    if not parts:
        return Polygon()
    geom = scale(unary_union(parts), k, k, origin=(0, 0))
    if anchor == "c":
        b = geom.bounds
        geom = translate(geom, -(b[0] + b[2]) / 2, -(b[1] + b[3]) / 2)
    return geom


def text_width(text, height, style="bold"):
    b = text_geom(text, height, style).bounds
    return b[2] - b[0] if b else 0
