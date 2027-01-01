# SPDX-License-Identifier: GPL-3.0-or-later
"""Cables and pipes that stay on their parts.

Each end of a tube remembers the part it touches and the spot on it. When that part moves,
the tube is drawn again from the shape it had when it was tied, so its ends follow, its
length changes and its thickness does not. Everything is kept in the mesh and the object,
so undo and saved files need nothing extra.
"""
import bpy
import numpy as np
from bpy.app.handlers import persistent
from mathutils import Vector

from . import core, geometry, model
from .pace import timed

REST = "flow_rest"          # places of the vertices when the ends were tied
LINE = "flow_line"          # the centre line at that time
ROUTE = "flow_route"        # the points that it was built from, see routes.py
SHIFT = "flow_shift"        # how far both ends have moved since then
_state = dict(busy=False, timer=False, all=True)      # all: look at every tube the next time, as anything may have changed
_places = {}                # matrices of the parts when they were last seen, by name


def _tubes(scene):
    return [o for o in model.network_parts(scene) if o.flow_part.role in model.TUBES]


def _line(obj):
    """(centre line, the same line now) in the space of the tube, or None if it was never tied."""
    flat = obj.data.get(LINE)
    if flat is None:
        return None
    rest = np.array(flat[:]).reshape(-1, 3)
    shift = np.array(obj.data.get(SHIFT, (0.0,) * 6)[:]).reshape(2, 3)
    return rest, _moved(rest, shift)


def _moved(rest, shift):
    t = geometry.path_lengths(rest)
    t = (t / max(t[-1], 1e-12))[:, None]
    return rest + shift[0] * (1 - t) + shift[1] * t


def _ways(line):
    way = np.gradient(line, axis=0)
    return way / np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-12)


def _carry(points, rest, now):
    """Move points along with a centre line, keeping their distance to it."""
    found = core.carry(points, rest, now)
    if found is not None:
        return found
    a, d = rest[:-1], np.diff(rest, axis=0)
    long_ = np.maximum((d * d).sum(1), 1e-30)
    u = np.einsum('pij,ij->pi', points[:, None] - a, d) / long_
    # The caps may stick out a little, so only the inner joints of the line stop a point.
    u = np.clip(u, np.r_[-9.0, np.zeros(len(a) - 1)], np.r_[np.ones(len(a) - 1), 9.0])
    gap = np.linalg.norm(a + u[..., None] * d - points[:, None], axis=2)
    k = gap.argmin(axis=1)
    u = u[np.arange(len(points)), k]
    old, new = _ways(rest), _ways(now)

    def between(rows):
        v = np.clip(u, 0, 1)[:, None]
        return rows[k] * (1 - v) + rows[k + 1] * v
    spot = a[k] + u[:, None] * d[k]
    # What sticks out of an end keeps its size, whatever happened to the length.
    over = (u - np.clip(u, 0, 1)) * np.sqrt(long_[k])
    before, after = between(old), between(new)
    for way in (before, after):
        way /= np.maximum(np.linalg.norm(way, axis=1, keepdims=True), 1e-12)
    off = points - spot
    axis, cos = np.cross(before, after), (before * after).sum(1, keepdims=True)
    # The smallest turn that takes the old direction to the new one
    turned = off * cos + np.cross(axis, off) + axis * (axis * off).sum(1, keepdims=True) \
        / np.maximum(1 + cos, 1e-6)
    return between(now) + after * over[:, None] + turned


def spot_on(host, local):
    """Where a spot on a part is now, in the world. For a tube it was noted on its first shape."""
    local = np.array(local, float)
    lines = _line(host) if host.flow_part.role in model.TUBES else None
    if lines is not None:
        local = _carry(local[None], *lines)[0]
    return np.array(host.matrix_world @ Vector(local))


def _ends(obj):
    """The end points of a tied tube as they are now, in the world."""
    now = _line(obj)[1]
    return [np.array(obj.matrix_world @ Vector(now[k])) for k in (0, -1)]


def _ties(part):
    return (part.tie_a, part.tie_b)


def tied(obj):
    """The parts that the ends of a tube are tied to."""
    return [t.part for t in _ties(obj.flow_part) if t.part is not None]


# ---- noting where the ends are

def capture(scene):
    """Tie every end that touches a part to that part, as everything is placed now."""
    if not scene.flow_net.follow:
        return
    tubes = [o for o in _tubes(scene) if not o.modifiers and o.data.polygons]
    if not tubes:
        return
    depsgraph = bpy.context.evaluated_depsgraph_get()
    parts = [o for o in model.network_parts(scene) if o.type == 'MESH' and o.data.polygons]
    shapes = {o: geometry.shape_of(o, depsgraph) for o in parts}
    reach, lines, found = scene.flow_net.touch_distance, {}, {}
    for obj in tubes:
        path, wide = geometry.tube(shapes[obj])
        total = float(geometry.path_lengths(path)[-1])
        lines[obj], ends = path, [None, None]
        for other in parts:
            if other == obj or not set(model.domains(obj)) & set(model.domains(other)) \
                    or any(c.target == b for a, b in ((obj, other), (other, obj)) for c in a.flow_part.cuts):
                continue
            for spot in geometry.contacts(shapes[obj], shapes[other], reach):
                t = geometry.project(path, spot)
                k = 0 if t < total / 2 else 1
                if min(t, total - t) < max(1.5 * wide, 0.1 * total):
                    away = other.flow_part.role in model.TUBES, float(np.linalg.norm(spot - path[-k]))
                    if ends[k] is None or away < ends[k][0]:
                        ends[k] = away, other
        found[obj] = [e and e[1] for e in ends]
    keep = {}
    for obj in tubes:       # an end that is still at its spot stays tied, even where the walls just miss
        keep[obj] = [None, None]
        if _line(obj) is not None:
            for k, (tie, end) in enumerate(zip(_ties(obj.flow_part), _ends(obj))):
                if tie.part in shapes and np.linalg.norm(spot_on(tie.part, tie.spot) - end) < reach:
                    keep[obj][k] = tie.part
    _state['busy'] = True
    try:
        for obj in tubes:
            _places[obj.name] = tuple(x for row in obj.matrix_world for x in row)
            _tie_shape(obj, lines[obj])
        for obj in tubes:
            for k, tie in enumerate(_ties(obj.flow_part)):
                host = found[obj][k] or keep[obj][k]
                if tie.part != host:
                    tie.part = host
                if host is not None:
                    local = host.matrix_world.inverted() @ Vector(lines[obj][-k])
                    if (Vector(tie.spot) - local).length > 1e-6:
                        tie.spot = local
    finally:
        _state['busy'] = False


def _tie_shape(obj, path):
    """Note the shape that a tube has now as the one to start from."""
    mesh, lines = obj.data, _line(obj)
    count = len(mesh.vertices)
    now = np.empty(count * 3, np.float32)
    mesh.vertices.foreach_get("co", now)
    rest = mesh.attributes.get(REST)
    if lines is not None and rest is not None and len(rest.data) == count and not np.any(mesh.get(SHIFT, (0,))):
        old = np.empty(count * 3, np.float32)
        rest.data.foreach_get("vector", old)
        if np.abs(old - now).max() < 1e-7:
            return          # nothing changed since
    if mesh.users > 1:
        obj.data = mesh = mesh.copy()
        rest = mesh.attributes.get(REST)
    if rest is None or len(rest.data) != count or rest.domain != 'POINT' or rest.data_type != 'FLOAT_VECTOR':
        if rest is not None:
            mesh.attributes.remove(rest)
        rest = mesh.attributes.new(REST, 'FLOAT_VECTOR', 'POINT')
    rest.data.foreach_set("vector", now)
    if lines is None or np.shape(lines[1]) != np.shape(path) or not _known(obj, path, lines[1]):
        inverse = np.array(obj.matrix_world.inverted())
        line = path @ inverse[:3, :3].T + inverse[:3, 3]
    else:
        line = lines[1]
    if ROUTE in mesh and np.any(mesh.get(SHIFT, (0,))):        # the points that it was built from come along
        mesh[ROUTE] = _moved(np.array(mesh[ROUTE][:]).reshape(-1, 3), np.array(mesh[SHIFT][:]).reshape(2, 3)).ravel().tolist()
    mesh[LINE], mesh[SHIFT] = line.ravel().tolist(), [0.0] * 6


def _known(obj, path, line):
    """Whether the line that was carried along still is the middle of the tube."""
    world = np.array(obj.matrix_world)
    return np.abs(line @ world[:3, :3].T + world[:3, 3] - path).max() < 1e-4


class still:
    """While active, no end follows anything."""

    def __enter__(self):
        self.old, _state['busy'] = _state['busy'], True

    def __exit__(self, *_):
        _state['busy'] = self.old


# ---- following

def follow(scene, moved=None, changed=None):
    """Bring the ends of tubes to where their parts are now. moved: names of the tubes to leave alone, as they were moved themselves.

    changed: names of what has another place or shape. Only tubes that hang on those are looked at, and on None all of them.
    """
    if _state['busy'] or not scene.flow_net.follow or changed is not None and not changed:
        return False
    _state['busy'], done = True, False
    try:
        hosts, tubes = {}, {}       # the tubes that hang on each part, and all of them
        for obj in _tubes(scene):
            if moved is None or obj.name not in moved:
                tubes[obj.name] = obj
                for part in {t.part for t in _ties(obj.flow_part)} - {None}:
                    hosts.setdefault(part.name, []).append(obj)
        todo = tubes if changed is None else {o.name: o for name in changed for o in (*hosts.get(name, ()), *([tubes[name]] if name in tubes else ()))}
        for _ in range(6):      # a tube can hang on another tube
            drawn = [o.name for o in todo.values() if not o.modifiers and _line(o) is not None and _reach(o)]
            done |= bool(drawn)
            todo = {o.name: o for name in drawn for o in hosts.get(name, ())}
            if not todo:
                break
    finally:
        _state['busy'] = False
    return done


def _edited(obj):
    """Whether the user changed the mesh of a tube since it was last drawn."""
    mesh, lines = obj.data, _line(obj)
    rest = mesh.attributes.get(REST)
    if lines is None or rest is None or len(rest.data) != len(mesh.vertices):
        return True
    old, now = (np.empty(len(rest.data) * 3, np.float32) for _ in range(2))
    rest.data.foreach_get("vector", old)
    mesh.vertices.foreach_get("co", now)
    if np.any(mesh.get(SHIFT, (0,))):
        old = _carry(old.reshape(-1, 3).astype(float), *lines).ravel()
    return bool(np.abs(old - now).max() > 1e-4 * max(float(np.ptp(now)), 1e-6))


def _reach(obj):
    mesh = obj.data
    rest_line, now = _line(obj)
    shift = np.array(mesh.get(SHIFT, (0.0,) * 6)[:]).reshape(2, 3)
    want, inverse = shift.copy(), obj.matrix_world.inverted()
    for k, tie in enumerate(_ties(obj.flow_part)):
        if tie.part is None or tie.part == obj:
            continue
        if tie.part.flow_part.role in model.TUBES and _mutual(obj, tie.part):
            continue        # end to end, so neither pulls the other
        goal = np.array(inverse @ Vector(spot_on(tie.part, tie.spot)))
        want[k] = goal - rest_line[-k]
    size = float(geometry.path_lengths(rest_line)[-1])
    if np.abs(want - shift).max() < 1e-6 * max(size, 1e-6):
        return False
    return _draw(obj, rest_line, want)


def _draw(obj, rest_line, want):
    """Draw a tube with its ends this far from where they were when it was tied."""
    mesh, size = obj.data, float(geometry.path_lengths(rest_line)[-1])
    line, rest = _moved(rest_line, want), mesh.attributes.get(REST)
    if rest is None or len(rest.data) != len(mesh.vertices) \
            or geometry.path_lengths(line)[-1] < 1e-3 * size:       # both ends in one place
        return False
    points = np.empty(len(rest.data) * 3, np.float32)
    rest.data.foreach_get("vector", points)
    points = _carry(points.reshape(-1, 3).astype(float), rest_line, line)
    mesh.vertices.foreach_set("co", points.astype(np.float32).ravel())
    mesh[SHIFT] = want.ravel().tolist()
    mesh.update()
    return True


def _mutual(a, b):
    return b in tied(a) and a in tied(b) and a.name < b.name


def move_end(obj, end, goal):
    """Take one end (0 or 1) of a tube to a place in the world, and untie it."""
    capture(bpy.context.scene)
    if _line(obj) is None:
        depsgraph = bpy.context.evaluated_depsgraph_get()
        _tie_shape(obj, geometry.tube(geometry.shape_of(obj, depsgraph))[0])
    tie = _ties(obj.flow_part)[end]
    tie.part = None
    rest = _line(obj)[0]
    want = np.zeros((2, 3))
    want[end] = np.array(obj.matrix_world.inverted() @ Vector(goal)) - rest[-end]
    _draw(obj, rest, want)


def thicken(obj, times):
    """Make a tube so many times thicker, around the same centre line."""
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    path = geometry.tube(geometry.shape_of(obj, bpy.context.evaluated_depsgraph_get()))[0]
    inverse, world = np.array(obj.matrix_world.inverted()), np.array(obj.matrix_world)
    points = np.empty(len(obj.data.vertices) * 3, np.float32)
    obj.data.vertices.foreach_get("co", points)
    points = points.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3]
    total = float(geometry.path_lengths(path)[-1])
    middle = np.array([geometry.along(path, np.array([geometry.project(path, p)]))[0] for p in points])
    way = _ways(path)[np.clip([int(round(geometry.project(path, p) / max(total, 1e-12) * (len(path) - 1)))
                               for p in points], 0, len(path) - 1)]
    off = points - middle
    ahead = (off * way).sum(1, keepdims=True) * way     # the length stays
    points = middle + ahead + (off - ahead) * times
    points = points @ inverse[:3, :3].T + inverse[:3, 3]
    obj.data.vertices.foreach_set("co", points.astype(np.float32).ravel())
    obj.data.update()
    if "flow_route_wide" in obj.data:
        obj.data["flow_route_wide"] *= times
    if obj.flow_part.diameter:
        obj.flow_part.diameter *= times


# ---- handlers

def _changes(depsgraph):
    """(names of what has another place or shape, names of the tubes among them that were moved or edited by hand) since this was asked last."""
    changed, moved = set(), set()
    for u in depsgraph.updates:
        if not (isinstance(u.id, bpy.types.Object) and u.id.type == 'MESH'
                and (u.is_updated_transform or u.is_updated_geometry)):
            continue
        obj = u.id.original
        if obj.flow_part.role == 'NONE':
            continue
        tube = obj.flow_part.role in model.TUBES
        place = tuple(x for row in obj.matrix_world for x in row)
        # Blender also reports parts that did not move, so compare.
        known = _places.get(obj.name)
        _places[obj.name] = place
        hand = tube and u.is_updated_geometry and _edited(obj)
        if known != place or hand or not tube and u.is_updated_geometry:
            changed.add(obj.name)
            if tube and (hand or known is not None):
                moved.add(obj.name)
    return changed, moved


@persistent
@timed("Cable ends on change")
def _on_change(scene, depsgraph):
    if _state['busy']:
        return
    changed, moved = _changes(depsgraph)
    if changed:
        follow(scene, moved, None if _state['all'] else changed)
        _state['all'] = False
        if not _state['timer'] and not bpy.app.background:
            _state['timer'] = True
            bpy.app.timers.register(_later, first_interval=0.1)


def _later():
    """Tie the ends again once the user has let go."""
    from . import live
    if bpy.context.mode != 'OBJECT' or live._held():
        return 0.1
    _state['timer'] = False
    try:
        capture(bpy.context.scene)
    except (ValueError, ReferenceError):
        pass            # a mesh without faces, or one that is gone
    return None


@persistent
@timed("Cable ends on frame")
def _on_frame(scene, depsgraph=None):
    """Only what is animated moves on a frame."""
    if _state['busy']:
        return
    changed = None if depsgraph is None or _state['all'] else _changes(depsgraph)[0]
    follow(scene, None, changed)
    _state['all'] = False


@persistent
def _on_undo(*_):
    _state['all'] = True


@persistent
def _on_load(*_):
    _state.update(busy=False, timer=False, all=True)
    _places.clear()


def _hooks():
    on = bpy.app.handlers
    return ((on.depsgraph_update_post, _on_change), (on.frame_change_post, _on_frame), (on.load_post, _on_load),
            (on.undo_post, _on_undo), (on.redo_post, _on_undo))


def start():
    for handlers, func in _hooks():
        handlers.append(func)


def stop():
    for handlers, func in _hooks():
        if func in handlers:
            handlers.remove(func)
    if bpy.app.timers.is_registered(_later):
        bpy.app.timers.unregister(_later)
    _on_load()
