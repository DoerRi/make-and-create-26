"""Parametric model of the Diplomacy / Risk sliding-lid box (A4 format).

EVERYTHING is derived from `Params.T` (the wood thickness).  Each laser-cut `Part` is a 2-D outline (in
its own u/v plane) plus a placement in 3-D, so the very same objects are used for (1) the laser files,
(2) the interference / assembly checks and (3) the 3-D rendering.

World axes:  x = left->right (the lid slides along +x), y = front->back, z = up.
Box origin is the outer front-left-bottom corner.

Vertical stack (bottom to top)
    bottom plate | piece layer (crate with token stacks) | free layer for an A4 pad (slides out to the right)
    | ledge frame | spacer frame + LID (slides in the groove) | lip frame
The three frames are U-shaped, open towards +x, so lid and pad both leave the box to the right.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from shapely.affinity import rotate, translate
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from . import symbols as sy
from .textgeom import text_geom

POWERS = [  # (power, colour name, hex)   Diplomacy order; Risk simply uses six of the seven
    ("Austria", "Red", "#c0392b"), ("England", "Dark blue", "#1f4e9c"), ("France", "Light blue", "#4aa3df"),
    ("Germany", "Black", "#262626"), ("Italy", "Green", "#2e8b57"), ("Russia", "Purple", "#7d3c98"),
    ("Turkey", "Yellow", "#e6b800"),
]
COLOURS = [(c, h) for (_, c, h) in POWERS]


# --------------------------------------------------------------------------- parameters
@dataclass
class Params:
    T: float = 3.0                 # wood thickness  (THE number you change)
    kerf: float = 0.15             # laser kerf (width of the burnt line); 0 = compensate in your laser software
    fit: float = 0.10              # extra total gap in press-fit joints (tabs / fingers)
    slide: float = 0.30            # extra total gap in sliding joints (crate dividers)
    bed: tuple = (600.0, 400.0)    # laser bed / sheet size usable (mm)
    sheet_margin: float = 5.0
    part_gap: float = 3.0          # spacing between parts on a sheet
    # box format (A4 pad lies inside)
    pad: tuple = (297.0, 210.0)    # DIN A4 landscape: x, y
    pad_margin: float = 8.0        # interior is this much bigger than the pad (per axis)
    pad_h: float = 14.0            # free height above the piece layer for the pad / a thin block
    # piece layer
    stack_n: int = 8               # tokens per stack  -> piece layer height = stack_n * T + 2
    n_army: int = 16               # per colour: circles   (Diplomacy army / Risk infantry)
    n_ship: int = 8                # per colour: rectangles (Diplomacy fleet / Risk artillery)
    n_cav: int = 4                 # per colour: squares   (Risk cavalry)
    n_colours: int = 7
    token_d: float = 14.0          # circle diameter
    ship_l: float = 20.0           # ship rectangle (1 x 2 cm)
    ship_w: float = 10.0
    cav_s: float = 14.0            # cavalry square
    token_gap: float = 2.5         # room around a stack in its cell
    card: tuple = (63.0, 91.0)     # Risk card (w, h) lying flat
    card_clear: float = 4.0
    dice_min: float = 40.0
    # lid / frames
    ledge_w: float = 7.0           # how far the ledge carries the lid / the lip covers it
    rim_m: float = 3.0             # spacer frame is this far from the wall inner face
    lid_clear: float = 0.4         # gap around the lid (per side)
    groove_gap: float = 0.2        # vertical play of the lid in its groove (set with paper shims)
    corner_r: float = 2.0
    hole_d: float = 18.0           # finger hole in the lid
    hole_from_end: float = 16.0    # centre of the hole from the lid's right end
    crate_clear: float = 0.2       # crate is this much smaller than the box interior (per side)
    # lid art
    art_margin: float = 1.5


@dataclass
class Part:
    name: str
    outline: Polygon                 # nominal outline, local (u, v), mm, z-thickness t
    t: float
    origin: tuple = (0.0, 0.0, 0.0)  # world position of local (0,0,0)
    eu: tuple = (1, 0, 0)            # world direction of local u
    ev: tuple = (0, 1, 0)            # world direction of local v   (local w = u x v)
    kind: str = "structure"          # structure | frame | crate | lid | token | pad | stack
    material: str = "wood"
    colour: str | None = None
    count: int = 1                   # how many identical copies are cut
    group: str = ""                  # sheet / job group
    engrave_fill: list = field(default_factory=list)   # polygons filled (raster) - top face (+w)
    engrave_fill_b: list = field(default_factory=list) # same for the opposite face (lid only)
    engrave_line: list = field(default_factory=list)   # vector scores
    free_rects: list = field(default_factory=list)     # usable empty areas inside (for nesting)
    note: str = ""

    @property
    def ew(self):
        return tuple(np.cross(self.eu, self.ev))

    def R(self):
        return np.array([self.eu, self.ev, self.ew], dtype=float).T

    def aabb(self, offset=(0, 0, 0)):
        minx, miny, maxx, maxy = self.outline.bounds
        corners = np.array([[x, y, z] for x in (minx, maxx) for y in (miny, maxy) for z in (0, self.t)])
        w = corners @ self.R().T + np.array(self.origin) + np.array(offset)
        return w.min(0), w.max(0)


def _odd(n):
    n = int(round(n))
    return n if n % 2 == 1 else n + 1


def rounded_rect(x0, y0, x1, y1, r):
    g = box(x0, y0, x1, y1)
    if r <= 0:
        return g
    return g.buffer(-r, join_style=2).buffer(r, join_style=1, quad_segs=8)


# --------------------------------------------------------------------------- the design
class Design:
    def __init__(self, params: Params | None = None, **kw):
        P = params or Params()
        for k, v in kw.items():
            setattr(P, k, v)
        self.P = P
        T = P.T

        # ---- interior / exterior ------------------------------------------------------------
        self.Xi = P.pad[0] + P.pad_margin
        self.Yi = P.pad[1] + P.pad_margin
        self.X_out = self.Xi + 2 * T
        self.Y_out = self.Yi + 2 * T
        self.Hd = P.stack_n * T + 2.0                  # piece layer height (crate dividers)
        self.Hr = self.Hd                              # right wall height (pad slides over it)
        self.Hw = self.Hd + P.pad_h                    # body height of front / back / left wall
        self.z_floor = T
        self.z_crate_top = T + self.Hd
        self.z_ledge = T + self.Hw                     # bottom of ledge frame = top of the walls
        self.z_lid = self.z_ledge + T                  # lid bottom (rests on the ledge)
        self.z_lip = self.z_lid + T + P.groove_gap     # bottom of the lip frame
        self.z_top = self.z_lip + T
        self.H_total = self.z_top
        self.top_tab = 3 * T + P.groove_gap            # wall tab sticking through ledge+spacer+lip

        # joint dimensions
        self.tw = max(8.0, 4 * T)
        fl = max(8.0, 2.5 * T)
        self.n_full = max(3, _odd(self.Hw / fl))
        self.n_r = max(3, _odd(self.Hr / fl))

        # ---- token shapes ----------------------------------------------------------------------
        self.token_shapes = {
            "army": Point(0, 0).buffer(P.token_d / 2, 48),
            "ship": rounded_rect(-P.ship_l / 2, -P.ship_w / 2, P.ship_l / 2, P.ship_w / 2, 1.5),
            "cav": rounded_rect(-P.cav_s / 2, -P.cav_s / 2, P.cav_s / 2, P.cav_s / 2, 2.0),
        }
        cw = {"army": P.token_d + P.token_gap, "ship": P.ship_l + P.token_gap, "cav": P.cav_s + P.token_gap}
        self.row_cells = []                            # per colour row: (kind, tokens in this stack)
        for kind, n in (("army", P.n_army), ("ship", P.n_ship), ("cav", P.n_cav)):
            left = n
            while left > 0:
                self.row_cells.append((kind, min(P.stack_n, left)))
                left -= P.stack_n
        self.n_cols, self.n_rows = len(self.row_cells), P.n_colours
        self.col_w = [cw[k] + (P.ledge_w if i == 0 else 0) for i, (k, _) in enumerate(self.row_cells)]
        self.col_x0 = [sum(self.col_w[:i]) + i * T for i in range(self.n_cols)]
        self.Xg = sum(self.col_w) + (self.n_cols - 1) * T         # width of the token grid
        self.cell_y = (self.Yi - (self.n_rows - 1) * T) / self.n_rows
        self.card_w_well = P.card[0] + P.card_clear
        need = self.Xg + T + self.card_w_well + T + P.dice_min
        if need > self.Xi:
            raise ValueError(f"token grid too wide for the box interior ({need:.0f} > {self.Xi:.0f} mm)")

        self.parts: list[Part] = []
        self._build_shell()
        self._build_crate()
        self._build_lid()
        self._build_pad()
        self._build_tokens()
        self._build_stacks()

    # ------------------------------------------------------------------ helpers
    def tab_centers(self, W):
        T, tw = self.P.T, self.tw
        edge = T + 8.0
        avail = W - 2 * edge - tw
        n = max(2, int(round((avail + tw) / (tw * 3))))
        return [edge + tw / 2 + i * avail / (n - 1) for i in range(n)]

    def by_name(self, name):
        for p in self.parts:
            if p.name == name:
                return p
        raise KeyError(name)

    def of_kind(self, *kinds):
        return [p for p in self.parts if p.kind in kinds]

    # ------------------------------------------------------------------ box shell
    def _wall_outline(self, W, H, owns_even, left, right, top_tabs, bottom_tabs=True):
        """left/right = (n_fingers, height) of the corner joint at that end, or None for a free edge."""
        P, T = self.P, self.P.T
        fit = P.fit
        shape = box(0, T, W, T + H)
        for c in self.tab_centers(W):
            if bottom_tabs:
                shape = shape.union(box(c - self.tw / 2, 0, c + self.tw / 2, T + 0.01))
            if top_tabs:
                shape = shape.union(box(c - self.tw / 2, T + H - 0.01, c + self.tw / 2, T + H + self.top_tab))
        for end, spec in (("l", left), ("r", right)):
            if spec is None:
                continue
            n, h = spec
            seg = h / n
            for i in range(n):
                if (i % 2 == 0) == owns_even:
                    continue
                z0, z1 = T + i * seg - fit / 4, T + (i + 1) * seg + fit / 4
                x0, x1 = (-1, T + fit / 2) if end == "l" else (W - T - fit / 2, W + 1)
                shape = shape.difference(box(x0, z0, x1, z1))
        return shape

    def _notches(self, sides):
        """Open notches along the plan edges that receive the wall tabs (sides: letters f b l r -> 'fkl r')."""
        P, T = self.P, self.P.T
        w, d = self.tw + P.fit, T + P.fit / 2
        out = []
        for c in self.tab_centers(self.X_out):
            if "f" in sides:
                out.append(box(c - w / 2, -1, c + w / 2, d))
            if "k" in sides:
                out.append(box(c - w / 2, self.Y_out - d, c + w / 2, self.Y_out + 1))
        for c in self.tab_centers(self.Y_out):
            if "l" in sides:
                out.append(box(-1, c - w / 2, d, c + w / 2))
            if "r" in sides:
                out.append(box(self.X_out - d, c - w / 2, self.X_out + 1, c + w / 2))
        return unary_union(out)

    def _u_frame(self, inset):
        """Outer rectangle minus an opening that runs out through the right (+x) side -> U shape."""
        P, T = self.P, self.P.T
        X, Y = self.X_out, self.Y_out
        i = T + inset
        opening = rounded_rect(i, i, X + 20, Y - i, P.corner_r)
        return box(0, 0, X, Y).difference(opening).difference(self._notches("fkl")), opening

    def _build_shell(self):
        P, T = self.P, self.P.T
        X, Y = self.X_out, self.Y_out
        full = (self.n_full, self.Hw)
        low = (self.n_r, self.Hr)
        self.parts.append(Part("bottom", box(0, 0, X, Y).difference(self._notches("fkl r")), T, (0, 0, 0),
                               (1, 0, 0), (0, 1, 0), "structure", group="box"))
        fk = self._wall_outline(X, self.Hw, True, full, low, top_tabs=True)
        self.parts.append(Part("wall_front", fk, T, (0, T, 0), (1, 0, 0), (0, 0, 1), "structure", group="box"))
        self.parts.append(Part("wall_back", fk, T, (0, Y, 0), (1, 0, 0), (0, 0, 1), "structure", group="box"))
        self.parts.append(Part("wall_left", self._wall_outline(Y, self.Hw, False, full, full, top_tabs=True), T,
                               (0, 0, 0), (0, 1, 0), (0, 0, 1), "structure", group="box"))
        self.parts.append(Part("wall_right", self._wall_outline(Y, self.Hr, False, low, low, top_tabs=False), T,
                               (X - T, 0, 0), (0, 1, 0), (0, 0, 1), "structure", group="box"))

        ledge, self.ledge_open = self._u_frame(P.ledge_w)
        self.parts.append(Part("ledge_frame", ledge, T, (0, 0, self.z_ledge), (1, 0, 0), (0, 1, 0), "frame",
                               group="box", free_rects=[(T + P.ledge_w + 3, T + P.ledge_w + 3, X - 3,
                                                         Y - T - P.ledge_w - 3)]))
        spacer, self.spacer_open = self._u_frame(P.rim_m)
        self.parts.append(Part("spacer_frame", spacer, T, (0, 0, self.z_lid), (1, 0, 0), (0, 1, 0), "frame",
                               group="box", free_rects=[(T + P.rim_m + 3, T + P.rim_m + 3, X - 3,
                                                         Y - T - P.rim_m - 3)]))
        lip, self.lip_open = self._u_frame(P.ledge_w)
        self.parts.append(Part("lip_frame", lip, T, (0, 0, self.z_lip), (1, 0, 0), (0, 1, 0), "frame",
                               group="box", free_rects=[(T + P.ledge_w + 3, T + P.ledge_w + 3, X - 3,
                                                         Y - T - P.ledge_w - 3)]))

    # ------------------------------------------------------------------ crate (dividers)
    def _build_crate(self):
        P, T = self.P, self.P.T
        s, c0, Hd = P.slide, P.crate_clear, self.Hd
        cols, rows = [], []                              # footprints in interior coords (x0, x1, y0, y1, name)
        for j in range(self.n_cols - 1):
            x = self.col_x0[j + 1] - T
            cols.append((x, x + T, c0, self.Yi - c0, f"col_{j + 1}"))
        cols.append((self.Xg, self.Xg + T, c0, self.Yi - c0, "col_zone"))
        yz = P.card[1] + P.card_clear + P.ledge_w         # divider between the front wells and the big back well
        for k in range(self.n_rows - 1):
            y = (k + 1) * (self.cell_y + T) - T
            rows.append((c0, self.Xg + T, y, y + T, f"row_{k + 1}"))
            if yz < y + T + 2.0 and yz + T > y - 2.0:      # would touch a grid divider: move it clear (>= 2 mm)
                yz = y + T + 2.0
        self.card_len = yz
        x_cards_end = self.Xg + T + self.card_w_well
        rows.append((self.Xg, self.Xi - c0, yz, yz + T, "row_zone"))
        cols.append((x_cards_end, x_cards_end + T, c0, yz + T, "col_cards"))
        self.crate_layout = dict(cols=cols, rows=rows)

        for (x0, x1, y0, y1, name) in cols:
            L = y1 - y0
            outline = box(0, 0, L, Hd)
            for (rx0, rx1, ry0, ry1, _) in rows:
                if rx1 > x0 and rx0 < x1 and y0 <= ry0 and ry1 <= y1:
                    outline = outline.difference(box(ry0 - s / 2 - y0, Hd / 2, ry1 + s / 2 - y0, Hd + 1))
            self.parts.append(Part(f"div_{name}", outline, T, (T + x0, T + y0, self.z_floor), (0, 1, 0), (0, 0, 1),
                                   "crate", group="crate"))
        for (x0, x1, y0, y1, name) in rows:
            L = x1 - x0
            outline = box(0, 0, L, Hd)
            for (cx0, cx1, cy0, cy1, _) in cols:
                if cx1 > x0 and cx0 < x1 and cy0 <= y0 and y1 <= cy1:
                    outline = outline.difference(box(cx0 - s / 2 - x0, -1, cx1 + s / 2 - x0, Hd / 2))
            self.parts.append(Part(f"div_{name}", outline, T, (T + x0, T + y1, self.z_floor), (1, 0, 0), (0, 0, 1),
                                   "crate", group="crate"))
        self.wells = {
            "cards": (self.Xg + T, 0, x_cards_end, yz),
            "dice": (x_cards_end + T, 0, self.Xi, yz),
            "misc": (self.Xg + T, yz + T, self.Xi, self.Yi),
        }

    # ------------------------------------------------------------------ lid
    def _build_lid(self):
        P, T = self.P, self.P.T
        X, Y = self.X_out, self.Y_out
        lx0 = T + P.rim_m + P.lid_clear
        ly0, ly1 = T + P.rim_m + P.lid_clear, Y - T - P.rim_m - P.lid_clear
        lid = rounded_rect(lx0, ly0, X + 20, ly1, P.corner_r).intersection(box(lx0 - 1, ly0 - 1, X, ly1 + 1))
        hole = Point(X - P.hole_from_end, (ly0 + ly1) / 2).buffer(P.hole_d / 2, 32)
        self.hole_center = (X - P.hole_from_end, (ly0 + ly1) / 2)
        lid = lid.difference(hole)
        self.lid_bounds = lid.bounds
        self.lid_part = Part("lid", lid, T, (0, 0, self.z_lid), (1, 0, 0), (0, 1, 0), "lid", group="lid")
        self.parts.append(self.lid_part)
        # visible window of the lid (what the lip leaves free) -> area for the map art
        m = P.art_margin
        self.art_rect = (T + P.ledge_w + m, T + P.ledge_w + m, X - m, Y - T - P.ledge_w - m)

    def _build_pad(self):
        P, T = self.P, self.P.T
        w, d = P.pad
        pad_t = P.pad_h - 2.0
        self.pad_part = Part("pad", box(0, 0, w, d), pad_t,
                             (T + (self.Xi - w) / 2, T + (self.Yi - d) / 2, self.z_crate_top + 0.2),
                             (1, 0, 0), (0, 1, 0), "pad", material="paper", colour="#f4f1ea", group="pad")
        self.parts.append(self.pad_part)

    # ------------------------------------------------------------------ tokens
    def token_art(self, kind, power):
        P = self.P
        if kind == "army":
            return sy.symbol(power, P.token_d * 0.62)
        if kind == "ship":
            sym = translate(sy.symbol(power, P.ship_w * 0.72), -P.ship_l * 0.25, 0)
            wav = translate(sy.waves(width=P.ship_l * 0.36, pitch=2.4), P.ship_l * 0.22, 0)
            return unary_union([sym, wav])
        sym = translate(sy.symbol(power, P.cav_s * 0.5), -P.cav_s * 0.14, P.cav_s * 0.14)
        five = translate(text_geom("5", 3.0, "bold", anchor="c"), P.cav_s * 0.27, -P.cav_s * 0.27)
        return unary_union([sym, five])

    def _build_tokens(self):
        P, T = self.P, self.P.T
        for power, cname, hexc in POWERS[:P.n_colours]:
            for kind, n in (("army", P.n_army), ("ship", P.n_ship), ("cav", P.n_cav)):
                self.parts.append(Part(f"token_{kind}_{power.lower()}", self.token_shapes[kind], T, (0, 0, 0),
                                       (1, 0, 0), (0, 1, 0), "token", colour=hexc, material="paint", count=n,
                                       group=f"tokens_{power.lower()}", note=f"{power} ({cname})",
                                       engrave_fill=[self.token_art(kind, power)]))

    def stack_slot(self, row, col):
        """Plan rectangle (interior coords) where a stack may sit: the cell, minus the strips hidden under the
        ledge, so that every stack can be lifted straight out with lid and pad removed."""
        T, lw = self.P.T, self.P.ledge_w
        x0 = self.col_x0[col]
        x1 = x0 + self.col_w[col]
        y0 = row * (self.cell_y + T)
        y1 = y0 + self.cell_y
        return (max(x0, lw), max(y0, lw), x1, min(y1, self.Yi - lw))

    def _build_stacks(self):
        """Stand-ins for the token stacks lying in the crate (not cut): used for checks and renders."""
        T = self.P.T
        for r in range(self.n_rows):
            power, cname, chex = POWERS[r % len(POWERS)]
            for ci, (kind, n) in enumerate(self.row_cells):
                shape = self.token_shapes[kind]
                x0, y0, x1, y1 = self.stack_slot(r, ci)
                cx, cy = T + (x0 + x1) / 2, T + (y0 + y1) / 2
                self.parts.append(Part(f"stack_r{r + 1}_c{ci + 1}_{kind}", shape, n * T, (cx, cy, self.z_floor),
                                       (1, 0, 0), (0, 1, 0), "stack", colour=chex, material="paint", group="stack"))
        self.stack_parts = [p for p in self.parts if p.kind == "stack"]

    # ------------------------------------------------------------------ queries
    def box_parts(self):
        return [p for p in self.parts if p.kind in ("structure", "frame")]

    def crate_parts(self):
        return [p for p in self.parts if p.kind == "crate"]

    def summary(self):
        P = self.P
        return {
            "thickness": P.T, "kerf": P.kerf,
            "outer_mm": (round(self.X_out, 2), round(self.Y_out, 2), round(self.H_total, 2)),
            "inner_mm": (round(self.Xi, 2), round(self.Yi, 2), round(self.Hd, 2)),
            "pad_mm": P.pad, "pad_space_h": P.pad_h,
            "lid_mm": tuple(round(v, 2) for v in (self.lid_bounds[2] - self.lid_bounds[0],
                                                  self.lid_bounds[3] - self.lid_bounds[1])),
            "cells_per_row": self.n_cols, "rows": self.n_rows,
        }
