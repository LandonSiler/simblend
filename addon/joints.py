# SPDX-License-Identifier: GPL-3.0-or-later
"""Fasteners in the scene: which joints of the structure have which nails, screws or bolts, and how they show in the 3D view."""
import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty

from . import fasten
from .masses import INCH

STEEL = (0.30, 0.37, 0.46)
RISK = (1.0, 0.45, 0.10)


def _touch(_self, _context):
    from . import loads
    loads.now['touched'] = True


def _measured(key, factor):
    return dict(get=lambda self: getattr(self, key) / factor, set=lambda self, v: setattr(self, key, v * factor), min=0.0)


class FlowJoint(bpy.types.PropertyGroup):
    """The fasteners between two pieces."""
    a: PointerProperty(type=bpy.types.Object)
    b: PointerProperty(type=bpy.types.Object)
    size: StringProperty(default='NAIL:16d', update=_touch)
    count: IntProperty(name="How Many", default=4, min=1, max=400, soft_max=48, update=_touch, description="Fasteners in this joint")
    rows: IntProperty(name="Rows", default=0, min=0, max=40, update=_touch, description="How many rows they stand in. 0 lets SimBlend choose the arrangement with the most wood around each one")
    way: EnumProperty(name="How They Go In", default='AUTO', update=_touch, items=(
        ('AUTO', "As It Fits", "Straight through the thinner piece where they are long enough, else at an angle"),
        ('FACE', "Straight", "Through one piece into the other"),
        ('TOE', "At an Angle", "Slanted through the end or side of a piece, as where a stud stands on a plate. Weaker, but it needs no access from behind")))
    drilled: BoolProperty(name="Drill Holes First", default=False, update=_touch, description="A thin hole for each nail or screw. The wood splits less easily, so they may sit closer together")
    flip: BoolProperty(name="From the Other Side", default=False, update=_touch, description="Put the heads on the other piece")
    edge: FloatProperty(min=0.0, max=1.0, update=_touch)        # m, 0: as the standards ask
    edge_in: FloatProperty(name="Distance from the Edges (in)", description="How far the outer ones sit from the edges of the joint. 0 leaves as much as the wood standard asks for, where there is room", **_measured('edge', INCH))
    edge_mm: FloatProperty(name="Distance from the Edges (mm)", description="How far the outer ones sit from the edges of the joint. 0 leaves as much as the wood standard asks for, where there is room", **_measured('edge', 0.001))


def names(one):
    return tuple(sorted((one.a.name, one.b.name)))


def valid(scene):
    """The joints with fasteners whose two pieces are both in the scene."""
    return [j for j in scene.flow_loads.joints if j.a and j.b and j.a != j.b and j.size in fasten.SIZES and j.a.name in scene.objects and j.b.name in scene.objects]


def ways(scene):
    """{(name, name) in order: fasten.Way} for building.Building."""
    return {names(j): fasten.Way(j.size, j.count, j.rows, j.way, j.drilled, j.edge, j.flip) for j in valid(scene)}


def find(scene, pair):
    pair = tuple(sorted(pair)) if pair else None
    return next((j for j in valid(scene) if names(j) == pair), None)


def put(scene, pair, way):
    """Give a joint these fasteners. Returns its settings."""
    one = find(scene, pair)
    if one is None:
        one = scene.flow_loads.joints.add()
        one.a, one.b = (scene.objects[n] for n in pair)
    one.size, one.count, one.rows, one.way, one.drilled, one.flip, one.edge = way.size.key, way.count, way.rows, way.way, way.drilled, way.flip, way.edge
    _touch(None, None)
    return one


def drop(scene, pair=None):
    """Take the fasteners out of a joint, or out of all."""
    some = scene.flow_loads.joints
    for k in range(len(some) - 1, -1, -1):
        j = some[k]
        if pair is None or j.a is None or j.b is None or names(j) == tuple(sorted(pair)):
            some.remove(k)
    _touch(None, None)


def now_solved(scene):
    """The structure as it is now, worked out."""
    from . import loads
    b = loads.work(scene)
    return b if b is not None and b.ok else None


def contact(b, pair):
    pair = tuple(sorted(pair)) if pair else None
    return next((c for c in b.contacts() if c.names == pair), None)


def usual(c, kind='NAIL'):
    """The kind that fits two pieces."""
    return 'BOLT' if fasten.group_of(c.a) == fasten.group_of(c.b) == 'STEEL' else kind


def title(pair):
    return " + ".join(pair)


def fit(scene, contacts, b, kind, others=False):
    """The fewest fasteners that hold, for several joints at once. others: take a stronger kind where this one does not hold.
    Returns ([the joints that have some now], [why the others have none])."""
    left, tries = [], []
    for c in contacts:
        kinds = [usual(c, kind)] + ['LAG', 'BOLT'] if others else [kind]
        kinds = [k for k in dict.fromkeys(kinds) if not c.cannot() and fasten.begin(c, k, b.least(c))]
        if kinds:
            tries.append((c.names, kinds))
        else:
            left.append(c.cannot() or f"{fasten.KINDS[kind][0]} can't join {title(c.names)}")
    before = {pair: ((old := find(scene, pair)) and fasten.Way(old.size, old.count, old.rows, old.way, old.drilled, old.edge, old.flip)) for pair, _k in tries}
    done = {}
    for pair, kinds in tries:
        c = contact(b, pair)
        put(scene, pair, fasten.begin(c, kinds[0], b.least(c)))
    for turn in range(3):                                   # joints that give a little share the load in another way, so look again
        b = now_solved(scene) if tries else None
        changed = False
        for pair, kinds in tries if b else ():
            j = contact(b, pair)
            if turn and j and not j.fault and done.get(pair) and j.use <= 0.95:
                continue
            way = next((w for w in (b.suggest(j, k) for k in kinds) if w), None) if j else None
            done[pair] = way
            if way:
                put(scene, pair, way)
                changed = True
        if not changed:
            break
    for pair, _kinds in tries:
        if not done.get(pair):
            left.append(f"No {fasten.KINDS[kind][0].lower()} hold {title(pair)}. Try another kind, or a larger place where they touch")
            if before[pair]:
                put(scene, pair, before[pair])
            else:
                drop(scene, pair)
    return [pair for pair, way in done.items() if way], left


class FLOW_OT_joint(bpy.types.Operator):
    """Put nails, screws or bolts into the joints of the structure, or take them out"""
    bl_idname = "flow_sim.joint"
    bl_label = "Fasteners"
    bl_options = {'REGISTER', 'UNDO'}
    what: EnumProperty(items=(('FIND', "Fewest That Hold", ""), ('ALL', "Every Joint", ""), ('REMOVE', "Remove", ""), ('CLEAR', "Remove All", "")), options={'HIDDEN'})
    kind: EnumProperty(items=[(k, a, b) for k, (a, b) in fasten.KINDS.items()], options={'HIDDEN'})
    a: StringProperty(options={'HIDDEN'})
    b: StringProperty(options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def execute(self, context):
        scene, pair = context.scene, (self.a, self.b)
        if self.what in {'REMOVE', 'CLEAR'}:
            drop(scene, pair if self.what == 'REMOVE' else None)
            return {'FINISHED'}
        b = now_solved(scene)
        found = [c for c in (b.contacts() if b else []) if self.what == 'ALL' and find(scene, c.names) is None or self.what == 'FIND' and c.names == tuple(sorted(pair))]
        done, left = fit(scene, found, b, self.kind, self.what == 'ALL') if found else ([], [])
        if not done:
            self.report({'ERROR'}, left[0] if left else "Every joint has fasteners already" if self.what == 'ALL' and b and b.contacts() else "These pieces don't touch")
            return {'CANCELLED'}
        self.report({'INFO'}, f"{len(done)} joint{'s' if len(done) > 1 else ''} fastened" + (f", {len(left)} left as they were" if left else ""))
        return {'FINISHED'}


# ---- in the 3D view

def _disc(at, way, long, wide, tall, count):
    """The rim of a flat shape around a place. long: a direction in its plane."""
    a = long - way * (long @ way)
    a = a / max(np.linalg.norm(a), 1e-9)
    c, t = np.cross(way, a), np.arange(count) * 2 * np.pi / count
    return at + np.outer(np.cos(t) * wide, a) + np.outer(np.sin(t) * tall, c)


def shapes(b, scene):
    """(triangles, their colors, lines, their colors) of the fasteners, with a glow where the wood or steel around them is stressed."""
    from . import loads
    unit, times = scene.unit_settings.scale_length or 1.0, loads.larger(scene.flow_loads, b)
    spots, tones, ends, colors = [], [], [], []

    def fan(mid, ring, inner, outer):
        for k in range(len(ring)):
            spots.extend((mid, ring[k], ring[k - 1]))
            tones.extend((inner, outer, outer))

    def moved(p, at):
        return at + (b.moved(p, at[None])[0][0] * times if p.name not in b.loose else 0)
    for j in b.fixed:
        if j.fault:
            continue
        s, warm = j.way.size, max((v for _w, v in j.members), default=0.0)
        size = s.thick * INCH
        for k, (head, tip) in enumerate(j.lines()):
            use = max(j.shares[k], warm)
            tone = tuple(float(v) for v in loads.shade(use))
            way = (tip - head) / max(np.linalg.norm(tip - head), 1e-9)
            top, low = moved(j.side, head), moved(j.main, tip)
            mid = moved(j.side, j.spots[k])
            for a, c in ((top, mid), (mid, low)):
                ends.extend((a, c))
                colors.extend([(*STEEL, 0.75)] * 2)
            faces = [(top, j.side, -way)]
            if s.kind == 'BOLT':
                faces.append((low, j.main, way))
            for at, p, out in faces:
                g = j.grain(p)
                along = g if g is not None else j.u
                reach = max(5 * size, 0.014) * (0.7 + 0.8 * min(use, 1.5))
                skin = at + out * 0.0012
                if not j.toe:
                    fan(skin, _disc(skin, out, along, reach * (1.9 if g is not None else 1.0), reach, 20), (*tone, 0.95), (*tone, 0.0))
                    if j.risks[k] > 1.005 and g is not None:        # where it would split: along the fibers
                        far, hot = reach * 2.6 * min(j.risks[k], 2.5), min(0.35 + 0.4 * (j.risks[k] - 1), 1.0)
                        side = np.cross(out, along) * size * 0.45
                        for sign in (1, -1):
                            spots.extend((skin + out * 4e-4 + side, skin + out * 4e-4 - side, skin + out * 4e-4 + along * far * sign))
                            tones.extend(((*RISK, hot), (*RISK, hot), (*RISK, 0.0)))
                wide = (s.head if s.kind in {'NAIL', 'SCREW'} else s.washer) / 2 * INCH
                rim = _disc(skin + out * 6e-4, out, along, wide, wide, 16)
                fan(skin + out * 6e-4, rim, (0.86, 0.90, 0.95, 1.0), (0.58, 0.66, 0.76, 1.0))
                if s.big:                                           # the hexagon of its head or nut
                    up, ring = skin + out * 0.6 * size, _disc(skin + out * 8e-4, out, along, 0.86 * size, 0.86 * size, 6)
                    roof = ring + out * 0.6 * size
                    fan(up, roof, (0.93, 0.95, 0.98, 1.0), (0.80, 0.86, 0.92, 1.0))
                    for i in range(6):
                        shade = 0.45 + 0.06 * i
                        spots.extend((ring[i], ring[i - 1], roof[i - 1], ring[i], roof[i - 1], roof[i]))
                        tones.extend([(shade, shade + 0.07, shade + 0.15, 1.0)] * 6)
    return (np.array(spots, np.float32).reshape(-1, 3) / unit, np.array(tones, np.float32).reshape(-1, 4),
            np.array(ends, np.float32).reshape(-1, 3) / unit, np.array(colors, np.float32).reshape(-1, 4))


CLASSES = (FlowJoint, FLOW_OT_joint)
