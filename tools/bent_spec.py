"""bent_spec.py - Moonwalkz's BENT page: the delay board after a circuit bender got to it (drawn by tools/bent_board.py,
the family's shared board; this file only says what is on Moonwalkz's board).

The board: U1 the codec (ADC / DAC), U2 the delay DRAM, U3 the DSP, U4 the six-triangle LFO array, Y1 the sample-clock
crystal, a supply trimmer, an LFO-rate pot and the 9 V battery. The bends:
  WANDER   brass body contacts on the clock crystal            -> a finger on the crystal: every delay time wanders
  BIT ROT  a bodge wire tapped onto a DRAM data line            -> stray bits: stored samples flip sign, crackle in the repeats
  STARVE   a trimmer in the supply line                         -> starved rails: the feedback loop loses bits
  LEAK     a lead from the output back to the input             -> the wet is fed back into the input a second way
  HUM      two body contacts on the input                       -> mains hum under the repeats
  SHRED    a pot jammed across the LFO array                    -> the six triangle LFOs run fast and wide
  WORD     three jumpers on the DRAM's word size                -> stored samples at float / 12 bit / 8 bit
  BEND     the toggle that switches all of it in (down = the stock delay)
Dusk-violet solder mask, an astronaut's moon boot in the copper, REV GC-54.

Q-Links in COLUMNS (the house direction): left column (bank 1) Wander, Bit Rot, Starve, Shred; right column (bank 2)
Leak, Hum, Word, BEND. The two-column layout is registered here at import (the Lost Hertz way), so bent_board.py stays
identical to MoodRing's master. The dusk-violet mask and the boot are registered here too.
"""

import math

import bent_board as bb

# ---- Bitbratz's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("dusk", dict(sub=(40, 26, 78), pour=(104, 80, 164), hi=(124, 98, 186), hi2=(160, 134, 220),
                                 hatch=(150, 124, 214), panel=(20, 12, 42), line=(238, 232, 252),
                                 dim=(216, 206, 240), edge=(26, 16, 54), bevel=(132, 106, 196)))

_mascot_mask = bb.mascot_mask


def _boot_mask(kind, x, y, s=1.0):
    """An astronaut's moon boot standing in a crater: a puffy shaft with two straps, a chunky rounded toe, a deep ribbed
    sole and a few craters round it."""
    if kind != "moon boot":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        ax, ay = T(cx, cy)
        bb._ell(d, ax, ay, rx * s, ry * s, fill)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    poly([(40, 10), (112, 10), (120, 60), (124, 130), (38, 130), (34, 60)])                       # the puffy shaft
    ell(76, 12, 40, 10)                                                                             # the collar
    ell(76, 12, 28, 5, 0)
    poly([(32, 120), (126, 120), (140, 150), (190, 160), (214, 186), (210, 222), (22, 222), (20, 170)])  # the foot
    ell(188, 190, 30, 24)                                                                           # the rounded toe cap
    poly([(10, 214), (216, 214), (222, 244), (6, 244)])                                             # the sole
    for k in range(9):                                                                              # the ribs, cut out
        poly([(18 + k * 22, 222), (28 + k * 22, 222), (28 + k * 22, 238), (18 + k * 22, 238)], 0)
    for yy in (40, 72):                                                                             # two straps
        poly([(34, yy), (122, yy), (122, yy + 9), (34, yy + 9)], 0)
    poly([(46, 90), (54, 90), (56, 118), (46, 118)], 0)                                             # a highlight, cut out
    for cx, cy, rx in ((-16, 262, 26), (236, 264, 20), (150, 270, 14)):                             # craters round the boot
        extras.append((bb.bezier(T(cx - rx, cy), T(cx - rx * 0.6, cy + rx * 0.5), T(cx + rx * 0.6, cy + rx * 0.5), T(cx + rx, cy), 24), 1.8))
    dots.append((T(2, 270)[0], T(2, 270)[1], 4 * s))
    return m, extras, dots


bb.mascot_mask = _boot_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    """row 0 = the left column (spec "top"), row 1 = the right column (spec "bottom"); col = place, top to bottom."""
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    """One tall rectangle per Q-Link bank (each column of four panels)."""
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14             # left column: gold pads at x = 332, 14 px under each panel
RPAD = -14                        # right column: gold pads at x = 948, 14 px over each panel


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
U1 = (470, 112)          # codec
U2 = (790, 112)          # delay DRAM
U3 = (790, 214)          # the DSP
U4 = (470, 214)          # the LFO array
Y1 = (480, 316)          # sample-clock crystal
TRIM = (440, 440)        # the supply trimmer (STARVE)
POT = (640, 330)         # the LFO-rate pot (SHRED)
BATT = (770, 462)        # 9 V battery
CONTACTS = ((868, 330), (916, 330))   # body contacts (HUM)
JMP = (700, 400)         # the word-size jumpers (WORD)
CRYSTAL_CONTACTS = ((560, 308), (560, 342))


def parts(d, lyr):
    _ = lyr
    bb.dip(d, U1[0], U1[1], 8, 112, 58, ["CODEC", "ADC/DAC"], print_size=14)
    bb.silk_text(d, (U1[0] - 90, U1[1] + 20), "U1", 14)
    bb.dip(d, U2[0], U2[1], 16, 150, 58, ["DRAM", "2M x 16"], print_size=14)
    bb.silk_text(d, (U2[0] - 110, U2[1] + 20), "U2", 14)
    bb.dip(d, U3[0], U3[1], 8, 112, 58, ["DSP", "MOON-6"], print_size=14)
    bb.silk_text(d, (U3[0] - 90, U3[1] + 20), "U3", 14)
    bb.dip(d, U4[0], U4[1], 8, 112, 58, ["LFO x6", "TRIANGLE"], print_size=14)
    bb.silk_text(d, (U4[0] - 90, U4[1] + 20), "U4", 14)
    bb.crystal(d, Y1[0], Y1[1], "24.576")
    bb.silk_text(d, (Y1[0] - 10, Y1[1] - 32), "Y1", 13)
    bb.ceramic(d, Y1[0] + 50, Y1[1] - 6, 9, "22p")
    for c in CRYSTAL_CONTACTS:
        bb.body_contact(d, c[0], c[1], 10)
    bb.trimpot(d, TRIM[0], TRIM[1], 28, 60)
    bb.silk_text(d, (TRIM[0] - 12, TRIM[1] + 22), "RV1", 13)
    bb.trimpot(d, POT[0], POT[1], 26, 20)
    bb.silk_text(d, (POT[0] - 12, POT[1] + 22), "RV2  RATE", 13)
    bb.battery_9v(d, BATT[0], BATT[1], 150, 84)
    bb.silk_text(d, (BATT[0] + 40, BATT[1] - 22), "BT1  9V", 14, bold=True)
    for c in CONTACTS:
        bb.body_contact(d, c[0], c[1])
    for k in range(3):
        bb.silk_rect(d, (JMP[0] - 30 + k * 34 - 12, JMP[1] - 10, JMP[0] - 30 + k * 34 + 12, JMP[1] + 10), r=3)
    bb.silk_text(d, (JMP[0] - 40, JMP[1] + 16), "JP1  F 12 8", 12)
    bb.film_box(d, 560, 520, 34, 18, "100n")
    bb.silk_text(d, (556, 544), "C7", 12)
    bb.resistor(d, 440, 520, 520)
    bb.silk_text(d, (470, 496), "R9", 13)
    bb.resistor(d, 380, 450, 300)


SPEC = dict(
    mask="dusk",
    title="MOONWALKZ",
    rev="REV GC-54",
    mascot=("moon boot", 560, 236, 0.9),
    seed=54,
    top=[
        dict(kind="knob", param="Wander", name="Wander", pad_dx=LPAD, to=(Y1[0] - 30, Y1[1] + 12),
             path=bb.route_hv(lpad(0), (Y1[0] - 30, Y1[1] + 12))),
        dict(kind="knob", param="Bit Rot", name="Bit Rot", pad_dx=LPAD, to=(U2[0] - 40, U2[1] - 40),
             path=bb.route_hv(lpad(1), (U2[0] - 40, U2[1] - 40))),
        dict(kind="knob", param="Starve", name="Starve", pad_dx=LPAD, to=(TRIM[0] + 14, TRIM[1] + 6),
             path=bb.route_hv(lpad(2), (TRIM[0] + 14, TRIM[1] + 6))),
        dict(kind="knob", param="Shred", name="Shred", pad_dx=LPAD, to=(POT[0] + 12, POT[1] + 6),
             path=bb.route_hv(lpad(3), (POT[0] + 12, POT[1] + 6))),
    ],
    bottom=[
        dict(kind="knob", param="Leak", name="Leak", pad_dx=RPAD, to=(U3[0] + 66, U3[1]),
             path=bb.route_hv(rpad(0), (U3[0] + 66, U3[1]))),
        dict(kind="knob", param="Hum", name="Hum", pad_dx=RPAD, to=(CONTACTS[1][0], CONTACTS[1][1] - 12),
             path=bb.route_hv(rpad(1), (CONTACTS[1][0], CONTACTS[1][1] - 12))),
        dict(kind="seg", param="Word", name="Word", options=["Float", "12 bit", "8 bit"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(U1[0] + 64, U1[1]), (U2[0] - 80, U2[1])],                              # codec -> DRAM
        [(U2[0], U2[1] + 36), (U2[0], U3[1] - 36)],                              # DRAM -> DSP
        [(U1[0], U1[1] + 36), (U1[0], U4[1] - 36)],                              # codec <- LFO array
        [(U4[0] + 64, U4[1]), (U3[0] - 64, U3[1])],                              # LFO array -> DSP
        [(Y1[0] + 30, Y1[1] + 6), (Y1[0] + 30, 290), (U4[0], 290), (U4[0], U4[1] + 36)],   # clock
        [(BATT[0] + 70, BATT[1]), (BATT[0] + 70, 400 + 40), (TRIM[0], 440 + 40), (TRIM[0], TRIM[1] - 14)],   # supply
    ],
    parts=parts,
    tape=[(560, 372, 70, 20, -8, 41)],
    wires=[
        ((U2[0] - 50, U2[1] - 34), (U2[0] - 70, U2[1] - 80), (U2[0] + 10, U2[1] - 80), (U2[0] + 20, U2[1] - 34), (240, 200, 40)),   # BIT ROT tap
        ((POT[0] + 10, POT[1] - 12), (POT[0] + 40, POT[1] - 60), (U4[0] + 60, U4[1] + 60), (U4[0] + 40, U4[1] + 30), (60, 160, 236)),    # SHRED jam
    ],
    leads=[((U3[0] + 70, U3[1] + 4), (U1[0] - 70, U1[1] - 14), -20, 160, (220, 40, 40), 50)],                 # LEAK: out -> in
    glue=[(TRIM[0] + 18, TRIM[1] + 8, 18, 12)],
    kapton=[(JMP[0] + 6, JMP[1] - 30, 56, 14, 8, 21)],
    sticker=(1190, 396),
    notes=[
        (404, 168, "moonwalk the time", 19, -3),
        (610, 160, "rot a bit", 19, 3),
        (330, 360, "touch the xtal", 19, -4),
        (370, 488, "starve it", 19, 4),
        (860, 290, "lick here", 19, -3),
        (700, 436, "less bits", 19, 4),
        (560, 60, "shred the moon", 19, -3),
        (1130, 548, "flip it", 20, -5),
    ],
    arrows=[[(900, 560), (920, 552), (944, 540)]],
    skulls=[(1150, 120, 10)],
    stars=[(360, 250), (944, 500)],
    tag=(840, 395),
    legend=(360, 560),
)

PRODUCT = "Moonwalkz"
TABS = ["PEDAL", "ALT", "GLOBAL", "BENT"]
ACTIVE = 3
DEMO = {"Wander": (0.4, "40 %"), "Bit Rot": (0.25, "25 %"), "Starve": (0.0, "Off"), "Shred": (0.35, "35 %"),
        "Leak": (0.5, "50 %"), "Hum": (0.15, "15 %"), "Word": (1, ""), "Bend": (1, "")}
