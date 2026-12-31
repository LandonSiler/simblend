# SPDX-License-Identifier: GPL-3.0-or-later
"""Snap Builder: a piece that is moved lines up with the pieces near it, face to face, then edge to edge, then corner to corner.

While Blender's own move is under way nothing is touched, only shown. When the user lets go, the piece goes the last bit.
Faces come first. Two faces in line in a second direction bring edges together, in a third one corners.
"""
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import pace

MOVES = ('TRANSFORM_OT_', 'OBJECT_OT_duplicate_move', 'OBJECT_OT_duplicate_move_linked')
MOST = 3000             # corners of a mesh. A finer one counts with its box
WORDS = {1: "Face to face", 2: "Edge to edge", 3: "Corner to corner"}
now = {'on': False, 'names': set(), 'start': {}, 'rest': {}, 'shapes': {}, 'hint': None, 'said': None}


class Shape:
    """The flat faces of a mesh, in its own space."""

    def __init__(self, obj, depsgraph):
        seen = obj.evaluated_get(depsgraph)
        mesh = seen.to_mesh()
        try:
            if len(mesh.vertices) > MOST or not mesh.polygons:
                corners = np.array([tuple(c) for c in obj.bound_box])
                faces = [((0, 1, 2, 3)), (4, 7, 6, 5), (0, 4, 5, 1), (3, 2, 6, 7), (1, 5, 6, 2), (0, 3, 7, 4)]
                middle = corners.mean(0)
                rows = []
                for face in faces:
                    n = np.cross(corners[face[1]] - corners[face[0]], corners[face[2]] - corners[face[0]])
                    rows.append((n if n @ (corners[face[0]] - middle) > 0 else -n, face))
            else:
                corners = np.empty(len(mesh.vertices) * 3, np.float32)
                mesh.vertices.foreach_get("co", corners)
                corners = corners.reshape(-1, 3).astype(float)
                rows = [(np.array(p.normal), tuple(p.vertices)) for p in mesh.polygons]
        finally:
            seen.to_mesh_clear()
        size = max(float(np.ptp(corners, 0).max()), 1e-9)
        found = {}
        for n, face in rows:
            long = float(np.linalg.norm(n))
            if long > 1e-12:
                n = n / long
                found.setdefault((*np.round(n, 3) + 0.0, round(float(n @ corners[face[0]]) / size, 4)), [n, []])[1].append(face)
        self.corners, self.planes = corners, []
        for n, faces in found.values():
            edges = {}
            for face in faces:
                for a, b in zip(face, (*face[1:], face[0])):
                    key = min(a, b), max(a, b)
                    edges[key] = edges.get(key, 0) + 1
            rim = [e for e, count in edges.items() if count == 1] or list(edges)
            self.planes.append((n, np.array(sorted({i for e in rim for i in e})), np.array(rim)))
        self.edges = np.array(sorted({tuple(e) for _n, _i, rim in self.planes for e in map(tuple, rim)}), int).reshape(-1, 2)


class Placed:
    """A shape in the world, in meters."""

    def __init__(self, name, shape, matrix, unit):
        m = np.array(matrix)
        self.name, self.shape = name, shape
        self.at = (shape.corners @ m[:3, :3].T + m[:3, 3]) * unit
        turn = np.linalg.inv(m[:3, :3]).T if abs(np.linalg.det(m[:3, :3])) > 1e-15 else np.eye(3)
        n = np.array([p[0] for p in shape.planes]).reshape(-1, 3) @ turn.T
        self.normals = n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
        self.offsets = np.array([float(self.normals[k] @ self.at[p[1][0]]) for k, p in enumerate(shape.planes)])
        far = (self.at @ self.normals.T).max(0)
        self.outer = self.offsets > far - 1e-4          # not the inside of a tube, nor the inner side of a flange
        self.low, self.high = self.at.min(0), self.at.max(0)
        spots = [self.at[p[1]] for p in shape.planes]
        self.lows, self.highs = np.array([s.min(0) for s in spots]).reshape(-1, 3), np.array([s.max(0) for s in spots]).reshape(-1, 3)

    def rim(self, k, shift=0.0):
        return [(self.at[a] + shift, self.at[b] + shift) for a, b in self.shape.planes[k][2]]


class Ground:
    """The ground is one endless face."""
    name, outer, shape = "the ground", np.array([False]), None

    def __init__(self, level):
        self.normals, self.offsets = np.array([[0.0, 0.0, 1.0]]), np.array([level])
        self.low, self.high = np.array([-1e9, -1e9, level]), np.array([1e9, 1e9, level])
        self.lows, self.highs = self.low[None], self.high[None]

    def rim(self, _k, _shift=0.0):
        return []


def match(moved, others, reach, locked=()):
    """(how far to go in meters, [(piece, its face, other piece, its face)], whether single corners met) for pieces that move together. locked: directions that stay."""
    shift, used, steps, met, held = np.zeros(3), [np.asarray(v, float) for v in locked], [], set(), []

    def over(row, shift):
        """Whether two faces that touch lie on each other with more than an edge. row: low, high of one, low, high of the other, normal."""
        a, b, c, d, n = row
        return (np.minimum(b + shift, d) - np.maximum(a + shift, c))[np.abs(n) < 0.9].min() > 1e-4

    def free(v):
        for u in used:
            v = v - u * (v @ u)
        return v
    while len(used) < 3:
        best = None
        for a in moved:
            for b in others:
                if ((b.low - a.high - shift > reach) | (a.low + shift - b.high > reach)).any():
                    continue
                dots = a.normals @ b.normals.T
                for i, j in zip(*np.nonzero(np.abs(dots) > 0.99998)):
                    n, sign = a.normals[i], 1 if dots[i, j] > 0 else -1
                    touch = sign < 0
                    if touch and b.name in met or not touch and not (a.outer[i] and b.outer[j]):
                        continue
                    t = free(n)
                    k = float(t @ n)
                    if k < 0.25:
                        continue
                    gap = sign * b.offsets[j] - a.offsets[i] - float(n @ shift)
                    go = t * gap / k
                    far = float(np.linalg.norm(go))
                    if far > reach:
                        continue
                    apart = np.maximum(b.lows[j] - a.highs[i] - shift - go, a.lows[i] + shift + go - b.highs[j]).max()
                    if apart > reach or held and not all(over(row, shift + go) for row in held):        # what lies on something stays on it
                        continue
                    value = far + (0.0 if touch or far < 1e-6 else 0.35 * reach) + 0.1 * max(apart, 0.0)
                    if best is None or value < best[0] - 1e-9:
                        best = value, go, t / np.linalg.norm(t), (a, i, b, j), touch
        if best is None:
            break
        shift = shift + best[1]
        used.append(best[2])
        steps.append(best[3])
        if best[4]:
            met.add(best[3][2].name)
            for a in moved:
                for b in others:
                    for i, j in zip(*np.nonzero(a.normals @ b.normals.T < -0.99998)):
                        row = a.lows[i], a.highs[i], b.lows[j], b.highs[j], a.normals[i]
                        if abs(float(a.normals[i] @ shift) + a.offsets[i] + b.offsets[j]) < 1e-5 and over(row, shift):
                            held.append(row)
    corner = False
    if len(used) < 3 and len(steps) < 2:                # turned pieces have no faces that could lie flat on each other
        go = _corner(moved, others, shift, reach, used)
        if go is not None:
            shift, corner = shift + go, True
    return shift, steps, corner


def _corner(moved, others, shift, reach, used):
    """The way from the nearest corner to a corner or an edge of another piece, if it doesn't undo what lies in line already."""
    best = None

    def look(ways, extra=0.0):
        nonlocal best
        ways = ways.reshape(-1, 3)
        far = np.linalg.norm(ways, axis=1)
        good = far <= reach
        for u in used:
            good &= np.abs(ways @ u) < 1e-5
        if good.any():
            k = int(np.where(good, far, 1e9).argmin())
            if best is None or far[k] + extra < best[0]:
                best = far[k] + extra, ways[k]
    for a in moved:
        for b in others:
            if b.shape is None or max(len(a.at), len(b.at)) > 60 or ((b.low - a.high - shift > reach) | (a.low + shift - b.high > reach)).any():
                continue
            mine = a.at + shift
            look(b.at[None] - mine[:, None])
            for points, piece, sign in ((mine, b, 1), (b.at, a, -1)):
                start = piece.at[piece.shape.edges[:, 0]] + (0 if sign > 0 else shift)
                way = piece.at[piece.shape.edges[:, 1]] + (0 if sign > 0 else shift) - start
                part = np.clip(((points[:, None] - start[None]) * way[None]).sum(2) / np.maximum((way * way).sum(1), 1e-18)[None], 0, 1)
                look(sign * (start[None] + part[..., None] * way[None] - points[:, None]), 0.35 * reach)
    return None if best is None else best[1]


# ---- in the scene

def dragging():
    """Whether Blender moves, turns or resizes something with the mouse right now."""
    window = bpy.context.window_manager
    return any(op.bl_idname.startswith(MOVES) for w in (window.windows if window else ()) for op in w.modal_operators)


def _pieces(scene):
    from . import loads
    return [o for o in (*loads.members(scene), *loads.tanks(scene))]


def rest(scene):
    """Remember where the selected pieces are, for a move that is called off."""
    if not now['on']:
        some = bpy.context.selected_objects
        now['rest'] = {o.name: o.matrix_world.copy() for o in some[:300] if o.flow_load.use != 'NONE'} if scene.flow_loads.snap else {}


def follow(scene, depsgraph):
    """Something has changed. When it is a piece that is being moved, watch it."""
    names = {u.id.name for u in depsgraph.updates if isinstance(u.id, bpy.types.Object) and u.is_updated_transform and u.id.flow_load.use != 'NONE'}
    if not names or not dragging():
        return
    now['names'] |= names
    for name in names:
        if name not in now['start'] and name in scene.objects:
            now['start'][name] = now['rest'].get(name) or scene.objects[name].matrix_world.copy()
    if not now['on']:
        now.update(on=True, shapes={}, hint=None)
        if not bpy.app.timers.is_registered(_watch):
            bpy.app.timers.register(_watch, first_interval=0.02)


def _find(scene, objs):
    """What match() gives for these objects as they are now."""
    s, unit = scene.flow_loads, scene.unit_settings.scale_length or 1.0
    depsgraph, shapes = bpy.context.evaluated_depsgraph_get(), now['shapes']

    def placed(o):
        if o.name not in shapes:
            shapes[o.name] = Shape(o, depsgraph)
        return Placed(o.name, shapes[o.name], o.matrix_world, unit)
    moved = [placed(o) for o in objs if o.type == 'MESH' and o.data.vertices]
    moved = [m for m in moved if len(m.normals)]
    if not moved:
        return None
    low, high = np.min([m.low for m in moved], 0) - s.reach, np.max([m.high for m in moved], 0) + s.reach
    others = []
    for o in _pieces(scene):
        if o in objs or o.type != 'MESH' or not o.data.vertices or not o.visible_get():
            continue
        box = np.array([o.matrix_world @ Vector(c) for c in o.bound_box]) * unit
        if (box.min(0) < high).all() and (box.max(0) > low).all():
            one = placed(o)
            if len(one.normals):
                others.append(one)
    if s.ground:
        others.append(Ground(s.level * unit))
    locked = [np.eye(3)[k] for k in range(3) if any(o.lock_location[k] for o in objs)]
    return match(moved, others, s.reach, locked)


def settle(context, objs):
    """Bring these objects in line with what is near them. Returns whether anything moved."""
    context.view_layer.update()
    now['shapes'] = {}
    found = _find(context.scene, objs)
    now['shapes'] = {}
    return bool(found) and _go(context.scene, objs, found[0])


def _go(scene, objs, shift):
    if float(np.abs(shift).max()) < 1e-6:
        return False
    way = Vector(shift) / (scene.unit_settings.scale_length or 1.0)
    for o in objs:
        above = o.parent
        while above and above not in objs:
            above = above.parent
        if not above:                                   # else it comes along
            o.matrix_world = Matrix.Translation(way) @ o.matrix_world
    return True


def _off():
    now.update(on=False, names=set(), start={}, shapes={}, hint=None)
    _redraw()


def _redraw():
    window = bpy.context.window_manager
    for w in window.windows if window else ():
        for area in w.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


@pace.timed("Snap Builder")
def _watch():
    try:
        scene = bpy.context.scene
        if not now['on'] or scene is None or not scene.flow_loads.snap:
            _off()
            return None
        objs = [o for o in (scene.objects.get(n) for n in now['names']) if o]
        if dragging():
            at = time.perf_counter()
            found = _find(scene, objs) if objs else None
            hint = None
            if found and (found[1] or found[2]):
                shift, steps, corner = found
                some = [(a.rim(i, shift), b.rim(j)) for a, i, b, j in steps]
                flat = np.concatenate([a.at for a in {id(s[0]): s[0] for s in steps}.values()]).mean(0) + shift if steps else None
                hint = {'mine': [p for m, _o in some for e in m for p in e], 'other': [p for _m, o in some for e in o for p in e], 'at': flat,
                        'text': "Corner to corner" if corner else WORDS[len(steps)], 'to': ", ".join(dict.fromkeys(s[2].name for s in steps))}
            now['hint'] = hint
            _redraw()
            return min(max(0.04, 3 * (time.perf_counter() - at)), 0.4)
        moved = [o for o in objs if o.name not in now['start'] or any(abs(a - b) > 1e-7 for p, q in zip(o.matrix_world, now['start'][o.name]) for a, b in zip(p, q))]
        if moved and bpy.context.mode == 'OBJECT':      # else it was called off
            found = _find(scene, objs)
            if found and _go(scene, objs, found[0]):
                now['said'] = WORDS.get(len(found[1]), "Corner to corner")
                window = bpy.context.window or bpy.context.window_manager.windows[0]
                with bpy.context.temp_override(window=window):
                    bpy.context.view_layer.update()
                    bpy.ops.ed.undo_push(message="Snap Builder")
    except ReferenceError:
        pass
    _off()
    return None


# ---- what it shows

def _draw():
    import gpu
    from . import loads
    hint = now['hint']
    if not hint:
        return
    unit = bpy.context.scene.unit_settings.scale_length or 1.0
    gpu.state.blend_set('ALPHA')
    gpu.state.depth_test_set('NONE')
    shader = gpu.shader.from_builtin('POLYLINE_FLAT_COLOR')
    shader.bind()
    shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
    for points, color in ((hint['other'], (0.2, 0.67, 0.93)), (hint['mine'], (0.98, 0.42, 0.72))):
        if points:
            spots = np.array(points) / unit
            for wide, glow in ((9.0, 0.22), (2.6, 1.0)):
                shader.uniform_float("lineWidth", wide * bpy.context.preferences.system.ui_scale)
                loads._batch('LINES', spots, np.tile((*color, glow), (len(spots), 1))).draw(shader)
    gpu.state.blend_set('NONE')


def _label():
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    from . import guide, holo
    from .canvas import Canvas
    hint = now['hint']
    if not hint or hint['at'] is None:
        return
    context = bpy.context
    unit, ui = context.scene.unit_settings.scale_length or 1.0, context.preferences.system.ui_scale
    at = location_3d_to_region_2d(context.region, context.region_data, Vector(hint['at']) / unit)
    if at is None:
        return
    pen = Canvas(ui)
    line = f"Lines up with {hint['to']}" if hint['to'] else ""
    wide = max(pen.wide(hint['text'], 12 * ui, 0, True), pen.wide(line, 9.5 * ui)) + 32 * ui
    x, y = min(max(at.x - wide / 2, 8 * ui), max(context.region.width - wide - 8 * ui, 8 * ui)), min(max(at.y + 34 * ui, 8 * ui), max(context.region.height - 60 * ui, 8 * ui))
    holo.panel(pen, x, y, x + wide, y + 46 * ui, guide.CYAN, ui, 0.4, 9, deep=False)
    pen.text(x + 16 * ui, y + 26 * ui, hint['text'], 12 * ui, (*guide.INK, 1), True)
    pen.text(x + 16 * ui, y + 11 * ui, line, 9.5 * ui, (*guide.SOFT, 1))
    pen.draw(1.3)


_handles = []


def start():
    if not bpy.app.background:
        _handles.append(bpy.types.SpaceView3D.draw_handler_add(_draw, (), 'WINDOW', 'POST_VIEW'))
        _handles.append(bpy.types.SpaceView3D.draw_handler_add(_label, (), 'WINDOW', 'POST_PIXEL'))


def stop():
    if bpy.app.timers.is_registered(_watch):
        bpy.app.timers.unregister(_watch)
    for handle in _handles:
        bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
    _handles.clear()
    now.update(on=False, names=set(), start={}, rest={}, shapes={}, hint=None)
