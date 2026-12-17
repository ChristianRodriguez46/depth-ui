"""Renders an object turning left and right, or a backdrop, in every theme look.

Everything is built from code, so there is no .blend file to keep.
Run it with Blender 4.2 or later, from the repo root:

    blender --background --factory-startup --python render-kit/render.py -- <object> out_folder [look ...] [preview]

For example, with out_folder set to renders/cup:
    blender --background --factory-startup --python render-kit/render.py -- cup renders/cup

<object> is a file name in render-kit/objects/ (cup, can) or render-kit/backdrops/ (folds, hills).
An object gives out_folder/<look>/still.png and frame-01.png to frame-35.png, where
frame 18, the middle one, is the same view as the still. A backdrop gives one still.png.
Then run pack.py to make the web files. Add "preview" for a small, quick test.

This file holds the camera, lights, framing and output. It is shared by every object.
To render your own object, add a file to objects/. See README.md.
"""
import importlib.util
import json
import math
import os
import sys

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from kit import mix, to_linear  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if len(ARGS) < 2:
    sys.exit("usage: -- <object> out_folder [look ...] [preview]")
OBJECT, OUT = ARGS[0], ARGS[1]
PREVIEW = "preview" in ARGS
WANTED = [a for a in ARGS[2:] if a != "preview"]

STILL = 480 if PREVIEW else 960  # the still picture, in pixels
CELL = 480                       # one frame of the sway
SAMPLES = 24 if PREVIEW else 48  # the still gets twice as many
FRAME_COUNT = 35
MIDDLE = 18                      # the frame that matches the still
WIDE = (800, 500) if PREVIEW else (1600, 1000)   # a backdrop
STEP = 2.5                       # degrees between frames

# An object file may set any of these in a FRAMING dict.
FRAMING = dict(
    fill=0.86,         # how much of the square the object fills
    fit="both",        # "width", "height", or "both" (the larger one): which side fill measures
    elevation=30,      # camera height above the object, in degrees
    lens=90,           # longer lens, flatter look
    aim_z=0.25,        # the height the camera looks at
    front_turn=-20,    # at the middle frame, the front points right and this far toward the viewer
)


def load_module():
    """Finds the file in objects/ or backdrops/. Returns it, and whether it is a backdrop."""
    for folder in ("objects", "backdrops"):
        path = os.path.join(HERE, folder, OBJECT + ".py")
        if os.path.exists(path):
            break
    else:
        sys.exit(f"no file called {OBJECT}.py in objects/ or backdrops/")
    spec = importlib.util.spec_from_file_location("object_" + OBJECT, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    FRAMING.update(getattr(module, "FRAMING", {}))
    return module.build, folder == "backdrops"


def setup_device():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for kind in ("OPTIX", "CUDA", "HIP", "ONEAPI", "METAL"):
            try:
                prefs.compute_device_type = kind
                prefs.get_devices()
            except Exception:
                continue
            gpus = [d for d in prefs.devices if d.type != "CPU"]
            if gpus:
                for d in prefs.devices:
                    d.use = d.type != "CPU"
                scene.cycles.device = "GPU"
                print("render device:", kind)
                return
    except Exception as err:
        print("no gpu:", err)
    print("render device: CPU")


def area_light(location, target, size, power, color=(1, 1, 1)):
    data = bpy.data.lights.new("light", "AREA")
    data.shape = "DISK"
    data.size = size
    data.energy = power
    data.color = color
    obj = bpy.data.objects.new("light", data)
    obj.location = location
    obj.rotation_euler = (Vector(target) - Vector(location)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(obj)
    return obj


def add_lights(colors, dark):
    """A soft key light, a little fill, and colored rim lights from behind."""
    world = bpy.data.worlds.new("world")
    world.use_nodes = True
    bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (*mix(colors["ground"], (1, 1, 1), 0.15 if dark else 0.5), 1)
    bg.inputs["Strength"].default_value = 0.35 if dark else 0.7
    bpy.context.scene.world = world
    spark = colors["spark"]
    aim = (0, 0, FRAMING["aim_z"])
    if dark:
        area_light((-3.2, -4.0, 4.6), aim, 3.4, 520, mix((1, 1, 1), spark, 0.1))
        area_light((4.2, 3.4, 2.6), aim, 2.4, 1500, spark)
        area_light((-4.0, 3.2, 2.4), aim, 2.4, 1100, mix(spark, colors["link"], 0.4))
        area_light((3.6, -3.6, 1.6), aim, 1.6, 170, spark)
    else:
        area_light((-3.2, -4.0, 4.6), aim, 3.8, 900, (1, 0.97, 0.93))
        area_light((4.2, 3.4, 2.6), aim, 2.4, 700, spark)
        area_light((-4.0, 3.2, 2.4), aim, 2.4, 350, spark)


def make_camera():
    data = bpy.data.cameras.new("camera")
    data.lens = FRAMING["lens"]
    obj = bpy.data.objects.new("camera", data)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.scene.camera = obj
    return obj


def place_camera(cam, distance):
    el = math.radians(FRAMING["elevation"])
    aim = Vector((0, 0, FRAMING["aim_z"]))
    cam.location = aim + Vector((0, -math.cos(el), math.sin(el))) * distance
    cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()


def angle_of(frame):
    return math.radians(FRAMING["front_turn"] + (frame - MIDDLE) * STEP)


def frame_bounds(cam, objects, turn):
    """Where the object lands in the picture, over every angle of the turn."""
    scene = bpy.context.scene
    lo, hi = Vector((9, 9)), Vector((-9, -9))
    for frame in (1, 7, 13, 18, 23, 29, 35):
        turn.rotation_euler.z = angle_of(frame)
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        for obj in objects:
            ev = obj.evaluated_get(dg)
            mesh = ev.to_mesh()
            for v in list(mesh.vertices)[::2]:
                p = world_to_camera_view(scene, cam, ev.matrix_world @ v.co)
                lo.x, lo.y = min(lo.x, p.x), min(lo.y, p.y)
                hi.x, hi.y = max(hi.x, p.x), max(hi.y, p.y)
            ev.to_mesh_clear()
    return lo, hi


def fit_camera(cam, objects, turn):
    """One framing for every frame: centered, and filling `fill` of the square."""
    distance = 9.0
    for _ in range(6):
        place_camera(cam, distance)
        bpy.context.view_layer.update()
        lo, hi = frame_bounds(cam, objects, turn)
        cam.data.shift_x += (lo.x + hi.x) / 2 - 0.5
        cam.data.shift_y += (lo.y + hi.y) / 2 - 0.5
        bpy.context.view_layer.update()
        lo, hi = frame_bounds(cam, objects, turn)
        w, h = hi.x - lo.x, hi.y - lo.y
        main, other = (w, h) if FRAMING["fit"] == "width" else (h, w) if FRAMING["fit"] == "height" else (max(w, h), 0)
        distance *= max(main / FRAMING["fill"], other / 0.96)
    print("framing:", [round(v, 3) for v in (*lo, *hi)])


def prepare(samples):
    """A clean scene with the settings every picture shares."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    setup_device()
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.render.use_persistent_data = True   # keeps the scene on the GPU between frames
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Khronos PBR Neutral"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    return scene


def save(scene, name, file, width, height):
    folder = os.path.join(OUT, name)
    os.makedirs(folder, exist_ok=True)
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.filepath = os.path.join(folder, file + ".png")
    bpy.ops.render.render(write_still=True)


def render_object(build, name, colors, dark):
    scene = prepare(SAMPLES * 2)
    scene.render.film_transparent = True
    scene.render.resolution_x = scene.render.resolution_y = STILL   # square, before fitting
    objects = build(colors, dark)
    turn = bpy.data.objects.new("turn", None)
    scene.collection.objects.link(turn)
    for obj in objects:
        obj.parent = turn
    add_lights(colors, dark)
    cam = make_camera()
    fit_camera(cam, objects, turn)

    turn.rotation_euler.z = angle_of(MIDDLE)
    save(scene, name, "still", STILL, STILL)
    scene.cycles.samples = SAMPLES
    for f in (1, 35) if PREVIEW else range(1, FRAME_COUNT + 1):
        turn.rotation_euler.z = angle_of(f)
        save(scene, name, f"frame-{f:02d}", CELL, CELL)
    print("rendered", name)


def render_backdrop(build, name, colors, dark):
    """A backdrop file places its own camera and lights; it fills the whole picture."""
    scene = prepare(SAMPLES * 2)
    scene.render.resolution_x, scene.render.resolution_y = WIDE
    build(colors, dark)
    save(scene, name, "still", *WIDE)
    print("rendered", name)


build_fn, is_backdrop = load_module()
with open(os.path.join(HERE, "themes.json")) as fh:
    THEMES = json.load(fh)
for look, palette in THEMES.items():
    if not WANTED or look in WANTED:
        render = render_backdrop if is_backdrop else render_object
        render(build_fn, look, {k: to_linear(v) for k, v in palette.items()}, look.endswith("dark"))
