# SPDX-License-Identifier: GPL-3.0-or-later
"""The way that a cable or pipe takes: a few points in the world, from which its mesh is built.

The mesh keeps the points, in the space of the object, so that they can be shaped again later. When its parts move, anchor.py bends
the mesh along, and the points go with it. Tubes that were made by hand have no such points; theirs are measured from the mesh.
"""
import bpy
import numpy as np
from mathutils import Vector

from . import anchor, geometry, model

ROUTE = anchor.ROUTE        # the points, in the space of the object
MADE = "flow_route_of"      # how many vertices the mesh had when it was built from them
WIDE = "flow_route_wide"   # its radius
SOFT = "flow_route_soft"    # there when it was shaped by hand, so that it goes through its points in one curve
MOST = 60                   # points of a route at most


# ---- shaping, all on arrays of points

def lengths(points):
    return geometry.path_lengths(points)


def clean(points, near=1e-6):
    """Without points in the same place."""
    keep = [points[0]]
    for p in points[1:]:
        if np.linalg.norm(p - keep[-1]) > near:
            keep.append(p)
    if len(keep) > 1 and np.linalg.norm(points[-1] - keep[-1]) > 0:
        keep[-1] = points[-1]
    return np.array(keep) if len(keep) > 1 else np.array((points[0], points[-1]))


def simple(points, off):
    """With as few points as keep it within a distance (Douglas and Peucker)."""
    points = np.asarray(points, float)
    keep, todo = {0, len(points) - 1}, [(0, len(points) - 1)]
    while todo:
        a, b = todo.pop()
        if b - a < 2:
            continue
        line, way = points[a], points[b] - points[a]
        u = np.clip((points[a + 1:b] - line) @ way / max(way @ way, 1e-30), 0, 1)
        gap = np.linalg.norm(line + u[:, None] * way - points[a + 1:b], axis=1)
        k = int(gap.argmax())
        if gap[k] > off:
            keep.add(a + 1 + k)
            todo += [(a, a + 1 + k), (a + 1 + k, b)]
    return points[sorted(keep)]


def dense(points, step):
    """With points at most so far apart. The corners stay."""
    out = [points[0]]
    for a, b in zip(points, points[1:]):
        count = min(max(int(np.ceil(np.linalg.norm(b - a) / step)), 1), 200)
        out += [a + (b - a) * k / count for k in range(1, count + 1)]
    return np.array(out)


def _weights(flat, at, reach):
    """How much a brush takes each point along: all of it in its middle, nothing at its edge. The ends of a wire stay on their parts."""
    x = np.clip(1 - np.linalg.norm(flat - at, axis=1) / reach, 0, 1)
    w = x * x * (3 - 2 * x)
    w[0] = w[-1] = 0
    return w


def push(points, at, move, reach, axes):
    """A brush at a place in the plane takes the wire along."""
    points = dense(points, reach / 5)
    points[:, axes] += _weights(points[:, axes], np.asarray(at), reach)[:, None] * np.asarray(move)
    return points


def smooth(points, at, reach, axes, share=0.5):
    """A brush that pulls a wire straight, a little each time."""
    points = dense(points, reach / 5)
    if len(points) < 3:
        return points
    middle = points.copy()
    middle[1:-1] = (points[:-2] + points[2:]) / 2
    w = _weights(points[:, axes], np.asarray(at), reach)[:, None] * share
    return points + w * (middle - points)


def neat(points, reach):
    """After the brush: as few points as show no difference. Long stretches keep some, so that a curve through them stays straight there."""
    off, step = reach / 60, reach / 2
    out = dense(simple(points, off), step)
    while len(out) > MOST:
        off, step = off * 1.5, step * 1.5
        out = dense(simple(points, off), step)
    return out


def snap(value, grid):
    return np.round(np.asarray(value, float) / grid) * grid if grid else np.asarray(value, float)


def _with_height(flat, start, end, axes):
    """Points in the plane, with the third direction going evenly from one end to the other."""
    flat, k = np.asarray(flat, float), 3 - sum(axes)
    t = lengths(flat)
    out = np.empty((len(flat), 3))
    out[:, axes] = flat
    out[:, k] = start[k] + (end[k] - start[k]) * t / max(t[-1], 1e-12)
    out[0], out[-1] = start, end
    return out


def square(start, end, axes, grid=0.0, first=None):
    """From one place to another along the lines of a grid. first: 0 or 1, the direction in the plane that it leaves in."""
    a, b = start[axes], end[axes]
    d = np.abs(b - a)
    small = 1e-6 + 0.02 * float(d.max())
    if d.min() < small:
        return np.array((start, end))
    if first is None:
        first = int(d[1] > d[0])
    middle = snap((a[first] + b[first]) / 2, grid)
    if not min(a[first], b[first]) < middle < max(a[first], b[first]):
        middle = (a[first] + b[first]) / 2
    one, two = a.copy(), b.copy()
    one[first] = two[first] = middle
    return _with_height((a, one, two, b), start, end, axes)


def squared(points, axes, grid):
    """A wire of any shape, laid onto the lines of the grid. It passes near the same places."""
    points = simple(points, max(0.6 * grid, 1e-9))
    flat = [points[0][axes]]
    for p in points[1:-1]:
        flat.append(snap(p[axes], grid))
    flat.append(points[-1][axes])
    out = [flat[0]]
    for b in flat[1:]:
        a = out[-1]
        if min(abs(b - a)) > 1e-6:
            corner = np.array((b[0], a[1]))
            if len(out) > 1 and abs(a[0] - out[-2][0]) > abs(a[1] - out[-2][1]):     # it came along, so it turns once and not twice
                corner = np.array((b[0], a[1]))
            elif len(out) > 1:
                corner = np.array((a[0], b[1]))
            out.append(corner)
        out.append(b)
    return _with_height(straight(np.array(out)), points[0], points[-1], axes)


def straight(flat):
    """Without the points that lie on a straight line between their neighbors."""
    out = [flat[0]]
    for k in range(1, len(flat) - 1):
        a, b = flat[k] - out[-1], flat[k + 1] - flat[k]
        if np.linalg.norm(a) < 1e-9:
            continue
        cross = a[0] * b[1] - a[1] * b[0] if len(a) == 2 else np.linalg.norm(np.cross(a, b))
        if abs(cross) > 1e-6 * max(np.linalg.norm(a) * np.linalg.norm(b), 1e-12) or a @ b < 0:
            out.append(flat[k])
    return np.array([*out, flat[-1]])


def _lies(a, b):
    """0 or 1 where a stretch goes along a line of the grid, else None."""
    d = np.abs(b - a)
    k = int(d[1] > d[0])
    return k if d[1 - k] < 0.02 * d[k] + 1e-9 else None


def carry_end(points, end, goal, axes, grid=0.0):
    """Take an end to another place. Stretches that lie on the grid stay on it."""
    if end:
        return carry_end(points[::-1], 0, goal, axes, grid)[::-1]
    points, goal = np.array(points, float), np.asarray(goal, float)
    if not grid:
        t = lengths(points)
        return points + (goal - points[0]) * (1 - t / max(t[-1], 1e-12))[:, None]
    if len(points) == 2:
        return square(goal, points[1], axes, grid, _lies(points[0][axes], points[1][axes]))
    way = _lies(points[0][axes], points[1][axes])
    if way is None:
        points[0] = goal
        return points
    points[1][axes[1 - way]] = goal[axes[1 - way]]
    points[0] = goal
    flat = straight(points[:, axes])
    return _with_height(flat, points[0], points[-1], axes)


def shift_stretch(points, k, move, axes, grid=0.0):
    """Move one straight stretch of a wire sideways, as in a drawing program. Its neighbors get longer or shorter."""
    points = [np.array(p, float) for p in points]
    start, end = points[0].copy(), points[-1].copy()
    flat = [p[axes] for p in points]
    way = _lies(flat[k], flat[k + 1])
    move = np.array(move, float)
    if way is not None:
        move[way] = 0
    if k == len(flat) - 2:      # the ends stay on their parts, so a new corner comes beside them
        flat.append(flat[-1].copy())
    if k == 0:
        flat.insert(0, flat[0].copy())
        k = 1
    for j in (k, k + 1):
        flat[j] = flat[j] + move
        if grid and way is not None:
            flat[j][1 - way] = snap(flat[j][1 - way], grid)
    return _with_height(straight(np.array(flat)), start, end, axes)


# ---- the mesh

def curve(points, count=6):
    """A smooth line through all of the points (centripetal Catmull and Rom, which makes no loops)."""
    p = np.vstack((2 * points[0] - points[1], points, 2 * points[-1] - points[-2]))
    t = np.concatenate(([0], np.cumsum(np.sqrt(np.maximum(np.linalg.norm(np.diff(p, axis=0), axis=1), 1e-12)))))
    out = [points[:1]]
    for k in range(1, len(p) - 2):
        a, b, c, d = p[k - 1:k + 3]
        t0, t1, t2, t3 = t[k - 1:k + 3]
        x = np.linspace(t1, t2, count + 1)[1:, None]
        ab, bc, cd = ((q * (v - x) + r * (x - u)) / (v - u) for q, r, u, v in ((a, b, t0, t1), (b, c, t1, t2), (c, d, t2, t3)))
        abc, bcd = (ab * (t2 - x) + bc * (x - t0)) / (t2 - t0), (bc * (t3 - x) + cd * (x - t1)) / (t3 - t1)
        out.append((abc * (t2 - x) + bcd * (x - t1)) / (t2 - t1))
    return np.vstack(out)


def is_soft(obj):
    return bool(obj.data.get(SOFT)) and ROUTE in obj.data


def rounded(points, radius, soft=False):
    """The middle of a tube along the points, with round corners, or as one curve."""
    if soft and len(points) > 2:
        return curve(clean(np.asarray(points, float)))
    points = [np.array(p, float) for p in points]
    line = [points[0]]
    for before, corner, after in zip(points, points[1:], points[2:]):
        one, two = np.linalg.norm(corner - before), np.linalg.norm(after - corner)
        bend = min(3 * radius, 0.45 * one, 0.45 * two)
        a, b = corner + (before - corner) / one * bend, corner + (after - corner) / two * bend
        for t in np.linspace(0, 1, 7):
            line.append((1 - t) ** 2 * a + 2 * t * (1 - t) * corner + t ** 2 * b)
    return np.array([*line, points[-1]])


def note(mesh, points, wide, soft=False):
    """Remember what a mesh was built from."""
    if soft:
        mesh[SOFT] = True
    elif SOFT in mesh:
        del mesh[SOFT]
    mesh[ROUTE], mesh[MADE], mesh[WIDE] = np.asarray(points, float).ravel().tolist(), len(mesh.vertices), wide


def _local(obj):
    """The points of a route as they are now, in the space of the object, or None where there are none that still fit."""
    mesh = obj.data
    flat = mesh.get(ROUTE)
    if flat is None or mesh.get(MADE) != len(mesh.vertices):
        return None
    points = np.array(flat[:]).reshape(-1, 3)
    shift = np.array(mesh.get(anchor.SHIFT, (0.0,) * 6)[:]).reshape(2, 3)
    return anchor._moved(points, shift)


def of(obj):
    """The points of a cable or pipe in the world, from its In end to its Out end."""
    points = _local(obj)
    if points is not None and _fits(obj, points):
        world = np.array(obj.matrix_world)
        return points @ world[:3, :3].T + world[:3, 3]
    found = _rings(obj)
    if found is not None:
        return simple(found[0], 0.6 * found[1])
    path = geometry.tube(geometry.shape_of(obj, bpy.context.evaluated_depsgraph_get()))[0]
    return simple(path, 0.02 * float(lengths(path)[-1]))


def _rings(obj):
    """(the middle line, the radius) of a tube that this add-on made before it kept the points: its vertices come in rings of 16."""
    count = len(obj.data.vertices)
    if count % 16 or count < 32 or obj.modifiers:
        return None
    co = np.empty(3 * count, np.float32)
    obj.data.vertices.foreach_get("co", co)
    world = np.array(obj.matrix_world)
    rings = (co.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3]).reshape(-1, 16, 3)
    line = rings.mean(1)
    away = np.linalg.norm(rings - line[:, None], axis=2)
    wide = float(np.median(away))
    if wide < 1e-9 or np.abs(away - wide).max() > 0.35 * wide:      # in a bend they are a little wider
        return None
    return clean(line), wide


def _fits(obj, points):
    """Whether nobody has changed the mesh by hand since: both ends are still where the points say."""
    count = len(obj.data.vertices)
    if count < 32:
        return False
    for k, rows in ((0, range(0, 16)), (-1, range(count - 16, count))):
        middle = np.mean([obj.data.vertices[i].co for i in rows], axis=0)
        if np.linalg.norm(middle - points[k]) > 0.05 * float(lengths(points)[-1]):
            return False
    return True


def middle_of(obj):
    """The exact middle of a tube that was built from points, in the world, or None. geometry.py asks for it."""
    if obj.modifiers or obj.flow_part.role not in model.TUBES:
        return None
    points = _local(obj)
    if points is None or not _fits(obj, points):
        found = _rings(obj)
        return found and found[0]
    wide = obj.data.get(WIDE, 0.0)
    world = np.array(obj.matrix_world)
    line = rounded(points, wide, is_soft(obj)) if len(points) > 2 else points
    return line @ world[:3, :3].T + world[:3, 3]


def radius(obj):
    """How thick a tube is on the outside, in the world."""
    found = _rings(obj)
    return found[1] if found else geometry.tube(geometry.shape_of(obj, bpy.context.evaluated_depsgraph_get()))[1] / 2


def build(obj, points, wide=None, soft=None):
    """Give a cable or pipe this way through the world. It stays the same object, with its settings, its links and its thickness.

    soft: whether it goes through the points in one curve. None keeps that as it is.
    """
    from . import examples
    soft = is_soft(obj) if soft is None else soft
    points, wide = clean(np.asarray(points, float)), wide or radius(obj)
    if len(points) < 2 or lengths(points)[-1] < 1e-6:
        return False
    world = np.array(obj.matrix_world)
    size = float(np.cbrt(abs(np.linalg.det(world[:3, :3])))) or 1.0
    inverse = np.linalg.inv(world)
    local = points @ inverse[:3, :3].T + inverse[:3, 3]
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    mesh = obj.data
    verts, faces, paint, line = examples.sweep(rounded(local, wide / size, soft), wide / size, obj.flow_part.role)
    with anchor.still():
        kept = [key for key in mesh.keys() if key.startswith("flow_model") or key in {anchor.LINE, anchor.SHIFT}]
        for key in kept:
            del mesh[key]
        mesh.clear_geometry()
        mesh.from_pydata(verts, [], faces)
        skins = {m.name.split(".")[0]: k for k, m in enumerate(mesh.materials) if m}
        from . import models
        for name in dict.fromkeys(paint):
            made = models.material(name)
            if made.name.split(".")[0] not in skins:
                mesh.materials.append(made)
                skins[made.name.split(".")[0]] = len(mesh.materials) - 1
        mesh.polygons.foreach_set("material_index", [skins[models.material(n).name.split(".")[0]] for n in paint])
        rest = mesh.attributes.new(anchor.REST, 'FLOAT_VECTOR', 'POINT')
        rest.data.foreach_set("vector", np.asarray(verts, np.float32).ravel())
        note(mesh, local, wide / size, soft)
        mesh[anchor.LINE], mesh[anchor.SHIFT] = line.ravel().tolist(), [0.0] * 6
        mesh.update()
        for tie, spot in zip(anchor._ties(obj.flow_part), (points[0], points[-1])):
            if tie.part is not None and tie.part.flow_part.role not in model.TUBES:
                tie.spot = tie.part.matrix_world.inverted() @ Vector(spot)
    return True
