#!/usr/bin/env python3
"""Generate every laser file, verify the design, export the 3-D model.

    python make_box.py                      # uses config.MATERIAL_THICKNESS
    python make_box.py --thickness 4.2      # override
    python make_box.py --bed 400x300        # smaller laser
    python make_box.py --no-verify          # skip the (slow) checks
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
from boxgen import export, maps, nest, verify
from boxgen.design import COLOURS, POWERS, Design, Params


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--thickness", type=float, default=config.MATERIAL_THICKNESS, help="wood thickness in mm")
    ap.add_argument("--kerf", type=float, default=config.KERF)
    ap.add_argument("--fit", type=float, default=config.FIT)
    ap.add_argument("--bed", default=f"{config.BED_SIZE[0]:.0f}x{config.BED_SIZE[1]:.0f}")
    ap.add_argument("--out", default=None, help="output folder (default output/T<thickness>mm)")
    ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--no-3d", action="store_true", help="skip the 3-D (glb) export")
    ap.add_argument("--no-dxf", action="store_true")
    ap.add_argument("--render", action="store_true", help="also render the pictures with Blender (slow, optional)")
    ap.add_argument("--no-html", action="store_true", help="skip the HTML instructions")
    return ap.parse_args()


def build_design(thickness, kerf=config.KERF, fit=config.FIT, bed=config.BED_SIZE):
    P = Params(T=thickness, kerf=kerf, fit=fit, slide=config.SLIDE_FIT, lid_clear=config.LID_CLEARANCE,
               groove_gap=config.GROOVE_PLAY, pad=tuple(config.PAD_SIZE), pad_margin=config.PAD_MARGIN,
               pad_h=config.PAD_SPACE_HEIGHT, bed=tuple(bed), n_colours=config.COLOURS,
               n_army=config.ARMIES_PER_COLOUR, n_ship=config.SHIPS_PER_COLOUR, n_cav=config.CAVALRY_PER_COLOUR,
               stack_n=config.TOKENS_PER_STACK)
    d = Design(P)
    maps.apply_lid_art(d)
    return d


def main():
    a = parse_args()
    bw, bh = (float(v) for v in a.bed.lower().split("x"))
    t0 = time.time()
    d = build_design(a.thickness, a.kerf, a.fit, (bw, bh))
    T = d.P.T
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(__file__)), "output", f"T{T:g}mm")
    os.makedirs(out, exist_ok=True)
    print(f"\n=== Diplomacy + Risk flip-lid box   wood = {T} mm, kerf = {d.P.kerf} mm, bed = {bw:.0f}x{bh:.0f} ===")
    s = d.summary()
    print(f"  outer size  {s['outer_mm'][0]} x {s['outer_mm'][1]} x {s['outer_mm'][2]} mm   "
          f"lid {s['lid_mm'][0]} x {s['lid_mm'][1]} mm")

    try:
        jobs = nest.build_sheets(d)
    except ValueError as e:
        print("\nERROR:", e)
        print("Your laser bed is too small for this box. Reduce the box or use a larger bed.")
        sys.exit(2)
    all_sheets = [sh for js in jobs.values() for sh in js]
    formats = ("svg",) if a.no_dxf else ("svg", "dxf")

    # ---- verification -----------------------------------------------------------------------
    results = []
    if not a.no_verify:
        print("\nVerification:")
        results = verify.run_all(d, all_sheets)
        failed = [r for r in results if not r.ok]
        if failed:
            print(f"\n*** {len(failed)} CHECK(S) FAILED - files are written but DO NOT cut before fixing ***")

    # ---- laser files ------------------------------------------------------------------------
    sd = os.path.join(out, "laser")
    for f in os.listdir(out) if os.path.isdir(out) else []:
        pass
    export.write_coupon(d, sd)
    for key, sheets in jobs.items():
        for sh in sheets:
            export.write_sheet(sh, os.path.join(sd, "sheets"), formats)
    sw, sh_ = export.write_lid_jobs(d, os.path.join(sd, "lid"))
    export.write_parts_csv(d, os.path.join(out, "parts_list.csv"))

    # ---- 3-D --------------------------------------------------------------------------------
    if not a.no_3d:
        os.makedirs(os.path.join(out, "3d"), exist_ok=True)
        meta = export.write_glb(d, os.path.join(out, "3d", "assembly.glb"), os.path.join(out, "3d", "assembly.obj"))
        export.write_lid_textures(d, os.path.join(out, "3d"))
        from boxgen.assembly import steps as _steps
        st = [dict(id=x.id, title=x.title, text=x.text, glue=x.glue,
                   moves=[dict(names=m.names, direction=list(m.direction), dist=m.dist) for m in x.moves])
              for x in _steps(d)]
        with open(os.path.join(out, "3d", "scene.json"), "w") as f:
            json.dump(dict(parts=meta, summary=s, colours=COLOURS, powers=POWERS, steps=st,
                           lid=dict(bounds=list(d.lid_bounds), z=d.z_lid, t=T, hole=list(d.hole_center)),
                           box=dict(x=d.X_out, y=d.Y_out, z=d.H_total)), f, indent=1)

    summary = dict(summary=s, sheets={k: [dict(name=sh.name, parts=len(sh.items)) for sh in v] for k, v in jobs.items()},
                   lid_stock_mm=[round(sw, 1), round(sh_, 1)],
                   checks=[dict(name=r.name, ok=r.ok, detail=r.detail) for r in results])
    with open(os.path.join(out, "summary.json"), "w") as f:
        json.dump(summary, f, indent=1)

    if a.render and not a.no_3d:
        import shutil
        import subprocess
        if shutil.which("blender"):
            print("Rendering with Blender ...")
            subprocess.run(["blender", "-b", "-P", os.path.join(os.path.dirname(os.path.abspath(__file__)), "render", "render.py"),
                            "--", os.path.join(out, "3d"), os.path.join(out, "images"), "all", "1500", "96"],
                           check=False, capture_output=True)
        else:
            print("blender not found - skipping renders")
    if not a.no_html and not a.no_3d:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
        import make_instructions
        make_instructions.main(out)

    n = sum(len(v) for v in jobs.values())
    print(f"\nWrote {n} laser sheets + lid jobs + test coupon to {os.path.relpath(out)}  ({time.time() - t0:.0f}s)")
    for k, v in jobs.items():
        print(f"   {k:28s} {len(v)} sheet(s)  " + ", ".join(f"{sh.name}:{len(sh.items)}" for sh in v))
    print(f"   lid stock sheet needed: {sw:.0f} x {sh_:.0f} mm")
    if results and any(not r.ok for r in results):
        sys.exit(1)


if __name__ == "__main__":
    main()
