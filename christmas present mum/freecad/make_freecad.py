# -*- coding: utf-8 -*-
"""Erzeugt ein parametrisches FreeCAD-Modell der Taschentuchbox (tissue_box.FCStd).

Aufruf (Kommandozeile):   FreeCADCmd freecad/make_freecad.py
oder in der FreeCAD-GUI:  Makro > Makros... > make_freecad.py ausführen

Eingabe: output/3mm/freecad_data.json (von  build.py  erzeugt; enthält Parameter + Dekor)
Umgebungsvariablen: TB_DATA=<json>  TB_OUT=<ziel.FCStd>

Aufbau des Modells:
  Spreadsheet "Params"   alle Masse (Materialdicke, Packung, Nasen, Deckel ...) - HIER ändern, dann Recompute (Strg+R)
  Gruppe "Teile"         die 9 fertigen Teile (bottom, front, back, left, right, rail_a, rail_c, rail_b, lid)
  Gruppe "Konstruktion"  Hilfskörper (Boxen, Zylinder, Boolesche Operationen), ausgeblendet
  Gruppe "Dekor"         statische Schneeflocken-Durchbrüche; passen nur zu den Ausgangsmassen!
                         Bei grösseren Änderungen: Dekor ausblenden/löschen oder build.py + dieses Skript neu laufen lassen.
Nicht modelliert (nur im SVG): Laser-Kerf-Kompensation, Gravuren.
"""
import json
import os

AX = (0, 1, 2)

# ----------------------------------------------------------------------------- Parameter
# (alias, Beschriftung, Einheit)  - Startwerte kommen aus der JSON
INPUTS = [
    ("thickness", "Materialdicke", "mm"),
    ("lid_trim", "Deckel dünner als Material um", "mm"),
    ("tissue_l", "Packung Länge (max)", "mm"),
    ("tissue_w", "Packung Breite (max)", "mm"),
    ("tissue_h", "Packung Höhe", "mm"),
    ("play", "Luft um die Packung", "mm"),
    ("rail_overlap", "Leisten greifen über Deckelrand", "mm"),
    ("lid_play_x", "Deckel-Spiel am Anschlag", "mm"),
    ("lid_play_y", "Deckel-Seitenspiel je Seite", "mm"),
    ("snap", "Rastnase Höhe (>0)", "mm"),
    ("arm_len", "Federarm Länge", "mm"),
    ("arm_w", "Federarm Breite", "mm"),
    ("slit_w", "Schlitzbreite am Federarm", "mm"),
    ("tab_w_v", "Nasenbreite senkrechte Ecken", "mm"),
    ("tab_w_b", "Nasenbreite am Boden", "mm"),
    ("tab_w_top", "Nasenbreite oben an den langen Wänden (3 Stück)", "mm"),
    ("nose_curve", "Wölbung der Wandnasen (max. = Überstand seitlich)", "mm"),
    ("inset_x", "Überstand Boden/Deckel an den Enden (kurze Wände zurückgesetzt)", "mm"),
    ("inset_y", "Überstand Boden/Deckel seitlich (lange Wände zurückgesetzt)", "mm"),
    ("slot_len_ratio", "Entnahmeöffnung Länge / Deckellänge", ""),
    ("slot_w_ratio", "Entnahmeöffnung Breite / Deckelbreite", ""),
]
CONSTANTS = [   # feste Konstanten (ebenfalls im Spreadsheet änderbar)
    ("arm_x0", "Federarm Beginn ab Deckelende", "4 mm"),
    ("bump_chord", "Rastnase Breite", "6 mm"),
    ("dimple_chord", "Mulde Breite", "8 mm"),
]
DERIVED = [   # (alias, Beschriftung, Formel)  - Tabellenformeln, Funktionen mit ';'
    ("inner_l", "Innenlänge", "=tissue_l + play"),
    ("inner_w", "Innenbreite", "=tissue_w + play"),
    ("inner_h", "Innenhöhe", "=tissue_h + play"),
    ("outer_l", "Aussenlänge", "=inner_l + 2 * (thickness + inset_x)"),
    ("outer_w", "Aussenbreite", "=inner_w + 2 * (thickness + inset_y)"),
    ("wall_h", "Wandhöhe (Oberkante lange Wand)", "=thickness + inner_h"),
    ("outer_h", "Aussenhöhe", "=wall_h + 3 * thickness"),
    ("lid_t", "Deckeldicke", "=thickness - lid_trim"),
    # Nasen: senkrechte Ecken (1 Nase), Boden lange Wand (3 Nasen), Boden kurze Wand (1 Nase)
    ("tw_v", "Nase senkrecht (effektiv, mittig)", "=max(2 * thickness; min(tab_w_v; inner_h - 3 * thickness))"),
    ("g_v", "Abstand Nase senkrecht", "=(inner_h - tw_v) / 2"),
    ("tw_bl", "Nase Boden lang (effektiv)", "=max(2 * thickness; min(tab_w_b; (outer_l - 4.5 * thickness) / 2))"),
    ("g_bl", "Abstand Nasen Boden lang", "=(outer_l - 2 * tw_bl) / 3"),
    ("tw_bs", "Nase Boden kurz (effektiv)", "=max(2 * thickness; min(tab_w_b; outer_w - 2 * (inset_y + thickness) - 3 * thickness))"),
    ("g_bs", "Abstand Nase Boden kurz", "=(outer_w - 2 * (inset_y + thickness) - tw_bs) / 2"),
    ("tw_t", "Nase oben (effektiv)", "=max(2 * thickness; min(tab_w_top; (outer_l - 6 * thickness) / 3))"),
    ("g_t", "Abstand Nasen oben", "=(outer_l - 3 * tw_t) / 4"),
    ("nose_h", "Bogenhöhe der Wandnasen", "=max(0.05 mm; min(nose_curve; inset_y))"),
    ("nose_r", "Kreisradius der Wandnasen", "=(tw_v ^ 2 / 4 + nose_h ^ 2) / (2 * nose_h)"),
    # Deckel / Schnapper
    ("lid_ox", "Deckel Versatz x", "=inset_x + thickness + lid_play_x"),
    ("lid_oy", "Deckel Versatz y", "=inset_y + thickness + lid_play_y"),
    ("bump_r", "Rastnase Kreisradius", "=(bump_chord ^ 2 / 4 + snap ^ 2) / (2 * snap)"),
    ("dimple_d", "Mulden-Tiefe", "=snap - lid_play_y + 0.1 mm"),
    ("dimple_r", "Mulden Kreisradius", "=(dimple_chord ^ 2 / 4 + dimple_d ^ 2) / (2 * dimple_d)"),
    ("slot_len", "Entnahmeöffnung Länge", "=slot_len_ratio * outer_l"),
    ("slot_w", "Entnahmeöffnung Breite", "=slot_w_ratio * outer_w"),
]


# ----------------------------------------------------------------------------- Ausdrucks-Helfer
class X(object):
    """Baut FreeCAD-Ausdrücke (Strings). Zahlen gelten bei + / - als mm, bei * / als einheitenlos."""
    __slots__ = ("e",)

    def __init__(self, e):
        self.e = e

    @staticmethod
    def _l(o):
        return o.e if isinstance(o, X) else "%s mm" % repr(float(o))

    @staticmethod
    def _n(o):
        return o.e if isinstance(o, X) else repr(float(o))

    def __add__(self, o): return X("(%s + %s)" % (self.e, X._l(o)))
    def __radd__(self, o): return X("(%s + %s)" % (X._l(o), self.e))
    def __sub__(self, o): return X("(%s - %s)" % (self.e, X._l(o)))
    def __rsub__(self, o): return X("(%s - %s)" % (X._l(o), self.e))
    def __mul__(self, o): return X("(%s * %s)" % (self.e, X._n(o)))
    __rmul__ = __mul__
    def __truediv__(self, o): return X("(%s / %s)" % (self.e, X._n(o)))
    def __neg__(self): return X("(-%s)" % self.e)
    def __str__(self): return self.e


def V(alias):
    return X("Params.%s" % alias)


def K(v):
    return X("%s mm" % repr(float(v)))


# ----------------------------------------------------------------------------- Modell
def build(doc, Part, App, cfg, with_decor=True):
    """Baut das Modell in 'doc'. Rückgabe: meta {Teil: {'base': Box, 'tools': [Boxen]}} (für Tests)."""
    params = cfg["params"]

    # ---- Spreadsheet
    sh = doc.addObject("Spreadsheet::Sheet", "Params")
    row = 1
    sh.set("A%d" % row, "Parameter (blau = Eingabe)"); row += 1
    for alias, label, unit in INPUTS:
        sh.set("A%d" % row, label)
        sh.set("B%d" % row, ("%s %s" % (params[alias], unit)).strip())
        sh.setAlias("B%d" % row, alias)
        row += 1
    for alias, label, val in CONSTANTS:
        sh.set("A%d" % row, label); sh.set("B%d" % row, val); sh.setAlias("B%d" % row, alias); row += 1
    row += 1
    sh.set("A%d" % row, "Abgeleitet (nicht ändern)"); row += 1
    for alias, label, formula in DERIVED:
        sh.set("A%d" % row, label); sh.set("B%d" % row, formula); sh.setAlias("B%d" % row, alias); row += 1
    doc.recompute()

    g_parts = doc.addObject("App::DocumentObjectGroup", "Teile")
    g_work = doc.addObject("App::DocumentObjectGroup", "Konstruktion")
    g_decor = doc.addObject("App::DocumentObjectGroup", "Dekor")

    def work(obj):
        g_work.addObject(obj)
        obj.Visibility = False
        return obj

    # ---- Primitive
    def mkbox(name, lo, hi):
        b = work(doc.addObject("Part::Box", name))
        for prop, a in (("Length", 0), ("Width", 1), ("Height", 2)):
            b.setExpression(prop, str(hi[a] - lo[a]))
        for prop, a in (("x", 0), ("y", 1), ("z", 2)):
            b.setExpression("Placement.Base.%s" % prop, str(lo[a]))
        return b

    def mkcyl(name, cx, cy, z0, radius, height, along_x=False):
        c = work(doc.addObject("Part::Cylinder", name))
        if along_x and App is not None:      # Zylinderachse entlang x (Drehung um y um 90 Grad)
            c.Placement = App.Placement(App.Vector(0, 0, 0), App.Rotation(App.Vector(0, 1, 0), 90))
        c.setExpression("Radius", str(radius))
        c.setExpression("Height", str(height))
        c.setExpression("Placement.Base.x", str(cx))
        c.setExpression("Placement.Base.y", str(cy))
        c.setExpression("Placement.Base.z", str(z0))
        return c

    def fuse(name, objs):
        if len(objs) == 1:
            return objs[0]
        m = work(doc.addObject("Part::MultiFuse", name))
        m.Shapes = list(objs)
        m.Refine = True
        return m

    def cut(name, base, tool, final=False):
        c = doc.addObject("Part::Cut", name)
        c.Base, c.Tool, c.Refine = base, tool, True
        if final:
            g_parts.addObject(c)
        else:
            work(c)
        return c

    def common(name, a, b):
        c = work(doc.addObject("Part::Common", name))
        c.Base, c.Tool, c.Refine = a, b, True
        return c

    # ---- Symbole
    t, OL, OW, Hl = V("thickness"), V("outer_l"), V("outer_w"), V("wall_h")
    dx, dy = V("inset_x"), V("inset_y")
    ov, lt = V("rail_overlap"), V("lid_t")
    ox, oy = V("lid_ox"), V("lid_oy")
    Z = K(0)

    def tab_bar(axis, s0, s1, fixed, rest, tab, k, g, tw):
        cuts = [s0]
        for _ in range(k):
            cuts += [cuts[-1] + g, cuts[-1] + g + tw]
        cuts.append(s1)
        out = []
        for i in range(len(cuts) - 1):
            lo, hi = [None] * 3, [None] * 3
            lo[axis], hi[axis] = cuts[i], cuts[i + 1]
            for ax, (l, h) in fixed.items():
                lo[ax], hi[ax] = l, h
            owner, other = (tab, rest) if i % 2 else (rest, tab)
            out.append((lo, hi, owner, other))
        return out

    segs, corners = [], []
    for xn, xr in (("left", (dx, dx + t)), ("right", (OL - dx - t, OL - dx))):
        for yn, yr in (("front", (dy, dy + t)), ("back", (OW - dy - t, OW - dy))):
            segs += tab_bar(2, t, Hl, {0: xr, 1: yr}, yn, xn, 1, V("g_v"), V("tw_v"))
            corners.append(([xr[0], yr[0], Z], [xr[1], yr[1], t], (xn, yn)))
    segs += tab_bar(0, Z, OL, {1: (dy, dy + t), 2: (Z, t)}, "bottom", "front", 2, V("g_bl"), V("tw_bl"))
    segs += tab_bar(0, Z, OL, {1: (OW - dy - t, OW - dy), 2: (Z, t)}, "bottom", "back", 2, V("g_bl"), V("tw_bl"))
    segs += tab_bar(0, Z, OL, {1: (dy, dy + t), 2: (Hl, Hl + t)}, "rail_a", "front", 3, V("g_t"), V("tw_t"))
    segs += tab_bar(0, Z, OL, {1: (OW - dy - t, OW - dy), 2: (Hl, Hl + t)}, "rail_a", "back", 3, V("g_t"), V("tw_t"))
    segs += tab_bar(1, dy + t, OW - dy - t, {0: (dx, dx + t), 2: (Z, t)}, "bottom", "left", 1, V("g_bs"), V("tw_bs"))
    segs += tab_bar(1, dy + t, OW - dy - t, {0: (OL - dx - t, OL - dx), 2: (Z, t)}, "bottom", "right", 1, V("g_bs"), V("tw_bs"))

    subs = {}
    for lo, hi, owner, other in segs:
        subs.setdefault(other, []).append((lo, hi))
    for lo, hi, adj in corners:
        for w in adj:
            subs.setdefault(w, []).append((lo, hi))

    # ---- Teile: (Basis lo, Basis hi, Normalenachse)
    spec = {
        "bottom": ((Z, Z, Z), (OL, OW, t), 2),
        "front": ((Z, dy, Z), (OL, dy + t, Hl + t), 1),
        "back": ((Z, OW - dy - t, Z), (OL, OW - dy, Hl + t), 1),
        "left": ((dx, dy, Z), (dx + t, OW - dy, Hl), 0),
        "right": ((OL - dx - t, dy, Z), (OL - dx, OW - dy, Hl + t), 0),
        "rail_a": ((Z, Z, Hl), (OL, OW, Hl + t), 2),
        "rail_c": ((Z, Z, Hl + t), (OL, OW, Hl + 2 * t), 2),
        "rail_b": ((Z, Z, Hl + 2 * t), (OL, OW, Hl + 3 * t), 2),
        "lid": ((ox, oy, Hl + t), (OL, OW - oy, Hl + t + lt), 2),
    }
    extra = {   # zusätzliche Aussparungen (Werkzeugboxen, explizit)
        "right": [((OL - dx - t - 1, dy - 1, Hl), (OL - dx + 1, dy + t + ov, Hl + t + 1)),
                  ((OL - dx - t - 1, OW - dy - t - ov, Hl), (OL - dx + 1, OW - dy + 1, Hl + t + 1))],
        "rail_a": [((dx + t + ov, dy + t + ov, Hl - 1), (OL + 1, OW - dy - t - ov, Hl + t + 1))],
        "rail_b": [((dx + t + ov, dy + t + ov, Hl + 2 * t - 1), (OL + 1, OW - dy - t - ov, Hl + 3 * t + 1))],
    }
    meta = {}
    parts = {}
    for name, (lo, hi, axis) in spec.items():
        base = mkbox(name + "_base", lo, hi)
        tools = []
        for i, (tl, th) in enumerate(subs.get(name, [])):
            tl, th = list(tl), list(th)
            tl[axis], th[axis] = tl[axis] - 1, th[axis] + 1          # entlang der Normalen grosszügig (keine koplanaren Flächen)
            tools.append(mkbox("%s_notch%02d" % (name, i), tl, th))
        for i, (tl, th) in enumerate(extra.get(name, [])):
            tools.append(mkbox("%s_extra%d" % (name, i), tl, th))
        meta[name] = {"base": base, "tools": list(tools)}
        parts[name] = (base, tools)

    # ---- gewölbte Nasenenden der kurzen Wände (Kreissegment ausserhalb der langen Wand)
    nh, nr = V("nose_h"), V("nose_r")
    for name in ("left", "right"):
        caps = []
        for i, (lo, hi, owner, other) in enumerate(segs):
            if owner == name and other in ("front", "back"):
                zc = (lo[2] + hi[2]) / 2
                if other == "front":
                    cy, lim = dy - nh + nr, ((lo[0], dy - nh - 1, lo[2]), (hi[0], dy, hi[2]))
                else:
                    cy, lim = OW - dy + nh - nr, ((lo[0], OW - dy, lo[2]), (hi[0], OW - dy + nh + 1, hi[2]))
                cyl = mkcyl("%s_nose%d_cyl" % (name, i), lo[0], cy, zc, nr, hi[0] - lo[0], along_x=True)
                caps.append(common("%s_nose%d" % (name, i), cyl, mkbox("%s_nose%d_lim" % (name, i), *lim)))
                meta[name].setdefault("caps", []).append((cyl, other))
        parts[name] = (fuse(name + "_with_noses", [parts[name][0]] + caps), parts[name][1])

    # ---- rail_c: Kanal + Mulden für die Rastnasen
    xb = ox + V("arm_x0") + 5
    zc0, zc1 = Hl + t, Hl + 2 * t
    opening = mkbox("rail_c_channel", (dx + t, dy + t, zc0 - 1), (OL + 1, OW - dy - t, zc1 + 1))
    dr, dd = V("dimple_r"), V("dimple_d")
    d_lo = common("rail_c_dimple_lo",
                  mkcyl("rail_c_dimple_lo_cyl", xb, dy + t - dd + dr, zc0, dr, t),
                  mkbox("rail_c_dimple_lo_lim", (xb - 5, dy + t - dd - 1, zc0), (xb + 5, dy + t, zc1)))
    d_hi = common("rail_c_dimple_hi",
                  mkcyl("rail_c_dimple_hi_cyl", xb, OW - dy - t + dd - dr, zc0, dr, t),
                  mkbox("rail_c_dimple_hi_lim", (xb - 5, OW - dy - t, zc0), (xb + 5, OW - dy - t + dd + 1, zc1)))
    parts["rail_c"][1].extend([opening, d_lo, d_hi])
    meta["rail_c"]["tools"] += [opening]

    # ---- lid: Rastnasen anfügen, Federarm-Schlitze abziehen
    zl0, zl1 = Hl + t, Hl + t + lt
    br, sn = V("bump_r"), V("snap")
    ub = ox + V("arm_x0") + 5
    b_lo = common("lid_bump_lo",
                  mkcyl("lid_bump_lo_cyl", ub, oy - sn + br, zl0, br, lt),
                  mkbox("lid_bump_lo_lim", (ub - 5, oy - sn - 1, zl0), (ub + 5, oy, zl1)))
    b_hi = common("lid_bump_hi",
                  mkcyl("lid_bump_hi_cyl", ub, OW - oy + sn - br, zl0, br, lt),
                  mkbox("lid_bump_hi_lim", (ub - 5, OW - oy, zl0), (ub + 5, OW - oy + sn + 1, zl1)))
    a0, La, aw, sw = V("arm_x0"), V("arm_len"), V("arm_w"), V("slit_w")
    zs0, zs1 = zl0 - 1, zl1 + 1
    slits = [
        mkbox("lid_slit_lo_a", (ox + a0 - sw, oy + aw, zs0), (ox + a0 + La, oy + aw + sw, zs1)),
        mkbox("lid_slit_lo_b", (ox + a0 - sw, oy - 1, zs0), (ox + a0, oy + aw + sw, zs1)),
        mkbox("lid_slit_hi_a", (ox + a0 - sw, OW - oy - aw - sw, zs0), (ox + a0 + La, OW - oy - aw, zs1)),
        mkbox("lid_slit_hi_b", (ox + a0 - sw, OW - oy - aw - sw, zs0), (ox + a0, OW + 1 - oy, zs1)),
    ]
    lid_base = parts["lid"][0]
    lid_raw = fuse("lid_with_bumps", [lid_base, b_lo, b_hi])
    meta["lid"]["tools"] = slits
    parts["lid"] = (lid_raw, slits)

    # ---- Entnahmeöffnung (parametrisch): Langloch = Box + 2 Zylinder
    r = V("slot_w") / 2
    cxs, cys = OL / 2, OW / 2
    hl = V("slot_len") / 2 - r
    sl_z0, sl_h = zl0 - 1, lt + 2
    slot = fuse("lid_slot", [
        mkbox("lid_slot_box", (cxs - hl, cys - r, sl_z0), (cxs + hl, cys + r, sl_z0 + sl_h)),
        mkcyl("lid_slot_cyl_l", cxs - hl, cys, sl_z0, r, sl_h),
        mkcyl("lid_slot_cyl_r", cxs + hl, cys, sl_z0, r, sl_h)])

    # ---- Statisches Dekor
    decor_feats = {}
    if with_decor:
        for name, d in cfg.get("decor", {}).items():
            if not d["polys"]:
                continue
            a = d["axis"]
            ua, va = [i for i in AX if i != a]
            ext = App.Vector(0, 0, 0)
            solids = []
            for ring in d["polys"]:
                pts = []
                for u, v in ring:
                    c = [0.0, 0.0, 0.0]
                    c[ua], c[va], c[a] = u, v, d["lo"] - 0.5
                    pts.append(App.Vector(*c))
                pts.append(pts[0])
                face = Part.Face(Part.makePolygon(pts))
                vec = [0.0, 0.0, 0.0]
                vec[a] = d["hi"] - d["lo"] + 1.0
                solids.append(face.extrude(App.Vector(*vec)))
            feat = doc.addObject("Part::Feature", "Dekor_" + name)
            feat.Shape = Part.makeCompound(solids)
            g_decor.addObject(feat)
            feat.Visibility = False
            decor_feats[name] = feat

    # ---- Zusammensetzen
    for name, (base, tools) in parts.items():
        cur = base
        if tools:
            tool = fuse(name + "_tools", tools)
            cur = cut(name + "_cut" if (name in ("lid",) or name in decor_feats) else name, base, tool,
                      final=not (name == "lid" or name in decor_feats))
        if name == "lid":
            cur = cut("lid_slotted", cur, slot)
            if name in decor_feats:
                cur = cut("lid", cur, decor_feats[name], final=True)
            else:
                g_parts.addObject(cur); cur.Label = "lid"
        elif name in decor_feats:
            cur = cut(name, cur, decor_feats[name], final=True)
        cur.Label = name
        cur.Visibility = True
    doc.recompute()
    return meta


# ----------------------------------------------------------------------------- Start
def main():
    import FreeCAD as App
    import Part
    here = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
    data = os.environ.get("TB_DATA", os.path.join(here, "..", "output", "3mm", "freecad_data.json"))
    if not os.path.exists(data) and App.GuiUp:       # GUI: Skriptpfad oft unbekannt -> Datei auswählen lassen
        from PySide import QtGui
        data = QtGui.QFileDialog.getOpenFileName(None, "freecad_data.json auswählen (Ordner output/3mm)", "", "JSON (*.json)")[0]
    if not data or not os.path.exists(data):
        raise SystemExit("freecad_data.json nicht gefunden - zuerst  python build.py  ausführen oder TB_DATA setzen")
    out = os.environ.get("TB_OUT", os.path.join(os.path.dirname(os.path.abspath(data)), "tissue_box.FCStd"))
    with open(data) as fh:
        cfg = json.load(fh)
    doc = App.newDocument("TissueBox")
    build(doc, Part, App, cfg)
    for o in doc.Objects:
        if o.State and "Invalid" in o.State:
            print("FEHLER bei", o.Name, o.State)
    doc.saveAs(os.path.abspath(out))
    print("gespeichert:", os.path.abspath(out))
    print("Teile:", ", ".join(o.Label for o in doc.getObject("Teile").Group))


if __name__ in ("__main__", "make_freecad"):
    try:
        import FreeCAD  # noqa: F401
        main()
    except ImportError:
        pass
