# SPDX-License-Identifier: GPL-3.0-or-later
"""Simple low poly models for the parts.

Each model is a few closed bodies that overlap a little, so measuring and touching work
as with any other mesh. Bodies are drawn in a rough unit space and then fitted to the
wanted size. A port is the point where the lines of its connections cross: pipes and
cables meet the model straight out from there. Two-sided parts run along local X.
"""
import math

import bpy
import numpy as np
from mathutils import Vector

# name: (color, roughness, metal, glow, stays when parts turn see-through)
MATERIALS = {
    'Dark': ((0.035, 0.04, 0.05), 0.6, 0.0, 0.0, True),
    'Steel': ((0.42, 0.45, 0.5), 0.4, 0.6, 0.0, True),
    'Yellow': ((0.85, 0.45, 0.03), 0.5, 0.0, 0.0, True),
    'Red': ((0.7, 0.04, 0.025), 0.45, 0.0, 0.0, True),
    'Blue': ((0.03, 0.2, 0.5), 0.45, 0.0, 0.0, True),
    'Copper': ((0.75, 0.3, 0.12), 0.35, 0.8, 0.0, True),
    'Bulb': ((1.0, 0.68, 0.2), 0.3, 0.0, 0.8, True),
    'White': ((0.8, 0.8, 0.78), 0.5, 0.0, 0.0, True),
    'Tan': ((0.62, 0.42, 0.22), 0.5, 0.0, 0.0, True),
    'Green': ((0.03, 0.3, 0.1), 0.5, 0.0, 0.0, True),
    'Panel': ((0.015, 0.04, 0.16), 0.2, 0.0, 0.0, True),
    'Glass': ((0.55, 0.7, 0.75), 0.15, 0.0, 0.0, False),
    'Case': ((0.12, 0.42, 0.3), 0.5, 0.0, 0.0, False),
    'Tank': ((0.45, 0.6, 0.7), 0.4, 0.0, 0.0, False),
    'Pipe': ((0.35, 0.5, 0.6), 0.4, 0.0, 0.0, False),
    'Cable': ((0.05, 0.05, 0.06), 0.6, 0.0, 0.0, False),
}


def material(name):
    """One shared material per color. Edits that the user makes to it are kept."""
    title = f"Flow {name}"
    mat = bpy.data.materials.get(title)
    if mat:
        return mat
    color, rough, metal, glow, solid = MATERIALS[name]
    mat = bpy.data.materials.new(title)
    if not mat.node_tree:
        mat.use_nodes = True
    skin = next((n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if skin:
        skin.inputs["Base Color"].default_value = (*color, 1)
        skin.inputs["Roughness"].default_value = rough
        skin.inputs["Metallic"].default_value = metal
        skin.inputs["Emission Color"].default_value = (*color, 1)
        skin.inputs["Emission Strength"].default_value = glow
    mat.diffuse_color = (*color, 1)
    mat.roughness, mat.metallic = rough, metal
    if solid:
        mat['flow_solid'] = True
    return mat


def _ngon(count):
    """A polygon with flat sides toward X and Y, one unit across its half width."""
    angle = (np.arange(count) + 0.5) / count * 2 * math.pi
    return np.stack((np.cos(angle), np.sin(angle)), -1) / math.cos(math.pi / count)


def _rect(wide, deep, bevel=0.0):
    x, y, b = wide / 2, deep / 2, bevel
    if not b:
        return np.array(((x, -y), (x, y), (-x, y), (-x, -y)))
    return np.array(((x, b - y), (x, y - b), (x - b, y), (b - x, y),
                     (-x, y - b), (-x, b - y), (b - x, -y), (x - b, -y)))


class Model:
    def __init__(self):
        self.verts, self.faces, self.paint = [], [], []

    def _add(self, verts, faces, paint):
        base = len(self.verts)
        self.verts += [tuple(v) for v in verts]
        self.faces += [tuple(base + int(i) for i in f) for f in faces]
        self.paint += paint

    def loft(self, outline, rings, at=(0, 0, 0), axis='Z', paint='Dark'):
        """Rings of one outline along an axis: (distance, scale) or (distance, scale, paint).

        The paint of a ring colors the stretch up to the next one and the end caps.
        """
        n, verts, colors = len(outline), [], []
        for ring in rings:
            verts += [(p[0] * ring[1], p[1] * ring[1], ring[0]) for p in outline]
            colors.append(ring[2] if len(ring) > 2 else paint)
        faces, paints = [tuple(range(n))[::-1]], [colors[0]]
        for r in range(len(rings) - 1):
            for k in range(n):
                faces.append((r * n + k, r * n + (k + 1) % n, (r + 1) * n + (k + 1) % n,
                              (r + 1) * n + k))
                paints.append(colors[r])
        faces.append(tuple(range((len(rings) - 1) * n, len(rings) * n)))
        paints.append(colors[-1])
        verts = np.array(verts)
        verts = {'Z': verts, 'X': verts[:, [2, 0, 1]], 'Y': verts[:, [1, 2, 0]]}[axis]
        self._add(verts + at, faces, paints)

    def box(self, low, high, paint, bevel=0.0):
        size, mid = np.subtract(high, low), np.add(high, low) / 2
        half = size[2] / 2
        rings = [(-half, 1), (half, 1)]
        if bevel:
            small = 1 - 2 * bevel / min(size[:2])
            rings = [(-half, small), (bevel - half, 1), (half - bevel, 1), (half, small)]
        self.loft(_rect(size[0], size[1], bevel), rings, mid, paint=paint)

    def rod(self, start, stop, radius, paint, axis='X', at=(0, 0, 0), sides=10, end=None):
        end = radius if end is None else end
        self.loft(_ngon(sides), [(start, radius), (stop, end)], at, axis, paint)

    def bar(self, start, stop, wide, paint):
        """A square bar between two points in the XZ plane."""
        a, b = np.array(start, float), np.array(stop, float)
        way = (b - a) / np.linalg.norm(b - a)
        side, up = np.array((0, 1.0, 0)), np.cross(way, (0, 1.0, 0))
        verts = [p + wide / 2 * (x * side + y * up) for p in (a, b)
                 for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
        self._add(verts, faces, [paint] * 6)

    def wheel(self, at, radius, thick, paint, around=10, sides=4):
        verts, faces = [], []
        for k in range(around):
            a = 2 * math.pi * k / around
            for j in range(sides):
                b = 2 * math.pi * j / sides
                far = radius + thick * math.cos(b)
                verts.append((far * math.cos(a), far * math.sin(a), thick * math.sin(b)))
                k2, j2 = (k + 1) % around, (j + 1) % sides
                faces.append((k * sides + j, k2 * sides + j, k2 * sides + j2, k * sides + j2))
        self._add(np.array(verts) + at, faces, [paint] * len(faces))


def _generator(m):
    m.box((-0.5, -0.4, 0), (0.5, 0.4, 0.12), 'Dark')
    m.box((-0.44, -0.34, 0.1), (0.14, 0.34, 0.74), 'Yellow', 0.05)
    m.box((-0.5, -0.2, 0.26), (-0.42, 0.2, 0.62), 'Dark')
    m.rod(0.12, 0.43, 0.27, 'Steel', at=(0, 0, 0.44))
    m.box((0.41, -0.11, 0.33), (0.5, 0.11, 0.55), 'Copper')
    m.box((-0.34, -0.24, 0.72), (0.04, 0.24, 0.82), 'Dark')
    m.rod(0.8, 1.0, 0.055, 'Steel', 'Z', (-0.26, 0.12, 0), 6)
    return (0, 0, 0.44)


def _battery(m):
    m.loft(_rect(1, 1, 0.06), [(0, 0.96, 'Dark'), (0.03, 1, 'Dark'), (0.14, 1, 'Case'),
                               (0.8, 1, 'Dark'), (0.88, 1, 'Dark'), (0.92, 0.94, 'Dark')])
    m.rod(0.9, 1.0, 0.09, 'Red', 'Z', (0.27, 0, 0), 8)
    m.rod(0.9, 1.0, 0.09, 'Steel', 'Z', (-0.27, 0, 0), 8)
    return (0, 0, 0.47)


def _switch(m):
    m.box((-0.42, -0.5, 0), (0.42, 0.5, 0.5), 'Dark', 0.05)
    for side in (-1, 1):
        m.box((min(side * 0.4, side * 0.5), -0.25, 0.1), (max(side * 0.4, side * 0.5), 0.25, 0.4),
              'Copper')
    m.box((-0.24, -0.2, 0.48), (0.24, 0.2, 0.56), 'Steel')
    m.bar((0, 0, 0.5), (0.24, 0, 0.94), 0.12, 'Red')
    m.bar((0.215, 0, 0.88), (0.27, 0, 0.98), 0.2, 'Red')
    return (0, 0, 0.25)


def _lamp(m):
    m.loft(_ngon(10), [(0, 0.5, 'Dark'), (0.27, 0.5, 'Dark'), (0.32, 0.4, 'Dark')])
    m.rod(0.3, 0.46, 0.17, 'Copper', 'Z')
    m.loft(_ngon(8), [(0.44, 0.15), (0.56, 0.29), (0.72, 0.36), (0.88, 0.28), (1.0, 0.1)],
           paint='Bulb')
    return (0, 0, 0.15)


def _heater(m):
    m.box((-0.5, -0.3, 0.25), (0.5, 0.3, 0.85), 'Dark')
    for k in range(5):
        x = (k - 2) * 0.2
        m.box((x - 0.06, -0.5, 0.12), (x + 0.06, 0.5, 1), 'Red' if k in (1, 3) else 'Steel', 0.02)
    for x in (-0.4, 0.4):
        m.box((x - 0.05, -0.35, 0), (x + 0.05, 0.35, 0.14), 'Dark')
    return (0, 0, 0.5)


def _supply(m):
    m.loft(_ngon(10), [(0, 0.38, 'Dark'), (0.1, 0.38, 'Dark')])
    m.loft(_ngon(10), [(0.08, 0.27), (0.7, 0.27), (0.72, 0.33), (0.78, 0.33), (0.92, 0.18)],
           paint='Blue')
    m.rod(0.9, 1.0, 0.08, 'Steel', 'Z', sides=6)
    for axis in 'XY':
        m.loft(_ngon(8), [(-0.5, 0.16, 'Steel'), (-0.4, 0.16, 'Steel'), (-0.4, 0.12, 'Blue'),
                          (0.4, 0.12, 'Blue'), (0.4, 0.16, 'Steel'), (0.5, 0.16, 'Steel')],
               (0, 0, 0.45), axis)
    return (0, 0, 0.45)


def _tank(m):
    m.loft(_ngon(16), [(0, 0.5, 'Steel'), (0.05, 0.5, 'Tank'), (0.93, 0.5, 'Steel'),
                       (0.97, 0.5, 'Steel'), (1, 0.44, 'Steel')])
    return (0, 0, 0.5)


def _crate(m):
    """A square tank that holds exactly its outer size."""
    m.loft(_rect(1, 1), [(0, 1, 'Steel'), (0.04, 1, 'Tank'), (0.96, 1, 'Steel'), (1, 1, 'Steel')])
    return (0, 0, 0.5)


def _pump(m):
    m.box((-0.3, -0.45, 0), (0.3, 0.25, 0.1), 'Dark')
    m.box((-0.1, -0.35, 0.08), (0.1, 0.15, 0.3), 'Dark')
    m.loft(_ngon(12), [(-0.1, 0.33), (-0.06, 0.37), (0.16, 0.37), (0.2, 0.33)], (0, 0, 0.5), 'Y',
           'Blue')
    m.rod(0.18, 0.28, 0.14, 'Steel', 'Y', (0, 0, 0.5))
    m.loft(_ngon(10), [(-0.5, 0.16), (-0.46, 0.24), (-0.14, 0.24), (-0.08, 0.2)], (0, 0, 0.5), 'Y',
           'Yellow')
    m.loft(_ngon(8), [(-0.5, 0.17), (-0.43, 0.17), (-0.43, 0.12), (0.43, 0.12), (0.43, 0.17),
                      (0.5, 0.17)], (0, 0, 0.5), 'X', 'Steel')
    return (0, 0, 0.5)


def _valve(m):
    m.loft(_ngon(10), [(-0.5, 0.28, 'Steel'), (-0.42, 0.28, 'Steel'), (-0.42, 0.18, 'Blue'),
                       (-0.24, 0.18, 'Blue'), (-0.14, 0.28, 'Blue'), (0.14, 0.28, 'Blue'),
                       (0.24, 0.18, 'Blue'), (0.42, 0.18, 'Steel'), (0.42, 0.28, 'Steel'),
                       (0.5, 0.28, 'Steel')], (0, 0, 0.3), 'X')
    m.rod(0.5, 0.92, 0.05, 'Steel', 'Z', sides=6)
    m.wheel((0, 0, 0.88), 0.25, 0.045, 'Red')
    m.box((-0.25, -0.035, 0.855), (0.25, 0.035, 0.905), 'Red')
    return (0, 0, 0.3)


def _drain(m):
    m.loft(_ngon(10), [(-0.5, 0.36, 'Steel'), (-0.4, 0.36, 'Steel'), (-0.4, 0.24, 'Blue'),
                       (0.0, 0.24, 'Blue'), (0.44, 0.5, 'Steel'), (0.5, 0.5, 'Steel'),
                       (0.5, 0.42, 'Dark'), (0.1, 0.16, 'Dark')], axis='X')
    return (0, 0, 0)


def _leads(m, z, inner=0.3, paint='Steel'):
    """The wires that stick out of both ends."""
    m.rod(-0.5, -inner, 0.07, paint, at=(0, 0, z), sides=8)
    m.rod(inner, 0.5, 0.07, paint, at=(0, 0, z), sides=8)


def _resistor(m):
    m.loft(_ngon(10), [(-0.36, 0.17, 'Tan'), (-0.33, 0.24, 'Tan'), (-0.23, 0.24, 'Tan'), (-0.18, 0.19, 'Red'),
                       (-0.1, 0.19, 'Tan'), (-0.05, 0.19, 'Dark'), (0.03, 0.19, 'Tan'), (0.08, 0.19, 'Yellow'),
                       (0.16, 0.19, 'Tan'), (0.23, 0.24, 'Tan'), (0.33, 0.24, 'Tan'), (0.36, 0.17, 'Tan')],
           axis='X')
    _leads(m, 0)
    return (0, 0, 0)


def _cell(m):
    """Two plates that hang from a bar."""
    m.box((-0.45, -0.16, 0.86), (0.45, 0.16, 1.0), 'Dark')
    for x, name in ((-0.27, 'Copper'), (0.27, 'Steel')):
        m.box((x - 0.035, -0.25, 0.0), (x + 0.035, 0.25, 0.86), name)
        m.box((x - 0.06, -0.06, 1.0), (x + 0.06, 0.06, 1.1), name)
    return (0, 0, 0.95)


def _capacitor(m):
    m.loft(_ngon(12), [(0.0, 0.4, 'Dark'), (0.08, 0.4, 'Blue'), (0.12, 0.38, 'Blue'), (0.92, 0.38, 'Steel'),
                       (1, 0.33, 'Steel')])
    m.box((-0.12, -0.41, 0.14), (0.12, -0.34, 0.9), 'White')
    m.box((-0.5, -0.12, 0.14), (-0.3, 0.12, 0.34), 'Copper')
    m.box((0.3, -0.12, 0.14), (0.5, 0.12, 0.34), 'Copper')
    return (0, 0, 0.24)


def _inductor(m):
    m.rod(-0.42, 0.42, 0.16, 'Dark')
    for k in range(7):
        x = (k - 3) * 0.105
        m.loft(_ngon(10), [(x - 0.045, 0.2), (x - 0.02, 0.27), (x + 0.02, 0.27), (x + 0.045, 0.2)],
               axis='X', paint='Copper')
    _leads(m, 0, 0.38, 'Copper')
    return (0, 0, 0)


def _diode(m):
    m.loft(_ngon(10), [(-0.32, 0.2, 'Dark'), (0.14, 0.2, 'White'), (0.23, 0.2, 'Dark'), (0.32, 0.2, 'Dark')],
           axis='X')
    _leads(m, 0)
    return (0, 0, 0)


def _led(m):
    m.loft(_ngon(12), [(0, 0.42, 'Dark'), (0.22, 0.42, 'Dark'), (0.26, 0.34, 'Dark')])
    m.loft(_ngon(10), [(0.24, 0.3), (0.66, 0.3), (0.86, 0.22), (0.97, 0.08)], paint='Bulb')
    m.box((-0.5, -0.1, 0.03), (-0.36, 0.1, 0.19), 'Copper')
    m.box((0.36, -0.1, 0.03), (0.5, 0.1, 0.19), 'Steel')
    return (0, 0, 0.11)


def _fuse(m):
    m.rod(-0.32, 0.32, 0.19, 'Glass')
    m.rod(-0.36, 0.36, 0.03, 'Copper', sides=6)
    for side in (-1, 1):
        m.rod(min(side * 0.3, side * 0.5), max(side * 0.3, side * 0.5), 0.23, 'Steel')
    return (0, 0, 0)


def _relay(m):
    m.box((-0.42, -0.42, 0), (0.42, 0.42, 0.1), 'Dark')
    m.box((-0.38, -0.38, 0.08), (0.38, 0.38, 0.95), 'Blue', 0.05)
    m.box((-0.2, -0.2, 0.93), (0.2, 0.2, 1.0), 'White')
    for side in (-1, 1):
        m.box((min(side * 0.36, side * 0.5), -0.14, 0.2), (max(side * 0.36, side * 0.5), 0.14, 0.44), 'Copper')
        m.box((-0.12, min(side * 0.36, side * 0.5), 0.2), (0.12, max(side * 0.36, side * 0.5), 0.44), 'Yellow')
    return (0, 0, 0.32)


def _motor(m):
    m.box((-0.3, -0.36, 0), (0.24, 0.36, 0.1), 'Dark')
    m.box((-0.2, -0.16, 0.08), (0.14, 0.16, 0.3), 'Dark')
    m.loft(_ngon(12), [(-0.5, 0.26, 'Dark'), (-0.42, 0.34, 'Dark'), (-0.34, 0.34, 'Blue'), (0.2, 0.34, 'Dark'),
                       (0.28, 0.3, 'Dark')], (0, 0, 0.46), 'X')
    m.rod(0.26, 0.5, 0.07, 'Steel', at=(0, 0, 0.46), sides=8)
    m.box((-0.24, -0.14, 0.76), (0.06, 0.14, 0.9), 'Yellow')
    return (0, 0, 0.46)


def _solar(m):
    # The whole outline is the panel, so its measured area is what the sun hits.
    m.box((-0.5, -0.5, 0), (0.5, 0.5, 0.7), 'Steel')
    for x in range(3):
        for y in range(4):
            m.box((-0.47 + x * 0.32, -0.475 + y * 0.24, 0.6), (-0.47 + x * 0.32 + 0.3, -0.475 + y * 0.24 + 0.22, 1),
                  'Panel')
    return (0, 0, 0.35)


def _module(m, first, second):
    """A finned case with a colored terminal for each kind of power."""
    m.box((-0.42, -0.5, 0), (0.42, 0.5, 0.62), 'Dark', 0.05)
    for k in range(6):
        y = (k - 2.5) * 0.16
        m.box((-0.36, y - 0.035, 0.6), (0.36, y + 0.035, 1), 'Steel')
    m.box((-0.5, -0.24, 0.12), (-0.4, 0.24, 0.44), first)
    m.box((0.4, -0.24, 0.12), (0.5, 0.24, 0.44), second)
    return (0, 0, 0.28)


def _converter(m):
    return _module(m, 'Yellow', 'Yellow')


def _inverter(m):
    return _module(m, 'Yellow', 'Green')


def _rectifier(m):
    return _module(m, 'Green', 'Yellow')


def _pwm(m):
    """An open board: a transistor on its cooler, a coil of pulses drawn on the lid."""
    m.box((-0.45, -0.5, 0), (0.45, 0.5, 0.12), 'Green')
    m.box((-0.3, -0.34, 0.12), (0.3, 0.06, 0.62), 'Dark', 0.03)
    for k in range(4):
        y = -0.3 + k * 0.107
        m.box((-0.28, y - 0.025, 0.6), (0.28, y + 0.025, 1), 'Steel')
    for x in (-0.2, 0.0, 0.2):
        m.box((x - 0.06, 0.18, 0.12), (x + 0.06, 0.4, 0.4 if x else 0.3), 'Copper')
    m.box((-0.5, -0.24, 0.12), (-0.4, 0.24, 0.44), 'Yellow')
    m.box((0.4, -0.24, 0.12), (0.5, 0.24, 0.44), 'Yellow')
    return (0, 0, 0.28)


def _sensor(m):
    """A small green board with a dome that looks out, and three pins."""
    m.box((-0.45, -0.5, 0), (0.45, 0.5, 0.14), 'Green')
    m.loft(_ngon(12), [(0.14, 0.34, 'White'), (0.3, 0.34, 'White'), (0.55, 0.28, 'White'), (0.72, 0.12, 'White')])
    for y in (-0.36, 0.36):
        m.box((-0.3, y - 0.07, 0.12), (0.3, y + 0.07, 0.24), 'Dark')
    m.box((-0.5, -0.2, 0.03), (-0.4, 0.2, 0.28), 'Copper')
    m.box((0.4, -0.2, 0.03), (0.5, 0.2, 0.28), 'Yellow')
    return (0, 0, 0.12)


def _potentiometer(m):
    m.box((-0.42, -0.45, 0), (0.42, 0.45, 0.4), 'Blue', 0.04)
    m.rod(0.38, 0.62, 0.2, 'Steel', 'Z', sides=10)
    m.loft(_ngon(12), [(0.55, 0.34), (0.95, 0.31), (1, 0.28)], paint='Dark')
    m.box((0.02, -0.03, 0.96), (0.3, 0.03, 1.03), 'White')
    for side in (-1, 1):
        m.box((min(side * 0.4, side * 0.5), -0.12, 0.08), (max(side * 0.4, side * 0.5), 0.12, 0.3), 'Copper')
    return (0, 0, 0.19)


def _transistor(m):
    m.box((-0.36, -0.4, 0.05), (0.36, 0.1, 0.62), 'Dark', 0.04)
    m.box((-0.4, 0.06, 0), (0.4, 0.2, 1), 'Steel')
    m.rod(0.04, 0.22, 0.09, 'Dark', 'Y', (0, 0, 0.82), 8)
    m.box((-0.5, -0.24, 0.12), (-0.34, -0.06, 0.32), 'Copper')
    m.box((0.34, -0.24, 0.12), (0.5, -0.06, 0.32), 'Copper')
    m.box((-0.1, -0.5, 0.12), (0.1, -0.38, 0.32), 'Yellow')
    return (0, 0, 0.22)


def _buzzer(m):
    m.loft(_ngon(14), [(0, 0.5, 'Dark'), (0.8, 0.5, 'Dark'), (0.86, 0.46, 'Dark')])
    m.rod(0.84, 0.9, 0.15, 'Steel', 'Z', sides=10)
    m.box((0.2, -0.05, 0.84), (0.36, 0.05, 0.9), 'White')
    return (0, 0, 0.3)


def _button(m):
    m.box((-0.42, -0.42, 0), (0.42, 0.42, 0.5), 'Dark', 0.05)
    m.box((-0.36, -0.36, 0.48), (0.36, 0.36, 0.58), 'Steel')
    m.rod(0.56, 0.95, 0.22, 'Red', 'Z', sides=12)
    for side in (-1, 1):
        m.box((min(side * 0.4, side * 0.5), -0.2, 0.08), (max(side * 0.4, side * 0.5), 0.2, 0.34), 'Steel')
    return (0, 0, 0.21)


# key: (builder, role, proportions, may lie on its side to follow a pipe)
MODELS = {
    'GENERATOR': (_generator, 'GENERATOR', (1, 0.8, 0.9), False),
    'BATTERY': (_battery, 'BATTERY', (1, 0.7, 0.9), False),
    'SWITCH': (_switch, 'SWITCH', (1, 0.6, 0.8), False),
    'LAMP': (_lamp, 'LOAD', (0.8, 0.8, 1.1), False),
    'HEATER': (_heater, 'LOAD', (1, 0.5, 0.8), False),
    'SUPPLY': (_supply, 'SUPPLY', (1, 1, 1.2), False),
    'TANK': (_tank, 'TANK', (1, 1, 1), False),
    'CRATE': (_crate, 'TANK', (1, 1, 1), False),
    'PUMP': (_pump, 'PUMP', (1, 1, 0.9), True),
    'VALVE': (_valve, 'VALVE', (1, 0.6, 1), True),
    'DRAIN': (_drain, 'DRAIN', (0.9, 0.8, 0.8), True),
    'RESISTOR': (_resistor, 'RESISTOR', (1, 0.42, 0.42), True),
    'CAPACITOR': (_capacitor, 'CAPACITOR', (0.8, 0.66, 1), False),
    'INDUCTOR': (_inductor, 'INDUCTOR', (1, 0.5, 0.5), True),
    'DIODE': (_diode, 'DIODE', (1, 0.4, 0.4), True),
    'LED': (_led, 'LED', (0.7, 0.6, 0.8), False),
    'FUSE': (_fuse, 'FUSE', (1, 0.42, 0.42), True),
    'RELAY': (_relay, 'RELAY', (0.8, 0.8, 0.8), False),
    'MOTOR': (_motor, 'MOTOR', (1.1, 0.75, 0.9), False),
    'SOLAR': (_solar, 'SOLAR', (4, 2.4, 0.16), False),
    'CONVERTER': (_converter, 'CONVERTER', (0.9, 0.7, 0.5), False),
    'INVERTER': (_inverter, 'INVERTER', (1.1, 0.9, 0.6), False),
    'RECTIFIER': (_rectifier, 'RECTIFIER', (0.9, 0.7, 0.5), False),
    'PWM': (_pwm, 'PWM', (0.9, 0.7, 0.5), False),
    'BUTTON': (_button, 'SWITCH', (0.7, 0.7, 0.6), False),
    'SENSOR': (_sensor, 'SENSOR', (0.8, 0.7, 0.5), False),
    'POTENTIOMETER': (_potentiometer, 'POTENTIOMETER', (0.7, 0.7, 0.8), False),
    'TRANSISTOR': (_transistor, 'TRANSISTOR', (0.7, 0.5, 0.8), False),
    'CELL': (_cell, 'CELL', (0.9, 0.5, 1.0), False),
    'BUZZER': (_buzzer, 'BUZZER', (0.6, 0.6, 0.5), False),
}
NAMES = {'SWITCH': "Lever Switch", 'BUTTON': "Push Button", 'LAMP': "Lamp", 'HEATER': "Heater", 'TANK': "Round Tank", 'CRATE': "Square Tank"}


def usual(role):
    """The model that a new part of this type gets."""
    return next((key for key, row in MODELS.items() if row[1] == role), None)


def fitting(role):
    return [key for key, row in MODELS.items() if row[1] == role]


def paint(mesh, names):
    """Color every face. names: a name from MATERIALS for each face."""
    used = list(dict.fromkeys(names))
    for name in used:
        mesh.materials.append(material(name))
    mesh.polygons.foreach_set("material_index", [used.index(n) for n in names])


def build(key, name, size):
    """The mesh of a model that is exactly this large, around its own middle."""
    model = Model()
    port = np.array(MODELS[key][0](model), float)
    verts = np.array(model.verts)
    low, high = verts.min(0), verts.max(0)
    scale, middle = np.array(size, float) / (high - low), (low + high) / 2
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(((verts - middle) * scale).tolist(), [], model.faces)
    paint(mesh, model.paint)
    mesh['flow_model'] = key
    mesh['flow_points'] = len(verts)
    mesh['flow_size'] = float(size[0]) / MODELS[key][2][0]
    mesh['flow_port'] = ((port - middle) * scale).tolist()
    mesh.update()
    return mesh


def port(obj):
    """Where the connections of a model cross, in world space, or None for other meshes."""
    spot = obj.data.get('flow_port')
    return None if spot is None else np.array(obj.matrix_world @ Vector(spot))


def size_of(obj):
    """How large a model is, next to its usual proportions, or None for other meshes."""
    size = obj.data.get('flow_size')
    return None if size is None else size * obj.matrix_world.median_scale
