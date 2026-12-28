# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs the network while the timeline plays, without a Calculate step.

A run keeps the state at the start of every frame. While Blender has nothing else to do it
works out frames ahead of the playhead, so playback only has to show them. After a change it
goes back to the state of the current frame and continues from there with the new settings.
"""
import math
import time

import bpy
import numpy as np
from bpy.app.handlers import persistent

from . import bench, build, display, fix, geometry, look, model, nodes, packs, scope, slow, sun, workspace

KEYS = {'ELECTRIC': "electric", 'FLUID': "fluid"}
# Steps per frame, chemistry steps, steps per wave and settling waves of the oscilloscope
ACCURACY = {'FAST': (1, 4, 80, 2), 'BALANCED': (2, 10, 160, 3), 'PRECISE': (8, 40, 320, 4)}
IDLE, LATE = 0.012, 0.04    # seconds of work at a time, while paused and while a frame is late
SHARE = 0.25                # of the time that work ahead may take during playback
ARRAYS = ('head', 'q', 'table', 'level', 'conc', 'life', 'state', 'energy', 'pins')
# Settings that say how a part starts. A change starts that part again.
STARTS = {'TANK': ("fill", "contents", "behavior"), 'BATTERY': ("fill",), 'CAPACITOR': ("start_volts",)}
OURS = {'measured', 'tie_a', 'tie_b', 'panel_most', 'panel_watts'}         # written by the add-on itself
HOLDING = ("TRANSFORM_OT_", "NODE_OT_", "FLOW_SIM_OT_", "VIEW3D_OT_")

_run = None                 # the Run of the scene in use
_state = dict(moved=True, busy=False, quiet=False, calm=0.0, at=0.0)


# ---- noticing changes

def _plain(value):
    """A setting as something that can be compared."""
    if isinstance(value, bpy.types.bpy_prop_collection):
        return tuple(_group(item) for item in value)
    if isinstance(value, bpy.types.ID):
        return value.name
    if isinstance(value, bpy.types.PropertyGroup):
        return _group(value)
    return value if isinstance(value, (bool, int, float, str)) else tuple(value) if value else None


def _group(group, but=()):
    return tuple(_plain(getattr(group, key)) for key in type(group).__annotations__ if key not in but)


def _extra(owner, skip):
    """Settings that packs added to objects or scenes, but for the paths in skip."""
    if not packs.packs():
        return ()
    names = [p.identifier for p in owner.bl_rna.properties if p.is_runtime
             and p.identifier.startswith("flow_") and p.identifier not in {'flow_part', 'flow_net', 'flow_bench'}]
    out = []
    for name in names:
        value = getattr(owner, name)
        if isinstance(value, bpy.types.PropertyGroup):
            value = _group(value, {p.partition('.')[2] for p in skip if p.startswith(f"{name}.")})
        out.append((name, None if name in skip else _plain(value)))
    return tuple(out)


def _curves(owner):
    """[(data path, curve)] of the flow settings that are animated, and the paths with drivers."""
    data = owner.animation_data
    if data is None:
        return [], set()
    action, found = data.action, []
    if action and getattr(action, 'layers', None):
        for layer in action.layers:
            for strip in layer.strips:
                bag = strip.channelbag(data.action_slot) if data.action_slot else None
                found += bag.fcurves if bag else ()
    elif action:
        found = getattr(action, 'fcurves', ())
    return ([(c.data_path, c) for c in found if c.data_path.startswith("flow_")],
            {c.data_path for c in data.drivers if c.data_path.startswith("flow_")})


class Setup:
    """All settings that the numbers depend on, as they are now."""

    def __init__(self, scene):
        net = scene.flow_net
        self.scene, self.objs = scene, model.parts_in(scene)
        self.keyed, self.driven, keys, parts = [], False, [], {}
        for owner in (scene, *self.objs):
            curves, drivers = _curves(owner)
            self.driven |= bool(drivers)
            for path, curve in curves:
                self.keyed.append((owner, path, curve))
                co = np.empty(2 * len(curve.keyframe_points), np.float32)
                curve.keyframe_points.foreach_get("co", co)
                keys.append((owner.name, path, co.tobytes(),
                             *(p.interpolation for p in curve.keyframe_points)))
            skip = drivers | {path for path, _ in curves}
            if owner is scene:
                moving, extra = skip, _extra(scene, skip)
            else:
                own = {path.partition('.')[2] for path in skip if path.startswith("flow_part.")}
                parts[owner.name] = (_group(owner.flow_part, own | OURS), _extra(owner, skip),
                                     _group(owner.flow_bench) if owner.flow_bench.kind else None)
        self.starts = {}
        for obj in self.objs:
            pack = packs.pack_of(obj)
            aside = [_plain(obj.path_resolve(path)) for path in getattr(pack, 'starting', ())]
            self.starts[obj.name] = tuple(_plain(getattr(obj.flow_part, key)) for key in
                                          STARTS.get(obj.flow_part.role, ())) + tuple(aside)
        render = scene.render
        parts[''] = [(o.name, o.flow_bench.x, o.flow_bench.y) for o in bench.items(scene) if o.flow_bench.kind == 'BOARD']
        self.numbers = (parts, tuple(keys), extra, render.fps, render.fps_base,
                        scene.unit_settings.scale_length, *(
                            _plain(getattr(net, key)) for key in (
                                "connect", "touch_distance", "contact_ohms", "frame_start", "time_scale",
                                "live_accuracy", "liquid", "density", "viscosity", "reactions", "detail",
                                "particles", "show_ground") if f"flow_net.{key}" not in moving), sun.signature(scene))

    def pose(self, frame):
        """Give animated settings their values at a frame. Returns the old ones."""
        old = []
        for owner, path, curve in self.keyed:
            where, _, key = path.rpartition('.')
            group = owner.path_resolve(where) if where else owner
            prop, value = group.bl_rna.properties[key], curve.evaluate(frame)
            old.append((group, key, getattr(group, key)))
            if prop.type == 'BOOLEAN':
                value = value >= 0.5
            elif prop.type == 'INT':
                value = round(value)
            elif prop.type == 'ENUM':
                value = prop.enum_items[int(np.clip(round(value), 0, len(prop.enum_items) - 1))].identifier
            if getattr(group, key) != value:
                setattr(group, key, value)
        return old


def _put_back(old):
    for group, key, value in old:
        if getattr(group, key) != value:
            setattr(group, key, value)


# ---- one run

class Run:
    """A network that runs live. Frames count from 0 at the start frame."""

    def __init__(self, scene):
        self.scene_name = scene.name
        self.setup = self.shapes = self.sim = None
        self.error = ""             # why there is nothing to run
        self.stale = True           # its Blender data may be gone, for example after an undo
        self.edited = False         # whether settings changed after the first frame
        self.base = 0               # the first frame that is kept
        self.records, self.states, self.notes, self.rides = {}, [], [], {}
        self.points, self.routes, self.tops, self.mode = {}, {}, {}, {}
        self.shown, self.close_up, self.probe = None, None, None
        self.waves = []             # (wave from which it counts, values, info) of the close looks so far
        self.version = 0            # changes with every new frame, for caches
        self.cache, self.start = {}, 1
        self.last = 0               # the frame the playhead was at
        self.held = {}              # attribute arrays of the looks
        self.places = self.told = self.slow = None
        self.first_notes, self.color_note = [], ""

    # ---- making it ready

    def ready(self):
        """Number of frames from the start that have been worked out."""
        return self.base + len(self.states)

    def rebuild(self, scene, frame, setup, create=True):
        """Take over the scene as it is now, and go on from the state at a frame."""
        old, before = self.setup, None
        if frame > 0 and frame >= self.base and self.states:
            before = self.states[min(frame - self.base, len(self.states) - 1)]
            frame = min(frame, self.ready() - 1)
        try:
            sim = model.Simulation(bpy.context)
        except ValueError as err:
            self.setup, self.error, self.stale = setup, str(err), False
            self.sim, self.told = None, None
            _hide(scene, True)
            return
        fresh = [name for name, now in setup.starts.items()
                 if old and old.starts.get(name, now) != now]
        steps = ACCURACY[scene.flow_net.live_accuracy][:2]
        sim.begin(*steps)
        self.first_notes, sim.notes = sim.notes, []
        if before:
            sim.adopt(before, fresh)
            self.edited = True
            self.cut(frame)
        else:
            self.edited = False
            self.cut(0)
            self.base = frame
        self.setup, self.sim, self.error, self.stale = setup, sim, "", False
        self.legs()
        self.start = scene.flow_net.frame_start
        self.probe = self.shown = None
        self.points, self.routes = {}, {}
        self.compute(1)
        self._lay_out(scene, create)

    def cut(self, frame):
        """Forget what was worked out from a frame on."""
        keep = max(frame - self.base, 0)
        for rec in self.records.values():
            for rows in rec.values():
                del rows[keep:]
        for rows in (self.states, self.notes, *self.rides.values()):
            del rows[keep:]
        self.tops, self.version = {}, self.version + 1

    def legs(self):
        """[(part name, leg)] on the breadboard, in the order of the records."""
        if self.cache.get('legs', (None,))[0] is not self.sim:
            self.cache['legs'] = self.sim, [(p.obj.name, leg) for p, leg, _spots in self.sim.legs()]
        return self.cache['legs'][1]

    def compute(self, count=1, seconds=None):
        """Work out frames after the last one. At least one, then until the time is up."""
        sim, end = self.sim, time.perf_counter() + (seconds or 1e9)
        for _ in range(count):
            f = self.ready()
            self.states.append(sim.state())
            old = self.setup.pose(self.start + f) if self.setup.keyed else ()
            try:
                sim.step(f)
            finally:
                _put_back(old)
            self.notes.append(sim.notes)
            sim.notes, sim.minds = [], None
            self._keep()
            if time.perf_counter() > end:
                break

    def _keep(self):
        """Move the newest frame of the simulation into the records."""
        for d, new in self.sim.record.items():
            rows = self.records.setdefault(d, {key: [] for key in ARRAYS})
            if not new['q']:
                for key in ARRAYS:
                    rows[key].clear()
                continue
            fits = all(not rows[key] or np.shape(rows[key][-1]) == np.shape(new[key][0])
                       for key in ARRAYS if new[key]) and all(bool(new[key]) or not rows[key] for key in ARRAYS)
            if not fits or len(rows['q']) != len(self.states) - 1:
                # Another network than before, so the earlier frames mean nothing now.
                drop = len(self.states) - 1
                self.base += drop
                del self.states[:drop], self.notes[:drop]
                for rec in self.records.values():
                    for old in rec.values():
                        old.clear() if rec is rows else old.__delitem__(slice(0, drop))
                self.rides = {}
            for key in ARRAYS:
                if new[key]:
                    rows[key].append(np.array(new[key][0]))
                    new[key].clear()
        self.version += 1
        if self.points:
            self._ride()

    def _ride(self):
        """Move the pieces on, and see how strong the flow gets."""
        i = len(self.states) - 1
        for d, routes in self.routes.items():
            q = self.records[d]['q'][i][None]
            push = routes.drive(q)
            top = self.tops[d, 'push'] = max(self.tops.get((d, 'push'), 0.0), float(push.max(initial=0)))
            through = float(self.records[d]['table'][i][:, 1].max(initial=0))
            self.tops[d, 'through'] = max(self.tops.get((d, 'through'), 0.0), through)
            rides = self.rides.setdefault(d, [])
            if not rides or len(rides[-1]) != len(routes.paths):
                rides[:] = [np.zeros(len(routes.paths))] * i
            before = i and rides[i - 1] + routes.follow(self.records[d]['q'][i - 1][None], top)[1][0]
            rides.append(np.zeros(len(routes.paths)) + before)
            key = d, display.color_of(self.sim.net, d), self.sim.net.color_chemical
            if key in self.tops:
                now = self.points[d].values(self._slice(d, i))
                self.tops[key] = max(self.tops[key], display.largest(now, self.sim.net))

    def _slice(self, d, i, count=1):
        rec = self.records[d]
        return {key: np.array(rows[i:i + count]) for key, rows in rec.items()}

    # ---- the objects

    def _lay_out(self, scene, create):
        """Fill the objects that show the network. They are kept as long as it runs."""
        sim, net = self.sim, scene.flow_net
        from . import add_colors
        add_colors(net, sim.mix.names)
        shapes = (tuple(part.shape.serial for d in KEYS for part in sim.parts[d].values()),
                  tuple((d, a.obj.name, i, b.obj.name, j) for d in KEYS for a, i, b, j in sim.joints[d]),
                  tuple((n, p.role, p.obj.data.get('flow_model')) for d in KEYS for n, p in sim.parts[d].items()),
                  net.particles, net.detail, net.show_ground, tuple(sim.mix.names))
        self.points, self.routes = {}, {}
        for d, key in KEYS.items():
            if not sim.parts[d] or not sim.joints[d]:
                continue
            sim.record[d]['q'].append(self.records[d]['q'][-1])     # its length counts branches
            self.points[d] = display.Points(sim, d)
            self.routes[d] = display.Routes(sim, d, self.points[d].parts)
            sim.record[d]['q'].clear()
        for d in KEYS:
            self.rides.setdefault(d, [])
            del self.rides[d][len(self.states) - 1:]
        self._ride()
        display.live.clear()
        for d, key in KEYS.items():
            field, seen = getattr(net, f"{key}_field"), getattr(net, f"{key}_carriers")
            if d not in self.points:
                for obj in (field, seen):
                    if obj:
                        obj.hide_viewport = obj.hide_render = True
                continue
            whole = field and seen and field.name in scene.objects and seen.name in scene.objects
            whole = whole and (seen.get('flow_look') == look.VERSION or not create)
            if not whole and not create:
                raise LookupError("Its objects are missing")
            if not whole:
                for obj in (field, seen):
                    build.remove_result(obj)
            self._fill(scene, d, key, field if whole else None, seen if whole else None,
                       self.shapes == shapes)
        self.shapes = shapes

    def _fill(self, scene, d, key, field, seen, same):
        net, points = scene.flow_net, self.points[d]
        count = len(points.owner)
        props = {**display.describe(self.sim, d, points.parts), 'flow_kind': 'FIELD', 'flow_live': True,
                 'flow_frames': 1, 'flow_frame_start': self.start, 'flow_points': count}
        if field is None or not same or len(field.data.vertices) != count:
            attrs = [("flow_value", 'FLOAT', np.zeros(count)), ("flow_size", 'FLOAT', points.radius),
                     ("flow_color", 'BYTE_COLOR', np.ones((count, 4))),
                     ("flow_potential", 'FLOAT', np.zeros(count)), ("flow_rate", 'FLOAT', np.zeros(count)),
                     ("flow_part", 'INT', points.owner)]
            name = f"{'Fluid' if d == 'FLUID' else 'Electric'} Network"
            mesh = build.point_mesh(name, points.place, attrs, field and field.data)
            if field is None:
                field = build.live_object(scene, name, mesh, props)
                setattr(net, f"{key}_field", field)
        for name, val in props.items():
            if name not in field or _plain(field[name]) != _plain(val):
                field[name] = val
        display.live[field.name] = self
        rows = self._rows(d, len(self.states) - 1)
        if seen is None or not same or d not in self.held or seen.data.name != self.held[d][0] \
                or len(seen.data.vertices) != len(self.held[d][1]['a']):
            mesh = look.fill(self.sim, d, points, self.routes[d], rows, seen and seen.data)
            if seen is None:
                seen = look.make(scene, d, mesh, field, 1, rows['a'].shape[1], self.start)
                seen['flow_live'] = True
                setattr(net, f"{key}_carriers", seen)
                look.apply(seen, net.look if d == 'FLUID' else net.power_look, net.show_field,
                           net.show_particles)
            held = {}
            for letter in rows:
                held[letter] = np.empty(len(mesh.vertices), np.float32)
                mesh.attributes[f"look_{letter}"].data.foreach_get("value", held[letter])
            self.held[d] = mesh.name, held
        for obj in (field, seen):
            if obj.hide_viewport:
                obj.hide_viewport = obj.hide_render = False

    def _rows(self, d, i):
        rec, routes, top = self._slice(d, i), self.routes[d], self.tops
        share, moved = routes.follow(rec['q'], top[d, 'push'])
        return look.table(self.points[d].parts, display.levels(self.sim, self.points[d].parts, rec),
                          rec['table'], share, self.rides[d][i][None], moved, top[d, 'through'],
                          look.tracks(self.sim.scene, self.points[d].parts, [self.start + self.base + i]))

    def _top(self, d, net):
        """The strongest value of the shown colour so far."""
        key = d, display.color_of(net, d), net.color_chemical
        if key not in self.tops:
            some = [display.largest(self.points[d].values(self._slice(d, i, 100)), net)
                    for i in range(0, len(self.states), 100)]
            self.tops[key] = max(some)
        return self.tops[key]

    def show(self, scene, frame, again=False):
        """Put one frame into the objects."""
        if self.sim is None or not self.states:
            return
        i = int(np.clip(frame - self.base, 0, len(self.states) - 1))
        if self.shown == i and not again:
            return
        net, note = scene.flow_net, ""
        for d, points in self.points.items():
            said = self.put(net, d, points, points.values(self._slice(d, i)), self._rows(d, i), self._top(d, net))
            note = note or said
        self.color_note = note
        self.shown = i

    def put(self, net, d, points, now, rows, top):
        """Write the values of one moment into the objects of a network. Returns a note."""
        field, seen = getattr(net, f"{KEYS[d]}_field"), getattr(net, f"{KEYS[d]}_carriers")
        color, value, note = display.tones(now, net, top)
        for key, name, data in (
                ("flow_value", "value", value), ("flow_size", "value", points.radius * now.shown),
                ("flow_color", "color", display.rgba(color)),
                ("flow_potential", "value", now.amount('POTENTIAL')),
                ("flow_rate", "value", now.amount('FLOW'))):
            display.put(field.data, key, name, data)
        field.data.update_tag()
        for letter, row in rows.items():
            held = self.held[d][1][letter]
            held[:row.size] = row.ravel()
            display.put(seen.data, f"look_{letter}", "value", held)
        seen.data.update_tag()
        return note

    # ---- what others read

    def span(self):
        return self.start + self.base, len(self.states)

    def tables(self, d):
        """(table, mixture, life) of all frames so far."""
        if self.cache.get(d, (None,))[0] != self.version:
            rec = self.records[d]
            conc = [r for r in rec['conc'] if np.size(r)]
            mixture = np.array([display.mixtures(self.sim, self.points[d].parts, c) for c in conc]) \
                if conc else None
            life = np.nan_to_num(np.array(rec['life']), nan=-1.0) if rec['life'] else None
            self.cache[d] = self.version, (np.array(rec['table']), mixture, life)
        return self.cache[d][1]

    def warnings(self):
        out = list(self.first_notes) if self.sim else []
        for notes in self.notes:
            out += notes
        if self.sim:
            for d, rec in self.records.items():     # the ratings look at the whole run
                self.sim.record[d].update(table=rec['table'], pins=rec['pins'])
            self.sim.first = self.start + self.base
            out += self.sim.late_notes()
            for d in self.records:
                self.sim.record[d].update(table=[], pins=[])
            if self.sim.unsettled > 0.01 * len(self.states) * self.sim.steps:
                out.append(f"{self.sim.unsettled} steps did not fully settle, so treat those numbers "
                           "with care")
            out.append(self.color_note)
        return [text for text in dict.fromkeys(out) if text]

    # ---- the oscilloscope

    def look_closer(self, scene, frame, seconds):
        """Work on a Close Up at a frame. Returns whether there is more to do."""
        net = scene.flow_net
        if 'ELECTRIC' not in self.points or net.scope.view != 'CLOSE' or not scope.places():
            self.probe = None
            return False
        i = int(np.clip(frame - self.base, 0, len(self.states) - 1))
        want = i, self.sim.serial, net.scope.waves, net.scope.window, net.scope.follow
        if self.probe is None or self.probe['done']:
            if self.probe and self.probe['want'] == want:
                return False
            sim = model.Simulation(bpy.context)
            sim.begin()
            sim.adopt(self.states[i])
            fine, settle = ACCURACY[net.live_accuracy][2:]
            work = scope.tracing(sim, net.scope.waves, net.scope.window / 1000, fine, settle)
            self.probe = dict(want=want, done=False, work=work, frame=self.start + self.base + i)
        end = time.perf_counter() + seconds
        old = self.setup.pose(self.probe['frame']) if self.setup.keyed else ()
        try:
            for found in self.probe['work']:
                if found:
                    data, dt, hertz = found
                    self.close_up = data, (len(data), dt, hertz, self.probe['frame'])
                    # What has already run through the screen stays as it was.
                    since = math.ceil(scope.phase(scene)) if _playing() and self.waves else -math.inf
                    self.waves = [w for w in self.waves if w[0] < since and w[1].shape[1] == data.shape[1]][-40:]
                    self.waves.append((since, *self.close_up))
                    self.probe['done'] = True
                    nodes.redraw()
                    return True
                if time.perf_counter() > end:
                    return True
        finally:
            _put_back(old)
        return False


# ---- keeping it going

def wanted(scene):
    return scene is not None and scene.flow_net.live


def stored(net):
    """Whether the scene has a result from Calculate, which live mode leaves alone."""
    return any(obj and not obj.get('flow_live') for obj in (net.electric_field, net.fluid_field))


def _playing():
    return any(w.screen.is_animation_playing for w in bpy.context.window_manager.windows if w.screen)


def _held():
    """Whether the user is in the middle of dragging something."""
    return any(op is not None and op.bl_idname.startswith(HOLDING) and not op.bl_idname.endswith("_watch") for w in bpy.context.window_manager.windows
               for op in getattr(w, 'modal_operators', ()))


def _hide(scene, on):
    net = scene.flow_net
    for key in KEYS.values():
        for name in ("field", "carriers"):
            obj = getattr(net, f"{key}_{name}")
            if obj and obj.get('flow_live') and obj.hide_viewport != on:
                obj.hide_viewport = obj.hide_render = on


def _spot(scene):
    if scene.flow_net.slow:
        return slow.spot(scene)
    return max(scene.frame_current - scene.flow_net.frame_start, 0)


def slow_now():
    """The cycle in slow motion, if there is one."""
    return _run.slow if _run else None


def _slow(scene, seconds):
    """Get the cycle at the frame that stands still ready. Returns whether there is more to do."""
    run = _run
    if not scene.flow_net.slow or 'ELECTRIC' not in run.points:
        run.slow = None
        return False
    i = int(np.clip(_spot(scene) - run.base, 0, len(run.states) - 1))
    if run.slow is None or run.slow.want != slow.key(run, scene, i):
        run.slow = slow.Slow(run, scene, i)
    if run.slow.done:
        return False
    run.slow.work(seconds)
    return True


def _show(scene, again=False):
    """Put the current moment into the objects."""
    run, field = _run, scene.flow_net.electric_field
    now = run.slow if scene.flow_net.slow and run.slow and run.slow.ready else None
    if field and field.name in display.live:
        if display.live[field.name] is not (now or run):
            display.live[field.name], again = now or run, True
    run.show(scene, _spot(scene), again)
    if now:
        now.show(again)


def _place(obj, depsgraph):
    """Something that changes with the shape or place of a part. An animated panel may move while all runs on."""
    shape = geometry.shape_of(obj, depsgraph)
    if obj.flow_part.role == 'SOLAR' and sun.moving(obj) and not sun.odd(obj):
        return shape.key[:2]
    return shape.serial


def refresh(scene, create=True):
    """Bring the run up to date with the scene. Returns whether anything changed."""
    global _run
    if _run is None or _run.scene_name != scene.name:
        _run = Run(scene)
    run, setup = _run, Setup(scene)
    if not run.stale and run.setup and run.setup.numbers == setup.numbers:
        if not _state['moved']:
            return False
        _state['moved'] = False
        depsgraph = bpy.context.evaluated_depsgraph_get()
        try:
            places = [_place(obj, depsgraph) for obj in setup.objs]
        except ValueError:
            places = None
        if places == run.places:
            return False
    first = run.setup is None
    run.rebuild(scene, _spot(scene), setup, create)
    _state['moved'] = False
    depsgraph = bpy.context.evaluated_depsgraph_get()
    try:
        run.places = [_place(obj, depsgraph) for obj in setup.objs]
    except ValueError:
        run.places = None
    if create:
        _dress(scene, run)
        if first and run.sim:
            _open(scene, run)
    _show(scene, True)
    return True


def _dress(scene, run):
    """See-through walls and measured sizes of the parts."""
    from . import MEASURED, measure
    net = scene.flow_net
    parts = {p.obj: p for d in KEYS for p in run.sim.parts[d].values()} if run.sim else {}
    for obj in scene.objects:
        if (obj in parts and net.see_through) != ('flow_shell' in obj):
            build.show_shell(obj, obj in parts and net.see_through)
    for obj, part in parts.items():
        if part.role in MEASURED:
            measure(obj, part.shape, run.sim.unit)


def _open(scene, run):
    """What a new run changes once in the window."""
    net = scene.flow_net
    if bool(net.electric_carriers) != bool(net.fluid_carriers):
        net.look_page = 'ELECTRIC' if net.electric_carriers else 'FLUID'
    if any((p.hertz or p.role == 'PWM') and not p.off for p in run.sim.parts['ELECTRIC'].values()):
        net.scope.view = 'CLOSE'
    elif net.scope.view == 'CLOSE':
        net.scope.view = 'ROLL'
    for window in bpy.context.window_manager.windows:
        if window.workspace.name == workspace.NAME:
            show_colors(window.screen)


def show_colors(screen):
    """Solid shading hides the colours."""
    for area in screen.areas:
        if area.type == 'VIEW_3D' and area.spaces.active.shading.type == 'SOLID':
            area.spaces.active.shading.type = 'MATERIAL'


def _follow(scene, seconds):
    """Show the current frame, working out what is missing."""
    run, f = _run, _spot(scene)
    end = scene.frame_preview_end if scene.use_preview_range else scene.frame_end
    if scene.flow_net.live_loop and f < run.last == end - scene.flow_net.frame_start and _playing():
        state = run.sim.state()         # go on from where it is
        run.cut(0)
        run.base, run.edited = f, True
        run.sim.adopt(state)
    elif f < run.base or f == 0 and run.last and run.edited:
        _restart(scene)
    run.last = f
    if run.sim is None:
        return
    if f >= run.ready():
        run.compute(f - run.ready() + 1, seconds)
    if scene.flow_net.slow and seconds is None:
        _slow(scene, None)
    _show(scene)


def _restart(scene):
    """Start over from the first frame, with the settings as they are now."""
    run = _run
    run.cut(0)
    run.base = 0
    run.rebuild(scene, 0, Setup(scene), False)


def tick():
    """Runs again and again while Blender waits for the user."""
    try:
        return _tick()
    except ReferenceError:      # something was deleted meanwhile
        if _run:
            _run.stale = True
        return 0.05


def _tick():
    scene = bpy.context.scene
    if not wanted(scene) or bpy.app.is_job_running('RENDER'):
        return 0.25
    net = scene.flow_net
    if stored(net):
        set_live(net, False)
        return 0.25
    objs = model.parts_in(scene)
    if len(objs) < 2 and _run is None or bpy.context.mode != 'OBJECT':
        return 0.25
    if _held() and (_run is None or not _run.points or _missing(net)):
        return 0.1      # making objects now could upset what the user is doing
    now, playing = time.perf_counter(), _playing()
    spare = min(max(SHARE * (now - _state['at']), 0.004), 0.06) if playing else IDLE
    _state.update(busy=True, at=now)
    try:
        changed = refresh(scene)
        run = _run
        if run.sim is None:
            _tell(net, run)
            return 0.1
        _follow(scene, spare)
        more = False
        end = scene.frame_end - net.frame_start + 1
        if run.ready() < end and not run.setup.driven:
            run.compute(end - run.ready(), spare)
            more = run.ready() < end
            if not more and not playing:
                _show(scene, True)     # with the final range of colours
                nodes.redraw()
        closer = run.look_closer(scene, _spot(scene), spare)
        if _slow(scene, spare):
            closer = True
            if run.slow.done:
                _show(scene, True)
                nodes.redraw()
        if changed or not more:
            _tell(net, run)
        if changed:
            nodes.redraw()
        if not (changed or playing or more or closer or _held()):
            closer = fix.work(bpy.context, IDLE)
        if changed or playing or more or closer:
            _state['calm'] = time.perf_counter()
        calm = time.perf_counter() - _state['calm'] > 1
        return 0.02 if playing else 0.0 if more or closer else 0.1 if calm else 0.05
    finally:
        _state['busy'] = False


def _missing(net):
    return any(d in _run.points and not getattr(net, f"{key}_field") for d, key in KEYS.items())


def _tell(net, run):
    """Write the summary and the warnings, only where they changed."""
    if run.told == run.version and run.sim:
        return
    run.told = run.version
    if run.sim is None:
        text, notes = "", run.error if len(model.parts_in(bpy.data.scenes[run.scene_name])) > 1 else ""
    else:
        joints = len({(a.obj.name, i, b.obj.name, j) for js in run.sim.joints.values() for a, i, b, j in js})
        text = f"{len(run.setup.objs)} parts, {joints} connections"
        notes = "\n".join(run.warnings())
    if net.summary != text:
        net.summary = text
    if net.warnings != notes:
        net.warnings = notes
        nodes.mark(net.id_data)


def progress(scene):
    """What the panel says about the run."""
    if _run is None or _run.sim is None:
        return ""
    ready, end = _run.ready(), scene.frame_end - scene.flow_net.frame_start + 1
    return f"Ready to play up to frame {_run.start + ready - 1}" if ready < end else "Ready to play"


def set_live(net, on):
    """Switch without starting or clearing anything."""
    _state['quiet'] = True
    try:
        net.live = on
    finally:
        _state['quiet'] = False


def quiet():
    return _state['quiet']


def drop():
    """Forget the run. The objects stay."""
    global _run
    fix.forget()
    sun.look_again()
    _run = None
    _state['moved'] = True
    display.live.clear()


def repaint(scene):
    """The user picked other colours."""
    if _run and _run.sim and not _run.stale and _run.scene_name == scene.name:
        _show(scene, True)
        _run.told = None


# ---- handlers

@persistent
def _on_frame(scene, _depsgraph=None):
    if not wanted(scene) or _state['busy'] or stored(scene.flow_net):
        return
    rendering = bpy.app.background or bpy.app.is_job_running('RENDER')
    try:
        if rendering and (_run is None or _run.stale):
            refresh(scene, False)
        if _run is None or _run.stale or _run.sim is None or _run.scene_name != scene.name:
            return
        _follow(scene, None if rendering else LATE)
    except (ReferenceError, LookupError):
        if _run:
            _run.stale = True


@persistent
def _on_change(_scene, depsgraph):
    sun.changed(depsgraph.updates)
    if not _state['moved'] and any(u.is_updated_transform or u.is_updated_geometry for u in depsgraph.updates
                                   if isinstance(u.id, bpy.types.Object) and u.id.type == 'MESH'
                                   and u.id.original.flow_part.role != 'NONE'):
        _state['moved'] = True


@persistent
def _before_swap(*_):
    if _run:
        _run.stale, _run.sim, _run.probe, _run.shapes = True, None, None, None
        display.live.clear()


@persistent
def _on_load(*_):
    sun.forget()
    drop()


def _hooks():
    on = bpy.app.handlers
    return ((on.frame_change_pre, _on_frame), (on.depsgraph_update_post, _on_change),
            (on.undo_pre, _before_swap), (on.redo_pre, _before_swap),
            (on.load_pre, _on_load), (on.load_post, _on_load))


def start():
    for handlers, func in _hooks():
        handlers.append(func)
    if not bpy.app.background:
        bpy.app.timers.register(tick, first_interval=0.2, persistent=True)


def stop():
    for handlers, func in _hooks():
        if func in handlers:
            handlers.remove(func)
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
    drop()
