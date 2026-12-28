# SPDX-License-Identifier: GPL-3.0-or-later
"""Building outward from a node: which part fits next, and a simple mesh for it."""
import numpy as np
from mathutils import Vector

from . import examples, geometry, model

ACROSS = {'ELECTRIC': 0.024, 'FLUID': 0.06}     # radius of a plain cable or pipe
SIZES = {'TANK': 1.0}
SIZE = 0.4
LENGTH = 1.0
ICONS = {'GENERATOR': 'LIGHT_SUN', 'BATTERY': 'SHADERFX', 'CABLE': 'CURVE_PATH',
         'SWITCH': 'CHECKBOX_HLT', 'LOAD': 'LIGHT', 'SUPPLY': 'MOD_OCEAN', 'TANK': 'MESH_CYLINDER', 'PIPE': 'CURVE_PATH',
         'PUMP': 'FORCE_FORCE', 'VALVE': 'DRIVER_TRANSFORM', 'DRAIN': 'SORT_ASC'}
TURNS = {'OUT': ((1, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, 1), (-1, 0, 0)),
         'IN': ((-1, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0)),
         'POWER': ((0, -1, 0), (0, 1, 0), (0, 0, 1), (-1, 0, 0), (1, 0, 0))}


def choices(role, side):
    """Parts that can follow a wire dragged off this side of a part, most likely first."""
    if role == 'CABLE':
        return ('LOAD', 'BATTERY', 'SWITCH', 'PUMP', 'CABLE') if side == 'OUT' \
            else ('GENERATOR', 'BATTERY', 'SWITCH', 'CABLE')
    if role == 'PIPE':
        return ('TANK', 'PUMP', 'VALVE', 'DRAIN', 'PIPE') if side == 'OUT' \
            else ('SUPPLY', 'TANK', 'PUMP', 'VALVE', 'PIPE')
    return ('CABLE',) if side == 'POWER' or role in model.ELECTRIC else ('PIPE',)


def _domain(role):
    return 'ELECTRIC' if role in model.ELECTRIC else 'FLUID'


def _boxes(context, but):
    out = []
    for obj in model.parts_in(context.scene):
        if obj not in but:
            corners = np.array([obj.matrix_world @ Vector(c) for c in obj.bound_box])
            out.append((corners.min(0), corners.max(0)))
    return out


def _clashes(boxes, start, end, wide):
    """How many parts are in the way of a bar between two points."""
    low, high = np.minimum(start, end) - wide, np.maximum(start, end) + wide
    return sum(bool((low < b).all() and (a < high).all()) for a, b in boxes)


def _wall(shape, way, height):
    """The point where a tube going this way leaves a part."""
    spot = np.array(shape.centre)
    if not way[2]:
        spot[2] = shape.low[2] + height * (shape.high[2] - shape.low[2])
    far = float((shape.high - shape.low).max()) * 2
    hit = shape.tree.ray_cast(Vector(spot + way * far), Vector(-way))[0]
    return np.array(hit) if hit else \
        np.where(way > 0, shape.high, np.where(way < 0, shape.low, spot))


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


def _tube(context, name, points, radius):
    cursor = np.array(context.scene.cursor.location)
    return examples.tube(context, name, 'NONE', [p - cursor for p in points], radius)


def _solid(context, name, role, centre, size):
    centre = Vector(centre) - context.scene.cursor.location
    if role == 'TANK':
        return examples.drum(context, name, 'NONE', centre, size / 2, size)
    return examples.box(context, name, 'NONE', centre, (size,) * 3)


def make(context, name, role, near):
    """A plain mesh for a new part. near: (object, side of it that the wire is on) pairs."""
    depsgraph = context.evaluated_depsgraph_get()
    shapes = [(geometry.Shape(obj, depsgraph), obj.flow_part.role, side) for obj, side in near]
    boxes = _boxes(context, [obj for obj, _side in near])
    usual = ACROSS[_domain(role)]
    if role in model.TUBES and len(shapes) > 1:
        return _between(context, name, usual, *shapes[:2])
    if role in model.TUBES:
        if not shapes:
            start = np.array(context.scene.cursor.location)
            return _tube(context, name, (start, start + (LENGTH, 0, 0)), usual)
        shape, other, side = shapes[0]
        if other in model.TUBES:
            start, way, radius = _free_end(shape, boxes, side)
            ways = [way] + [np.array(w, float) for w in TURNS[side]
                            if abs(np.dot(w, way)) < 0.7]
            starts = [start] * len(ways)
        else:
            size = float((shape.high - shape.low).min())
            radius = usual * size / SIZES.get(other, SIZE)
            ways = [np.array(w, float) for w in TURNS[side]]
            height = 0.25 if other == 'TANK' else 0.5
            starts = [_wall(shape, w, height) for w in ways]
        length = LENGTH * radius / usual
        # Take the first way that also leaves room for what comes after the tube.
        best = min(range(len(ways)), key=lambda k: (_clashes(
            boxes, starts[k] + ways[k] * 0.1 * length, starts[k] + ways[k] * 1.8 * length,
            3 * radius), k))
        start, way = starts[best], ways[best]
        return _tube(context, name, (start - way * 0.3 * radius, start + way * length), radius)
    size = SIZES.get(role, SIZE)
    if not shapes:
        return _solid(context, name, role, _beside(context, boxes, size), size)
    shape, other, side = shapes[0]
    if other not in model.TUBES:
        return _solid(context, name, role, _beside(context, _boxes(context, ()), size), size)
    end, way, radius = _free_end(shape, boxes, side)
    size *= radius / ACROSS[_domain(other)]
    centre = end + way * (size / 2 - 0.3 * radius)
    floor = min([float(shape.low[2]) - radius, *(float(a[2]) for a, _b in boxes)])
    if role == 'TANK' and abs(way[2]) < 0.5:
        # Stand on the floor when the tube still meets it.
        centre[2] = min(max(centre[2], floor + size / 2), end[2] + 0.4 * size)
    return _solid(context, name, role, centre, size)


def _between(context, name, usual, one, two):
    """A tube from one part to another."""
    ends, sizes = [], []
    for (shape, role, side), (other, _role, _side) in ((one, two), (two, one)):
        if role in model.TUBES:
            spot, _way, radius = _free_end(shape, (), side)
            sizes.append(radius)
        else:
            spot = np.array(shape.tree.find_nearest(Vector(other.centre))[0])
            sizes.append(usual * float((shape.high - shape.low).min()) / SIZES.get(role, SIZE))
        ends.append(spot)
    way = ends[1] - ends[0]
    length = float(np.linalg.norm(way))
    if length < 1e-4:
        way, length = np.array((1.0, 0, 0)), 1.0
        ends[1] = ends[0] + way
    radius = min(*sizes, 0.2 * length)
    into = way / length * 0.3 * radius      # far enough in to touch
    return _tube(context, name, (ends[0] - into, ends[1] + into), radius)


def _beside(context, boxes, size):
    spot = np.array(context.scene.cursor.location)
    if boxes:
        spot[0] = max(float(b[0]) for _a, b in boxes) + 0.8 * size + 0.4
    spot[2] += size / 2
    return spot
