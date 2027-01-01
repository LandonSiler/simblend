# SPDX-License-Identifier: GPL-3.0-or-later
"""The network as a drawing: where its parts, their terminals and their wires are from above, and what moves with what.

It knows parts by their type and their sides only, so it works the same for electricity and for fluids. schematic_view.py draws it.
Every change goes to the objects in 3D at once, so there is no second copy of the circuit that could differ.
"""
import itertools
import math
from types import SimpleNamespace

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from . import anchor, examples, geometry, grow, model, models, nodes, routes

PLANES = {'TOP': (0, 1), 'FRONT': (0, 2), 'SIDE': (1, 2), 'DIAGRAM': (0, 1)}
LEVEL = ((1, 0), (-1, 0), (0, -1), (0, 1))      # the ways out of a part with one terminal
_shapes = {}            # {name: (what it was made from, its shape)}
_ways = {}              # {name: (what it was made from, its points, its rounded line)}


def axes_of(plane):
    return list(PLANES[plane])


def flat(point, plane):
    a, b = PLANES[plane]
    return float(point[a]), float(point[b])


def domain(role):
    return 'ELECTRIC' if role in model.ELECTRIC else 'FLUID'


def parts(scene):
    """Every part of the network that is seen, without what stands on the breadboard."""
    return [o for o in scene.objects if o.type == 'MESH' and o.flow_part.role != 'NONE' and not o.flow_bench.kind and o.visible_get()]


def is_tube(obj):
    return obj.flow_part.role in model.TUBES


# ---- the shape of a part in the drawing

def _hull(points):
    """The outline around points in a plane."""
    points = sorted(set(map(tuple, np.round(points, 6).tolist())))
    if len(points) < 3:
        return points
    out = []
    for rows in (points, points[::-1]):
        side = []
        for p in rows:
            while len(side) > 1 and (side[-1][0] - side[-2][0]) * (p[1] - side[-2][1]) - (side[-1][1] - side[-2][1]) * (p[0] - side[-2][0]) <= 1e-12:
                side.pop()
            side.append(p)
        out += side[:-1]
    return out


def shape(obj, plane):
    """What the drawing needs of a part, all relative to its origin: outline, box, middle and terminals.

    A terminal is (side, point, way out). A part with one terminal can be left in four directions, so it has four.
    """
    mesh, world = obj.data, np.array(obj.matrix_world)
    turn, home = world[:3, :3], world[:3, 3]
    key = (mesh.name_full, len(mesh.vertices), len(mesh.polygons), tuple(np.round(turn, 5).ravel().tolist()), obj.flow_part.axis, obj.flow_part.role, plane,
           tuple(round(x, 5) for c in (obj.bound_box[0], obj.bound_box[6]) for x in c))
    if _shapes.get(obj.name, (None,))[0] == key:
        return _shapes[obj.name][1]
    if len(_shapes) > 2000:
        _shapes.clear()
    co = np.empty(3 * len(mesh.vertices), np.float32)
    mesh.vertices.foreach_get("co", co)
    verts = co.reshape(-1, 3).astype(float) @ turn.T
    if not len(verts):
        verts = np.zeros((1, 3))
    axes, low, high = axes_of(plane), verts.min(0), verts.max(0)
    port = models.port(obj)
    port = (low + high) / 2 if port is None else port - home
    found = SimpleNamespace(outline=_hull(verts[:, axes]), low=low[axes], high=high[axes], port=port, size=high - low, ends=[])
    if not is_tube(obj) and len(mesh.polygons):
        body = SimpleNamespace(low=low + home, high=high + home, centre=(low + high) / 2 + home, verts=verts + home,
                               tree=BVHTree.FromPolygons((verts + home).tolist(), [p.vertices for p in mesh.polygons]))
        height = 0.25 if obj.flow_part.role == 'TANK' and plane == 'TOP' else None
        for side, way in _sides(obj, plane):
            found.ends.append((side, grow._wall(body, obj, way, height if side == 'AUTO' else None) - home, way))
    _shapes[obj.name] = key, found
    return found


def _sides(obj, plane):
    """[(side, direction in the world)] of the terminals of a part."""
    role = obj.flow_part.role
    turn = obj.matrix_world.to_3x3().normalized()
    world = lambda way: np.array(turn @ Vector(way))
    if role in model.TWO_SIDED:
        way = world(model.AXES[obj.flow_part.axis] if role in model.AXIAL else (1, 0, 0))
        out = [('IN', -way), ('OUT', way)]
        if role in model.COILED or role == 'PUMP':
            across = [w for w in (world(t) for t in ((0, -1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0), (-1, 0, 0), (0, 0, -1))) if abs(w @ way) < 0.7]
            seen = [w for w in across if abs(np.delete(w, PLANES[plane]).item()) < 0.7]
            out += [('COIL' if role in model.COILED else 'POWER', w) for w in (seen or across)[:1]]
        return out
    out = []
    for a, b in LEVEL:
        way = np.zeros(3)
        way[PLANES[plane][0]], way[PLANES[plane][1]] = a, b
        if role == 'TANK' and plane != 'TOP' and b > 0:
            continue
        out.append(('AUTO', way))
    return out


def terminals(obj, plane):
    """[(side, point in the world, way out)]"""
    home = np.array(obj.matrix_world.translation)
    return [(side, spot + home, way) for side, spot, way in shape(obj, plane).ends]


def box(obj, plane):
    """(left, low, right, high) in the drawing."""
    if is_tube(obj):
        points = route(obj)[0][:, axes_of(plane)]
        return (*points.min(0).tolist(), *points.max(0).tolist())
    s, (x, y) = shape(obj, plane), flat(obj.matrix_world.translation, plane)
    return x + s.low[0], y + s.low[1], x + s.high[0], y + s.high[1]


def route(obj):
    """(its points, the line that is drawn, its radius) of a cable or pipe, in the world."""
    mesh = obj.data
    shift = mesh.get(anchor.SHIFT)
    last = mesh.vertices[-1].co if mesh.vertices else (0, 0, 0)
    key = (mesh.name_full, len(mesh.vertices), tuple(shift[:]) if shift is not None else (), tuple(np.array(obj.matrix_world).ravel().tolist()),
           tuple(last), hash(tuple(mesh[routes.ROUTE][:])) if routes.ROUTE in mesh else 0, routes.is_soft(obj))
    if _ways.get(obj.name, (None,))[0] != key:
        if len(_ways) > 2000:
            _ways.clear()
        points, wide = routes.of(obj), routes.radius(obj)
        _ways[obj.name] = key, points, routes.rounded(points, wide, routes.is_soft(obj)) if len(points) > 2 else points, wide
    return _ways[obj.name][1:]


def length(obj):
    return float(routes.lengths(route(obj)[1])[-1])


def hosts(obj):
    """[part or None, part or None] that the two ends of a cable or pipe are on."""
    return [t.part for t in anchor._ties(obj.flow_part)]


def joined(scene):
    """{(part name, side)} of the terminals that a wire is on, and {part name} of those with any."""
    out = set()
    for a in parts(scene):
        for item in a.flow_part.links:
            if item.target:
                out |= {(a.name, item.end), (item.target.name, item.target_end)}
    return out


# ---- a way from one terminal to the other

def _cost(line, way_a, way_b, step, boxes):
    """How bad a way along the grid is: its length, its corners, going back into a part, and running over parts."""
    d = np.diff(line, axis=0)
    long_ = np.abs(d).sum(1)
    keep = long_ > 1e-9
    d, a, b = d[keep], line[:-1][keep], line[1:][keep]
    if not len(d):
        return 1e9
    out = float(long_.sum()) + 1.2 * step * (len(d) - 1)
    for way, first in ((way_a, d[0]), (way_b, -d[-1])):
        if way is not None and np.linalg.norm(way) > 0.5:
            out += (0.0, 6 * step, 40 * step)[1 - int(np.sign(round(float(way @ first) / max(np.linalg.norm(first), 1e-12))))]
    low, high = np.minimum(a, b), np.maximum(a, b)
    for x0, y0, x1, y1 in boxes:
        out += 25 * step * int(((low[:, 0] < x1) & (high[:, 0] > x0) & (low[:, 1] < y1) & (high[:, 1] > y0)).sum())
    return out


def ways_between(a, way_a, b, way_b, step, boxes=(), extra=None):
    """(cost, points) of the best way along the grid from a to b. All in the plane. extra: more cost for a line"""
    a, b = np.asarray(a, float), np.asarray(b, float)
    snap = lambda x: float(routes.snap(x, step))
    starts = [[a]] + ([[a, a + way_a * max(step, 1e-6)]] if way_a is not None else [])
    stops = [[b]] + ([[b + way_b * max(step, 1e-6), b]] if way_b is not None else [])
    found = []
    for start, stop in itertools.product(starts, stops):
        p, q = start[-1], stop[0]
        mids = [[(q[0], p[1])], [(p[0], q[1])]]
        for x in {snap((p[0] + q[0]) / 2), snap(p[0]) - 2 * step, snap(q[0]) + 2 * step}:
            mids.append([(x, p[1]), (x, q[1])])
        for y in {snap((p[1] + q[1]) / 2), snap(p[1]) - 2 * step, snap(q[1]) + 2 * step}:
            mids.append([(p[0], y), (q[0], y)])
        for mid in mids:
            line = [tuple(map(float, one)) for one in (*start, *mid, *stop)]
            runs = [r for r in (abs(c[0] - d[0]) + abs(c[1] - d[1]) for c, d in zip(line, line[1:])) if r > 1e-9]
            found.append((sum(runs) + 1.2 * step * (len(runs) - 1), len(found), line))
    best = None
    for least, _k, line in sorted(found):       # the short ones first, so the long ones need no closer look
        if best is not None and least >= best[0] - 1e-9:
            break
        line = np.array(line)
        cost = _cost(line, way_a, way_b, step, boxes) + (extra(line) if extra else 0.0)
        if best is None or cost < best[0] - 1e-9:
            best = cost, line
    return best[0], routes.straight(routes.clean(best[1]))


def lay(plane, start, stop, grid, boxes=()):
    """The points in the world of a new wire. start, stop: [(point, way out or None), ...], the best ones are taken.

    Without a grid it goes straight, and gets its shape by hand.
    """
    axes, best = axes_of(plane), None
    step = grid or max(np.linalg.norm(start[0][0] - stop[0][0]) / 12, 1e-4)
    for (a, wa), (b, wb) in itertools.product(start, stop):
        fa, fb = (None if w is None else np.asarray(w)[axes] for w in (wa, wb))
        if grid:
            cost, line = ways_between(a[axes], fa, b[axes], fb, step, boxes)
        else:
            line = np.array((a[axes], b[axes]))
            cost = _cost(line, fa, fb, step, ())
        if best is None or cost < best[0]:
            best = cost, line, a, b
    _cost_, line, a, b = best
    if len(line) < 2 or np.linalg.norm(line[-1] - line[0]) < 1e-9 and len(line) == 2:
        return np.array((a, b))
    return routes._with_height(line, a, b, axes)


# ---- changes

class Shift:
    """A change that is under way, from what was there when it began. Every step starts from there again, so nothing adds up."""

    def __init__(self, context, moved, plane):
        self.scene, self.plane, self.moved = context.scene, plane, [o for o in moved if not is_tube(o)]
        up(context)
        anchor.capture(context.scene)       # what lies on what, as it is now
        self.homes = {o: (o.location.copy(), o.matrix_world.copy()) for o in self.moved}
        self.tubes = {o: (route(o)[0].copy(), route(o)[2], hosts(o)) for o in parts(context.scene) if is_tube(o)}
        self.free = [o for o in moved if is_tube(o) and not any(self.tubes[o][2])]      # a loose wire goes along when it is selected
        self.soft = {o: routes.is_soft(o) for o in self.tubes}
        self.before = touches(context.scene)
        self.changed = set()
        self.grid = context.scene.flow_net.sheet_grid if context.scene.flow_net.sheet_lock else 0.0

    def _place(self, obj, matrix):
        obj.matrix_world = matrix
        self.changed.add(obj)

    def move(self, context, step, grid):
        step = np.asarray(step, float)
        self._run(context, lambda _o, p: p + step, lambda m: Matrix.Translation(Vector(step)) @ m, grid)

    def turn(self, context, quarter, grid):
        """Turn every part around its own port."""
        axis = Vector([float(k not in PLANES[self.plane]) for k in range(3)])
        if self.plane == 'FRONT':
            axis = -axis
        about = {o: Vector(shape(o, self.plane).port) + o.matrix_world.translation for o in self.moved}
        spin = lambda o: Matrix.Translation(about[o]) @ Matrix.Rotation(quarter * math.pi / 2, 4, axis) @ Matrix.Translation(-about[o])
        self._run(context, lambda o, p: np.array(spin(o) @ Vector(p)), None, grid, spin)

    def _run(self, context, point, matrix, grid, spin=None):
        with anchor.still():
            for obj, (_place, world) in self.homes.items():
                self._place(obj, spin(obj) @ world if spin else matrix(world))
            up(context)
            new = {}
            for obj, (points, _wide, on) in self.tubes.items():
                ends = [h in self.homes for h in on]
                if obj in self.free or all(ends) and (spin is None or on[0] == on[1]):
                    new[obj] = np.array([point(on[0], p) for p in points])
                elif any(ends):
                    p = points
                    for k, goes in enumerate(ends):
                        if goes:
                            p = routes.carry_end(p, k, point(on[k], points[-k]), axes_of(self.plane), grid)
                    new[obj] = p
            self.give(context, new)

    def give(self, context, new, soft=None, back=False):
        """Give cables and pipes new ways. What branches off them comes along. soft: whether they are curves from now on."""
        with anchor.still():
            todo, done = dict(new), {}
            while todo:
                obj, points = todo.popitem()
                routes.build(obj, points, self.tubes[obj][1], (self.soft[obj] if back else soft) if obj in new else None)
                self.changed.add(obj)
                done[obj] = points
                old = self.tubes[obj][0]
                for other, (theirs, _wide, on) in self.tubes.items():
                    for k in (0, 1):
                        if on[k] == obj and other not in done:
                            base, axes = todo.get(other, theirs), axes_of(self.plane)
                            grid = 0.0 if back or self.soft[other] else self.grid
                            goal = _straight_on(points, base[::-1] if k else base, axes) if grid else None
                            goal = _along(old, points, theirs[-k]) if goal is None else goal
                            todo[other] = routes.carry_end(base, k, goal, axes, grid)
            up(context)

    def put(self, obj, points):
        """Another way for one wire, as the one to go on from."""
        self.tubes[obj] = points, *self.tubes[obj][1:]

    def undo(self, context):
        with anchor.still():
            for obj, (_place, world) in self.homes.items():
                obj.matrix_world = world
            up(context)
        self.give(context, {o: self.tubes[o][0] for o in self.changed if o in self.tubes}, back=True)

    def end(self, context):
        settle(context, self.changed, self.before)


def _straight_on(line, branch, axes):
    """Where a branch meets its wire if it only gets longer or shorter, or None. branch: its points, from the wire on"""
    way = routes._lies(branch[0][axes], branch[1][axes])
    if way is None:
        return None
    side, along, best = axes[1 - way], axes[way], None
    for a, b in zip(line, line[1:]):
        lo, hi = sorted((a[side], b[side]))
        if hi - lo > 1e-9 and lo + 1e-6 < branch[0][side] < hi - 1e-6:
            at = a + (b - a) * (branch[0][side] - a[side]) / (b[side] - a[side])
            gap = abs(at[along] - branch[0][along])
            if (at[along] - branch[1][along]) * (branch[0][along] - branch[1][along]) > 0 and (best is None or gap < best[0]):
                best = gap, at
    return None if best is None else best[1]


def _along(old, new, spot):
    """Where a branch goes on when its wire gets another way: the closest place on it."""
    best = None
    step = new.mean(0) - old.mean(0)
    if len(new) == len(old) and np.abs(new - old - step).max() < 1e-6:
        return spot + step
    for a, b in zip(new, new[1:]):
        d = b - a
        u = min(max(float((spot - a) @ d) / max(float(d @ d), 1e-30), 0.0), 1.0)
        at = a + u * d
        gap = float(np.linalg.norm(at - spot))
        if best is None or gap < best[0]:
            best = gap, at
    return best[1]


def up(context):
    context.view_layer.update()


def touches(scene):
    """Pairs of parts whose meshes touch, so they are connected without a word."""
    return {frozenset(pair[:2]) for pair in model.touching(scene)}


def settle(context, changed, before=(), meant=()):
    """After a change: wires that only cross do not connect, and what was apart for that reason is free again."""
    scene = context.scene
    up(context)
    anchor.capture(scene)
    now = touches(scene)
    changed = {o for o in changed if o.name in scene.objects}
    for pair in now - set(before) - set(meant):
        a, b = pair
        if (a in changed or b in changed) and nodes.find_link(a, b)[0] is None and not any(c.target == y for x, y in ((a, b), (b, a)) for c in x.flow_part.cuts):
            item = a.flow_part.cuts.add()
            item.target, item.passing = b, True
            for x, y in ((a, b), (b, a)):       # an end is on what it was drawn to, not on what lies closest
                for tie in anchor._ties(x.flow_part):
                    if is_tube(x) and tie.part == y:
                        tie.part = None
    for obj in parts(scene):
        rows = obj.flow_part.cuts
        for k in reversed(range(len(rows))):
            if rows[k].passing and (rows[k].target is None or frozenset((obj, rows[k].target)) not in now):
                rows.remove(k)
    nodes.schedule(survey=True)


def size_here(scene):
    """How large new parts are, next to their usual size: like most of those that are there."""
    sizes = sorted(models.size_of(o) / grow.SIZES.get(o.flow_part.role, grow.SIZE) for o in parts(scene) if not is_tube(o) and models.size_of(o))
    return sizes[len(sizes) // 2] if sizes else 1.0


def footprint(scene, role, plane):
    """(half the width, half the height) in the drawing of a new part."""
    size = grow.SIZES.get(role, grow.SIZE) * size_here(scene)
    shape_ = models.MODELS[models.usual(role)][2]
    return tuple(size * shape_[k] / 2 for k in PLANES[plane])


def add(context, role, spot, plane, quarter=0):
    """A new part with its port at a place of the drawing. It stands on the floor of the 3D cursor."""
    from . import NAMES
    scene, key = context.scene, models.usual(role)
    size = grow.SIZES.get(role, grow.SIZE) * size_here(scene)
    size = [size * k for k in models.MODELS[key][2]]
    before = touches(scene)
    obj = examples.add(context, NAMES[role], models.build(key, NAMES[role], size), role, {})
    place = scene.cursor.location.copy()
    place.z += size[2] / 2
    obj.location = place
    up(context)
    if quarter:
        axis = Vector([float(k not in PLANES[plane]) for k in range(3)])
        obj.matrix_world = Matrix.Translation(place) @ Matrix.Rotation(quarter * math.pi / 2, 4, -axis if plane == 'FRONT' else axis)
        up(context)
    port = Vector(shape(obj, plane).port) + obj.matrix_world.translation
    for k, axis in enumerate(PLANES[plane]):
        obj.location[axis] += spot[k] - port[axis]
    settle(context, {obj}, before)
    return obj


def thick(scene, kind, ends):
    """The radius of a new cable or pipe between these parts."""
    usual, sizes = grow.ACROSS['ELECTRIC' if kind == 'CABLE' else 'FLUID'], []
    for obj in ends:
        if obj is not None and is_tube(obj):
            sizes.append(route(obj)[2])
        elif obj is not None:
            sizes.append(usual * (models.size_of(obj) or float(max(obj.dimensions))) / grow.SIZES.get(obj.flow_part.role, grow.SIZE))
    return min(sizes) if sizes else usual * size_here(scene)


def wire(context, kind, points, one, two):
    """A new cable or pipe along points of the world. one, two: (part, its side) at its ends, or None where an end is loose."""
    from . import NAMES
    scene, sides = context.scene, [one, two]
    first, last = ((e[1] if e else 'AUTO') for e in sides)
    if first == 'IN' and last != 'IN' or last == 'OUT' and first != 'OUT':      # it leads from Out to In
        points, sides = points[::-1], sides[::-1]
    before = touches(scene)
    radius = thick(scene, kind, [e and e[0] for e in sides])
    radius = min(radius, 0.2 * float(routes.lengths(points)[-1]))
    home = np.array(scene.cursor.location)
    obj = examples.tube(context, NAMES[kind], kind, [p - home for p in points], radius)
    up(context)
    for k, end in enumerate(sides):
        if end:
            attach(obj, k, *end)
    if kind == 'CABLE':
        for end in sides:
            if end and end[0].flow_part.role == 'PUMP':
                end[0].flow_part.powered = True
    settle(context, {obj}, before)
    return obj


def attach(obj, end, part, side):
    """Put an end of a wire onto a side of a part. It is there already."""
    from . import api
    kind = domain(obj.flow_part.role)
    side = side if part.flow_part.role in model.TWO_SIDED and side != 'POWER' else 'AUTO'
    if end == 0:
        api._tie(part, side, obj, 'AUTO', kind)
    else:
        api._tie(obj, 'AUTO', part, side, kind)
    if anchor._line(obj) is None:       # so that the tie holds, however the two meshes meet
        anchor._tie_shape(obj, route(obj)[1])
    tie = anchor._ties(obj.flow_part)[end]
    tie.part = part
    tie.spot = part.matrix_world.inverted() @ Vector(routes.of(obj)[-end])


def detach(obj, end):
    """Take an end of a wire off its part, unless its other end is there too."""
    ties = anchor._ties(obj.flow_part)
    part, ties[end].part = ties[end].part, None
    if part is not None and ties[1 - end].part != part:
        nodes._remove(obj, part, "links")
        nodes._remove(obj, part, "cuts")
    return part


def anchors(obj, plane, kind='CLOSEST'):
    """The places of a part, in the drawing, that can go onto the grid."""
    s, home = shape(obj, plane), obj.matrix_world.translation
    x, y = flat(home, plane)
    x0, y0, x1, y1 = box(obj, plane)
    out = {'CENTER': [np.array(flat(s.port, plane)) + (x, y)], 'TERMINALS': [np.array(flat(p, plane)) for _side, p, _w in terminals(obj, plane)],
           'CORNERS': [np.array(p) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]}
    return out.get(kind) or [p for rows in out.values() for p in rows]


def onto(places, step, grid):
    """(the step that brings the closest of these places onto a crossing of the grid, that place)"""
    if not grid:
        return np.asarray(step, float), None
    goals = [routes.snap(p + step, grid) for p in places]
    k = min(range(len(goals)), key=lambda n: (round(float(np.linalg.norm(goals[n] - places[n] - step)) / grid, 4), n))
    return goals[k] - places[k], goals[k]


def notch(obj, at, plane, grid):
    """The place on a cable or pipe where the end of another one goes, for a place of the drawing."""
    points, line, _wide = route(obj)
    return routes.notch(points, line, at, axes_of(plane), grid, routes.is_soft(obj), [h is None for h in hosts(obj)])


def spots(obj, side, plane, radius=0.0):
    """[(point, way out)] where a wire can start on a side of a part, just inside of its wall so that they touch."""
    return [(spot - way * 0.3 * radius, way) for s, spot, way in terminals(obj, plane) if s == side]


def replug(context, obj, end, points, to):
    """Take an end of a wire elsewhere. to: (part, side) or None for a loose end."""
    scene, wide = context.scene, route(obj)[2]
    before = touches(scene)
    old = detach(obj, end)
    before.discard(frozenset((obj, old)))
    with anchor.still():
        routes.build(obj, points, wide)
    up(context)
    if to:
        attach(obj, end, *to)
    settle(context, {obj}, before)


def delete(context, objs):
    """Delete parts. A wire that led to one stays, with a loose end."""
    from . import api
    names = {o.name for o in objs}
    for obj in parts(context.scene):
        if obj.name not in names and is_tube(obj):
            for k, host in enumerate(hosts(obj)):
                if host is not None and host.name in names:
                    detach(obj, k)
    api._delete(list(objs))
    up(context)
    nodes.schedule(survey=True)


def forget():
    _shapes.clear()
    _ways.clear()
