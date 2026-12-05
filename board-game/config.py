"""=====================  THE ONE PLACE TO ADJUST THE BOX  =====================

Measure your plywood / MDF with calipers (in several spots) and enter the
thickness here.  Then run:

        python make_box.py

All dimensions (box height, finger joints, slots, divider height, ...) are
re-computed, verified and written to  output/T<thickness>mm/ .

You can also override on the command line:   python make_box.py --thickness 4.2
"""

MATERIAL_THICKNESS = 3.0   # mm   <<<<<<<<<<  CHANGE THIS

# --- laser / material calibration (use output/.../00_test_coupon.svg to find these) ---
KERF = 0.15                # mm   width of the laser cut line (0 = your software already compensates)
FIT = 0.10                 # mm   extra gap in press-fit joints (tabs/fingers). 0.0 = very tight, 0.2 = loose
SLIDE_FIT = 0.30           # mm   extra gap in the loose crate dividers
LID_CLEARANCE = 0.4        # mm   side gap around the sliding lid (wood swells!)
GROOVE_PLAY = 0.2          # mm   vertical play of the lid in its groove (set with paper shims, see instructions)

# --- format: the box interior is the pad size + PAD_MARGIN ---
PAD_SIZE = (297.0, 210.0)  # mm   DIN A4 landscape; use (210, 148) for A5 ...
PAD_MARGIN = 8.0           # mm
PAD_SPACE_HEIGHT = 14.0    # mm   free height above the tokens for the pad / a thin block

# --- your laser bed (usable cutting area) ---
BED_SIZE = (600.0, 400.0)  # mm   (width, height)  e.g. (600,400) 60 W | (400,300) 40 W

# --- tokens (flat laser-cut pieces with the country symbol engraved) ---
COLOURS = 7                # Diplomacy has 7 powers, Risk uses 6 of them
ARMIES_PER_COLOUR = 16     # circles      : Diplomacy army / Risk infantry (1)
SHIPS_PER_COLOUR = 8       # 10 x 20 mm   : Diplomacy fleet / Risk artillery (10)
CAVALRY_PER_COLOUR = 4     # squares      : Risk cavalry (5)
TOKENS_PER_STACK = 8       # stack height in the box -> piece layer height = this x thickness + 2
