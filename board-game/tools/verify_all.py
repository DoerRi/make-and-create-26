"""Run the full verification for many wood thicknesses (the design must hold for all of them)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from boxgen import nest, verify
from make_box import build_design

ts = [float(a) for a in sys.argv[1:]] or [2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0]
rows, fail = [], False
for t in ts:
    t0 = time.time()
    d = build_design(t)
    try:
        sheets = [s for js in nest.build_sheets(d).values() for s in js]
        res = verify.run_all(d, sheets, verbose=False)
    except ValueError as e:
        print(f"T={t}: {e}"); fail = True; continue
    bad = [r for r in res if not r.ok]
    s = d.summary()
    print(f"T={t:>4} mm  box {s['outer_mm'][0]:.0f}x{s['outer_mm'][1]:.0f}x{s['outer_mm'][2]:.0f}  lid {s['lid_mm'][0]:.0f}x{s['lid_mm'][1]:.0f}  "
          f"sheets {len(sheets):2d}  checks {len(res)-len(bad)}/{len(res)} pass  ({time.time()-t0:.0f}s)")
    for r in bad:
        print("      FAIL:", r.name, "->", r.detail); fail = True
sys.exit(1 if fail else 0)
