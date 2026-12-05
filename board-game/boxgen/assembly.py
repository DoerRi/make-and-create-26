"""The build order.  The same list drives (1) the collision-free-insertion check,
(2) the exploded renders and (3) the HTML instructions."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Move:
    names: list           # parts that move together
    direction: tuple      # unit vector: the way they travel INTO place
    dist: float           # travel distance (also the explode distance in renders)


@dataclass
class Step:
    id: str
    title: str
    text: str
    moves: list = field(default_factory=list)
    glue: bool = False


def steps(d):
    cols = [p.name for p in d.crate_parts() if p.name.startswith("div_col")]
    rows = [p.name for p in d.crate_parts() if p.name.startswith("div_row")]
    stacks = [p.name for p in d.stack_parts]
    DOWN, UP = (0, 0, -1), (0, 0, 1)
    S = []
    S.append(Step("bottom", "Bottom plate", "Lay the bottom plate flat on the table, smooth side up.",
                  [Move(["bottom"], DOWN, 0)]))
    S.append(Step("front", "Front wall", "Press the front wall onto the bottom plate: its tabs drop into the "
                  "slots. Add glue to the tabs.", [Move(["wall_front"], DOWN, 40)], glue=True))
    S.append(Step("left", "Left wall", "Slide the left wall in from the side. Its corner fingers interlock "
                  "with the front wall while its tabs slide into the bottom plate.",
                  [Move(["wall_left"], (1, 0, 0), 40)], glue=True))
    S.append(Step("back", "Back wall", "Slide the back wall in from behind.",
                  [Move(["wall_back"], (0, -1, 0), 40)], glue=True))
    S.append(Step("right", "Right wall", "Last wall: slide it in from the right so both corners close. "
                  "Check squareness, wipe off glue squeeze-out and let it dry.",
                  [Move(["wall_right"], (-1, 0, 0), 40)], glue=True))
    S.append(Step("crate_cols", "Long dividers", f"Stand the {len(cols)} long dividers (slots facing UP) in the box. "
                  "No glue - the crate stays removable.", [Move([n], DOWN, 60) for n in cols]))
    S.append(Step("crate_rows", "Short dividers", "Lower each short divider (slots facing DOWN) onto the long "
                  "dividers; the half-lap slots lock into each other.", [Move([n], DOWN, 60) for n in rows]))
    S.append(Step("ledge", "Ledge frame", "Glue the U-shaped ledge frame onto the wall tops (open side to the "
                  "RIGHT): the wall tabs go through its notches. The lid will rest on it.",
                  [Move(["ledge_frame"], DOWN, 40)], glue=True))
    S.append(Step("spacer", "Spacer frame", "Glue the second U-frame on top of the ledge. Its opening is the lid "
                  "groove.", [Move(["spacer_frame"], DOWN, 40)], glue=True))
    S.append(Step("lip", "Lip frame", "Use the lid as a gauge: lay it in the groove wrapped in one sheet of printer paper, "
                  "glue the lip frame onto the spacer over it (the paper leaves ~0.2 mm of play) and pull the "
                  "lid out again before the glue sets.", [Move(["lip_frame"], DOWN, 40)], glue=True))
    S.append(Step("pieces", "Fill with tokens", "Lay the tokens in stacks, one colour per row (front to back). "
                  "All stacks can be lifted straight out later.", [Move([n], DOWN, 70) for n in stacks]))
    S.append(Step("pad", "A4 pad", "Slide an A4 pad (or paper) in from the right. It lies on top of the piece "
                  "layer, under the ledge.", [Move(["pad"], (-1, 0, 0), d.X_out + 20)]))
    S.append(Step("lid", "Lid", "Slide the lid in from the right until it stops. Either side up - pull it out "
                  "with a finger in the hole, turn it over, slide it back in to change the game.",
                  [Move(["lid"], (-1, 0, 0), d.X_out + 20)]))
    return S
