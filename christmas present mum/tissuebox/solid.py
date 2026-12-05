"""3D-Körper (Prismen: Polygon x Dicke) mit exakter Schnittvolumen-Berechnung und Mesh-Export."""
from dataclasses import dataclass
import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import box as sbox, Polygon
from shapely.geometry.polygon import orient
from .geometry import plane_axes

_BIG = 1e6


@dataclass
class Solid:
    axis: int
    lo: float
    hi: float
    poly: object   # shapely-Geometrie in nativen Ebenenkoordinaten (aufsteigende Achsenreihenfolge)

    def shifted(self, s):
        return Solid(self.axis, self.lo + s, self.hi + s, self.poly)

    def moved(self, axis, d):
        """Verschiebung um d entlang einer beliebigen Achse (Normale oder in der Ebene)."""
        if axis == self.axis:
            return self.shifted(d)
        idx = plane_axes(self.axis).index(axis)
        return Solid(self.axis, self.lo, self.hi,
                     affinity.translate(self.poly, d if idx == 0 else 0.0, d if idx == 1 else 0.0))

    def volume(self):
        return self.poly.area * (self.hi - self.lo)


def box_solid(lo, hi):
    return Solid(2, lo[2], hi[2], sbox(lo[0], lo[1], hi[0], hi[1]))


def _polys(g):
    parts = [x for x in shapely.get_parts(g) if x.geom_type == "Polygon" and not x.is_empty]
    return shapely.union_all(parts) if parts else Polygon()


def _strip(idx, lo, hi):
    return sbox(lo, -_BIG, hi, _BIG) if idx == 0 else sbox(-_BIG, lo, _BIG, hi)


def _xlen(poly, cidx, values):
    minx, miny, maxx, maxy = poly.bounds
    arr = np.empty((len(values), 2, 2))
    if cidx == 1:
        arr[:, 0, 0], arr[:, 1, 0] = minx - 1, maxx + 1
        arr[:, 0, 1] = arr[:, 1, 1] = values
    else:
        arr[:, 0, 1], arr[:, 1, 1] = miny - 1, maxy + 1
        arr[:, 0, 0] = arr[:, 1, 0] = values
    return shapely.length(shapely.intersection(shapely.linestrings(arr), poly))


def intersection_volume(P, Q):
    """Exaktes Schnittvolumen zweier achsparalleler Prismen (mm^3).

    V = integral dc  |{a in I_a : (a,c) in Q}| * |{b in I_b : (b,c) in P}|
    Zwischen den Polygon-Eckpunkten sind beide Längen linear in c -> 2-Punkt-Gauss ist exakt.
    """
    if P.axis == Q.axis:
        ov = min(P.hi, Q.hi) - max(P.lo, Q.lo)
        return 0.0 if ov <= 0 else ov * P.poly.intersection(Q.poly).area
    a, b = P.axis, Q.axis
    c = 3 - a - b
    pa, qa = plane_axes(a), plane_axes(b)
    ib, icp = pa.index(b), pa.index(c)
    ia, icq = qa.index(a), qa.index(c)
    P2 = _polys(P.poly.intersection(_strip(ib, Q.lo, Q.hi)))
    Q2 = _polys(Q.poly.intersection(_strip(ia, P.lo, P.hi)))
    if P2.is_empty or Q2.is_empty:
        return 0.0
    lo = max(P2.bounds[icp], Q2.bounds[icq])
    hi = min(P2.bounds[icp + 2], Q2.bounds[icq + 2])
    if hi - lo < 1e-9:
        return 0.0
    cs = np.concatenate([shapely.get_coordinates(P2)[:, icp], shapely.get_coordinates(Q2)[:, icq], [lo, hi]])
    cs = np.unique(np.round(cs[(cs >= lo) & (cs <= hi)], 9))
    c0, c1 = cs[:-1], cs[1:]
    keep = c1 - c0 > 1e-9
    c0, c1 = c0[keep], c1[keep]
    m, h = (c0 + c1) / 2, (c1 - c0) / 2
    d = h / np.sqrt(3)
    total = 0.0
    for nodes in (m - d, m + d):
        total += float(np.sum(h * _xlen(P2, icp, nodes) * _xlen(Q2, icq, nodes)))
    return total


# ---------------------------------------------------------------- Mesh
def solid_mesh(s):
    """-> Array (M,3,3) Dreiecke in nativen Koordinaten, nach aussen orientiert."""
    ua, va = plane_axes(s.axis)

    def to3(u, v, w):
        r = [0.0] * 3
        r[ua], r[va], r[s.axis] = u, v, w
        return r

    tris = []
    for pg in shapely.get_parts(_polys(s.poly)):
        pg = orient(pg, 1.0)
        for tri in shapely.get_parts(shapely.constrained_delaunay_triangles(pg)):
            c = list(tri.exterior.coords)[:3]
            if (c[1][0] - c[0][0]) * (c[2][1] - c[0][1]) - (c[1][1] - c[0][1]) * (c[2][0] - c[0][0]) < 0:
                c = [c[0], c[2], c[1]]
            tris.append([to3(*q, s.hi) for q in c])
            tris.append([to3(*q, s.lo) for q in (c[0], c[2], c[1])])
        for ring in [pg.exterior, *pg.interiors]:
            pts = list(ring.coords)
            for p, q in zip(pts[:-1], pts[1:]):
                a, b, c2, d = to3(*p, s.lo), to3(*q, s.lo), to3(*q, s.hi), to3(*p, s.hi)
                tris += [[a, b, c2], [a, c2, d]]
    arr = np.array(tris)
    vol = np.einsum("ij,ij->i", arr[:, 0], np.cross(arr[:, 1], arr[:, 2])).sum() / 6
    return arr[:, ::-1, :] if vol < 0 else arr
