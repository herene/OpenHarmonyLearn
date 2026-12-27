"""Shared scene/camera specification for the synthetic fire-safety demo.

Coordinate system is a local ENU-like map:
  +X = east (right in camera view), +Y = north (away from camera), +Z = up.
Units are metres. The camera is a fixed monocular RGB camera at CAMERA['loc'].
"""
import math

WIDTH = 640
HEIGHT = 360
FPS = 2.0
FRAME_COUNT = 12
CAMERA = {
    "loc": [0.0, -5.6, 1.8],
    "target": [0.0, 1.2, 1.12],
    "fx": 560.0,
    "fy": 560.0,
    "cx": 320.0,
    "cy": 180.0,
    "sensor_width": 36.0,
    "lens_mm": 31.5,  # fx = lens_mm / sensor_width * WIDTH
}

# Virtual map anchor. This is explicitly SIMULATED, not a measured site.
GEO_ANCHOR = {
    "lat0_deg": 31.230416,
    "lon0_deg": 121.473701,
    "heading_deg": 0.0,  # +Y map axis = true north, +X = east
    "status": "simulated_anchor",
}

ROOM = {
    "half_width": 5.8,
    "front_y": -5.2,
    "back_y": 5.8,
    "height": 3.2,
}

# Axis-aligned boxes: center + full size. kind: wall / crate / table / tray / cone.
BOXES = [
    {"id": "crate_back_right_1", "kind": "crate", "center": [3.45, 4.95, 0.55], "size": [1.35, 1.15, 1.10]},
    {"id": "crate_back_right_2", "kind": "crate", "center": [3.60, 4.95, 1.38], "size": [0.95, 0.85, 0.55]},
    {"id": "crate_back_left", "kind": "crate", "center": [-3.55, 4.92, 0.50], "size": [1.45, 1.15, 1.00]},
    {"id": "work_table_left", "kind": "table", "center": [-3.20, 2.78, 0.46], "size": [1.45, 0.78, 0.92]},
]
# Floor marking strip (non-collidable visual) and tray are created from spec.
FIRE_TRAY = {"center": [-0.15, 3.15, 0.06], "radius": 0.46, "height": 0.08}

# Persons: root is at ground (feet) centre in map coordinates; yaw about Z (deg).
# Local model faces -Y; each shape is in local coordinates.
PERSONS = [
    {"id": "person_1", "root": [-2.45, 1.35, 0.0], "yaw_deg": 10.0,
     "vest": "vest_orange", "helmet": "helmet_yellow"},
    {"id": "person_2", "root": [2.20, 2.55, 0.0], "yaw_deg": -12.0,
     "vest": "vest_green", "helmet": "helmet_white"},
]

PERSON_ELLIPSOIDS = [
    # name, local center, radii, material
    ("torso", (0.0, 0.0, 1.19), (0.25, 0.16, 0.33), "vest"),
    ("hips", (0.0, 0.0, 0.89), (0.21, 0.14, 0.15), "pants"),
    ("head", (0.0, -0.01, 1.625), (0.13, 0.125, 0.14), "skin"),
    ("helmet", (0.0, -0.015, 1.70), (0.15, 0.145, 0.095), "helmet"),
    ("foot_l", (-0.115, -0.06, 0.055), (0.075, 0.145, 0.06), "boots"),
    ("foot_r", (0.115, -0.06, 0.055), (0.075, 0.145, 0.06), "boots"),
    ("hand_l", (-0.30, -0.10, 0.89), (0.065, 0.065, 0.075), "skin"),
    ("hand_r", (0.30, -0.10, 0.89), (0.065, 0.065, 0.075), "skin"),
]
PERSON_CAPSULES = [
    # (p1, p2, radius, material)
    ((-0.115, 0.0, 0.88), (-0.118, 0.0, 0.49), 0.075, "pants"),
    ((-0.118, 0.0, 0.49), (-0.118, 0.0, 0.09), 0.065, "pants"),
    ((0.115, 0.0, 0.88), (0.118, 0.0, 0.49), 0.075, "pants"),
    ((0.118, 0.0, 0.49), (0.118, 0.0, 0.09), 0.065, "pants"),
    ((-0.24, 0.0, 1.41), (-0.31, 0.015, 1.15), 0.06, "vest"),
    ((-0.31, 0.015, 1.15), (-0.30, -0.09, 0.94), 0.052, "vest"),
    ((0.24, 0.0, 1.41), (0.31, 0.015, 1.15), 0.06, "vest"),
    ((0.31, 0.015, 1.15), (0.30, -0.09, 0.94), 0.052, "vest"),
    ((0.0, 0.0, 1.43), (0.0, 0.0, 1.53), 0.068, "skin"),
    # reflective chest strips as thin boxes handled in Blender, not sampled in cloud
]

# Fire + smoke at a fixed base near the centre of the room. Flames are animated
# in size/height, the ground-truth base coordinate is FIRE_BASE.
FIRE_BASE = {"id": "fire_1", "map_xyz": [-0.15, 3.15, 0.0], "label": "fire"}
FIRE_FLAME_HEIGHT = 1.0
FIRE_FLAME_RADIUS = 0.40
SMOKE_TOP_Z = 3.35

# Orange safety cone (decoy, not a target). Its orange colour tests false positives.
SAFETY_CONE = {"id": "cone_decoy", "kind": "cone", "base": [2.95, 1.05, 0.0], "radius": 0.26, "height": 0.68}

# Ground-truth map targets (position convention used for coordinate evaluation).
# - person: ground footprint XY = root XY, plus a body centroid Z for reporting
# - fire: base point on the ground plane
TARGETS = [
    {"id": "person_1", "label": "person", "kind": "person", "root_xy": [-2.45, 1.35], "body_centroid_z": 0.92},
    {"id": "person_2", "label": "person", "kind": "person", "root_xy": [2.20, 2.55], "body_centroid_z": 0.92},
    {"id": "fire_1", "label": "fire", "kind": "fire", "root_xy": [-0.15, 3.15], "body_centroid_z": 0.0},
]

MATERIALS = {
    "floor": {"color": [0.18, 0.20, 0.22, 1.0], "roughness": 0.92},
    "floor_line": {"color": [0.82, 0.65, 0.10, 1.0], "roughness": 0.8},
    "wall": {"color": [0.50, 0.52, 0.55, 1.0], "roughness": 0.9},
    "wall_lower": {"color": [0.18, 0.22, 0.28, 1.0], "roughness": 0.85},
    "crate": {"color": [0.36, 0.28, 0.20, 1.0], "roughness": 0.82},
    "crate_gray": {"color": [0.28, 0.31, 0.35, 1.0], "roughness": 0.75},
    "table": {"color": [0.22, 0.27, 0.30, 1.0], "roughness": 0.6, "metallic": 0.3},
    "tray": {"color": [0.08, 0.08, 0.085, 1.0], "roughness": 0.45, "metallic": 0.8},
    "cone": {"color": [1.0, 0.24, 0.02, 1.0], "roughness": 0.55},
    "cone_band": {"color": [0.95, 0.93, 0.86, 1.0], "roughness": 0.5},
    "skin": {"color": [0.62, 0.44, 0.32, 1.0], "roughness": 0.65},
    "pants": {"color": [0.05, 0.08, 0.14, 1.0], "roughness": 0.88},
    "boots": {"color": [0.025, 0.025, 0.03, 1.0], "roughness": 0.7},
    "vest_orange": {"color": [1.0, 0.42, 0.035, 1.0], "roughness": 0.6},
    "vest_green": {"color": [0.25, 0.72, 0.32, 1.0], "roughness": 0.6},
    "helmet_yellow": {"color": [1.0, 0.82, 0.04, 1.0], "roughness": 0.35},
    "helmet_white": {"color": [0.88, 0.88, 0.82, 1.0], "roughness": 0.35},
    "reflect": {"color": [0.82, 0.84, 0.82, 1.0], "roughness": 0.25},
}


def world_from_local(xyz, root, yaw_deg):
    """Rotate local (x,y,z) by yaw about Z and translate by root."""
    yaw = math.radians(yaw_deg)
    c, s = math.cos(yaw), math.sin(yaw)
    x, y, z = xyz
    return (root[0] + c * x - s * y, root[1] + s * x + c * y, root[2] + z)


def local_to_world(xyz, root=(0.0, 0.0, 0.0), yaw_deg=0.0):
    """Convenience alias used by pure-Python cloud/fusion code."""
    return world_from_local(xyz, list(root), yaw_deg)
