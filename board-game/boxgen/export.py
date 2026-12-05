"""Writers: SVG + DXF for laser cutters, GLB for rendering, CSV/report."""
from __future__ import annotations

import csv
import json
import os

import ezdxf
import numpy as np
from shapely import affinity
from shapely.geometry import MultiPolygon, Polygon, box

from .design import Design, Part
from .nest import Sheet, cut_outline

CUT = "#ff0000"       # cut through
SCORE = "#0000ff"     # vector engrave / score
FILL = "#000000"      # raster engrave
GUIDE = "#9a9a9a"     # reference only - do NOT send to the laser


def _polys(g):
    if g is None or g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    if hasattr(g, "geoms"):
        out = []
        for s in g.geoms:
            out += _polys(s)
        return out
    return []


def _ring_d(coords, H, nd=3):
    pts = list(coords)
    if pts and pts[0] == pts[-1]:
        pts = pts[:-1]
    s = "M" + " L".join(f"{x:.{nd}f},{H - y:.{nd}f}" for x, y in pts) + " Z"
    return s


def _poly_d(poly, H):
    return " ".join([_ring_d(poly.exterior.coords, H)] + [_ring_d(r.coords, H) for r in poly.interiors])


def _lines_d(g, H):
    out = []
    if g.geom_type == "LineString":
        c = list(g.coords)
        out.append("M" + " L".join(f"{x:.3f},{H - y:.3f}" for x, y in c))
    elif hasattr(g, "geoms"):
        for s in g.geoms:
            out += _lines_d(s, H)
    elif g.geom_type == "Polygon":
        out.append(_poly_d(g, H))
    return out


def svg_header(w, h, title):
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
            f'width="{w:.2f}mm" height="{h:.2f}mm" viewBox="0 0 {w:.2f} {h:.2f}">\n<title>{title}</title>\n')


def write_svg(path, w, h, title, cuts=(), fills=(), lines=(), guides=(), labels=()):
    """cuts/fills/lines/guides: shapely geometries in sheet coordinates (y up)."""
    o = [svg_header(w, h, title)]
    o.append('<g id="GUIDE_do_not_cut" inkscape:groupmode="layer" inkscape:label="GUIDE (do not cut)" '
             f'fill="none" stroke="{GUIDE}" stroke-width="0.2" stroke-dasharray="2,2">')
    for g in guides:
        for p in _polys(g):
            o.append(f'<path d="{_poly_d(p, h)}"/>')
    for (txt, x, y) in labels:
        o.append(f'<text x="{x:.1f}" y="{h - y:.1f}" font-size="3.2" fill="{GUIDE}" stroke="none" '
                 f'font-family="DejaVu Sans, sans-serif">{txt}</text>')
    o.append("</g>")
    o.append(f'<g id="ENGRAVE_raster_black" inkscape:groupmode="layer" inkscape:label="ENGRAVE raster (black)" '
             f'fill="{FILL}" stroke="none" fill-rule="evenodd">')
    for g in fills:
        for p in _polys(g):
            o.append(f'<path d="{_poly_d(p, h)}"/>')
    o.append("</g>")
    o.append(f'<g id="ENGRAVE_vector_blue" inkscape:groupmode="layer" inkscape:label="ENGRAVE vector (blue)" '
             f'fill="none" stroke="{SCORE}" stroke-width="0.1">')
    for g in lines:
        for d in _lines_d(g, h):
            o.append(f'<path d="{d}"/>')
    o.append("</g>")
    o.append(f'<g id="CUT_red" inkscape:groupmode="layer" inkscape:label="CUT (red)" fill="none" '
             f'stroke="{CUT}" stroke-width="0.1" fill-rule="evenodd">')
    for g in cuts:
        for p in _polys(g):
            o.append(f'<path d="{_poly_d(p, h)}"/>')
    o.append("</g>\n</svg>\n")
    with open(path, "w") as f:
        f.write("\n".join(o))


def write_dxf(path, w, h, cuts=(), fills=(), lines=(), mm=True):
    doc = ezdxf.new("R2010", setup=True)
    doc.units = ezdxf.units.MM
    doc.layers.add("CUT", color=1)               # red
    doc.layers.add("ENGRAVE_VECTOR", color=5)    # blue
    doc.layers.add("ENGRAVE_RASTER", color=7)    # black/white
    msp = doc.modelspace()

    def poly_to(layer, p):
        msp.add_lwpolyline(list(p.exterior.coords)[:-1], close=True, dxfattribs={"layer": layer})
        for r in p.interiors:
            msp.add_lwpolyline(list(r.coords)[:-1], close=True, dxfattribs={"layer": layer})

    for g in cuts:
        for p in _polys(g):
            poly_to("CUT", p)
    for g in fills:
        for p in _polys(g):
            hatch = msp.add_hatch(color=7, dxfattribs={"layer": "ENGRAVE_RASTER"})
            hatch.paths.add_polyline_path(list(p.exterior.coords)[:-1], is_closed=True,
                                          flags=ezdxf.const.BOUNDARY_PATH_EXTERNAL)
            for r in p.interiors:
                hatch.paths.add_polyline_path(list(r.coords)[:-1], is_closed=True,
                                              flags=ezdxf.const.BOUNDARY_PATH_OUTERMOST)
    for g in lines:
        if g.geom_type == "LineString":
            msp.add_lwpolyline(list(g.coords), dxfattribs={"layer": "ENGRAVE_VECTOR"})
        elif hasattr(g, "geoms"):
            for s in g.geoms:
                if s.geom_type == "LineString":
                    msp.add_lwpolyline(list(s.coords), dxfattribs={"layer": "ENGRAVE_VECTOR"})
    doc.saveas(path)


def write_sheet(sh: Sheet, outdir, formats=("svg", "dxf")):
    cuts = [it.cut for it in sh.items]
    fills = [g for it in sh.items for g in it.fill]
    lines = [g for it in sh.items for g in it.lines]
    guides = [box(0, 0, sh.w, sh.h)]
    labels = [(f"{sh.name}  -  {len(sh.items)} parts", 6, sh.h - 4)]
    os.makedirs(outdir, exist_ok=True)
    if "svg" in formats:
        write_svg(os.path.join(outdir, sh.name + ".svg"), sh.w, sh.h, sh.name, cuts, fills, lines, guides, labels)
    if "dxf" in formats:
        write_dxf(os.path.join(outdir, sh.name + ".dxf"), sh.w, sh.h, cuts, fills, lines)


def write_lid_jobs(d: Design, outdir):
    """Two-sided lid: job 1 engraves the Risk side, flip, job 2 engraves Diplomacy side and cuts the lid out."""
    P = d.P
    lid = d.lid_part
    cut = cut_outline(lid, P.kerf)
    minx, miny, maxx, maxy = cut.bounds
    pad = 8.0
    sw, sh_ = (maxx - minx) + 2 * pad, (maxy - miny) + 2 * pad
    dx, dy = pad - minx, pad - miny
    mv = lambda g: affinity.translate(g, dx, dy)
    stock = box(0, 0, sw, sh_)
    W, H = P.bed
    # draw on a bed-sized page, stock in the top-left corner (SVG origin); y flip handled in writer
    shift = lambda g: affinity.translate(mv(g), 0, H - sh_)          # stock rectangle sits at the top-left
    labels = lambda t: [(t, 2, H - sh_ + 2)]
    os.makedirs(outdir, exist_ok=True)
    side_b = [shift(g) for g in lid.engrave_fill_b]
    side_a = [shift(g) for g in lid.engrave_fill]
    write_svg(os.path.join(outdir, "lid_job1_RISK_side_engrave_only.svg"), W, H, "Lid job 1 - Risk side (engrave)",
              cuts=[], fills=side_b, guides=[shift(stock), shift(cut)],
              labels=labels("JOB 1: engrave RISK side. Stock sheet = grey rectangle. Do NOT cut."))
    write_svg(os.path.join(outdir, "lid_job2_DIPLOMACY_side_engrave_and_cut.svg"), W, H,
              "Lid job 2 - Diplomacy side (engrave + cut)", cuts=[shift(cut)], fills=side_a, guides=[shift(stock)],
              labels=labels("JOB 2: flip stock sheet over (about the horizontal axis), same corner. Engrave, then cut."))
    write_dxf(os.path.join(outdir, "lid_job1_RISK_side_engrave_only.dxf"), W, H, cuts=[], fills=side_b)
    write_dxf(os.path.join(outdir, "lid_job2_DIPLOMACY_side_engrave_and_cut.dxf"), W, H, cuts=[shift(cut)],
              fills=side_a)
    return sw, sh_


def write_coupon(d: Design, outdir):
    """Small test strip: find the right slot width for YOUR wood before cutting everything.
    Seven plates with slots of T-0.15 ... T+0.30 and three tabs of width T to push into them."""
    P, T = d.P, d.P.T
    os.makedirs(outdir, exist_ok=True)
    widths = [-0.15, -0.05, 0.0, 0.05, 0.10, 0.20, 0.30]
    geoms, labels = [], []
    for i, dw in enumerate(widths):
        x = 5 + i * 25
        plate = box(0, 0, 22, 22).difference(box(11 - (T + dw) / 2, -1, 11 + (T + dw) / 2, 9))
        geoms.append(cut_outline_geom(affinity.translate(plate, x, 12), P.kerf))
        labels.append((f"{dw:+.2f}", x + 6, 7))
    for i in range(3):
        tab = box(0, 0, 14, T + 8)          # the slot is T wide: this "tab" is T thick when you cut a 3-ply strip
        geoms.append(cut_outline_geom(affinity.translate(tab, 5 + i * 20, 42), P.kerf))
    labels.append((f"JOINT TEST  T={T} mm  kerf={P.kerf} mm.  Push a strip of your wood into each slot: "
                   f"pick the number that fits snugly -> FIT = that value.", 5, 3))
    write_svg(os.path.join(outdir, "00_test_coupon.svg"), 190, 62, "test coupon", cuts=geoms, labels=labels)
    write_dxf(os.path.join(outdir, "00_test_coupon.dxf"), 190, 62, cuts=geoms)


def cut_outline_geom(g, kerf):
    return g.buffer(kerf / 2, join_style=2, mitre_limit=2.5) if kerf > 0 else g


# ----------------------------------------------------------------------------- 3-D
def part_mesh(p: Part):
    import trimesh
    m = trimesh.creation.extrude_polygon(p.outline, p.t)
    M = np.eye(4)
    M[:3, :3] = p.R()
    M[:3, 3] = p.origin
    m.apply_transform(M)
    return m


def write_glb(d: Design, path, obj_path=None):
    """GLB (Y-up, for any 3-D viewer) and optionally a plain OBJ (Z-up, used by the Blender renderer).
    The OBJ additionally holds one token of every kind/colour at the origin (+ its engraved symbol as a thin
    overlay) so the renderer can scatter them."""
    import trimesh
    scene = trimesh.Scene()
    meta = []
    obj_lines, voff = [], 1

    def add_obj(name, m):
        nonlocal voff
        obj_lines.append(f"o {name}")
        obj_lines.extend(f"v {x:.4f} {y:.4f} {z:.4f}" for x, y, z in m.vertices)
        obj_lines.extend(f"f {i + voff} {j + voff} {k + voff}" for i, j, k in m.faces)
        voff += len(m.vertices)

    for p in d.parts:
        if p.kind == "token":
            if obj_path:
                m = part_mesh(p)
                add_obj(p.name, m)
                meta.append(dict(name=p.name, kind="token", colour=p.colour, material="paint", origin=[0, 0, 0],
                                 bounds=[list(map(float, b)) for b in (m.bounds[0], m.bounds[1])]))
                ov = []
                for poly in _polys(unary_union_safe(p.engrave_fill)):
                    ov.append(trimesh.creation.extrude_polygon(poly, 0.09))
                if ov:
                    mm = trimesh.util.concatenate(ov)
                    mm.apply_translation((0, 0, p.t))
                    add_obj("sym_" + p.name, mm)
                    meta.append(dict(name="sym_" + p.name, kind="symbol", colour=None, material="burn",
                                     origin=[0, 0, 0], bounds=[[0, 0, 0], [0, 0, 0]]))
            continue
        m = part_mesh(p)
        scene.add_geometry(m, node_name=p.name, geom_name=p.name)
        meta.append(dict(name=p.name, kind=p.kind, colour=p.colour, material=p.material, origin=list(p.origin),
                         bounds=[list(map(float, b)) for b in (m.bounds[0], m.bounds[1])]))
        if obj_path:
            add_obj(p.name, m)
    if obj_path:
        with open(obj_path, "w") as f:
            f.write("\n".join(obj_lines) + "\n")
    R = np.eye(4)
    R[:3, :3] = [[1, 0, 0], [0, 0, 1], [0, -1, 0]]      # z-up -> y-up for glTF
    scene.apply_transform(R)
    scene.export(path)
    return meta


def unary_union_safe(gs):
    from shapely.ops import unary_union
    return unary_union(list(gs))


def write_lid_textures(d: Design, outdir, px_per_mm=8):
    """Transparent PNG decals of both lid faces (burnt-wood brown) for the renderer. Needs inkscape."""
    import shutil
    import subprocess
    if not shutil.which("inkscape"):
        return False
    os.makedirs(outdir, exist_ok=True)
    minx, miny, maxx, maxy = d.lid_bounds
    w, h = maxx - minx, maxy - miny
    for tag, fills in (("A", d.lid_part.engrave_fill), ("B", d.lid_part.engrave_fill_b)):
        svg = os.path.join(outdir, f"lid_{tag}.svg")
        g = [affinity.translate(f, -minx, -miny) for f in fills]
        write_svg(svg, w, h, f"lid {tag}", fills=g)
        txt = open(svg).read().replace(FILL, "#2a1608")
        open(svg, "w").write(txt)
        subprocess.run(["inkscape", svg, "--export-type=png", f"--export-filename={svg[:-4]}.png",
                        f"-w", str(int(w * px_per_mm)), "--export-background-opacity=0"],
                       check=True, capture_output=True)
        os.remove(svg)
    return True


def write_parts_csv(d: Design, path):
    P = d.P
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["part", "kind", "count", "size_mm_w", "size_mm_h", "thickness_mm"])
        for p in d.parts:
            if p.kind in ("stack", "pad"):
                continue
            b = p.outline.bounds
            w.writerow([p.name, p.kind, p.count, round(b[2] - b[0], 2), round(b[3] - b[1], 2), p.t])
