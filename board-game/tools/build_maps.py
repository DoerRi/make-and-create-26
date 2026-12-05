#!/usr/bin/env python3
"""Builds the two lid engravings from real coastlines (Natural Earth, public domain).

Output: assets/maps/diplomacy.json and assets/maps/risk.json
        {size:[W,H], fills: WKT (raster engrave), lines: WKT (vector score)}  in millimetres, origin lower-left.

The provinces / territories are *stylised*: each is the Voronoi cell of a hand-placed seed point, clipped to the
real coastline.  Names, supply centres, home-power hatching and continents follow the real games, the borders are
approximations - good enough to play, and every polygon is separate so you can replace them with your own art.
"""
import json
import math
import os
import sys

from shapely import wkt
from shapely import voronoi_polygons
from shapely.affinity import rotate, scale, translate
from shapely.geometry import LineString, MultiPoint, MultiPolygon, Point, Polygon, box, shape
from shapely.ops import polylabel, unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from boxgen.textgeom import text_geom  # noqa: E402
from boxgen import symbols as sy  # noqa: E402

GEO = os.path.join(ROOT, "assets", "naturalearth", "ne_50m_admin_0_countries.geojson")
OUT = os.path.join(ROOT, "assets", "maps")


# ------------------------------------------------------------------ helpers
def load_countries():
    data = json.load(open(GEO))
    out = []
    for f in data["features"]:
        out.append((f["properties"]["NAME"], shape(f["geometry"])))
    return out


def pieces(g):
    if g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    return [p for s in g.geoms for p in pieces(s)]


def stripes(region, angle, pitch, width, phase=0.0):
    """Parallel stripes (as thin polygons) clipped to `region`."""
    if region.is_empty:
        return Polygon()
    minx, miny, maxx, maxy = region.bounds
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    R = math.hypot(maxx - minx, maxy - miny) / 2 + 2
    n = int(2 * R / pitch) + 2
    bars = [box(cx - R, cy - R + i * pitch + phase, cx + R, cy - R + i * pitch + phase + width) for i in range(n)]
    bars = rotate(unary_union(bars), angle, origin=(cx, cy))
    return region.intersection(bars)


def dots(region, pitch, r):
    if region.is_empty:
        return Polygon()
    minx, miny, maxx, maxy = region.bounds
    pts = []
    y, row = miny, 0
    while y < maxy:
        x = minx + (pitch / 2 if row % 2 else 0)
        while x < maxx:
            pts.append(Point(x, y).buffer(r, 4))
            x += pitch
        y += pitch * 0.87
        row += 1
    return region.intersection(unary_union(pts))


def main_piece(g):
    ps = pieces(g)
    return max(ps, key=lambda p: p.area) if ps else None


def label_for(poly, text, hmax=2.6, hmin=1.7, style="bold", pad=0.5, dy=0.0):
    """Largest label of the given text that fits (centred on the pole of inaccessibility)."""
    mp = main_piece(poly)
    if mp is None:
        return None, None
    a = polylabel(mp, 0.3)
    inner = mp.buffer(-pad)
    h = hmax
    best = None
    while h >= hmin - 1e-9:
        g = text_geom(text, h, style, anchor="c")
        gg = translate(g, a.x, a.y + dy)
        best = gg
        if inner.contains(gg):
            return gg, (a.x, a.y)
        h -= 0.2
    return best, (a.x, a.y)


def voronoi_cells(seeds, extent):
    """seeds: {name: (x,y)} -> {name: polygon} clipped to `extent`."""
    names = list(seeds)
    mp = MultiPoint([seeds[n] for n in names])
    cells = voronoi_polygons(mp, extend_to=extent.buffer(100))
    out = {}
    for c in cells.geoms:
        for n in names:
            if c.contains(Point(seeds[n])):
                out[n] = c.intersection(extent)
    assert len(out) == len(names), (len(out), len(names))
    return out


def inset(g, d):
    return g.buffer(-d, join_style=2)


def finish(fills, lines, size, name):
    os.makedirs(OUT, exist_ok=True)
    fill = unary_union([f for f in fills if not f.is_empty]).simplify(0.03)
    json.dump({"size": list(size), "fills": wkt.dumps(fill, rounding_precision=3),
               "lines": [wkt.dumps(l, rounding_precision=3) for l in lines]},
              open(os.path.join(OUT, name), "w"))
    print(f"wrote {name}: {len(wkt.dumps(fill)) / 1024:.0f} kB")


# ================================================================== DIPLOMACY
D_LON = (-22.0, 47.0)
D_LAT = (30.0, 72.0)
D_COS = 0.63
D_H = 194.0
CW, CH = 296.0, 200.0          # canvas = visible area of the lid
D_S = D_H / (D_LAT[1] - D_LAT[0])               # mm per degree latitude
D_W = (D_LON[1] - D_LON[0]) * D_COS * D_S


def dproj(lon, lat):
    return ((lon - D_LON[0]) * D_COS * D_S, (lat - D_LAT[0]) * D_S)


D_PLAYABLE = {
    "United Kingdom", "France", "Spain", "Portugal", "Morocco", "Algeria", "Tunisia", "Belgium", "Netherlands",
    "Germany", "Poland", "Denmark", "Sweden", "Norway", "Finland", "Russia", "Belarus", "Ukraine", "Moldova",
    "Romania", "Bulgaria", "Serbia", "Kosovo", "Montenegro", "Bosnia and Herz.", "North Macedonia", "Greece",
    "Albania", "Hungary", "Slovakia", "Czechia", "Austria", "Italy", "Slovenia", "Croatia", "Turkey", "Syria",
    "Lebanon", "Israel", "Palestine", "Jordan", "Georgia", "Armenia", "Azerbaijan", "Estonia", "Latvia",
    "Lithuania", "Luxembourg",
}
# islands that are not part of the playable map: (lon0, lat0, lon1, lat1)
D_EXCL = [(-11, 51, -5.4, 56), (8, 38.8, 10, 43.2), (1, 38.4, 4.6, 40.2), (23, 34.5, 27.5, 36), (32, 34.4, 35, 36),
          (-20, 60, 0, 72)]

D_LAND = {  # abbreviation: (full name, lon, lat)
    "Cly": ("Clyde", -5.6, 57.2), "Edi": ("Edinburgh", -3.0, 56.6), "Lvp": ("Liverpool", -2.9, 53.5),
    "Yor": ("Yorkshire", -1.0, 54.0), "Wal": ("Wales", -3.6, 52.1), "Lon": ("London", -0.4, 51.4),
    "Bre": ("Brest", -3.0, 48.2), "Pic": ("Picardy", 2.6, 49.9), "Par": ("Paris", 2.3, 48.5),
    "Bur": ("Burgundy", 4.8, 47.0), "Gas": ("Gascony", -0.3, 44.3), "Mar": ("Marseilles", 4.6, 44.1),
    "Spa": ("Spain", -3.0, 40.2), "Por": ("Portugal", -8.8, 39.5), "NAf": ("North Africa", 0.0, 33.0),
    "Tun": ("Tunis", 9.6, 34.6), "Bel": ("Belgium", 4.6, 50.6), "Hol": ("Holland", 5.5, 52.4),
    "Ruh": ("Ruhr", 7.2, 51.2), "Kie": ("Kiel", 9.6, 53.9), "Ber": ("Berlin", 13.4, 52.5),
    "Mun": ("Munich", 11.5, 48.6), "Sil": ("Silesia", 16.8, 51.0), "Pru": ("Prussia", 20.0, 54.0),
    "Den": ("Denmark", 10.0, 55.8), "Nwy": ("Norway", 9.5, 61.8), "Swe": ("Sweden", 15.5, 60.5),
    "Fin": ("Finland", 26.0, 64.0), "StP": ("St Petersburg", 34.0, 61.5), "Lvn": ("Livonia", 25.5, 57.6),
    "Mos": ("Moscow", 38.0, 55.8), "War": ("Warsaw", 21.2, 52.0), "Ukr": ("Ukraine", 31.0, 50.0),
    "Sev": ("Sevastopol", 37.5, 47.5), "Rum": ("Rumania", 25.0, 45.5), "Bul": ("Bulgaria", 25.5, 42.6),
    "Ser": ("Serbia", 20.5, 44.0), "Gre": ("Greece", 22.0, 39.5), "Alb": ("Albania", 20.0, 41.0),
    "Bud": ("Budapest", 19.5, 47.2), "Gal": ("Galicia", 22.5, 49.3), "Boh": ("Bohemia", 15.5, 49.8),
    "Tyr": ("Tyrolia", 11.5, 47.0), "Vie": ("Vienna", 15.0, 48.2), "Tri": ("Trieste", 15.0, 45.3),
    "Pie": ("Piedmont", 7.8, 45.0), "Ven": ("Venice", 12.0, 45.6), "Tus": ("Tuscany", 11.0, 43.3),
    "Rom": ("Rome", 12.6, 42.0), "Apu": ("Apulia", 16.4, 41.1), "Nap": ("Naples", 14.8, 39.8),
    "Con": ("Constantinople", 28.0, 41.1), "Smy": ("Smyrna", 30.0, 38.0), "Ank": ("Ankara", 33.5, 40.2),
    "Arm": ("Armenia", 42.0, 39.8), "Syr": ("Syria", 37.0, 36.0),
}
D_SEA = {
    "NAO": ("North Atlantic Ocean", -17, 59), "NWG": ("Norwegian Sea", 3, 67.5), "BAR": ("Barents Sea", 36, 71.2),
    "NTH": ("North Sea", 3.5, 56.0), "SKA": ("Skagerrak", 9.0, 58.1), "HEL": ("Heligoland Bight", 7.5, 54.4),
    "BAL": ("Baltic Sea", 19.0, 56.4), "BOT": ("Gulf of Bothnia", 20.0, 62.0), "IRI": ("Irish Sea", -5.4, 53.8),
    "ENG": ("English Channel", -2.0, 50.0), "MAO": ("Mid-Atlantic Ocean", -15, 43),
    "WES": ("Western Mediterranean", 1.5, 38.6), "LYO": ("Gulf of Lyon", 4.5, 42.5),
    "TYS": ("Tyrrhenian Sea", 11.5, 39.6), "ION": ("Ionian Sea", 17.5, 36.6), "ADR": ("Adriatic Sea", 16.0, 42.7),
    "AEG": ("Aegean Sea", 25.5, 37.6), "EAS": ("Eastern Mediterranean", 30.0, 33.5), "BLA": ("Black Sea", 34.0, 43.0),
}
D_SC = {"Vie", "Bud", "Tri", "Lon", "Edi", "Lvp", "Par", "Bre", "Mar", "Ber", "Kie", "Mun", "Rom", "Ven", "Nap",
        "Mos", "War", "StP", "Sev", "Ank", "Con", "Smy", "Nwy", "Swe", "Den", "Hol", "Bel", "Spa", "Por", "Tun",
        "Ser", "Rum", "Bul", "Gre"}
D_HOME = {
    "Austria": ["Boh", "Gal", "Tyr", "Tri", "Vie", "Bud"], "England": ["Cly", "Edi", "Lvp", "Yor", "Wal", "Lon"],
    "France": ["Bre", "Pic", "Par", "Bur", "Gas", "Mar"], "Germany": ["Kie", "Ber", "Mun", "Ruh", "Sil", "Pru"],
    "Italy": ["Pie", "Ven", "Tus", "Rom", "Apu", "Nap"], "Russia": ["StP", "Fin", "Lvn", "Mos", "War", "Ukr", "Sev"],
    "Turkey": ["Con", "Ank", "Smy", "Arm", "Syr"],
}
# hatch pattern per power: list of (angle, pitch, width)  /  "dots"
D_PATTERN = {
    "Austria": "dots_fine", "England": [(90, 1.5, 0.45)], "France": [(45, 1.5, 0.45)],
    "Germany": [(135, 1.5, 0.45)], "Italy": [(0, 1.7, 0.4), (90, 1.7, 0.4)],
    "Russia": [(45, 1.9, 0.4), (135, 1.9, 0.4)], "Turkey": "dots",
}


def build_diplomacy():
    countries = load_countries()
    frame = box(0, 0, D_W, D_H)
    from shapely.ops import transform

    def prj(g):
        return transform(lambda x, y, z=None: (
            [(a - D_LON[0]) * D_COS * D_S for a in x] if hasattr(x, "__len__") else (x - D_LON[0]) * D_COS * D_S,
            [(b - D_LAT[0]) * D_S for b in y] if hasattr(y, "__len__") else (y - D_LAT[0]) * D_S), g)

    lonlat_clip = box(D_LON[0] - 1, D_LAT[0] - 1, D_LON[1] + 1, D_LAT[1] + 1)
    land_play, land_all = [], []
    for name, g in countries:
        g = g.intersection(lonlat_clip)
        for p in pieces(g):
            c = p.representative_point()
            excl = any(x0 <= c.x <= x1 and y0 <= c.y <= y1 for (x0, y0, x1, y1) in D_EXCL)
            land_all.append(p)
            if name in D_PLAYABLE and not excl:
                land_play.append(p)
    land_all = prj(unary_union(land_all)).intersection(frame).simplify(0.10)
    playable = prj(unary_union(land_play)).intersection(frame).simplify(0.10)
    # drop specks
    playable = unary_union([p for p in pieces(playable) if p.area > 3.0])
    land_all = unary_union([p for p in pieces(land_all) if p.area > 3.0])
    impass = land_all.difference(playable.buffer(0.01))
    impass = unary_union([p for p in pieces(impass) if p.area > 6.0])
    water = frame.difference(land_all)

    land_seeds = {k: dproj(v[1], v[2]) for k, v in D_LAND.items()}
    sea_seeds = {k: dproj(v[1], v[2]) for k, v in D_SEA.items()}
    cells = voronoi_cells(land_seeds, frame)
    prov = {k: cells[k].intersection(playable) for k in cells}
    scells = voronoi_cells(sea_seeds, frame)
    seas = {k: scells[k].intersection(water) for k in scells}

    bad = [k for k, g in {**prov, **seas}.items() if g.is_empty or g.area < 8]
    print("tiny/empty provinces:", bad)
    print("land provinces:", len(prov), " seas:", len(seas), "  map", round(D_W, 1), "x", D_H)

    fills, lines = [], []
    clear = []                                    # regions (labels, legend) that must stay free of hatching

    # ---- sea hatch (inset so the gap between provinces reads as a border) -----------------
    sea_ink = []
    for k, g in seas.items():
        g = inset(g, 0.45)
        sea_ink.append(stripes(g, 0, 1.05, 0.34))
    # ---- impassable land: cross-hatch ------------------------------------------------------
    imp = inset(impass, 0.3)
    imp_ink = unary_union([stripes(imp, 45, 1.3, 0.3), stripes(imp, 135, 1.3, 0.3)])
    # ---- home powers -------------------------------------------------------------------------
    home_ink = []
    for power, abbrs in D_HOME.items():
        reg = unary_union([inset(prov[a], 0.5) for a in abbrs])
        pat = D_PATTERN[power]
        if pat == "dots_fine":
            home_ink.append(dots(reg, 1.35, 0.3))
        elif pat == "dots":
            home_ink.append(dots(reg, 2.4, 0.6))
        else:
            for (ang, pitch, w) in pat:
                home_ink.append(stripes(reg, ang, pitch, w))
    # ---- borders & coasts ---------------------------------------------------------------------
    borders = unary_union([g.boundary.buffer(0.2) for g in prov.values() if not g.is_empty])
    coast = unary_union([p.boundary.buffer(0.42) for p in pieces(land_all)])
    # ---- labels / supply centres --------------------------------------------------------------
    marks, halos = [], []
    for k, (nm, lon, lat) in D_LAND.items():
        g = prov[k]
        if g.is_empty:
            continue
        lab, anchor = label_for(g, k, hmax=2.5, hmin=1.7, style="bold", pad=0.4, dy=-0.9 if k in D_SC else 0)
        if lab is None:
            continue
        marks.append(lab)
        halos.append(lab.buffer(0.5))
        if k in D_SC:
            ax, ay = anchor
            dot = Point(ax, ay + 2.2).buffer(1.15, 12)
            ring = Point(ax, ay + 2.2).buffer(1.85, 16).difference(Point(ax, ay + 2.2).buffer(1.45, 16))
            marks += [dot, ring]
            halos.append(Point(ax, ay + 2.2).buffer(2.4, 12))
    for k, (nm, lon, lat) in D_SEA.items():
        g = seas[k]
        lab, anchor = label_for(g, k, hmax=2.7, hmin=1.9, style="regular", pad=0.3)
        if lab is None:
            continue
        marks.append(lab)
        halos.append(lab.buffer(0.9))

    clearing = unary_union(halos)
    parts = [unary_union(sea_ink).difference(clearing), imp_ink.difference(clearing),
             unary_union(home_ink).difference(clearing), borders, coast, unary_union(marks)]
    parts = [translate(p, 0, 3.0) for p in parts]

    # ---- info panel to the right of the map -----------------------------------------------------
    PX = D_W + 9.0
    pn = [translate(text_geom("DIPLOMACY", 9.5, "bold"), PX, CH - 15),
          translate(text_geom("EUROPE 1901", 3.2, "regular"), PX + 0.3, CH - 21.5)]
    y = CH - 34
    for power in D_HOME:
        sw = box(PX, y, PX + 9, y + 4.6)
        pat = D_PATTERN[power]
        if pat == "dots_fine":
            pn.append(dots(sw, 1.35, 0.3))
        elif pat == "dots":
            pn.append(dots(sw, 2.4, 0.6))
        else:
            for (ang, pitch, w) in pat:
                pn.append(stripes(sw, ang, pitch, w))
        pn.append(sw.boundary.buffer(0.2))
        pn.append(translate(sy.symbol(power, 6.6), PX + 15, y + 2.3))
        pn.append(translate(text_geom(power.upper(), 2.7, "bold"), PX + 21, y + 0.95))
        y -= 8.6
    y -= 3
    # keys
    pn.append(Point(PX + 4.5, y + 2.3).buffer(1.15, 12))
    pn.append(Point(PX + 4.5, y + 2.3).buffer(1.85, 16).difference(Point(PX + 4.5, y + 2.3).buffer(1.45, 16)))
    pn.append(translate(text_geom("SUPPLY CENTRE (34)", 2.4, "bold"), PX + 12, y + 1.2))
    y -= 7.5
    pn.append(stripes(box(PX, y, PX + 9, y + 4.6), 0, 1.05, 0.34))
    pn.append(translate(text_geom("SEA", 2.4, "bold"), PX + 12, y + 1.2))
    y -= 7.5
    pn.append(Point(PX + 4.5, y + 2.3).buffer(3.5, 24).boundary.buffer(0.2))
    pn.append(translate(text_geom("A", 3.2, "bold", anchor="c"), PX + 4.5, y + 2.3))
    pn.append(translate(text_geom("ARMY  =  CIRCLE", 2.4, "bold"), PX + 12, y + 1.2))
    y -= 8.0
    pn.append(box(PX + 0.5, y, PX + 8.5, y + 4.4).boundary.buffer(0.2))
    pn.append(translate(text_geom("F", 3.0, "bold", anchor="c"), PX + 4.5, y + 2.2))
    pn.append(translate(text_geom("FLEET  =  RECTANGLE", 2.4, "bold"), PX + 12, y + 1.2))
    y -= 9.0
    pn.append(translate(text_geom("18 SUPPLY CENTRES WIN", 2.4, "regular"), PX, y))
    parts += pn
    finish(parts, lines, (CW, CH), "diplomacy.json")
    return prov, seas


# ================================================================== RISK
R_LON = (-168.0, 180.0)
R_LAT = (-47.0, 78.0)
R_W = 280.0
R_SX = R_W / (R_LON[1] - R_LON[0])          # mm per degree lon
R_SY = R_SX / 0.63                          # mm per degree lat
R_H = (R_LAT[1] - R_LAT[0]) * R_SY

R_T = {  # name: (continent, lon, lat)
    "Alaska": ("NA", -150, 64), "Northwest Territory": ("NA", -112, 66), "Greenland": ("NA", -42, 73),
    "Alberta": ("NA", -114, 53), "Ontario": ("NA", -88, 50), "Quebec": ("NA", -71, 52),
    "Western United States": ("NA", -115, 40), "Eastern United States": ("NA", -84, 37),
    "Central America": ("NA", -90, 16),
    "Venezuela": ("SA", -66, 7), "Peru": ("SA", -74, -10), "Brazil": ("SA", -52, -9), "Argentina": ("SA", -65, -35),
    "Iceland": ("EU", -19, 65), "Great Britain": ("EU", -2, 54), "Scandinavia": ("EU", 15, 63),
    "Ukraine": ("EU", 36, 52), "Northern Europe": ("EU", 12, 52), "Western Europe": ("EU", -2, 44),
    "Southern Europe": ("EU", 14, 42),
    "North Africa": ("AF", -5, 25), "Egypt": ("AF", 30, 26), "East Africa": ("AF", 38, 5), "Congo": ("AF", 22, -2),
    "South Africa": ("AF", 24, -26), "Madagascar": ("AF", 47, -19),
    "Ural": ("AS", 60, 58), "Siberia": ("AS", 90, 62), "Yakutsk": ("AS", 128, 64), "Kamchatka": ("AS", 162, 60),
    "Irkutsk": ("AS", 108, 54), "Mongolia": ("AS", 100, 45), "Japan": ("AS", 138, 36), "Afghanistan": ("AS", 65, 36),
    "China": ("AS", 105, 33), "Middle East": ("AS", 45, 29), "India": ("AS", 78, 22), "Siam": ("AS", 102, 15),
    "Indonesia": ("AU", 112, -3), "New Guinea": ("AU", 142, -5), "Western Australia": ("AU", 122, -26),
    "Eastern Australia": ("AU", 146, -27),
}
R_CONT = {  # name: (bonus, pattern list)
    "NA": ("NORTH AMERICA", 5, [(0, 1.5, 0.5)]),
    "SA": ("SOUTH AMERICA", 2, [(90, 1.5, 0.5)]),
    "EU": ("EUROPE", 5, [(45, 1.5, 0.5)]),
    "AF": ("AFRICA", 3, [(135, 1.5, 0.5)]),
    "AS": ("ASIA", 7, [(0, 1.8, 0.45), (90, 1.8, 0.45)]),
    "AU": ("AUSTRALIA", 2, "dots"),
}
R_SEA_LINKS = [
    ("Alaska", "Kamchatka"), ("Greenland", "Iceland"), ("Iceland", "Great Britain"), ("Iceland", "Scandinavia"),
    ("Great Britain", "Scandinavia"), ("Great Britain", "Western Europe"), ("Great Britain", "Northern Europe"),
    ("Western Europe", "North Africa"), ("Southern Europe", "North Africa"), ("Southern Europe", "Egypt"),
    ("North Africa", "Brazil"), ("East Africa", "Madagascar"), ("South Africa", "Madagascar"),
    ("East Africa", "Middle East"), ("Siam", "Indonesia"), ("Indonesia", "New Guinea"),
    ("Indonesia", "Western Australia"), ("New Guinea", "Eastern Australia"), ("New Guinea", "Western Australia"),
    ("Japan", "Kamchatka"), ("Japan", "Mongolia"),
]
R_EXCL_NAMES = {"New Zealand", "Philippines", "Falkland Is.", "Fiji", "Antarctica", "Fr. S. Antarctic Lands",
                "Heard I. and McDonald Is.", "Solomon Is.", "New Caledonia", "Vanuatu", "Cabo Verde", "Faeroe Is.",
                "Cuba", "Taiwan"}


R_SHORT = {"Iceland": "ICE", "Great Britain": "GB", "Western Europe": "W.Eur", "Southern Europe": "S.Eur",
           "Northern Europe": "N.Eur", "Central America": "C.Am.", "Western United States": "W.USA",
           "Eastern United States": "E.USA", "Middle East": "Mid.East"}


def build_risk():
    countries = load_countries()
    from shapely.ops import transform

    def prj(g):
        return transform(lambda x, y, z=None: (
            [(a - R_LON[0]) * R_SX for a in x] if hasattr(x, "__len__") else (x - R_LON[0]) * R_SX,
            [(b - R_LAT[0]) * R_SY for b in y] if hasattr(y, "__len__") else (y - R_LAT[0]) * R_SY), g)

    frame = box(0, 0, R_W, R_H)
    clip = box(R_LON[0], R_LAT[0], R_LON[1], R_LAT[1])
    parts = []
    for name, g in countries:
        if name in R_EXCL_NAMES:
            continue
        for p in pieces(g.intersection(clip)):
            c = p.representative_point()
            if name == "Norway" and c.y > 74:        # Svalbard
                continue
            if name == "Russia" and c.y > 72 and 50 < c.x < 70:
                pass
            parts.append(p)
    land = prj(unary_union(parts)).intersection(frame).simplify(0.12)
    land = unary_union([p for p in pieces(land) if p.area > 4.0])
    seeds = {k: ((v[1] - R_LON[0]) * R_SX, (v[2] - R_LAT[0]) * R_SY) for k, v in R_T.items()}
    cells = voronoi_cells(seeds, frame)
    terr = {k: cells[k].intersection(land) for k in cells}
    bad = [k for k, g in terr.items() if g.is_empty or g.area < 8]
    print("tiny/empty territories:", bad, " map", round(R_W, 1), "x", round(R_H, 1))

    ink, marks, halos = [], [], []
    for cont, (cname, bonus, pat) in R_CONT.items():
        reg = unary_union([inset(terr[k], 0.55) for k, v in R_T.items() if v[0] == cont and not terr[k].is_empty])
        if pat == "dots":
            ink.append(dots(reg, 1.5, 0.42))
        else:
            for (ang, pitch, w) in pat:
                ink.append(stripes(reg, ang, pitch, w))
    coast = unary_union([p.boundary.buffer(0.35) for p in pieces(land)])

    for k, (cont, lon, lat) in R_T.items():
        g = terr[k]
        if g.is_empty:
            continue
        k = R_SHORT.get(k, k)
        words = k.split()
        best = None
        cands = [k] + ([" ".join(words[:len(words) // 2 or 1]), " ".join(words[len(words) // 2 or 1:])]
                       if len(words) > 1 else [])
        # try one line, otherwise two lines
        mp = main_piece(g)
        lab1, a1 = label_for(g, k, hmax=2.5, hmin=1.4 if len(k) <= 5 else 1.7, style="bold", pad=0.3)
        fits1 = lab1 is not None and mp.buffer(-0.4).contains(lab1)
        if fits1 or len(words) == 1:
            lab = lab1
        else:
            half = len(words) // 2 if len(words) > 2 else 1
            l1, l2 = " ".join(words[:half]), " ".join(words[half:])
            a = polylabel(mp, 0.3)
            h = 2.5
            while True:
                g1 = translate(text_geom(l1, h, "bold", anchor="c"), a.x, a.y + h * 0.75)
                g2 = translate(text_geom(l2, h, "bold", anchor="c"), a.x, a.y - h * 0.75)
                lab = unary_union([g1, g2])
                if mp.buffer(-0.3).contains(lab) or h <= 1.7:
                    break
                h -= 0.2
        marks.append(lab)
        halos.append(lab.buffer(0.55))

    # sea links (dashed)
    sl = []
    for a, b in R_SEA_LINKS:
        pa, pb = Point(*seeds[a]), Point(*seeds[b])
        ca, cb = main_piece(terr[a]).representative_point(), main_piece(terr[b]).representative_point()
        pa, pb = polylabel(main_piece(terr[a]), 0.3), polylabel(main_piece(terr[b]), 0.3)
        if (a, b) == ("Alaska", "Kamchatka"):
            # wrap-around: arrows to the map edge on both sides
            sl.append(LineString([(pa.x, pa.y + 3), (0.0, pa.y + 3)]))
            sl.append(LineString([(pb.x, pb.y + 3), (R_W, pb.y + 3)]))
            continue
        sl.append(LineString([(pa.x, pa.y), (pb.x, pb.y)]))
    dashed = []
    for ln in sl:
        L = ln.length
        d = 0.0
        while d < L:
            seg = LineString([ln.interpolate(d), ln.interpolate(min(d + 2.2, L))])
            dashed.append(seg.buffer(0.28, cap_style=2))
            d += 4.0
    sea_links = unary_union(dashed).difference(unary_union(halos))

    # ---- legend band below the map (canvas coordinates, band height LEG) -----------------------
    LEG = 40.0
    leg = [translate(text_geom("RISK", 13.0, "bold"), 3.0, 20.5),
           translate(text_geom("CONQUER THE WORLD", 3.0, "regular"), 3.4, 14.5)]
    x = 70.0
    for i, (cont, (cname, bonus, pat)) in enumerate(R_CONT.items()):
        col, row = i % 3, i // 3
        cx, cy = x + col * 76, 36.0 - row * 12.0
        sw = box(cx, cy - 6, cx + 9, cy)
        if pat == "dots":
            leg.append(dots(sw, 1.5, 0.42))
        else:
            for (ang, pitch, w) in pat:
                leg.append(stripes(sw, ang, pitch, w))
        leg.append(sw.boundary.buffer(0.2))
        leg.append(translate(text_geom(cname, 2.6, "bold"), cx + 11.5, cy - 2.7))
        leg.append(translate(text_geom(f"+{bonus} ARMIES", 2.2, "regular"), cx + 11.5, cy - 5.8))
    ky = 5.0
    leg.append(translate(text_geom("DASHED = SEA ROUTE", 2.2, "regular"), 3.0, ky))
    kx = 62.0
    leg.append(Point(kx + 3.5, ky + 2).buffer(3.5, 24).boundary.buffer(0.2))
    leg.append(translate(text_geom("INFANTRY 1  (CIRCLE)", 2.2, "regular"), kx + 8, ky + 1))
    kx += 58
    leg.append(box(kx, ky - 1.5, kx + 7, ky + 5.5).boundary.buffer(0.2))
    leg.append(translate(text_geom("CAVALRY 5  (SQUARE)", 2.2, "regular"), kx + 10, ky + 1))
    kx += 58
    leg.append(box(kx, ky, kx + 10, ky + 5).boundary.buffer(0.2))
    leg.append(translate(text_geom("ARTILLERY 10  (SHIP)", 2.2, "regular"), kx + 13, ky + 1))
    legend = unary_union(leg)
    fills = [unary_union(ink).difference(unary_union(halos)), coast, unary_union(marks), sea_links]
    fills = [translate(f, 8.0, LEG) for f in fills] + [legend]
    finish(fills, [], (CW, CH), "risk.json")
    return terr


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("all", "diplomacy"):
        build_diplomacy()
    if which in ("all", "risk"):
        build_risk()
