# SPDX-License-Identifier: GPL-3.0-or-later
"""Cables and pipes that find a new end when the part between them is deleted.

After every change the wires of the node editor are remembered. When a part is gone, whatever fed
it is joined to whatever it fed: a cable is drawn on to the end of the next one, or to the next
part. Where that is not clear, such as for a part at the end of a way, nothing is touched.
"""
import bpy
import numpy as np
from bpy.app.handlers import persistent
from mathutils import Vector

from . import anchor, geometry, model, stepdown

_known = {}         # {scene: {id of a part: _Row}}


class _Row:
    def __init__(self, obj, role):
        self.obj, self.role, self.domains = obj, role, set(model.domains(obj))
        self.feeds, self.fed = [], []       # [(id of the other part, side of it)]
        self.ends = {}                      # {id of a tube that ends here: (which end, where)}


def _id(obj):
    return getattr(obj, 'session_uid', 0) or obj.name


def remember(scene):
    """Note how the parts hang together now."""
    from . import nodes
    tree, rows = scene.flow_net.tree, {}
    if tree is None or not scene.flow_net.mend:
        _known.pop(scene.name, None)
        return
    for node in tree.nodes:
        if getattr(node, 'part', None):
            rows[_id(node.part)] = _Row(node.part, node.role)
    for _link, start, end in nodes._wires(tree):
        if start.node.part and end.node.part and end.identifier not in {'COIL', 'POWER'}:
            a, b = _id(start.node.part), _id(end.node.part)
            rows[a].fed.append((b, nodes._end(end)))
            rows[b].feeds.append((a, nodes._end(start)))
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for key, row in rows.items():
        if row.role in model.TUBES:
            continue
        for other in {k for k, _side in row.feeds + row.fed if rows[k].role in model.TUBES}:
            try:
                shape = geometry.shape_of(row.obj, depsgraph)
                path, across = geometry.tube(geometry.shape_of(rows[other].obj, depsgraph))
            except ValueError:
                continue        # a mesh without faces
            gaps = [shape.tree.find_nearest(Vector(path[k]))[3] for k in (0, -1)]
            end = 0 if gaps[0] < gaps[1] else 1
            if gaps[end] < 2 * across + scene.flow_net.touch_distance or shape.closed and shape.inside(path[-end]):
                row.ends[other] = end, path[-end]
    _known[scene.name] = rows


def mend(scene):
    """Join what parts that are gone have left open. Returns [(name of the part, what was joined)]."""
    rows = _known.get(scene.name)
    if not rows or not scene.flow_net.mend or bpy.context.mode != 'OBJECT':
        return []
    alive = {_id(o): o for o in model.network_parts(scene)}
    gone, done = {key for key in rows if key not in alive}, []
    if not gone:
        return []
    _known.pop(scene.name)
    left = set(gone)
    while left:         # parts that were deleted together and hung together count as one
        group, todo = set(), [left.pop()]
        while todo:
            key = todo.pop()
            group.add(key)
            near = [k for k, _side in rows[key].feeds + rows[key].fed if k in left]
            left -= set(near)
            todo += near
        if all(rows[k].role in model.TUBES for k in group):
            continue        # the cable itself was deleted, so the gap is wanted
        feeds, fed = _around(rows, group, alive, 'feeds'), _around(rows, group, alive, 'fed')
        joined = _join(scene, feeds, fed)
        done += [(rows[k].role, *pair) for k in group if rows[k].role not in model.TUBES for pair in joined]
    return done


def _around(rows, group, alive, which):
    """[(part, side of it, (which end of it, where) or None)] beside a group, each once."""
    out = {}
    for key in group:
        for other, side in getattr(rows[key], which):
            if other in alive and other not in group:
                out.setdefault(other, (alive[other], side, rows[key].ends.get(other)))
    return list(out.values())


def _join(scene, feeds, fed):
    both = {f[0] for f in feeds} & {f[0] for f in fed}
    feeds, fed = ([f for f in side if f[0] not in both] for side in (feeds, fed))
    if not feeds or not fed:
        return []
    done, pairs = [], []
    for one in feeds:
        for two in fed:
            if not set(model.domains(one[0])) & set(model.domains(two[0])):
                continue
            tubes = [x for x in (one, two) if x[0].flow_part.role in model.TUBES and x[2]]
            if not tubes:
                continue        # two machines side by side need a cable of their own
            if len(tubes) == 2:
                # The first one goes on to where the second begins, and the rest follow to the same place.
                goal = fed[0][2][1] if fed[0][2] else two[2][1]
                for obj, _side, (end, _place) in tubes:
                    _bring(obj, end, goal)
            else:
                obj, _side, (end, place) = tubes[0]
                other = two[0] if tubes[0] is one else one[0]
                _bring(obj, end, _wall(other, place))
            pairs.append((one, two))
            done.append((one[0].name, two[0].name))
    if not pairs:
        return []
    bpy.context.view_layer.update()
    from . import nodes
    with nodes.quiet():
        for one, two in pairs:
            nodes.uncut(one[0], two[0])
        stepdown._settle(bpy.context, scene.flow_net, {}, [
            (one[0], two[0], one[1]) if one[0].flow_part.role not in model.TUBES else (two[0], one[0], two[1])
            for one, two in pairs])
    return done


def _bring(obj, end, goal):
    """Take an end of a tube to a place."""
    path = geometry.tube(geometry.shape_of(obj, bpy.context.evaluated_depsgraph_get()))[0]
    if np.linalg.norm(path[-end] - goal) > 1e-4:
        anchor.move_end(obj, end, goal)
        bpy.context.view_layer.update()


def _wall(obj, place):
    """The spot on a part that is nearest to a place."""
    shape = geometry.shape_of(obj, bpy.context.evaluated_depsgraph_get())
    hit = shape.tree.find_nearest(Vector(place))[0]
    return np.array(hit) if hit else np.array(shape.centre)


@persistent
def _forget(*_):
    _known.clear()


def start():
    for handlers in (bpy.app.handlers.undo_post, bpy.app.handlers.load_post):
        handlers.append(_forget)


def stop():
    for handlers in (bpy.app.handlers.undo_post, bpy.app.handlers.load_post):
        if _forget in handlers:
            handlers.remove(_forget)
    _forget()
