# SPDX-License-Identifier: GPL-3.0-or-later
"""Tells what is in the scene: every object with its place and size, its corners, and how pieces lie to each other. Reads only."""
import math

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

MOST = 150              # objects in one answer
MOST_PAIRS = 400        # neighbors that are measured in one answer
MOST_POINTS = 64        # corners of one mesh. One with more is given by the corners of its box
MOST_FACES = 60000      # a mesh with more is measured by its box
TOUCH = 1e-4            # closer than this counts as touching, in meters
SOLID = {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'}


def _r(values, digits=4):
    return [round(float(v), digits) + 0.0 for v in values]


def _unit(scene):
    return scene.unit_settings.scale_length or 1.0


def _box(obj, unit):
    """The eight corners of its box, in the world and in meters."""
    if obj.type not in SOLID:
        return None
    return np.array([obj.matrix_world @ Vector(c) for c in obj.bound_box]) * unit


def _on_bench(obj):
    return bool(obj.flow_bench.kind)


def _objects(scene):
    """What the user sees, without the many small parts on the breadboard."""
    return [o for o in scene.objects if o.visible_get() and not _on_bench(o)]


def _role(obj):
    """What it is in SimBlend, or nothing."""
    if obj.type == 'MESH' and obj.flow_part.role != 'NONE':
        return obj.flow_part.role
    use = obj.flow_load.use
    if use == 'NONE':
        return None
    word = {'AUTO': "structure", 'BEAM': "structure, beam", 'PLATE': "structure, slab", 'WEIGHT': "weight", 'SUPPORT': "support", 'PUSH': "push"}.get(use, use.lower())
    return word if use in {'WEIGHT', 'PUSH', 'SUPPORT'} else f"{word}, {obj.flow_load.material}"


def _turn(obj):
    turn = [math.degrees(v) for v in obj.matrix_world.to_euler()]
    return _r(turn, 2) if any(abs(v) > 0.005 for v in turn) else None


def _row(obj, unit):
    row = {'name': obj.name}
    if obj.type != 'MESH':
        row['type'] = obj.type
    role = _role(obj)
    if role:
        row['is'] = role
    box = _box(obj, unit)
    if box is None:
        row['at'] = _r(obj.matrix_world.translation * unit)
    else:
        low, high = np.array(obj.bound_box).min(0), np.array(obj.bound_box).max(0)
        row['at'] = _r((box.min(0) + box.max(0)) / 2)
        row['size'] = _r((high - low) * np.abs(np.array(obj.matrix_world.to_scale())) * unit)
    turn = _turn(obj)
    if turn:
        row['turn'] = turn
    if obj.select_get():
        row['selected'] = True
    return row


def overview(scene=None, find="", start=0):
    """Everything in a few words each. at: the middle, size: along its own axes, turn: degrees about X, Y and Z. In meters, Z is up."""
    scene = scene or bpy.context.scene
    unit, words = _unit(scene), find.lower().split()
    some = [o for o in _objects(scene) if all(w in f"{o.name} {o.type} {_role(o) or ''}".lower() for w in words)]
    out = {'units': "m, degrees. at is the middle, size runs along its own axes", 'count': len(some),
           'objects': [_row(o, unit) for o in some[start:start + MOST]]}
    if len(some) > start + MOST:
        out['more'] = f"Go on with start {start + MOST}, or use find"
    active = bpy.context.view_layer.objects.active
    if active and active.select_get():
        out['active'] = active.name
    hidden = sum(not o.visible_get() for o in scene.objects)
    if hidden:
        out['hidden'] = hidden
    plugs = sum(_on_bench(o) for o in scene.objects)
    if plugs:
        out['on_the_breadboard'] = f"{plugs} objects, which read tells about"
    return out


def missing(scene, names):
    import difflib
    have, out = [o.name for o in scene.objects], []
    for name in names:
        if name not in have:
            near = difflib.get_close_matches(name, have, 3, 0.4)
            out.append(f"There is no object {name!r}" + (f". Did you mean {', '.join(near)}?" if near else ""))
    return out


def details(names, scene=None):
    """All about some objects: where they begin and end, their corners in the world, materials, modifiers and parent."""
    scene = scene or bpy.context.scene
    unit, out = _unit(scene), []
    graph = bpy.context.evaluated_depsgraph_get()
    for name in names:
        obj = scene.objects[name]
        row = _row(obj, unit)
        row['origin'] = _r(obj.matrix_world.translation * unit)
        if any(abs(v - 1) > 1e-5 for v in obj.matrix_world.to_scale()):
            row['scale'] = _r(obj.matrix_world.to_scale())
        box = _box(obj, unit)
        if box is not None:
            row['from'], row['to'] = _r(box.min(0)), _r(box.max(0))
        if obj.type in SOLID:
            points, faces = _mesh(obj, graph, unit)
            row['vertices'], row['faces'] = len(points), len(faces)
            if 0 < len(points) <= MOST_POINTS:
                row['corners'] = [_r(p) for p in points]
            elif box is not None:
                row['corners_of_box'] = [_r(p) for p in box]
        if obj.parent:
            row['parent'] = obj.parent.name
        kids = [o.name for o in obj.children][:20]
        if kids:
            row['children'] = kids
        if obj.modifiers:
            row['modifiers'] = [f"{m.name} ({m.type})" for m in obj.modifiers]
        stuff = [s.material.name for s in obj.material_slots if s.material]
        if stuff:
            row['materials'] = stuff[:8]
        groups = [c.name for c in obj.users_collection if c != scene.collection]
        if groups:
            row['collections'] = groups
        if not obj.visible_get():
            row['hidden'] = True
        out.append(row)
    return {'units': "m, degrees", 'objects': out}


def _mesh(obj, graph, unit):
    """(points in the world, triangles) with modifiers."""
    solid = obj.evaluated_get(graph)
    mesh = solid.to_mesh()
    if mesh is None:
        return np.zeros((0, 3)), np.zeros((0, 3), int)
    try:
        spots = np.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get('co', spots)
        mesh.calc_loop_triangles()
        tris = np.empty(len(mesh.loop_triangles) * 3, int)
        mesh.loop_triangles.foreach_get('vertices', tris)
    finally:
        solid.to_mesh_clear()
    turn = np.array(obj.matrix_world)
    return (spots.reshape(-1, 3) @ turn[:3, :3].T + turn[:3, 3]) * unit, tris.reshape(-1, 3)


_SIDES = np.array([(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6), (0, 4, 5), (0, 5, 1), (1, 5, 6), (1, 6, 2), (2, 6, 7), (2, 7, 3), (3, 7, 4), (3, 4, 0)])


class _Body:
    """An object, ready to be measured."""

    def __init__(self, obj, graph, unit):
        self.name, self.box = obj.name, _box(obj, unit)
        self.low, self.high = self.box.min(0), self.box.max(0)
        self.axes = np.array(obj.matrix_world.to_3x3().normalized().transposed())
        self.points, self.tris = np.zeros((0, 3)), ()
        self.rough = obj.type == 'MESH' and len(obj.data.polygons) > MOST_FACES
        if not self.rough:
            self.points, self.tris = _mesh(obj, graph, unit)
        if not len(self.tris) or len(self.tris) > 2 * MOST_FACES:
            self.points, self.tris, self.rough = self.box, _SIDES, True
        self._tree = None

    @property
    def tree(self):
        if self._tree is None:
            self._tree = BVHTree.FromPolygons([tuple(p) for p in self.points.tolist()], self.tris.tolist(), epsilon=0.0)
        return self._tree


def _deep(a, b):
    """(how deep two things are in each other, along which direction), or a depth of 0 or less when a flat gap divides them."""
    ways = [*a.axes, *b.axes] + [np.cross(x, y) for x in a.axes for y in b.axes]
    best = None
    for way in ways:
        size = np.linalg.norm(way)
        if size < 1e-6:
            continue
        way = way / size
        one, two = a.points @ way, b.points @ way
        for depth, sign in ((one.max() - two.min(), 1), (two.max() - one.min(), -1)):
            if best is None or depth < best[0] - 1e-9:
                best = float(depth), way * sign
    return best


def _apart(a, b):
    """(distance, from where, to where) of the closest points that are found, by going back and forth between the two."""
    middle = np.clip((np.maximum(a.low, b.low) + np.minimum(a.high, b.high)) / 2, a.low, a.high)
    seeds = [middle]
    for one, two in ((a, b), (b, a)):
        away = np.linalg.norm(np.maximum(np.maximum(two.low - one.points, one.points - two.high), 0), axis=1)
        seeds += list(one.points[np.argsort(away, kind='stable')[:24]])
    best = None
    for seed in seeds:
        at, old = Vector(seed), None
        for _ in range(60):
            on_a = a.tree.find_nearest(at)[0]
            on_b = b.tree.find_nearest(on_a)[0]
            far = (on_b - on_a).length
            at = on_b
            if old is not None and old - far < 1e-7:
                break
            old = far
        if best is None or far < best[0]:
            best = far, on_a.copy(), on_b.copy()
        if best[0] < 1e-7:
            break
    return best


def between(a, b):
    """How two bodies lie to each other."""
    row = {'a': a.name, 'b': b.name}
    depth, way = _deep(a, b)
    if depth > TOUCH and a.tree.overlap(b.tree):
        row.update(state="overlap", deep_mm=round(depth * 1000, 2))
    else:
        far, one, two = _apart(a, b)
        if far <= TOUCH:
            row['state'] = "touch"
        elif depth > TOUCH and all((b.low <= a.low) & (b.high >= a.high)) or all((a.low <= b.low) & (a.high >= b.high)):
            row.update(state="one is inside the other", gap_mm=round(far * 1000, 2))
        else:
            row.update(state="gap", gap_mm=round(far * 1000, 2))
        if row['state'] == "gap":
            way = np.array(two - one) / far
    if row['state'] != "touch":
        row['way'] = _r(way, 2)
    if a.rough or b.rough:
        row['rough'] = True
    return row


def neighbors(names=None, reach=0.05, scene=None):
    """What touches, overlaps or stands closer than reach (meters) to what. names: only pairs with one of these, or all that is in the scene."""
    scene = scene or bpy.context.scene
    unit, graph = _unit(scene), bpy.context.evaluated_depsgraph_get()
    some = [o for o in _objects(scene) if o.type in SOLID]
    chosen = set(names or ())
    some += [scene.objects[n] for n in chosen if scene.objects[n] not in some and scene.objects[n].type in SOLID]
    out, bodies = {'units': "mm. way points from a to b", 'closer_than_m': reach, 'pairs': []}, {}
    if len(some) < 2:
        return out
    boxes = np.array([(b.min(0), b.max(0)) for b in (_box(o, unit) for o in some)])
    order = np.argsort(boxes[:, 0, 0], kind='stable')
    pairs = []
    for k, i in enumerate(order):
        for j in order[k + 1:]:
            if boxes[j, 0, 0] > boxes[i, 1, 0] + reach:
                break
            if (boxes[j, 0] <= boxes[i, 1] + reach).all() and (boxes[i, 0] <= boxes[j, 1] + reach).all() \
                    and (not chosen or some[i].name in chosen or some[j].name in chosen):
                pairs.append((min(i, j), max(i, j)))
        if len(pairs) > MOST_PAIRS * 4:
            break
    pairs.sort()

    def body(i):
        if i not in bodies:
            bodies[i] = _Body(some[i], graph, unit)
        return bodies[i]
    near = set()
    for i, j in pairs[:MOST_PAIRS]:
        row = between(body(i), body(j))
        if row.get('gap_mm', 0) <= reach * 1000:
            out['pairs'].append(row)
            near |= {some[i].name, some[j].name}
    if len(pairs) > MOST_PAIRS:
        out['more'] = "Too many neighbors to measure at once. Name the objects that matter"
    alone = [o.name for o in some if o.name not in near and (not chosen or o.name in chosen)] if len(pairs) <= MOST_PAIRS else []
    if alone:
        out['nothing_near'] = alone[:40]
    return out


def look(names=None, find="", start=0, near=None, scene=None):
    """One door for all of it: an overview, details of the named objects, and with near (meters) what lies that close to what."""
    scene = scene or bpy.context.scene
    out = {} if near is not None and not names else details(names, scene) if names else overview(scene, find, start)
    if near is not None:
        out['near'] = neighbors(names, near, scene)
    return out
