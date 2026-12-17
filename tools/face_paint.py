#!/usr/bin/env python3
"""Paint the flat prints the 3D bake lays on the boxes: python tools/face_paint.py

Writes tools/chassis/face_pedal.png, face_slab.png, face_slab_alt.png (the ALT tab's brighter spine) and
face_global.png. Each is the box's whole top at 3 px per flat page px (powder coat + silk screen), cropped from the
same Print layers make_skin.py always drew (make_skin.face_print / far_print / global_print), so the artwork stays
code. Knobs, footswitches, lamps and values are not in them: they are 3D or live.
"""
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import make_skin as M  # noqa: E402

OUT = os.path.join(HERE, "chassis")


def check_agree():
    pairs = [(G.W, M.W), (G.HT, M.HT), (G.FACE, (M.FX, M.FY, M.FW, M.FH)), (G.SLAB, (M.B2X, M.B2Y, M.B2W, M.B2H)),
             (G.GLOBAL, (M.GX, M.GY, M.GW, M.GH)), (G.face_knobs(), M.face_knob_boxes()), (G.alt_knobs(), M.alt_knob_boxes()),
             (G.G_KNOB, (M.G_COL[0], M.G_KNOB_Y, M.CAP2)), (G.FS_Y, M.FS_Y), (G.FS_L, M.FS_L), (G.FS_R, M.FS_R),
             (G.BODY_K, M.BODY_K), (G.BODY_DROP, M.BODY_DROP), (G.ALT_DX, M.ALT_DX)]
    for a, b in pairs:
        if a != b:
            sys.exit("face_geom.py and make_skin.py disagree: %s vs %s" % (a, b))


def crop(p, rect, base, strong=1):
    """strong 2: the print laid on twice, so thin light letters on a dark coat keep their weight once lit and filtered."""
    x, y, w, h = rect
    ps = M.PS
    im = Image.new("RGBA", (w * ps, h * ps), base + (255,))
    layer = p.im.crop((x * ps, y * ps, (x + w) * ps, (y + h) * ps))
    for _ in range(strong):
        im.alpha_composite(layer)
    return im.convert("RGB")


def main():
    check_agree()
    os.makedirs(OUT, exist_ok=True)
    p = M.Print(M.W, M.HT)
    M.face_print(p, False)
    for name, fx in (("TAP", G.FS_L), ("BYPASS", G.FS_R)):                  # the footswitch names, under each switch
        p.text((fx, G.FS_Y + 67), name, 15.5, M.INK, track=0.9)
    crop(p, G.FACE, M.FACE_BASE).save(os.path.join(OUT, "face_pedal.png"), optimize=True)
    for alt in (False, True):
        p = M.Print(M.W, M.HT)
        M.far_print(p, alt)
        crop(p, G.SLAB, M.FAR_BASE, 2).save(os.path.join(OUT, "face_slab_alt.png" if alt else "face_slab.png"), optimize=True)
    p = M.Print(M.W, M.HT)
    M.global_print(p)
    crop(p, G.GLOBAL, M.BOX2, 2).save(os.path.join(OUT, "face_global.png"), optimize=True)
    print("face_paint: prints written to", OUT)


if __name__ == "__main__":
    main()
