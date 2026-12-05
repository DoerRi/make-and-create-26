# -*- coding: utf-8 -*-
"""Test OHNE FreeCAD: ersetzt FreeCAD durch eine Attrappe, wertet alle Ausdrücke numerisch aus und
vergleicht die entstandenen Teile (Basisbox minus Aussparungen) mit dem geprüften Python/Shapely-Modell.

    .venv/bin/python freecad/selftest.py
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

from shapely.geometry import box as sbox
from shapely.ops import unary_union

import make_freecad as mf
from tissuebox.params import Params
from tissuebox.geometry import build_panels, plane_axes


class Obj:
    def __init__(self, typ, name):
        self.TypeId, self.Name, self.Label = typ, name, name
        self.expr, self.cells, self.alias, self.Group, self.Visibility = {}, {}, {}, [], True

    def setExpression(self, prop, e): self.expr[prop] = e
    def set(self, cell, v): self.cells[cell] = v
    def setAlias(self, cell, a): self.alias[a] = cell
    def addObject(self, o): self.Group.append(o)


class Doc:
    def __init__(self): self.objs = []
    def addObject(self, typ, name):
        o = Obj(typ, name); self.objs.append(o); return o
    def recompute(self): pass


def sheet_values(sheet, params):
    """Eingaben + Tabellenformeln auswerten -> {alias: Zahl in mm}."""
    P = {}
    for alias, cell in sheet.alias.items():
        v = sheet.cells[cell]
        if not v.startswith("="):
            P[alias] = float(v.split()[0])
    for alias, label, formula in mf.DERIVED:
        e = formula[1:].replace(";", ",").replace("^", "**").replace(" mm", "")
        P[alias] = eval(e, {"min": min, "max": max}, dict(P))
    return P


def ev(expr, P):
    e = re.sub(r"Params\.(\w+)", r"P['\1']", expr).replace(" mm", "").replace("^", "**")
    return eval(e, {"P": P})


def box_of(o, P):
    g = lambda k: ev(o.expr[k], P)
    lo = [g("Placement.Base.x"), g("Placement.Base.y"), g("Placement.Base.z")]
    hi = [lo[0] + g("Length"), lo[1] + g("Width"), lo[2] + g("Height")]
    return lo, hi


def proj(lo, hi, axis):
    a, b = plane_axes(axis)
    return sbox(lo[a], lo[b], hi[a], hi[b])


def run(thickness, snap=None):
    cfg = json.load(open(os.path.join(HERE, "..", "output", "3mm", "freecad_data.json")))
    cfg["params"]["thickness"] = thickness
    cfg["decor"] = {}
    doc = Doc()
    meta = mf.build(doc, None, None, cfg, with_decor=False)
    sheet = next(o for o in doc.objs if o.TypeId == "Spreadsheet::Sheet")
    P = sheet_values(sheet, cfg["params"])

    p = Params(thickness=thickness, inset_x=cfg['params']['inset_x'], inset_y=cfg['params']['inset_y'])
    assert abs(p.nose_h - cfg['params']['nose_curve']) < 1e-9
    panels, _, _ = build_panels(p)
    # alle Boxen und Zylinder: positive Masse
    bad = []
    for o in doc.objs:
        if o.TypeId == "Part::Box":
            lo, hi = box_of(o, P)
            if min(h - l for l, h in zip(lo, hi)) <= 0:
                bad.append(o.Name)
        elif o.TypeId == "Part::Cylinder":
            if ev(o.expr["Radius"], P) <= 0 or ev(o.expr["Height"], P) <= 0:
                bad.append(o.Name)
    worst = {}
    for name, m in meta.items():
        pn = panels[name]
        blo, bhi = box_of(m["base"], P)
        poly = proj(blo, bhi, pn.axis)
        tools = [proj(*box_of(tl, P), pn.axis) for tl in m["tools"]]
        mine = poly.difference(unary_union(tools)) if tools else poly
        ref = pn.native(pn.view_poly.intersection(sbox(0, 0, pn.U, pn.V)))     # ohne Rastnasen
        if name == "rail_c":    # Mulden (Kreissegmente) fehlen im Vergleich
            ref = ref.union(unary_union([]))
        worst[name] = mine.symmetric_difference(ref).area
        # Dicke/Lage entlang der Normalen
        lo_a, hi_a = blo[pn.axis], bhi[pn.axis]
        assert abs(lo_a - pn.lo) < 1e-6 and abs(hi_a - pn.hi) < 1e-6, (name, lo_a, hi_a, pn.lo, pn.hi)
    # Wandnasen: Bogenscheitel genau bei Aussenfläche der langen Wand minus Bogenhöhe, Sehne = Nasenbreite
    import math
    dy, h = P["inset_y"], min(P["inset_y"], P["nose_curve"])
    ncaps = 0
    for name in ("left", "right"):
        for cyl, other in meta[name].get("caps", []):
            R, cy = ev(cyl.expr["Radius"], P), ev(cyl.expr["Placement.Base.y"], P)
            apex = cy - R if other == "front" else cy + R
            expect = dy - h if other == "front" else P["outer_w"] - dy + h
            chord = 2 * math.sqrt(R * R - (R - h) ** 2)
            assert abs(apex - expect) < 1e-6, (name, other, apex, expect)
            assert abs(chord - P["tw_v"]) < 1e-6, (name, chord, P["tw_v"])
            ncaps += 1
    assert ncaps == 4, ncaps
    # Ableitung: Aussenmasse
    assert abs(P["outer_l"] - p.outer_l) < 1e-9 and abs(P["outer_h"] - p.outer_h) < 1e-9
    return bad, worst


if __name__ == "__main__":
    ok = True
    for t in (2.0, 3.0, 4.0, 6.0):
        bad, worst = run(t)
        # rail_c: Referenz enthält Mulden (≈5 mm^2) -> Toleranz
        fails = {k: v for k, v in worst.items() if v > (8.0 if k == "rail_c" else 1e-6)}
        status = "OK " if not bad and not fails else "FEHLER"
        ok &= status == "OK "
        print(f"t={t:g} mm: {status} Boxen mit Mass <= 0: {bad or '-'}; Abweichung zum Python-Modell (mm^2): "
              + ", ".join(f"{k}={v:.3f}" for k, v in worst.items()))
    sys.exit(0 if ok else 1)
