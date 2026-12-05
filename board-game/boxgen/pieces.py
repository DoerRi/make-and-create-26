"""Silhouettes of the game pieces (flat stand-up tokens).

All shapes are built in millimetres, y up, standing on y = 0, centred on x = 0.
The tab that goes into the base is added by `with_tab`.

Shared pieces
-------------
soldier : Diplomacy ARMY      = Risk INFANTRY  (value 1)
ship    : Diplomacy FLEET     = Risk ARTILLERY (cannon ship, value 10)
horse   :                       Risk CAVALRY   (value 5)
"""
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union


def _smooth(g, r=0.5):
    """Round off sharp corners / remove hair-thin slivers (min feature ~ 2r)."""
    return g.buffer(r, join_style=1).buffer(-2 * r, join_style=1).buffer(r, join_style=1)


def soldier():
    """Infantryman with helmet, coat and a rifle at parade rest (rifle is fused to the body: no weak sticks)."""
    coat = Polygon([(-5.6, 0), (5.6, 0), (4.8, 10.5), (-4.8, 10.5)])
    torso = Polygon([(-4.8, 9.5), (4.8, 9.5), (5.0, 17.5), (3.2, 19.5), (-3.2, 19.5), (-5.0, 17.5)])
    neck = box(-1.8, 18.5, 1.8, 20.5)
    head = Point(0, 22.2).buffer(3.1, 24)
    helmet = Polygon([(-4.6, 22.6), (4.6, 22.6), (3.6, 25.3), (0, 26.6), (-3.6, 25.3)])
    rifle = Polygon([(4.0, 2.5), (7.2, 2.5), (7.2, 19.5), (5.6, 21.0), (4.0, 19.5)])
    return _smooth(unary_union([coat, torso, neck, head, helmet, rifle]), 0.4)


def ship():
    """Sailing warship with a cannon at the bow (Diplomacy fleet = Risk artillery)."""
    hull = Polygon([(-7.5, 0), (7.5, 0), (10.8, 4.5), (12.2, 8.6), (9.5, 7.0), (-8.5, 7.0),
                    (-10.5, 9.6), (-10.5, 4.5)])
    mast = box(-1.0, 6.0, 1.0, 25.5)
    sail_a = Polygon([(0.4, 6.6), (9.4, 6.6), (0.4, 23.6)])
    sail_b = Polygon([(-0.4, 6.6), (-6.4, 6.6), (-0.4, 19.5)])
    flag = Polygon([(0.4, 25.5), (6.2, 24.2), (0.4, 22.6)])
    cannon = box(9.0, 2.9, 13.2, 5.4)
    wheel = Point(9.2, 3.5).buffer(1.9, 16)
    return _smooth(unary_union([hull, mast, sail_a, sail_b, flag, cannon, wheel]), 0.4)


def horse():
    """Chess-knight style horse head & neck (Risk cavalry)."""
    pts = [(-7, 0), (7, 0), (7.2, 3), (5.6, 8), (6.8, 13), (6.2, 19), (4.2, 24.2), (2.4, 26.2),
           (0.9, 23.6), (-1.2, 23.4), (-6.0, 18.8), (-8.0, 15.6), (-7.2, 13.0), (-4.0, 14.2),
           (-1.8, 12.4), (-3.6, 8.2), (-6.4, 3.4)]
    return _smooth(Polygon(pts), 0.4)


SHAPES = {"soldier": soldier, "ship": ship, "horse": horse}


def with_tab(shape, tab_w, tab_len):
    """Silhouette + the tab that is pushed through the slot of the base."""
    tab = box(-tab_w / 2, -tab_len, tab_w / 2, 0.05)
    return unary_union([shape, tab])


def base_disc(d, slot_w, slot_l, n=96):
    """Round base with a through slot (slot_w across, slot_l along x)."""
    disc = Point(0, 0).buffer(d / 2, n // 4)
    slot = box(-slot_l / 2, -slot_w / 2, slot_l / 2, slot_w / 2)
    return disc.difference(slot)
