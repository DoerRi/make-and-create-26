"""SVG-/STL-/OBJ-Export, Blatt-Layout und Vorschaubilder."""
import math
import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import Polygon, box as sbox
from shapely.ops import unary_union

from .geometry import NAMES

CUT, SCORE, ENGR = "#ff0000", "#0000ff", "#000000"
PAD = 2.0


def _f(v):
    return f"{v:.3f}".rstrip("0").rstrip(".")


def _ring(coords, H):
    pts = list(coords)[:-1] if coords[0] == coords[-1] else list(coords)
    return "M" + " L".join(f"{_f(x)} {_f(H - y)}" for x, y in pts) + " Z"


def _poly_d(poly, H):
    return " ".join(_ring(r.coords, H) for r in [poly.exterior, *poly.interiors])


def _parts(geom, kind="Polygon"):
    return [g for g in shapely.get_parts(geom) if g.geom_type == kind and not g.is_empty]


def kerf_offset(poly, kerf):
    if kerf <= 0:
        return poly
    return poly.buffer(kerf / 2, join_style=2, mitre_limit=2.0)


def svg_doc(W, H, cut, score, engrave):
    """cut/engrave: Listen von Polygonen; score: Liste von LineStrings. Koordinaten y nach oben -> SVG y nach unten."""
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{_f(W)}mm" height="{_f(H)}mm" viewBox="0 0 {_f(W)} {_f(H)}">',
         '<!-- Ebenen/Farben: ROT = schneiden, BLAU = Linie gravieren, SCHWARZ = Fläche gravieren. Einheit mm. -->']
    o.append(f'<g id="ENGRAVE" fill="{ENGR}" fill-rule="evenodd" stroke="none">')
    for g in engrave:
        for pg in _parts(g):
            o.append(f'<path d="{_poly_d(pg, H)}"/>')
    o.append("</g>")
    o.append(f'<g id="SCORE" fill="none" stroke="{SCORE}" stroke-width="0.1">')
    for g in score:
        for ln in _parts(g, "LineString") + _parts(g, "LinearRing"):
            o.append(f'<path d="{_ring(ln.coords, H)}"/>')
    o.append("</g>")
    o.append(f'<g id="CUT" fill="none" stroke="{CUT}" stroke-width="0.1">')
    for pg in cut:
        for q in _parts(pg):
            o.append(f'<path d="{_poly_d(q, H)}"/>')
    o.append("</g></svg>")
    return "\n".join(o)


def panel_geoms(pn, p):
    """Endgeometrie eines Panels: (kerf-kompensierte Schnittkontur, Linien, Gravurflächen)."""
    cut = kerf_offset(pn.cut, p.kerf)
    cuts_holes = unary_union(pn.cuts) if pn.cuts else None
    eng = []
    for g in pn.engraves:
        eng.append(g.difference(cuts_holes.buffer(0.5)) if cuts_holes is not None else g)
    return cut, list(pn.scores), eng


def write_panel_svgs(panels, p, outdir):
    for n, pn in panels.items():
        cut, sc, en = panel_geoms(pn, p)
        b = cut.bounds
        W, H = b[2] - b[0] + 2 * PAD, b[3] - b[1] + 2 * PAD
        mv = lambda g: affinity.translate(g, PAD - b[0], PAD - b[1])
        (outdir / f"{n}.svg").write_text(svg_doc(W, H, [mv(cut)], [mv(g) for g in sc], [mv(g) for g in en]))


# ------------------------------------------------------------------ Layout
def pack(items, W, H, gap):
    """Regal-Packer mit Drehung. items: [(name,w,h)] -> sheets: [[(name,x,y,rot)]]"""
    sheets = []   # {'shelves':[[y,h,x]], 'y':cursor, 'pl':[]}

    def try_place(sh, name, w0, h0):
        for rot, (w, h) in ((False, (w0, h0)), (True, (h0, w0))):
            for s in sh["shelves"]:
                if h <= s[1] and s[2] + w <= W:
                    sh["pl"].append((name, s[2], s[0], rot)); s[2] += w + gap
                    return True
            if sh["y"] + h <= H and w <= W:
                sh["shelves"].append([sh["y"], h, w + gap])
                sh["pl"].append((name, 0.0, sh["y"], rot)); sh["y"] += h + gap
                return True
        return False

    for name, w, h in sorted(items, key=lambda i: -i[2]):
        for sh in sheets:
            if try_place(sh, name, w, h):
                break
        else:
            sh = {"shelves": [], "y": 0.0, "pl": []}
            if not try_place(sh, name, w, h):
                raise ValueError(f"Teil {name} ({w:.0f}x{h:.0f}) passt nicht auf das Blatt {W:.0f}x{H:.0f}")
            sheets.append(sh)
    return [s["pl"] for s in sheets]


def write_sheets(panels, p, outdir, with_copies=True):
    geoms = {n: panel_geoms(pn, p) for n, pn in panels.items()}
    bnds = {n: g[0].bounds for n, g in geoms.items()}
    items = [(n, b[2] - b[0], b[3] - b[1]) for n, b in bnds.items()]
    sheets = pack(items, p.sheet_w, p.sheet_h, p.gap)
    layout = []
    for k, pl in enumerate(sheets, 1):
        cut, sc, en = [], [], []
        placed = []
        for name, x, y, rot in pl:
            c, s_, e = geoms[name]
            b = bnds[name]
            def tf(g, b=b, rot=rot, x=x, y=y):
                g = affinity.translate(g, -b[0], -b[1])
                if rot:
                    g = affinity.rotate(g, 90, origin=(0, 0))
                    g = affinity.translate(g, b[3] - b[1], 0)
                return affinity.translate(g, x, y)
            cut.append(tf(c)); sc += [tf(g) for g in s_]; en += [tf(g) for g in e]
            placed.append((name, tf(sbox(*b))))
        (outdir / f"sheet_{k}.svg").write_text(svg_doc(p.sheet_w, p.sheet_h, cut, sc, en))
        layout.append((cut, sc, en, placed))
    return layout


# ------------------------------------------------------------------ Mesh
def write_stl(path, tris):
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    rec = np.zeros(len(tris), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"], rec["v"] = n, tris
    with open(path, "wb") as fh:
        fh.write(b"tissue box - generated".ljust(80, b" "))
        fh.write(np.uint32(len(tris)).tobytes())
        fh.write(rec.tobytes())


def write_obj(path, meshes):
    with open(path, "w") as fh:
        off = 1
        for name, tris in meshes.items():
            fh.write(f"o {name}\n")
            v = tris.reshape(-1, 3)
            for x, y, z in v:
                fh.write(f"v {x:.4f} {y:.4f} {z:.4f}\n")
            for i in range(len(tris)):
                fh.write(f"f {off+3*i} {off+3*i+1} {off+3*i+2}\n")
            off += len(v)


# ------------------------------------------------------------------ Vorschau
def _render_3d(ax, meshes, shift=None, elev=30, azim=-58):
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    base = {"lid": (0.82, 0.64, 0.42), "front": (0.76, 0.57, 0.34), "back": (0.70, 0.52, 0.30),
            "left": (0.73, 0.54, 0.32), "right": (0.68, 0.50, 0.29), "bottom": (0.62, 0.45, 0.26),
            "rail_a": (0.78, 0.60, 0.38), "rail_b": (0.78, 0.60, 0.38), "rail_c": (0.66, 0.48, 0.28)}
    light = np.array([-0.45, -0.75, 0.55]); light /= np.linalg.norm(light)
    allv = []
    ce, ca = math.radians(elev), math.radians(azim)
    cam = np.array([math.cos(ce) * math.cos(ca), math.cos(ce) * math.sin(ca), math.sin(ce)])
    for name, tris in meshes.items():
        tr = tris + (np.array(shift[name]) if shift else 0)
        nrm = np.cross(tr[:, 1] - tr[:, 0], tr[:, 2] - tr[:, 0])
        nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-12)
        keep = nrm @ cam > 0.02            # Rückseiten weglassen (verhindert Sortierfehler)
        tr, nrm = tr[keep], nrm[keep]
        sh = 0.55 + 0.45 * np.clip(nrm @ light, 0, 1)
        col = np.clip(np.array(base[name])[None, :] * sh[:, None], 0, 1)
        pc = Poly3DCollection(tr, facecolors=col, edgecolors=col, linewidths=0.3, antialiased=False)
        ax.add_collection3d(pc)
        allv.append((tris + (np.array(shift[name]) if shift else 0)).reshape(-1, 3))
    v = np.vstack(allv)
    mn, mx = v.min(0), v.max(0)
    ax.set_xlim(mn[0], mx[0]); ax.set_ylim(mn[1], mx[1]); ax.set_zlim(mn[2], mx[2])
    ax.set_box_aspect(mx - mn)
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()


def write_previews(outdir, meshes, layout, p, explode=30.0):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.path import Path
    from matplotlib.patches import PathPatch

    OL, OW, OH = p.outer_l, p.outer_w, p.outer_h
    dirs = {"bottom": (0, 0, -explode), "front": (0, -explode, 0), "back": (0, explode, 0),
            "left": (-explode, 0, 0), "right": (explode, 0, 0),
            "rail_a": (0, 0, explode * 0.8), "rail_c": (0, 0, explode * 1.6), "rail_b": (0, 0, explode * 2.4),
            "lid": (OL * 0.55, 0, explode * 3.4)}
    fig = plt.figure(figsize=(16, 7), dpi=110)
    for k, (title, sh, el, az) in enumerate((("zusammengebaut", None, 28, -58), ("Explosion", dirs, 24, -55))):
        ax = fig.add_subplot(1, 2, k + 1, projection="3d")
        _render_3d(ax, meshes, sh, el, az)
        ax.set_title(title)
    fig.tight_layout()
    fig.savefig(outdir / "preview_3d.png")
    plt.close(fig)

    def to_path(poly):
        v, c = [], []
        for r in [poly.exterior, *poly.interiors]:
            pts = list(r.coords)
            v += pts; c += [Path.MOVETO] + [Path.LINETO] * (len(pts) - 2) + [Path.CLOSEPOLY]
        return Path(v, c)

    for k, (cut, sc, en, placed) in enumerate(layout, 1):
        fig, ax = plt.subplots(figsize=(14, 14 * p.sheet_h / p.sheet_w), dpi=110)
        ax.add_patch(plt.Rectangle((0, 0), p.sheet_w, p.sheet_h, fc="#f4e6c8", ec="k", lw=0.8))
        for g in en:
            for pg in _parts(g):
                ax.add_patch(PathPatch(to_path(pg), fc="#5a3a1a", ec="none", zorder=3))
        for g in sc:
            for ln in _parts(g, "LineString") + _parts(g, "LinearRing"):
                xs, ys = ln.xy; ax.plot(xs, ys, color="blue", lw=0.6, zorder=4)
        for g in cut:
            for pg in _parts(g):
                ax.add_patch(PathPatch(to_path(pg), fc="white", ec="none", zorder=1))
                ax.add_patch(PathPatch(to_path(pg), fc="none", ec="red", lw=0.5, zorder=5))
        for name, box in placed:
            c = box.centroid
            ax.text(c.x, box.bounds[1] - 0.2, name, fontsize=7, ha="center", va="top", color="gray")
        ax.set_xlim(-2, p.sheet_w + 2); ax.set_ylim(-6, p.sheet_h + 2); ax.set_aspect("equal"); ax.axis("off")
        ax.set_title(f"Blatt {k}: rot = schneiden, blau = Linie, braun = Gravur", fontsize=9)
        fig.tight_layout()
        fig.savefig(outdir / f"preview_sheet_{k}.png")
        plt.close(fig)


# ------------------------------------------------------------------ FreeCAD-Daten
def write_freecad_data(path, panels, p):
    """Parameter + statische Dekor-Durchbrüche (in Boxkoordinaten) für freecad/make_freecad.py."""
    import json
    decor = {}
    for n, pn in panels.items():
        cuts = pn.cuts[1:] if n == "lid" else pn.cuts      # Deckel: erste Öffnung (Schlitz) ist parametrisch
        polys = []
        for g in cuts:
            for pg in _parts(pn.native(g)):
                polys.append([[round(x, 4), round(y, 4)] for x, y in pg.exterior.coords[:-1]])
        decor[n] = {"axis": pn.axis, "lo": pn.lo, "hi": pn.hi, "polys": polys}
    params = {
        "thickness": p.thickness, "lid_trim": p.thickness - p.lid_t,
        "tissue_l": p.tissue_l, "tissue_w": p.tissue_w, "tissue_h": p.tissue_h, "play": p.play,
        "rail_overlap": p.rail_overlap, "lid_play_x": p.lid_play_x, "lid_play_y": p.lid_play_y,
        "snap": max(p.snap, 0.05), "arm_len": p.arm_len, "arm_w": p.arm_w, "slit_w": p.slit_w,
        "tab_w_v": p.tab_w_v, "tab_w_b": p.tab_w_b, "inset_x": p.inset_x, "inset_y": p.inset_y, "tab_w_top": p.tab_w_top, "nose_curve": p.nose_h,
        "slot_len_ratio": p.slot_len_ratio, "slot_w_ratio": p.slot_w_ratio,
    }
    path.write_text(json.dumps({"params": params, "decor": decor}))
