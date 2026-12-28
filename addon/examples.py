# SPDX-License-Identifier: GPL-3.0-or-later
"""Ready-made networks to try and to learn from. Sizes are in metres."""
import math

import bpy
import numpy as np
from mathutils import Vector

from . import models


def add(context, name, mesh, role, settings):
    obj = bpy.data.objects.new(name, mesh)
    context.scene.collection.objects.link(obj)
    part = obj.flow_part
    part.role = role
    for key, val in settings.items():
        setattr(part, key, val)
    return obj


def model(context, name, key, port, size, turn=None, **settings):
    """One of the simple models, with the crossing point of its connections at port.

    turn is a rotation in radians around X, Y and Z.
    """
    mesh = models.build(key, name, size)
    obj = add(context, name, mesh, models.MODELS[key][1], settings)
    if turn:
        obj.rotation_euler = turn
    middle = obj.rotation_euler.to_matrix() @ Vector(mesh['flow_port'])
    obj.location = context.scene.cursor.location + Vector(port) - middle
    return obj


def box(context, name, role, centre, size, **settings):
    if role == 'TANK':
        return model(context, name, 'CRATE', centre, size, **settings)
    half = np.array(size) / 2
    mesh = bpy.data.meshes.new(name)
    corners = [tuple(half * (x, y, z)) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    mesh.from_pydata(corners, [], faces)
    obj = add(context, name, mesh, role, settings)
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
    obj = add(context, name, mesh, role, settings)
    obj.location = context.scene.cursor.location + Vector(centre)
    return obj


def _band(stretch, radius):
    return min(1.5 * radius, 0.2 * float(np.linalg.norm(stretch[1] - stretch[0])))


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
    # Colored ends. They do not change the shape.
    ends = [line[0] + (line[1] - line[0]) / np.linalg.norm(line[1] - line[0]) * _band(line[:2], radius),
            line[-1] + (line[-2] - line[-1]) / np.linalg.norm(line[-2] - line[-1])
            * _band(line[-2:], radius)]
    line = np.vstack((line[:1], ends[:1], line[1:-1], ends[1:], line[-1:]))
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
    skin, tip = ('Cable', 'Copper') if role == 'CABLE' else ('Pipe', 'Steel')
    models.paint(mesh, [tip] * count + [skin] * (len(line) - 3) * count + [tip] * (count + 2))
    obj = add(context, name, mesh, role, settings)
    obj.location = context.scene.cursor.location
    return obj


def contain(obj, **grams):
    for name, amount in grams.items():
        item = obj.flow_part.contents.add()
        item.name, item.grams = name, amount


def electricity(context):
    """A generator and a battery share two loads. The switch closes at frame 40."""
    net, start = context.scene.flow_net, context.scene.flow_net.frame_start
    net.time_scale = 1800
    c = context
    made = [
        model(c, "Generator", 'GENERATOR', (0, 0, 0.4), (0.8, 0.64, 0.72), volts=125, max_amps=20,
            inner_ohms=0.2),
        tube(c, "Main Cable", 'CABLE', [(0.4, 0, 0.4), (4, 0, 0.4)], 0.05, diameter=3, rating=25),
        model(c, "Battery", 'BATTERY', (2.2, -1.45, 0.4), (0.5, 0.3, 0.7), volts=120,
            technology='LFP', fill=30),
        tube(c, "Battery Cable", 'CABLE', [(2.2, -1.3, 0.4), (2.2, 0, 0.4)], 0.05, diameter=3),
        tube(c, "Lamp Cable", 'CABLE', [(4, 0, 0.4), (4, 2, 0.4), (5.5, 2, 0.4)], 0.05,
             diameter=1.6),
        model(c, "Lamp", 'LAMP', (5.7, 2, 0.4), (0.4, 0.4, 0.56), volts=120, watts=100),
        model(c, "Switch", 'SWITCH', (4.2, 0, 0.4), (0.4, 0.28, 0.4), closed=False),
        tube(c, "Heater Cable", 'CABLE', [(4.4, 0, 0.4), (6, 0, 0.4), (6, -1.2, 0.4)], 0.05,
             diameter=2),
        model(c, "Heater", 'HEATER', (6, -1.6, 0.4), (0.9, 0.8, 0.8), volts=120, watts=1500),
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
        model(c, "Pump", 'PUMP', (2.3, 0, 0.3), (0.5, 0.42, 0.45), psi=25, max_gpm=500, volts=48,
            powered=True),
        model(c, "Pump Battery", 'BATTERY', (2.3, -1.9, 0.3), (0.5, 0.4, 0.4), volts=48,
            technology='LFP', fill=90),
        tube(c, "Pump Cable", 'CABLE', [(2.3, -1.72, 0.3), (2.3, -0.23, 0.3)], 0.04, diameter=8),
        tube(c, "Riser Pipe", 'PIPE', [(2.53, 0, 0.3), (3.8, 0, 0.3), (3.8, 0, 4.6),
                                       (5.23, 0, 4.6)], 0.06),
        box(c, "High Tank", 'TANK', (6, 0, 4), (1.6, 1.6, 1.6), fill=10),
        tube(c, "Down Pipe", 'PIPE', [(6, 0, 3.23), (6, 0, 1.77)], 0.05),
        model(c, "Valve", 'VALVE', (6, 0, 1.6), (0.4, 0.24, 0.4), (0, math.pi / 2, 0), opened=60),
        tube(c, "Outlet Pipe", 'PIPE', [(6, 0, 1.43), (6, 0, 0.57)], 0.05),
        model(c, "Drain", 'DRAIN', (6, 0, 0.45), (0.3, 0.28, 0.28), (0, math.pi / 2, 0),
              opening=60),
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


def _size(key, size):
    return [size * k for k in models.MODELS[key][2]]


def _row(c, z, y, x, steps):
    """Parts in a line along X, each joined to the next by a cable.

    steps: (name, model, size, settings) for a part, (name, length, settings) for a cable.
    """
    made = []
    for step in steps:
        if len(step) == 3:
            name, length, settings = step
            made.append(tube(c, name, 'CABLE', [(x - 0.015, y, z), (x + length + 0.015, y, z)], 0.035,
                             **settings))
            x += length
        else:
            name, key, size, settings = step
            wide = size * models.MODELS[key][2][0]
            made.append(model(c, name, key, (x + wide / 2, y, z), _size(key, size), **settings))
            x += wide
    return made


def solar(context):
    """A solar panel charges a battery that runs a motor and a light. A cloud passes, and at
    frame 120 the motor gets stuck and blows its fuse."""
    net, start = context.scene.flow_net, context.scene.flow_net.frame_start
    net.time_scale = 1
    c, wire = context, dict(diameter=4)
    made = [
        model(c, "Solar Panel", 'SOLAR', (-0.4, 0, 1.6), (1.7, 1.0, 0.07), (0.6, 0, 0), panel_volts=36),
        tube(c, "Panel Cable", 'CABLE', [(-0.4, 0, 1.6), (-0.4, 0, 0.4), (0.62, 0, 0.4)], 0.035, **wire)]
    made += _row(c, 0.4, 0, 0.6, [
        ("Converter", 'CONVERTER', 0.7, dict(out_volts=14, max_watts=400)), ("Main Cable", 2.6, wire),
        ("Fuse", 'FUSE', 0.45, dict(fuse_amps=12, fuse_speed='SLOW')), ("Motor Cable", 1.0, wire),
        ("Motor", 'MOTOR', 0.7, dict(volts=12, watts=100, spin_up=0.2))])
    made += [
        model(c, "Battery", 'BATTERY', (1.9, -1.2, 0.4), (0.45, 0.35, 0.5), volts=12, technology='LEAD', fill=60),
        tube(c, "Battery Cable", 'CABLE', [(1.9, -1.05, 0.4), (1.9, 0, 0.4)], 0.035, **wire),
        tube(c, "Light Cable", 'CABLE', [(3.2, 0, 0.4), (3.2, 1.3, 0.4), (3.75, 1.3, 0.4)], 0.035, diameter=1.5)]
    made += _row(c, 0.4, 1.3, 3.73, [
        ("Resistor", 'RESISTOR', 0.45, dict(resistance=140)), ("LED Cable", 0.6, dict(diameter=1)),
        ("LED", 'LED', 0.5, dict(led_color='WHITE', led_count=3))])
    panel, motor = made[0], next(o for o in made if o.name.startswith("Motor") and o.flow_part.role == 'MOTOR')
    for frame, sun in ((start, 100), (start + 50, 100), (start + 65, 25), (start + 95, 25), (start + 110, 100)):
        panel.flow_part.sunlight = sun
        panel.keyframe_insert("flow_part.sunlight", frame=frame)
    for frame, load in ((start, 80), (start + 118, 80), (start + 122, 1500)):
        motor.flow_part.motor_load = load
        motor.keyframe_insert("flow_part.motor_load", frame=frame)
    return made


def backup(context):
    """Alternating current charges a battery, and an inverter makes it alternating again.
    The generator stops at frame 80, and the lamp stays on."""
    net, start = context.scene.flow_net, context.scene.flow_net.frame_start
    net.time_scale = 60
    c, wire = context, dict(diameter=4)
    made = _row(c, 0.45, 0, 0, [
        ("AC Generator", 'GENERATOR', 0.8, dict(power_type='AC', volts=120, max_amps=100)),
        ("AC Cable", 0.8, wire), ("Rectifier", 'RECTIFIER', 0.6, dict(smoothing=2000)),
        ("DC Cable", 0.8, wire), ("Charger", 'CONVERTER', 0.7, dict(out_volts=54, max_watts=1500)),
        ("Battery Cable", 1.8, dict(diameter=6)),
        ("Inverter", 'INVERTER', 0.7, dict(ac_volts=120, max_watts=1500)), ("Lamp Cable", 2.0, wire),
        ("Lamp", 'LAMP', 0.6, dict(volts=120, watts=300))])
    x = sum(v.co.x for v in made[5].data.vertices) / len(made[5].data.vertices)
    made += [
        model(c, "Battery", 'BATTERY', (x, -1.3, 0.45), (0.6, 0.45, 0.6), volts=48, fill=40),
        tube(c, "Battery Link", 'CABLE', [(x, -1.1, 0.45), (x, 0, 0.45)], 0.035, diameter=6)]
    y = sum(v.co.x for v in made[7].data.vertices) / len(made[7].data.vertices)
    made += [tube(c, "Fan Cable", 'CABLE', [(y, 0, 0.45), (y, 1.2, 0.45), (y + 0.8, 1.2, 0.45)], 0.035, **wire)]
    made += _row(c, 0.45, 1.2, y + 0.79, [("Fan Motor", 'MOTOR', 0.6, dict(
        motor_type='AC', volts=120, watts=100, efficiency=80, spin_up=60))])
    for frame, on in ((start, True), (start + 80, False)):
        made[0].flow_part.running = on
        made[0].keyframe_insert("flow_part.running", frame=frame)
    net.scope.traces.clear()
    for obj, what in ((made[0], 'AMPS'), (made[2], 'VOLTS'), (made[6], 'VOLTS')):
        row = net.scope.traces.add()
        row.part, row.show = obj, what
    return made


def step_down(context):
    """PWM, a resistor and a capacitor bring 120 V down to 50 V for a lamp, as Step Down builds it."""
    net, c, wire = context.scene.flow_net, context, dict(diameter=4)
    net.time_scale = 1
    made = _row(c, 0.45, 0, 0, [
        ("Generator", 'GENERATOR', 0.8, dict(volts=120, max_amps=20)), ("Main Cable", 0.8, wire),
        ("PWM Switch", 'PWM', 0.6, dict(duty=50, khz=20)), ("PWM Cable", 0.7, wire),
        ("Step Down Resistor", 'RESISTOR', 0.6, dict(resistance=17.5)), ("Filter Cable", 1.4, wire),
        ("Lamp", 'LAMP', 0.6, dict(volts=50, watts=100))])
    x = sum(v.co.x for v in made[5].data.vertices) / len(made[5].data.vertices)
    made += [
        model(c, "Filter Capacitor", 'CAPACITOR', (x, -1.0, 0.45), _size('CAPACITOR', 0.5), microfarads=100,
              rated_volts=160, ripple_volts=0.6, start_volts=50),
        tube(c, "Capacitor Cable", 'CABLE', [(x, -0.9, 0.45), (x, 0, 0.45)], 0.035, **wire)]
    net.scope.traces.clear()
    for obj, what in ((made[2], 'VOLTS'), (made[7], 'VOLTS'), (made[7], 'RIPPLE')):
        row = net.scope.traces.add()
        row.part, row.show = obj, what
    net.scope.view = 'CLOSE'
    return made


def motion_light(context):
    """A motion sensor switches a lamp through a transistor. The resistor in front of the lamp
    takes half of the volts and glows with heat."""
    net, start = context.scene.flow_net, context.scene.flow_net.frame_start
    net.time_scale = 1
    c, wire = context, dict(diameter=3)
    made = _row(c, 0.45, 0, 0, [
        ("Generator", 'GENERATOR', 0.8, dict(volts=12, max_amps=20)), ("Main Cable", 2.4, wire),
        ("Transistor", 'TRANSISTOR', 0.6, dict(transistor_type='MOSFET')), ("Switched Cable", 0.6, wire),
        ("Hot Resistor", 'RESISTOR', 0.6, dict(resistance=3.6, max_watts=14)), ("Lamp Cable", 0.6, wire),
        ("Lamp", 'LAMP', 0.6, dict(volts=6, watts=10))])
    x = made[0].location.x + 1.1
    gate = made[2].location.x
    made.append(tube(c, "Sensor Cable", 'CABLE', [(x, 0, 0.45), (x, -1.3, 0.45), (x + 0.33, -1.3, 0.45)], 0.025,
                     diameter=1))
    made += _row(c, 0.45, -1.3, x + 0.3, [("Motion Sensor", 'SENSOR', 0.5, dict(sensor_type='MOTION'))])
    sensor, end = made[-1], x + 0.3 + 0.5 * models.MODELS['SENSOR'][2][0]
    made.append(tube(c, "Signal Cable", 'CABLE', [(end - 0.03, -1.3, 0.45), (gate, -1.3, 0.45), (gate, -0.1, 0.45)],
                     0.025, diameter=1))
    link = made[-1].flow_part.links.add()
    link.target, link.target_end = made[2], 'COIL'
    made[-1].flow_part.connect = 'BOTH'
    for frame, moves in ((start, False), (start + 24, True), (start + 96, False)):
        sensor.flow_part.motion = moves
        sensor.keyframe_insert("flow_part.motion", frame=frame)
    net.scope.traces.clear()
    for obj, what in ((sensor, 'VOLTS'), (made[6], 'VOLTS'), (made[4], 'WATTS')):
        row = net.scope.traces.add()
        row.part, row.show = obj, what
    return made


BUILD = {'ELECTRICITY': electricity, 'SOLAR POWER': solar, 'AC BACKUP': backup, 'STEP DOWN': step_down,
         'MOTION LIGHT': motion_light,
         'WATER': water, 'CHEMICALS': chemicals}
