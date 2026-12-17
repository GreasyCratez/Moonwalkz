"""Moonwalkz scene geometry, shared by the painter (face_paint.py), the 3D bake (render_pedal.py) and make_skin.py.
No dependencies (Blender's Python has no Pillow).

Everything is laid out on the FLAT PAGE the 2D skin was drawn on (1280 x 628 px, the same numbers make_skin.py uses);
face_paint.py asserts that they still agree. Model space (Blender): inches, x to the right, y to the back (top of the
screen), z up, the page centre (CX, CY) over the origin. One flat pixel = UNIT inches.
"""
W, HT = 1280, 628
CX, CY = 640.0, 314.0
UNIT = 0.0075

# boxes on the table (x, y, w, h in flat px), and how tall each stands (inches)
FACE = (8, 6, 574, 616)             # the pedal
SLAB = (600, 6, 672, 616)           # the ALT layer, laid open on its right (the far side of the moon)
GLOBAL = (10, 8, 1260, 612)         # the GLOBAL page's box
H_PEDAL = 1.50
H_GLOBAL = 1.05

BODY_K = 1.17                       # knob skirt diameter / cap diameter
BODY_DROP = 0.07                    # the skirt's base centre lies this far below the cap centre, in cap radii
ROW1_X, ROW1_Y, ROW1_CAP = (100, 295, 490), 90, (88, 64, 88)
ROW2_X, ROW2_Y, CAP2 = (106, 295, 486), (254, 248, 254), 64
ALT_DX = 659
G_KNOB = (918, 136, CAP2)

FS_Y, FS_L, FS_R = 536, 112, 462    # footswitches (centre, flat px)
FS_NUT, FS_COLLAR, FS_BTN = 30.8, 27.0, 23.2   # radii in flat px
BRACKETS = [(590, 96), (590, 540)]  # the joiner plates (centre), 52 x 30 px
BRACKET_SIZE = (52, 30)


def face_knobs():
    k = [(ROW1_X[i], ROW1_Y, ROW1_CAP[i]) for i in range(3)]
    return k + [(ROW2_X[i], ROW2_Y[i], CAP2) for i in range(3)]


def alt_knobs():
    return [(x + ALT_DX, y, c) for x, y, c in face_knobs()]


def model_xy(u, v):
    """Flat page px -> model x, y (inches)."""
    return (u - CX) * UNIT, (CY - v) * UNIT
