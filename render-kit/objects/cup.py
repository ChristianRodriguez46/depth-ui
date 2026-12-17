"""A cup of coffee on a saucer, with a few beans."""
import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bpy
from kit import glaze, lathe, mix, softbox, tube

FRAMING = dict(fill=0.94, fit="width", elevation=33, lens=90, aim_z=0.25, front_turn=-20)

BASE = 0.064      # the cup stands this high, in the well of the saucer
HEIGHT = 0.60
THICK = 0.05
COFFEE = 0.475    # height of the coffee inside the cup
BEANS = ((-118, 0.70), (-98, 0.80), (-82, 0.66), (-140, 0.82), (168, 0.74), (-58, 0.80))   # angle, distance


def wall(u):
    """Outside radius of the cup from u = 0 (foot) to 1 (lip): a wide, round bowl."""
    return 0.31 + 0.27 * (1 - (1 - u) ** 1.8)


def black_coffee(radius):
    """Plain dark coffee with a thin golden ring of fine bubbles at the wall."""
    mat = bpy.data.materials.new("coffee")
    mat.use_nodes = True
    nt = mat.node_tree
    shader = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Specular IOR Level"].default_value = 0.35
    shader.inputs["Roughness"].default_value = 0.16

    def link(a, b):
        nt.links.new(a, b)

    coord = nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]
    length = nt.nodes.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    link(coord, length.inputs[0])

    # Tiny bubbles give the ring its grain
    cells = nt.nodes.new("ShaderNodeTexVoronoi")
    cells.inputs["Scale"].default_value = 60
    link(coord, cells.inputs["Vector"])
    place = nt.nodes.new("ShaderNodeMath")          # radius, nudged a little by the bubbles
    place.operation = "MULTIPLY_ADD"
    link(cells.outputs["Distance"], place.inputs[0])
    place.inputs[1].default_value = 0.016
    link(length.outputs["Value"], place.inputs[2])
    part = nt.nodes.new("ShaderNodeMath")
    part.operation = "DIVIDE"
    link(place.outputs[0], part.inputs[0])
    part.inputs[1].default_value = radius + 0.008

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    stops = ramp.color_ramp.elements
    stops[0].position, stops[0].color = 0.0, (0.030, 0.010, 0.004, 1)
    stops[1].position, stops[1].color = 1.0, (0.52, 0.27, 0.09, 1)
    stops.new(0.84).color = (0.034, 0.011, 0.004, 1)
    stops.new(0.90).color = (0.19, 0.078, 0.022, 1)
    stops.new(0.94).color = (0.42, 0.20, 0.06, 1)
    link(part.outputs[0], ramp.inputs["Fac"])
    link(ramp.outputs["Color"], shader.inputs["Base Color"])
    return mat


def bean(name, mat, location, turn, size, face_up):
    """A roasted bean: a flattened egg with a curved crease along its flat side."""
    across, around = 48, 32
    verts, faces = [], []
    for i in range(across + 1):
        a = math.pi * i / across
        for j in range(around):
            b = math.tau * j / around
            x, y, z = math.cos(a), math.sin(a) * math.cos(b) * 0.72, math.sin(a) * math.sin(b) * 0.56
            if z > 0:
                z *= 0.55                                        # the flat side
                crease = y - 0.07 * math.sin(x * 2.6)
                z -= 0.24 * math.exp(-(crease / 0.075) ** 2) * (1 - x * x) ** 0.4
            verts.append((x * size, y * size, z * size))
    for i in range(across):
        for j in range(around):
            k = (j + 1) % around
            faces.append((i * around + j, i * around + k, (i + 1) * around + k, (i + 1) * around + j))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.polygons.foreach_set("use_smooth", [True] * len(faces))
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    obj.location = location
    obj.rotation_euler = (0.25 if face_up else math.pi - 0.2, 0.12, turn)
    bpy.context.scene.collection.objects.link(obj)
    return obj


# ---------------------------------------------------------------------------
# REPLACE FROM HERE for your own object. Copy this file, keep the name build.
# ---------------------------------------------------------------------------
def build(colors, dark, surface=black_coffee, with_beans=True):
    """Build the object and return a list of everything you made.

    colors: dict of linear (r, g, b) tuples: ground, raised, deep, ink, spark, link.
    dark:   True for the dark looks.
    Build around the middle (0, 0), sitting on z = 0, about 2 units wide.
    Point the front (or handle, or face) toward +X. The kit turns it for you.
    surface and with_beans are for other drinks in the same cup: see latte.py.
    """
    if dark:
        body, inside, plate = colors["spark"], mix(colors["spark"], colors["raised"], 0.2), colors["deep"]
    else:
        body = colors["deep"]
        inside = mix(colors["raised"], colors["spark"], 0.45)
        plate = tuple(x * 0.8 for x in inside)
    body_mat = glaze("cup", body, 0.3, 0.3)
    in_mat = glaze("cup-inside", inside, 0.28, 0.3)
    plate_mat = glaze("saucer", plate, 0.3, 0.3)

    # Saucer with a rolled edge and a shallow well
    saucer = lathe("saucer", [
        (0, 0.066), (0.30, 0.066), (0.35, 0.070), (0.40, 0.086), (0.45, 0.086), (0.56, 0.083), (0.70, 0.096),
        (0.82, 0.126), (0.90, 0.162), (0.95, 0.190), (0.995, 0.196), (1.035, 0.180), (1.045, 0.148),
        (1.015, 0.118), (0.96, 0.102), (0.86, 0.070), (0.70, 0.040), (0.56, 0.020), (0.50, 0.0), (0.38, 0.0), (0.33, 0.02), (0, 0.02),
    ], plate_mat)

    # Cup: the outside, a rounded lip, the inside
    n = 12
    rise = [i / n for i in range(n + 1)]
    outer = [(0, 0.022), (0.19, 0.022), (0.215, 0.0), (0.285, 0.0), (0.30, 0.03)]
    outer += [(wall(u), 0.05 + (HEIGHT - 0.05) * u) for u in rise]
    inner = [(wall(u) - THICK, 0.05 + (HEIGHT - 0.05) * u) for u in reversed(rise[2:])] + [(0.2, 0.08), (0, 0.08)]
    lip = [(wall(1) - THICK * 0.5, HEIGHT + 0.022)]
    cup_outer = lathe("cup", outer + lip + [inner[0]], body_mat, location=(0, 0, BASE))
    cup_inner = lathe("cup-inside", inner, in_mat, location=(0, 0, BASE))

    r_in = wall((COFFEE - 0.05) / (HEIGHT - 0.05)) - THICK
    coffee = lathe("coffee", [(0, 0), (r_in - 0.05, 0), (r_in - 0.008, 0.008), (r_in + 0.02, 0.02)],
                   surface(r_in), rounds=0, location=(0, 0, BASE + COFFEE))

    # Round handle. Both ends stop inside the wall: no gap outside, nothing pokes through inside.
    path = [(0.548, 0, BASE + 0.475), (0.70, 0, BASE + 0.545), (0.87, 0, BASE + 0.44),
            (0.86, 0, BASE + 0.27), (0.66, 0, BASE + 0.165), (0.33, 0, BASE + 0.16)]
    handle = tube("handle", path, 0.040, body_mat, radii=[1.35, 1.05, 0.95, 0.95, 1.1, 1.5])

    # Beans: on the slope of the saucer, in front and beside the cup
    roast = glaze("bean", (0.052, 0.019, 0.009), 0.5, 0.08)
    rng = random.Random(4)
    beans = []
    for i, (angle, radius) in enumerate(BEANS if with_beans else ()):
        a = math.radians(angle)
        size = rng.uniform(0.072, 0.088)
        lift = 0.10 + max(0, radius - 0.7) * 0.30 + size * 0.42
        beans.append(bean(f"bean-{i}", roast, (math.cos(a) * radius, math.sin(a) * radius, lift),
                          rng.uniform(0, math.tau), size, face_up=i != 3))

    # A soft panel to the side draws a line of light down the glaze
    softbox("panel", (-3.2, -1.2, 1.6), (0, 0, 0.4), 0.8, 2.0, 5.0)
    return [saucer, cup_outer, cup_inner, coffee, handle, *beans]
