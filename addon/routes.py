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
    middle[1:-1, axes] = (points[:-2, axes] + points[2:, axes]) / 2       # how deep it lies in the view stays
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
    """A wire of any shape, laid onto the lines of the grid. It passes near the same places, and every place keeps its depth."""
    points = simple(points, max(0.6 * grid, 1e-9))
    points[1:-1, axes] = snap(points[1:-1][:, axes], grid)
    u, v = axes
    out = [points[0]]
    for b in points[1:]:
        a = out[-1]
        if min(abs(b[u] - a[u]), abs(b[v] - a[v])) > 1e-6:
            turn = v if len(out) < 2 or abs(a[u] - out[-2][u]) > abs(a[v] - out[-2][v]) else u     # it came along, so it turns once and not twice
            corner = b.copy()
            corner[turn] = a[turn]
            one = abs(corner - a)[axes].sum()
            k = 3 - u - v
            corner[k] = a[k] + (b[k] - a[k]) * one / (one + abs(b - corner)[axes].sum())
            out.append(corner)
        out.append(b)
    return straight(np.array(out))


def straight(flat, stay=()):
    """Without the points that lie on a straight line between their neighbors. stay: places whose points stay, as they were set by hand."""
    out = [flat[0]]
    for k in range(1, len(flat) - 1):
        a, b = flat[k] - out[-1], flat[k + 1] - flat[k]
        if np.linalg.norm(a) < 1e-9:
            continue
        cross = a[0] * b[1] - a[1] * b[0] if len(a) == 2 else np.linalg.norm(np.cross(a, b))
        if abs(cross) > 1e-6 * max(np.linalg.norm(a) * np.linalg.norm(b), 1e-12) or a @ b < 0 \
                or any(np.abs(flat[k] - s).max() < 1e-6 for s in stay):
            out.append(flat[k])
    return np.array([*out, flat[-1]])


def _set(points, axes):
    """The points in the middle of a straight stretch: only a hand puts one there."""
    out = []
    for a, p, b in zip(points, points[1:], points[2:]):
        u, v = (p - a)[axes], (b - p)[axes]
        if u @ v > 0 and abs(u[0] * v[1] - u[1] * v[0]) <= 1e-6 * max(np.linalg.norm(u) * np.linalg.norm(v), 1e-12):
            out.append(p.copy())
    return out


def _lies(a, b):
    """0 or 1 where a stretch goes along a line of the grid, else None."""
    d = np.abs(b - a)
    if d.max() < 1e-9:      # it goes straight into the depth of the view
        return None
    k = int(d[1] > d[0])
    return k if d[1 - k] < 0.02 * d[k] + 1e-9 else None


def _deep(a, b, axes):
    """Whether a stretch goes straight into the depth of the view, so that it is only a dot there."""
    return np.abs((b - a)[axes]).max() < 1e-9


def carry_end(points, end, goal, axes, grid=0.0):
    """Take an end to another place. Stretches that lie on the grid stay on it, and all other points keep their depth."""
    if end:
        return carry_end(points[::-1], 0, goal, axes, grid)[::-1]
    points, goal = np.array(points, float), np.asarray(goal, float)
    k, t = 3 - sum(axes), lengths(points)
    share = 1 - t / max(t[-1], 1e-12)
    if not grid:
        return points + (goal - points[0]) * share[:, None]
    first = 0           # what goes straight up or down from the end goes along with it
    while first < len(points) - 2 and _deep(points[first], points[first + 1], axes):
        first += 1
    if not first:
        points[:, k] += (goal[k] - points[0][k]) * share
    if len(points) == 2:
        return square(goal, points[1], axes, grid, _lies(points[0][axes], points[1][axes]))
    here = points[first].copy()
    here[axes] = goal[axes]
    way = _lies(points[first][axes], points[first + 1][axes])
    if way is not None:
        side, along = axes[1 - way], axes[way]
        last = first + 1        # how far the stretch goes, over points that were set in it by hand
        while last < len(points) - 1 and _lies(points[last][axes], points[last + 1][axes]) == way:
            last += 1
        rest = last
        while rest < len(points) - 1 and _deep(points[rest], points[rest + 1], axes):
            rest += 1
        if rest == len(points) - 1:
            if abs(points[rest][side] - goal[side]) > 1e-9:
                bent = square(here, points[last], axes, grid, way)
                points = np.vstack((points[:first], bent, points[last + 1:]))
                points[:first, axes] = goal[axes]
                points[0] = goal
                return points
        else:
            points[first + 1:rest + 1, side] = goal[side]
        lo, hi = sorted((goal[along], points[last][along]))
        keep = [n for n in range(len(points)) if not first < n < last or lo + 1e-9 < points[n][along] < hi - 1e-9]
        points = points[keep]
    points[:first + 1, axes] = goal[axes]
    points[0] = goal
    return straight(points, _set(points, axes))


def shift_stretch(points, k, move, axes, grid=0.0):
    """Move one straight stretch of a wire sideways, as in a drawing program. Its neighbors get longer or shorter. Depths stay."""
    points = [np.array(p, float) for p in points]
    line = lambda a: _lies(points[a][axes], points[a + 1][axes])
    way, stay = line(k), _set(points, axes)
    move = np.array(move, float)
    if way is not None:
        move[way] = 0
    lo, hi = k, k + 1
    while hi < len(points) - 1 and _deep(points[hi], points[hi + 1], axes):       # what goes into the depth comes along
        hi += 1
    while lo > 0 and _deep(points[lo - 1], points[lo], axes):
        lo -= 1
    if hi == len(points) - 1:       # the ends stay on their parts, so a new corner comes beside them
        hi = k + 1
        points.insert(hi + 1, points[hi].copy())
    elif way is not None and line(hi) == way:       # the rest of the same line stays
        points.insert(hi + 1, points[hi].copy())
    if lo == 0:
        points.insert(k, points[k].copy())
        lo, hi = k + 1, hi + 1
    elif way is not None and line(lo - 1) == way:
        points.insert(lo, points[lo].copy())
        lo, hi = lo + 1, hi + 1
    for p in points[lo:hi + 1]:
        p[axes] += move
        if grid and way is not None:
            p[axes[1 - way]] = snap(p[axes[1 - way]], grid)
    return straight(np.array(points), stay)


def add_point(points, k, spot, axes, grid=0.0):
    """(points, its number) with a new point in stretch k, close to a place in the plane."""
    points = np.asarray(points, float)
    a, b = points[k], points[k + 1]
    d = b[axes] - a[axes]
    way = _lies(a[axes], b[axes])
    u = float((np.asarray(spot) - a[axes]) @ d) / max(float(d @ d), 1e-30)
    if grid and way is not None:
        on = (float(snap(a[axes][way] + u * d[way], grid)) - a[axes][way]) / d[way]
        u = on if 0.02 < on < 0.98 else u
    return np.insert(points, k + 1, a + (b - a) * min(max(u, 0.02), 0.98), 0), k + 1


def move_point(points, k, move, axes, grid=0.0):
    """Take one point along. On the grid a square corner stays square, and other points go to where lines cross."""
    points = np.array(points, float)
    one, two = _lies(points[k - 1][axes], points[k][axes]), _lies(points[k][axes], points[k + 1][axes])
    if grid and None not in (one, two) and one != two:
        return shift_stretch(shift_stretch(points, k, move, axes, grid), k - 1, move, axes, grid)
    lo = hi = k
    while lo > 1 and _deep(points[lo - 1], points[lo], axes):
        lo -= 1
    while hi < len(points) - 2 and _deep(points[hi], points[hi + 1], axes):
        hi += 1
    if grid and one != two:         # above or below an end that stays, so a corner comes beside it
        if _deep(points[lo - 1], points[lo], axes) and two is not None:
            return shift_stretch(points, hi, move, axes, grid)
        if _deep(points[hi], points[hi + 1], axes) and one is not None:
            return shift_stretch(points, lo - 1, move, axes, grid)
    points[lo:hi + 1, axes] = snap(points[k][axes] + np.asarray(move), grid)
    return points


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


def nearest(line, spot, axes=(0, 1, 2)):
    """(the place on a line that is closest to a spot, how far along it that is, the gap). axes: the directions that count"""
    a, d, axes = line[:-1], np.diff(line, axis=0), list(axes)
    flat = d[:, axes]
    u = np.clip(((np.asarray(spot, float) - a[:, axes]) * flat).sum(1) / np.maximum((flat * flat).sum(1), 1e-30), 0, 1)
    gap = np.linalg.norm(a[:, axes] + u[:, None] * flat - spot, axis=1)
    k = int(gap.argmin())
    return a[k] + u[k] * d[k], float(lengths(line)[k] + u[k] * np.linalg.norm(d[k])), float(gap[k])


def _crossings(a, b, grid, axes):
    """Where a stretch meets the grid: the lines across it if it runs along the grid, else only crossings that it goes through."""
    fa, fb = a[axes], b[axes]
    way = _lies(fa, fb)
    k = way if way is not None else int(abs(fb[1] - fa[1]) > abs(fb[0] - fa[0]))
    if abs(fb[k] - fa[k]) < 1e-9:
        return np.zeros((0, 3))
    lo, hi = sorted((fa[k] / grid, fb[k] / grid))
    at = np.arange(np.ceil(lo - 1e-6), np.floor(hi + 1e-6) + 1) * grid
    out = a + np.clip((at - fa[k]) / (fb[k] - fa[k]), 0, 1)[:, None] * (b - a)
    if way is None:
        other = out[:, axes[1 - k]]
        out = out[np.abs(other - snap(other, grid)) < 0.02 * grid]
    return out


def notch(points, line, spot, axes, grid, soft=False, loose=(False, False)):
    """Where the end of another wire goes on a wire: where it meets the grid, or else at steps of that size along it from its nearer end.

    points: its corners. line: the line it is drawn with. spot: a place of the drawing. loose: which of its ends lead nowhere,
    so that they can be taken too.
    """
    here, along, _gap = nearest(line, spot, axes)
    if not grid:
        return here
    total = float(lengths(line)[-1])
    ends = [line[-k] for k in (0, 1) if loose[k]]
    far = lambda p: float(np.linalg.norm(p[axes] - here[axes]))
    frame = line if soft else points
    near = [p for a, b in zip(frame, frame[1:]) if nearest(np.array((a, b)), here[axes], axes)[2] < 1.5 * grid for p in _crossings(a, b, grid, axes)]
    spots = []
    for p in near:          # a crossing at a round corner lies a little beside the line
        q, t, gap = nearest(line, p)
        if gap < 0.5 * grid and min(t, total - t) > 1e-6:
            spots.append(q)
    best = min(spots + ends, key=far, default=None)
    if best is not None and far(best) < 0.75 * grid:
        return best
    back = along > total / 2
    t = float(snap(total - along if back else along, grid))
    if t <= 0 or t >= total:        # right at the end, where something else is
        t = grid if grid < total else total / 2
    t = total - t if back else t
    far_along = lengths(line)
    return np.array([np.interp(t, far_along, line[:, n]) for n in range(3)])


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
