"""Backdrop: layered paper-cut ridges fading into mist toward a low sun, over a still lake."""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from kit import mix  # noqa: E402

CAM_Y = -9.0
SUN = Vector((0.26, 0.95, 0.16)).normalized()     # where the sun stands, seen from the camera


def paper(name, color, emit=0.0, rough=0.95):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Specular IOR Level"].default_value = 0.1
    if emit:
        shader.inputs["Emission Color"].default_value = (*color, 1)
        shader.inputs["Emission Strength"].default_value = emit
    return mat


def link(name, mesh, mat):
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def ridge_height(x, i, y, ang, tilt):
    """A rolling skyline. `ang` is its height at the middle as an angle seen from the camera;
    nearer ridges rise toward the sides and leave a gap in the middle."""
    dist = y - CAM_Y
    u = x / dist * 12
    h = 0.55 * np.sin(0.9 * u + i * 1.9) + 0.3 * np.sin(1.9 * u + i * 3.1 + 1.0) \
        + 0.12 * np.sin(4.0 * u + i * 0.7)
    side = (np.abs(x) / (0.53 * dist)) ** 1.8
    return dist * ang * (1.0 + 0.3 * h + tilt * side)


def ridge(i, y, ang, tilt, color, thick):
    """A paper-cut ridge: a wall standing in the lake, rounded on top."""
    xs = np.linspace(-62, 62, 900)
    top = ridge_height(xs, i, y, ang, tilt)
    n = len(xs)
    verts = []
    for x, t in zip(xs, top):
        verts += [(x, y, t), (x, y, -2.0), (x, y + thick, t), (x, y + thick, -2.0)]
    faces = []
    for j in range(n - 1):
        a, b = j * 4, (j + 1) * 4
        faces.append((a + 1, b + 1, b, a))          # front
        faces.append((a, b, b + 2, a + 2))          # top
    mesh = bpy.data.meshes.new(f"ridge{i}")
    mesh.from_pydata(verts, [], faces)
    for p in mesh.polygons:
        p.use_smooth = True
    obj = link(f"ridge{i}", mesh, paper(f"ridge{i}", color, emit=0.6))
    return obj, xs, top


def tree(name, x, y, z, h, color, rng):
    """A simple tree: a thin trunk and a round crown made of a few overlapping balls."""
    mat = paper(name, color, emit=0.4)
    parts = [("trunk", (x, y, z + h * 0.2), (h * 0.03, h * 0.03, h * 0.28), "CYL")]
    for k, (dx, dz, s) in enumerate([(0, 0.72, 0.27), (-0.2, 0.58, 0.19), (0.21, 0.6, 0.2), (0.05, 0.93, 0.17)]):
        s *= rng.uniform(0.85, 1.12)
        parts.append((f"ball{k}", (x + h * dx, y, z + h * dz), (h * s, h * s, h * s * 0.94), "BALL"))
    for pname, loc, scale, kind in parts:
        if kind == "BALL":
            bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=14, location=loc)
        else:
            bpy.ops.mesh.primitive_cylinder_add(vertices=12, location=loc)
        o = bpy.context.active_object
        o.name = f"{name}-{pname}"
        o.scale = scale
        bpy.ops.object.shade_smooth()
        o.data.materials.append(mat)


def make_sky(scene, horizon, top, glow, dark):
    """A gradient world: haze at the horizon, theme color above, a glow around the sun."""
    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    nt = world.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Incoming"], sep.inputs[0])
    # height of the view direction, 0 at the horizon
    up = nt.nodes.new("ShaderNodeMath")
    up.operation = "MULTIPLY"
    up.inputs[1].default_value = -1.0
    nt.links.new(sep.outputs["Z"], up.inputs[0])
    rise = nt.nodes.new("ShaderNodeMapRange")
    rise.inputs["From Min"].default_value = 0.0
    rise.inputs["From Max"].default_value = 0.45
    rise.interpolation_type = "SMOOTHSTEP"
    nt.links.new(up.outputs[0], rise.inputs["Value"])
    grad = nt.nodes.new("ShaderNodeMix")
    grad.data_type = "RGBA"
    grad.inputs["A"].default_value = (*horizon, 1)
    grad.inputs["B"].default_value = (*top, 1)
    nt.links.new(rise.outputs[0], grad.inputs["Factor"])
    # glow around the sun, toward +y
    dot = nt.nodes.new("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.inputs[1].default_value = tuple(-v for v in SUN)
    nt.links.new(geo.outputs["Incoming"], dot.inputs[0])
    gl = nt.nodes.new("ShaderNodeMapRange")
    gl.inputs["From Min"].default_value = 0.72
    gl.inputs["From Max"].default_value = 1.0
    nt.links.new(dot.outputs["Value"], gl.inputs["Value"])
    fade = nt.nodes.new("ShaderNodeMath")       # strong near the sun, then a long soft tail
    fade.operation = "POWER"
    fade.inputs[1].default_value = 14.0
    nt.links.new(gl.outputs[0], fade.inputs[0])
    glow_mix = nt.nodes.new("ShaderNodeMix")
    glow_mix.data_type = "RGBA"
    nt.links.new(fade.outputs[0], glow_mix.inputs["Factor"])
    nt.links.new(grad.outputs["Result"], glow_mix.inputs["A"])
    glow_mix.inputs["B"].default_value = (*glow, 1)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.0
    nt.links.new(glow_mix.outputs["Result"], bg.inputs["Color"])
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs[0], out.inputs[0])
    scene.world = world


def build(colors, dark):
    """Builds the scene, with its own camera and lights. Nothing is returned: a backdrop doesn't turn."""
    g, r, deep, spark, link_c = (colors[k] for k in ("ground", "raised", "deep", "spark", "link"))
    scene = bpy.context.scene
    rng = np.random.default_rng(7)

    if dark:
        haze = mix(mix(deep, (1, 1, 1), 0.05), spark, 0.06)       # mist near the sun
        top = mix(g, deep, 0.15)
        glow = mix(haze, spark, 0.6)
        near = mix(g, deep, 0.12)
        tree_c = mix(near, deep, 0.4)
    else:
        haze = mix(mix(g, r, 0.6), spark, 0.22)
        top = mix(g, r, 0.35)
        glow = mix(haze, spark, 0.6)
        near = mix(mix(g, deep, 0.62), link_c, 0.15)
        tree_c = mix(near, deep, 0.3)
    make_sky(scene, haze, top, glow, dark)

    # ridges from the far one to the near one: distance, size, edge lift, mist
    specs = [
        (46, 0.150, 0.10, 0.90),
        (34, 0.125, 0.20, 0.78),
        (24, 0.105, 0.40, 0.62),
        (16, 0.085, 0.70, 0.44),
        (9.5, 0.062, 1.20, 0.24),
        (4.5, 0.032, 2.60, 0.0),
    ]
    tops = []
    for i, (y, ang, tilt, mist) in enumerate(specs):
        color = mix(near, haze, mist)
        obj, xs, top_z = ridge(i, y, ang, tilt, color, 1.2)
        tops.append((y, xs, top_z, color))

    # a few trees on the two nearest ridges, toward the sides
    for (y, xs, top_z, color), count in ((tops[5], 4), (tops[4], 5)):
        half = 0.53 * (y - CAM_Y)
        for k in range(count):
            side = 1 if k % 2 else -1
            x = side * rng.uniform(0.28, 0.92) * half
            z = np.interp(x, xs, top_z)
            h = rng.uniform(0.75, 1.2) * (y - CAM_Y) / 13.5 * 0.78
            tree(f"tree{y}-{k}", x, y + 0.4, z - 0.1, h, mix(tree_c, color, 0.2), rng)

    # the lake: a still glossy plane with a soft reflection
    mesh = bpy.data.meshes.new("lake")
    mesh.from_pydata([(-80, -20, 0), (80, -20, 0), (80, 80, 0), (-80, 80, 0)], [], [(0, 1, 2, 3)])
    lake_c = mix(near, haze, 0.35)
    mat = paper("lake", lake_c, rough=0.06)
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Specular IOR Level"].default_value = 0.9
    shader.inputs["Metallic"].default_value = 0.0
    shader.inputs["IOR"].default_value = 1.9
    link("lake", mesh, mat)

    # the low sun, behind the far ridges
    sun = bpy.data.lights.new("sun", "SUN")
    sun.energy = 5.0 if dark else 3.0
    sun.angle = math.radians(3)
    sun.color = mix((1, 1, 1), spark, 0.55)
    so = bpy.data.objects.new("sun", sun)
    so.rotation_euler = (-SUN).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(so)
    # the sun itself, a glowing disc in the haze
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=3.6, location=Vector((0, CAM_Y, 1.1)) + SUN * 92)
    disc = bpy.context.active_object
    disc.visible_shadow = False
    disc.data.materials.append(paper("sun", mix((1, 1, 1), spark, 0.35), emit=1.0))
    sm = next(n for n in disc.data.materials[0].node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    sm.inputs["Base Color"].default_value = (0, 0, 0, 1)
    sm.inputs["Emission Strength"].default_value = 3.0 if dark else 2.2

    # a faint fill from the front left so the near ridges keep some form
    fill = bpy.data.lights.new("fill", "SUN")
    fill.energy = 0.8 if dark else 0.6
    fill.angle = math.radians(25)
    fo = bpy.data.objects.new("fill", fill)
    fo.rotation_euler = Vector((0.5, 0.8, -0.5)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(fo)

    cam = bpy.data.cameras.new("camera")
    cam.lens = 34
    cam.shift_y = 0.1
    co = bpy.data.objects.new("camera", cam)
    co.location = (0, CAM_Y, 1.1)
    co.rotation_euler = (math.pi / 2, 0, 0)
    scene.collection.objects.link(co)
    scene.camera = co
