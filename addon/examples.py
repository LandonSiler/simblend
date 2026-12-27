# SPDX-License-Identifier: GPL-3.0-or-later
"""Ready-made networks to try and to learn from. Sizes are in metres."""
import math

import bpy
import numpy as np
from mathutils import Vector


def _object(context, name, mesh, role, settings):
    obj = bpy.data.objects.new(name, mesh)
    context.scene.collection.objects.link(obj)
    part = obj.flow_part
    part.role = role
    for key, val in settings.items():
        setattr(part, key, val)
    return obj


def box(context, name, role, centre, size, **settings):
    half = np.array(size) / 2
    mesh = bpy.data.meshes.new(name)
    corners = [tuple(half * (x, y, z)) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    mesh.from_pydata(corners, [], faces)
    obj = _object(context, name, mesh, role, settings)
    obj.location = context.scene.cursor.location + Vector(centre)
    return obj


def drum(context, name, role, centre, radius, height, **settings):
    count = 32
    ring = [(radius * math.cos(a), radius * math.sin(a))
            for a in np.linspace(0, 2 * math.pi, count, endpoint=False)]
    verts = [(x, y, z) for z in (-height / 2, height / 2) for x, y in ring]
    faces = [(k, (k + 1) % count, count + (k + 1) % count, count + k) for k in range(count)]
    faces += [tuple(reversed(range(count))), tuple(range(count, 2 * count))]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    obj = _object(context, name, mesh, role, settings)
    obj.location = context.scene.cursor.location + Vector(centre)
    return obj


def tube(context, name, role, points, radius, **settings):
    """A capped tube along points, with rounded corners."""
    points = [np.array(p, float) for p in points]
    line = [points[0]]
    for before, corner, after in zip(points, points[1:], points[2:]):
        bend = min(3 * radius, 0.45 * np.linalg.norm(corner - before),
                   0.45 * np.linalg.norm(after - corner))
        a = corner + (before - corner) / np.linalg.norm(before - corner) * bend
        b = corner + (after - corner) / np.linalg.norm(after - corner) * bend
        for t in np.linspace(0, 1, 7):
            line.append((1 - t) ** 2 * a + 2 * t * (1 - t) * corner + t ** 2 * b)
    line = np.array(line + [points[-1]])
    count = 16
    way = np.gradient(line, axis=0)
    way /= np.linalg.norm(way, axis=1, keepdims=True)
    side = np.cross(way[0], (0, 0, 1) if abs(way[0][2]) < 0.9 else (0, 1, 0))
    verts = []
    for spot, w in zip(line, way):
        side = side - w * (side @ w)
        side /= np.linalg.norm(side)
        up = np.cross(w, side)
        for a in np.linspace(0, 2 * math.pi, count, endpoint=False):
            verts.append(tuple(spot + radius * (math.cos(a) * side + math.sin(a) * up)))
    faces = [(r * count + k, r * count + (k + 1) % count, (r + 1) * count + (k + 1) % count,
              (r + 1) * count + k) for r in range(len(line) - 1) for k in range(count)]
    last = (len(line) - 1) * count
    faces += [tuple(reversed(range(count))), tuple(last + k for k in range(count))]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    obj = _object(context, name, mesh, role, settings)
    obj.location = context.scene.cursor.location
    return obj


def contain(obj, **grams):
    for name, amount in grams.items():
        item = obj.flow_part.contents.add()
        item.name, item.grams = name, amount


def electricity(context):
    """A generator and a battery share two loads. The switch closes at frame 40."""
    net, start = context.scene.flow_net, context.scene.flow_net.frame_start
    net.time_scale = 60
    c = context
    made = [
        box(c, "Generator", 'GENERATOR', (0, 0, 0.4), (0.8, 0.8, 0.8), volts=125, max_amps=20,
            inner_ohms=0.2),
        tube(c, "Main Cable", 'CABLE', [(0.4, 0, 0.4), (4, 0, 0.4)], 0.05, diameter=3, rating=25),
        box(c, "Battery", 'BATTERY', (2.2, -1.6, 0.35), (1, 0.6, 0.7), volts=120, inner_ohms=1.5,
            max_amps=30, battery_wh=100, fill=30),
        tube(c, "Battery Cable", 'CABLE', [(2.2, -1.3, 0.4), (2.2, 0, 0.4)], 0.05, diameter=3),
        tube(c, "Lamp Cable", 'CABLE', [(4, 0, 0.4), (4, 2, 0.4), (5.5, 2, 0.4)], 0.05,
             diameter=1.6),
        box(c, "Lamp", 'LOAD', (5.7, 2, 0.4), (0.4, 0.4, 0.4), volts=120, watts=100),
        box(c, "Switch", 'SWITCH', (4.2, 0, 0.4), (0.4, 0.3, 0.3), closed=False),
        tube(c, "Heater Cable", 'CABLE', [(4.4, 0, 0.4), (6, 0, 0.4), (6, -1.2, 0.4)], 0.05,
             diameter=2),
        box(c, "Heater", 'LOAD', (6, -1.6, 0.4), (0.9, 0.8, 0.8), volts=120, watts=1500),
    ]
    switch = made[6]
    for frame, closed in ((start, False), (start + 40, True)):
        switch.flow_part.closed = closed
        switch.keyframe_insert("flow_part.closed", frame=frame)
    return made


def water(context):
    """A battery runs a pump that lifts water to a high tank, which drains again."""
    context.scene.flow_net.time_scale = 60
    c = context
    return [
        box(c, "Low Tank", 'TANK', (0, 0, 1), (2, 2, 2), fill=85),
        tube(c, "Suction Pipe", 'PIPE', [(0.97, 0, 0.3), (2.07, 0, 0.3)], 0.06),
        box(c, "Pump", 'PUMP', (2.3, 0, 0.3), (0.5, 0.5, 0.5), psi=25, max_gpm=500, volts=48,
            powered=True),
        box(c, "Pump Battery", 'BATTERY', (2.3, -2, 0.3), (0.8, 0.6, 0.6), volts=48,
            inner_ohms=0.01, max_amps=200, battery_wh=400, fill=90),
        tube(c, "Pump Cable", 'CABLE', [(2.3, -1.72, 0.3), (2.3, -0.23, 0.3)], 0.04, diameter=8),
        tube(c, "Riser Pipe", 'PIPE', [(2.53, 0, 0.3), (3.8, 0, 0.3), (3.8, 0, 4.6),
                                       (5.23, 0, 4.6)], 0.06),
        box(c, "High Tank", 'TANK', (6, 0, 4), (1.6, 1.6, 1.6), fill=10),
        tube(c, "Down Pipe", 'PIPE', [(6, 0, 3.23), (6, 0, 1.77)], 0.05),
        box(c, "Valve", 'VALVE', (6, 0, 1.6), (0.4, 0.4, 0.4), opened=60),
        tube(c, "Outlet Pipe", 'PIPE', [(6, 0, 1.43), (6, 0, 0.57)], 0.05),
        box(c, "Drain", 'DRAIN', (6, 0, 0.45), (0.3, 0.3, 0.3), opening=60),
    ]


def chemicals(context):
    """An acid and a base run together, mix in a pipe and turn into salt water."""
    context.scene.flow_net.time_scale = 20
    context.scene.flow_net.fluid_color = 'MIXTURE'
    c = context
    acid = drum(c, "Acid Tank", 'TANK', (-1.6, 0, 3.6), 0.6, 1.2, fill=90)
    base = drum(c, "Base Tank", 'TANK', (1.6, 0, 3.6), 0.6, 1.2, fill=90)
    contain(acid, HCl=3.65)
    contain(base, NaOH=4.0)
    return [
        acid, base,
        tube(c, "Acid Pipe", 'PIPE', [(-1.6, 0, 3.03), (-1.6, 0, 2.2), (0, 0, 2.2)], 0.05),
        tube(c, "Base Pipe", 'PIPE', [(1.6, 0, 3.03), (1.6, 0, 2.2), (0, 0, 2.2)], 0.05),
        tube(c, "Mixing Pipe", 'PIPE', [(0, 0, 2.2), (0, 0, 1.36)], 0.05),
        drum(c, "Mixing Tank", 'TANK', (0, 0, 0.7), 1.1, 1.4, fill=5),
    ]


BUILD = {'ELECTRICITY': electricity, 'WATER': water, 'CHEMICALS': chemicals}
