#!/usr/bin/env python3
"""Moonwalkz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The PEDAL and ALT pages are drawn after the real pedal's face (reference photo in briefs/Moonwalkz-ref, never shipped):
a near-square matte silver-white box seen from above, six black knobs with a smooth conic cap, a knurled skirt and a
white triangle pointer (TIME and MIX large), a printed tick ring round every knob, thin geometric capital labels, a
thin wide wordmark with the two O's drawn as moon phases, a small line-art orbit with three moons, an ALT lamp on the
left, a phaser lamp with its SYNC PHASE / SLOW legends on the right, two chrome footswitches (TAP, BYPASS) and the
maker's mark at the bottom centre. No maker name, logo or product name or copied artwork anywhere.

Our one spin: the three stippled moons of the orbit art are three RECORDS in orbit (groove rings, a label dot, stippled
shadow), and the two O's of MOONWALKZ are moon phases whose shadow edge is a groove ring. Same line-art medium and
density as the real art, drawn from code. Our mark where theirs sits: the crate and "GreasyCratez".

Everything solid is rendered, not drawn flat: height maps and analytic shapes, supersampled, one top-left light. The
knob body is baked into the page background; the film strips hold only the white pointer.

The ALT layer (hold ALT on the real pedal) is laid open beside the face, the way the family's other pedals show their
hidden options: a second box bolted to the right, the same powder coat on the far side of the moon (a cool graphite,
printed in the face's own silver-white). Each of the six alt knobs stands where its top-layer twin stands on the face,
and DOTTED 8TH and FL FEEDBACK are two lamp keys where TAP and BYPASS stand. Between them, one big record as a
crescent moon.

Four tabs (function keys): PEDAL and ALT are the same screen (face + ALT panel); PEDAL puts the face's three strips
on the Q-Links, ALT the panel's three (the spine and the face's ALT lamp light up). GLOBAL is the slate-violet box
with what the pedal keeps out of sight or does not have (Level, Kill Dry, Trails / Sync MPC, Glide) and the table of
the sixteen modulation sections. BENT last (tools/bent_board.py, tools/bent_spec.py). One layout table drives both
TUI.json and the preview renders.

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>]
"""
import argparse
import json
import math
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402
import gc_mark     # noqa: E402  the Greasy.wtf mark

# The pedal, its ALT panel and the GLOBAL box are a rendered 3D scene (tools/render_pedal.py, results in tools/chassis/:
# plates pedal.png, pedal_alt.png, global.png and anchors.json). The flat page coordinates used below are mapped onto the
# plate by the homography of the box tops; knobs and footswitches use their own rendered anchors.
CHASSIS = os.path.join(HERE, "chassis")
with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCH = json.load(_f)


def _homography(corners):
    src = [(0, 0), (1280, 0), (0, 628), (1280, 628)]
    a, b = [], []
    for (x, y), (u, v) in zip(src, corners):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b.extend([u, v])
    h = np.linalg.solve(np.array(a, float), np.array(b, float))
    return np.append(h, 1.0).reshape(3, 3)


HOM = {k: _homography(ANCH[k]["corners"]) for k in ("pedal", "global")}


def S(plane, u, v):
    """Flat page px -> plate px, for a point on the top of a box."""
    p = HOM[plane] @ np.array([u, v, 1.0])
    return float(p[0] / p[2]), float(p[1] / p[2])


def plate_box(plane, x, y, w, h):
    """Top left (plate px) of a w x h image whose centre stands where flat (x + w/2, y + h/2) lands on the plate."""
    sx, sy = S(plane, x + w / 2.0, y + h / 2.0)
    return int(round(sx - w / 2.0)), int(round(sy - h / 2.0))


def _cap_px(part):
    a = ANCH["pedal"]["parts"][part]
    return 2.0 * math.hypot(a["ex"][0] - a["c"][0], a["ex"][1] - a["c"][1])


# the two knob sizes on screen: large (TIME, MIX and their ALT twins) and small
KNOB_BIG = int(round(sum(_cap_px(k) for k in ("face0", "face2", "alt0", "alt2")) / 4.0))
KNOB_SMALL = int(round(sum(_cap_px(k) for k in ("face1", "face3", "face4", "face5", "alt1", "alt3", "alt4", "alt5")) / 8.0))
STOMP_S = 80

FONT_LABEL = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")   # OFL (Barlow): the thin condensed print
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")  # OFL (Barlow)
FONT_SCRIPT = os.path.join(HERE, "fonts", "SedgwickAve-Regular.ttf")         # OFL (Sedgwick Ave)
FONT_JURA = os.path.join(HERE, "fonts", "Jura-VF.ttf")                       # OFL (Jura): geometric caps for the legends

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/moonwalkz_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "Time", "Feedback", "Mix", "Multiply", "Dimension", "Dynamics", "Tap", "Engage",
          "Early Mod", "Fb Filter", "Delay Level", "Late Mod", "Flanger Mode", "Flanger Speed", "Dotted 8th", "Half Speed",
          "Flanger Fb", "Phaser", "Kill Dry", "Trails", "Glide", "Sync MPC",
          "Wander", "Bit Rot", "Starve", "Leak", "Hum", "Shred", "Word", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Phaser": ["Off", "Slow", "Sync 1/1", "Sync 1/4"], "Word": ["Float", "12 bit", "8 bit"]}
BOOLS = ["Tap", "Engage", "Dotted 8th", "Half Speed", "Flanger Fb", "Kill Dry", "Trails", "Glide", "Sync MPC", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette (from the photo): matte silver-white face, near-black ink, amber lamps; our side box is slate violet
# ------------------------------------------------------------------------------------------------------------------
FACE_BASE = (216, 214, 208)       # the powder coat (the photo's face reads 110..140 in dim light: a touch lighter here)
INK = (30, 31, 35)                # the printed black
FAR_BASE = (88, 90, 100)          # the ALT panel: the same coat on the far side of the moon (a cool graphite)
FAR_PRINT = (228, 226, 220)       # its print: the face's own silver-white
FAR_SOFT = (164, 165, 174)
BOX2 = (66, 58, 96)               # the GLOBAL page's box (dusk violet, matte)
PRINT = (236, 232, 248)           # print on the violet box
PRINT_SOFT = (178, 170, 204)
AMBER = (255, 176, 64)
VALUE = (255, 200, 120)           # live values: a tiny amber display under each knob
DESK_HI, DESK_LO = (50, 48, 58), (22, 21, 28)
W, HT = 1280, 628
SS = 4                            # hardware supersampling
PS = 3                            # print supersampling

# Geometry. The face keeps the real pedal's proportions (nearly square) and its knob positions.
FX, FY, FW, FH = 8, 6, 574, 616
ROW1_X = (100, 295, 490)             # TIME, FEEDBACK, MIX
ROW1_Y = 90
ROW1_CAP = (88, 64, 88)
ROW2_X = (106, 295, 486)             # MULTIPLY, DIMENSION, DYNAMICS
ROW2_Y = (254, 248, 254)
CAP2 = 64
NAME_Y = {0: 161, 1: 161, 2: 161, 3: 317, 4: 301, 5: 307}      # printed name baseline per knob position (row 1: 0-2, row 2: 3-5)
SLOT_GAP = 12                        # from the centre of a printed name to the top of its value window
VAL_H, VAL_W = 22, 100
LAMP_Y, LAMP_L, LAMP_R = 436, 118, 447
HALF_BOX = (62, 468, 112, 22)        # the HALF SPEED row (x, y, w, h)
FS_Y, FS_L, FS_R, FS = 536, 112, 462, 88
STOMP_LBL = 34                       # the printed name is baked under the footswitch image
PH_ROWS_X, PH_ROWS_Y0, PH_ROW_H, PH_ROW_W = 476, 390, 23, 104   # the four phaser legend rows
B2X, B2Y, B2W, B2H = 600, 6, 672, 616    # the ALT panel: as tall as the face, bolted to its right
ALT_DX = 659                         # an alt knob stands this far right of its twin on the face
SPINE_X = 629                        # the panel's name, turned a quarter, between the two joiner plates
ALT_KEY_X = (762, 1147)              # DOTTED 8TH (where TAP stands), FL FEEDBACK (where BYPASS stands)
ALT_KEY_Y, ALT_KEY_W, ALT_KEY_H = 506, 124, 92
MOON = (954, 414, 58)                # the crescent record between the panel's Q-Link frames
GX, GY, GW, GH = 10, 8, 1260, 612    # the GLOBAL page's box
G_TEXT_X = GX + 34                   # left margin of its printed side
G_DIV = 800                          # the line between the print and the controls
G_COL = (918, 1136)                  # the two control columns: OUTPUT, TEMPO
G_KNOB_Y = 136
G_KEY_Y = (106, 276, 386)            # lamp keys: level with the knob, then the two rows under it
KEY_W, KEY_H = 176, 74


def font(path, size):
    return ImageFont.truetype(path, int(round(size)))


def jura(size, weight=300):
    f = ImageFont.truetype(FONT_JURA, int(round(size)))
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f



def rgba(rgb, a=255):
    return tuple(int(v) for v in rgb) + (int(a),)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy, 'lm' = left, 'rm' = right."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def down(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def grid(w, h):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return xx + 0.5, yy + 0.5


def to_img(rgb, alpha=None):
    """float arrays (h, w, 3) [+ alpha 0..1] -> PIL image."""
    a = np.clip(rgb, 0, 255).astype(np.uint8)
    if alpha is None:
        return Image.fromarray(a, "RGB")
    return Image.fromarray(np.dstack([a, (np.clip(alpha, 0, 1) * 255).astype(np.uint8)]), "RGBA")


def soft_blob(size, cx, cy, rx, ry, alpha, blur, colour=(0, 0, 0)):
    """A blurred ellipse on a transparent square: contact shadows and glows."""
    im = Image.new("RGBA", (size, size), rgba(colour, 0))
    ImageDraw.Draw(im).ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=rgba(colour, alpha))
    return im.filter(ImageFilter.GaussianBlur(blur))



# ------------------------------------------------------------------------------------------------------------------
# Light: one studio set-up for every piece of hardware (key light top left)
# ------------------------------------------------------------------------------------------------------------------
def normals(hm):
    gy, gx = np.gradient(hm.astype(np.float32))
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    return -gx * inv, -gy * inv, inv


_ENV_X = [-1.0, -0.72, -0.45, -0.2, 0.0, 0.16, 0.30, 0.42, 0.52, 0.66, 0.82, 1.0]
_ENV_Y = [44.0, 70.0, 52.0, 118.0, 176.0, 232.0, 250.0, 120.0, 58.0, 226.0, 255.0, 150.0]
ENV_FLAT = 176.0


def env(hm):
    """What a mirror with height map hm shows of the studio: a big soft light overhead, a dark gap, a strip light
    low at the top left, a dim floor at the bottom right. Returns luminance 0..255 (a flat mirror gives ENV_FLAT)."""
    nx, ny, nz = normals(hm)
    rx, ry = 2.0 * nz * nx, 2.0 * nz * ny          # the reflected view ray, sideways part
    d = -(0.47 * rx + 0.88 * ry)
    return np.interp(d, _ENV_X, _ENV_Y).astype(np.float32)


def diffuse(hm, amb=0.5):
    nx, ny, nz = normals(hm)
    lx, ly, lz = -0.42, -0.60, 0.68
    dif = np.clip(nx * lx + ny * ly + nz * lz, 0.0, None)
    return (amb + (1.0 - amb) * dif) / (amb + (1.0 - amb) * lz)


def sdf_round_box(xx, yy, x0, y0, x1, y1, r):
    cx, cy, hx, hy = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 - r, (y1 - y0) / 2 - r
    qx, qy = np.abs(xx - cx) - hx, np.abs(yy - cy) - hy
    return np.hypot(np.clip(qx, 0, None), np.clip(qy, 0, None)) + np.minimum(np.maximum(qx, qy), 0) - r


def sdf_hex(dx, dy, apothem, rot_deg):
    d = None
    for k in range(3):
        a = math.radians(rot_deg + 60 * k)
        v = np.abs(dx * math.cos(a) + dy * math.sin(a)) - apothem
        d = v if d is None else np.maximum(d, v)
    return d


def blur_f(a, sigma):
    """Gaussian blur of a float array (Pillow's filters do not take float images)."""
    rad = max(1, int(math.ceil(sigma * 3)))
    ker = np.exp(-0.5 * (np.arange(-rad, rad + 1) / sigma) ** 2).astype(np.float32)
    ker /= ker.sum()
    out = a.astype(np.float32)
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (rad, rad)
        src = np.pad(out, pad, mode="edge")
        acc = np.zeros_like(out)
        n = out.shape[axis]
        for i, kv in enumerate(ker):
            acc += kv * (src[i:i + n, :] if axis == 0 else src[:, i:i + n])
        out = acc
    return out


def value_noise(w, h, cell, rng):
    """Smooth noise 0..1 (bilinear blow-up of a small random grid, then blurred)."""
    small = rng.random((h // cell + 3, w // cell + 3)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w + 2 * cell, h + 2 * cell), Image.BICUBIC)
    return np.asarray(im.crop((cell, cell, cell + w, cell + h)), np.float32) / 255.0


# ------------------------------------------------------------------------------------------------------------------
# The matte box
# ------------------------------------------------------------------------------------------------------------------
def matte_box(w, h, radius, seed, base, grain=2.6, bevel=5.0, lit=0.0):
    """A die-cast box in matte powder coat, seen from above: a very soft light fall-off, a fine grain, and a rounded edge
    that catches the key light at the top left and falls dark at the bottom right. Returns RGBA with the box's alpha."""
    s = 2
    bw, bh = w * s, h * s
    rng = np.random.default_rng(seed)
    xx, yy = grid(bw, bh)
    d = sdf_round_box(xx, yy, 0, 0, bw, bh, radius * s)
    u, v = xx / bw, yy / bh
    cloud = value_noise(bw, bh, 110 * s, rng)
    fine = rng.random((bh, bw)).astype(np.float32)
    shade = 1.0 + 0.055 * (u - 0.35) + 0.035 * (v - 0.4) + 0.03 * (cloud - 0.5) + lit
    col = np.empty((bh, bw, 3), np.float32)
    for i in range(3):
        col[..., i] = base[i] * shade
    col += ((fine - 0.5) * grain)[..., None]
    col = np.asarray(Image.fromarray(np.clip(col, 0, 255).astype(np.uint8), "RGB").filter(ImageFilter.GaussianBlur(0.5)), np.float32)
    t = np.clip(-d / (bevel * s), 0.0, 1.0)
    hm = bevel * s * 0.85 * np.sqrt(1.0 - (1.0 - t) ** 2)
    nx, ny, nz = normals(hm)
    key = np.clip(-nx * 0.55 - ny * 0.62, -1.0, 1.0)             # +1 faces the top-left light
    col += (key * 40.0 * (t < 1.0))[..., None] * np.array([1.0, 1.0, 1.0], np.float32)
    alpha = np.clip(0.5 - d, 0.0, 1.0)
    return down(to_img(col, alpha), w, h)


def place_box(im, box, x, y, shadow=(5, 9, 9, 170)):
    dx, dy, blur, a = shadow
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sh.paste((0, 0, 0, a), (x + dx, y + dy), box.getchannel("A"))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    tight = Image.new("RGBA", im.size, (0, 0, 0, 0))
    tight.paste((0, 0, 0, 150), (x + 1, y + 2), box.getchannel("A"))
    im.alpha_composite(tight.filter(ImageFilter.GaussianBlur(2)))
    im.alpha_composite(box, (x, y))


# ------------------------------------------------------------------------------------------------------------------
# The knob: black, a smooth conic cap, a knurled skirt
# ------------------------------------------------------------------------------------------------------------------
BODY_K = 1.17           # skirt diameter / cap diameter
BODY_DROP = 0.07        # the skirt shows more below the cap than above it (we look down the shaft), in cap radii


def black_knob(cap_d, seed=7):
    """The knob without its pointer, with its shadow on the paint. Returns (RGBA, side); the cap's centre is the image
    centre. Cap: glossy black cone with two faint radial sheen lines and a dimple; skirt: knurled, lit from the top left."""
    side = int(cap_d * 1.75) // 2 * 2
    big = side * SS
    c = big / 2.0
    rc = cap_d * SS / 2.0
    xx, yy = grid(big, big)
    dx, dy = xx - c, yy - c
    r = np.hypot(dx, dy)
    ang = np.arctan2(dx, -dy)                              # radians clockwise from 12 o'clock
    off = BODY_DROP * rc
    rs = BODY_K * rc
    sx = 0.075 * rc
    rb = np.hypot(dx - sx, dy - off)
    angb = np.arctan2(dx - sx, -(dy - off))
    # --- the cap: a cone, so the brightness follows the angle, not the radius ----------------------------------------
    cone = 22.0 + 10.0 * (r / rc)
    sheen = np.zeros_like(r)
    for a0, wdt, k in ((math.radians(118), 0.07, 46.0), (math.radians(296), 0.06, 26.0), (math.radians(150), 0.16, 16.0), (math.radians(-40), 0.2, 12.0)):
        da = np.angle(np.exp(1j * (ang - a0)))
        sheen += k * np.exp(-(da / wdt) ** 2)
    cap = (cone + sheen * smooth(0.04 * rc, 0.5 * rc, r))[..., None] * np.array([1.0, 1.0, 1.06], np.float32)
    cap *= (1.0 - 0.7 * smooth(0.07 * rc, 0.0, r))[..., None]          # the dimple at the tip of the cone
    cap *= (1.0 - 0.55 * smooth(rc * 0.94, rc, r))[..., None]          # the cap's edge rolls off
    # --- the skirt: knurled ---------------------------------------------------------------------------------------------
    teeth = 0.5 + 0.5 * np.cos(angb * 60.0)
    lightk = 0.55 + 0.45 * np.cos(angb - math.radians(-50))
    skirt = (40.0 + 118.0 * lightk ** 1.6 * (0.40 + 0.60 * teeth))[..., None] * np.array([1.0, 1.0, 1.04], np.float32)
    ring = np.clip((rb - rc) / (rs - rc), 0.0, 1.0)
    skirt *= (1.0 - 0.45 * smooth(0.75, 1.0, ring))[..., None]           # the skirt's lower edge rolls under
    a_cap = np.clip((rc - r) + 0.5, 0.0, 1.0)[..., None]
    gap = smooth(rc + 0.045 * rc, rc, r)[..., None]
    skirt = skirt * (1.0 - 0.7 * gap)
    col = skirt * (1.0 - a_cap) + cap * a_cap
    a_body = np.clip((rs - rb) + 0.5, 0.0, 1.0)
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    im.alpha_composite(soft_blob(big, c + 0.12 * rc, c + off + 0.26 * rc, rs * 1.02, rs * 1.02, 150, 0.16 * rc))
    im.alpha_composite(soft_blob(big, c + 0.03 * rc, c + off + 0.05 * rc, rs * 1.04, rs * 1.04, 150, 0.05 * rc))
    im.alpha_composite(to_img(col, a_body))
    return down(im, side, side), side


def pointer_strip(cap_d, frames=127, sweep=300.0):
    """The film strip: only the white triangle near the rim of the cap (the knob itself is in the page)."""
    size = cap_d
    big = size * SS
    c = big / 2.0
    rc = big / 2.0
    strip = Image.new("RGBA", (size, size * frames), (255, 255, 255, 0))
    for fi in range(frames):
        t = fi / (frames - 1)
        a = math.radians(-90 - sweep / 2 + sweep * t)
        ux, uy = math.cos(a), math.sin(a)
        px_, py_ = -uy, ux
        im = Image.new("RGBA", (big, big), (250, 250, 250, 0))
        tip = (c + ux * rc * 0.90, c + uy * rc * 0.90)
        b0 = (c + ux * rc * 0.58 + px_ * rc * 0.115, c + uy * rc * 0.58 + py_ * rc * 0.115)
        b1 = (c + ux * rc * 0.58 - px_ * rc * 0.115, c + uy * rc * 0.58 - py_ * rc * 0.115)
        sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(sh).polygon([(x + SS * 0.6, y + SS * 0.9) for x, y in (tip, b0, b1)], fill=(0, 0, 0, 120))
        im = Image.alpha_composite(sh.filter(ImageFilter.GaussianBlur(SS * 0.7)), Image.new("RGBA", (big, big), (0, 0, 0, 0)))
        d = ImageDraw.Draw(im)
        d.polygon([tip, b0, b1], fill=(246, 246, 244, 255))
        d.line([tip, b0, b1, tip], fill=(246, 246, 244, 255), width=SS // 2, joint="curve")
        strip.paste(down(im, size, size), (0, fi * size))
    return strip



# ------------------------------------------------------------------------------------------------------------------
# Footswitch, lamps, bolts
# ------------------------------------------------------------------------------------------------------------------
def chrome_rgb(lum):
    """Chrome: cool in the lights, a little warm and blue-black in the darks."""
    t = np.clip(lum / 255.0, 0, 1)[..., None]
    lo = np.array([16.0, 17.0, 24.0], np.float32)
    hi = np.array([255.0, 255.0, 255.0], np.float32)
    return lo + (hi - lo) * t ** 0.9


def stomp(size, pressed=False):
    """Footswitch from above: a chrome hex nut with chamfered corners, the round chrome collar standing out of it,
    a dark gap and the domed satin button. The nut's faces are very slightly crowned, so the mirror shows the studio
    (light, dark gap, light) instead of one flat grey."""
    big = size * SS
    c = big / 2.0
    k = big / 100.0                                   # the drawing is laid out on a 100-unit square
    xx, yy = grid(big, big)
    dx, dy = xx - c, yy - c + 1.5 * k
    r = np.hypot(dx, dy)
    apo = 35.0 * k
    dh = r - apo                                      # a round barrel, as on the photo (no hex nut)
    # nut: a hex prism whose corners are cut by a cone, as on every machined nut
    nut_h = 16.0 * k
    side = np.clip(-dh * 3.4, 0.0, nut_h)
    cone = nut_h - np.clip(r - apo * 0.93, 0.0, None) * 0.55
    crown = -0.115 * (r * r) / apo
    hm = np.minimum(side, cone) + crown
    hm = np.where(dh < 0, hm, 0.0)
    # collar: a turned ring with a rounded lip
    r_col, lip = 31.0 * k, 4.6 * k
    col_h = nut_h + 13.0 * k
    tcol = np.clip((r_col - r) / lip, 0.0, 1.0)
    collar = nut_h + (col_h - nut_h) * np.sqrt(1.0 - (1.0 - tcol) ** 2) - 0.05 * (r * r) / r_col
    hm = np.where(r < r_col, np.maximum(hm, collar), hm)
    # the well round the button, then the button with a rounded edge and a low dome
    r_btn = (26.4 if not pressed else 25.9) * k
    gap_w = 1.3 * k
    well = col_h - 0.05 * r_col - np.clip((r_btn + gap_w + 2.6 * k - r), 0.0, None) * 1.5
    hm = np.where(r < r_btn + gap_w + 2.6 * k, np.minimum(hm, well), hm)
    in_gap = (r < r_btn + gap_w) & (r >= r_btn - 0.3 * k)
    btn_edge = 3.6 * k
    tb = np.clip((r_btn - r) / btn_edge, 0.0, 1.0)
    btn_top = col_h + (5.0 if not pressed else 2.5) * k
    btn = btn_top - btn_edge * (1.0 - np.sqrt(1.0 - (1.0 - tb) ** 2)) + 2.4 * k * (1.0 - (r / r_btn) ** 2)
    hm = np.where(r < r_btn, btn, hm)
    hm = blur_f(hm, SS * 0.4)
    lum = env(hm)
    col = chrome_rgb(lum)
    # the button is satin: its own light grey, softly shaded, with fine scratches and a breath of the chrome's reflection
    rng = np.random.default_rng(11)
    scr = blur_f(rng.random((big, big)).astype(np.float32) - 0.5, 1.1) * 3.0
    scr += np.repeat(blur_f(rng.random((big, 1)).astype(np.float32) - 0.5, 1.5), big, 1) * 0.5
    sh = diffuse(hm * 1.2, 0.60) * (1.0 if not pressed else 0.90)
    satin = np.array([232.0, 231.0, 226.0], np.float32)[None, None, :] * sh[..., None] * (1.0 + 0.09 * scr[..., None])
    satin = satin + 0.10 * (col - ENV_FLAT)
    wb = np.clip((r_btn - r) / (1.0 * k), 0.0, 1.0)[..., None]
    col = col * (1.0 - wb) + satin * wb
    col = np.where(in_gap[..., None], col * 0.10, col)
    # occlusion: where the collar stands on the nut, and the nut's own outline
    col *= (1.0 - 0.60 * smooth(r_col + 3.0 * k, r_col, r) * (r >= r_col))[..., None]
    col *= (1.0 - 0.45 * smooth(-1.6 * k, 0.0, dh) * (r >= r_col))[..., None]
    alpha = np.clip(0.5 - np.where(r < r_col, -1.0, dh), 0.0, 1.0)
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh_im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    rv = apo / math.cos(math.radians(30))
    ImageDraw.Draw(sh_im).ellipse([c - apo + 2.2 * k, c - 1.5 * k - apo + 4.0 * k, c + apo + 2.2 * k, c - 1.5 * k + apo + 4.0 * k], fill=(0, 0, 0, 225))
    im.alpha_composite(sh_im.filter(ImageFilter.GaussianBlur(2.4 * k)))
    im.alpha_composite(to_img(col, alpha))
    return down(im, size, size)


def lamp(size, on, lens_d=27.0):
    """A lamp as on the pedal: a translucent cap in a black hole. Lit: white-hot centre, amber rim, a halo spilling
    on the gloss paint. Dark: a deep amber-brown dome with one small highlight."""
    big = size * SS
    c = big / 2.0
    k = SS
    rl = lens_d / 2.0 * k
    xx, yy = grid(big, big)
    r = np.hypot(xx - c, yy - c)
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if on:
        halo = np.clip(1.0 - (r - rl) / (big / 2.0 - rl - k), 0.0, 1.0) ** 2.2 * (r > rl * 0.8)
        hcol = np.zeros((big, big, 3), np.float32) + np.array([255.0, 138.0, 30.0], np.float32)
        im.alpha_composite(to_img(hcol, halo * 0.55))
    # the hole's rim
    rim = np.clip((rl + 2.6 * k - r) + 0.5, 0, 1)
    rimcol = np.zeros((big, big, 3), np.float32) + (np.array([70.0, 26.0, 4.0]) if on else np.array([4.0, 4.0, 6.0])).astype(np.float32)
    im.alpha_composite(to_img(rimcol, rim))
    t = np.clip(r / rl, 0.0, 1.0)
    if on:
        core = np.array([255.0, 252.0, 236.0], np.float32)
        mid = np.array([255.0, 214.0, 132.0], np.float32)
        edge = np.array([255.0, 150.0, 34.0], np.float32)
        w1 = smooth(0.45, 0.86, t)[..., None]
        w2 = smooth(0.80, 1.0, t)[..., None]
        col = (core * (1 - w1) + mid * w1) * (1 - w2) + edge * w2
    else:
        dome = np.sqrt(np.clip(1.0 - t * t, 0.0, 1.0)) * rl * 0.55
        sh = diffuse(dome, 0.45)[..., None]
        col = np.array([66.0, 40.0, 20.0], np.float32) * sh * (1.0 - 0.45 * t[..., None] ** 2)
        hx, hy = c - rl * 0.34, c - rl * 0.40
        spot = np.clip(1.0 - np.hypot(xx - hx, yy - hy) / (rl * 0.30), 0.0, 1.0)[..., None] ** 1.5
        col = col + spot * 120.0
        ring = (smooth(0.78, 0.92, t) * smooth(1.0, 0.94, t))[..., None]
        col = col + ring * np.array([54.0, 30.0, 10.0], np.float32)
    im.alpha_composite(to_img(col, np.clip((rl - r) + 0.5, 0, 1)))
    return down(im, size, size)


def lamp_strip(size, frames):
    strip = Image.new("RGBA", (size, size * len(frames)), (0, 0, 0, 0))
    for fi, on in enumerate(frames):
        strip.paste(lamp(size, on), (0, fi * size))
    return strip


def lamp_key(w, h, text, on, note=None):
    """SYNC MPC on the side box: the pedal's big lamp with a printed legend beside it, and a small note under it
    (all in one touch area, so the Q-Link frame can enclose it cleanly)."""
    im = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    ls = 46
    ox = (w - 144) // 2
    im.alpha_composite(lamp(ls, on, lens_d=21.0), (ox, 0))
    big = Image.new("RGBA", (w * PS, h * PS), (255, 255, 255, 0))
    d = ImageDraw.Draw(big)
    tracked(d, ((ox + ls + 4) * PS, ls * PS / 2), text, font(FONT_LABEL, 20 * PS), rgba(PRINT), track=1.2 * PS, anchor="lm")
    if note:
        tracked(d, (w * PS / 2, (ls + 14) * PS), note, font(FONT_LABEL, 13 * PS), rgba(PRINT_SOFT), track=0.3 * PS)
    im.alpha_composite(down(big, w, h))
    return im


def bolt_head(size):
    """A black-oxide socket-head bolt."""
    big = size * SS
    c = big / 2.0
    xx, yy = grid(big, big)
    dx, dy = xx - c, yy - c
    r = np.hypot(dx, dy)
    rh = big * 0.40
    t = np.clip((rh - r) / (rh * 0.32), 0, 1)
    hm = rh * 0.5 * np.sqrt(1.0 - (1.0 - t) ** 2)
    dh = sdf_hex(dx, dy, rh * 0.42, 15.0)
    hm = np.where(dh < 0, hm - rh * 0.5 * np.clip(-dh / (rh * 0.12), 0, 1), hm)
    lum = env(hm)
    col = chrome_rgb(lum * 0.62) * np.array([0.92, 0.94, 1.0], np.float32)
    col = np.where((dh < 0)[..., None], col * 0.45, col)
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    im.alpha_composite(soft_blob(big, c + SS * 0.6, c + SS * 1.0, rh * 1.05, rh * 1.05, 200, SS * 0.9))
    im.alpha_composite(to_img(col, np.clip((rh - r) + 0.5, 0, 1)))
    return down(im, size, size)


def bracket(w, h):
    """The joiner plate that bolts the side box to the pedal: blued steel, two socket bolts."""
    s = SS
    bw, bh = w * s, h * s
    xx, yy = grid(bw, bh)
    d = sdf_round_box(xx, yy, 2 * s, 2 * s, bw - 2 * s, bh - 4 * s, 4 * s)
    t = np.clip(-d / (2.2 * s), 0, 1)
    hm = 2.4 * s * np.sqrt(1.0 - (1.0 - t) ** 2)
    lum = env(hm)
    rng = np.random.default_rng(5)
    brush = np.repeat(rng.uniform(0.92, 1.08, (bh, 1)).astype(np.float32), bw, 1)
    col = chrome_rgb(lum * 0.42)[..., :] * brush[..., None] * np.array([0.90, 0.94, 1.08], np.float32)
    im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    shd = np.clip(0.5 - (d - 1.0 * s), 0, 1)
    sh = to_img(np.zeros((bh, bw, 3), np.float32), shd * 0.8)
    im.alpha_composite(Image.new("RGBA", (bw, bh), (0, 0, 0, 0)))
    shim = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    shim.alpha_composite(sh, (0, 0))
    im.alpha_composite(shim.filter(ImageFilter.GaussianBlur(1.4 * s)).transform((bw, bh), Image.AFFINE, (1, 0, -1.0 * s, 0, 1, -2.0 * s)))
    im.alpha_composite(to_img(col, np.clip(0.5 - d, 0, 1)))
    im = down(im, w, h)
    b = bolt_head(14)
    im.alpha_composite(b, (5, (h - 2) // 2 - 7))
    im.alpha_composite(b, (w - 19, (h - 2) // 2 - 7))
    return im


def value_slot(w, h):
    """The window a live value sits in: a small recessed display let into the paint."""
    s = SS
    bw, bh = w * s, h * s
    xx, yy = grid(bw, bh)
    d = sdf_round_box(xx, yy, 0, 0, bw, bh, 5 * s)
    inside = np.clip(0.5 - d, 0, 1)
    depth = np.clip(-d / (3.0 * s), 0, 1)
    col = np.zeros((bh, bw, 3), np.float32)
    col += np.array([3.0, 3.0, 5.0], np.float32)
    v = yy / bh
    col += (10.0 * smooth(0.55, 1.0, v) * depth)[..., None] * np.array([1.0, 0.8, 0.55], np.float32)   # a faint amber floor glow
    # the cut edge: dark on the top and left (in shadow), a thin light line on the bottom and right
    hm = -3.0 * s * np.sqrt(1.0 - (1.0 - np.clip(-d / (1.6 * s), 0, 1)) ** 2)
    e = env(hm) - ENV_FLAT
    col += np.clip(e, 0, None)[..., None] * 0.36 * (depth < 0.6)[..., None]
    return down(to_img(col, inside), w, h)


# ------------------------------------------------------------------------------------------------------------------
# Print: everything silk-screened on the paint, drawn at 3x and reduced
# ------------------------------------------------------------------------------------------------------------------
class Print:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.im = Image.new("RGBA", (w * PS, h * PS), (255, 255, 255, 0))
        self.d = ImageDraw.Draw(self.im)

    def text(self, xy, s, size, fill=PRINT, track=1.0, anchor="mm", path=FONT_LABEL):
        return tracked(self.d, (xy[0] * PS, xy[1] * PS), s, font(path, size * PS), rgba(fill), track * PS, anchor) / PS

    def line(self, pts, width=2.0, fill=PRINT):
        self.d.line([(x * PS, y * PS) for x, y in pts], fill=rgba(fill), width=max(1, int(round(width * PS))))

    def poly(self, pts, fill=PRINT):
        self.d.polygon([(x * PS, y * PS) for x, y in pts], fill=rgba(fill))

    def rect(self, box, fill=PRINT, radius=0.0):
        b = [v * PS for v in box]
        if radius:
            self.d.rounded_rectangle(b, radius=radius * PS, fill=rgba(fill))
        else:
            self.d.rectangle(b, fill=rgba(fill))

    def ring(self, box, width=2.0, fill=PRINT):
        self.d.ellipse([v * PS for v in box], outline=rgba(fill), width=max(1, int(round(width * PS))))

    def arc(self, box, a0, a1, width=2.0, fill=PRINT):
        self.d.arc([v * PS for v in box], a0, a1, fill=rgba(fill), width=max(1, int(round(width * PS))))

    def paste_mask(self, mask, xy, fill=PRINT):
        """mask: an 'L' image already at print scale."""
        self.im.paste(rgba(fill), (int(round(xy[0] * PS)), int(round(xy[1] * PS))), mask)

    def spine(self, xy, s, size, fill=PRINT, track=4.0, path=FONT_SEMI):
        """Text turned a quarter to the left (it reads bottom to top), centred on xy."""
        fnt = font(path, size * PS)
        total = sum(self.d.textlength(ch, font=fnt) for ch in s) + track * PS * (len(s) - 1)
        asc, desc = fnt.getmetrics()
        m = Image.new("L", (int(total) + 8 * PS, asc + desc + 8 * PS), 0)
        tracked(ImageDraw.Draw(m), (m.width / 2, m.height / 2), s, fnt, 255, track * PS)
        m = m.rotate(90, expand=True, resample=Image.BICUBIC)
        self.im.paste(rgba(fill), (int(round(xy[0] * PS - m.width / 2)), int(round(xy[1] * PS - m.height / 2))), m)

    def flat(self):
        return down(self.im, self.w, self.h)


def polar(cx, cy, r, a):
    """a: degrees clockwise from 12 o'clock."""
    t = math.radians(a)
    return cx + math.sin(t) * r, cy - math.cos(t) * r


def ang_of(cc):                  # knob angle for a CC value, clockwise from 12 o'clock
    return -150.0 + 300.0 * cc / 127.0


def tick(p, cx, cy, a, r0, r1, width=1.5, fill=PRINT):
    p.line([polar(cx, cy, r0, a), polar(cx, cy, r1, a)], width=width, fill=fill)


def play(p, x, y, s=4.6, fill=PRINT):
    """The little 'play' triangle of the stop legends, centred on (x, y)."""
    p.poly([(x - s * 0.9, y - s), (x + s * 0.95, y), (x - s * 0.9, y + s)], fill=fill)


def knob_axis(cy, cap_d):
    """The ticks are printed round the shaft, which sits a little below the centre of the top as we see it."""
    return cy + BODY_DROP * cap_d / 2.0



# 8-bit glyphs, 11 x 11: the line under the name (ours, in place of the pedal's second-language line)
PIX = {
    "crate": ["..#.#.#.#..",
              "..#.#.#.#..",
              ".#########.",
              ".#.......#.",
              ".#..###..#.",
              ".#.......#.",
              ".#########.",
              ".#.......#.",
              ".#########.",
              ".#.......#.",
              ".#########."],
    "pacifier": ["....###....",
                 "...#...#...",
                 "...#...#...",
                 "....###....",
                 ".#########.",
                 "#.........#",
                 ".#########.",
                 "....#.#....",
                 "...#...#...",
                 "...#...#...",
                 "....###...."],
    "record": ["...#####...",
               "..#.....#..",
               ".#..###..#.",
               "#..#...#..#",
               "#.#..#..#.#",
               "#.#.###.#.#",
               "#.#..#..#.#",
               "#..#...#..#",
               ".#..###..#.",
               "..#.....#..",
               "...#####..."],
    "skull": ["..#######..",
              ".#.......#.",
              "#.........#",
              "#.##...##.#",
              "#.##...##.#",
              "#....#....#",
              ".#..###..#.",
              "..#.....#..",
              "..#.#.#.#..",
              "..#.#.#.#..",
              "...#####..."],
    "heart": ["...........",
              "..##...##..",
              ".#..#.#..#.",
              "#....#....#",
              "#.........#",
              "#.........#",
              ".#.......#.",
              "..#.....#..",
              "...#...#...",
              "....#.#....",
              ".....#....."],
    "bolt": ["......###..",
             ".....#.#...",
             "....#.#....",
             "...#.#.....",
             "..#..####..",
             "..###..#...",
             "....#.#....",
             "...#.#.....",
             "..#.#......",
             ".##........",
             ".#........."],
}


def pixels(p, name, x, y, px=2.0, fill=PRINT):
    """Draw glyph `name` with its top-left corner at (x, y); each cell is px screen pixels."""
    for j, row in enumerate(PIX[name]):
        for i, ch in enumerate(row):
            if ch == "#":
                p.rect([x + i * px, y + j * px, x + (i + 1) * px, y + (j + 1) * px], fill=fill)
    return 11 * px



def crate_mark(p, cx, cy, fill=PRINT):
    """Our mark where the maker's logo sits: the Greasy.wtf mark (tools/gc_mark.py), printed flat in one colour."""
    w = 130
    m = gc_mark.mask(w * PS)
    p.paste_mask(m, (cx - w / 2.0, cy - m.height / PS / 2.0), fill)


# ------------------------------------------------------------------------------------------------------------------

def stomp_labelled(text, pressed):
    """The footswitch is a 3D part of the plate, its name is in the print: the touch area is a clear picture."""
    return Image.new("RGBA", (STOMP_S + 8, STOMP_S + STOMP_LBL), (255, 255, 255, 0))


def alt_key(w, h, text, on, note):
    """A switch of the ALT panel: the pedal's lamp, its name under it and one line on what it does, in one touch area
    as wide as a knob cell (so the column's Q-Link frame stays straight)."""
    im = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    ls = 50
    im.alpha_composite(lamp(ls, on, lens_d=22.0), ((w - ls) // 2, 0))
    big = Image.new("RGBA", (w * PS, h * PS), (255, 255, 255, 0))
    d = ImageDraw.Draw(big)
    tracked(d, (w * PS / 2, (ls + 9) * PS), text, font(FONT_LABEL, 16.5 * PS), rgba(FAR_PRINT), track=0.9 * PS)
    tracked(d, (w * PS / 2, (ls + 30) * PS), note, font(FONT_LABEL, 15 * PS), rgba(FAR_SOFT), track=0.5 * PS)
    im.alpha_composite(down(big, w, h))
    return im


def ph_segment(w, h, text, on):
    """One caption of the phaser's 4-way touch strip: the active one is boxed and dark, the rest are plain."""
    im = Image.new("RGBA", (w * PS, h * PS), (255, 255, 255, 0))
    d = ImageDraw.Draw(im)
    if on:
        d.rounded_rectangle([1 * PS, 1 * PS, (w - 1) * PS, (h - 1) * PS], radius=3 * PS, fill=rgba(INK))
    tracked(d, (w * PS / 2, h * PS / 2), text, font(FONT_LABEL, 8.6 * PS), rgba((236, 232, 226) if on else INK), track=0.2 * PS)
    return down(im, w, h)


def red_led(size, on, lens_d):
    im = lamp(size, on, lens_d)
    a = np.array(im).astype(np.float32)
    if on:
        a[..., 1] *= 0.28
        a[..., 2] *= 0.22
    return Image.fromarray(a.clip(0, 255).astype(np.uint8), "RGBA")


def ph_display(w, h, mode):
    """Two tiny LEDs with their legends, as on the pedal: SYNC PHASE (white / amber), SLOW (red). value 0 off, 1 slow, 2 both, 3 sync."""
    sync_on, slow_on = mode in (2, 3), mode in (1, 2)
    im = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    ls = 20
    rows = ((h // 4, sync_on, "SYNC PHASE", False), (3 * h // 4, slow_on, "SLOW", True))
    big = Image.new("RGBA", (w * PS, h * PS), (255, 255, 255, 0))
    for cy, on, text, red in rows:
        im.alpha_composite((red_led if red else lamp)(ls, on, 10.5), (0, cy - ls // 2))
        tracked(ImageDraw.Draw(big), (22 * PS, cy * PS), text, font(FONT_LABEL, 12.0 * PS), rgba(INK), track=0.5 * PS, anchor="lm")
    im.alpha_composite(down(big, w, h))
    return im


def lamp_row(w, h, text, on, ink=INK, size=14.5):
    """A small lamp with its printed legend: one touch row (the phaser legends, HALF SPEED)."""
    im = Image.new("RGBA", (w, h), (255, 255, 255, 0))
    ls = 20
    im.alpha_composite(lamp(ls, on, lens_d=10.5), (-1, (h - ls) // 2))
    big = Image.new("RGBA", (w * PS, h * PS), (255, 255, 255, 0))
    tracked(ImageDraw.Draw(big), (19.5 * PS, h * PS / 2), text, font(FONT_LABEL, size * PS), rgba(ink), track=0.5 * PS, anchor="lm")
    im.alpha_composite(down(big, w, h))
    return im


# ------------------------------------------------------------------------------------------------------------------
# Moons and records: the stippled line art (ours: records in orbit; the O's of the wordmark are moon phases)
# ------------------------------------------------------------------------------------------------------------------
def disc_mask(r, shadow_dx, seed, record=True, shadow_k=0.82):
    """Ink for one stippled disc of radius r (screen px) at print scale. The lit part is a circle of radius shadow_k * r
    pushed `shadow_dx` (a fraction of r; sign = which side) toward the light; the rest of the disc is the shadow, filled
    with stipple, and the terminator is a thin ring: a groove. Lit part: groove rings and a label dot (a record).
    Returns (mask, size, centre) in print pixels."""
    pad = 4
    size = int((2 * r + 2 * pad) * PS)
    c = size / 2.0
    R = r * PS
    rng = np.random.default_rng(seed)
    m = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(m)
    lw = max(1, int(round(1.7 * PS)))
    d.ellipse([c - R, c - R, c + R, c + R], outline=255, width=lw)
    # the lit circle
    Rl = R * shadow_k
    lcx = c + shadow_dx * R
    inner = Image.new("L", (size, size), 0)
    ImageDraw.Draw(inner).ellipse([c - R + lw, c - R + lw, c + R - lw, c + R - lw], fill=255)
    lit = Image.new("L", (size, size), 0)
    ImageDraw.Draw(lit).ellipse([lcx - Rl, c - Rl, lcx + Rl, c + Rl], fill=255)
    lit = ImageChops.multiply(lit, inner)
    shadow = ImageChops.subtract(inner, lit)
    # the terminator groove: the lit circle's rim, clipped to the disc
    term = Image.new("L", (size, size), 0)
    ImageDraw.Draw(term).ellipse([lcx - Rl, c - Rl, lcx + Rl, c + Rl], outline=255, width=max(1, int(round(1.2 * PS))))
    m = ImageChops.lighter(m, ImageChops.multiply(term, inner))
    # stipple in the shadow
    n = int(math.pi * r * r * 1.5)
    pts = rng.uniform(-R, R, (n * 2, 2))
    pts = pts[np.hypot(pts[:, 0], pts[:, 1]) < R - lw]
    sh = np.asarray(shadow)
    dots = Image.new("L", (size, size), 0)
    dd = ImageDraw.Draw(dots)
    dr = 0.70 * PS
    for px_, py_ in pts[:n]:
        x, y = c + px_, c + py_
        if sh[int(y), int(x)] > 128:
            dd.ellipse([x - dr, y - dr, x + dr, y + dr], fill=255)
    m = ImageChops.lighter(m, dots)
    if record:
        grooves = Image.new("L", (size, size), 0)
        gd = ImageDraw.Draw(grooves)
        for k in (0.74, 0.58, 0.42):
            gd.ellipse([c - R * k, c - R * k, c + R * k, c + R * k], outline=255, width=max(1, int(round(0.9 * PS))))
        m = ImageChops.lighter(m, ImageChops.multiply(grooves, lit))
        ImageDraw.Draw(m).ellipse([c - R * 0.2, c - R * 0.2, c + R * 0.2, c + R * 0.2], fill=255)      # the label
        ImageDraw.Draw(m).ellipse([c - R * 0.05, c - R * 0.05, c + R * 0.05, c + R * 0.05], fill=0)    # the spindle hole
    return m, size, c


def paste_disc(p, cx, cy, r, shadow_dx, seed, record=True, fill=INK, shadow_k=0.82):
    m, size, c = disc_mask(r, shadow_dx, seed, record, shadow_k)
    p.paste_mask(m, (cx - c / PS, cy - c / PS), fill)


GLYPHS = {   # rectilinear thin geometric capitals on a unit cap height: (advance, [polylines])
    "M": (1.18, [[(0, 1), (0, 0), (0.59, 0.66), (1.18, 0), (1.18, 1)]]),
    "N": (0.95, [[(0, 1), (0, 0), (0.95, 1), (0.95, 0)]]),
    "W": (1.45, [[(0, 0), (0.24, 1), (0.725, 0.34), (1.21, 1), (1.45, 0)]]),
    "A": (0.95, [[(0, 1), (0, 0), (0.95, 0), (0.95, 1)], [(0, 0.54), (0.95, 0.54)]]),
    "L": (0.8, [[(0, 0), (0, 1), (0.8, 1)]]),
    "K": (0.95, [[(0, 0), (0, 1)], [(0.95, 0), (0.03, 0.58)], [(0.3, 0.4), (0.97, 1)]]),
    "Z": (0.9, [[(0, 0), (0.9, 0), (0, 1), (0.9, 1)]]),
}


def draw_word(p, cx, cy, cap, text, spec, sw, track, fill=INK, moons=None):
    """A line of the wordmark centred on (cx, cy): thin stroked letters, 'O' is a moon (spec: dict index -> (shadow_dx, seed))."""
    items, total = [], 0.0
    for i, ch in enumerate(text):
        wd = cap * 0.95 if ch == "O" else GLYPHS[ch][0] * cap
        items.append((ch, wd))
        total += wd + (track if i else 0)
    x = cx - total / 2.0
    for i, (ch, wd) in enumerate(items):
        if ch == "O":
            sdx, seed = spec[i]
            paste_disc(p, x + wd / 2.0, cy, cap * 0.5, sdx, seed, record=True, fill=fill, shadow_k=0.80)
        else:
            for line in GLYPHS[ch][1]:
                pts = [(x + gx * cap, cy - cap / 2.0 + gy * cap) for gx, gy in line]
                p.line(pts, width=sw, fill=fill)
                # square off the stroke ends and the corners
                for (qx, qy) in pts:
                    p.rect([qx - sw / 2.0, qy - sw / 2.0, qx + sw / 2.0, qy + sw / 2.0], fill=fill)
        x += wd + track


def orbit_art(p, cx, cy, fill=INK):
    """The line-art orbit: a tilted ring with three records on it (ours; the real art has three stippled moons)."""
    rx, ry, tilt = 58.0, 31.0, math.radians(-16)
    bodies = [(math.radians(158), 17.0, 0.55, 11), (math.radians(312), 11.5, -0.5, 12), (math.radians(62), 23.0, 0.5, 13)]

    def at(a):
        x, y = rx * math.cos(a), ry * math.sin(a)
        return cx + x * math.cos(tilt) - y * math.sin(tilt), cy + x * math.sin(tilt) + y * math.cos(tilt)

    pts = []
    for k in range(361):
        a = math.radians(k)
        q = at(a)
        if all(math.hypot(q[0] - at(b[0])[0], q[1] - at(b[0])[1]) > b[1] + 3.5 for b in bodies):
            pts.append(q)
        else:
            if len(pts) > 1:
                p.line(pts, width=1.6, fill=fill)
            pts = []
    if len(pts) > 1:
        p.line(pts, width=1.6, fill=fill)
    for a, r, sdx, seed in bodies:
        x, y = at(a)
        paste_disc(p, x, y, r, sdx, seed, True, fill)


def tick_ring(p, cx, cy, cap, fill=INK):
    """A ring of eleven short ticks round a knob (the horizontal ones a touch longer), as printed on the pedal."""
    ay = cy + BODY_DROP * cap / 2.0
    rb = cap / 2.0 * BODY_K
    for a in range(-150, 151, 30):
        r0, r1 = rb + 0.10 * cap / 2, rb + 0.34 * cap / 2
        if a in (-90, 90):
            r1 = rb + 0.46 * cap / 2
        p.line([polar(cx, ay, r0, a), polar(cx, ay, r1, a)], width=1.5, fill=fill)


def face_knob_boxes():
    boxes = []
    for i in range(3):
        boxes.append((ROW1_X[i], ROW1_Y, ROW1_CAP[i]))
    for i in range(3):
        boxes.append((ROW2_X[i], ROW2_Y[i], CAP2))
    return boxes


NAMES_TOP = ("TIME", "FEEDBACK", "MIX", "MULTIPLY", "DIMENSION", "DYNAMICS")
NAMES_ALT = ("EARLY MOD", "FB FILTER", "DELAY LEVEL", "LATE MOD", "FL MODE", "FL SPEED")
STOMP_TOP = ("TAP", "BYPASS")


def ang_cc(cc):
    return -150.0 + 300.0 * cc / 127.0


def face_print(p, alt):
    """The face's print (the same on both tabs; alt = the ALT tab is the open one)."""
    ink = INK
    for k, (cx, cy, cap) in enumerate(face_knob_boxes()):
        tick_ring(p, cx, cy, cap, ink)
        p.text((cx, NAME_Y[k]), NAMES_TOP[k], 16.5, ink, track=0.9)
    # MULTIPLY: the six numbers round its ring (the middles of their CC ranges)
    cx, cy, cap = face_knob_boxes()[3]
    ay = cy + BODY_DROP * cap / 2.0
    rb = cap / 2.0 * BODY_K
    for n, cc in enumerate((3.5, 20.0, 47.5, 75.0, 101.5, 121.5)):
        q = polar(cx, ay, rb + 17, ang_cc(cc))
        p.text(q, str(n + 1), 13, ink, track=0)
    # the wordmark: two lines between the Q-Link frames of banks A and C; the O's are moon phases, their shadow edge a groove
    mx = 8 + FW / 2.0 - 3
    draw_word(p, mx, 367, 34, "MOON", {1: (0.30, 21), 2: (-0.62, 22)}, 4.2, 11, ink)
    draw_word(p, mx, 411, 34, "WALKZ", {}, 4.2, 11, ink)
    # the orbit art and our mark
    orbit_art(p, mx, 484, ink)
    crate_mark(p, mx, 568, ink)
    # the lamps' legends
    p.text((LAMP_L - 36, LAMP_Y - 8), "ALT", 13.5, ink, track=0.8, anchor="rm")
    p.text((LAMP_L - 36, LAMP_Y + 8), "(HOLD)", 13.5, ink, track=0.8, anchor="rm")
    p.arc([LAMP_L - 36, LAMP_Y - 18, LAMP_L - 20, LAMP_Y + 18], 90, 270, width=1.3, fill=ink)


GLOBAL_NOTES = [
    "PEDAL and ALT are one screen: the pedal on the left, its ALT layer (hold ALT on the",
    "real pedal) laid open on the right. The PEDAL key puts the pedal's three strips on",
    "the Q-Links, the ALT key the ALT layer's three.",
    "TAP: two touches set the time (quarter notes).  HALF SPEED = hold TAP.",
    "PHASER: Slow 0.1 Hz, Sync = a quarter note of the delay time, both = a whole note.",
    "SYNC MPC follows the MPC's tempo while it plays; GLIDE slides to a new tempo.",
    "KILL DRY is for a send; TRAILS lets the repeats ring out in bypass.",
]
SECTIONS = ["OFF", "SLOW, SHALLOW", "MEDIUM, SHALLOW", "MEDIUM, WIDE", "FAST, WIDE", "FAST, EXAGGERATED", "FM 24 HZ", "FM 48 HZ",
            "FM 96 HZ", "M2 DOWN / M2 UP", "8VE DOWN / M3 UP", "5TH DOWN / 4TH UP", "MUTE / 4TH UP", "8VE DOWN / 5TH UP",
            "5TH DOWN / 8VE UP", "8VE DOWN / 8VE UP"]
FAR_NOTES = ("THE PEDAL'S ALT LAYER,", "ALWAYS OPEN HERE:", "EACH KNOB SITS WHERE ITS", "TWIN SITS ON THE FACE")


def alt_knob_boxes():
    return [(cx + ALT_DX, cy, cap) for cx, cy, cap in face_knob_boxes()]


def far_print(p, alt):
    """The ALT panel's print, in the face's silver-white. alt: the ALT tab is open (the spine lights up)."""
    for k, (cx, cy, cap) in enumerate(alt_knob_boxes()):
        tick_ring(p, cx, cy, cap, FAR_PRINT)
        p.text((cx, NAME_Y[k]), NAMES_ALT[k], 16.5, FAR_PRINT, track=0.9)
    p.spine((SPINE_X, HT / 2.0), "ALT LAYER", 19, FAR_PRINT if alt else FAR_SOFT, track=5.0)
    mx, my, mr = MOON
    paste_disc(p, mx, my, mr, -0.24, 31, record=True, fill=FAR_PRINT, shadow_k=0.84)   # a record as a crescent moon
    p.text((mx, my + mr + 26), "FAR SIDE", 17, FAR_PRINT, track=5.0)
    for i, t in enumerate(FAR_NOTES):
        p.text((mx, my + mr + 50 + i * 20), t, 15, FAR_SOFT, track=0.6)


def global_print(p):
    x0 = G_TEXT_X
    pixels(p, "crate", x0 - 2, GY + 16, 2.0, PRINT)
    p.text((x0 + 30, GY + 28), "MODULATION SECTIONS", 19, PRINT, track=1.6, anchor="lm")
    p.text((x0 + 262, GY + 29), "EARLY MOD / LATE MOD, ON THE ALT LAYER", 15, PRINT_SOFT, track=1.0, anchor="lm")
    p.line([(x0, GY + 46), (G_DIV - 30, GY + 46)], width=1.2, fill=PRINT_SOFT)
    for i, name in enumerate(SECTIONS):                       # the sixteen sections, two columns of eight
        col, row = divmod(i, 8)
        x = x0 + col * 330
        y = GY + 76 + row * 27
        p.text((x, y), "%d" % (i + 1), 16, PRINT_SOFT, track=0, anchor="lm")
        p.text((x + 26, y), name, 16, PRINT, track=0.5, anchor="lm")
    p.line([(x0, GY + 300), (G_DIV - 30, GY + 300)], width=1.2, fill=PRINT_SOFT)
    for i, t in enumerate(GLOBAL_NOTES):
        p.text((x0, GY + 328 + i * 25), t, 16, PRINT if i < 3 else PRINT_SOFT, track=0.2, anchor="lm")
    p.line([(x0, GY + 516), (G_DIV - 30, GY + 516)], width=1.2, fill=PRINT_SOFT)
    p.text((x0, GY + 544), "THREE RECORDS IN ORBIT", 15, PRINT_SOFT, track=1.6, anchor="lm")
    p.text((x0, GY + 570), "CRATE-DUG FILTH  •  MADE FOR MPC", 15, PRINT_SOFT, track=1.6, anchor="lm")
    # the controls: two columns
    p.line([(G_DIV, GY + 20), (G_DIV, GY + GH - 20)], width=1.2, fill=PRINT_SOFT)
    for cx, head in zip(G_COL, ("OUTPUT", "TEMPO")):
        p.text((cx, GY + 28), head, 19, PRINT, track=5.0)
        p.line([(cx - 96, GY + 46), (cx + 96, GY + 46)], width=1.2, fill=PRINT_SOFT)
    tick_ring(p, G_COL[0], G_KNOB_Y, CAP2, PRINT)
    p.text((G_COL[0], G_KNOB_Y + 53), "LEVEL", 16.5, PRINT, track=1.3)
    p.text((G_COL[0], G_KNOB_Y + 100), "MASTER", 15, PRINT_SOFT, track=0.5)
    orbit_art(p, (G_COL[0] + G_COL[1]) / 2.0, GY + 530, PRINT_SOFT)


def desk():
    xx, yy = grid(W, HT)
    v = np.clip(np.hypot((xx - W * 0.45) / W, (yy - HT * 0.4) / HT) * 1.25, 0, 1)[..., None]
    return to_img(np.array(DESK_HI, np.float32) * (1 - v) + np.array(DESK_LO, np.float32) * v).convert("RGBA")


def bake_slots(im, widgets):
    """The windows live values sit in (recessed displays let into the coat); the knobs themselves are in the plate."""
    slot = value_slot(VAL_W, VAL_H)
    for wd in widgets:
        if wd["kind"] == "knob":
            im.alpha_composite(slot, (wd["cx"] - VAL_W // 2, wd["cy"] + wd["size"] // 2 + wd["pill"]))


def plate(name):
    if os.environ.get("MOONWALKZ_DRAFT"):            # look at the draft renders while iterating on the art
        name = name.replace(".png", "_draft.png")
    return Image.open(os.path.join(CHASSIS, name)).convert("RGBA")


def draw_page(alt):
    """PEDAL / ALT: the rendered plate (alt: the ALT tab, its spine and the face's ALT lamp lit) with the value windows."""
    im = plate("pedal_alt.png" if alt else "pedal.png")
    bake_slots(im, pedal_widgets())
    lx, ly = S("pedal", LAMP_L, LAMP_Y)
    im.alpha_composite(lamp(66, alt, lens_d=25.0), (int(round(lx)) - 33, int(round(ly)) - 33))
    return im


def draw_global():
    im = plate("global.png")
    bake_slots(im, global_widgets())
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
def knob_w(size, pw=VAL_W):
    return max(size, pw) + 24


FACE_PARAMS = ("Time", "Feedback", "Mix", "Multiply", "Dimension", "Dynamics")
ALT_PARAMS = ("Early Mod", "Fb Filter", "Delay Level", "Late Mod", "Flanger Mode", "Flanger Speed")
PH_SEG = ((0, "OFF"), (1, "SLOW"), (3, "SYNC"), (2, "BOTH"))      # (parameter value, caption), left to right
PH_K = 0.88                                                  # the phaser display and legends are drawn at this scale
PH_DISP = (476, 392, 88, 41)


def knob_widgets(boxes, params, prefix):
    wg = []
    for k, (cx, cy, cap) in enumerate(boxes):
        a = ANCH["pedal"]["parts"]["%s%d" % (prefix, k)]
        big = cap == 88
        size = KNOB_BIG if big else KNOB_SMALL
        sx, sy = int(round(a["c"][0])), int(round(a["c"][1]))
        slot_top = int(round(S("pedal", cx, NAME_Y[k])[1] + SLOT_GAP))
        tp = int(size * (BODY_K - 1) / 2 + 0.46 * size / 2 + 3)
        wg.append(dict(kind="knob", param=params[k], cx=sx, cy=sy, size=size, strip="knob_big.png" if big else "knob_small.png",
                       pill=slot_top - (sy + size // 2), pw=VAL_W, vcol=VALUE, tpad=tp))
    return wg


def face_widgets():
    wg = knob_widgets(face_knob_boxes(), FACE_PARAMS, "face")
    hx, hy, hw, hh = HALF_BOX
    hx, hy = plate_box("pedal", hx, hy, hw, hh)
    wg.append(dict(kind="pill", param="Half Speed", idx=1, n=1, x=hx, y=hy, w=hw, h=hh, img="half", text="HALF SPEED", row=True))
    dx_, dy_, dw_, dh_ = PH_DISP                       # the phaser display and its four legends move together
    gx, gy = plate_box("pedal", dx_, dy_, dw_, dh_ + 2 + 16)
    dx_, dy_ = gx, gy
    wg.append(dict(kind="disp", param="Phaser", x=dx_, y=dy_, w=dw_, h=dh_, strip="ph_disp.png", frames=4))
    for k, (idx, text) in enumerate(PH_SEG):
        wg.append(dict(kind="legend", param="Phaser", idx=idx, n=4, x=dx_ + k * 22, y=dy_ + dh_ + 2, w=22, h=16, img="ph_%d" % idx, text=text))
    lx, ly = S("pedal", LAMP_R, LAMP_Y)
    wg.append(dict(kind="led", param="Engage", cx=int(round(lx)), cy=int(round(ly)), size=66, strip="led_amber.png", frames=2))
    for param, key, label, mom in (("Tap", "tap", STOMP_TOP[0], True), ("Engage", "bypass", STOMP_TOP[1], False)):
        c = ANCH["pedal"]["parts"][key]["c"]
        d = dict(kind="stomp", param=param, cx=int(round(c[0])), cy=int(round(c[1])), size=STOMP_S, label=label)
        if mom:
            d["momentary"] = True
        wg.append(d)
    return wg


def alt_widgets():
    wg = knob_widgets(alt_knob_boxes(), ALT_PARAMS, "alt")
    for p, cx, text, note in (("Dotted 8th", ALT_KEY_X[0], "DOTTED 8TH", "TIME x 3/4"),
                              ("Flanger Fb", ALT_KEY_X[1], "FL FEEDBACK", "A SHARPER FLANGE")):
        kx, ky = plate_box("pedal", cx - ALT_KEY_W // 2, ALT_KEY_Y, ALT_KEY_W, ALT_KEY_H)
        wg.append(dict(kind="pill", param=p, idx=1, n=1, x=kx, y=ky, w=ALT_KEY_W, h=ALT_KEY_H,
                       img=p.lower().replace(" ", "_"), text=text, note=note, far=True))
    return wg


def pedal_widgets():
    return face_widgets() + alt_widgets()


def global_widgets():
    a = ANCH["global"]["parts"]["level"]
    sx, sy = int(round(a["c"][0])), int(round(a["c"][1]))
    slot_top = int(round(S("global", G_COL[0], G_KNOB_Y + 53)[1] + SLOT_GAP))
    wg = [dict(kind="knob", param="Level", cx=sx, cy=sy, size=KNOB_SMALL, strip="knob_small.png", pill=slot_top - (sy + KNOB_SMALL // 2),
               pw=VAL_W, vcol=VALUE, tpad=int(KNOB_SMALL * (BODY_K - 1) / 2 + 0.46 * KNOB_SMALL / 2 + 3), bpad=22)]
    keys = (("Kill Dry", 0, 1, "THE DRY SIGNAL IS REMOVED"), ("Trails", 0, 2, "REPEATS RING OUT IN BYPASS"),
            ("Sync MPC", 1, 0, "FOLLOWS THE MPC TEMPO"), ("Glide", 1, 1, "TEMPO CHANGES SLIDE"))
    for p, col, row, note in keys:
        kx, ky = plate_box("global", G_COL[col] - KEY_W // 2, G_KEY_Y[row], KEY_W, KEY_H)
        wg.append(dict(kind="pill", param=p, idx=1, n=1, x=kx, y=ky, w=KEY_W, h=KEY_H,
                       img=p.lower().replace(" ", "_"), text=p.upper(), note=note))
    return wg


FACE_COLS = [["Time", "Multiply", "Half Speed", "Tap"], ["Feedback", "Dimension"], ["Mix", "Dynamics", "Phaser", "Engage"]]
ALT_COLS = [["Early Mod", "Late Mod", "Dotted 8th"], ["Fb Filter", "Flanger Mode"], ["Delay Level", "Flanger Speed", "Flanger Fb"]]
GLOBAL_COLS = [["Level", "Kill Dry", "Trails"], ["Sync MPC", "Glide"]]
QPAD = 4


def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        cw = knob_w(wd["size"], wd["pw"])
        tp, bp = wd.get("tpad", 0), wd.get("bpad", 0)
        return wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2 - tp, cw, wd["size"] + wd["pill"] + VAL_H + tp + bp
    if k == "stomp":
        s = wd["size"]
        return wd["cx"] - (s + 8) // 2, wd["cy"] - s // 2, s + 8, s + STOMP_LBL
    if k == "disp":
        return wd["x"], wd["y"], wd["w"], wd["h"]
    if k in ("button", "led"):
        s = wd["size"]
        return wd["cx"] - s // 2, wd["cy"] - s // 2, s, s
    return wd["x"], wd["y"], wd["w"], wd["h"]


def column_qrect(params, widgets):
    """One tall frame round a column's controls."""
    boxes = [widget_box(wd) for wd in widgets if wd["param"] in params]
    l = min(b[0] for b in boxes) - QPAD
    t = min(b[1] for b in boxes) - QPAD
    r = max(b[0] + b[2] for b in boxes) + QPAD
    btm = max(b[1] + b[3] for b in boxes) + QPAD
    l, t, r, btm = max(l, 2), max(t, 2), min(r, W - 2), min(btm, HT - 2)
    return "%d %d %d %d" % (l, t, r - l, btm - t)


def tab_rects(cols, widgets):
    return [column_qrect(c, widgets) for c in cols]


# (tab name, function key, background, widgets, Q-Link columns). PEDAL and ALT are the same screen.
PAGES = (("PEDAL", 0, "bg_pedal.png", pedal_widgets, FACE_COLS),
         ("ALT", 1, "bg_alt.png", pedal_widgets, ALT_COLS),
         ("GLOBAL", 2, "bg_global.png", global_widgets, GLOBAL_COLS))


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------

FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def knob_cell_def(strip, size, vcol, pill_dy, pw, tpad=0, bpad=0):
    """Knob + value readout. The cell is the knob plus a strip below it (the printed name is in the background)."""
    w = knob_w(size, pw)
    h = tpad + size + pill_dy + VAL_H + bpad
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(strip, 127), "%d %d %d %d" % (kx, tpad, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(vcol), 20.0), "%d %d %d %d" % ((w - pw) // 2, tpad + size + pill_dy - 1, pw, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000"), w, h


cell_defs_size = {}


def cell_name(wd):
    return "knob_%s_%d_%d_%d_%d_%d" % (wd["strip"].split(".")[0], wd["size"], wd["pill"], wd["pw"], wd.get("tpad", 0), wd.get("bpad", 0))


def build_tui(cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff0c0c10"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))

    def children_for(widgets):
        ch = []
        for wd in widgets:
            p = wd["param"]
            remap = [("Data", H(p))]
            k = wd["kind"]
            if k == "knob":
                name = cell_name(wd)
                cw, chh = cell_defs_size[name]
                ch.append(entry(p, name, obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2 - wd.get("tpad", 0), cw, chh), "Yes", "Hide", "Always", remap=remap))
            elif k in ("legend", "pill"):
                bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
            elif k in ("stomp", "button"):
                s = wd["size"]
                nm = "stomp_" + wd["label"].lower().replace(" ", "_")
                on, off = (nm + "_off.png", nm + "_off.png") if wd.get("momentary") else (nm + "_on.png", nm + "_off.png")
                ch.append(entry(p, "Button", button_data(on, off, 1, 1),
                                "%d %d %d %d" % (wd["cx"] - (s + 8) // 2, wd["cy"] - s // 2, s + 8, s + STOMP_LBL), "No", "Hide", "Always", remap=remap))
            elif k == "disp":
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                            ("numFrames", wd["frames"]), ("handleName", "Data"))
                ch.append(entry(p + " display", "Image", strip, "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always",
                                remap=remap))
            elif k == "led":
                s = wd["size"]
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                            ("numFrames", wd["frames"]), ("handleName", "Data"))
                ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always",
                                remap=remap))
        return ch

    tabs = []
    for name, fk, bg, widgets, cols in PAGES:
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(widgets()), "ff0c0c10", bg_image=bg)),
                        ("qlinkBoundsData", tab_rects(cols, widgets()))))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 3), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, "ff0c0c10", bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, chs in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(chs))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def build_qlinks():
    def qmap(groups):
        m = {}
        for c, params in enumerate(groups):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    entries = [obj(("Tab", k + 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(pg[4]))) for k, pg in enumerate(PAGES)]
    entries += [obj(("Tab", len(PAGES) + 1), ("SubTab", 1), ("Bank Direction", "Column"),
                    ("Q-Links", qmap(bent_spec.qlink_columns(bent_spec.SPEC))))]
    prog = qmap([["Time", "Feedback", "Mix", "Multiply"], ["Dimension", "Dynamics", "Early Mod", "Late Mod"],
                 ["Fb Filter", "Delay Level", "Flanger Mode", "Flanger Speed"], ["Level", "Phaser", "Half Speed", "Dotted 8th"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews (the knobs stand as on the reference photo, so the two can be laid side by side)
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 64, "Time": 80, "Feedback": 101, "Mix": 93, "Multiply": 79, "Dimension": 105, "Dynamics": 0, "Tap": 0, "Engage": 1,
        "Early Mod": 18, "Fb Filter": 63, "Delay Level": 0, "Late Mod": 8, "Flanger Mode": 0, "Flanger Speed": 62, "Dotted 8th": 0,
        "Half Speed": 0, "Flanger Fb": 1, "Phaser": 3, "Kill Dry": 0, "Trails": 1, "Glide": 1, "Sync MPC": 1}
DEMO_TEXT = {"Level": "-1.4 dB", "Time": "756 ms", "Feedback": "80 %", "Mix": "wet 90 %", "Multiply": "4 taps", "Dimension": "83 %",
             "Dynamics": "Off", "Early Mod": "Medium", "Fb Filter": "Flat", "Delay Level": "Auto", "Late Mod": "Slow",
             "Flanger Mode": "Env Down", "Flanger Speed": "17 ms"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS:
        return float(v)
    return v / 127.0


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, widgets, assets, qrect=None):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            py_ = wd["cy"] - s // 2 + s + wd["pill"]
            tracked(d, (wd["cx"], py_ + VAL_H / 2), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, rgba(wd["vcol"]), track=0.5)
        elif k in ("legend", "pill"):
            if wd["n"] > 1:
                on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]
            else:
                on = norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k in ("stomp", "button"):
            s = wd["size"]
            on = norm_of(p) >= 0.5
            nm = "stomp_" + wd["label"].lower().replace(" ", "_") if k == "stomp" else ""
            img = assets[nm + ("_on.png" if on and not wd.get("momentary") else "_off.png")]
            im.alpha_composite(img, (wd["cx"] - (s + 8) // 2 if k == "stomp" else wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "disp":
            im.alpha_composite(frame(assets[wd["strip"]], int(DEMO.get(p, 0)), wd["frames"]), (wd["x"], wd["y"]))
        elif k == "led":
            s = wd["size"]
            im.alpha_composite(frame(assets[wd["strip"]], int(DEMO.get(p, 0)), wd["frames"]), (wd["cx"] - s // 2, wd["cy"] - s // 2))
    if qrect:
        for q in ([qrect] if isinstance(qrect, str) else qrect):
            x, y, w, h = map(int, q.split())
            d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_big.png", pointer_strip(KNOB_BIG))
    save("knob_small.png", pointer_strip(KNOB_SMALL))
    for wd in face_widgets():
        if wd["kind"] == "stomp":
            nm = "stomp_" + wd["label"].lower().replace(" ", "_")
            save(nm + "_off.png", stomp_labelled(wd["label"], False))
            save(nm + "_on.png", stomp_labelled(wd["label"], True))
    save("led_amber.png", lamp_strip(66, [False, True]))
    for wd in face_widgets():
        if wd["kind"] == "legend":
            save(wd["img"] + "_on.png", ph_segment(wd["w"], wd["h"], wd["text"], True))
            save(wd["img"] + "_off.png", ph_segment(wd["w"], wd["h"], wd["text"], False))
        elif wd["kind"] == "disp":
            frames = Image.new("RGBA", (wd["w"], wd["h"] * 4), (255, 255, 255, 0))
            for m in range(4):
                frames.alpha_composite(ph_display(wd["w"], wd["h"], m), (0, m * wd["h"]))
            save(wd["strip"], frames)
        elif wd["kind"] == "pill":
            save(wd["img"] + "_on.png", lamp_row(wd["w"], wd["h"], wd["text"], True))
            save(wd["img"] + "_off.png", lamp_row(wd["w"], wd["h"], wd["text"], False))
    for wd in alt_widgets():
        if wd["kind"] == "pill":
            save(wd["img"] + "_on.png", alt_key(wd["w"], wd["h"], wd["text"], True, wd["note"]))
            save(wd["img"] + "_off.png", alt_key(wd["w"], wd["h"], wd["text"], False, wd["note"]))
    for wd in global_widgets():
        if wd["kind"] == "pill":
            save(wd["img"] + "_on.png", lamp_key(wd["w"], wd["h"], wd["text"], True, wd.get("note")))
            save(wd["img"] + "_off.png", lamp_key(wd["w"], wd["h"], wd["text"], False, wd.get("note")))

    bg_pedal, bg_alt, bg_global = draw_page(False), draw_page(True), draw_global()
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_alt.png", bg_alt), ("bg_global.png", bg_global)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for widgets in (pedal_widgets(), global_widgets()):
        for wd in widgets:
            if wd["kind"] == "knob":
                name = cell_name(wd)
                if name not in cell_defs:
                    cd, cw, chh = knob_cell_def(wd["strip"], wd["size"], wd["vcol"], wd["pill"], wd["pw"], wd.get("tpad", 0), wd.get("bpad", 0))
                    cell_defs[name] = cd
                    cell_defs_size[name] = (cw, chh)
    tui = build_tui(cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for (nm, _, _, widgets, cols), bg in zip(PAGES, (bg_pedal, bg_alt, bg_global)):
            render_preview(bg, widgets(), assets, tab_rects(cols, widgets())).convert("RGB").save(os.path.join(a.preview, "Moonwalkz - %s.png" % nm))
        render_preview(bg_pedal, pedal_widgets(), assets, None).convert("RGB").save(os.path.join(a.preview, "Moonwalkz - PEDAL (clean).png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Moonwalkz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()

