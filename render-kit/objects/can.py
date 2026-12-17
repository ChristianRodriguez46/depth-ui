"""A cold drinks can: painted body with one flowing band, bare metal at both ends, water drops."""
import math
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bmesh
import bpy
from kit import lathe, softbox, solid_mesh

FRAMING = dict(fill=0.88, fit="height", elevation=28, lens=90, aim_z=0.95, front_turn=-30)
BODY = 0.55       # radius of the straight part


def brushed_metal(name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    shader = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Metallic"].default_value = 1.0
    shader.inputs["Roughness"].default_value = 0.3
    coord = nt.nodes.new("ShaderNodeTexCoord")
    length = nt.nodes.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    nt.links.new(coord.outputs["Object"], length.inputs[0])
    ramp = nt.nodes.new("ShaderNodeValToRGB")   # darker recessed middle, bright rim
    ramp.color_ramp.interpolation = "CONSTANT"
    ramp.color_ramp.elements[0].color = (0.42, 0.42, 0.45, 1)
    ramp.color_ramp.elements[1].position = 0.36
    ramp.color_ramp.elements[1].color = (0.95, 0.95, 0.97, 1)
    nt.links.new(length.outputs["Value"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], shader.inputs["Base Color"])
    shader.inputs["Anisotropic"].default_value = 0.55
    tangent = nt.nodes.new("ShaderNodeTangent")
    tangent.direction_type = "RADIAL"
    tangent.axis = "Z"
    nt.links.new(tangent.outputs["Tangent"], shader.inputs["Tangent"])
    return mat


def painted_band(name, body, band):
    """Painted metal. One wavy band wraps around once, so it shifts as the can turns."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    shader = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Metallic"].default_value = 0.6
    shader.inputs["Roughness"].default_value = 0.3
    shader.inputs["Anisotropic"].default_value = 0.6
    tangent = nt.nodes.new("ShaderNodeTangent")
    tangent.direction_type = "RADIAL"
    tangent.axis = "Z"
    nt.links.new(tangent.outputs["Tangent"], shader.inputs["Tangent"])
    shader.inputs["Coat Weight"].default_value = 0.12
    shader.inputs["Coat Roughness"].default_value = 0.3

    def node(kind, **kw):
        n = nt.nodes.new(kind)
        for k, v in kw.items():
            setattr(n, k, v)
        return n

    coord = node("ShaderNodeTexCoord")
    sep = node("ShaderNodeSeparateXYZ")
    nt.links.new(coord.outputs["Object"], sep.inputs[0])
    angle = node("ShaderNodeMath", operation="ARCTAN2")
    nt.links.new(sep.outputs["Y"], angle.inputs[0])
    nt.links.new(sep.outputs["X"], angle.inputs[1])
    wave = node("ShaderNodeMath", operation="SINE")
    nt.links.new(angle.outputs[0], wave.inputs[0])
    lift = node("ShaderNodeMath", operation="MULTIPLY")
    lift.inputs[1].default_value = 0.26
    nt.links.new(wave.outputs[0], lift.inputs[0])
    centre = node("ShaderNodeMath", operation="ADD")
    centre.inputs[1].default_value = 0.78
    nt.links.new(lift.outputs[0], centre.inputs[0])
    away = node("ShaderNodeMath", operation="SUBTRACT")
    nt.links.new(sep.outputs["Z"], away.inputs[0])
    nt.links.new(centre.outputs[0], away.inputs[1])
    dist = node("ShaderNodeMath", operation="ABSOLUTE")
    nt.links.new(away.outputs[0], dist.inputs[0])
    # The band swells and narrows on its way around, like a wave
    twice = node("ShaderNodeMath", operation="MULTIPLY_ADD")
    twice.inputs[1].default_value = 2.0
    twice.inputs[2].default_value = 0.9
    nt.links.new(angle.outputs[0], twice.inputs[0])
    swell = node("ShaderNodeMath", operation="SINE")
    nt.links.new(twice.outputs[0], swell.inputs[0])
    width = node("ShaderNodeMath", operation="MULTIPLY_ADD")
    width.inputs[1].default_value = 0.11
    width.inputs[2].default_value = 0.20
    nt.links.new(swell.outputs[0], width.inputs[0])
    past = node("ShaderNodeMath", operation="SUBTRACT")
    nt.links.new(dist.outputs[0], past.inputs[0])
    nt.links.new(width.outputs[0], past.inputs[1])
    edge = node("ShaderNodeMapRange")
    edge.inputs["From Min"].default_value = 0.0
    edge.inputs["From Max"].default_value = 0.005
    edge.inputs["To Min"].default_value = 1.0
    edge.inputs["To Max"].default_value = 0.0
    nt.links.new(past.outputs[0], edge.inputs["Value"])
    mixer = node("ShaderNodeMix", data_type="RGBA")
    mixer.inputs["A"].default_value = (*body, 1)
    mixer.inputs["B"].default_value = (*band, 1)
    nt.links.new(edge.outputs["Result"], mixer.inputs["Factor"])
    nt.links.new(mixer.outputs["Result"], shader.inputs["Base Color"])
    return mat


def drops(count=300):
    """Cold water on the body: many small drops, a few large ones, in loose groups."""
    mat = bpy.data.materials.new("water")
    mat.use_nodes = True
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Transmission Weight"].default_value = 1.0
    shader.inputs["IOR"].default_value = 1.33
    shader.inputs["Roughness"].default_value = 0.02
    rng = random.Random(11)
    groups = [(rng.uniform(0, math.tau), rng.uniform(0.2, 1.35)) for _ in range(16)]
    bm = bmesh.new()
    placed = []
    while len(placed) < count:
        if rng.random() < 0.6:
            a, z = rng.choice(groups)
            a, z = a + rng.gauss(0, 0.28), z + rng.gauss(0, 0.13)
        else:
            a, z = rng.uniform(0, math.tau), rng.uniform(0.17, 1.4)
        size = 0.007 + 0.022 * rng.random() ** 3.5
        here = (a * BODY, z)
        if not 0.17 < z < 1.4 or any(math.dist(here, p) < (size + s) * 1.15 for p, s in placed):
            continue
        placed.append((here, size))
        ball = bmesh.ops.create_icosphere(bm, subdivisions=3, radius=size)
        tall = rng.uniform(1.0, 1.3)
        for v in ball["verts"]:
            x, y, up = v.co.x * 0.55, v.co.y, v.co.z * tall        # flattened against the wall
            v.co = (math.cos(a) * (BODY + x) - math.sin(a) * y, math.sin(a) * (BODY + x) + math.cos(a) * y, z + up)
    for face in bm.faces:
        face.smooth = True
    mesh = bpy.data.meshes.new("drops")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("drops", mesh)
    obj.data.materials.append(mat)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def box(x0, x1, y0, y1, z0, z1):
    v = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    f = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return v, f


# ---------------------------------------------------------------------------
# REPLACE FROM HERE for your own object. Copy this file, keep the name build.
# ---------------------------------------------------------------------------
def build(colors, dark):
    """Build the object and return a list of everything you made.

    colors: dict of linear (r, g, b) tuples: ground, raised, deep, ink, spark, link.
    dark:   True for the dark looks.
    Build around the middle (0, 0), sitting on z = 0.
    The kit turns it for you.
    """
    body, band = (colors["spark"], colors["deep"]) if dark else (colors["deep"], colors["spark"])
    paint = painted_band("can-body", body, band)
    metal = brushed_metal("can-top")

    # Body: a straight wall, then a long taper to the neck and a short one to the foot
    can = lathe("can", [
        (0.455, 0.052), (0.52, 0.12), (BODY, 0.20), (BODY, 1.36), (0.535, 1.45), (0.475, 1.57), (0.435, 1.64),
    ], paint, rounds=3, segments=160)
    foot = lathe("can-foot", [(0, 0.06), (0.30, 0.04), (0.375, 0.0), (0.41, 0.0), (0.44, 0.03), (0.457, 0.054)],
                 metal, rounds=3, segments=160)

    # Metal top: a rolled rim and a recessed lid
    lid = lathe("can-lid", [
        (0, 1.70), (0.33, 1.70), (0.355, 1.675), (0.385, 1.685), (0.41, 1.76),
        (0.445, 1.775), (0.462, 1.755), (0.458, 1.715), (0.437, 1.69), (0.435, 1.635),
    ], metal, rounds=3, segments=160)

    # Pull tab: a ring on a short arm, riveted near the middle, with an opening slot beside it
    z = 1.70
    ring = lathe("tab-ring", [(0.06, 0), (0.115, 0), (0.115, 0.024), (0.06, 0.024), (0.06, 0)],
                 metal, rounds=0, segments=48, location=(0.215, 0, z + 0.006))
    ring.scale = (1.0, 0.82, 1.0)
    v, f = box(-0.01, 0.14, -0.05, 0.05, z + 0.006, z + 0.03)
    arm = solid_mesh("tab-arm", v, f, metal, bevel=0.01)
    rivet = lathe("tab-rivet", [(0, 0), (0.05, 0), (0.05, 0.036), (0.0, 0.042)], metal, rounds=1,
                  segments=32, location=(0.01, 0, z))
    dark_mat = bpy.data.materials.new("slot")
    dark_mat.use_nodes = True
    next(n for n in dark_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].default_value = (0.01, 0.01, 0.012, 1)
    slot = lathe("slot", [(0, 0), (0.10, 0), (0.10, 0.004), (0, 0.004)], dark_mat, rounds=0, segments=32,
                 location=(-0.2, 0, z + 0.002))
    slot.scale = (1.35, 0.55, 1.0)
    # a tall soft strip beside the can gives the brushed body its highlight
    softbox("strip", (-2.4, -2.6, 1.0), (0, 0, 0.9), 0.5, 2.6, 9.0)
    return [can, foot, lid, ring, arm, rivet, slot, drops()]
