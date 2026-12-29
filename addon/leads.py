# SPDX-License-Identifier: GPL-3.0-or-later
"""Wires from the breadboard to parts outside of it, and what sensors watch there.

Both views show one simulation. A Wire to 3D Part (kind TERMINAL) stands in a strip of the breadboard, and
obj.flow_bench.out is the part that its other end goes to. The model grows and shrinks as that part moves.
"""
import bpy
import numpy as np
from bpy.app.handlers import persistent
from mathutils import Vector

from . import bench, components, model
from .pace import timed

SUITS = {'LEVEL': ('TANK',), 'PH': ('TANK',), 'PROBE': ('TANK',), 'SALT': ('TANK',), 'FLOW': ('PIPE', 'PUMP', 'VALVE'), 'PRESSURE': ('TANK', 'PIPE', 'PUMP')}     # what a sensor picks by itself
SIDES = (('AUTO', "Best Fit", "The coil or gate of a part that has one, otherwise its In side"),
         ('IN', "In", "The input side"), ('OUT', "Out", "The output side"),
         ('COIL', "Coil or Gate", "The coil of a relay, or the base or gate of a transistor"))


def goes_to(obj):
    """The part outside of the breadboard that a wire leads to, or None."""
    target = obj.flow_bench.out if obj.flow_bench.kind == 'TERMINAL' else None
    return target if target and target.users_scene and fits(target) else None


def fits(obj):
    """Whether a wire from the breadboard can go to an object."""
    return obj.type == 'MESH' and not obj.flow_bench.kind and 'ELECTRIC' in model.domains(obj)


def end_of(target, wanted='AUTO'):
    """Which side of a part a wire joins, as the ends of links say it."""
    role = target.flow_part.role
    if role not in model.TWO_SIDED or role == 'PUMP':
        return 'AUTO'
    if wanted == 'COIL' and role not in model.COILED:
        wanted = 'AUTO'
    return wanted if wanted != 'AUTO' else 'COIL' if role in model.COILED else 'IN'


def spot_on(target, end, near):
    """The place in the world where a wire meets a part. near: where the wire comes from."""
    world = target.matrix_world
    corners = np.array([world @ Vector(c) for c in target.bound_box])
    middle, near = corners.mean(0), np.array(near, float)
    role, goal = target.flow_part.role, near
    if role in model.TUBES:
        from . import anchor
        line = anchor._line(target)
        if line is not None:
            ends = [np.array(world @ Vector(line[1][k])) for k in (0, -1)]
            ties = target.flow_part.tie_a, target.flow_part.tie_b
            free = [e for e, tie in zip(ends, ties) if tie.part is None] or ends
            return min(free, key=lambda e: np.linalg.norm(e - near))
    elif end in {'IN', 'OUT'}:
        if role in model.AXIAL:
            way = np.array((world.to_3x3() @ Vector(model.AXES[target.flow_part.axis])).normalized())
        else:
            way = np.array(world.to_3x3().col[int(np.argmax(target.dimensions))].normalized())
        goal = middle + way * (1 if end == 'OUT' else -1) * float(np.linalg.norm(corners - middle, axis=1).max())
    elif end == 'COIL':
        goal = middle + (0, 0, float(np.ptp(corners[:, 2])))
    try:
        found, place, _normal, _face = target.closest_point_on_mesh(world.inverted() @ Vector(goal))
    except (RuntimeError, ValueError):
        found = False
    return np.array(world @ place) if found else middle


def path(obj):
    """Points along the wire, in steps from the leg in the breadboard. Two short ones while it leads nowhere."""
    from .bench_make import TOP
    b, start = obj.flow_bench, np.array((0.0, 0.0, TOP + 2.2))
    target = goes_to(obj) if isinstance(obj, bpy.types.Object) else None
    if target is None:
        return None
    base = bench.root_of(obj)
    here = base @ Vector((b.x * bench.STEP, b.y * bench.STEP, start[2] * bench.STEP))
    there = base.inverted() @ Vector(spot_on(target, end_of(target, b.out_side), here))
    goal = np.array(there) / bench.STEP - (b.x, b.y, 0)
    far = float(np.linalg.norm(goal - start))
    t = np.linspace(0, 1, 17)[:, None]
    # Up out of the screw, then over to the part
    lift = np.array((0, 0, min(0.35 * far, 30.0) + 1.5))
    return (1 - t) ** 3 * start + 3 * (1 - t) ** 2 * t * (start + lift) + 3 * (1 - t) * t ** 2 * (goal + lift) + t ** 3 * goal


def join(sim, owners):
    """Add the joints of the wires that lead out of the breadboard. Returns the names of those wires."""
    electric, out = sim.parts['ELECTRIC'], set()
    for obj in owners:
        if obj.flow_bench.kind != 'TERMINAL':
            continue
        target = goes_to(obj)
        if target is None or target.name not in electric:
            sim.notes.append(f"{obj.name} leads to no part yet. Choose one in its settings")
            continue
        one, two = electric[obj.name], electric[target.name]
        end, b = end_of(target, obj.flow_bench.out_side), obj.flow_bench
        place = spot_on(target, end, bench.spot_at(bench.root_of(obj), b.x, b.y))
        k = one.spot(place, bench.OUT)
        sim.joints['ELECTRIC'].append((one, k, two, two.spot(place, end)))
        out.add(obj.name)
    return out


# ---- sensors that watch the fluid

def reads(kind, obj):
    """Whether a kind of sensor can look at an object."""
    role = obj.flow_part.role
    return obj.type == 'MESH' and role in model.FLUID and (kind == 'PRESSURE' or (role == 'TANK') == (kind not in {'FLOW'}))


def watched(sim, obj):
    """The fluid part that a sensor looks at: the chosen one, or the closest that suits it."""
    s, parts = obj.flow_part, sim.parts['FLUID']
    if s.watch:
        return parts.get(s.watch.name) if reads(s.sensor_type, s.watch) else None
    here = np.array(obj.matrix_world.translation)
    rows = [p for p in parts.values() if p.role in SUITS[s.sensor_type]]
    return min(rows, key=lambda p: float(np.linalg.norm(p.shape.centre - here)), default=None)


def _tastes(sim, part, kind):
    """What a probe in a tank finds. Water without any chemistry is pure and as warm as the room."""
    most, engine, value = components.CHEMICAL[kind], getattr(sim, 'engine', None), {'PH': 7.0, 'PROBE': 20.0, 'SALT': 0.0}[kind]
    if engine and sim.conc is not None:
        if getattr(engine, 'core', False):
            cell = part.nodes[0]
            value = engine.conductivity(cell) if kind == 'SALT' else float(sim.conc[cell, engine.at['~pH' if kind == 'PH' else '~C']])
        elif kind == 'PH':
            value = engine.report([part])[0][0]
            value = 7.0 if value != value else value
        elif kind == 'PROBE':
            value = float(sim.scene.flow_aqua_water_temp)
    elif kind == 'PROBE':
        value = float(part.obj.flow_part.celsius)
    return min(max(value / most, 0.0), 1.0), value


def look(sim, head=None, q=None):
    """Note what every sensor in the fluid sees: {name: (share of its range, value)}. Without head, before anything flows."""
    for obj in sim.watchers:
        part, s = watched(sim, obj), obj.flow_part
        if part is None:
            sim.sees[obj.name] = 0.0, 0.0
            continue
        if s.sensor_type == 'LEVEL':
            value = 100 * part.volume / part.capacity
            sim.sees[obj.name] = value / 100, value
            continue
        if s.sensor_type in components.CHEMICAL:
            sim.sees[obj.name] = _tastes(sim, part, s.sensor_type)
            continue
        if head is None:
            sim.sees.setdefault(obj.name, (0.0, 0.0))
            continue
        if s.sensor_type == 'FLOW':
            amount = max((abs(q[x[0]]) for x in part.segments), default=abs(q[part.main]) if part.main is not None else 0.0)
            value, most = float(amount) / model.GPM, s.span_gpm
        else:
            z = part.low if part.role == 'TANK' else min((float(p['point'][2]) for p in part.spots), default=float(part.shape.centre[2])) * sim.unit
            pot = sim.weight * sim._surface(part) + part.obj.flow_part.gas_psi * model.PSI if part.role == 'TANK' else \
                max(head[n] for n in part.nodes)
            value, most = max(float(pot - sim.weight * z), 0.0) / model.PSI, s.span_psi
        sim.sees[obj.name] = min(value / most, 1.0), value


# ---- following parts that move

def follow(scene):
    """Bring the wires in line with the parts that they lead to."""
    from . import bench_make
    for obj in scene.objects:
        if obj.type == 'MESH' and obj.flow_bench.kind == 'TERMINAL' and obj.data.get('flow_body') != bench_make._key(obj):
            bench_make.place(obj)


_busy = [False]


@persistent
@timed("Leads on change")
def _on_change(scene, depsgraph):
    if _busy[0] or not depsgraph.id_type_updated('OBJECT') or bpy.context.mode.startswith('EDIT'):
        return
    _busy[0] = True
    try:
        follow(scene)
    finally:
        _busy[0] = False


@persistent
@timed("Leads on frame")
def _on_frame(scene, depsgraph=None):
    if not _busy[0]:
        _busy[0] = True
        try:
            follow(scene)
        finally:
            _busy[0] = False


def _hooks():
    return (bpy.app.handlers.depsgraph_update_post, _on_change), (bpy.app.handlers.frame_change_post, _on_frame)


def start():
    for rows, func in _hooks():
        rows.append(func)


def stop():
    for rows, func in _hooks():
        if func in rows:
            rows.remove(func)
