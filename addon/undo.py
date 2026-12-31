# SPDX-License-Identifier: GPL-3.0-or-later
"""Keeps links between parts sound through Undo and Redo.

Live simulation, mending of cables and the nodes write some links from a timer, which makes no undo step of its own. When Blender goes back a step, it
leaves everything alone that is the same in both steps, and so it also leaves a link of ours to a part that the step takes away. The next time it
follows that link, it crashes. So all links are taken out before the step, and put back after it, where both ends are still there.
"""
import bpy
from bpy.app.handlers import persistent

MARK = 'flow_untied'
_plans, _held, _state = {}, [], {'step': False, 'nodes': False}


def _plan(kind):
    """(links to data, groups, lists) among our own properties of a type, leaving out groups that hold no link."""
    key = kind.identifier
    if key in _plans:
        return _plans[key]
    _plans[key] = plan = ([], [], [])
    for p in kind.properties:
        if not p.is_runtime or p.type not in {'POINTER', 'COLLECTION'}:
            continue
        inner = p.fixed_type
        if p.type == 'POINTER' and _is(inner, 'ID'):
            plan[0].append(p.identifier)
        elif _is(inner, 'PropertyGroup') and any(_plan(inner)):
            plan[1 if p.type == 'POINTER' else 2].append(p.identifier)
    return plan


def _is(kind, name):
    while kind:
        if kind.identifier == name:
            return True
        kind = kind.base
    return False


def _links(thing, kind=None, path=()):
    """[(path to the group, name of the property, what it points to)]"""
    direct, groups, rows = _plan(kind or thing.bl_rna)
    for name in direct:
        target = getattr(thing, name)
        if target is not None:
            yield path, name, target
    for name in groups:
        yield from _links(getattr(thing, name), None, (*path, name))
    for name in rows:
        for k, row in enumerate(getattr(thing, name)):
            yield from _links(row, None, (*path, name, k))


def _owners():
    """[(where it is kept, the data)] of everything that can hold a link of ours."""
    data = bpy.data
    return [(pool, thing) for pool in ("objects", "scenes") for thing in getattr(data, pool)] + [
        ("node_groups", tree) for tree in data.node_groups if tree.bl_idname.startswith("Flow")]


def _at(thing, path):
    for step in path:
        thing = thing[step] if isinstance(step, int) else getattr(thing, step)
    return thing


@persistent
def untie(*_):
    from . import nodes
    tie()       # nothing is left from a step that did not happen
    _state['step'], _state['nodes'] = True, nodes._state['busy']
    nodes._state['busy'] = True         # Blender updates the trees within the step, and they would add the links that they miss
    bpy.app.timers.register(tie, first_interval=0.0)    # no timer runs before the step is over, and with some faults nothing else tells of its end
    for pool, owner in _owners():
        if owner.library:
            continue
        found = [(path, name, _where(target), target.session_uid) for path, name, target in _links(owner)]
        if pool == "node_groups":
            found += [(("nodes", k, *path), name, _where(target), target.session_uid) for k, node in enumerate(owner.nodes) if node.bl_idname.startswith("Flow")
                      for path, name, target in _links(node)]
        if not found:
            continue
        for path, name, _pool, _uid in found:
            _at(owner, path).property_unset(name)
        owner[MARK] = True          # still there afterwards when Blender has left it as it is
        _held.append((pool, owner.session_uid, found))


def _where(target):
    return "objects" if isinstance(target, bpy.types.Object) else "texts" if isinstance(target, bpy.types.Text) else "node_groups"


@persistent
def tie(*_):
    from . import bench_make, nodes
    if not _state['step']:
        return
    _state['step'], nodes._state['busy'] = False, _state['nodes']
    now = {pool: {thing.session_uid: thing for thing in getattr(bpy.data, pool)} for pool in ("objects", "scenes", "node_groups", "texts")}
    rows, _held[:] = list(_held), []
    busy, bench_make._busy[0] = bench_make._busy[0], True
    try:
        with nodes.quiet():
            for pool, uid, found in rows:
                owner = now[pool].get(uid)
                if owner is None or MARK not in owner:      # gone, or read from the step with its links
                    continue
                del owner[MARK]
                for path, name, kept, target in found:
                    target = now[kept].get(target)
                    if target is not None:
                        try:
                            setattr(_at(owner, path), name, target)
                        except (IndexError, KeyError, AttributeError):
                            pass
    finally:
        bench_make._busy[0] = busy
    for pool in ("objects", "scenes", "node_groups"):       # a step that was made in between
        for thing in now[pool].values():
            if MARK in thing and not thing.library:
                del thing[MARK]
    nodes.schedule()


def _hooks():
    on = bpy.app.handlers
    return (on.undo_pre, untie), (on.redo_pre, untie), (on.undo_post, tie), (on.redo_post, tie)


def start():
    _plans.clear()
    for row, item in _hooks():
        row.insert(0, item) if item is tie else row.append(item)


def stop():
    tie()
    if bpy.app.timers.is_registered(tie):
        bpy.app.timers.unregister(tie)
    for row, item in _hooks():
        if item in row:
            row.remove(item)
