"""Verification of the design: geometry sanity, 3-D interference, collision-free assembly sequence,
lift-out of pieces, lid flip symmetry, connectivity, fit on the laser bed.

Interference is computed on the *nominal* (as-designed) geometry, including the joint clearances,
by sampling the overlap volume of the 3-D extrusions on a fine grid.
"""
from __future__ import annotations

import itertools
import time
from dataclasses import dataclass

import numpy as np
from shapely import contains_xy
from shapely.affinity import scale as sh_scale
from shapely.geometry import Point, box

from .assembly import steps
from .design import Design, Part

RES_STATIC = 0.15
RES_PATH = 0.25
VOL_TOL = 0.25          # mm3 of tolerated sampling noise


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


# ---------------------------------------------------------------- low level
def _inside(part: Part, pts, offset=(0, 0, 0)):
    loc = (pts - (np.array(part.origin) + np.array(offset))) @ part.R()
    ok = (loc[:, 2] > 0) & (loc[:, 2] < part.t)
    res = np.zeros(len(pts), bool)
    idx = np.nonzero(ok)[0]
    if len(idx):
        res[idx] = contains_xy(part.outline, loc[idx, 0], loc[idx, 1])
    return res


def overlap_volume(a: Part, b: Part, offa=(0, 0, 0), offb=(0, 0, 0), res=RES_STATIC):
    amin, amax = a.aabb(offa)
    bmin, bmax = b.aabb(offb)
    lo, hi = np.maximum(amin, bmin), np.minimum(amax, bmax)
    if np.any(hi - lo <= 1e-6):
        return 0.0
    n = np.maximum(np.ceil((hi - lo) / res).astype(int), 1)
    step = (hi - lo) / n
    gx = lo[0] + (np.arange(n[0]) + 0.5) * step[0] + 0.0137 * step[0]
    gy = lo[1] + (np.arange(n[1]) + 0.5) * step[1] + 0.0291 * step[1]
    gz = lo[2] + (np.arange(n[2]) + 0.5) * step[2] + 0.0173 * step[2]
    vol = 0.0
    # chunk along x so memory stays small
    chunk = max(1, int(2_000_000 // max(1, n[1] * n[2])))
    for i0 in range(0, n[0], chunk):
        xs = gx[i0:i0 + chunk]
        X, Y, Z = np.meshgrid(xs, gy, gz, indexing="ij")
        pts = np.stack([X.ravel(), Y.ravel(), Z.ravel()], 1)
        m = _inside(a, pts, offa)
        if m.any():
            m2 = _inside(b, pts[m], offb)
            vol += m2.sum() * step.prod()
    return float(vol)


def _grown(p: Part, g):
    """Copy of the part inflated by g (to detect touching neighbours)."""
    R = p.R()
    org = np.array(p.origin) - R[:, 2] * g
    return Part(p.name, p.outline.buffer(g, join_style=2), p.t + 2 * g, tuple(org), p.eu, p.ev, p.kind)


# ---------------------------------------------------------------- checks
def check_outlines(d: Design):
    bad = []
    for p in d.parts:
        g = p.outline
        if not (g.is_valid and g.geom_type == "Polygon" and g.area > 1):
            bad.append(f"{p.name}: invalid/multipart outline")
            continue
        if p.kind in ("stack", "pad"):
            continue
        r = 0.45  # min feature ~0.9 mm
        opened = g.buffer(-r, join_style=2).buffer(r, join_style=2)
        loss = g.difference(opened).area
        if loss > 0.02 * g.length:  # thin slivers show up as large area loss relative to perimeter
            bad.append(f"{p.name}: thin feature (area lost {loss:.1f} mm2)")
    return Check("All outlines valid, single piece, no feature thinner than ~0.9 mm", not bad, "; ".join(bad[:5]))


def check_static_interference(d: Design, res=RES_STATIC):
    parts = [p for p in d.parts if p.kind in ("structure", "frame", "crate", "lid", "stack", "pad")]
    worst, culprit, tested = 0.0, None, 0
    for a, b in itertools.combinations(parts, 2):
        v = overlap_volume(a, b, res=res)
        tested += 1
        if v > worst:
            worst, culprit = v, (a.name, b.name)
    ok = worst <= VOL_TOL
    return Check(f"No two parts of the assembled box overlap ({tested} pairs, res {res} mm)", ok,
                 f"worst overlap {worst:.2f} mm3 {culprit if not ok else ''}")


def _path_ok(fixed, moving, direction, dist, res=RES_PATH, nsteps=None):
    """Slide `moving` (rigid group) from `dist` away into place along `direction`; return worst overlap."""
    direction = np.array(direction, float)
    if dist <= 0:
        samples = [0.0]
    else:
        n = nsteps or max(8, int(dist / 2.5))
        samples = np.linspace(dist, 0, n + 1)           # distance still to go
    # swept bounds prefilter
    cand = []
    for f in fixed:
        fmin, fmax = f.aabb()
        hit = False
        for m in moving:
            m0, m1 = m.aabb(-direction * dist)
            m2, m3 = m.aabb()
            lo = np.minimum(m0, m2); hi = np.maximum(m1, m3)
            if np.all(np.minimum(hi, fmax) - np.maximum(lo, fmin) > 1e-6):
                hit = True
        if hit:
            cand.append(f)
    worst, where = 0.0, None
    for s in samples:
        off = -direction * s
        for m in moving:
            for f in cand:
                v = overlap_volume(m, f, offa=off, res=res)
                if v > worst:
                    worst, where = v, (m.name, f.name, round(float(s), 1))
    return worst, where


def check_assembly(d: Design):
    """Replays the build order; every part must slide into place without hitting anything."""
    present: list[Part] = []
    problems, nmoves = [], 0
    for st in steps(d):
        for mv in st.moves:
            moving = [d.by_name(n) for n in mv.names]
            worst, where = _path_ok(present, moving, mv.direction, mv.dist)
            nmoves += 1
            if worst > VOL_TOL:
                problems.append(f"step '{st.id}' {mv.names}: collides with {where[1]} at {where[2]} mm "
                                f"({worst:.1f} mm3)")
            present.extend(moving)
    return Check(f"Build order is collision-free ({nmoves} insertion moves simulated)", not problems,
                 "; ".join(problems[:4]))


def check_lift_out(d: Design):
    """With ledge + rim + lid-pocket in place every stack must lift straight up and out."""
    fixed = [p for p in d.parts if p.kind in ("structure", "frame", "crate")]
    problems = []
    for s in d.stack_parts:
        worst, where = _path_ok(fixed, [s], (0, 0, -1), 50.0, res=0.3, nsteps=12)   # (reverse of lifting out)
        if worst > VOL_TOL:
            problems.append(f"{s.name} hits {where[1]}")
    return Check(f"Every piece stack can be lifted out through the ledge opening ({len(d.stack_parts)} stacks)",
                 not problems, "; ".join(problems[:4]))


def check_tokens(d: Design):
    """Tokens: engraving inside the token, stacks inside their cell, shapes big enough to cut."""
    P = d.P
    problems = []
    for p in d.parts:
        if p.kind != "token":
            continue
        art = p.engrave_fill[0]
        if not p.outline.buffer(-0.6).contains(art):
            problems.append(f"{p.name}: engraving too close to the edge")
        if min(p.outline.bounds[2] - p.outline.bounds[0], p.outline.bounds[3] - p.outline.bounds[1]) < 8:
            problems.append(f"{p.name}: too small")
    for s in d.stack_parts:
        x0, y0, x1, y1 = s.outline.bounds
        o = s.origin
        # find its cell
        r = int(s.name.split("_")[1][1:]) - 1
        c = int(s.name.split("_")[2][1:]) - 1
        sx0, sy0, sx1, sy1 = d.stack_slot(r, c)
        if not (o[0] + x0 >= d.P.T + sx0 - 1e-6 and o[0] + x1 <= d.P.T + sx1 + 1e-6 and
                o[1] + y0 >= d.P.T + sy0 - 1e-6 and o[1] + y1 <= d.P.T + sy1 + 1e-6):
            problems.append(f"{s.name} does not fit its cell/ledge window")
    return Check(f"Tokens: symbols inside the tokens, {len(d.stack_parts)} stacks fit their cells (and the ledge window)",
                 not problems, "; ".join(problems[:4]))


def check_pieces_fit(d: Design):
    P = d.P
    problems = []
    max_h = max(s.t for s in d.stack_parts)
    if max_h > d.Hd - 1.5:
        problems.append(f"tallest stack {max_h:.1f} mm vs dividers {d.Hd:.1f} mm")
    # every stack must be lifted straight up through the ledge/spacer/lip openings
    for s in d.stack_parts:
        fp = translate_poly(s.outline, s.origin[0], s.origin[1])
        for nm, op in (("ledge", d.ledge_open), ("lip", d.lip_open)):
            if not op.buffer(1e-6).contains(fp):
                problems.append(f"{s.name} sticks under the {nm} frame")
    # wells
    card = P.card
    x0, y0, x1, y1 = d.wells["cards"]
    w, h = x1 - x0, (y1 - y0) - P.ledge_w
    if not (w >= card[0] + 2 and h >= card[1] + 2):
        problems.append(f"card well {w:.0f}x{h:.0f} too small for {card}")
    # A4 pad (+ margin) must fit between the walls and under the ledge arms' free height
    if d.Xi < P.pad[0] + 4 or d.Yi < P.pad[1] + 4:
        problems.append("interior smaller than the pad")
    return Check("Pieces / cards / A4 pad fit: cells, ledge opening, card well, interior", not problems,
                 "; ".join(problems[:4]))


def translate_poly(g, dx, dy):
    from shapely.affinity import translate
    return translate(g, dx, dy)


def check_pad(d: Design):
    """The A4 pad has to slide in and out through the open right side, under the ledge frame."""
    fixed = [p for p in d.parts if p.kind in ("structure", "frame", "crate", "stack")]
    worst, where = _path_ok(fixed, [d.pad_part], (-1, 0, 0), d.X_out + 20, res=0.5, nsteps=40)
    return Check(f"A4 pad ({d.P.pad[0]:.0f} x {d.P.pad[1]:.0f} mm) slides in/out to the right, clear of everything",
                 worst <= VOL_TOL, f"hits {where}" if worst > VOL_TOL else "")


def check_lid(d: Design):
    P = d.P
    lid = d.lid_part
    problems = []
    minx, miny, maxx, maxy = d.lid_bounds
    ymid = (miny + maxy) / 2
    mirrored = sh_scale(lid.outline, 1, -1, origin=(0, ymid))
    diff = lid.outline.symmetric_difference(mirrored).area
    if diff > 0.5:
        problems.append(f"lid not symmetric when flipped (asym {diff:.1f} mm2)")
    if P.lid_clear < 0.2:
        problems.append(f"lid clearance {P.lid_clear} mm is too tight for wood (swelling) - use >= 0.2")
    if P.groove_gap < 0.05:
        problems.append("groove gap too small")
    # rests on ledge over three sides, is covered by the lip
    ledge, lip = d.by_name("ledge_frame").outline, d.by_name("lip_frame").outline
    rest = lid.outline.intersection(ledge).area
    cover = lid.outline.intersection(lip).area
    if rest < 1500 or cover < 1500:
        problems.append(f"lid rests on {rest:.0f} mm2 / is held by {cover:.0f} mm2")
    # vertical stack of the groove
    if abs(d.z_lip - (d.z_lid + lid.t) - P.groove_gap) > 1e-6:
        problems.append("groove height wrong")
    if abs(lid.origin[2] - (d.by_name("ledge_frame").origin[2] + P.T)) > 1e-6:
        problems.append("lid does not sit on the ledge")
    # the lid slides out to the right: both ways up, along the full length, nothing in the way
    fixed = [p for p in d.parts if p.kind in ("structure", "frame", "crate", "stack", "pad")]
    mir = Part("lid_flipped", mirrored, lid.t, lid.origin, lid.eu, lid.ev, "lid")
    for lp in (lid, mir):
        worst, where = _path_ok(fixed, [lp], (-1, 0, 0), (maxx - minx) + 40, res=0.5, nsteps=60)
        if worst > VOL_TOL:
            problems.append(f"{lp.name} hits {where[1]} while sliding at {where[2]}")
    # lid can NOT be lifted out (it is held by the lip): vertical path must collide
    wv, _ = _path_ok(fixed, [lid], (0, 0, -1), 10.0, res=0.3, nsteps=6)
    if wv <= VOL_TOL:
        problems.append("lid is not captured by the lip (can be lifted straight out)")
    # finger hole inside the lid and reachable (not under the lip)
    hc = Point(*d.hole_center).buffer(P.hole_d / 2)
    if lip.intersects(hc):
        problems.append("finger hole is under the lip")
    return Check(f"Lid slides out to the right (both sides up), is captured by the lip, flip-symmetric; "
                 f"rests on {rest:.0f} mm2 of ledge", not problems, "; ".join(problems))


def check_connected(d: Design):
    """All box-shell parts form one connected body (neighbours touch within 0.3 mm)."""
    shell = [p for p in d.parts if p.kind in ("structure", "frame")]
    adj = {p.name: set() for p in shell}
    for a, b in itertools.combinations(shell, 2):
        if overlap_volume(a, _grown(b, 0.3), res=0.3) > 0.5:
            adj[a.name].add(b.name); adj[b.name].add(a.name)
    seen, todo = set(), [shell[0].name]
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n); todo.extend(adj[n] - seen)
    missing = [p.name for p in shell if p.name not in seen]
    return Check("All shell parts are connected through joints (one rigid body once glued)", not missing,
                 f"loose: {missing}")


def check_joint_engagement(d: Design):
    """Each wall has its bottom tabs (all) and top tabs (front, back, left) engaged."""
    problems = []
    bottom = d.by_name("bottom")
    for w in ("wall_front", "wall_back", "wall_left", "wall_right"):
        wp = d.by_name(w)
        if overlap_volume(wp, _grown(bottom, 0.12), res=0.1) < 1.0:
            problems.append(f"{w}: tabs not engaged in bottom plate")
        if w == "wall_right":
            continue
        for fr in ("ledge_frame", "spacer_frame", "lip_frame"):
            if overlap_volume(wp, _grown(d.by_name(fr), 0.12), res=0.1) < 1.0:
                problems.append(f"{w}: tabs not engaged in {fr}")
    return Check("Wall tabs engage the bottom plate and the ledge, spacer and lip frames", not problems,
                 "; ".join(problems[:4]))


def check_bed(d: Design, sheets=None):
    P = d.P
    bw, bh = P.bed
    free_w, free_h = bw - 2 * P.sheet_margin, bh - 2 * P.sheet_margin
    problems = []
    for p in d.parts:
        if p.kind in ("stack", "pad"):
            continue
        b = p.outline.buffer(P.kerf / 2, join_style=2).bounds
        w, h = b[2] - b[0], b[3] - b[1]
        if not ((w <= free_w and h <= free_h) or (h <= free_w and w <= free_h)):
            problems.append(f"{p.name} {w:.0f}x{h:.0f}")
    return Check(f"Every part fits on the {bw:.0f} x {bh:.0f} mm laser bed", not problems,
                 ("too big: " + ", ".join(problems[:6])) if problems else "")


def check_sheets(d: Design, sheets):
    """Nested layout: nothing outside the sheet, nothing overlapping, minimum spacing kept."""
    P = d.P
    problems, n = [], 0
    for sh in sheets:
        geoms = sh.cut_geoms()
        n += len(geoms)
        sheet_box = box(0, 0, sh.w, sh.h)
        for name, g in geoms:
            if not sheet_box.contains(g):
                problems.append(f"{sh.name}: {name} outside sheet")
        # pairwise (via STRtree for speed)
        from shapely import STRtree
        tree = STRtree([g for _, g in geoms])
        for i, (name, g) in enumerate(geoms):
            for j in tree.query(g.buffer(P.part_gap * 0.5 - 0.01)):
                if j > i:
                    other = geoms[j]
                    # nested inside a frame opening is fine: just require no area overlap + min distance
                    if g.intersects(other[1]) or g.distance(other[1]) < P.part_gap * 0.5 - 0.01:
                        problems.append(f"{sh.name}: {name} too close to {other[0]}")
    return Check(f"Laser sheets: {len(sheets)} sheets, {n} cut outlines, none overlapping / outside / too close",
                 not problems, "; ".join(problems[:4]))


def run_all(d: Design, sheets=None, quick=False, verbose=True):
    t0 = time.time()
    fns = [check_outlines, check_bed, check_pieces_fit, check_tokens, check_lid, check_pad, check_joint_engagement,
           check_connected, check_static_interference, check_assembly, check_lift_out]
    results = []
    for f in fns:
        t = time.time()
        r = f(d)
        results.append(r)
        if verbose:
            print(f"  [{'PASS' if r.ok else 'FAIL'}] {r.name}  ({time.time() - t:.1f}s)" +
                  (f"\n         -> {r.detail}" if r.detail and not r.ok else (f"\n         {r.detail}" if r.detail else "")))
    if sheets is not None:
        r = check_sheets(d, sheets)
        results.append(r)
        if verbose:
            print(f"  [{'PASS' if r.ok else 'FAIL'}] {r.name}" + (f"\n         -> {r.detail}" if not r.ok else ""))
    if verbose:
        print(f"  total {time.time() - t0:.1f}s")
    return results
