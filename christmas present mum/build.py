#!/usr/bin/env python
"""Taschentuchbox (Weihnachts-/Winterdesign) -> Laser-SVGs, 3D-Modell und Konstruktions-Prüfung.

Beispiele:
    .venv/bin/python build.py                          # 3 mm Material
    .venv/bin/python build.py --thickness 4 --kerf 0.12
    .venv/bin/python build.py --text "Für Mama" --sheet 300x200
"""
import argparse
import json
import sys
from pathlib import Path

from tissuebox.params import Params
from tissuebox.geometry import build_panels
from tissuebox.decor import decorate
from tissuebox.checks import run_checks, solids_of
from tissuebox.solid import solid_mesh
from tissuebox import export, coupon


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    d = Params()
    ap.add_argument("--thickness", type=float, default=d.thickness, help="Materialstärke mm (Standard 3)")
    ap.add_argument("--kerf", type=float, default=d.kerf, help="Schnittbreite des Lasers mm (Standard 0.1)")
    ap.add_argument("--fit", type=float, default=d.fit, help="zusätzliches Spiel je Zinkenflanke mm (Standard 0)")
    ap.add_argument("--snap", type=float, default=d.snap, help="Höhe der Rastnasen am Deckel mm (0 = ohne Schnapper)")
    ap.add_argument("--lid-thickness", type=float, default=d.lid_thickness, help="Deckeldicke mm (0 = wie Material; dünner = mehr Spiel)")
    ap.add_argument("--inset-x", type=float, default=d.inset_x, help="Wände links/rechts sitzen so weit vom Ende zurück (Überstand von Boden/Deckel), mm")
    ap.add_argument("--inset-y", type=float, default=d.inset_y, help="Wände vorn/hinten sitzen so weit von der Seite zurück, mm")
    ap.add_argument("--tabs-long", type=int, default=d.tabs_long, help="Nasen am Boden je lange Wand (Aussparungen im Boden zum Rand offen)")
    ap.add_argument("--tabs-top", type=int, default=d.tabs_top, help="Nasen oben an den langen Wänden (in Leiste A)")
    ap.add_argument("--nose-curve", type=float, default=d.nose_curve, help="Wölbung der Wandnasen mm (-1 = Höhe des Überstands)")
    ap.add_argument("--tissue", default=f"{d.tissue_l:g}x{d.tissue_w:g}x{d.tissue_h:g}", help="Maximalmasse LxBxH mm der Packung")
    ap.add_argument("--play", type=float, default=d.play, help="Luft um die Packung mm")
    ap.add_argument("--text", default=d.text, help="Gravurtext auf der Vorderwand ('' = keiner)")
    ap.add_argument("--font", default=d.font, help="Pfad zu einer .ttf-Schrift")
    ap.add_argument("--sheet", default=f"{d.sheet_w:g}x{d.sheet_h:g}", help="Blattgrösse BxH mm des Lasers")
    ap.add_argument("--seed", type=int, default=d.seed)
    ap.add_argument("--out", default="", help="Ausgabeordner (Standard output/<dicke>mm)")
    a = ap.parse_args(argv)

    tl, tw, th = (float(x) for x in a.tissue.lower().split("x"))
    sw, sh = (float(x) for x in a.sheet.lower().split("x"))
    p = Params(thickness=a.thickness, kerf=a.kerf, fit=a.fit, snap=a.snap, lid_thickness=a.lid_thickness, tabs_top=a.tabs_top, tabs_long=a.tabs_long, nose_curve=a.nose_curve, inset_x=a.inset_x, inset_y=a.inset_y, tissue_l=tl, tissue_w=tw,
               tissue_h=th, play=a.play, text=a.text, font=a.font, sheet_w=sw, sheet_h=sh, seed=a.seed)
    p.validate()
    out = Path(a.out) if a.out else Path("output") / f"{p.thickness:g}mm"
    (out / "panels").mkdir(parents=True, exist_ok=True)

    panels, segs, corners = build_panels(p)
    decorate(panels, p)

    export.write_panel_svgs(panels, p, out / "panels")
    layout = export.write_sheets(panels, p, out)
    coupon.coupon_svg(p, out / "fit_test_coupon.svg")
    coupon.lid_test_svg(p, out / "lid_test.svg")

    solids = solids_of(panels)
    meshes = {n: solid_mesh(s) for n, s in solids.items()}
    import numpy as np
    export.write_stl(out / "assembly.stl", np.vstack(list(meshes.values())).astype("float32"))
    export.write_obj(out / "assembly.obj", meshes)
    export.write_previews(out, meshes, layout, p)
    export.write_freecad_data(out / "freecad_data.json", panels, p)

    results = run_checks(p, panels, segs, corners, sheets=len(layout))
    lines = [f"Taschentuchbox  |  Material {p.thickness:g} mm  |  Kerf {p.kerf:g} mm",
             f"Innenraum {p.inner_l:.1f} x {p.inner_w:.1f} x {p.inner_h:.1f} mm   Aussen {p.outer_l:.1f} x {p.outer_w:.1f} x {p.outer_h:.1f} mm", ""]
    for r in results:
        lines.append(f"[{r.status:4}] {r.name}: {r.msg}")
    report = "\n".join(lines)
    (out / "report.txt").write_text(report + "\n")
    (out / "params.json").write_text(json.dumps(p.as_dict(), indent=2))
    print(report)
    print(f"\nDateien: {out.resolve()}")
    return 1 if any(r.status == "FAIL" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
