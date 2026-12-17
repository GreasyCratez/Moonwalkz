"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] [--page pedal|global] (Blender 5.x), after
python tools/face_paint.py.

The normal MPC build uses this script's checked-in results in tools/chassis/: pedal.png (the PEDAL tab's plate),
pedal_alt.png (the ALT tab's: only the panel's spine is brighter), global.png (the GLOBAL tab's) and anchors.json
(where every live control sits on the screen, plus the screen position of the flat page's four corners, so the 2D
widgets are placed on the tilted boxes). All geometry, materials and lighting are original. Positions are in inches
(face_geom.py, flat page px x UNIT). A warm wooden table (planks, grain and a soft vignette in the shader) under a
big soft key light; the pedal and its ALT panel stand on it, joined by two blued-steel plates.
Same route as Howlz 0.2.0 (handbook references/pedal-3d-process.md).
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

DRAFT = "--draft" in sys.argv
PAGE = sys.argv[sys.argv.index("--page") + 1] if "--page" in sys.argv else "all"
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
SW, SH = 1280, 628
U = G.UNIT
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 24 if DRAFT else 256
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 8
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.image_settings.color_mode = "RGB"
scene.world = bpy.data.worlds.new("Room")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.20, 0.16, 0.13, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.10
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


def material(name, color, metal=0.0, rough=0.4, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.08
    return m


chrome = material("Chrome", (0.86, 0.86, 0.86), 1.0, 0.09)
satin = material("Satin button", srgb((226, 226, 222)), 1.0, 0.30)
black = material("Glossy black knob", (0.010, 0.010, 0.012), 0.0, 0.26, 0.35)
screwm = material("Black oxide screw", (0.05, 0.05, 0.055), 0.8, 0.35)
rubber = material("Black plastic", (0.012, 0.012, 0.012), 0.0, 0.5)
steel = material("Blued steel", srgb((70, 78, 98)), 1.0, 0.38)


def node_tree_nodes(mat):
    return mat.node_tree.nodes, mat.node_tree.links


def wood_material():
    """Warm planks: grain (a distorted wave + stretched noise), a darker seam between planks, a tone per plank,
    a satin finish, a bump from the fibres, and the vignette (darker toward the corners of the screen)."""
    m = bpy.data.materials.new("Wood table")
    m.use_nodes = True
    nt = m.node_tree
    n, l = nt.nodes, nt.links
    bsdf = n["Principled BSDF"]

    def N(kind, **kw):
        o = n.new(kind)
        for k, v in kw.items():
            if k == "op":
                o.operation = v
            else:
                setattr(o, k, v)
        return o

    def val(node, i, v):
        node.inputs[i].default_value = v
    tc = N("ShaderNodeTexCoord")
    sep = N("ShaderNodeSeparateXYZ")
    l.new(tc.outputs["Object"], sep.inputs["Vector"])
    PW = 2.55                                                           # plank width, inches
    div = N("ShaderNodeMath", op="DIVIDE")
    sh = N("ShaderNodeMath", op="ADD")                                 # planks run front to back
    l.new(sep.outputs["X"], sh.inputs[0])
    val(sh, 1, 0.0)
    l.new(sh.outputs[0], div.inputs[0])
    val(div, 1, PW)
    fl = N("ShaderNodeMath", op="FLOOR")
    l.new(div.outputs[0], fl.inputs[0])
    fr = N("ShaderNodeMath", op="SUBTRACT")                            # fractional part
    l.new(div.outputs[0], fr.inputs[0])
    l.new(fl.outputs[0], fr.inputs[1])
    inv = N("ShaderNodeMath", op="SUBTRACT")                           # 1 - frac
    val(inv, 0, 1.0)
    l.new(fr.outputs[0], inv.inputs[1])
    dmin = N("ShaderNodeMath", op="MINIMUM")
    l.new(fr.outputs[0], dmin.inputs[0])
    l.new(inv.outputs[0], dmin.inputs[1])
    sm = N("ShaderNodeMapRange")                                       # 0 on the seam, 1 on the board
    val(sm, 1, 0.0)
    val(sm, 2, 0.014)
    l.new(dmin.outputs[0], sm.inputs["Value"])
    # per-plank random: tone and a grain offset
    wn = N("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "1D"
    l.new(fl.outputs[0], wn.inputs["W"])
    rnd = wn.outputs["Value"]
    off = N("ShaderNodeMath", op="MULTIPLY")
    l.new(rnd, off.inputs[0])
    val(off, 1, 37.0)
    comb = N("ShaderNodeCombineXYZ")
    l.new(off.outputs[0], comb.inputs["Y"])
    add = N("ShaderNodeVectorMath", op="ADD")
    l.new(tc.outputs["Object"], add.inputs[0])
    l.new(comb.outputs["Vector"], add.inputs[1])
    mp = N("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 0.10, 1.0)
    mp.inputs["Rotation"].default_value = (0, 0, math.radians(1.0))
    l.new(add.outputs["Vector"], mp.inputs["Vector"])
    wave = N("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "X"
    wave.wave_profile = "SAW"
    val(wave, "Scale", 1.6)
    val(wave, "Distortion", 4.6)
    val(wave, "Detail", 5.0)
    val(wave, "Detail Scale", 1.4)
    val(wave, "Detail Roughness", 0.62)
    l.new(mp.outputs["Vector"], wave.inputs["Vector"])
    mp2 = N("ShaderNodeMapping")                                       # long fine fibres
    mp2.inputs["Scale"].default_value = (30.0, 0.06, 1.0)
    l.new(add.outputs["Vector"], mp2.inputs["Vector"])
    fib = N("ShaderNodeTexNoise")
    val(fib, "Scale", 4.0)
    val(fib, "Detail", 7.0)
    val(fib, "Roughness", 0.65)
    l.new(mp2.outputs["Vector"], fib.inputs["Vector"])
    mixg = N("ShaderNodeMix")
    mixg.data_type = "FLOAT"
    val(mixg, "Factor", 0.58)
    l.new(wave.outputs["Fac"], mixg.inputs["A"])
    l.new(fib.outputs["Fac"], mixg.inputs["B"])
    ramp = N("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.25
    cr.elements[0].color = (*srgb((120, 64, 28)), 1)
    cr.elements[1].position = 0.80
    cr.elements[1].color = (*srgb((200, 132, 72)), 1)
    e = cr.elements.new(0.52)
    e.color = (*srgb((146, 92, 48)), 1)
    l.new(mixg.outputs["Result"], ramp.inputs["Fac"])
    tone = N("ShaderNodeMapRange")                                     # plank tone 0.78 .. 1.12
    val(tone, 3, 0.70)
    val(tone, 4, 1.18)
    l.new(rnd, tone.inputs["Value"])
    c1 = N("ShaderNodeMix")
    c1.data_type = "RGBA"
    c1.blend_type = "MULTIPLY"
    val(c1, "Factor", 1.0)
    l.new(ramp.outputs["Color"], c1.inputs["A"])
    l.new(tone.outputs["Result"], c1.inputs["B"])
    c2 = N("ShaderNodeMix")                                            # the seam
    c2.data_type = "RGBA"
    c2.blend_type = "MULTIPLY"
    val(c2, "Factor", 1.0)
    l.new(c1.outputs["Result"], c2.inputs["A"])
    seam = N("ShaderNodeMapRange")
    val(seam, 3, 0.10)
    val(seam, 4, 1.0)
    l.new(sm.outputs["Result"], seam.inputs["Value"])
    l.new(seam.outputs["Result"], c2.inputs["B"])
    # vignette
    mpv = N("ShaderNodeMapping")
    mpv.inputs["Scale"].default_value = (0.9, 1.55, 1.0)
    l.new(tc.outputs["Object"], mpv.inputs["Vector"])
    ln = N("ShaderNodeVectorMath", op="LENGTH")
    l.new(mpv.outputs["Vector"], ln.inputs[0])
    vg = N("ShaderNodeMapRange")
    val(vg, 1, 3.0)
    val(vg, 2, 10.5)
    val(vg, 3, 1.0)
    val(vg, 4, 0.30)
    l.new(ln.outputs["Value"], vg.inputs["Value"])
    c3 = N("ShaderNodeMix")
    c3.data_type = "RGBA"
    c3.blend_type = "MULTIPLY"
    val(c3, "Factor", 1.0)
    l.new(c2.outputs["Result"], c3.inputs["A"])
    l.new(vg.outputs["Result"], c3.inputs["B"])
    l.new(c3.outputs["Result"], bsdf.inputs["Base Color"])
    # finish: satin, fibres in the roughness and the bump
    rg = N("ShaderNodeMapRange")
    val(rg, 3, 0.34)
    val(rg, 4, 0.58)
    l.new(fib.outputs["Fac"], rg.inputs["Value"])
    l.new(rg.outputs["Result"], bsdf.inputs["Roughness"])
    bump = N("ShaderNodeBump")
    val(bump, "Strength", 0.22)
    val(bump, "Distance", 0.02)
    l.new(fib.outputs["Fac"], bump.inputs["Height"])
    l.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    bsdf.inputs["Coat Weight"].default_value = 0.30
    bsdf.inputs["Coat Roughness"].default_value = 0.22
    bsdf.inputs["Specular IOR Level"].default_value = 0.45
    return m


def print_material(name, img_path, base, w_in, l_in):
    """Powder coat with the flat print projected straight down on the top (Object coordinates), plain coat on the walls."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    n, l = nt.nodes, nt.links
    bsdf = n["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = 0.50
    bsdf.inputs["Specular IOR Level"].default_value = 0.22
    bsdf.inputs["Coat Weight"].default_value = 0.05
    bsdf.inputs["Coat Roughness"].default_value = 0.30
    tc = n.new("ShaderNodeTexCoord")
    mp = n.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (0.5, 0.5, 0)
    mp.inputs["Scale"].default_value = (1.0 / w_in, 1.0 / l_in, 1)
    tex = n.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(img_path))
    tex.extension = "EXTEND"
    tex.interpolation = "Cubic"
    geo = n.new("ShaderNodeNewGeometry")
    sep = n.new("ShaderNodeSeparateXYZ")
    top = n.new("ShaderNodeMapRange")
    top.inputs["From Min"].default_value = 0.55
    top.inputs["From Max"].default_value = 0.90
    mixc = n.new("ShaderNodeMix")
    mixc.data_type = "RGBA"
    mixc.inputs["A"].default_value = (*srgb(base), 1)
    l.new(tc.outputs["Object"], mp.inputs["Vector"])
    l.new(mp.outputs["Vector"], tex.inputs["Vector"])
    l.new(geo.outputs["Normal"], sep.inputs["Vector"])
    l.new(sep.outputs["Z"], top.inputs["Value"])
    l.new(top.outputs["Result"], mixc.inputs["Factor"])
    l.new(tex.outputs["Color"], mixc.inputs["B"])
    l.new(mixc.outputs["Result"], bsdf.inputs["Base Color"])
    # a fine orange-peel grain in the coat
    nz = n.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 520.0
    nz.inputs["Detail"].default_value = 2.0
    l.new(tc.outputs["Object"], nz.inputs["Vector"])
    bp = n.new("ShaderNodeBump")
    bp.inputs["Strength"].default_value = 0.05
    bp.inputs["Distance"].default_value = 0.002
    l.new(nz.outputs["Fac"], bp.inputs["Height"])
    l.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return m, tex


def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def box(name, loc, dims, mat, bevel=0.035, segments=4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, mat, bevel, segments)


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    return finish(o, name, mat, bevel)


def lathe(name, x, y, z0, profile, mat, knurl=0, depth=0.0, seg=240):
    """A turned part from (z, r, knurl weight) rings; knurl > 0 cuts that many fine ribs where the weight is 1."""
    bm = bmesh.new()
    loops = []
    for zf, rf, kw in profile:
        loop = []
        for i in range(seg):
            a = i * math.tau / seg
            rib = 1.0 - depth * kw * (0.5 - 0.5 * math.cos(knurl * a)) if knurl else 1.0
            r = rf * rib
            loop.append(bm.verts.new((r * math.cos(a), r * math.sin(a), zf)))
        loops.append(loop)
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    cap = bm.verts.new((0, 0, profile[-1][0]))
    for i in range(seg):
        bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], cap))
    bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


def knob_profile(R, h):
    """Moonwalkz's knob: a knurled skirt, a dark gap, then a smooth glossy cone with a dimple at the tip."""
    Rs = G.BODY_K * R
    return [(0.00, 0.98 * Rs, 1.0), (0.02 * h, Rs, 1.0), (0.58 * h, Rs, 1.0), (0.62 * h, 0.99 * Rs, 0.3), (0.64 * h, 0.96 * Rs, 0.0),
            (0.66 * h, 1.02 * R, 0.0), (0.72 * h, R, 0.0), (0.78 * h, 0.985 * R, 0.0), (0.86 * h, 0.82 * R, 0.0),
            (0.93 * h, 0.52 * R, 0.0), (0.985 * h, 0.15 * R, 0.0), (h, 0.05 * R, 0.0), (0.985 * h, 0.0001, 0.0)]


wood = wood_material()
objects = []


def add(o):
    objects.append(o)
    return o


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


# the room: a table, a big warm key softbox top left, a front fill, a rim strip behind and a wide overhead reflector
bpy.ops.mesh.primitive_plane_add(size=90, location=(0, 0, 0))
table = bpy.context.object
table.name = "Table"
table.data.materials.append(wood)
area("Key softbox", (-11, 8, 13), 3600, (1.0, 0.96, 0.90), 8, 6, aim=(0, 0, 0.5))
area("Front fill", (3, -17, 11), 380, (1.0, 0.96, 0.92), 14, 5, aim=(0, 0, 0.5))
area("Right bounce", (15, 2, 8), 700, (0.90, 0.93, 1.0), 6, 8, aim=(0, 0, 0.5))
area("Back strip", (0, 14, 10), 800, (1.0, 0.90, 0.78), 18, 2.0, aim=(0, 0, 0.5))
area("Overhead reflector", (0, 3, 30), 600, (1.0, 0.99, 0.97), 28, 18, aim=(0, 0, 0))

# camera: in front of and above the page, tilted a little so the front walls show
TILT = math.radians(10)
DIST = 21.6
CAM_Y = -0.10                                  # where the optical axis meets the box tops, along the model y
CAM_X = 0.0
bpy.ops.object.camera_add()
cam = bpy.context.object
cam.data.type = "PERSP"
cam.data.lens = 70
scene.camera = cam


def aim_camera(top_z):
    target = Vector((CAM_X, CAM_Y, top_z))
    cam.location = target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST))
    cam.rotation_euler = (target - cam.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]


def flat_corners(z):
    return [pixel((*G.model_xy(u, v), z)) for (u, v) in ((0, 0), (G.W, 0), (0, G.HT), (G.W, G.HT))]


def build_knob(x_px, y_px, cap_px, top_z, anchors, key):
    """One knob: its skirt's base centre is BODY_DROP cap radii below the cap centre on the face (the printed ring is
    centred there). Anchors: the cap's rim centre on the screen and one cap radius along x and y."""
    R = cap_px / 2.0 * U
    h = 0.50 if cap_px >= 80 else 0.44
    x, y = G.model_xy(x_px, y_px + G.BODY_DROP * cap_px / 2.0)
    add(lathe("Knob " + key, x, y, top_z + 0.004, knob_profile(R, h), black, knurl=60, depth=0.06))
    z = top_z + 0.004 + 0.72 * h
    anchors[key] = dict(c=pixel((x, y, z)), ex=pixel((x + R, y, z)), ey=pixel((x, y + R, z)), cap_px=cap_px)


def build_stomp(x_px, top_z, anchors, key):
    x, y = G.model_xy(x_px, G.FS_Y)
    add(cyl("Stomp nut", (x, y, top_z + 0.05), G.FS_NUT * U, 0.10, chrome, bevel=0.022, n=96))
    add(cyl("Stomp collar", (x, y, top_z + 0.16), G.FS_COLLAR * U, 0.12, chrome, bevel=0.03, n=96))
    add(cyl("Stomp gap", (x, y, top_z + 0.214), G.FS_BTN * U + 0.02, 0.012, rubber, bevel=0, n=96))
    add(cyl("Stomp button", (x, y, top_z + 0.245), G.FS_BTN * U, 0.062, satin, bevel=0.030, n=96))
    anchors[key] = dict(c=pixel((x, y, top_z + 0.27)), base=pixel((x, y, top_z)))


def render(path):
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def build_pedal_page(layout):
    H = G.H_PEDAL
    aim_camera(H)
    fx, fy, fw, fh = G.FACE
    sx, sy, sw, sh = G.SLAB
    cx, cy = G.model_xy(fx + fw / 2.0, fy + fh / 2.0)
    mat_face, _ = print_material("Face coat", OUT / "face_pedal.png", (216, 214, 208), fw * U, fh * U)
    add(box("Pedal box", (cx, cy, H / 2), (fw * U, fh * U, H), mat_face, 0.10, 10))
    cx2, cy2 = G.model_xy(sx + sw / 2.0, sy + sh / 2.0)
    mat_slab, tex_slab = print_material("ALT panel coat", OUT / "face_slab.png", (88, 90, 100), sw * U, sh * U)
    add(box("ALT panel box", (cx2, cy2, H / 2), (sw * U, sh * U, H), mat_slab, 0.10, 10))
    for (bx, by) in G.BRACKETS:                                  # the two joiner plates and their screws
        x, y = G.model_xy(bx, by)
        bw, bl = G.BRACKET_SIZE
        add(box("Joiner plate", (x, y, H + 0.022), (bw * U, bl * U, 0.044), steel, 0.010, 3))
        for dx in (-17, 17):
            add(cyl("Joiner screw", (x + dx * U, y, H + 0.056), 0.050, 0.030, screwm, bevel=0.010, n=48))
    anchors = {}
    for i, (x, y, cap) in enumerate(G.face_knobs()):
        build_knob(x, y, cap, H, anchors, "face%d" % i)
    for i, (x, y, cap) in enumerate(G.alt_knobs()):
        build_knob(x, y, cap, H, anchors, "alt%d" % i)
    build_stomp(G.FS_L, H, anchors, "tap")
    build_stomp(G.FS_R, H, anchors, "bypass")
    layout["pedal"] = dict(corners=flat_corners(H), parts=anchors)
    render(OUT / ("pedal_draft.png" if DRAFT else "pedal.png"))
    tex_slab.image = bpy.data.images.load(str(OUT / "face_slab_alt.png"))
    render(OUT / ("pedal_alt_draft.png" if DRAFT else "pedal_alt.png"))


def build_global_page(layout):
    H = G.H_GLOBAL
    aim_camera(H)
    gx, gy, gw, gh = G.GLOBAL
    cx, cy = G.model_xy(gx + gw / 2.0, gy + gh / 2.0)
    mat, _ = print_material("Global coat", OUT / "face_global.png", (66, 58, 96), gw * U, gh * U)
    add(box("Global box", (cx, cy, H / 2), (gw * U, gh * U, H), mat, 0.09, 10))
    anchors = {}
    x, y, cap = G.G_KNOB
    build_knob(x, y, cap, H, anchors, "level")
    layout["global"] = dict(corners=flat_corners(H), parts=anchors)
    render(OUT / ("global_draft.png" if DRAFT else "global.png"))


def clear():
    for o in objects:
        bpy.data.objects.remove(o, do_unlink=True)
    objects.clear()


layout_path = OUT / "anchors.json"
layout = json.loads(layout_path.read_text()) if layout_path.exists() else {}
if PAGE in ("all", "pedal"):
    build_pedal_page(layout)
    clear()
if PAGE in ("all", "global"):
    build_global_page(layout)
    clear()
layout["size"] = [SW, SH]
layout["unit"] = U
layout_path.write_text(json.dumps(layout, indent=1) + "\n")
