#!/usr/bin/env python3
"""Builds output/T<thickness>mm/instructions.html  (self-contained page, images next to it)."""
import csv
import glob
import html
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from make_box import build_design  # noqa: E402


def main(out):
    S = json.load(open(os.path.join(out, "summary.json")))
    SC = json.load(open(os.path.join(out, "3d", "scene.json")))
    T = S["summary"]["thickness"]
    outer, inner, lid = S["summary"]["outer_mm"], S["summary"]["inner_mm"], S["summary"]["lid_mm"]
    imgs = os.path.join(out, "images")
    note = ""
    marker = os.path.join(imgs, "rendered_for_mm.txt")
    if not os.path.isdir(imgs):          # reuse illustrations rendered for another thickness
        others = sorted(glob.glob(os.path.join(ROOT, "output", "T*mm", "images")))
        if others:
            shutil.copytree(others[0], imgs)
            if not os.path.exists(marker):
                open(marker, "w").write(os.path.basename(os.path.dirname(others[0]))[1:-2])
    if os.path.isdir(imgs) and not os.path.exists(marker):
        open(marker, "w").write(f"{T:g}")
    if os.path.exists(marker):
        tt = open(marker).read().strip()
        if abs(float(tt) - T) > 1e-9:
            note = (f'<p class="tip">Illustrations were rendered for {tt} mm wood; with {T:g} mm wood proportions '
                    f'change slightly but the build is identical. Run <code>python make_box.py --render</code> to re-render them.</p>')
    have = lambda n: os.path.exists(os.path.join(imgs, n + ".jpg"))
    img = lambda n, alt="", cls="": (f'<img class="{cls}" src="images/{n}.jpg" alt="{html.escape(alt)}" loading="lazy">'
                                     if have(n) else "")
    d = build_design(T)
    P = d.P
    rows = ""
    for t in (2.0, 3.0, 4.0, 5.0, 6.0, 8.0):
        s = build_design(t).summary()
        cur = ' class="cur"' if abs(t - T) < 1e-9 else ""
        rows += (f"<tr{cur}><td>{t:g} mm</td><td>{s['outer_mm'][0]:.0f} × {s['outer_mm'][1]:.0f} × {s['outer_mm'][2]:.0f}</td>"
                 f"<td>{s['lid_mm'][0]:.0f} × {s['lid_mm'][1]:.0f}</td><td>{s['inner_mm'][2]:.0f}</td></tr>")

    sheet_html, tok_links = "", ""
    for key, sheets in S["sheets"].items():
        for sh in sheets:
            nm = sh["name"]
            if key.startswith("tokens_") and key != "tokens_all":
                tok_links += f'<li><a href="laser/sheets/{nm}.svg">{nm}</a> ({sh["parts"]} tokens)</li>'
                continue
            sheet_html += (f'<figure class="sheet"><a href="laser/sheets/{nm}.svg"><img src="laser/sheets/{nm}.svg" alt="{nm}" '
                           f'loading="lazy"></a><figcaption><b>{nm}</b> — {sh["parts"]} parts · '
                           f'<a href="laser/sheets/{nm}.svg">SVG</a> · <a href="laser/sheets/{nm}.dxf">DXF</a></figcaption></figure>')

    checks = "".join(f'<li class="{"ok" if c["ok"] else "bad"}"><span class="mark">{"✔" if c["ok"] else "✘"}</span> '
                     f'{html.escape(c["name"])}</li>' for c in S["checks"])
    n_ok = sum(c["ok"] for c in S["checks"])
    n_chk = len(S["checks"])
    chk_chip = f"<span>{n_ok}/{n_chk} automatic checks passed</span>" if n_chk else ""

    tips = {
        "bottom": "Keep the <b>nicer face up</b> – it becomes the inside of the box floor.",
        "front": "Dry-fit first (without glue). A small bead of wood glue on each tab is enough.",
        "left": "The corner fingers must interleave completely. If they are tight, wiggle – never hammer. Tap with a rubber mallet through a scrap block if needed.",
        "back": "Check that the box lies flat and the diagonals are equal before the glue sets.",
        "right": "The right wall is <b>low on purpose</b>: the A4 pad and the lid slide out over it. Wipe off glue squeeze-out with a damp cloth; rubber bands or clamps for 30 min.",
        "crate_cols": "The crate is <b>not glued</b>. The long dividers have their slots at the <b>top</b>.",
        "crate_rows": "The short dividers have their slots at the <b>bottom</b>. Push down until the top edges are flush.",
        "ledge": "Spread glue on the wall tops only (not on the crate!). The <b>open side of the U points to the right</b>.",
        "spacer": "Same orientation as the ledge. The opening of this frame is the groove the lid slides in.",
        "lip": "The lid is your gauge: lay it into the groove wrapped in <b>one sheet of printer paper</b>, glue the lip frame on and pull the lid out again before the glue sets. If the lid is later too tight, sand its edges; if loose, use two sheets next time.",
        "pieces": "One colour per row, front to back: " + ", ".join(f"{p[0]} ({p[1].lower()})" for p in SC["powers"]) + ". Per row: 2 stacks of circles, 1 stack of ships, 1 stack of squares.",
        "pad": "The pad lies on top of the piece layer. Use a normal A4 block or just loose paper (orders for Diplomacy).",
        "lid": "Either side up. Pull it out with a finger in the hole, turn it over (the hole stays on the right) and slide it back in – the game changes.",
    }
    steps_html = ""
    for i, st in enumerate(SC["steps"]):
        n = st["id"]
        name = f"step_{i + 1:02d}_{n}"
        glue = '<span class="badge glue">glue</span>' if st["glue"] else '<span class="badge noglue">no glue</span>'
        steps_html += (f'<section class="step" id="s{i + 1}"><div class="num">{i + 1}</div><div class="body">'
                       f'<h3>{html.escape(st["title"])} {glue}</h3><p>{html.escape(st["text"])}</p>'
                       f'<p class="tip">{tips.get(n, "")}</p></div><div class="pic">{img(name, st["title"])}</div></section>')

    prow = ""
    for r in csv.DictReader(open(os.path.join(out, "parts_list.csv"))):
        prow += (f"<tr><td>{r['part']}</td><td>{r['kind']}</td><td>{r['count']}</td>"
                 f"<td>{float(r['size_mm_w']):.1f} × {float(r['size_mm_h']):.1f}</td></tr>")
    sw = "".join(f'<span class="sw" style="background:{p[2]}"></span>{p[0]} ({p[1].lower()})&nbsp;&nbsp; ' for p in SC["powers"])
    per = P.n_army + P.n_ship + P.n_cav
    lid_open = P.hole_d

    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Diplomacy + Risk sliding-lid box – build instructions ({T:g} mm wood)</title>
<style>
:root{{--bg:#faf7f2;--ink:#2b2118;--mut:#6d5f52;--acc:#b5651d;--card:#fff;--line:#e4d9cc;--ok:#2e7d32;--bad:#c62828}}
*{{box-sizing:border-box}} body{{margin:0;font:16px/1.55 system-ui,Segoe UI,Roboto,sans-serif;color:var(--ink);background:var(--bg)}}
header{{background:linear-gradient(135deg,#3b2a1a,#7a4a21);color:#fff;padding:40px 20px 30px}}
.wrap{{max-width:1080px;margin:0 auto;padding:0 20px}} header .wrap{{padding:0}}
h1{{margin:0 0 6px;font-size:2rem}} h2{{margin:44px 0 12px;font-size:1.5rem;border-bottom:2px solid var(--line);padding-bottom:6px}} h3{{margin:0 0 6px}}
.sub{{opacity:.85}} .hero{{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:18px}} .hero img{{width:100%;border-radius:10px;box-shadow:0 6px 20px #0006}}
.chips span{{display:inline-block;background:#ffffff22;border-radius:20px;padding:3px 12px;margin:4px 6px 0 0;font-size:.9rem}}
img{{max-width:100%}} .card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 20px;margin:12px 0}}
table{{border-collapse:collapse;width:100%;font-size:.93rem}} th,td{{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left}} th{{background:#f1e9de}} tr.cur td{{background:#fff3dd;font-weight:600}}
code,pre{{background:#2b2118;color:#f6e7d4;border-radius:6px}} code{{padding:1px 6px}} pre{{padding:12px 16px;overflow:auto}}
.step{{display:grid;grid-template-columns:48px 1fr 1.2fr;gap:16px;align-items:start;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin:14px 0}}
.num{{width:42px;height:42px;border-radius:50%;background:var(--acc);color:#fff;font-weight:700;display:flex;align-items:center;justify-content:center;font-size:1.2rem}}
.pic img{{width:100%;border-radius:8px}} .tip{{color:var(--mut);font-size:.93rem}}
.badge{{font-size:.7rem;border-radius:10px;padding:2px 9px;vertical-align:middle;color:#fff}} .glue{{background:#c0392b}} .noglue{{background:#7f8c8d}}
.sheets{{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:14px}} figure.sheet{{margin:0;background:#fff;border:1px solid var(--line);border-radius:10px;padding:8px}} figure.sheet img{{width:100%;background:#fff}} figcaption{{font-size:.85rem;color:var(--mut)}}
.checks{{list-style:none;padding:0}} .checks li{{padding:4px 0}} .ok .mark{{color:var(--ok);font-weight:700}} .bad .mark{{color:var(--bad);font-weight:700}}
.sw{{display:inline-block;width:14px;height:14px;border-radius:50%;margin-right:4px;vertical-align:-2px;border:1px solid #0003}}
.two{{display:grid;grid-template-columns:1fr 1fr;gap:14px}} .warn{{border-left:5px solid var(--acc)}}
.legend td:first-child{{white-space:nowrap}}
@media(max-width:800px){{.hero,.two{{grid-template-columns:1fr}} .step{{grid-template-columns:42px 1fr}} .step .pic{{grid-column:1/-1}}}}
@media print{{header{{background:#fff;color:#000}} .step{{break-inside:avoid}}}}
</style></head><body>
<header><div class="wrap"><h1>Diplomacy &amp; Risk — sliding-lid box</h1>
<div class="sub">Laser-cut build instructions · designed for <b>{T:g} mm</b> wood · A4 format</div>
<div class="chips"><span>Box {outer[0]:.0f} × {outer[1]:.0f} × {outer[2]:.0f} mm (holds an A4 pad)</span><span>Sliding lid {lid[0]:.0f} × {lid[1]:.0f} mm, engraved both sides</span>
<span>{P.n_colours} colours × {per} tokens = {P.n_colours * per} tokens</span>{chk_chip}</div>
<div class="hero">{img('hero_diplomacy', 'Closed box, Diplomacy side up')}{img('hero_risk', 'Closed box, Risk side up')}</div></div></header>
<div class="wrap">

<h2>1 · The idea</h2>
<div class="card"><p>The <b>lid is the game board</b>: one flat wooden plate, engraved on both faces – <b>Europe 1901 (Diplomacy)</b> on one side,
the <b>world map (Risk)</b> on the other. It <b>slides out to the right</b> in a groove (pull it with a finger in the hole), you turn it over and slide it back in – the game changes.
The box has <b>DIN A4 format</b> (inside {inner[0]:.0f} × {inner[1]:.0f} mm): under the lid lies room for an <b>A4 pad or paper</b> (it slides out to the right as well),
below that the tokens of all colours in a slot-together crate, plus a well for the Risk cards ({P.card[0]:.0f} × {P.card[1]:.0f} mm), one for dice and a big one for rules and pencils.</p>
<p><b>Pieces – flat laser-cut tokens, shared by both games.</b> The country symbol is engraved on every token; the colour (paint the tops, or leave natural) is a bonus:</p>
<table class="legend"><tr><th>Token</th><th>Diplomacy</th><th>Risk</th><th>per colour</th></tr>
<tr><td>Circle Ø {P.token_d:g} mm</td><td>Army</td><td>Infantry (1)</td><td>{P.n_army}</td></tr>
<tr><td>Rectangle {P.ship_w:g} × {P.ship_l:g} mm (ship)</td><td>Fleet</td><td>Artillery (10)</td><td>{P.n_ship}</td></tr>
<tr><td>Square {P.cav_s:g} mm, marked "5"</td><td>—</td><td>Cavalry (5)</td><td>{P.n_cav}</td></tr></table>
<p>Symbols: Austria shield · England Tudor rose · France fleur-de-lis · Germany iron cross · Italy star · Russia crown · Turkey crescent &amp; star.
Colours: {sw}. Risk uses six of the seven.</p>
{img('pieces', 'The tokens', 'full')}</div>

<h2>2 · Before you cut</h2>
<div class="card warn"><ol>
<li><b>Measure your wood</b> with calipers (3–4 places, take the average). Plywood is rarely exactly its label.</li>
<li>Open <code>config.py</code> and set <code>MATERIAL_THICKNESS</code> (the only number you must change). Set <code>BED_SIZE</code> to your laser's usable area – the lid and bottom plate are about {outer[0]:.0f} × {outer[1]:.0f} mm, so you need a bed of at least 330 × 240 mm.</li>
<li>Run <pre>python make_box.py</pre> (or <code>python make_box.py --thickness 4.2 --bed 400x300</code>). Everything below is re-computed and <b>re-verified</b>; it takes a few minutes.</li>
<li>Cut <code>laser/00_test_coupon.svg</code> first (a few minutes). Push a strip of your wood into the slots and pick the one that is snug. If it is not the third one (+0.00), set <code>FIT</code> in <code>config.py</code> and re-run. Tune <code>KERF</code> if even the tight slots are loose/tight.</li></ol>
<p>Box size for different woods (the interior always stays A4 + {P.pad_margin:g} mm; only walls and height change):</p>
<table><tr><th>Wood</th><th>Box (W × D × H mm)</th><th>Lid (mm)</th><th>Token layer height</th></tr>{rows}</table></div>

<h2>3 · Laser files</h2>
<div class="card"><table>
<tr><th>Colour in file</th><th>Meaning</th></tr>
<tr><td><span style="color:#f00"><b>■ red</b></span> 0.1 mm line</td><td>cut through</td></tr>
<tr><td><b>■ black</b> filled areas</td><td>raster engrave (maps, token symbols)</td></tr>
<tr><td><span style="color:#00f"><b>■ blue</b></span> line</td><td>vector score (unused by default)</td></tr>
<tr><td><span style="color:#999"><b>■ grey dashed</b></span></td><td>guide only – delete or hide, do not cut</td></tr></table>
<p>Files are in <code>laser/</code> as <b>SVG</b> (recommended) and <b>DXF</b>, in millimetres. Kerf compensation is already applied
(cut paths are offset by half the kerf so parts come out at their exact size). Use your machine's preset for plywood of this thickness and test on scrap.
On files with engraving: engrave first, cut afterwards (most laser software does this by colour order).</p>
<h3>Box, frames and crate  /  all tokens</h3><div class="sheets">{sheet_html}</div>
<h3>Tokens per colour (to cut each colour from its own sheet / acrylic instead)</h3><ul>{tok_links}</ul>
<h3>The lid — two jobs on one stock sheet ({S['lid_stock_mm'][0]:.0f} × {S['lid_stock_mm'][1]:.0f} mm)</h3>
<ol><li>Place a plain sheet in the top-left corner of the bed (against corner stops, so you can put it back exactly). Run <code>lid/lid_job1_RISK_side_engrave_only.svg</code> – engrave only, <b>no cutting</b>.</li>
<li>Flip the sheet over <b>about its horizontal axis</b> (top edge becomes bottom edge) and push it into the same corner. Run <code>lid/lid_job2_DIPLOMACY_side_engrave_and_cut.svg</code> – engrave, then cut the lid out.</li></ol>
<p>Both faces are drawn the right way round for the player when they slide the lid in; the finger hole stays on the right side either way up. The 3.6 mm edge strip on three sides disappears under the lip, so no art is placed there.</p></div>

<h2>4 · What was verified automatically</h2>
<div class="card"><ul class="checks">{checks}</ul>
<p class="tip">The checks run on the same 3-D model that produced the laser files: parts are extruded to their thickness and sampled at 0.15 mm; every insertion is replayed along its path – including the lid sliding out of its groove (both sides up) and the A4 pad sliding out under the ledge. Deliberately broken test designs (tabs too fat, groove too tight, pad too big …) are rejected by the same checks.
What cannot be checked in software: the exact thickness and kerf of <i>your</i> wood – that is what the test coupon is for.</p></div>

<h2>5 · Build it</h2>
<p>Tools: wood glue, damp cloth, rubber bands or clamps, rubber mallet, fine sandpaper, a sheet of printer paper. {note}{img('exploded', 'Exploded view', 'full')}</p>
{steps_html}
<div class="card">{img('lid_flip', 'Turning the lid over', 'full')}</div>

<h2>6 · Playing</h2>
<div class="two"><div class="card"><h3>Diplomacy side</h3><p>75 provinces with 3-letter abbreviations, 34 supply centres (◉), each power's home area hatched differently (legend on the lid, with its symbol).
Circles = armies, rectangles = fleets. Orders go on the A4 pad.</p></div>
<div class="card"><h3>Risk side</h3><p>42 territories in 6 continents (each hatched differently, bonus armies in the legend), dashed lines are sea routes (Alaska ↔ Kamchatka wraps around the edges).
Circle = infantry (1), square = cavalry (5), rectangle = artillery (10).</p></div></div>
{img('open_box', 'Open box: lid and pad pulled out', 'full')}
<p class="tip">The map borders are stylised (computed from real coastlines + hand-placed province centres) – accurate enough to play, not a cartographic copy of the published boards.</p>

<h2>7 · Troubleshooting &amp; adjusting</h2>
<div class="card"><ul>
<li><b>Joints too tight:</b> increase <code>FIT</code> (0.15–0.2) or <code>KERF</code>. <b>Too loose:</b> decrease them (0.05). Re-run and re-cut only the parts you need (every sheet is independent).</li>
<li><b>Lid binds / rattles:</b> <code>LID_CLEARANCE</code> (side gap) and <code>GROOVE_PLAY</code> (vertical, adjusted with paper when gluing the lip). Plywood thickness varies – a little sanding of the lid edges is normal. The lid cannot slide out by itself downwards or up, only to the right; if you want it to stay shut in a bag, put a rubber band around the box.</li>
<li><b>Different wood?</b> Just change <code>MATERIAL_THICKNESS</code>: finger length, tabs, slots, divider height and box height follow.</li>
<li><b>Other paper size:</b> <code>PAD_SIZE</code> in <code>config.py</code> (A5 = 210, 148). The box interior is the pad + <code>PAD_MARGIN</code>.</li>
<li><b>Smaller laser bed:</b> <code>python make_box.py --bed 400x300</code>. If a part is larger than the bed the script stops and tells you which one.</li>
<li><b>More / fewer tokens:</b> <code>ARMIES_PER_COLOUR</code>, <code>SHIPS_PER_COLOUR</code>, <code>CAVALRY_PER_COLOUR</code>, <code>COLOURS</code>, <code>TOKENS_PER_STACK</code>.</li>
<li><b>Your own map art:</b> replace <code>assets/maps/diplomacy.json</code> / <code>risk.json</code> (or edit <code>tools/build_maps.py</code>) – the lid files are re-generated, the box does not change.</li>
<li><b>3-D model:</b> <code>3d/assembly.glb</code> opens in any 3-D viewer (Windows 3D Viewer, Blender, online glTF viewers).</li></ul></div>

<h2>8 · Parts list</h2>
<div class="card"><table><tr><th>Part</th><th>Kind</th><th>Qty</th><th>Size (mm)</th></tr>{prow}</table></div>
<p class="tip">Coastlines: Natural Earth (public domain). Text font: DejaVu Sans (free licence). Generated by <code>make_box.py</code>.</p>
</div></body></html>"""
    with open(os.path.join(out, "instructions.html"), "w") as f:
        f.write(page)
    print("wrote", os.path.join(out, "instructions.html"))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "output", "T3mm"))
