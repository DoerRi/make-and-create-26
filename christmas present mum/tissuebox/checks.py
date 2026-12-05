"""Prüfungen: Passung der Taschentuchpackung, 3D-Konstruierbarkeit, Laser-Fertigbarkeit."""
import itertools
from dataclasses import dataclass
import numpy as np
import shapely
from shapely.geometry import box as sbox

from .geometry import NAMES, plane_axes
from .solid import Solid, box_solid, intersection_volume

TOL = 1e-4   # mm^3


@dataclass
class Result:
    name: str
    status: str   # PASS | WARN | FAIL
    msg: str


def solids_of(panels):
    return {n: Solid(pn.axis, pn.lo, pn.hi, pn.native()) for n, pn in panels.items()}


def run_checks(p, panels, segs, corners, sheets=None):
    R = []
    t = p.thickness
    OL, OW, OH, Hl = p.outer_l, p.outer_w, p.outer_h, p.wall_h
    S = solids_of(panels)

    # 1 -- Aussenmasse
    bb = np.array([[1e9] * 3, [-1e9] * 3])
    for pn in panels.values():
        b = pn.sim_poly().bounds
        lo, hi = [0.0] * 3, [0.0] * 3
        a1, a2 = plane_axes(pn.axis)
        lo[a1], lo[a2], lo[pn.axis] = b[0], b[1], pn.lo
        hi[a1], hi[a2], hi[pn.axis] = b[2], b[3], pn.hi
        bb[0] = np.minimum(bb[0], lo); bb[1] = np.maximum(bb[1], hi)
    dims = bb[1] - bb[0]
    ok = np.allclose(dims, [OL, OW, OH], atol=1e-6) and np.allclose(bb[0], 0, atol=1e-6)
    R.append(Result("Aussenmasse", "PASS" if ok else "FAIL",
                    f"zusammengebaut {dims[0]:.2f} x {dims[1]:.2f} x {dims[2]:.2f} mm (Soll {OL:.2f} x {OW:.2f} x {OH:.2f})"))

    # 2 -- Taschentuchpackung passt (3D-Kollision mit allen Teilen)
    cav = (OL - 2 * (t + p.inset_x), OW - 2 * (t + p.inset_y), p.inner_h)
    for label, (tl, tw) in (("Maximalmass", (p.tissue_l, p.tissue_w)), ("kleinste Variante", (p.tissue_l_min, p.tissue_w_min))):
        lo = ((OL - tl) / 2, (OW - tw) / 2, t)
        hi = (lo[0] + tl, lo[1] + tw, t + p.tissue_h)
        blk = box_solid(lo, hi)
        bad = {n: v for n in NAMES if (v := intersection_volume(blk, S[n])) > TOL}
        R.append(Result(f"Packung passt ({label})", "FAIL" if bad else "PASS",
                        f"{tl/10:.1f} x {tw/10:.1f} x {p.tissue_h/10:.1f} cm; Luft L {cav[0]-tl:.1f} / B {cav[1]-tw:.1f} / H {cav[2]-p.tissue_h:.1f} mm"
                        + (f"; Kollision mit {', '.join(bad)}" if bad else "")))
    lid = panels["lid"]
    sl = min(lid.cuts, key=lambda c: abs(c.centroid.x + lid.offset[0] - OL / 2) + abs(c.centroid.y + lid.offset[1] - OW / 2))
    sx0, sy0, sx1, sy1 = sl.bounds
    # Öffnung muss ganz im sichtbaren Bereich (Öffnung von Leiste B) liegen und über der Packung
    vis = sbox(p.inset_x + t + p.rail_overlap - lid.offset[0], p.inset_y + t + p.rail_overlap - lid.offset[1],
               OL - lid.offset[0] + 1, OW - p.inset_y - t - p.rail_overlap - lid.offset[1])
    inside = vis.contains(sl)
    R.append(Result("Entnahmeöffnung", "PASS" if (sx1 - sx0 >= 100 and sy1 - sy0 >= 30 and inside) else "FAIL",
                    f"{(sx1-sx0)/10:.1f} x {(sy1-sy0)/10:.1f} cm, {'frei sichtbar' if inside else 'von Leiste B verdeckt!'}"))

    # 3 -- Überschneidungen (geschlossener Zustand, mit Rastnasen)
    worst, wp, npairs = 0.0, None, 0
    for a, b in itertools.combinations(NAMES, 2):
        npairs += 1
        v = intersection_volume(S[a], S[b])
        if v > worst:
            worst, wp = v, (a, b)
    R.append(Result("Keine Überschneidung der Teile", "PASS" if worst <= TOL else "FAIL",
                    f"alle {npairs} Teilepaare kollisionsfrei" if worst <= TOL else f"{worst:.3f} mm^3 zwischen {wp}"))

    # 4 -- Nasen/Aussparungen füllen alle Kanten lückenlos
    gap = 0.0
    for s in list(segs) + list(corners):
        bx = box_solid(s.lo, s.hi)
        gap += bx.volume() - sum(intersection_volume(bx, S[n]) for n in NAMES)
    nb = sum(s.n - 1 for s in segs if s.i == 0)
    exp = nb * p.fit * t * t
    ntabs = sum(1 for s in segs if s.tab)
    R.append(Result("Nasen füllen alle Kanten", "PASS" if abs(gap - exp) < 0.05 else "FAIL",
                    f"Restspalt {gap:.2f} mm^3 (erwartet {exp:.2f} bei fit={p.fit} mm); {ntabs} Nasen insgesamt"))

    # 5 -- Zusammenbau-Simulation
    #   a) Wandring ohne Boden: linke/rechte Wand stellen, Vorder-/Rückwand seitlich auf beide Nasen schieben
    #   b) fertigen Ring von oben auf die Bodenplatte setzen (alle unteren Nasen gleichzeitig in die Löcher)
    #   c) Leisten A, C, B von oben, Deckel von der Türseite
    S_sim = dict(S)
    S_sim["lid"] = Solid(2, lid.lo, lid.hi, lid.sim_poly())   # Rastnasen federn, daher ohne sie simulieren
    placed, fail = [], None

    def blocked(sol, others):
        return next((o for o in others if intersection_volume(sol, S_sim[o]) > TOL), None)

    for name, axis, sign in (("left", 2, 0), ("right", 2, 0), ("front", 1, -1), ("back", 1, +1)):
        for D in (np.arange(30.0, -1e-9, -0.5) if sign else [0.0]):
            hit = blocked(S_sim[name].moved(axis, sign * D), placed)
            if hit:
                fail = (name, hit, D); break
        if fail:
            break
        placed.append(name)
    if not fail:
        for D in np.arange(30.0, -1e-9, -0.5):          # Ring als Ganzes von oben auf den Boden
            hit = next(((w, "bottom") for w in placed if intersection_volume(S_sim[w].moved(2, D), S_sim["bottom"]) > TOL), None)
            if hit:
                fail = (hit[0], hit[1], D); break
        placed = ["bottom"] + placed
    if not fail:
        for name, axis, sign in (("rail_a", 2, +1), ("rail_c", 2, +1), ("rail_b", 2, +1), ("lid", 0, +1)):
            for D in np.arange(30.0, -1e-9, -0.5):
                hit = blocked(S_sim[name].moved(axis, sign * D), placed)
                if hit:
                    fail = (name, hit, D); break
            if fail:
                break
            placed.append(name)
    R.append(Result("Zusammenbau möglich", "FAIL" if fail else "PASS",
                    f"Blockade: {fail[0]} gegen {fail[1]} bei {fail[2]:.1f} mm Abstand" if fail else
                    "linke/rechte Wand stellen, Vorder-/Rückwand seitlich auf beide Nasen, Wandring von oben auf den Boden, Leisten A, C, B von oben, Deckel von der Türseite"))

    # 6 -- Deckel-Halt: nach oben gesperrt, am Anschlag, seitlich geführt, nach +x frei
    L0 = S_sim["lid"]
    hits = lambda sol, names: [n for n in names if intersection_volume(sol, S_sim[n]) > TOL]
    others = [n for n in NAMES if n != "lid"]
    vplay = t - p.lid_t
    lift = hits(L0.moved(2, vplay + 0.1), others)
    stop = hits(L0.moved(0, -(p.lid_play_x + 0.5)), others)
    side = hits(L0.moved(1, p.lid_play_y + 0.3), others) and hits(L0.moved(1, -(p.lid_play_y + 0.3)), others)
    out = hits(L0.moved(0, 20.0), others)
    st = "PASS" if (lift and stop and side and not out) else "FAIL"
    R.append(Result("Deckel hält (Tücher ziehen)", st,
                    f"hebt nicht ab (gesperrt von {', '.join(lift) or '-'}), Anschlag {'ok' if stop else 'FEHLT'}, "
                    f"seitlich geführt {'ok' if side else 'NEIN'}, Schiebeweg nach Tür {'frei' if not out else 'BLOCKIERT'}; "
                    f"Spiel vertikal {vplay:.2f} / seitlich {p.lid_play_y:.2f} / Anschlag {p.lid_play_x:.2f} mm"))

    # 7 -- Schnapper (Federarm + Rastnase + Mulde)
    if p.snap > 0:
        defl = p.snap - p.lid_play_y
        eps = 100 * 3 * p.arm_w * defl / (2 * p.arm_len ** 2)
        st = "PASS" if (defl > 0.1 and eps <= 0.6) else "WARN"
        R.append(Result("Schnapper", st,
                        f"Rastnase {p.snap:.2f} mm, Auslenkung des Federarms {defl:.2f} mm, Randfaserdehnung ca. {eps:.2f} % "
                        f"(Sperrholz bricht ab ca. 0.6-1 %); Mulde {defl + 0.1:.2f} mm tief. Im Realtest feinjustieren."))

    # 7b -- obere Nasen unsichtbar, Wölbung der Wandnasen im Überstand
    dy, dx, Hl = p.inset_y, p.inset_x, p.wall_h
    slots = [shapely.Polygon(r) for r in panels["rail_a"].cut.interiors]
    ca = panels["rail_c"].native()
    hidden = len(slots) == 2 * p.tabs_top and all(ca.contains(sl) for sl in slots)
    if p.inset_y <= 0:
        R.append(Result("Obere Nasen unsichtbar", "WARN",
                        "ohne seitlichen Überstand (inset_y = 0) liegen die Schlitze in Leiste A am Rand: die oberen Nasen sind von aussen sichtbar"))
    else:
        R.append(Result("Obere Nasen unsichtbar", "PASS" if hidden else "FAIL",
                        f"{len(slots)} geschlossene Schlitze in Leiste A (Soll {2 * p.tabs_top}), von Leiste C abgedeckt: "
                        f"{'ja' if hidden else 'NEIN'}; Nasenende bündig mit Oberseite von A"))
    bt = panels["bottom"].cut
    rect = abs(bt.area + sum(shapely.Polygon(i).area for i in bt.interiors) - p.outer_l * p.outer_w) < 1e-6 and \
        bt.exterior.equals(sbox(0, 0, p.outer_l, p.outer_w).exterior)
    nh = len(bt.interiors)
    full = rect and nh == 2 * p.tabs_long + 2 * p.tabs_short
    R.append(Result("Bodenplatte: rechteckiger Rand, Nasen in geschlossenen Löchern",
                    "PASS" if full else ("WARN" if min(p.inset_x, p.inset_y) <= 0 else "FAIL"),
                    f"Aussenrand {'rechteckig' if rect else 'NICHT rechteckig'}, {nh} geschlossene Löcher (Soll {2 * p.tabs_long + 2 * p.tabs_short})"
                    + ("" if full or min(p.inset_x, p.inset_y) > 0 else "; ohne Überstand (inset = 0) liegen die Löcher am Bodenrand und sind offen")))
    vt = [sg for sg in segs if sg.tab and sg.axis == 2 and sg.other in ("front", "back")]
    mid = (t + Hl) / 2
    off = max(abs((sg.lo[2] + sg.hi[2]) / 2 - mid) for sg in vt)
    R.append(Result("Wandnasen mittig an der Kante", "PASS" if off < 1e-6 else "FAIL",
                    f"{len(vt)} Nasen, Abweichung von der Kantenmitte {off:.3f} mm (Nasenhöhe {vt[0].hi[2] - vt[0].lo[2]:.1f} mm)"))
    lb = panels["left"].native().bounds           # (ymin, zmin, ymax, zmax) in Ebene (y, z)
    prot = dy - lb[0]
    ok = -1e-6 <= prot <= p.inset_y + 1e-6 and lb[0] >= -1e-6
    R.append(Result("Wandnasen gewölbt, höchstens Überstand", "PASS" if ok else "FAIL",
                    f"Nasen stehen {prot:.2f} mm vor die Aussenfläche der langen Wand (Bogenhöhe {p.nose_h:.2f}, Überstand von Boden/Deckel {p.inset_y:.2f} mm)"))

    # 8 -- Nasenbreiten
    segw = [(s.hi[s.axis] - s.lo[s.axis]) for s in segs if s.tab]
    R.append(Result("Nasenbreite", "PASS" if min(segw) >= 1.5 * t else "WARN",
                    f"{min(segw):.1f} - {max(segw):.1f} mm bei {t:.1f} mm Material (empfohlen >= 1.5 x Dicke)"))

    # 9 -- Laser-Fertigbarkeit der Konturen
    r = p.min_web / 2
    problems, cutlen, area = [], 0.0, 0.0
    for n, pn in panels.items():
        g = pn.cut
        cutlen += g.length
        area += g.area
        thin = g.difference(g.buffer(-r).buffer(r))
        big = [x for x in shapely.get_parts(thin) if x.area > 1.0]
        if big:
            problems.append(f"{n}: {len(big)} Stellen < {p.min_web} mm Steg (max {max(x.area for x in big):.1f} mm^2)")
        if len(g.interiors) and min(shapely.Polygon(i).area for i in g.interiors) < 4.0:
            problems.append(f"{n}: Loch < 4 mm^2")
    R.append(Result("Stege / Details lasergerecht", "FAIL" if problems else "PASS",
                    "; ".join(problems) if problems else f"kein Holzsteg < {p.min_web} mm, keine losen Teile"))
    R.append(Result("Schnittlänge", "PASS", f"{cutlen/1000:.2f} m Schnittweg, {area/100:.0f} cm^2 Holz (Kerf-Versatz {p.kerf/2:.2f} mm je Seite)"))

    # 10 -- Blattgrösse
    if sheets is not None:
        R.append(Result("Blattbedarf", "PASS" if sheets <= 1 else "WARN",
                        f"{p.sheet_w:.0f} x {p.sheet_h:.0f} mm: {sheets} Blatt/Blätter nötig"))
    return R
