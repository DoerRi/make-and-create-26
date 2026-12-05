"""Kleiner Testcoupon: drei Zinkenpaare mit unterschiedlicher Kerf-Kompensation.
Vor dem grossen Schnitt aus dem echten Material schneiden und das Paar wählen, das ohne Leim stramm hält."""
from shapely.geometry import box as sbox
from shapely.ops import unary_union
from shapely import affinity
from .export import svg_doc, kerf_offset
from .geometry import rail_polys
from .decor import text_geom

N = 5          # Segmente pro Probekante (ungerade)
DEPTH = 22.0   # Tiefe der Probeplatten
LABEL_H = 8.0


def _pair(t, F):
    """Zwei Platten, deren Kanten ineinandergreifen (A besitzt Segmente 0,2,4; B die Segmente 1,3)."""
    L = N * F
    notch_a = [sbox(i * F, 0, (i + 1) * F, t) for i in range(N) if i % 2]
    notch_b = [sbox(i * F, 0, (i + 1) * F, t) for i in range(N) if i % 2 == 0]
    A = sbox(0, 0, L, DEPTH).difference(unary_union(notch_a))
    B = sbox(0, 0, L, DEPTH).difference(unary_union(notch_b))
    return A, B, L


def coupon_svg(p, path):
    t, F = p.thickness, p.finger_eff
    cuts, engr = [], []
    x = 2.0
    y_a, y_b = 2.0 + LABEL_H, 2.0 + LABEL_H + DEPTH + 6.0
    for dk in (-0.05, 0.0, 0.05):
        k = max(0.0, p.kerf + dk)
        A, B, L = _pair(t, F)
        cuts.append(affinity.translate(kerf_offset(A, k), x, y_a))
        cuts.append(affinity.translate(kerf_offset(B, k), x, y_b))
        label = text_geom(f"kerf {k:.2f}", p.font, L - 4, 5)
        engr.append(affinity.translate(label, x + L / 2, 2.0 + LABEL_H / 2 - 1))
        x += L + 6.0
    W, H = x - 4.0, y_b + DEPTH + 2.0
    path.write_text(svg_doc(W, H, cuts, [], engr))
    return W, H


def lid_test_svg(p, path):
    """Miniatur der Deckelführung: Leisten A, C, B (übereinander kleben) + Deckel mit Federarmen und Rastnasen.
    Zeigt Gleitsitz, Spiel und Schnapper mit dem echten Material, bevor die ganze Box geschnitten wird."""
    t = p.thickness
    OL = 110.0
    OW = 2 * (p.inset_y + t + p.lid_play_y) + 34.0
    A, C, lid, (ox, oy), (U, V) = rail_polys(p, OL, OW)
    cuts = []
    gap = 5.0
    parts = (A, C, A, lid)           # Reihenfolge: A (unten), C (Mitte), B (oben, = A), Deckel
    sizes = [kerf_offset(g, p.kerf).bounds for g in parts]
    w = max(b[2] - b[0] for b in sizes)
    h = max(b[3] - b[1] for b in sizes)
    for i, g in enumerate(parts):
        k = kerf_offset(g, p.kerf)
        minx, miny, maxx, maxy = k.bounds
        col, row = i % 2, i // 2
        cuts.append(affinity.translate(k, 2.0 + col * (w + gap) - minx, 2.0 + row * (h + gap) - miny))
    W, H = 2.0 + 2 * w + gap + 2.0, 2.0 + 2 * h + gap + 2.0
    path.write_text(svg_doc(W, H, cuts, [], []))
    return W, H
