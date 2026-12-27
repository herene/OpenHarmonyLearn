"""Blender headless generator for the synthetic fire-safety scene.

Run:
  blender.exe --background --factory-startup --python scripts/generate_scene.py -- <outdir> [--frames N] [--skip-render]

Outputs:
  <outdir>/frames/frame_000.png ... (RGB 640x360)
  <outdir>/gt/camera.json, <outdir>/gt/gt.json
  <outdir>/video/synthetic_fire.gif (made later by make_gif.py)
"""
import bpy
import sys
import os
import math
import json
import argparse
import random
import time
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import scene_spec as S


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir", nargs="?", default=os.path.join(os.path.dirname(HERE), "data"))
    ap.add_argument("--frames", type=int, default=S.FRAME_COUNT)
    ap.add_argument("--skip-render", action="store_true")
    ap.add_argument("--samples", type=int, default=24)
    return ap.parse_args(argv)


outdir = parse_args().outdir
opts = parse_args()
frame_count = opts.frames
frames_dir = os.path.join(outdir, "frames")
gt_dir = os.path.join(outdir, "gt")
os.makedirs(frames_dir, exist_ok=True)
os.makedirs(gt_dir, exist_ok=True)

print("SCENE_GEN start", time.strftime("%H:%M:%S"), flush=True)

# ---------------------------------------------------------------------------
# Reset and render settings
# ---------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = S.WIDTH
scene.render.resolution_y = S.HEIGHT
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.image_settings.color_depth = "8"
scene.render.film_transparent = False
scene.render.fps = int(S.FPS)
scene.render.fps_base = 1.0
scene.frame_start = 0
scene.frame_end = frame_count - 1
try:
    scene.eevee.taa_render_samples = opts.samples
except Exception as e:
    print("eevee sample setting skipped:", e)
try:
    scene.eevee.use_raytracing = True
except Exception:
    pass
try:
    scene.view_settings.view_transform = "AgX"
except Exception:
    pass
scene.view_settings.exposure = 0.25

# World: cool dark ambient so orange fire glows.
world = bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
if bg:
    bg.inputs[0].default_value = (0.025, 0.035, 0.05, 1.0)
    bg.inputs[1].default_value = 0.55

# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------
_materials = {}


def make_material(name, color, roughness=0.8, metallic=0.0, emission=None, emission_strength=0.0, alpha=1.0):
    if name in _materials:
        return _materials[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = color
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        if "Alpha" in bsdf.inputs:
            bsdf.inputs["Alpha"].default_value = alpha
    if emission is not None:
        # Use an Emission shader for consistent bright flames across Blender versions.
        for n in list(nodes):
            nodes.remove(n)
        out = nodes.new("ShaderNodeOutputMaterial")
        em = nodes.new("ShaderNodeEmission")
        em.inputs["Color"].default_value = emission
        em.inputs["Strength"].default_value = emission_strength
        links.new(em.outputs[0], out.inputs["Surface"])
    elif alpha < 1.0:
        if hasattr(mat, "surface_render_method"):
            try:
                mat.surface_render_method = "DITHERED"
            except Exception:
                pass
        elif hasattr(mat, "blend_method"):
            try:
                mat.blend_method = "BLEND"
            except Exception:
                pass
        try:
            mat.use_transparent_shadow = True
        except Exception:
            pass
    _materials[name] = mat
    return mat


def mat_for(key):
    c = S.MATERIALS[key]
    return make_material(
        key,
        c["color"],
        roughness=c.get("roughness", 0.8),
        metallic=c.get("metallic", 0.0),
        emission=c.get("emission"),
        emission_strength=c.get("emission_strength", 0.0),
        alpha=c.get("alpha", 1.0),
    )


for mk, mv in S.MATERIALS.items():
    mat_for(mk)

# Extra emissive materials for fire.
make_material("flame_outer", (1, 0.25, 0.02, 1), emission=(1.0, 0.13, 0.015, 1.0), emission_strength=5.0)
make_material("flame_mid", (1, 0.45, 0.03, 1), emission=(1.0, 0.36, 0.035, 1.0), emission_strength=7.0)
make_material("flame_inner", (1, 0.85, 0.2, 1), emission=(1.0, 0.82, 0.22, 1.0), emission_strength=9.0)
make_material("ember_mat", (1, 0.55, 0.1, 1), emission=(1.0, 0.45, 0.08, 1.0), emission_strength=12.0)
make_material("smoke_mat", (0.23, 0.25, 0.27, 1.0), roughness=1.0, alpha=0.20)
make_material("visor", (0.015, 0.015, 0.02, 1.0), roughness=0.25)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def set_obj_mat(obj, mat):
    if obj.data and hasattr(obj.data, "materials"):
        obj.data.materials.clear()
        obj.data.materials.append(mat)


def add_box(name, center, size, material, gt_group=None, rot_z=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.scale = (size[0], size[1], size[2])
    if rot_z:
        obj.rotation_euler = (0, 0, math.radians(rot_z))
    set_obj_mat(obj, material)
    if gt_group:
        obj["gt_group"] = gt_group
    return obj


def add_ellipsoid(name, center, radii, material, gt_group=None, yaw_deg=0.0, segments=24, rings=14):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=1.0, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.scale = radii
    if yaw_deg:
        obj.rotation_euler = (0, 0, math.radians(yaw_deg))
    set_obj_mat(obj, material)
    if gt_group:
        obj["gt_group"] = gt_group
    return obj


def add_capsule(name, p1, p2, r, material, gt_group=None):
    a = Vector(p1); b = Vector(p2)
    v = b - a
    length = v.length
    mid = (a + b) * 0.5
    bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=r, depth=length, location=mid)
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler = v.to_track_quat("Z", "Y").to_euler()
    set_obj_mat(obj, material)
    if gt_group:
        obj["gt_group"] = gt_group
    # round joints
    for j, p in enumerate((a, b)):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=9, radius=r, location=p)
        js = bpy.context.object
        js.name = f"{name}_joint{j}"
        set_obj_mat(js, material)
        if gt_group:
            js["gt_group"] = gt_group
    return obj


def add_cylinder(name, center, radius, depth, material, gt_group=None, scale_xy=(1, 1)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=radius, depth=depth, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.scale = (scale_xy[0], scale_xy[1], 1.0)
    set_obj_mat(obj, material)
    if gt_group:
        obj["gt_group"] = gt_group
    return obj


def add_cone(name, base_center, radius, height, material, gt_group=None, tilt=(0, 0, 0), vertices=18):
    cx, cy, base_z = base_center
    bpy.ops.mesh.primitive_cone_add(vertices=vertices, radius1=radius, radius2=0.0, depth=height,
                                    location=(cx, cy, base_z + height / 2.0))
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler = tuple(math.radians(a) for a in tilt)
    set_obj_mat(obj, material)
    if gt_group:
        obj["gt_group"] = gt_group
    return obj


# ---------------------------------------------------------------------------
# Room / static geometry
# ---------------------------------------------------------------------------
room = S.ROOM
floor_mat = mat_for("floor")
wall_mat = mat_for("wall")
wall_lower = mat_for("wall_lower")

# Floor: plane, 18m x 16m. Center y around 0.5.
bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0, 0.4, 0.0))
floor = bpy.context.object
floor.name = "floor"
floor.scale = (13.5, 13.2, 1.0)
set_obj_mat(floor, floor_mat)

# Back wall and side walls.
add_box("back_wall", (0.0, room["back_y"], room["height"] / 2.0), (room["half_width"] * 2.0, 0.18, room["height"]), wall_mat)
add_box("back_wall_skirt", (0.0, room["back_y"] - 0.105, 0.48), (room["half_width"] * 2.0, 0.04, 0.96), wall_lower)
add_box("left_wall", (-room["half_width"], 0.3, room["height"] / 2.0), (0.18, 12.0, room["height"]), wall_mat)
add_box("right_wall", (room["half_width"], 0.3, room["height"] / 2.0), (0.18, 12.0, room["height"]), wall_mat)
add_box("left_wall_skirt", (-room["half_width"] + 0.105, 0.3, 0.48), (0.04, 12.0, 0.96), wall_lower)
add_box("right_wall_skirt", (room["half_width"] - 0.105, 0.3, 0.48), (0.04, 12.0, 0.96), wall_lower)

# Crates / table from spec.
for b in S.BOXES:
    is_table = b["kind"] == "table"
    mat = mat_for("table" if is_table else "crate")
    if b["id"] == "crate_back_right_2":
        mat = mat_for("crate_gray")
    add_box(b["id"], b["center"], b["size"], mat, gt_group=None)
    # A darker front face panel / straps to add texture and boxes.
    if not is_table:
        cx, cy, cz = b["center"]
        sx, sy, sz = b["size"]
        add_box(b["id"] + "_stripe", (cx, cy - sy / 2.0 - 0.007, cz), (sx * 0.92, 0.012, 0.09), mat_for("reflect"), gt_group=None)

# Yellow hazard floor lines around work area / fire tray.
for idx, (cx, cy, sx, sy) in enumerate([
    (-0.15, 1.95, 3.2, 0.045), (-0.15, 4.35, 3.2, 0.045),
    (-1.75, 3.15, 0.045, 2.44), (1.45, 3.15, 0.045, 2.44),
]):
    add_box(f"floor_mark_{idx}", (cx, cy, 0.006), (sx, sy, 0.010), mat_for("floor_line"), gt_group=None)

# Fire tray.
ft = S.FIRE_TRAY
add_cylinder("fire_tray", (ft["center"][0], ft["center"][1], ft["center"][2]), ft["radius"], ft["height"], mat_for("tray"), gt_group="fire_1")

# Safety cone decoy (orange). Cone + base + white band.
cone = S.SAFETY_CONE
cx, cy, base_z = cone["base"]
add_cone("safety_cone", (cx, cy, base_z + 0.035), cone["radius"], cone["height"] - 0.03, mat_for("cone"), gt_group="cone_decoy")
add_box("safety_cone_base", (cx, cy, base_z + 0.025), (0.60, 0.60, 0.05), mat_for("cone"), gt_group="cone_decoy")
add_cylinder("safety_cone_band", (cx, cy, base_z + cone["height"] * 0.48), cone["radius"] * 0.64, 0.075, mat_for("cone_band"), gt_group="cone_decoy")

# ---------------------------------------------------------------------------
# Persons
# ---------------------------------------------------------------------------
def local_rot(p, yaw_deg):
    y = math.radians(yaw_deg)
    c, s = math.cos(y), math.sin(y)
    x, yy, z = p
    return (c * x - s * yy, s * x + c * yy, z)


def person_world(p, person):
    q = local_rot(p, person["yaw_deg"])
    root = person["root"]
    return (root[0] + q[0], root[1] + q[1], root[2] + q[2])


for person in S.PERSONS:
    gid = person["id"]
    yaw = person["yaw_deg"]
    root = person["root"]
    # per-person material overrides
    def pmat(m):
        if m == "vest":
            return mat_for(person["vest"])
        if m == "helmet":
            return mat_for(person["helmet"])
        return mat_for(m)

    for i, (nm, lc, radii, m) in enumerate(S.PERSON_ELLIPSOIDS):
        wc = person_world(lc, person)
        add_ellipsoid(f"{gid}_{nm}", wc, radii, pmat(m), gt_group=gid, yaw_deg=yaw, segments=20, rings=12)
    for i, (p1, p2, r, m) in enumerate(S.PERSON_CAPSULES):
        w1 = person_world(p1, person); w2 = person_world(p2, person)
        add_capsule(f"{gid}_cap_{i}", w1, w2, r, pmat(m), gt_group=gid)
    # Reflective strips on the front of the torso (local front is -Y).
    for j, z in enumerate((1.30, 1.10)):
        lc = (0.0, -0.166, z)
        wc = person_world(lc, person)
        add_box(f"{gid}_strip_{j}", wc, (0.36, 0.016, 0.045), mat_for("reflect"), gt_group=gid, rot_z=yaw)
    # Dark visor across the eyes on the front of the head.
    wc = person_world((0.0, -0.122, 1.66), person)
    add_box(f"{gid}_visor", wc, (0.19, 0.035, 0.045), make_material("visor", (0.015, 0.015, 0.02, 1.0), roughness=0.25), gt_group=gid, rot_z=yaw)

# ---------------------------------------------------------------------------
# Fire flames + embers
# ---------------------------------------------------------------------------
fire_group = "fire_1"
flame_objects = []
# (dx, dy, height, radius, material, tilt_x, tilt_y, phase)
flame_defs = [
    (-0.24, 0.00, 0.55, 0.17, "flame_outer", 0, 7, 0.2),
    (0.22, 0.02, 0.62, 0.16, "flame_outer", 0, -8, 1.1),
    (-0.05, 0.04, 0.94, 0.19, "flame_outer", 3, 0, 2.3),
    (0.08, -0.07, 0.78, 0.18, "flame_mid", -3, 4, 0.7),
    (-0.14, 0.03, 0.68, 0.14, "flame_mid", -2, -5, 1.8),
    (0.13, 0.06, 0.50, 0.12, "flame_mid", 0, 0, 2.9),
    (-0.02, 0.00, 0.72, 0.11, "flame_inner", 0, 2, 3.4),
    (0.09, -0.03, 0.48, 0.085, "flame_inner", 0, -2, 1.3),
    (-0.09, -0.02, 0.42, 0.08, "flame_inner", 0, 1, 2.0),
]
for i, (dx, dy, h, r, mk, tx, ty, phase) in enumerate(flame_defs):
    bx = S.FIRE_BASE["map_xyz"][0] + dx
    by = S.FIRE_BASE["map_xyz"][1] + dy
    ob = add_cone(f"flame_{i}", (bx, by, 0.085), r, h, make_material(mk, (1, 0.4, 0.05, 1), emission=(1, 0.4, 0.05, 1), emission_strength=6.0),
                  gt_group=fire_group, tilt=(tx, ty, 0), vertices=18)
    ob["base_x"] = bx; ob["base_y"] = by; ob["base_h"] = h; ob["base_r"] = r; ob["phase"] = phase; ob["base_z"] = 0.085
    flame_objects.append(ob)

# Small glowing embers (tagged with fire group to include in its bbox).
ember_objects = []
for i in range(10):
    r = random.Random(41 + i)
    base_l = (S.FIRE_BASE["map_xyz"][0] + r.uniform(-0.36, 0.36), S.FIRE_BASE["map_xyz"][1] + r.uniform(-0.25, 0.25), 0.35 + r.uniform(0.0, 0.55))
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=r.uniform(0.012, 0.024), location=base_l)
    ob = bpy.context.object
    ob.name = f"ember_{i}"
    set_obj_mat(ob, make_material("ember_mat", (1, 0.55, 0.1, 1), emission=(1, 0.45, 0.08, 1), emission_strength=12.0))
    # Electrically glowing embers/sparks are part of the fire's appearance, but
    # excluding these tiny flying points from the fire object's GT 2D box gives
    # a meaningful "flame body" box instead of one stretched by scattered sparks.
    ob["gt_group"] = "fire_sparks"
    ob["base_x"] = base_l[0]; ob["base_y"] = base_l[1]; ob["base_z"] = base_l[2]; ob["phase"] = r.uniform(0, 6.28)
    ember_objects.append(ob)

# Fire point light.
bpy.ops.object.light_add(type="POINT", location=(S.FIRE_BASE["map_xyz"][0], S.FIRE_BASE["map_xyz"][1] - 0.15, 1.0))
fire_light = bpy.context.object
fire_light.name = "fire_light"
fire_light.data.color = (1.0, 0.37, 0.10)
fire_light.data.energy = 130.0
fire_light.data.shadow_soft_size = 0.55

# ---------------------------------------------------------------------------
# Smoke puffs
# ---------------------------------------------------------------------------
smoke_objects = []
rng = random.Random(20261223)
for i in range(11):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=20, ring_count=12, radius=1.0, location=(0, 0, 0))
    ob = bpy.context.object
    ob.name = f"smoke_{i}"
    set_obj_mat(ob, make_material("smoke_mat", (0.23, 0.25, 0.27, 1.0), roughness=1.0, alpha=0.20))
    ob["gt_group"] = "smoke_1"
    ob["phase"] = i / 11.0 + rng.uniform(-0.03, 0.03)
    ob["seed"] = rng.uniform(0, 6.28)
    ob["drift_x"] = rng.uniform(0.20, 0.58)
    ob["drift_y"] = rng.uniform(-0.18, 0.30)
    smoke_objects.append(ob)

# ---------------------------------------------------------------------------
# Lights
# ---------------------------------------------------------------------------
def area_light(name, loc, target, energy, size, color=(1,1,1)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.data.energy = energy
    ob.data.size = size
    ob.data.color = color
    d = Vector(target) - Vector(loc)
    ob.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return ob

area_light("key_light", (0.8, -2.5, 4.6), (0, 1.6, 0.9), 1200, 5.5, (1.0, 0.89, 0.78))
area_light("fill_light_left", (-3.4, -1.8, 3.4), (-1.0, 2.0, 1.0), 360, 3.0, (0.68, 0.82, 1.0))
area_light("rim_light_back", (2.8, 4.2, 3.2), (0, 2.2, 1.2), 260, 2.5, (0.85, 0.93, 1.0))

# ---------------------------------------------------------------------------
# Camera
# ---------------------------------------------------------------------------
cam_data = bpy.data.cameras.new("Camera")
cam = bpy.data.objects.new("Camera", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
cam_data.type = "PERSP"
cam_data.lens = S.CAMERA["lens_mm"]
cam_data.sensor_width = S.CAMERA["sensor_width"]
cam_data.sensor_fit = "HORIZONTAL"
cam_data.clip_start = 0.05
cam_data.clip_end = 100.0
cam.location = Vector(S.CAMERA["loc"])
direction = Vector(S.CAMERA["target"]) - Vector(S.CAMERA["loc"])
cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def project_camera_matrix():
    """Return camera pose and a sanity projection test using Blender's convention."""
    bpy.context.view_layer.update()
    loc = cam.matrix_world.translation.copy()
    rot = cam.matrix_world.to_3x3()
    R = [[float(rot[r][c]) for c in range(3)] for r in range(3)]
    return {"location": [float(loc.x), float(loc.y), float(loc.z)],
            "R_world_from_camera": R,
            "fx": S.CAMERA["fx"], "fy": S.CAMERA["fy"], "cx": S.CAMERA["cx"], "cy": S.CAMERA["cy"],
            "width": S.WIDTH, "height": S.HEIGHT, "lens_mm": cam_data.lens,
            "sensor_width": cam_data.sensor_width}


camera_info = project_camera_matrix()
# Verify our numpy projection convention against Blender's world_to_camera_view.
from bpy_extras.object_utils import world_to_camera_view
wv_test = Vector((-0.15, 3.15, 0.0))
cv = world_to_camera_view(scene, cam, wv_test)
u_b = float(cv.x) * S.WIDTH; v_b = (1.0 - float(cv.y)) * S.HEIGHT
loc = Vector(camera_info["location"]); R = camera_info["R_world_from_camera"]
d = wv_test - loc
xl = sum(R[r][0] * d[r] for r in range(3))
yl = sum(R[r][1] * d[r] for r in range(3))
zl = sum(R[r][2] * d[r] for r in range(3))
depth = -zl
u_m = S.CAMERA["cx"] + S.CAMERA["fx"] * xl / depth
v_m = S.CAMERA["cy"] - S.CAMERA["fy"] * yl / depth
print("CAMERA_PROJECTION_CHECK blender=(%.2f,%.2f) numpy=(%.2f,%.2f) diff=(%.4f,%.4f)" % (u_b, v_b, u_m, v_m, u_b - u_m, v_b - v_m), flush=True)

# ---------------------------------------------------------------------------
# Per-frame animation + render
# ---------------------------------------------------------------------------
all_objects = list(scene.objects)
tagged_groups = {}
for ob in all_objects:
    gid = ob.get("gt_group")
    if gid:
        tagged_groups.setdefault(gid, []).append(ob)

# Ground-truth label mapping (internal group -> semantic label).
GROUP_LABELS = {"fire_1": "fire", "smoke_1": "smoke", "cone_decoy": "safety_cone",
                "person_1": "person", "person_2": "person"}
# Target map point for each group (root XY and body-center Z; ground Z=0 for fire).
TARGET_MAP = {
    "person_1": [-2.45, 1.35, 0.0],
    "person_2": [2.20, 2.55, 0.0],
    "fire_1": [-0.15, 3.15, 0.0],
    "smoke_1": None,
    "cone_decoy": [2.95, 1.05, 0.0],
}


def project_bounds(points):
    us = []; vs = []
    for p in points:
        co = world_to_camera_view(scene, cam, p)
        if co.z <= 0:
            continue
        u = float(co.x) * S.WIDTH
        v = (1.0 - float(co.y)) * S.HEIGHT
        if -50 <= u <= S.WIDTH + 50 and -50 <= v <= S.HEIGHT + 50:
            us.append(u); vs.append(v)
    if not us:
        return None
    x1 = max(0.0, min(us)); y1 = max(0.0, min(vs))
    x2 = min(float(S.WIDTH), max(us)); y2 = min(float(S.HEIGHT), max(vs))
    if x2 - x1 < 2 or y2 - y1 < 2:
        return None
    return [round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)]


def update_frame(i):
    t = i / S.FPS
    # Flames flicker: vary height/width slightly, keep near base.
    for k, ob in enumerate(flame_objects):
        ph = ob["phase"]
        hf = 0.93 + 0.065 * math.sin(1.9 * i + ph) + 0.025 * math.sin(4.3 * i + 2 * ph)
        wf = 0.96 + 0.08 * math.sin(2.7 * i + 1.3 * ph)
        ob.scale = (wf, wf, hf)
        h = ob["base_h"] * hf
        ob.location = (ob["base_x"] + 0.012 * math.sin(2.1 * i + ph), ob["base_y"] + 0.010 * math.cos(1.7 * i + ph), ob["base_z"] + h / 2.0 + 0.015 * math.sin(1.3 * i + ph))
        ob.rotation_euler = (math.radians(2.0 * math.sin(1.5 * i + ph)), math.radians(4.0 * math.cos(1.2 * i + ph)), math.radians(8.0 * math.sin(0.9 * i + 0.5 * ph)))
    for ob in ember_objects:
        ph = ob["phase"]
        ob.location = (ob["base_x"] + 0.05 * math.sin(2.0 * i + ph), ob["base_y"] + 0.04 * math.cos(1.4 * i + ph), 0.25 + ((ob["base_z"] * 2.0 + 0.18 * i) % 1.25))
    fire_light.data.energy = 115.0 + 25.0 * math.sin(2.2 * i) + 8.0 * math.sin(5.0 * i)
    # Smoke puffs rise and drift, cycling.
    for ob in smoke_objects:
        prog = (ob["phase"] + 0.105 * i) % 1.0
        z = 0.95 + prog * (S.SMOKE_TOP_Z - 0.95)
        rad = 0.20 + 0.44 * prog
        x = S.FIRE_BASE["map_xyz"][0] + 0.10 + ob["drift_x"] * prog + 0.08 * math.sin(1.2 * i + ob["seed"])
        y = S.FIRE_BASE["map_xyz"][1] + ob["drift_y"] * prog + 0.06 * math.cos(0.9 * i + ob["seed"])
        ob.location = (x, y, z)
        ob.scale = (rad * 1.15, rad * 0.95, rad * 1.10)
    bpy.context.view_layer.update()


gt_frames = []
for i in range(frame_count):
    update_frame(i)
    scene.frame_set(i)
    bpy.context.view_layer.update()
    per_group = {}
    for gid, obs in tagged_groups.items():
        pts = []
        for ob in obs:
            mw = ob.matrix_world
            if ob.type == "MESH":
                for v in ob.data.vertices:
                    pts.append(mw @ v.co)
        box = project_bounds(pts)
        if box is not None:
            per_group[gid] = {"label": GROUP_LABELS.get(gid, gid), "box_xyxy": box, "target_map_xyz_ground": TARGET_MAP.get(gid)}
    gt_frames.append({"frame": i, "time_s": round(i / S.FPS, 3), "objects": per_group})
    if not opts.skip_render:
        scene.render.filepath = os.path.join(frames_dir, f"frame_{i:03d}.png")
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        print(f"RENDERED frame_{i:03d}.png in {time.time()-t0:.2f}s", flush=True)
    else:
        print(f"SKIP_RENDER frame_{i:03d} gt={list(per_group.keys())}", flush=True)

# Camera can be slightly animated in future; for now it is fixed. Export per-frame copies.
camera_out = {"intrinsics": {"fx": S.CAMERA["fx"], "fy": S.CAMERA["fy"], "cx": S.CAMERA["cx"], "cy": S.CAMERA["cy"], "width": S.WIDTH, "height": S.HEIGHT},
              "pose": {k: v for k, v in camera_info.items() if k not in ("fx", "fy", "cx", "cy", "width", "height")},
              "all_frames_same_pose": True,
              "convention": "Blender camera local +X right, +Y up, -Z forward; R_world_from_camera columns are camera axes in world."}
with open(os.path.join(gt_dir, "camera.json"), "w", encoding="utf-8") as f:
    json.dump(camera_out, f, ensure_ascii=False, indent=2)
with open(os.path.join(gt_dir, "gt.json"), "w", encoding="utf-8") as f:
    json.dump({"fps": S.FPS, "frame_count": frame_count, "width": S.WIDTH, "height": S.HEIGHT,
               "targets": S.TARGETS, "frames": gt_frames,
               "fire_base": S.FIRE_BASE["map_xyz"],
               "notes": "boxes are 2D pixel xyxy projected from synthetic mesh vertices; target_map_xyz_ground is the known world position (fire base or person footprint; z=0 on floor). Smoke has no fixed 3D target."}, f, ensure_ascii=False, indent=2)
print("SCENE_GEN_DONE", flush=True)
