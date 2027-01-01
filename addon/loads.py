# SPDX-License-Identifier: GPL-3.0-or-later
"""Structures in the scene: which meshes carry, what they are made of, and the answer as colors and bending in the 3D view."""
import json
import math
import os
import time
import traceback

import bpy
import numpy as np
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from mathutils import Matrix, Vector

from . import building, clock, joints, masses, pace, statics, stock, theory
from .masses import FOOT, INCH, LB, PSF

G = 9.80665
HAND, IDLE = 0.008, 0.05  # seconds of work at a time while the mouse moves, and while it rests
WAIT = 0.12             # the mouse has rested for so many seconds before a structure is worked out again
SHOWN = "flow_load_display"     # how an object was displayed before
USES = (('NONE', "Not in the Structure", "Carries nothing"),
        ('AUTO', "Beam or Slab", "Carries loads. A long mesh works as a beam or column, a flat one as a slab or wall"),
        ('BEAM', "Always a Beam", "Carries loads along its longest side, whatever its shape"),
        ('PLATE', "Always a Slab", "Carries loads as a flat plate, whatever its shape"),
        ('WEIGHT', "Weight", "A thing that rests on the structure, such as a machine or furniture"),
        ('SUPPORT', "Support", "Never gives way, such as rock or a foundation. The ground does not need one"),
        ('PUSH', "Push", "A force on the nearest beam or slab, in the direction of its arrow. Any object works, also an empty"))
FLOORS = (('NONE', "Nothing", "", 0), ('HOME', "Home, 40 psf", "Rooms in houses and apartments", 40), ('OFFICE', "Office, 50 psf", "", 50),
          ('GARAGE', "Garage, 40 psf", "Cars", 40), ('CROWD', "Crowd, 100 psf", "Lobbies, stages, stairs of public buildings", 100),
          ('STORE', "Light Storage, 125 psf", "", 125), ('BOOKS', "Library Stacks, 150 psf", "", 150), ('ROOF', "Roof, 20 psf", "Upkeep and some snow", 20))

now = {'building': None, 'key': None, 'scene': None, 'loads': None, 'touched': True, 'fault': '', 'batches': None, 'took': 0.0, 'stamp': 0, 'checked': 0.0, 'busy': False, 'moved': 0.0, 'job': None, 'start': 0.0}


def _touch(_self, _context):
    now['touched'] = True


def _measured(key, factor):
    """The same value in another unit."""
    return dict(get=lambda self: getattr(self, key) / factor, set=lambda self, v: setattr(self, key, v * factor), min=0.0)


def _fill_floor(self, _context):
    psf = next(row[3] for row in FLOORS if row[0] == self.floor)
    self.area = psf * PSF
    now['touched'] = True


def _sizes(obj):
    """(place of the size among X, Y and Z, meters), the longest first."""
    unit = bpy.context.scene.unit_settings.scale_length or 1.0
    return sorted(((k, v * unit) for k, v in enumerate(obj.dimensions)), key=lambda row: -row[1])


def _resize(obj, which, size):
    """Make a mesh longer, wider or thicker. What stands keeps its foot in place."""
    k, old = _sizes(obj)[which]
    size = min(max(size, 0.001), 1000.0)
    if old < 1e-9:
        return
    unit = bpy.context.scene.unit_settings.scale_length or 1.0
    corners = [Vector(c)[k] for c in obj.bound_box]
    middle, scale = (min(corners) + max(corners)) / 2, obj.scale[k]
    way = obj.matrix_world.to_3x3().col[k].normalized()
    obj.scale[k] = scale * size / old
    turn = obj.matrix_basis.to_3x3().col[k].normalized()
    obj.location += turn * middle * (scale - obj.scale[k])          # its own origin may lie at an end
    if abs(way.z) > 0.7:
        obj.location += turn * (size - old) / 2 / unit * (1 if way.z > 0 else -1)


def _sized(which, factor):
    return dict(get=lambda self: _sizes(self.id_data)[which][1] / factor, set=lambda self, v: _resize(self.id_data, which, v * factor), min=0.0)


class FlowLoad(bpy.types.PropertyGroup):
    use: EnumProperty(name="Use", items=USES, default='NONE', update=_touch)
    material: EnumProperty(name="Material", default='STEEL', update=_touch,
                           items=[(k, masses.MATERIALS[k].name, masses.MATERIALS[k].note, 0, list(masses.MATERIALS).index(k)) for k in masses.ORDER]
                           + [(k, p.name, p.about, 0, 100 + n) for n, (k, p) in enumerate(theory.PLASTICS.items())])
    stock: StringProperty()                             # the size that it was made with. It counts only while the mesh still has it
    way: IntProperty(name="How It Is Printed", min=0, max=9, update=_touch)
    grade: EnumProperty(name="Count With", default='LOW', update=_touch, items=(
        ('LOW', "Weaker Print", "The lower end of what was measured. Colors and bending in the 3D view follow this choice"),
        ('HIGH', "Stronger Print", "The upper end of what was measured. Colors and bending in the 3D view follow this choice")))
    pinned: BoolProperty(name="Hinged Ends", default=False, update=_touch,
                         description="Its joints can turn, as with a single bolt or nails. Otherwise they are stiff, as when welded or cast")
    floor: EnumProperty(name="Used As", default='NONE', items=[(a, b, c or b) for a, b, c, _d in FLOORS], update=_fill_floor,
                        description="Sets the load on it to what US building codes ask for (ASCE 7)")
    area: FloatProperty(min=0.0, update=_touch)         # N/m2
    line: FloatProperty(min=0.0, update=_touch)         # N/m
    mass: FloatProperty(default=100.0, min=0.0, update=_touch)      # kg
    force: FloatProperty(default=1000.0, min=0.0, update=_touch)    # N
    area_psf: FloatProperty(name="Load on Top (lb/ft2)", description="Evenly on its whole top, besides its own weight", **_measured('area', PSF))
    area_kpa: FloatProperty(name="Load on Top (kN/m2)", description="Evenly on its whole top, besides its own weight", **_measured('area', 1000))
    line_plf: FloatProperty(name="Load along It (lb/ft)", description="Evenly on its whole length, besides its own weight", **_measured('line', LB / FOOT))
    line_knm: FloatProperty(name="Load along It (kN/m)", description="Evenly on its whole length, besides its own weight", **_measured('line', 1000))
    mass_lb: FloatProperty(name="Weight (lb)", description="For a tank, this is without the fluid", **_measured('mass', 0.45359237))
    mass_kg: FloatProperty(name="Weight (kg)", description="For a tank, this is without the fluid", **_measured('mass', 1))
    force_lb: FloatProperty(name="Force (lb)", **_measured('force', LB))
    force_kn: FloatProperty(name="Force (kN)", **_measured('force', 1000))
    long_ft: FloatProperty(name="Length (ft)", **_sized(0, FOOT))
    long_m: FloatProperty(name="Length (m)", **_sized(0, 1))
    long_in: FloatProperty(name="Length (in)", **_sized(0, INCH))
    long_mm: FloatProperty(name="Length (mm)", **_sized(0, 0.001))
    wide_in: FloatProperty(name="Width (in)", **_sized(1, INCH))
    wide_mm: FloatProperty(name="Width (mm)", **_sized(1, 0.001))
    wide_ft: FloatProperty(name="Width (ft)", **_sized(1, FOOT))
    wide_m: FloatProperty(name="Width (m)", **_sized(1, 1))
    deep_in: FloatProperty(name="Thickness (in)", **_sized(2, INCH))
    deep_mm: FloatProperty(name="Thickness (mm)", **_sized(2, 0.001))


class FlowTest(bpy.types.PropertyGroup):
    """One test of a printed piece that the user did. SI units."""
    plastic: EnumProperty(name="Plastic", items=[(k, p.name, p.about) for k, p in theory.PLASTICS.items()])
    way: IntProperty(name="How It Was Printed", min=0, max=9)
    kind: EnumProperty(name="Test", items=(
        ('BEND', "Bend Test", "Lay a printed bar on two supports and hang weight on its middle. Gives strength and stiffness"),
        ('PULL', "Pull Test", "Hang weight on a printed strip until it tears"),
        ('PRESS', "Press Test", "Press a short printed block until it gives way"),
        ('KNOWN', "Known Value", "A strength or stiffness from a data sheet or a test lab")))
    what: EnumProperty(name="Value Of", items=[(k, name, "") for k, name in theory.NAMES.items()])
    wide: FloatProperty(default=0.0127, min=0.0)          # m
    thick: FloatProperty(default=0.00635, min=0.0)        # m
    long: FloatProperty(default=0.1016, min=0.0)           # m
    broke: FloatProperty(min=0.0)                       # kg
    load: FloatProperty(min=0.0)                        # kg
    sag: FloatProperty(min=0.0)                         # m
    value: FloatProperty(min=0.0)                       # Pa
    wide_in: FloatProperty(name="Width (in)", **_measured('wide', INCH))
    wide_mm: FloatProperty(name="Width (mm)", **_measured('wide', 0.001))
    thick_in: FloatProperty(name="Thickness (in)", **_measured('thick', INCH))
    thick_mm: FloatProperty(name="Thickness (mm)", **_measured('thick', 0.001))
    long_in: FloatProperty(name="Between the Supports (in)", **_measured('long', INCH))
    long_mm: FloatProperty(name="Between the Supports (mm)", **_measured('long', 0.001))
    broke_lb: FloatProperty(name="Broke at (lb)", description="0 if you did not break it", **_measured('broke', 0.45359237))
    broke_kg: FloatProperty(name="Broke at (kg)", description="0 if you did not break it", **_measured('broke', 1))
    load_lb: FloatProperty(name="With This Weight (lb)", description="A smaller weight, for the stiffness", **_measured('load', 0.45359237))
    load_kg: FloatProperty(name="With This Weight (kg)", description="A smaller weight, for the stiffness", **_measured('load', 1))
    sag_in: FloatProperty(name="Its Middle Went Down by (in)", **_measured('sag', INCH))
    sag_mm: FloatProperty(name="Its Middle Went Down by (mm)", **_measured('sag', 0.001))
    value_psi: FloatProperty(name="Value (psi)", **_measured('value', masses.PSI))
    value_mpa: FloatProperty(name="Value (MPa)", **_measured('value', 1e6))


TEST = 'plastic', 'way', 'kind', 'what', 'wide', 'thick', 'long', 'broke', 'load', 'sag', 'value'


def found_in(test):
    """{what: Pa} that a test tells."""
    return theory.measured(test.kind, test.wide, test.thick, test.long, test.broke * 9.80665, test.load * 9.80665, test.sag, test.what, test.value)


def tests(scene):
    return [(t.plastic, t.way, found_in(t)) for t in scene.flow_loads.tests]


def proved(scene, key, way):
    return f"{key}:{way}" in scene.flow_loads.proved.split()


def stuff_of(scene, load, some=None):
    """What a piece is made of: the name of a material, or for a printed plastic the Material that its range and the user's tests give."""
    if load.material not in theory.PLASTICS:
        return load.material
    way = min(load.way, len(theory.PLASTICS[load.material].ways) - 1)
    return theory.stuff(load.material, way, load.grade, tests(scene) if some is None else some, proved(scene, load.material, way))


# The user's results are in the scene, so that a file gives the same answer everywhere, and in one file on the computer for the next scene

def _shelf_file():
    return os.path.join(bpy.utils.user_resource('DATAFILES', path="flow_modules", create=True), "materials", "tests.json")


def saved_tests():
    """(list of dicts, list of what is in the main list) that are saved on this computer."""
    try:
        with open(_shelf_file(), encoding="utf-8") as file:
            told = json.load(file)
        rows = [{k: r[k] for k in TEST} for r in told['tests'] if r['plastic'] in theory.PLASTICS]
        return rows, [str(p) for p in told.get('proved', [])]
    except (OSError, ValueError, KeyError, TypeError):
        return [], []


def _save_tests(rows, main):
    path = _shelf_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as file:
        json.dump({'format': "simblend_tests", 'version': 1, 'tests': rows, 'proved': main}, file, indent=1)
    os.replace(path + ".new", path)


def _row(test):
    return {k: round(v, 9) if isinstance(v := getattr(test, k), float) else v for k in TEST}


def add_test(scene, row, save=True):
    made = scene.flow_loads.tests.add()
    for k in TEST:
        setattr(made, k, row[k])
    if save:
        rows, main = saved_tests()
        _save_tests([*rows, _row(made)], main)
    now['touched'] = True
    return made


def drop_test(scene, index):
    row = _row(scene.flow_loads.tests[index])
    scene.flow_loads.tests.remove(index)
    rows, main = saved_tests()
    if row in rows:
        rows.remove(row)
        _save_tests(rows, main)
    now['touched'] = True


def unused_tests(scene):
    """Saved results that this scene does not have."""
    have, out = [_row(t) for t in scene.flow_loads.tests], []
    for row in saved_tests()[0]:
        if row in have:
            have.remove(row)
        else:
            out.append(row)
    return out


def take_tests(scene):
    for row in (rows := unused_tests(scene)):
        add_test(scene, row, False)
    for one in saved_tests()[1]:
        key, _colon, way = one.partition(":")
        if key in theory.PLASTICS and way.isdigit() and theory.ready(key, int(way), tests(scene))[0]:
            prove(scene, key, int(way), True, False)
    return len(rows)


def prove(scene, key, way, on, save=True):
    """Move a plastic to the main list, or back to theory."""
    s, one = scene.flow_loads, f"{key}:{way}"
    s.proved = " ".join([p for p in s.proved.split() if p != one] + ([one] if on else []))
    if save:
        rows, main = saved_tests()
        _save_tests(rows, [p for p in main if p != one] + ([one] if on else []))
    now['touched'] = True


def _snapped():
    from . import snap
    snap.rest(bpy.context.scene)
    redraw()


def _switch(self, _context):
    now['touched'] = True
    if not self.show:
        undress()
    redraw()


class FlowLoads(bpy.types.PropertyGroup):
    show: BoolProperty(name="Show Loads", default=True, update=_switch,
                       description="Color the structure by how much of its strength it uses, and bend it")
    place: EnumProperty(name="New Pieces Go", default='FIT', items=(
        ('FIT', "Where They Fit", "A beam lies down on the selected column, a column goes below the selected beam or slab and gets as long as it has to be"),
        ('CURSOR', "At the 3D Cursor", "Where you put the 3D cursor")))
    stock: StringProperty(default='LUMBER:2x4')         # the next piece from the list of sizes
    stock_long: FloatProperty(default=8 * FOOT, min=0.01, max=300.0)
    stock_ft: FloatProperty(name="Length (ft)", description="It gets exactly this long", **_measured('stock_long', FOOT))
    stock_m: FloatProperty(name="Length (m)", description="It gets exactly this long", **_measured('stock_long', 1))
    stock_stands: BoolProperty(name="Stands Upright", default=False, description="On for a post or column, off for a beam or joist")
    snap: BoolProperty(name="Snap Builder", default=False, update=lambda s, c: _snapped(),
                       description="A piece that you move lines up with the pieces near it: first their faces, then edges, then corners. It happens when you let go")
    reach: FloatProperty(name="Snaps From (m)", default=6 * INCH, min=0.001, max=5.0)
    reach_in: FloatProperty(name="Snaps From (in)", description="How close a face, edge or corner has to be", **_measured('reach', INCH))
    reach_cm: FloatProperty(name="Snaps From (cm)", description="How close a face, edge or corner has to be", **_measured('reach', 0.01))
    tests: CollectionProperty(type=FlowTest)
    draft: PointerProperty(type=FlowTest)
    joints: CollectionProperty(type=joints.FlowJoint)
    proved: StringProperty()                            # plastics with enough of the user's results, as "PLA:0 PETG:1"
    metric: BoolProperty(name="Metric Units", default=False, update=lambda s, c: redraw())
    own_weight: BoolProperty(name="Own Weight", default=True, update=_touch, description="The structure also carries itself")
    fluids: BoolProperty(name="Weigh the Tanks", default=True, update=_touch,
                         description="Tanks of the fluid simulation that stand on the structure weigh as much as is in them at the moment")
    ground: BoolProperty(name="Stands on the Ground", default=True, update=_touch, description="What touches the ground is held by it")
    soil: EnumProperty(name="Ground Is", default='HARD', update=_touch, items=[(k, a, c) for k, (a, _k, c) in building.GROUNDS.items()],
                       description="How much the ground gives way below pieces that lie on it. Columns stand on footings that don't")
    level: FloatProperty(name="Ground Height", default=0.0, unit='LENGTH', update=_touch)
    side: FloatProperty(name="Sideways Push (%)", default=0.0, min=0.0, max=200.0, update=_touch,
                        description="Pushes everything sideways with this share of its weight, a simple stand-in for wind or an earthquake")
    side_angle: FloatProperty(name="Direction", default=0.0, subtype='ANGLE', update=_touch, description="0 is along X")
    detail: EnumProperty(name="Detail", default='1', update=_touch, items=(('0', "Coarse", "For many pieces"), ('1', "Normal", ""), ('2', "Fine", "For exact slabs")))
    auto_bend: BoolProperty(name="Bend Clearly", default=True, update=lambda s, c: repaint(),
                            description="Enlarge the bending so that it can be seen. Real structures bend by less than the eye notices")
    bend: FloatProperty(name="Times Enlarged", default=100.0, min=0.0, soft_max=1000.0, update=lambda s, c: repaint())
    wires: BoolProperty(name="Show Original Shape", default=True, update=lambda s, c: repaint())


# ---- from the scene to a structure

def members(scene):
    return [o for o in scene.objects if o.flow_load.use != 'NONE' and (o.type == 'MESH' or o.flow_load.use == 'PUSH')]


def tanks(scene):
    return [o for o in scene.objects if o.type == 'MESH' and o.flow_part.role == 'TANK' and o.flow_load.use == 'NONE'] \
        if scene.flow_loads.fluids else []


def _mesh(obj, depsgraph, unit):
    """Corners in the world in meters, and triangles."""
    seen = obj.evaluated_get(depsgraph)
    mesh = seen.to_mesh()
    try:
        co = np.empty(len(mesh.vertices) * 3, np.float32)
        mesh.vertices.foreach_get("co", co)
        mesh.calc_loop_triangles()
        tris = np.empty(len(mesh.loop_triangles) * 3, np.int32)
        mesh.loop_triangles.foreach_get("vertices", tris)
    finally:
        seen.to_mesh_clear()
    m = np.array(seen.matrix_world)
    points = (co.reshape(-1, 3).astype(float) @ m[:3, :3].T + m[:3, 3]) * unit
    tris = tris.reshape(-1, 3)
    if np.linalg.det(m[:3, :3]) < 0:
        tris = tris[:, ::-1]
    turn = m[:3, :3].T / np.maximum(np.linalg.norm(m[:3, :3], axis=0), 1e-12)[:, None]
    if abs(np.linalg.det(turn)) < 0.98:                 # sheared by a parent
        turn = np.linalg.qr(turn.T)[0].T
    return points, tris, turn


def tank_mass(scene, obj, capacity):
    """kg of fluid in a tank now, from the fluid simulation if it runs."""
    from . import display, model
    net = scene.flow_net
    density = net.density if net.liquid == 'CUSTOM' else model.LIQUIDS[net.liquid][0]
    field = getattr(net, 'fluid_field', None)
    row = display.row_of(field, obj.name, clock.frame(scene)) if field else None
    return density * (row['store'] if row else capacity * obj.flow_part.fill / 100)


def _read(scene):
    """(what the structure depends on, pieces, pushes)."""
    s = scene.flow_loads
    unit = scene.unit_settings.scale_length or 1.0
    depsgraph = bpy.context.evaluated_depsgraph_get()
    done = tests(scene)
    fixed = joints.ways(scene)
    pieces, pushes, key = [], [], [tuple(sorted((k, w.sort) for k, w in fixed.items())), s.own_weight, s.ground, s.soil, s.level, s.side, s.side_angle, s.detail, unit]
    for o in members(scene):
        if not o.visible_get() and o.hide_get():
            continue
        l = o.flow_load
        if l.use == 'PUSH':
            m = np.array(o.matrix_world)
            way = m[:3, 2] / max(np.linalg.norm(m[:3, 2]), 1e-12)
            pushes.append((m[:3, 3] * unit, way * l.force))
            continue
        points, tris, turn = _mesh(o, depsgraph, unit)
        if len(points) < 4:
            continue
        stuff = stuff_of(scene, l, done)
        print_ = () if isinstance(stuff, str) else (l.way, stuff.weak, stuff.name, *(getattr(m, k) for m in (stuff, stuff.other) for k in ('e', 'pull', 'push', 'bend')))
        key.append((o.name, l.use, l.material, print_, l.pinned, l.area, l.line, points.tobytes()))
        pieces.append((o.name, points, tris, turn, dict(kind='BEAM' if l.use == 'AUTO' and _is_stick(o) else l.use, material=stuff, pinned=l.pinned, area_load=l.area, line_load=l.line, mass=l.mass)))
    if pieces:
        from . import geometry
        for o in tanks(scene):
            points, tris, turn = _mesh(o, depsgraph, unit)
            if len(points) >= 4:
                try:
                    room = geometry.shape_of(o, depsgraph).room()[0] * unit ** 3
                except (ValueError, IndexError):
                    room = 0.0
                key.append((o.name, points.tobytes()))
                pieces.append((o.name, points, tris, turn, dict(kind='WEIGHT', mass=room)))
    return key, pieces, pushes


def _is_stick(obj):
    """Whether it is a board or profile from the list, longer than wide. A short 2x10 is still a post, though it has the shape of a small wall."""
    size = stock_of(obj)
    return size is not None and size.kind == 'BAR' and is_bar(obj)


def _weights(scene, pieces):
    out = {}
    for name, _p, _t, _r, more in pieces:
        if more['kind'] == 'WEIGHT':
            obj = scene.objects[name]
            own = obj.flow_load
            out[name] = tank_mass(scene, obj, more['mass']) + (own.mass if own.is_property_set('mass') else 0.0) if own.use == 'NONE' else own.mass
    return out


def work(scene, force=False):
    """Bring the answer up to date. Returns the Building, or None if there is no structure."""
    now['job'] = None
    statics.finish(working(scene, force))
    return now['building']


def working(scene, force=False):
    """The same in short steps. Only the first one looks at the scene, as it may be gone later."""
    began, name, spent = time.perf_counter(), scene.name, 0.0
    now.update(touched=False, checked=began)
    s = scene.flow_loads
    key, pieces, pushes = _read(scene)
    if not any(more['kind'] in {'AUTO', 'BEAM', 'PLATE'} for *_r, more in pieces):
        if now['building'] is not None:
            now.update(building=None, key=None, loads=None, stamp=now['stamp'] + 1)
        now.update(fault='')
        undress()
        return
    try:
        weights = _weights(scene, pieces)
        loads = [(k, round(v, 2)) for k, v in weights.items()], [(tuple(a), tuple(f)) for a, f in pushes]
        fresh = force or key != now['key'] or now['scene'] != name or now['building'] is None
        old = now['loads']
        if not fresh and old and loads[1] == old[1] and [k for k, _v in loads[0]] == [k for k, _v in old[0]] \
                and sum(abs(v - w) for (_k, v), (_n, w) in zip(loads[0], old[0])) <= 0.002 * sum(v for _k, v in loads[0]):       # not worth the time
            return
        b, spent = now['building'], time.perf_counter() - began
        now['loads'] = None                 # until it is done, so that nobody takes a half finished answer for it
        if fresh:
            side = s.side / 100 * math.cos(s.side_angle), s.side / 100 * math.sin(s.side_angle)
            b = building.Building([building.Piece(n, p, t, r, **more) for n, p, t, r, more in pieces], s.level, s.ground,
                                  detail=int(s.detail), own_weight=s.own_weight, side=side, wait=False, soil=s.soil, fasteners=joints.ways(scene))
        for part in ([b.making()] if fresh else []) + [b.solving(weights, pushes)]:
            at = time.perf_counter()
            for _ in part:
                spent += time.perf_counter() - at
                yield
                at = time.perf_counter()
            spent += time.perf_counter() - at
        now.update(building=b, key=key, loads=loads, scene=name, fault='')
    except ReferenceError:                  # the scene is gone
        raise
    except Exception as err:                # whatever it is, the next change of the scene gets a fresh try
        if not isinstance(err, (np.linalg.LinAlgError, ValueError, ZeroDivisionError, IndexError)):
            traceback.print_exc()
        now.update(building=None, key=key, loads=None, fault=f"Can't be worked out: {err}")
    now.update(stamp=now['stamp'] + 1, batches=None, took=spent)
    scene = bpy.data.scenes.get(name)
    if scene and scene.flow_loads.show and not bpy.app.background:
        dress(scene)
    redraw()


# ---- words and units

def say(kind, value, metric):
    """A number with a unit that suits its size."""
    if metric:
        tables = {'force': ((1e6, "MN"), (1e3, "kN"), (1, "N")), 'moment': ((1e3, "kN m"), (1, "N m")), 'stress': ((1e6, "MPa"), (1e3, "kPa")),
                  'length': ((1, "m"), (1e-3, "mm")), 'mass': ((1e3, "t"), (1, "kg")), 'area': ((1e-4, "cm2"),), 'inertia': ((1e-8, "cm4"),), 'spread': ((1e3, "kN/m2"),)}
    else:
        tables = {'force': ((1e3 * LB, "kip"), (LB, "lb")), 'moment': ((1e3 * LB * FOOT, "kip ft"), (LB * FOOT, "lb ft")), 'stress': ((masses.KSI, "ksi"), (masses.PSI, "psi")),
                  'length': ((FOOT, "ft"), (INCH, "in")), 'mass': ((907.18474, "tons"), (0.45359237, "lb")), 'area': ((INCH ** 2, "in2"),), 'inertia': ((INCH ** 4, "in4"),),
                  'spread': ((PSF, "lb/ft2"),)}
    rows = tables[kind]
    for size, unit in rows:
        if abs(value) >= size * (1 if metric or size not in {1e3 * LB, 1e3 * LB * FOOT, 907.18474} else 10):
            break
    v = value / size
    digits = 0 if abs(v) >= 100 else 1 if abs(v) >= 10 else 2 if abs(v) >= 0.1 else 3
    text = f"{v:,.{digits}f}"
    return f"{'0' if float(text.replace(',', '')) == 0 else text} {unit}"


def ends(p):
    """The share of its breaking strength that a printed piece uses as a weak print and as a strong one."""
    return max(p.use, p.use_other), min(p.use, p.use_other)


def _pulled(p):
    return float(p.stress_high.max()) if p.kind == 'BEAM' else float(p.stress.max())


def limit(p):
    """In words, what 100% means. Building codes keep a margin, and for printed plastic there is no code."""
    return "breaking strength" if p.stuff.theory else "allowed strength"


def alone(name, b):
    """Whether a piece touches nothing at all."""
    return not any(name in (one.name, two.name) for one, two, _common in b.touches)


def verdict(p, b):
    """(short, a sentence) on how a piece does."""
    spare = p.stuff.spare
    if p.name in b.loose:
        return "Not held", "Nothing keeps it in place. Let it touch a column, a wall or the ground" if alone(p.name, b) \
            else "It touches other pieces, but together they would tip over or slide away"
    if p.stuff.theory:
        weak, strong = ends(p)
        tested = p.stuff.name.endswith("tested")
        if strong > 1:
            return "Breaks", "Even a strong print would break" + ("" if tested else ", by theory")
        if weak > 1:
            return "Depends", "A strong print holds this, a weak one breaks"
        if p.stuff.lasts and _pulled(p) >= p.stuff.lasts[0]:
            return "Not for long", "It holds at first. " + p.stuff.lasts[1]
        return ("Holds", "Even a weak print holds this" if weak < 0.5 else "It holds, but a weak print has little to spare") if p.stuff.lasts \
            else ("Holds", ("Even a weak print holds this" if weak < 0.5 else "It holds, but a weak print has little to spare") + ". How long is not known")
    if p.use < 0.5 and getattr(p, 'lifts', False):
        return "Strong", "It has plenty of strength left. A part of it lifts off the ground"
    if p.use < 0.5 and getattr(p, 'rests', None) and not p.free:
        return "Strong", "The ground carries it along its whole length"
    if p.use < 0.5:
        return "Strong", "It has plenty of strength left"
    if p.use <= 0.9:
        return "Good", "It holds with the margin that designers keep"
    if p.use <= 1.0:
        return "Full", "It just holds with the margin that designers keep"
    if p.use < spare:
        return "Too much", f"It takes more than designers allow. It would give way at about {spare / p.use:.1f} times this load"
    return "Fails", "It would crack, bend for good or buckle"


def advice(p, b):
    """One sentence on what would help most, or nothing."""
    if p.use <= 0.9 and p.name not in b.loose:
        return ""
    if p.name in b.loose:
        return "Move it until it touches" if alone(p.name, b) else "Give them a wider foot, a brace or one more support, or turn off Hinged Ends"
    if p.stuff.theory and p.stuff.across:
        return "Print it lying down, so that the load runs along the layers. That is where a print is strongest"
    if p.kind == 'PLATE':
        return "Make it thicker: twice as thick is four times as strong. Or put a beam under it"
    if p.slide_use > 0.95 * p.use:
        return "It would shear off near its ends. Give it a larger cross-section"
    k = int(p.uses.argmax())
    N, area = p.force[0, k], p.shape.area
    if N < 0 and -N / area / p.reach > 0.6 * p.use and p.reach < 0.7 * p.stuff.push:
        return "It is slender and would buckle sideways. Make it thicker, or hold it halfway"
    return "Make it deeper: twice the depth is four times as strong. Or shorten its span with another column"


# ---- colors and bending in the 3D view

RAMP = (0.0, (0.62, 0.90, 0.98)), (0.35, (0.16, 0.70, 0.95)), (0.7, (0.42, 0.44, 0.98)), (0.9, (0.78, 0.38, 0.92)), (1.0, (1.0, 0.36, 0.58)), (1.6, (1.0, 0.45, 0.10))


def shade(use):
    """Colors for shares of the allowed strength: from ice over blue and violet to a hot pink at the limit."""
    use = np.asarray(use, float)
    at = [k for k, _c in RAMP]
    return np.stack([np.interp(use, at, [c[i] for _k, c in RAMP]) for i in range(3)], -1)


def _fine(points, tris, most):
    """Split long edges in halves until none is longer than most, the same in both triangles beside it."""
    points = points.copy()
    for _ in range(9):
        e = np.stack((tris, np.roll(tris, -1, 1)), -1)
        long = np.linalg.norm(points[e[..., 0]] - points[e[..., 1]], axis=2)
        cut = long > most
        hit = cut.any(1)
        if not hit.any() or len(tris) > 60000:
            break
        t, k = tris[hit], np.where(cut[hit], long[hit], -1).argmax(1)
        r = np.arange(len(t))
        a, b, c = t[r, k], t[r, (k + 1) % 3], t[r, (k + 2) % 3]
        pairs = np.sort(np.stack((a, b), 1), 1)
        some, back = np.unique(pairs, axis=0, return_inverse=True)
        mid = len(points) + back.ravel()
        points = np.concatenate((points, (points[some[:, 0]] + points[some[:, 1]]) / 2))
        tris = np.concatenate((tris[~hit], np.stack((a, mid, c), 1), np.stack((mid, b, c), 1)))
    return points, tris


def larger(s, b):
    """How many times the bending is enlarged."""
    if not s.auto_bend:
        return s.bend
    size = max(float(np.linalg.norm(np.ptp(np.concatenate([p.points for p in b.solid]), 0))), 1e-6)
    if b.sway < 1e-8:
        return 1.0
    k = 0.035 * size / b.sway
    return min(k, 200.0) if k > 1 else 1.0        # what hardly bends is not drawn as if it did


def skin(b, scene):
    """Triangles, normals' light and colors of the bent structure: arrays for the graphics card, in the units of the scene."""
    s, unit = scene.flow_loads, scene.unit_settings.scale_length or 1.0
    times, spots, colors = larger(s, b), [], []
    sun = np.array([0.35, -0.5, 0.79])
    for p in b.solid:
        if not hasattr(p, 'mesh_fine'):
            p.mesh_fine = _fine(p.points, p.tris, p.long / 14 if p.kind == 'BEAM' else p.span * 1.05)
        points, tris = p.mesh_fine
        moves, use = b.moved(p, points)
        at = points + (moves * times if p.name not in b.loose else 0)
        corners = at[tris]
        n = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
        light = 0.74 + 0.26 * np.clip(n @ sun, -0.6, 1)
        tone = shade(use) if p.name not in b.loose else np.tile((0.75, 0.78, 0.82), (len(points), 1))
        color = tone[tris] * light[:, None, None] + 0.10 * (1 - light[:, None, None])
        spots.append(corners.reshape(-1, 3) / unit)
        colors.append(np.clip(color, 0, 1).reshape(-1, 3))
    spots, colors = np.concatenate(spots), np.concatenate(colors)
    return spots.astype(np.float32), np.concatenate((colors, np.full((len(colors), 1), 0.94)), 1).astype(np.float32)


def arrows(b, scene):
    """Lines for the loads (pink, down) and for how the ground pushes back (cyan, up)."""
    unit = scene.unit_settings.scale_length or 1.0
    size = float(np.linalg.norm(np.ptp(np.concatenate([p.points for p in b.solid]), 0)))
    ends, tones = [], []

    def arrow(tip, way, long, tone):
        way = way / max(np.linalg.norm(way), 1e-12)
        side = np.cross(way, (0.3, 0.5, 0.8))
        side /= np.linalg.norm(side)
        tail, head = tip - way * long, 0.22 * long
        back, other = tip - way * head, np.cross(way, side)
        for a, c in ((tail, tip), *((tip, back + s * head * 0.5) for s in (side, -side, other, -other))):
            ends.extend((a, c))
            tones.extend((tone, tone))
    nodes = b.frame.nodes
    back = {n: b.frame.react[n, :3] for n in b.frame.held}
    top = max([np.linalg.norm(v) for v in back.values()] or [1.0])
    for p in b.solid:                                   # below a piece that lies on the ground, a few arrows for all of its points
        some = [n for n in (p.nodes if p.kind == 'BEAM' else []) if b.frame.rests.get(n)]
        for part in np.array_split(some, min(len(some), 9)) if some else ():
            v = b.frame.react[part, :3]
            total = np.linalg.norm(v, axis=1).sum()
            if total > 0:
                back[int(part[np.linalg.norm(v, axis=1).argmax()])] = v.sum(0)
    top = max([np.linalg.norm(v) for v in back.values()] or [1.0])
    if len(back) <= 80:
        for n, v in back.items():
            f = np.linalg.norm(v)
            if f > 0.02 * top:
                long = size * (0.05 + 0.09 * f / top)
                arrow(nodes[n], v, long, (0.05, 0.72, 0.95, 1.0))
    heavy = {}
    for w, _share, spots in b.resting:
        heavy[w.name] = w
    for w in heavy.values():
        arrow(w.middle * (1, 1, 0) + np.array([0, 0, w.corners()[:, 2].min()]), np.array([b.side[0], b.side[1], -1.0]), size * 0.12, (1.0, 0.36, 0.62, 1.0))
    for force, spots in b.pushes:
        if np.linalg.norm(force) > 0:
            arrow(sum(nodes[n] * k for n, k in spots), force, size * 0.13, (1.0, 0.36, 0.62, 1.0))
    return np.array(ends, np.float32).reshape(-1, 3) / unit, np.array(tones, np.float32).reshape(-1, 4)


def _batch(kind, spots, colors):
    import gpu
    look = gpu.types.GPUVertFormat()
    look.attr_add(id="pos", comp_type='F32', len=3, fetch_mode='FLOAT')
    look.attr_add(id="color", comp_type='F32', len=4, fetch_mode='FLOAT')
    held = gpu.types.GPUVertBuf(format=look, len=len(spots))
    held.attr_fill("pos", np.ascontiguousarray(spots, np.float32))
    held.attr_fill("color", np.ascontiguousarray(colors, np.float32))
    return gpu.types.GPUBatch(type=kind, buf=held)


def _fasteners(b, scene):
    if not b.fixed:
        return None, None
    spots, colors, ends, tones = joints.shapes(b, scene)
    return _batch('TRIS', spots, colors) if len(spots) else None, _batch('LINES', ends, tones) if len(ends) else None


def shown(scene):
    return scene.flow_loads.show and now['building'] is not None and now['building'].ok and now['scene'] == scene.name


@pace.timed("Loads in 3D")
def draw_3d():
    import gpu
    scene = bpy.context.scene
    space = bpy.context.space_data
    if not shown(scene) or not space.overlay.show_overlays:
        return
    b = now['building']
    if now['batches'] is None:
        spots, colors = skin(b, scene)
        ends, tones = arrows(b, scene)
        now['batches'] = _batch('TRIS', spots, colors), _batch('LINES', ends, tones) if len(ends) else None, *_fasteners(b, scene)
    body, lines, heads, shafts = now['batches']
    gpu.state.blend_set('ALPHA')
    gpu.state.depth_test_set('LESS_EQUAL')
    gpu.state.depth_mask_set(True)
    shader = gpu.shader.from_builtin('SMOOTH_COLOR')
    shader.bind()
    body.draw(shader)
    if heads:
        gpu.state.depth_mask_set(False)
        heads.draw(shader)
    if shafts:
        gpu.state.depth_test_set('NONE')
        thin = gpu.shader.from_builtin('POLYLINE_FLAT_COLOR')
        thin.bind()
        thin.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
        thin.uniform_float("lineWidth", 2.0 * bpy.context.preferences.system.ui_scale)
        shafts.draw(thin)
    if lines:
        gpu.state.depth_test_set('NONE')
        shader = gpu.shader.from_builtin('POLYLINE_FLAT_COLOR')
        shader.bind()
        shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
        shader.uniform_float("lineWidth", 2.6 * bpy.context.preferences.system.ui_scale)
        lines.draw(shader)
    gpu.state.depth_mask_set(False)
    gpu.state.depth_test_set('NONE')
    gpu.state.blend_set('NONE')


@pace.timed("Loads scale")
def draw_scale():
    """The scale of colors, in a corner of the 3D view."""
    from . import guide, holo
    from .canvas import Canvas
    context = bpy.context
    scene = context.scene
    if not shown(scene) or not context.space_data.overlay.show_overlays or context.region.width < 480:
        return
    b, ui = now['building'], context.preferences.system.ui_scale
    pen = Canvas(ui)
    left = max([r.width for r in context.area.regions if r.type == 'TOOLS'] or [0]) + 20 * ui
    wide, tall, low = 268 * ui, 76 * ui, 22 * ui
    worst = max(b.solid, key=lambda p: p.use)
    weak = b.joint_use > max(b.use, 1.0)                # then the fasteners give way first
    bad = bool(b.loose) or b.use > 1 or weak
    tone = tuple(shade(1.0 if bad else 0.4))
    holo.panel(pen, left, low, left + wide, low + tall, tone, ui, 0.3, 10, deep=False)
    title = f"{len(b.loose)} not held" if b.loose else f"A joint uses {b.joint_use:.0%} of what it may" if weak else f"Uses {b.use:.0%} of the {limit(worst)}"
    pen.text(left + 14 * ui, low + tall - 22 * ui, pen.fit(title, 12 * ui, wide - 28 * ui, 0, True), 12 * ui, (*guide.INK, 1), True)
    line = (f"{b.loose[0]} touches nothing" if alone(b.loose[0], b) else "They touch, but would tip over or slide away") if b.loose else joints.title(max((j for j in b.fixed if not j.fault), key=lambda j: j.use).names) if weak else "Nothing bends" if b.sway < 1e-8 \
        else f"{worst.name} works hardest. Bend drawn {larger(scene.flow_loads, b):,.0f}x"
    pen.text(left + 14 * ui, low + tall - 38 * ui, pen.fit(line, 9.5 * ui, wide - 28 * ui), 9.5 * ui, (*guide.SOFT, 1))
    a, n = left + 14 * ui, 40
    each = (wide - 28 * ui) / n
    for k in range(n):
        pen.box(a + k * each, low + 20 * ui, a + (k + 1) * each + 0.5, low + 27 * ui, (*shade(1.25 * (k + 0.5) / n), 1))
    for share, text in ((0, "0"), (0.5, "50%"), (1.0, "Breaks" if worst.stuff.theory else "Allowed")):
        x = a + share / 1.25 * n * each
        pen.line([(x, low + 17 * ui), (x, low + 29 * ui)], (*guide.INK, 0.6))
        pen.text(x - (0 if not share else pen.wide(text, 8 * ui) / 2), low + 7 * ui, text, 8 * ui, (*guide.INK, 0.9))
    pen.draw(1.3)


def dress(scene):
    """The meshes themselves show as wires, because the colored ones take their place."""
    b = now['building']
    names = {p.name for p in b.solid} if b and b.ok else set()
    want = 'WIRE' if scene.flow_loads.wires else 'BOUNDS'
    for o in scene.objects:
        if o.name in names:
            if SHOWN not in o:
                o[SHOWN] = o.display_type
            if o.display_type != want:
                o.display_type = want
        elif SHOWN in o:
            o.display_type = o[SHOWN]
            del o[SHOWN]


def undress():
    for o in bpy.data.objects:
        if SHOWN in o:
            o.display_type = o[SHOWN]
            del o[SHOWN]


def repaint():
    now['batches'] = None
    scene = bpy.context.scene
    if shown(scene) and not bpy.app.background:
        dress(scene)
    redraw()


def redraw():
    from . import loads_view
    for w in bpy.context.window_manager.windows if bpy.context.window_manager else ():
        for area in w.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()
    loads_view.redraw()


# ---- following the scene

@pace.timed("Loads timer")
def tick():
    try:
        scene = bpy.context.scene
        if scene is None or bpy.context.mode != 'OBJECT' or now['busy']:
            return 0.3
        at = time.perf_counter()
        if scene.flow_loads.snap:
            from . import snap
            snap.rest(scene)
        if now['job'] is not None:
            if now['touched'] and at - now['start'] > 1:            # what it works on is out of date, and the end is not near
                now['job'] = None
                redraw()
                return 0.02
            return _go_on()
        live = now['building'] is not None and bool(now['loads'] and now['loads'][0]) and at - now['checked'] > 0.5
        if not (now['touched'] or live and scene.flow_loads.fluids and tanks(scene)):
            return 0.15
        if now['touched'] and not members(scene) and now['building'] is None:
            now['touched'] = False
            return 0.3
        if min(pace.rests(), at - now['moved']) < WAIT and now['took'] > 0.03:      # something is being dragged
            return 0.06
        now.update(job=working(scene), start=at)
        return _go_on()
    except ReferenceError:
        now.update(touched=True, job=None)
    except Exception:                       # Blender never calls a timer again that has failed, and the structure would stand still
        traceback.print_exc()
        now['job'] = None
        return 0.5
    finally:
        now['busy'] = False
    return 0.1


def slow():
    """Whether it works on something large right now."""
    return now['job'] is not None and time.perf_counter() - now['start'] > 1


def _go_on():
    """Work on for a moment, so short that the window keeps up. Returns when to go on."""
    now['busy'] = True                      # what it does to the scene itself is no change to look at
    end = time.perf_counter() + (HAND if pace.rests() < 0.5 else IDLE)
    for _ in now['job']:
        if time.perf_counter() > end:
            return 0.005
    now['job'] = None
    return min(max(0.1, 2 * now['took']), 1.0)


@persistent
def _on_change(scene, depsgraph):
    if now['busy']:
        return
    if scene.flow_loads.snap:
        from . import snap
        snap.follow(scene, depsgraph)
    for u in depsgraph.updates:
        thing = u.id
        if isinstance(thing, bpy.types.Object):
            if (u.is_updated_transform or u.is_updated_geometry) and (thing.flow_load.use != 'NONE' or thing.flow_part.role == 'TANK' and now['building']):
                now.update(touched=True, moved=time.perf_counter())
                return
        elif isinstance(thing, bpy.types.Scene) and now['building'] and {p.name for p in now['building'].solid} - set(scene.objects.keys()):
            now['touched'] = True
            return


@persistent
def _on_load(*_):
    now.update(building=None, key=None, loads=None, scene=None, touched=True, fault='', batches=None, job=None)


@persistent
def _on_undo(*_):
    now.update(touched=True, job=None)


@persistent
def _before_save(*_):
    undress()               # so that the file looks right without SimBlend too


@persistent
def _after_save(*_):
    scene = bpy.context.scene
    if scene and shown(scene) and not bpy.app.background:
        dress(scene)


def _hooks():
    on = bpy.app.handlers
    return ((on.depsgraph_update_post, _on_change), (on.load_post, _on_load), (on.undo_post, _on_undo), (on.redo_post, _on_undo),
            (on.save_pre, _before_save), (on.save_post, _after_save))


def result(scene):
    """The answer as plain numbers in SI units, for the API and for assistants."""
    b = work(scene)
    if b is None or not b.ok:
        return {'found': False, 'text': now['fault'] or "No mesh is part of a structure yet"}
    pieces = {}
    for p in b.solid:
        row = {'kind': p.word, 'material': p.stuff.name, 'use': round(p.use, 4), 'verdict': verdict(p, b)[0], 'advice': advice(p, b), 'kg': round(p.weight, 3), 'bends_mm': round(p.sag * 1000, 4)}
        if p.stuff.theory:
            row.update(theory=True, use_of="its breaking strength, no margin", use_weak_print=round(ends(p)[0], 4), use_strong_print=round(ends(p)[1], 4))
        if p.kind == 'BEAM':
            row.update(length_m=round(p.long, 4), moment_nm=round(float(np.hypot(p.force[4], p.force[5]).max()), 3), shear_n=round(float(np.hypot(p.force[1], p.force[2]).max()), 3),
                       axial_n=round(float(p.force[0][np.abs(p.force[0]).argmax()]), 3), stress_mpa=round(float(max(p.stress_high.max(), -p.stress_low.min())) / 1e6, 4))
        else:
            row.update(thick_m=round(p.thick, 4), moment_nm_per_m=round(float(np.abs(p.bent[..., :2]).max()), 3), stress_mpa=round(float(p.stress.max()) / 1e6, 4))
        pieces[p.name] = row
    return {'found': True, 'use': round(b.use, 4), 'joints': _told(b), 'not_held': b.loose, 'in_the_air': [n for _k, n in b.notes], 'load_n': round(-b.carried, 2), 'ground_n': round(b.stood, 2),
            'moves_mm': round(b.sway * 1000, 4), 'buckles_at': None if b.factor is None else round(float(b.factor), 3), 'pieces': pieces}


def _told(b):
    """The places where pieces touch, with what their fasteners do."""
    out = []
    for j in b.contacts():
        row = {'pieces': list(j.names), 'fasteners': None}
        if j.way:
            row.update(fasteners=f"{j.way.count} x {j.way.size.title}", size=j.way.size.key)
            row.update({'fault': j.fault} if j.fault else {'use': round(j.use, 4), 'at_an_angle': j.toe, 'slides_n': round(j.slide, 2), 'slides_allowed_n': round(j.slide_most, 2),
                       'pulled_n': round(j.pull, 2), 'pulled_allowed_n': round(j.pull_most, 2), 'gives_way_first': j.why(), 'splitting': j.split()[0], 'splitting_why': j.split()[1]})
        out.append(row)
    return out


def takeoff(scene):
    """What the structure is made of, as it was worked out last: nothing is solved for it, so a page can ask at any time.
    {'stamp': changes with the structure, 'pieces': [...]} in SI units. size: the longest side first."""
    b = now['building'] if now['scene'] == scene.name else None
    if b is None or not b.ok:
        return {'stamp': now['stamp'], 'pieces': []}
    out = []
    for p in b.solid:
        m = p.stuff
        plate = p.kind == 'PLATE'
        out.append({'name': p.name, 'kind': p.word, 'plate': plate, 'material': p.material if isinstance(p.material, str) else m.theory, 'label': m.name, 'group': m.group,
                    'density': m.density, 'size': [round(float(v), 6) for v in p.size], 'volume': p.volume if p.volume > 0 else float(np.prod(p.size)), 'kg': float(p.weight),
                    'section': None if plate else float(p.shape.area), 'hollow': not plate and len(p.shape.rings) > 1})
    return {'stamp': now['stamp'], 'pieces': out}


# ---- adding pieces

def _ring(*points):
    return [(y * INCH, z * INCH) for y, z in points]


def _box(w, h):
    return _ring((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))


def _wide(d, b, tf, tw):
    a, h, w = b / 2, d / 2, tw / 2
    return _ring((-a, -h), (a, -h), (a, -h + tf), (w, -h + tf), (w, h - tf), (a, h - tf), (a, h), (-a, h), (-a, h - tf), (-w, h - tf), (-w, -h + tf), (-a, -h + tf))


# (name, outline, hole, length in ft, stands, material, icon)
PROFILES = {
    'W12': ("Steel Beam W12x26", _wide(12.2, 6.49, 0.38, 0.23), None, 16, False, 'STEEL'),
    'W8': ("Steel Column W8x31", _wide(8.0, 8.0, 0.435, 0.285), None, 10, True, 'STEEL'),
    'TUBE': ("Steel Tube 4x4x1/4", _box(4, 4), _box(3.5, 3.5), 8, True, 'STEEL'),
    'JOIST': ("Lumber 2x10", _box(1.5, 9.25), None, 12, False, 'FIR'),
    'POST': ("Lumber Post 4x4", _box(3.5, 3.5), None, 8, True, 'FIR'),
    'GLULAM': ("Glued Beam 5x12", _box(5.125, 12), None, 20, False, 'GLULAM'),
    'PRINT': ("Printed Bar", _box(1, 0.5), None, 8 / 12, False, 'PLA'),
    'PILLAR': ("Concrete Column 12x12", _box(12, 12), None, 10, True, 'CONCRETE'),
}
# The same sizes in the list of what is sold
SAME = {'W12': 'W:W12x26', 'W8': 'W:W8x31', 'TUBE': 'HSS:4x4x1/4', 'JOIST': 'LUMBER:2x10', 'POST': 'LUMBER:4x4', 'GLULAM': 'GLULAM:5x12', 'PILLAR': 'CONCRETE:12x12'}
for _size in stock.SIZES.values():
    _family = stock.FAMILIES[_size.family]
    PROFILES[_size.key] = (_size.title, *stock.outline(_size), _family.long, _family.stands, _family.material)
FLATS = {'SLAB': ("Concrete Slab", (16 * FOOT, 12 * FOOT, 6 * INCH), 'CONCRETE'), 'WALL': ("Brick Wall", (12 * FOOT, 8 * INCH, 9 * FOOT), 'BRICK'),
         'DECK': ("Wood Deck", (12 * FOOT, 8 * FOOT, 1.5 * INCH), 'FIR'), 'PLATE': ("Steel Plate", (4 * FOOT, 4 * FOOT, 0.375 * INCH), 'MILD'),
         'TILE': ("Printed Plate", (6 * INCH, 6 * INCH, 0.25 * INCH), 'PLA')}


# What there is to add, in the order of building: (title, icon of Blender, [(key, name, what for)])
SHELF = (
    ("Columns", 'EMPTY_SINGLE_ARROW', (('W8', "Steel Column", "W8x31, 10 ft"), ('TUBE', "Steel Tube", "4 x 4 x 1/4 in, 8 ft"), ('POST', "Lumber Post", "4x4, 8 ft"), ('PILLAR', "Concrete Column", "12 x 12 in, 10 ft"))),
    ("Beams", 'MESH_CUBE', (('W12', "Steel Beam", "W12x26, 16 ft"), ('JOIST', "Lumber Joist", "2x10, 12 ft"), ('GLULAM', "Glued Beam", "5x12, 20 ft"))),
    ("Slabs and Walls", 'MESH_PLANE', (('SLAB', "Concrete Slab", "16 x 12 ft, 6 in thick"), ('DECK', "Wood Deck", "12 x 8 ft"), ('PLATE', "Steel Plate", "4 x 4 ft, 3/8 in thick"), ('WALL', "Brick Wall", "12 x 9 ft"))),
    ("3D Printed", 'MOD_BUILD', (('PRINT', "Printed Bar", "8 x 1 x 1/2 in, PLA"), ('TILE', "Printed Plate", "6 x 6 in, 1/4 in thick, PLA"))),
    ("Loads", 'IMPORT', (('WEIGHT', "Weight", "220 lb that you can change"), ('PUSH', "Push", "A force from any side"))),
)


def profile_mesh(name, outline, hole, long, stands, spot=None):
    """A bar of that outline. It lies along X or stands along Z, with its middle at the origin. spot(x, y, z): where a corner goes instead."""
    spot = spot or ((lambda x, y, z: (-z, y, x)) if stands else (lambda x, y, z: (x, y, z)))
    n, rings = len(outline), [outline] + ([hole] if hole else [])
    points, faces = [], []
    for ring in rings:
        for x in (-long / 2, long / 2):
            points += [spot(x, y, z) for y, z in ring]
    for k, ring in enumerate(rings):
        a, b = 2 * n * k, 2 * n * k + n
        for i in range(n):
            j = (i + 1) % n
            face = (a + i, a + j, b + j, b + i)
            faces.append(face[::-1] if k == 0 else face)
    if hole:
        for i in range(n):
            j = (i + 1) % n
            faces += [(i, j, 2 * n + j, 2 * n + i), (n + j, n + i, 3 * n + i, 3 * n + j)]
    else:
        faces += [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return mesh


def _put(context, name, mesh, at, use, material=None, **more):
    obj = bpy.data.objects.new(name, mesh)
    context.scene.collection.objects.link(obj)
    unit = context.scene.unit_settings.scale_length or 1.0
    if mesh:
        mesh.transform(Matrix.Scale(1 / unit, 4))
    obj.location = Vector(at) / unit
    obj.flow_load.use = use
    if material:
        obj.flow_load.material = material
        obj.color = (*(theory.PLASTICS.get(material) or masses.MATERIALS[material]).color, 1)
    for key, value in more.items():
        setattr(obj.flow_load, key, value)
    return obj


def bar(context, key, at, long=None, name=None, turn=0.0, stands=None, **more):
    title, outline, hole, feet, up, material = PROFILES[key]
    obj = _put(context, name or title, profile_mesh(title, outline, hole, long or feet * FOOT, up if stands is None else stands), at, 'AUTO', material, **more)
    obj.flow_load.stock = SAME.get(key, key if key in stock.SIZES else "")
    obj.rotation_euler.z = turn
    return obj


def flat(context, size, material, at, name, use='AUTO', **more):
    s = np.array(size) / 2
    points = [tuple(s * (x, y, z)) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    return _put(context, name, mesh, at, use, material, **more)


_SPANS = {k: sorted(stock.span(s), reverse=True) for k, s in stock.SIZES.items()}


def stock_of(obj):
    """The size from the list that a bar has now, or None if it has one of its own."""
    if obj.type != 'MESH' or obj.flow_load.use not in {'AUTO', 'BEAM'}:
        return None
    load, sides = obj.flow_load, [v for _k, v in _sizes(obj)[1:]]

    def has(key, part):
        return all(abs(a - b) <= part * b for a, b in zip(sides, _SPANS[key]))
    if load.stock in stock.SIZES:
        return stock.SIZES[load.stock] if has(load.stock, 0.015) else None
    if len(obj.data.vertices) != 8 or load.material not in masses.MATERIALS:            # a plain box, as in files from before the list
        return None
    group = masses.MATERIALS[load.material].group
    return next((s for s in stock.SIZES.values() if s.kind == 'BAR' and stock.FAMILIES[s.family].group == group and has(s.key, 0.01)), None)


def is_bar(obj):
    if obj.type != 'MESH' or obj.flow_load.use not in {'AUTO', 'BEAM'} or not obj.data.vertices:
        return False
    long, wide, _deep = (v for _k, v in _sizes(obj))
    return long > 2.5 * wide


def swap(obj, key):
    """Give a bar another size from the list. It keeps its length and direction, and the place of its foot or underside."""
    size, old = stock.SIZES[key], stock_of(obj)
    family = stock.FAMILIES[size.family]
    unit = bpy.context.scene.unit_settings.scale_length or 1.0
    rows, m = _sizes(obj), obj.matrix_world.to_3x3()
    along, long = rows[0]
    (a, first), (b, second) = rows[1:]                  # the deeper side first
    if first < 1.03 * second:                           # a square tells nothing: the one that points up, or for a post as new ones stand
        ups = {k: abs(m.col[k].normalized().z) for k in (a, b)}
        deep = max(ups, key=ups.get) if max(ups.values()) > 0.5 else {0: 2, 1: 2, 2: 0}[along]
    else:
        deep = a
    wide = a + b - deep
    corners = [Vector(c) for c in obj.bound_box]
    middle = [(min(c[k] for c in corners) + max(c[k] for c in corners)) / 2 for k in range(3)]
    scale = [max(abs(v), 1e-9) * unit for v in m.to_scale()]
    ring, hole = stock.outline(size)

    def spot(x, y, z):
        out = [0.0] * 3
        out[along], out[wide], out[deep] = x, y, z
        return tuple(v / s + c for v, s, c in zip(out, scale, middle))
    mesh, was = profile_mesh(size.title, ring, hole, long, False, spot), obj.data
    for one in was.materials:
        mesh.materials.append(one)
    spans = stock.span(size)
    before = dict(rows)
    obj.data = mesh
    if was.users == 0:
        bpy.data.meshes.remove(was)
    for k, span in ((wide, spans[0]), (deep, spans[1])):
        way = m.col[k].normalized()
        if abs(way.z) > 0.7:                            # what lies keeps its underside
            obj.matrix_world.translation += way * (span - before[k]) / 2 / unit * (1 if way.z > 0 else -1)
    load = obj.flow_load
    if old and old.title in obj.name:
        obj.name = obj.name.split(".")[0].replace(old.title, size.title)
    elif old and f" {old.name}" in obj.name:
        obj.name = obj.name.split(".")[0].replace(f" {old.name}", f" {size.name}")
    group = masses.MATERIALS[load.material].group if load.material in masses.MATERIALS else None
    if (old.family != size.family) if old else (group != family.group or group == 'Metal'):
        dye(obj, family.material)
    load.stock = key
    now['touched'] = True


def dye(obj, material, way=None):
    """Make a piece of that material, also in the color of the 3D view."""
    obj.flow_load.material = material
    if way is not None:
        obj.flow_load.way = way
    obj.color = (*(theory.PLASTICS.get(material) or masses.MATERIALS[material]).color, 1)


def _room(obj, unit):
    """(lowest, highest corner) of an object in the world, in meters."""
    at = np.array([obj.matrix_world @ Vector(c) for c in obj.bound_box]) * unit
    return at.min(0), at.max(0)


def anchor(context):
    """The selected piece that a new one goes to, if there is one."""
    obj = context.view_layer.objects.active
    if obj is None or not obj.select_get() or obj.type != 'MESH' or obj.name not in context.scene.objects or obj.flow_load.use in {'NONE', 'PUSH'}:
        return None
    return obj


def fit(context, key, exact=None, upright=None):
    """Where a new piece belongs: (middle of its foot in meters, its length or the size of a slab or None, turned by 90 degrees, whether the selected piece stays selected).
    exact: a length in meters that it keeps, whatever it is built onto. upright: whether it stands, if not as usual."""
    s, unit = context.scene.flow_loads, context.scene.unit_settings.scale_length or 1.0
    context.view_layer.update()
    a, level = anchor(context), s.level * unit
    boxes = [_room(o, unit) for o in members(context.scene) if o.type == 'MESH' and len(o.data.vertices)]
    if key in PROFILES:
        _title, ring, _hole, feet, stands, _material = PROFILES[key]
        feet, stands = exact / FOOT if exact else feet, stands if upright is None else upright
        wide, deep = max(y for y, _z in ring) * 2, max(z for _y, z in ring) * 2
        size = np.array([deep, wide, feet * FOOT] if stands else [feet * FOOT, wide, deep])
    elif key in FLATS:
        size, stands = np.array(FLATS[key][1]), key == 'WALL'
    else:
        size, stands = np.array([0.6, 0.6, 0.6 if key == 'WEIGHT' else 0.0]), False

    def free(foot, size):
        """Whether nothing is there yet. What only touches is fine."""
        low, high = np.array(foot) - (size[0] / 2, size[1] / 2, 0), np.array(foot) + (size[0] / 2, size[1] / 2, size[2])
        return not any(((np.minimum(high, h) - np.maximum(low, l)) > 0.004).all() for l, h in boxes)

    def first(spots, size):
        return next((p for p in spots if free(p, size)), None)
    post = key in PROFILES and stands
    if a is not None:
        low, high = _room(a, unit)
        mid, span = (low + high) / 2, high - low
        tall = span[2] > 1.2 * max(span[0], span[1]) or min(span[0], span[1]) < 0.25 * span[2] and span[2] > 1.0       # a column or a wall
        if key in {'WEIGHT', 'PUSH'}:
            return (mid[0], mid[1], high[2]), None, False, False
        if post and not tall:
            along = span[0] >= span[1]
            thin = min(span[0], span[1]) < 0.35 * max(span[0], span[1])
            x, y = (span[0] - size[0]) / 2, (span[1] - size[1]) / 2
            if thin:                                    # a beam: below its ends
                spots = [(mid[0] - x, mid[1]), (mid[0] + x, mid[1])] if along else [(mid[0], mid[1] - y), (mid[0], mid[1] + y)]
            else:
                spots = [(mid[0] + i * x, mid[1] + j * y) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            if low[2] - level > 0.3 and (not exact or abs(low[2] - level - exact) < 0.01):
                under = low[2] - level
                found = first([(*p, level) for p in spots], np.array([*size[:2], under - 0.01]))
                if found is not None:
                    return found, under, False, True
            elif low[2] - level <= 0.3:
                found = first([(*p, high[2]) for p in spots], size)
                if found is not None:
                    return found, None, False, True
        elif post:                                      # the next column, as far away as a beam reaches
            away = PROFILES['W12'][3] * FOOT - span[0]
            found = first([(mid[0] + away * k, mid[1], low[2]) for k in (1, -1, 2, -2, 3)], size)
            if found is not None:
                return found, span[2], False, False
        else:
            foot = [mid[0], mid[1], high[2]]
            if key in {'SLAB', 'DECK', 'PLATE', 'TILE'}:        # over the whole frame, if there is one
                same = [(l, h) for l, h in boxes if abs(h[2] - high[2]) < 0.02 and (l[2] > level + 0.05 or h[2] - l[2] > 1)]
                if len(same) > 1:
                    l, h = np.min([row[0] for row in same], 0), np.max([row[1] for row in same], 0)
                    cover, spot = (h[0] - l[0], h[1] - l[1], size[2]), ((l[0] + h[0]) / 2, (l[1] + h[1]) / 2, high[2])
                    if min(cover[:2]) > 0.8 and free(spot, np.array(cover)):
                        return spot, cover, False, False
            if key in PROFILES and tall and span[0] < 1.0 and span[1] < 1.0:           # from this column to the next one
                others = []
                for l, h in boxes:
                    m, d = (l + h) / 2, h - l
                    if d[2] > 1.2 * max(d[0], d[1]) and abs(h[2] - high[2]) < 0.02 and np.linalg.norm(m - mid) > 0.5 and min(abs(m[0] - mid[0]), abs(m[1] - mid[1])) < 0.1:
                        others.append((float(np.linalg.norm(m - mid)), m, d))
                for far, m, d in sorted(others, key=lambda row: row[0]):
                    turned = abs(m[1] - mid[1]) > abs(m[0] - mid[0])
                    whole = far + (span[1] + d[1] if turned else span[0] + d[0]) / 2
                    long = exact or whole
                    k, spot = int(turned), [(m[0] + mid[0]) / 2, (m[1] + mid[1]) / 2, high[2]]
                    spot[k] += (long - whole) / 2 * (1 if m[k] > mid[k] else -1)       # flush with the selected column
                    if free(spot, np.array([size[1], long, size[2]]) if turned else np.array([long, *size[1:]])):
                        return spot, long, turned, False
                foot[0] = low[0] + size[0] / 2
                if free(foot, size):
                    return tuple(foot), None, False, False
            else:
                turned = key in PROFILES and span[0] > 1.5 * span[1]
                if free(foot, size[[1, 0, 2]] if turned else size):
                    return tuple(foot), None, turned, False
    if boxes:                                           # beside all that is there
        far = max(h[0] for _l, h in boxes)
        return (far + 1.0 + size[0] / 2, float(np.mean([(l[1] + h[1]) / 2 for l, h in boxes])), level), None, False, False
    at = Vector(context.scene.cursor.location) * unit
    return tuple(at), None, False, False


def whereto(context, key='W12'):
    """In words, where a new piece goes."""
    if context.scene.flow_loads.place == 'CURSOR':
        return "New pieces go to the 3D cursor"
    a = anchor(context)
    if a is None:
        return "New pieces go beside the others. Select a piece first, and they are built onto it" if members(context.scene) else "The first piece goes to the 3D cursor"
    return f"New pieces are built onto {a.name}: columns below it or on it, all else on top"


def make(context, key, exact=None, upright=None):
    """One new piece, where it fits or at the 3D cursor, standing on the ground if it can. Returns it, and whether the old one stays selected."""
    if context.scene.flow_loads.place == 'CURSOR':
        return _make(context, key, exact, upright), False
    foot, long, turned, stays = fit(context, key, exact, upright)
    if key in PROFILES:
        row = PROFILES[key]
        long, stands = exact or long or row[3] * FOOT, row[4] if upright is None else upright
        tall = long if stands else 2 * max(z for _y, z in row[1])
        return bar(context, key, Vector(foot) + Vector((0, 0, tall / 2)), long, turn=math.pi / 2 if turned else 0.0, stands=stands), stays
    if key in FLATS and long:
        return flat(context, long, FLATS[key][2], Vector(foot) + Vector((0, 0, long[2] / 2)), FLATS[key][0]), stays
    unit, cursor = context.scene.unit_settings.scale_length or 1.0, context.scene.cursor
    old = cursor.location.copy()
    cursor.location = Vector(foot) / unit
    try:
        return _make(context, key, exact, upright), stays
    finally:
        cursor.location = old


def _make(context, key, exact=None, upright=None):
    unit = context.scene.unit_settings.scale_length or 1.0
    at = Vector(context.scene.cursor.location) * unit
    if key in PROFILES:
        row = PROFILES[key]
        long, stands = exact or row[3] * FOOT, row[4] if upright is None else upright
        tall = long if stands else 2 * max(z for _y, z in row[1])
        return bar(context, key, at + Vector((0, 0, tall / 2)), long, stands=stands)
    if key in FLATS:
        title, size, material = FLATS[key]
        return flat(context, size, material, at + Vector((0, 0, size[2] / 2)), title)
    if key == 'WEIGHT':
        return flat(context, (0.6, 0.6, 0.6), None, at + Vector((0, 0, 0.3)), "Weight", 'WEIGHT')
    obj = _put(context, "Push", None, at, 'PUSH')
    obj.empty_display_type, obj.empty_display_size = 'SINGLE_ARROW', 0.5 / unit
    obj.rotation_euler.x = math.pi         # the arrow of an empty points along its Z
    return obj


def example(context, key):
    """Ready-made structures to learn from. Returns the piece to look at first."""
    base = Vector(context.scene.cursor.location) * (context.scene.unit_settings.scale_length or 1.0)
    base.z = context.scene.flow_loads.level
    if key == 'STAND':          # a tank on a wooden stand
        post, joist = 3.5 * INCH, 9.25 * INCH
        x, y, tall = 1.0, 0.45, 0.8
        for a in (-1, 1):
            for b in (-1, 1):
                bar(context, 'POST', base + Vector((a * x, b * y, tall / 2)), tall, "Stand Post")
            bar(context, 'JOIST', base + Vector((0, a * y, tall + joist / 2)), 2 * x + post, "Stand Beam")
        deck = flat(context, (2 * x + post, 2 * y + post, 1.5 * INCH), 'FIR', base + Vector((0, 0, tall + joist + 0.75 * INCH)), "Stand Deck")
        from . import examples
        old = context.scene.cursor.location.copy()
        context.scene.cursor.location = (0, 0, 0)
        try:
            top = base + Vector((0, 0, tall + joist + 1.5 * INCH + 0.3))
            tank = examples.box(context, "Fish Tank", 'TANK', tuple(top), (1.6, 0.8, 0.6), fill=85)
        finally:
            context.scene.cursor.location = old
        tank.flow_load.mass = 45.0
        return deck
    x, y, tall = 8 * FOOT, 6 * FOOT, 10 * FOOT      # a steel frame with a floor on it
    deep, thick = 12.2 * INCH, 6 * INCH
    first = None
    for a in (-1, 1):
        for b in (-1, 1):
            bar(context, 'W8', base + Vector((a * x, b * y, tall / 2)), tall, "Column")
        first = bar(context, 'W12', base + Vector((0, a * y, tall + deep / 2)), 2 * x + 8 * INCH, "Main Beam")
        bar(context, 'W12', base + Vector((a * x, 0, tall + deep / 2)), 2 * y - 6.49 * INCH, "Cross Beam", math.pi / 2)
    flat(context, (2 * x + 8 * INCH, 2 * y + 8 * INCH, thick), 'CONCRETE', base + Vector((0, 0, tall + deep + thick / 2)), "Floor", floor='OFFICE')
    flat(context, (1.0, 1.0, 1.2), None, base + Vector((0.9, 0.4, tall + deep + thick + 0.6)), "Machine", 'WEIGHT', mass=1500.0)
    return first


def _select(context, objs, active=None):
    for o in context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    context.view_layer.objects.active = active or (objs[-1] if objs else None)


class _InObjectMode:
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'


class FLOW_OT_load_add(_InObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.load_add"
    bl_label = "Add to the Structure"
    bl_description = "Add a beam, column, slab, wall or load. It goes onto or below the selected piece, or to the 3D cursor"
    kind: StringProperty(default='W12', options={'HIDDEN'})
    long: FloatProperty(name="Length", default=0.0, min=0.0, options={'HIDDEN', 'SKIP_SAVE'}, description="In meters. 0 for as long as it fits")
    up: EnumProperty(items=(('USUAL', "As Usual", ""), ('STANDS', "Stands", ""), ('LIES', "Lies", "")), options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        if self.kind not in {*PROFILES, *FLATS, 'WEIGHT', 'PUSH'}:
            self.report({'ERROR'}, f"There is no piece {self.kind}")
            return {'CANCELLED'}
        before = anchor(context)
        obj, stays = make(context, self.kind, self.long or None, {'USUAL': None, 'STANDS': True, 'LIES': False}[self.up])
        if context.scene.flow_loads.snap and context.scene.flow_loads.place == 'CURSOR':
            from . import snap
            snap.settle(context, [obj])
        if not (stays and before):                      # else the next column goes below its other end
            _select(context, [obj])
        now['touched'] = True
        return {'FINISHED'}


class FLOW_OT_load_example(_InObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.load_example"
    bl_label = "Example Structure"
    bl_description = "Build a structure to try things on, at the 3D cursor"
    kind: EnumProperty(items=(('FRAME', "Steel Frame with a Floor", "Four columns, beams and a concrete floor with a machine on it"),
                              ('STAND', "Wooden Stand with a Fish Tank", "The weight of the water follows the fluid simulation")))

    def execute(self, context):
        before = set(context.scene.objects)
        obj = example(context, self.kind)
        _select(context, [o for o in context.scene.objects if o not in before], obj)
        now['touched'] = True
        return {'FINISHED'}


class FLOW_OT_load_use(_InObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.load_use"
    bl_label = "Use Selected Meshes"
    bl_description = "Make the selected meshes part of the structure. What touches is joined"
    kind: EnumProperty(items=USES, default='AUTO')

    def execute(self, context):
        found = [o for o in context.selected_objects if o.type == 'MESH' or self.kind in {'PUSH', 'NONE'}]
        if not found:
            self.report({'ERROR'}, "Select one or more meshes first")
            return {'CANCELLED'}
        for o in found:
            o.flow_load.use = self.kind
        return {'FINISHED'}


class FLOW_OT_load_swap(_InObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.load_swap"
    bl_label = "Change the Size"
    bl_description = "Give the selected beams and columns another size that is sold. They keep their length"
    kind: StringProperty(options={'HIDDEN'})
    thick: FloatProperty(default=0.0, min=0.0, options={'HIDDEN', 'SKIP_SAVE'})       # m, for slabs and walls

    def execute(self, context):
        some = [o for o in context.selected_objects if o.type == 'MESH' and o.flow_load.use in {'AUTO', 'BEAM', 'PLATE'}]
        if self.thick:
            some = [o for o in some if not is_bar(o)]
            for o in some:
                _resize(o, 2, self.thick)
        elif self.kind in stock.SIZES:
            some = [o for o in some if is_bar(o)]
            for o in some:
                swap(o, self.kind)
        else:
            some = []
        if not some:
            self.report({'ERROR'}, "Select a beam or a column first" if not self.thick else "Select a slab or a wall first")
            return {'CANCELLED'}
        now['touched'] = True
        return {'FINISHED'}


class FLOW_OT_load_copy(_InObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.load_copy"
    bl_label = "Copy to Other Selected"
    bl_description = "Give the other selected objects the same use, material and loads"

    def execute(self, context):
        a = context.object.flow_load
        for o in context.selected_objects:
            if o != context.object:
                for key in ('use', 'material', 'way', 'grade', 'pinned', 'area', 'line', 'mass', 'force'):
                    setattr(o.flow_load, key, getattr(a, key))
        return {'FINISHED'}


class FLOW_OT_load_do(_InObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.load_do"
    bl_label = "Change the Selected Piece"
    bl_description = "Duplicate the selected piece, leave it out of the structure, or delete it"
    what: EnumProperty(items=(('COPY', "Duplicate", ""), ('OUT', "Leave It Out", ""), ('DELETE', "Delete", "")))

    def execute(self, context):
        obj = context.view_layer.objects.active
        if obj is None or not obj.select_get():
            self.report({'ERROR'}, "Select a piece first")
            return {'CANCELLED'}
        if self.what == 'OUT':
            obj.flow_load.use = 'NONE'
        elif self.what == 'DELETE':
            bpy.data.objects.remove(obj)
        else:                               # beside the old one, across its longer side
            twin = obj.copy()
            if obj.data:
                twin.data = obj.data.copy()
            for home in obj.users_collection:
                home.objects.link(twin)
            unit = context.scene.unit_settings.scale_length or 1.0
            low, high = _room(obj, 1.0) if obj.type == 'MESH' else (np.zeros(3), np.ones(3))
            span = high - low
            k = 1 if span[0] >= span[1] else 0
            twin.location[k] += span[k] + (0.6 if obj.flow_load.use != 'PUSH' else 0.0) / unit
            _select(context, [twin])
        now['touched'] = True
        return {'FINISHED'}


class FLOW_MT_load_add(bpy.types.Menu):
    bl_idname = "FLOW_MT_load_add"
    bl_label = "Structure"

    def draw(self, _context):
        col = self.layout
        for title, icon, rows in SHELF:
            col.label(text=title)
            for key, name, _line in rows:
                col.operator("flow_sim.load_add", text=name, icon=icon).kind = key
            col.separator()
        col.label(text="Ready-Made")
        for key, name in (('FRAME', "Steel Frame with a Floor"), ('STAND', "Wooden Stand with a Fish Tank")):
            col.operator("flow_sim.load_example", text=name, icon='PRESET').kind = key


CLASSES = (*joints.CLASSES, FlowLoad, FlowTest, FlowLoads, FLOW_OT_load_add, FLOW_OT_load_example, FLOW_OT_load_use, FLOW_OT_load_swap, FLOW_OT_load_copy, FLOW_OT_load_do, FLOW_MT_load_add)
_handles = []


def _menu(self, context):
    if context.mode == 'OBJECT':
        self.layout.menu("FLOW_MT_load_add", icon='MOD_BUILD')


def start():
    bpy.types.Object.flow_load = PointerProperty(type=FlowLoad)
    bpy.types.Scene.flow_loads = PointerProperty(type=FlowLoads)
    for handlers, func in _hooks():
        handlers.append(func)
    bpy.types.VIEW3D_MT_add.append(_menu)
    if not bpy.app.background:
        _handles.append(bpy.types.SpaceView3D.draw_handler_add(draw_3d, (), 'WINDOW', 'POST_VIEW'))
        _handles.append(bpy.types.SpaceView3D.draw_handler_add(draw_scale, (), 'WINDOW', 'POST_PIXEL'))
        bpy.app.timers.register(tick, first_interval=0.5, persistent=True)


def stop():
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
    for handle in _handles:
        bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
    _handles.clear()
    bpy.types.VIEW3D_MT_add.remove(_menu)
    for handlers, func in _hooks():
        if func in handlers:
            handlers.remove(func)
    undress()
    now.update(building=None, key=None, loads=None, batches=None, job=None)
    del bpy.types.Object.flow_load
    del bpy.types.Scene.flow_loads
