# Diplomacy + Risk sliding-lid box (laser cut, parametric, A4 format)

One wooden box in **DIN A4 format** (outer 311 x 224 x 52 mm at 3 mm wood).
The **lid is the game board** and *slides out to the right*: Europe 1901 (Diplomacy) on one face, the world map (Risk) on the other.
Turn it over, slide it back in – the game changes. Under the lid there is room for an **A4 pad** (also slides out to the right),
below that a slot-together crate with the **flat laser-cut tokens** (circle = army/infantry, 10x20 mm rectangle = ship = fleet/artillery,
square = Risk cavalry; the country symbol is engraved on every token), a well for the Risk cards, one for dice and a big one for rules.

## Quick start
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
# 1. measure your wood with calipers, put the number into config.py  (MATERIAL_THICKNESS)
# 2. generate + verify everything (a few minutes)
.venv/bin/python make_box.py                      # or: --thickness 4.2 --bed 400x300
```
Results go to `output/T<thickness>mm/` (ready-made sets for 3, 4, 5 and 6 mm are included):

| path | what |
|---|---|
| `instructions.html` | build instructions with pictures (open in a browser) |
| `laser/sheets/*.svg|dxf` | nested cutting sheets (red = cut, black = engrave) |
| `laser/lid/*.svg|dxf` | the two-sided lid in two jobs |
| `laser/00_test_coupon.svg` | cut this first to calibrate FIT / KERF for your wood |
| `3d/assembly.glb` / `.obj` | 3-D model (any viewer / Blender) |
| `images/*.jpg` | renders (Blender; `--render` to redo) |
| `parts_list.csv`, `summary.json` | parts, sizes, verification results |

## The one number
`config.py -> MATERIAL_THICKNESS`. Finger joints, tabs, slots, divider height and box height are all derived from it
(the interior always stays A4 + `PAD_MARGIN`). Also in `config.py`: kerf, fit, lid clearance, pad size, laser bed size, token counts.

## Verification (`boxgen/verify.py`)
Run automatically by `make_box.py` (skip with `--no-verify`), and for many thicknesses with `python tools/verify_all.py 2 3 4 5 6 8`.
Checks: outlines, bed fit, token / card / pad fit, lid slides out to the right (both sides up) but cannot be lifted out, A4 pad slides out,
3-D interference of all parts, every insertion replayed along a collision-free path in the documented build order,
every token stack can be lifted out, joint engagement, connectivity, nested sheet layout.

## Code layout
`boxgen/design.py` (model) · `symbols.py` (country emblems) · `nest.py` (sheet packing) · `export.py` (SVG/DXF/GLB) ·
`verify.py` · `assembly.py` (build order) · `maps.py` + `tools/build_maps.py` (lid art from Natural Earth coastlines) ·
`render/render.py` (Blender) · `tools/make_instructions.py` (HTML).
