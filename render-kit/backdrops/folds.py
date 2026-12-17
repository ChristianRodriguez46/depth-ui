"""Wide sheets of heavy paper that overlap and roll across the picture, lit from the upper left."""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import bpy
from mathutils import Vector
from kit import mix

WIDTH, HEIGHT = 16.0, 10.0     # what the camera sees, in scene units


def paper(name, color):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = 0.8
    return mat


def sheet(name, edge, depth, mat, roll=0.55, lift=0.9):
    """One sheet. `edge(x)` is its upper border; below that it runs out of the picture.

    The border rolls toward the viewer, so it catches the light and drops a shadow on the sheet behind.
    """
    across, down = 260, 70
    verts, faces = [], []
    for i in range(across + 1):
        x = -WIDTH * 0.62 + WIDTH * 1.24 * i / across
        top = edge(x)
        for j in range(down + 1):
            t = (j / down) ** 1.7
            y = top - t * 9.0
            swell = lift * math.exp(-((top - y) / roll) ** 1.2)                 # the rolled border
            wave = 0.22 * math.sin((top - y) * 1.1 + x * 0.35) * (1 - math.exp(-(top - y)))
            verts.append((x, y, depth + swell + wave))
    for i in range(across):
        for j in range(down):
            a, b = i * (down + 1) + j, (i + 1) * (down + 1) + j
            faces.append((a, a + 1, b + 1, b))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.polygons.foreach_set("use_smooth", [True] * len(faces))
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    thick = obj.modifiers.new("thick", "SOLIDIFY")
    thick.thickness = 0.07
    bpy.context.scene.collection.objects.link(obj)
    return obj


def curve(base, rise, sway, shift):
    """A flowing border: climbs toward the right, with one slow wave and a smaller one."""
    def at(x):
        u = x / WIDTH + 0.5
        return base + rise * max(u, 0) ** 2.2 + sway * math.sin(u * 4.4 + shift) + sway * 0.35 * math.sin(u * 9.0 + shift * 2)
    return at


def sun(direction, strength, color, angle):
    data = bpy.data.lights.new("sun", "SUN")
    data.energy = strength
    data.color = color
    data.angle = math.radians(angle)
    obj = bpy.data.objects.new("sun", data)
    obj.rotation_euler = Vector(direction).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(obj)


def build(colors, dark):
    """Seven sheets, back to front. One is in the spark color and one in the deep color."""
    ground, raised, deep, spark = (colors[k] for k in ("ground", "raised", "deep", "spark"))
    if dark:
        tones = [mix(ground, raised, 0.3), mix(ground, raised, 0.9), spark, mix(ground, deep, 0.55), deep,
                 mix(ground, raised, 0.8), mix(ground, raised, 0.35)]
    else:
        shade = mix(ground, spark, 0.16)
        tones = [raised, shade, spark, mix(ground, raised, 0.5), deep, ground, mix(raised, shade, 0.35)]

    borders = [curve(4.6, 4.2, 0.55, 0.4), curve(2.7, 4.6, 0.60, 1.1), curve(1.2, 4.9, 0.55, 1.6), curve(0.75, 3.9, 0.60, 1.9),
               curve(-1.3, 3.9, 0.55, 2.5), curve(-1.75, 2.9, 0.60, 2.8), curve(-3.4, 2.0, 0.50, 3.5)]
    made = []
    for i, (tone, edge) in enumerate(zip(tones, borders)):
        made.append(sheet(f"sheet-{i}", edge, i * 1.15, paper(f"paper-{i}", tone)))

    wall = bpy.data.meshes.new("wall")
    wall.from_pydata([(-14, -12, -0.4), (14, -12, -0.4), (14, 12, -0.4), (-14, 12, -0.4)], [], [(0, 1, 2, 3)])
    back = bpy.data.objects.new("wall", wall)
    back.data.materials.append(paper("wall", ground))
    bpy.context.scene.collection.objects.link(back)

    # Light from the upper left, low enough for long soft shadows
    if dark:
        sun((0.75, -0.75, -1.0), 6.5, mix((1, 1, 1), spark, 0.25), 9)
    else:
        sun((0.75, -0.75, -1.15), 2.6, (1.0, 0.96, 0.91), 12)
    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (*(mix(ground, spark, 0.1) if dark else mix(ground, (1, 1, 1), 0.6)), 1)
    bg.inputs["Strength"].default_value = 2.2 if dark else 0.6
    bpy.context.scene.world = world

    data = bpy.data.cameras.new("camera")
    data.type = "ORTHO"
    data.ortho_scale = WIDTH
    camera = bpy.data.objects.new("camera", data)
    camera.location = (0, 0, 40)
    bpy.context.scene.collection.objects.link(camera)
    bpy.context.scene.camera = camera
    return [*made, back]
