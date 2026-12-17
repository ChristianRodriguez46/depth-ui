"""Small helpers for building objects: colors, glaze, spun shapes, tubes.

Object files in objects/ import these. This file does not render anything.
"""
import math

import bmesh
import bpy



def to_linear(hex_color):
    """'#ffb45c' (sRGB) to a linear (r, g, b) tuple."""
    h = hex_color.lstrip("#")
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return tuple(out)


def mix(a, b, t):
    return tuple(x * (1 - t) + y * t for x, y in zip(a, b))


# ---------------------------------------------------------------- tools for building objects

def glaze(name, color, rough=0.3, coat=0.25):
    """A gentle satin ceramic glaze."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Coat Weight"].default_value = coat
    shader.inputs["Coat Roughness"].default_value = 0.22
    return mat


def smooth_line(points, rounds=3):
    """Round the corners of a line of (x, z) points. The two ends stay put."""
    for _ in range(rounds):
        out = [points[0]]
        for a, b in zip(points, points[1:]):
            out.append((a[0] * 0.75 + b[0] * 0.25, a[1] * 0.75 + b[1] * 0.25))
            out.append((a[0] * 0.25 + b[0] * 0.75, a[1] * 0.25 + b[1] * 0.75))
        out.append(points[-1])
        points = out
    return points


def lathe(name, profile, mat, rounds=3, segments=128, location=(0, 0, 0)):
    """Spin a line of (radius, height) points around the up axis. Smooth shaded."""
    line = smooth_line(profile, rounds) if rounds else profile
    bm = bmesh.new()
    verts = [bm.verts.new((r, 0, z)) for r, z in line]
    for a, b in zip(verts, verts[1:]):
        bm.edges.new((a, b))
    bmesh.ops.spin(bm, geom=bm.verts[:] + bm.edges[:], cent=(0, 0, 0), axis=(0, 0, 1),
                   angle=math.tau, steps=segments, use_merge=False)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.data.materials.append(mat)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def tube(name, points, radius, mat, radii=None):
    """A round tube that follows a smooth path of 3D points."""
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = radius
    curve.bevel_resolution = 8
    curve.resolution_u = 24
    curve.use_fill_caps = True
    spline = curve.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for i, (p, co) in enumerate(zip(spline.bezier_points, points)):
        p.co = co
        p.radius = radii[i] if radii else 1.0
        p.handle_left_type = p.handle_right_type = "AUTO"
    obj = bpy.data.objects.new(name, curve)
    obj.data.materials.append(mat)
    bpy.context.scene.collection.objects.link(obj)
    return obj




def solid_mesh(name, verts, faces, mat, bevel=0.006):
    """A mesh from lists of points and faces, with a small rounded edge."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("edge", "BEVEL")
        mod.width = bevel
        mod.segments = 3
    bpy.context.scene.collection.objects.link(obj)
    return obj


def softbox(name, location, target, width, height, strength, color=(1, 1, 1)):
    """A soft glowing panel that lights and reflects in glossy parts but is not seen by the camera."""
    from mathutils import Vector
    w, h = width / 2, height / 2
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(-w, -h, 0), (w, -h, 0), (w, h, 0), (-w, h, 0)], [], [(0, 1, 2, 3)])
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    emit = nt.nodes.new("ShaderNodeEmission")
    emit.inputs["Color"].default_value = (*color, 1)
    emit.inputs["Strength"].default_value = strength
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(emit.outputs[0], out.inputs["Surface"])
    mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = location
    obj.rotation_euler = (Vector(target) - Vector(location)).to_track_quat("Z", "Y").to_euler()
    obj.visible_camera = False
    obj.visible_shadow = False
    bpy.context.scene.collection.objects.link(obj)
    return obj
