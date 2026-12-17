"""A latte in the same cup, with a leaf poured in milk on brown foam."""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import numpy as np
import cup

FRAMING = dict(fill=0.94, fit="width", elevation=48, lens=90, aim_z=0.3, front_turn=-32)

PIXELS = 1024
FOAM = (0.25, 0.108, 0.038)        # brown foam
FOAM_DARK = (0.13, 0.050, 0.017)   # the same foam, deeper near the wall
MILK = (0.92, 0.83, 0.68)


def soft(distance, edge=0.012):
    """1 inside a shape (distance below 0), 0 outside, with a soft edge."""
    t = np.clip(0.5 - distance / (2 * edge), 0, 1)
    return t * t * (3 - 2 * t)


def leaf(x, y):
    """How much milk there is at each point: 0 to 1. The cup's wall is at distance 1.

    The leaf stands upright: a heart on top, then pairs of curved strokes that get wider and
    narrow again toward the stem, and two thin lines that follow its outline.
    """
    side = np.abs(x)
    # Each stroke starts low at the stem and sweeps up and out, so its height is measured along a curve
    along = y - 0.62 * side ** 0.85 + 0.30 * side ** 2
    top, foot = 0.34, -0.66
    place = np.clip((along - foot) / (top - foot), 0, 1)
    half = 0.62 * np.sin(math.pi * place ** 0.80) ** 0.75              # half width of the leaf
    strokes = 6
    wave = np.cos(place * strokes * math.tau)
    tips = half * (0.88 + 0.12 * wave)                                 # rounded ends
    lines = (-0.42 - wave) * 0.036                                     # milk where the wave is high
    inside = np.maximum(side - tips, np.maximum(along - top, foot - along))
    milk = soft(np.maximum(lines, inside))

    # The thin line where the milk was pulled through, from the heart down to the stem
    stem = np.maximum(side - 0.013, np.maximum(y - 0.42, -0.72 - y))
    milk = np.maximum(milk, soft(stem))

    # The heart on top
    hx, hy = x / 0.21, (y - 0.47) / 0.21
    heart = (hx ** 2 + (hy - 0.62 * np.sqrt(np.abs(hx))) ** 2) ** 0.5 - 1
    gap = soft(heart * 0.21 - 0.03)                                  # a brown gap around it
    milk = milk * (1 - gap) + soft(heart * 0.21)

    # Two thin lines around the leaf, open at the top
    angle = np.arctan2(x, -(y + 0.06))                                 # 0 at the bottom
    far = np.sqrt((x / 0.93) ** 2 + (y + 0.06) ** 2)
    for radius, width, reach in ((0.80, 0.026, 2.2), (0.885, 0.013, 1.85)):
        thin = width * np.clip(1 - (np.abs(angle) / reach) ** 4, 0, 1)
        ring = np.abs(far - radius) - thin
        milk = np.maximum(milk, soft(ring) * (thin > 0.001))
    return milk


def latte_foam(radius):
    """The picture above, painted onto smooth foam."""
    line = (np.arange(PIXELS) + 0.5) / PIXELS * 2 - 1
    x, y = np.meshgrid(line, line)
    # Turned to face the viewer, and bent a little, because a hand poured it
    turn = math.radians(-FRAMING["front_turn"] - 8)
    x, y = x * math.cos(turn) + y * math.sin(turn), -x * math.sin(turn) + y * math.cos(turn)
    x = x + 0.022 * np.sin(y * 3.1 + 0.6)
    y = y + 0.014 * np.sin(x * 4.3)
    milk = leaf(x, y)[..., None]
    far = np.clip((np.sqrt(x ** 2 + y ** 2) - 0.55) / 0.45, 0, 1)[..., None]
    foam = np.array(FOAM) * (1 - far) + np.array(FOAM_DARK) * far
    colors = foam * (1 - milk) + np.array(MILK) * milk
    image = bpy.data.images.new("latte", PIXELS, PIXELS, float_buffer=True, is_data=True)
    image.pixels.foreach_set(np.concatenate([colors, np.ones_like(milk)], axis=2).astype(np.float32).ravel())
    image.pack()

    mat = bpy.data.materials.new("latte")
    mat.use_nodes = True
    nt = mat.node_tree
    shader = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Roughness"].default_value = 0.38
    shader.inputs["Specular IOR Level"].default_value = 0.3
    coord = nt.nodes.new("ShaderNodeTexCoord")
    place = nt.nodes.new("ShaderNodeMapping")
    place.inputs["Scale"].default_value = (0.5 / radius, 0.5 / radius, 1)
    place.inputs["Location"].default_value = (0.5, 0.5, 0)
    texture = nt.nodes.new("ShaderNodeTexImage")
    texture.image = image
    texture.extension = "EXTEND"
    nt.links.new(coord.outputs["Object"], place.inputs["Vector"])
    nt.links.new(place.outputs["Vector"], texture.inputs["Vector"])
    nt.links.new(texture.outputs["Color"], shader.inputs["Base Color"])
    return mat


def build(colors, dark):
    return cup.build(colors, dark, surface=latte_foam, with_beans=False)
