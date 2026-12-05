"""Lay the parts out on laser sheets (guillotine packing, 90 deg rotation allowed).

Frames (ledge / rim) donate their empty opening as extra room, so small parts are cut from the
middle of the frames instead of wasting wood.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from shapely import affinity
from shapely.geometry import box

from .design import Design, Part


def cut_outline(part: Part, kerf: float):
    """Kerf compensation: the laser removes kerf/2 on each side of the path, so push the path outwards
    (holes shrink, tabs grow) -> after cutting the part has exactly the nominal size."""
    if kerf <= 0:
        return part.outline
    return part.outline.buffer(kerf / 2, join_style=2, mitre_limit=2.5, quad_segs=16)


@dataclass
class Placed:
    label: str
    part: Part
    cut: object                      # shapely geometry in sheet coordinates (y up)
    fill: list = field(default_factory=list)
    lines: list = field(default_factory=list)


@dataclass
class Sheet:
    name: str
    w: float
    h: float
    items: list = field(default_factory=list)

    def cut_geoms(self):
        return [(it.label, it.cut) for it in self.items]


def _xf(g, rot, x, y, ref):
    """rotate by 90 deg (optional) then move so that bbox-min of `ref` (already rotated) lands on (x, y)."""
    if rot:
        g = affinity.rotate(g, 90, origin=(0, 0))
    return affinity.translate(g, x - ref[0], y - ref[1])


class Packer:
    def __init__(self, w, h, margin, gap):
        self.w, self.h, self.gap = w, h, gap
        self.free = [(margin, margin, w - 2 * margin + gap, h - 2 * margin + gap)]

    def place(self, iw, ih):
        g = self.gap
        best = None
        for idx, (fx, fy, fw, fh) in enumerate(self.free):
            for rot in (False, True):
                w_, h_ = (ih, iw) if rot else (iw, ih)
                if w_ + g <= fw + 1e-6 and h_ + g <= fh + 1e-6:
                    score = (min(fw - w_ - g, fh - h_ - g), max(fw - w_ - g, fh - h_ - g), fy, fx)
                    if best is None or score < best[0]:
                        best = (score, idx, rot, w_, h_)
        if best is None:
            return None
        _, idx, rot, w_, h_ = best
        fx, fy, fw, fh = self.free.pop(idx)
        wg, hg = w_ + g, h_ + g
        lw, lh = fw - wg, fh - hg
        if lw < lh:
            rects = [(fx + wg, fy, lw, hg), (fx, fy + hg, fw, lh)]
        else:
            rects = [(fx + wg, fy, lw, fh), (fx, fy + hg, wg, lh)]
        self.free += [r for r in rects if r[2] > 4 and r[3] > 4]
        return fx, fy, rot

    def add_free(self, x0, y0, x1, y1):
        g = self.gap
        x0, y0, x1, y1 = x0 + g, y0 + g, x1 - g, y1 - g
        if x1 - x0 > 4 and y1 - y0 > 4:
            self.free.append((x0, y0, x1 - x0 + g, y1 - y0 + g))


def nest(design: Design, items, prefix: str, sheet_w=None, sheet_h=None, containers=True):
    """items: list of (label, Part).  Returns list[Sheet]."""
    P = design.P
    W, H = sheet_w or P.bed[0], sheet_h or P.bed[1]
    todo = []
    for label, part in items:
        cut = cut_outline(part, P.kerf)
        b = cut.bounds
        todo.append((label, part, cut, b[2] - b[0], b[3] - b[1]))
    # frames first (they open up room), then big -> small
    todo.sort(key=lambda t: (0 if (containers and t[1].free_rects) else 1, -max(t[3], t[4]), -t[3] * t[4]))
    sheets, packers = [], []

    def new_sheet():
        sheets.append(Sheet(f"{prefix}_{len(sheets) + 1:02d}", W, H))
        packers.append(Packer(W, H, P.sheet_margin, P.part_gap))

    new_sheet()
    for label, part, cut, w, h in todo:
        placed = None
        for si, pk in enumerate(packers):
            r = pk.place(w, h)
            if r:
                placed = (si, r)
                break
        if placed is None:
            new_sheet()
            r = packers[-1].place(w, h)
            if r is None:
                raise ValueError(f"part '{label}' ({w:.0f} x {h:.0f} mm) does not fit on a {W:.0f} x {H:.0f} mm sheet")
            placed = (len(sheets) - 1, r)
        si, (x, y, rot) = placed
        rb = affinity.rotate(cut, 90, origin=(0, 0)).bounds if rot else cut.bounds
        ref = (rb[0], rb[1])
        it = Placed(label, part, _xf(cut, rot, x, y, ref),
                    [_xf(g, rot, x, y, ref) for g in part.engrave_fill],
                    [_xf(g, rot, x, y, ref) for g in part.engrave_line])
        sheets[si].items.append(it)
        if containers and part.free_rects:
            for (a, b_, c, d) in part.free_rects:
                rg = _xf(box(a, b_, c, d), rot, x, y, ref).bounds
                packers[si].add_free(*rg)
    return sheets


def expand(parts, with_copies=True):
    out = []
    for p in parts:
        n = p.count if with_copies else 1
        for i in range(n):
            out.append((p.name if n == 1 else f"{p.name}#{i + 1}", p))
    return out


def build_sheets(design: Design):
    """All laser jobs: structure+crate, tokens (all colours on one sheet) and one small sheet per colour."""
    jobs = {}
    jobs["box"] = nest(design, expand([p for p in design.parts if p.kind in ("structure", "frame", "crate")]),
                       "box_sheet")
    toks = [p for p in design.parts if p.kind == "token"]
    jobs["tokens_all"] = nest(design, expand(toks), "tokens_ALL_colours", containers=False)
    for g in sorted({p.group for p in toks}):
        jobs[g] = nest(design, expand([p for p in toks if p.group == g]), g, containers=False)
    return jobs
