# SPDX-License-Identifier: GPL-3.0-or-later
"""Building outward from a node: which part fits next, and where its model goes."""
import math

import numpy as np
from mathutils import Euler, Vector
from mathutils.bvhtree import BVHTree

from . import examples, geometry, model, models

ACROSS = {'ELECTRIC': 0.024, 'FLUID': 0.06}     # radius of a plain cable or pipe
SIZES = {'TANK': 1.0}
SIZE = 0.4
LENGTH = 1.0
ICONS = {'GENERATOR': 'LIGHT_SUN', 'BATTERY': 'SHADERFX', 'CABLE': 'CURVE_PATH',
         'SWITCH': 'CHECKBOX_HLT', 'LOAD': 'LIGHT', 'SUPPLY': 'MOD_OCEAN', 'TANK': 'MESH_CYLINDER', 'PIPE': 'CURVE_PATH',
         'PUMP': 'FORCE_FORCE', 'VALVE': 'DRIVER_TRANSFORM', 'DRAIN': 'SORT_ASC',
         'RESISTOR': 'RNDCURVE', 'CAPACITOR': 'PAUSE', 'INDUCTOR': 'FORCE_MAGNETIC', 'DIODE': 'PLAY',
         'LED': 'OUTLINER_OB_LIGHT', 'FUSE': 'UNLINKED', 'RELAY': 'DECORATE_KEYFRAME', 'MOTOR': 'FORCE_VORTEX',
         'SOLAR': 'LIGHT_AREA', 'CONVERTER': 'ARROW_LEFTRIGHT', 'INVERTER': 'FORCE_HARMONIC',
         'RECTIFIER': 'IPO_LINEAR', 'PWM': 'IPO_CONSTANT', 'SENSOR': 'HIDE_OFF', 'POTENTIOMETER': 'PROP_CON',
         'TRANSISTOR': 'TRACKING', 'BUZZER': 'OUTLINER_OB_SPEAKER', 'CELL': 'MOD_FLUIDSIM'}
TURNS = {'OUT': ((1, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, 1), (-1, 0, 0)),
         'IN': ((-1, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0)),
         'POWER': ((0, -1, 0), (0, 1, 0), (0, 0, 1), (-1, 0, 0), (1, 0, 0))}
TURNS['COIL'] = TURNS['POWER']
INLINE = ('SWITCH', 'FUSE', 'RELAY', 'TRANSISTOR', 'RESISTOR', 'POTENTIOMETER', 'INDUCTOR', 'DIODE', 'CONVERTER', 'INVERTER', 'RECTIFIER', 'PWM')


def choices(role, side):
    """Parts that can follow a wire dragged off this side of a part, most likely first."""
    if role == 'CABLE':
        return ('LOAD', 'MOTOR', 'LED', 'BUZZER', 'PUMP', 'CELL', 'BATTERY', 'CAPACITOR', 'SENSOR') + INLINE + ('CABLE',) \
            if side == 'OUT' else ('GENERATOR', 'BATTERY', 'SOLAR', 'SENSOR') + INLINE + ('CABLE',)
    if role == 'PIPE':
        return ('TANK', 'PUMP', 'VALVE', 'DRAIN', 'PIPE') if side == 'OUT' \
            else ('SUPPLY', 'TANK', 'PUMP', 'VALVE', 'PIPE')
    return ('CABLE',) if side in {'POWER', 'COIL'} or role in model.ELECTRIC else ('PIPE',)


def _domain(role):
    return 'ELECTRIC' if role in model.ELECTRIC else 'FLUID'


def _boxes(context, but):
    out = []
    for obj in model.network_parts(context.scene):
        if obj not in but:
            corners = np.array([obj.matrix_world @ Vector(c) for c in obj.bound_box])
            out.append((corners.min(0), corners.max(0)))
    return out


def _clashes(boxes, start, end, wide):
    """How many parts are in the way of a bar between two points."""
    low, high = np.minimum(start, end) - wide, np.maximum(start, end) + wide
    return sum(bool((low < b).all() and (a < high).all()) for a, b in boxes)


def _wall(shape, obj, way, height=None):
    """The point where a tube going this way leaves a part."""
    spot = models.port(obj)
    if spot is None:
        spot = np.array(shape.centre)
        height = 0.5 if height is None else height
    if height is not None and not way[2]:
        spot[2] = shape.low[2] + height * (shape.high[2] - shape.low[2])
    far = float((shape.high - shape.low).max()) * 2
    hit = shape.tree.ray_cast(Vector(spot + way * far), Vector(-way))[0]
    return np.array(hit) if hit else \
        np.where(way > 0, shape.high, np.where(way < 0, shape.low, spot))


def _scale(shape, obj, role):
    """How large a part is next to a new one."""
    size = models.size_of(obj) or float((shape.high - shape.low).min())
    return size / SIZES.get(role, SIZE)


def _ways(obj, side):
    """Directions to leave a part in, best first. Models may have been turned."""
    turn = np.array(obj.matrix_world.to_3x3().normalized()) if models.port(obj) is not None \
        else np.eye(3)
    return [turn @ np.array(w, float) for w in TURNS[side]]


def _free_end(shape, boxes, side):
    """Where to go on from a tube: its free end, or its middle when both ends are taken.

    Returns the point, the outward direction and the tube's radius.
    """
    path, across = geometry.tube(shape)
    ends = []
    for spot, inner in ((path[-1], path[-2]), (path[0], path[1])):
        way = (spot - inner) / max(float(np.linalg.norm(spot - inner)), 1e-12)
        room = min((float(np.linalg.norm(np.maximum(np.maximum(a - spot, spot - b), 0)))
                    for a, b in boxes), default=1e9)
        ends.append((spot, way, room > 0.5 * across))
    if side != 'OUT':
        ends.reverse()
    spot, way, _room = next((e for e in ends if e[2]), ends[0])
    # The mesh around the end gives its real size, before any estimate.
    off = shape.verts - spot
    rim = off[np.abs(off @ way) < 0.05 * across]
    radius = float(np.linalg.norm(rim, axis=1).max()) if len(rim) > 2 else across / 2
    if not any(e[2] for e in ends):
        half = geometry.path_lengths(path)[-1] / 2
        spot, ahead = geometry.along(path, np.array((half, half * 1.02)))
        line = (ahead - spot) / max(float(np.linalg.norm(ahead - spot)), 1e-12)
        way = next(w for w in (np.array(t, float) for t in TURNS['POWER']) if abs(w @ line) < 0.7)
    return spot, way, radius


def _tube(context, name, role, points, radius):
    cursor = np.array(context.scene.cursor.location)
    obj = examples.tube(context, name, role, [p - cursor for p in points], radius)
    obj.flow_part.role = 'NONE'     # the node sets it
    return obj


def _solid(context, name, role, size, centre=None, end=None, way=None, forward=1, floor=0.0):
    """The model of a part, in the open or against the end of a tube that goes along way."""
    key = models.usual(role)
    mesh = models.build(key, name, [size * k for k in models.MODELS[key][2]])
    turn = Euler()
    if way is not None:
        ahead = way * forward
        if np.hypot(*way[:2]) > 0.5:
            turn.z = math.atan2(ahead[1], ahead[0])
        elif models.MODELS[key][3]:
            turn.y = -math.copysign(math.pi / 2, ahead[2])
        inward = turn.to_matrix().inverted() @ Vector(way)
        spot = Vector(mesh['flow_port'])
        tree = BVHTree.FromPolygons([v.co for v in mesh.vertices],
                                    [p.vertices for p in mesh.polygons])
        hit = tree.ray_cast(spot - inward * 3 * size, inward)[0] or spot
        centre = end - np.array(turn.to_matrix() @ hit)
        if role == 'TANK' and abs(way[2]) < 0.5:
            # Stand on the floor when the tube still meets it.
            centre[2] = min(max(centre[2], floor + size / 2), end[2] + 0.4 * size)
    obj = examples.add(context, name, mesh, 'NONE', {})
    obj.location, obj.rotation_euler = centre, turn
    return obj


def make(context, name, role, near, larger=1.0):
    """The mesh of a new part. near: (object, side of it that the wire is on) pairs."""
    depsgraph = context.evaluated_depsgraph_get()
    shapes = [(geometry.shape_of(obj, depsgraph), obj, side) for obj, side in near]
    boxes = _boxes(context, [obj for obj, _side in near])
    usual = ACROSS[_domain(role)]
    if role in model.TUBES and len(shapes) > 1:
        return _between(context, name, role, *shapes[:2])
    if role in model.TUBES:
        if not shapes:
            start = np.array(context.scene.cursor.location)
            if boxes:
                start[0] = max(float(b[0]) for _a, b in boxes) + 0.4
            start[2] += 0.2
            return _tube(context, name, role, (start, start + (LENGTH, 0, 0)), usual)
        shape, obj, side = shapes[0]
        other = obj.flow_part.role
        if other in model.TUBES:
            start, way, radius = _free_end(shape, boxes, side)
            ways = [way] + [np.array(w, float) for w in TURNS[side]
                            if abs(np.dot(w, way)) < 0.7]
            starts = [start] * len(ways)
        else:
            radius = usual * _scale(shape, obj, other)
            ways = _ways(obj, side)
            starts = [_wall(shape, obj, w, 0.25 if other == 'TANK' else None) for w in ways]
        length = LENGTH * radius / usual
        # Take the first way that also leaves room for what comes after the tube.
        best = min(range(len(ways)), key=lambda k: (_clashes(
            boxes, starts[k] + ways[k] * 0.1 * length, starts[k] + ways[k] * 1.8 * length,
            3 * radius), k))
        start, way = starts[best], ways[best]
        return _tube(context, name, role, (start - way * 0.3 * radius, start + way * length),
                     radius)
    size = SIZES.get(role, SIZE)
    if not shapes:
        return _solid(context, name, role, size, _beside(context, boxes, size))
    shape, obj, side = shapes[0]
    other = obj.flow_part.role
    if other not in model.TUBES:
        return _solid(context, name, role, size, _beside(context, _boxes(context, ()), size))
    end, way, radius = _free_end(shape, boxes, side)
    size *= radius / ACROSS[_domain(other)] * larger
    floor = min([float(shape.low[2]) - radius, *(float(a[2]) for a, _b in boxes)])
    return _solid(context, name, role, size, end=end - way * 0.3 * radius, way=way,
                  forward=1 if side == 'OUT' else -1, floor=floor)


def _between(context, name, role, one, two):
    """A tube from one part to another."""
    usual, ends, sizes, ahead = ACROSS[_domain(role)], [], [], []
    for (shape, obj, side), (other, _obj, _side) in ((one, two), (two, one)):
        if obj.flow_part.role in model.TUBES:
            spot, _way, radius = _free_end(shape, (), side)
            sizes.append(radius)
        else:
            port, way = models.port(obj), None
            if port is not None and obj.flow_part.role in model.AXIAL and side in {'IN', 'OUT'}:
                way = _ways(obj, side)[0]       # leave by the end that is meant, not through the part
                spot = _wall(shape, obj, way)
                if np.dot(other.centre - spot, way) > 0.95 * np.linalg.norm(other.centre - spot):
                    way = None      # straight ahead already
            elif port is None:
                spot = np.array(shape.tree.find_nearest(Vector(other.centre))[0])
            else:
                way = other.centre - port
                spot = _wall(shape, obj, way / max(float(np.linalg.norm(way)), 1e-9))
            sizes.append(usual * _scale(shape, obj, obj.flow_part.role))
            if way is not None and port is not None and obj.flow_part.role in model.AXIAL:
                ahead.append((len(ends), way))
        ends.append(spot)
    way = ends[1] - ends[0]
    length = float(np.linalg.norm(way))
    if length < 1e-4:
        way, length = np.array((1.0, 0, 0)), 1.0
        ends[1] = ends[0] + way
    radius = min(*sizes, 0.2 * length)
    into = way / length * 0.3 * radius      # far enough in to touch
    points = [ends[0] - into, ends[1] + into]
    bends = {k: ends[k] + go * min(6 * radius, 0.4 * length) for k, go in ahead}
    if 0 in bends:
        points[0] = ends[0] - ahead[0][1] * 0.3 * radius
        points.insert(1, bends[0])
    if 1 in bends:
        points[-1] = ends[1] - ahead[-1][1] * 0.3 * radius
        points.insert(-1, bends[1])
    return _tube(context, name, role, points, radius)


def _beside(context, boxes, size):
    spot = np.array(context.scene.cursor.location)
    if boxes:
        spot[0] = max(float(b[0]) for _a, b in boxes) + 0.8 * size + 0.4
    spot[2] += size / 2
    return spot
