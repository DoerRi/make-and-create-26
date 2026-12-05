"""Blender (headless) renderer.   Usage:

    blender -b -P render/render.py -- <3d_folder> <out_folder> [jobs,comma,separated|all] [width] [samples]

Reads <3d_folder>/assembly.obj, scene.json and lid_A.png / lid_B.png written by make_box.py.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:]
D3, OUT = argv[0], argv[1]
JOBS = (argv[2] if len(argv) > 2 else "all").split(",")
WIDTH = int(argv[3]) if len(argv) > 3 else 1400
SAMPLES = int(argv[4]) if len(argv) > 4 else 48
os.makedirs(OUT, exist_ok=True)
S = json.load(open(os.path.join(D3, "scene.json")))
PARTS = {p["name"]: p for p in S["parts"]}
STEPS = S["steps"]
LID = S["lid"]
BOX = S["box"]


# ------------------------------------------------------------------ scene setup
def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


clear()
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.render.resolution_x = WIDTH
scene.render.resolution_y = int(WIDTH * 0.64)
scene.render.image_settings.file_format = "JPEG"
scene.render.image_settings.quality = 90
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.view_settings.exposure = 0.2


def mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m


def principled(m):
    return m.node_tree.nodes["Principled BSDF"]


def wood_material():
    m = mat("plywood")
    nt = m.node_tree
    bsdf = principled(m)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.02, 0.35, 0.02)
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.inputs["Scale"].default_value = 1.2
    wave.inputs["Distortion"].default_value = 6
    wave.inputs["Detail"].default_value = 3
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 4
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.62, 0.44, 0.24, 1)
    ramp.color_ramp.elements[1].color = (0.80, 0.62, 0.38, 1)
    mix = nt.nodes.new("ShaderNodeMath")
    mix.operation = "ADD"
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], wave.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(wave.outputs["Fac"], mix.inputs[0])
    nt.links.new(noise.outputs["Fac"], mix.inputs[1])
    mix.operation = "MULTIPLY_ADD"
    mix.inputs[2].default_value = 0.0
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    mul.inputs[1].default_value = 0.5
    nt.links.new(mix.outputs[0], mul.inputs[0])
    nt.links.new(mul.outputs[0], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.55
    return m


def flat_material(name, rgb, rough=0.45, emission=None, strength=0.0):
    m = mat(name)
    b = principled(m)
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    if emission:
        b.inputs["Emission Color"].default_value = (*emission, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m


def hex2rgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x ** 2.2 for x in c)         # sRGB -> linear


WOOD = wood_material()
HILITE = flat_material("hilite", (1.0, 0.45, 0.08), 0.5, emission=(1.0, 0.35, 0.05), strength=0.9)
PAPER = flat_material("paper", (0.92, 0.91, 0.86), 0.9)
BURN = flat_material("burn", (0.025, 0.012, 0.005), 0.7)
PAINT = {}


def paint(hexc):
    if hexc not in PAINT:
        PAINT[hexc] = flat_material("paint" + hexc, hex2rgb(hexc), 0.35)
    return PAINT[hexc]


# ------------------------------------------------------------------ geometry
def load_obj(path):
    objs, cur, verts, faces = {}, None, [], {}
    vcount = 0
    names = []
    for line in open(path):
        if line.startswith("o "):
            cur = line[2:].strip()
            names.append(cur)
            faces[cur] = []
        elif line.startswith("v "):
            verts.append(tuple(float(x) for x in line.split()[1:4]))
        elif line.startswith("f "):
            faces[cur].append(tuple(int(x.split("/")[0]) - 1 for x in line.split()[1:4]))
    for n in names:
        used = sorted({i for f in faces[n] for i in f})
        remap = {o: k for k, o in enumerate(used)}
        vs = [verts[i] for i in used]
        fs = [tuple(remap[i] for i in f) for f in faces[n]]
        me = bpy.data.meshes.new(n)
        me.from_pydata(vs, [], fs)
        me.update()
        for p in me.polygons:
            p.use_smooth = False
        ob = bpy.data.objects.new(n, me)
        bpy.context.scene.collection.objects.link(ob)
        objs[n] = ob
    return objs


OBJS = load_obj(os.path.join(D3, "assembly.obj"))
for n, ob in OBJS.items():
    p = PARTS[n]
    m = (PAPER if p["material"] == "paper" else BURN if p["material"] == "burn" else
         paint(p["colour"]) if (p["material"] == "paint" and p["colour"]) else WOOD)
    ob.data.materials.append(m)
    if p["kind"] in ("structure", "frame", "lid", "crate"):
        bv = ob.modifiers.new("bevel", "BEVEL")
        bv.width = 0.2
        bv.segments = 1
        bv.limit_method = "ANGLE"
    ob["base_mat"] = m.name

# table
bpy.ops.mesh.primitive_plane_add(size=6000, location=(BOX["x"] / 2, BOX["y"] / 2, -0.01))
TABLE = bpy.context.object
TABLE.data.materials.append(flat_material("table", (0.20, 0.22, 0.26), 0.7))

# lid pivot, decals
lx0, ly0, lx1, ly1 = LID["bounds"]
LCX, LCY = (lx0 + lx1) / 2, (ly0 + ly1) / 2
LZ0, LT = LID["z"], LID["t"]
LZC = LZ0 + LT / 2
pivot = bpy.data.objects.new("lid_pivot", None)
bpy.context.scene.collection.objects.link(pivot)
pivot.location = (LCX, LCY, LZC)


def decal(tag, bottom):
    path = os.path.join(D3, f"lid_{tag}.png")
    w, h = lx1 - lx0, ly1 - ly0
    bpy.ops.mesh.primitive_plane_add(size=1)
    pl = bpy.context.object
    pl.name = "decal_" + tag
    pl.scale = (w, h, 1)
    pl.location = (LCX, LCY, LZ0 + LT + 0.03)
    bpy.context.view_layer.update()
    m = mat("decal" + tag)
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(path)
    tex.interpolation = "Linear"
    bs = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bs.inputs["Roughness"].default_value = 0.6
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(bs.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    m.blend_method = "BLEND" if hasattr(m, "blend_method") else None
    pl.data.materials.append(m)
    if bottom:    # mirror plane through the lid mid-plane about the x axis through the lid centre
        M = Matrix.Translation((0, LCY, LZC)) @ Matrix.Rotation(math.pi, 4, "X") @ Matrix.Translation((0, -LCY, -LZC))
        pl.matrix_world = M @ pl.matrix_world
    return pl


DEC = [decal("A", False), decal("B", True)]
for ob in [OBJS["lid"]] + DEC:
    mw = ob.matrix_world.copy()
    ob.parent = pivot
    ob.matrix_parent_inverse = pivot.matrix_world.inverted()


# ------------------------------------------------------------------ tokens
TOK = []
POWERS = [p[0].lower() for p in S["powers"]]
HEX = {p[0].lower(): p[2] for p in S["powers"]}


def is_proto(n):
    return PARTS[n]["kind"] in ("token", "symbol")


for n in OBJS:
    if is_proto(n):
        OBJS[n].hide_render = True
        OBJS[n].hide_viewport = True


def token(kind, power, x, y, rot=0.0, z0=0.0):
    M = Matrix.Translation((x, y, z0)) @ Matrix.Rotation(math.radians(rot), 4, "Z")
    for src, m in ((OBJS[f"token_{kind}_{power}"], paint(HEX[power])), (OBJS[f"sym_token_{kind}_{power}"], BURN)):
        me = src.data.copy()
        me.transform(M)
        o = bpy.data.objects.new("tok", me)
        bpy.context.scene.collection.objects.link(o)
        o.data.materials.clear()
        o.data.materials.append(m)
        TOK.append(o)


def scatter_on_lid():
    """tokens standing on the Diplomacy side of the lid (fractions of the lid's visible area)"""
    w, h = lx1 - lx0, ly1 - ly0
    spots = [("army", "england", .19, .60, 20), ("army", "england", .22, .53, 70), ("ship", "england", .15, .66, 10),
             ("army", "france", .22, .43, 0), ("army", "france", .26, .36, 30), ("army", "germany", .31, .55, 5),
             ("army", "germany", .35, .50, 60), ("ship", "germany", .30, .66, 100), ("army", "russia", .52, .62, 0),
             ("army", "russia", .46, .70, 40), ("ship", "russia", .60, .78, 90), ("army", "turkey", .55, .15, 20),
             ("ship", "turkey", .47, .10, 15), ("army", "italy", .33, .30, 0), ("ship", "italy", .38, .17, 80),
             ("army", "austria", .38, .40, 10), ("army", "austria", .42, .44, 70), ("cav", "austria", .30, .12, 0)]
    for kind, pw, fx, fy, rot in spots:
        token(kind, pw, lx0 + fx * w, ly0 + fy * h, rot, z0=LZ0 + LT)


def pieces_beside(side=1):
    x0 = BOX["x"] + 30
    for i, pw in enumerate(POWERS):
        token("army", pw, x0 + (i % 4) * 22, -22 - (i // 4) * 22, 12 * i)
        token("ship", pw, x0 + (i % 4) * 30 + 6, 30 + (i // 4) * 16, 10 * i - 20)
    for i in range(3):
        token("cav", POWERS[(i * 2 + 1) % 7], x0 + 20 + i * 24, 70, 15 * i)


# ------------------------------------------------------------------ lights / camera
def setup_lights():
    for o in [o for o in bpy.data.objects if o.type in ("LIGHT", "CAMERA")]:
        bpy.data.objects.remove(o)
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy = 3.2
    sun.angle = math.radians(4)
    so = bpy.data.objects.new("sun", sun)
    bpy.context.scene.collection.objects.link(so)
    so.rotation_euler = (math.radians(48), math.radians(8), math.radians(-35))
    fill = bpy.data.lights.new("fill", "AREA")
    fill.energy = 4e5
    fill.size = 900
    fo = bpy.data.objects.new("fill", fill)
    bpy.context.scene.collection.objects.link(fo)
    fo.location = (BOX["x"] * 1.8, -BOX["y"] * 1.4, 900)
    fo.rotation_euler = (math.radians(35), math.radians(25), math.radians(35))
    w = bpy.context.scene.world or bpy.data.worlds.new("w")
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.75, 0.80, 0.90, 1)
    bg.inputs["Strength"].default_value = 0.7


def visible_objects():
    return [o for o in bpy.context.scene.objects if o.type == "MESH" and not o.hide_render and o != TABLE]


def frame(direction=(0.75, -1.0, 0.85), margin=1.12, lens=50, shift=(0, 0)):
    objs = visible_objects()
    pts = []
    for o in objs:
        for c in o.bound_box:
            pts.append(o.matrix_world @ Vector(c))
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    ctr = (mn + mx) / 2
    cam = bpy.data.cameras.new("cam")
    cam.lens = lens
    cam.clip_end = 1e6
    co = bpy.data.objects.new("cam", cam)
    bpy.context.scene.collection.objects.link(co)
    bpy.context.scene.camera = co
    d = Vector(direction).normalized()
    co.location = ctr + d * 1000
    look = (ctr - co.location).to_track_quat("-Z", "Y")
    co.rotation_euler = look.to_euler()
    bpy.context.view_layer.update()
    # fit: shrink/grow distance until all points are inside the frame
    aspect = scene.render.resolution_x / scene.render.resolution_y
    fov_x = 2 * math.atan(cam.sensor_width / (2 * lens))
    fov_y = 2 * math.atan(math.tan(fov_x / 2) / aspect)
    need = 0
    inv = co.matrix_world.inverted()
    for p in pts:
        q = inv @ p                       # camera space, looking down -Z
        need = max(need, abs(q.x) / math.tan(fov_x / 2) + q.z * -1 * -1 if False else 0)
    # robust: iterate
    dist = 600.0
    for _ in range(40):
        co.location = ctr + d * dist
        bpy.context.view_layer.update()
        inv = co.matrix_world.inverted()
        worst = 0
        for p in pts:
            q = inv @ p
            z = -q.z
            if z <= 1:
                worst = 10
                continue
            worst = max(worst, abs(q.x) / (z * math.tan(fov_x / 2)), abs(q.y) / (z * math.tan(fov_y / 2)))
        dist *= worst / (1 / margin) if worst > 0 else 1
    co.location = ctr + d * dist
    co.data.shift_x, co.data.shift_y = shift
    return co


def render(name, **fkw):
    setup_lights()
    frame(**fkw)
    scene.render.filepath = os.path.join(OUT, name + ".jpg")
    bpy.ops.render.render(write_still=True)
    print("rendered", name, flush=True)
    for o in [o for o in bpy.data.objects if o.type == "CAMERA"]:
        bpy.data.objects.remove(o)


# ------------------------------------------------------------------ state helpers
def base_mat(n):
    p = PARTS[n]
    return (PAPER if p["material"] == "paper" else BURN if p["material"] == "burn" else
            paint(p["colour"]) if (p["material"] == "paint" and p["colour"]) else WOOD)


def reset():
    for n, o in OBJS.items():
        o.location = (0, 0, 0)
        o.hide_render = is_proto(n)
        o.data.materials.clear()
        o.data.materials.append(base_mat(n))
    for o in DEC:
        o.hide_render = False
    pivot.rotation_euler = (0, 0, 0)
    pivot.location = (LCX, LCY, LZC)
    for o in TOK:
        bpy.data.objects.remove(o)
    TOK.clear()


def set_hidden(names, hidden=True):
    for n in names:
        OBJS[n].hide_render = hidden
        if n == "lid":
            for o in DEC:
                o.hide_render = hidden


def lid_move(dz=0.0, dx=0.0, dy=0.0, rot=0.0):
    pivot.location = (LCX + dx, LCY + dy, LZC + dz)
    pivot.rotation_euler = (math.radians(rot), 0, 0)


def move(names, vec, mat_=None):
    for n in names:
        if n == "lid":
            pivot.location = pivot.location + Vector(vec)
        else:
            OBJS[n].location = OBJS[n].location + Vector(vec)
        if mat_ is not None and n != "lid":
            OBJS[n].data.materials.clear()
            OBJS[n].data.materials.append(mat_)


ALL_PARTS = [n for n in OBJS if not is_proto(n)]


def job_hero(flip, name):
    reset()
    lid_move(rot=180 if flip else 0)
    if not flip:
        scatter_on_lid()
    pieces_beside()
    render(name, direction=(0.7, -1.0, 0.9), margin=1.08)


def job_open():
    """lid and pad pulled out to the right, token layer visible"""
    reset()
    move(["pad"], (BOX["x"] * 0.55, 0, 0))
    lid_move(dx=BOX["x"] * 1.12, dz=-LT, rot=180)
    pieces_beside()
    render("open_box", direction=(0.35, -1.0, 1.0), margin=1.05)


def job_slide():
    """lid half way out of its groove"""
    reset()
    lid_move(dx=BOX["x"] * 0.45)
    scatter_on_lid()
    render("lid_slide", direction=(0.9, -0.8, 0.55), margin=1.1)


def job_flip():
    reset()
    lid_move(dx=BOX["x"] * 1.2, dz=60, rot=100)
    pieces_beside()
    render("lid_flip", direction=(0.9, -0.9, 0.7), margin=1.1)


def job_exploded():
    reset()
    for si, st in enumerate(STEPS):
        for mv in st["moves"]:
            if mv["direction"][2] == 0 and mv["names"][0] in ("pad", "lid"):
                vec = [-c * (BOX["x"] * 0.9) for c in mv["direction"]]
            else:
                vec = [-c * mv["dist"] for c in mv["direction"]]
            move(mv["names"], vec)
    layer = {"bottom": 0, "wall": 0, "div": 70, "stack": 130, "ledge": 175, "spacer": 200, "lip": 225,
             "pad": 150, "lid": 215}
    for n in ALL_PARTS:
        k = ("lid" if n == "lid" else "pad" if n == "pad" else "stack" if n.startswith("stack") else
             "div" if n.startswith("div") else "ledge" if n.startswith("ledge") else
             "spacer" if n.startswith("spacer") else "lip" if n.startswith("lip") else
             "bottom" if n == "bottom" else "wall")
        move([n], (0, 0, layer[k]))
    render("exploded", direction=(0.8, -1.0, 0.7), margin=1.05)


def step_job(i):
    reset()
    st = STEPS[i]
    done = [n for s_ in STEPS[:i] for mv in s_["moves"] for n in mv["names"]]
    cur = [n for mv in st["moves"] for n in mv["names"]]
    later = [n for n in ALL_PARTS if n not in done and n not in cur]
    set_hidden(later, True)
    for mv in st["moves"]:
        horiz = mv["direction"][2] == 0 and mv["dist"] > 100
        d = BOX["x"] * 0.45 if horiz else (mv["dist"] if mv["dist"] > 0 else 25)
        move(mv["names"], [-c * d for c in mv["direction"]], HILITE)
    render(f"step_{i + 1:02d}_{st['id']}", direction=(0.7, -1.0, 0.9), margin=1.1)


def job_pieces():
    reset()
    for k, kind in enumerate(("army", "ship", "cav")):
        for c, pw in enumerate(POWERS):
            token(kind, pw, c * 26, k * 24, 0)
    for n in ALL_PARTS:
        OBJS[n].hide_render = True
    for o in DEC:
        o.hide_render = True
    render("pieces", direction=(0.0, -1.0, 1.6), margin=1.06)


ALLJOBS = {
    "hero_diplomacy": lambda: job_hero(False, "hero_diplomacy"),
    "hero_risk": lambda: job_hero(True, "hero_risk"),
    "open": job_open,
    "slide": job_slide,
    "flip": job_flip,
    "exploded": job_exploded,
    "pieces": job_pieces,
}
for i in range(len(STEPS)):
    ALLJOBS[f"step{i + 1}"] = (lambda i=i: step_job(i))

for j in (ALLJOBS if JOBS == ["all"] else JOBS):
    ALLJOBS[j]()
