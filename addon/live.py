# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs the network while the timeline plays, without a Calculate step.

A run keeps the state at the start of every frame. While Blender has nothing else to do it
works out frames ahead of the playhead, so playback only has to show them. After a change it
goes back to the state of the current frame and continues from there with the new settings.
"""
import math
import operator
import time
import traceback

import bpy
import numpy as np
from bpy.app.handlers import persistent

from . import bench, brain, build, display, fix, flow_view, geometry, look, model, nodes, pace, packs, scope, shine, slow, sun, workspace
from . import clock as watch
from .pace import timed

KEYS = {'ELECTRIC': "electric", 'FLUID': "fluid"}
# Steps per frame, chemistry steps, steps per wave and settling waves of the oscilloscope
ACCURACY = {'FAST': (1, 4, 80, 2), 'BALANCED': (2, 10, 160, 3), 'PRECISE': (8, 40, 320, 4)}
CHANGE = 0.03, 0.014      # the same for taking over a change of a setting, which the user waits for: at rest, and while the mouse is moving
IDLE, HAND, LATE = 0.012, 0.004, 0.04      # seconds of work at a time: while paused, while the mouse is moving, and while a frame is late
BAKED_POINT, BAKED_ROUTE = 40, 60      # bytes per frame in the file
LIGHTS = 0.1                # seconds between two changes of the real lights in an endless run
BEHIND = 0.02               # the same while the clock waits for the next frame
CHECK = 48                  # frames between two states that are kept
SHARE = 0.25                # of the time that work ahead may take during playback
AHEAD = 60                  # frames that an endless run is ahead of the one that shows
KEPT = 120                  # seconds of an endless run that can be looked back, where the memory allows it
ARRAYS = ('head', 'q', 'table', 'level', 'conc', 'life', 'state', 'energy', 'pins')
# Settings that say how a part starts. A change starts that part again.
STARTS = {'TANK': ("fill", "contents", "behavior", "celsius", "sealed", "gas_psi"), 'BATTERY': ("fill",), 'CAPACITOR': ("start_volts",)}
OURS = {'measured', 'tie_a', 'tie_b', 'panel_most', 'panel_watts'}         # written by the add-on itself
# What a hand turns while all runs. Every step reads these anew, so a change goes on with the same simulation instead of a new one
TURNS = ("position", "degrees", "lux", "inches", "moisture", "duty", "motor_load", "sunlight", "opened")
SHAPED = 0.25               # seconds without another move or resize after which the numbers are worked out again
REST = 0.35                 # seconds after the last turn when the 3D animation goes on, at least
HOLDING = ("TRANSFORM_OT_", "NODE_OT_", "FLOW_SIM_OT_", "VIEW3D_OT_")

_run = None                 # the Run of the scene in use
_state = dict(lit=0.0, moved=True, lazy=not bpy.app.background, touched=True, checked=0.0, programs=None,       # lazy: read the settings only after something has changed
              busy=False, quiet=False, calm=0.0, at=0.0,
              taken=-math.inf,          # when a change of the scene was taken over last
              shaped=-math.inf,         # when a part was moved or resized last
              posing=False, rest=REST, turned=-math.inf, rough=False,     # when something was turned last, and whether a full look at the scene is still to come
              loop=False, least=48)        # least: frames of the shortest timeline that is fitted; loop: treat every jump back as playback that loops, for tests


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


_readers = {}               # {(type of group, left out): (reads all plain settings at once, the other settings)}
_PLAIN = (bpy.props.BoolProperty, bpy.props.IntProperty, bpy.props.FloatProperty, bpy.props.StringProperty, bpy.props.EnumProperty)


def _group(group, but=()):
    kind = type(group), frozenset(but)
    if kind not in _readers:
        plain, more = [], []
        for key, made in kind[0].__annotations__.items():
            if key not in but:
                how = getattr(made, 'keywords', {})
                easy = getattr(made, 'function', None) in _PLAIN and 'ENUM_FLAG' not in how.get('options', ())
                (plain if easy else more).append(key)
        if len(_readers) > 200:
            _readers.clear()
        _readers[kind] = operator.attrgetter(*plain) if plain else lambda _group: (), tuple(more)
    read, more = _readers[kind]
    return read(group), *[_plain(getattr(group, key)) for key in more]


_extras = {}                # {type: names of the settings that packs added}, for one reading, as extensions come and go


def _extra(owner, skip):
    """Settings that packs added to objects or scenes, but for the paths in skip."""
    if not packs.packs():
        return ()
    kind = type(owner)
    if kind not in _extras:
        for one in (bpy.types.Object, bpy.types.Scene):
            _extras[one] = [p.identifier for p in one.bl_rna.properties if p.is_runtime
                                     and p.identifier.startswith("flow_") and p.identifier not in {'flow_part', 'flow_net', 'flow_bench'}]
    out = []
    for name in _extras[kind]:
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
        _extras.clear()
        net = scene.flow_net
        self.scene, self.objs = scene, model.parts_in(scene)
        self.keyed, self.driven, keys, parts, turns = [], False, [], {}, []
        self.still = watch.own(scene)        # then the timeline stands still, and what is animated keeps the value it has
        for owner in (scene, *self.objs):
            curves, drivers = _curves(owner)
            if self.still:
                curves = []
            self.driven |= bool(drivers)
            for path, curve in curves:
                self.keyed.append((owner, path, curve))
                co = np.empty(2 * len(curve.keyframe_points), np.float32)
                curve.keyframe_points.foreach_get("co", co)
                points = co.tobytes(), *(p.interpolation for p in curve.keyframe_points)
                if path.startswith("flow_part.") and path[10:] in TURNS:
                    keys.append((owner.name, path))
                    turns.append(points)
                else:
                    keys.append((owner.name, path, *points))
            skip = drivers | {path for path, _ in curves}
            if owner is scene:
                moving, extra = skip, _extra(scene, skip)
            else:
                own = {path.partition('.')[2] for path in skip if path.startswith("flow_part.")}
                parts[owner.name] = (_group(owner.flow_part, own | OURS | set(TURNS)), _extra(owner, skip),
                                     _group(owner.flow_bench) if owner.flow_bench.kind else None,
                                     brain.key_of(owner) if owner.flow_bench.brain else None)
                turns.append(tuple(getattr(owner.flow_part, key) for key in TURNS if key not in own))
        self.starts = {}
        for obj in self.objs:
            pack = packs.pack_of(obj)
            aside = [_plain(obj.path_resolve(path)) for path in getattr(pack, 'starting', ())]
            self.starts[obj.name] = tuple(_plain(getattr(obj.flow_part, key)) for key in
                                          STARTS.get(obj.flow_part.role, ())) + tuple(aside)
        render = scene.render
        parts[''] = [(o.name, o.flow_bench.x, o.flow_bench.y) for o in bench.items(scene) if o.flow_bench.kind == 'BOARD']
        self.fixed = (parts, tuple(keys), extra, render.fps, render.fps_base,
                        scene.unit_settings.scale_length, *(
                            _plain(getattr(net, key)) for key in (
                                "connect", "touch_distance", "contact_ohms", "frame_start", "time_scale",
                                "live_accuracy", "liquid", "density", "viscosity", "reactions", "chem_library", "detail",
                                "particles", "show_ground") if f"flow_net.{key}" not in moving), sun.signature(scene), self.still,
                        self.still and sun.standing(scene))
        self.turns = tuple(turns)
        self.numbers = self.fixed, self.turns

    def pose(self, frame):
        """Give animated settings their values at a frame. Returns the old ones."""
        old, _state['posing'] = [], True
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
        _state['posing'] = False
        return old


def _put_back(old):
    _state['posing'] = True
    for group, key, value in old:
        if getattr(group, key) != value:
            setattr(group, key, value)
    _state['posing'] = False


def touch():
    """A setting has another value now."""
    if not _state['posing']:
        _state['touched'] = True


def _size(thing):
    """About how many bytes something takes."""
    if isinstance(thing, np.ndarray):
        return thing.nbytes + 112
    if isinstance(thing, dict):
        return 64 + sum(100 + _size(v) for v in thing.values())
    if isinstance(thing, (list, tuple)):
        return 56 + sum(8 + _size(v) for v in thing)
    return 32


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
        self.tints = self.points        # the points that the colors are worked out for
        self.layers, self.moved = {}, {}        # what draws itself, and how far each route moves in the frame that shows
        self.shown, self.close_up, self.probe = None, None, None
        self.waves = []             # (wave from which it counts, values, info) of the close looks so far
        self.version = 0            # changes with every new frame, for caches
        self.cache, self.start, self.piles = {}, 1, {}
        self.last = 0               # the frame the playhead was at
        self.held = {}              # attribute arrays of the looks
        self.places = self.told = self.slow = None
        self.first_notes, self.color_note = [], ""
        self.past = 0               # frames of the rounds before this one, when playback loops
        self.onward, self.said = {}, []     # where the pieces were at the end of the last round, and its warnings
        self.saved = {}             # {frame: state} now and then, to get back to frames that were dropped
        self.half = None            # (state before it, the rest of the work, what the state leaves out) of a frame that is being worked out
        self.next = None            # the rest of the work of taking over a change
        self.turned = 0             # how often something was turned
        self.redo = None            # the frame from which all has to be worked out again
        self.weight, self.full = 0.0, False     # bytes of a frame, and whether there is no room to work ahead

    # ---- making it ready

    def ready(self):
        """Number of frames from the start that have been worked out."""
        return self.base + len(self.states)

    def rebuild(self, scene, frame, setup, create=True):
        """Take over the scene as it is now, and go on from the state at a frame."""
        for _pause in self.rebuilding(scene, frame, setup, create):
            pass

    def rebuilding(self, scene, frame, setup, create=True):
        """The same with pauses. Everything stays as it was until the first frame of the new simulation is done."""
        self.next = None
        old, before = self.setup, None
        if frame > 0 and frame >= self.base and self.states:
            before = self.states[min(frame - self.base, len(self.states) - 1)]
            frame = min(frame, self.ready() - 1)
        try:
            sim = model.Simulation(bpy.context)
        except ValueError as err:
            self.half = None
            self.setup, self.error, self.stale = setup, str(err), False
            self.sim, self.told = None, None
            _hide(scene, True)
            return
        fresh = [name for name, now in setup.starts.items()
                 if old and old.starts.get(name, now) != now]
        steps = ACCURACY[scene.flow_net.live_accuracy][:2]
        sim.begin(*steps)
        sim.stands = scene.frame_current if setup.still else None
        first_notes, sim.notes = sim.notes, []
        if before:
            sim.past = self.past
            sim.adopt(before, fresh)
        state, old = sim.state(), setup.pose(scene.flow_net.frame_start + frame) if setup.keyed else ()
        try:
            for _pause in sim.stepping(frame):
                if not old:         # animated settings hold their value for a whole frame
                    yield
        finally:
            _put_back(old)
        laid = {}               # and what shows it, which takes longest, piece by piece
        for d in KEYS:
            if sim.shows(d):
                points = display.Points(sim, d)
                yield
                laid[d] = points, display.Routes(sim, d, points.parts)
                yield
                yield from look.making(sim, d, *laid[d])
                few = layer = None
                if setup.still:
                    few = points.few()
                    for layer in flow_view.making(sim, d, points, few, laid[d][1]):
                        yield
                laid[d] = *laid[d], few, layer
        self.half = None        # its simulation is not needed any more
        self.first_notes = first_notes
        self.said, self.lasting = [], False
        if before:
            self.edited = True
            self.cut(frame)
            if self.ready() != frame:       # meanwhile there was no room for it any more
                self.cut(0)
                self.base = frame
        else:
            self.edited = False
            self.cut(0)
            self.base, self.past, self.onward = frame, 0, {}
        self.setup, self.sim, self.error, self.stale = setup, sim, "", False
        self.half = state, iter(()), (None, None)
        self.legs()
        self.start = scene.flow_net.frame_start
        self.shown = None
        if self.probe and self.probe['names'] != [*sim.parts['ELECTRIC']]:
            self.probe = None       # else it gets done, so that the oscilloscope goes on while a value is dragged
        self.points, self.routes, self.tints = {}, {}, {}
        self.compute(1)
        self._lay_out(scene, create, laid)

    def turn(self, frame, setup):
        """Go on from a frame with other values of what a hand turns, but the same parts."""
        frame = min(max(frame, self.base), self.ready())
        if frame < self.ready():
            state = self.states[frame - self.base]
            tops = self.tops
            self.cut(frame)
            self.tops = tops        # the frames that stay may still show before the next one is done
            self.sim.past = self.past
            self.sim.adopt(state)
        elif not _playing():        # else a hand that never rests would throw the next frame away again and again
            self.leave()
        self.setup, self.said, self.lasting = setup, [], False
        self.edited = self.edited or frame > 0
        self.turned += 1            # a close look that is under way still gets done, or there would be none until the hand rests
        if not self.states:
            self.compute(1)

    def cut(self, frame):
        """Forget what was worked out from a frame on."""
        self.leave()
        keep = max(frame - self.base, 0)
        for rec in self.records.values():
            for rows in rec.values():
                del rows[keep:]
        for rows in (self.states, self.notes, *self.rides.values()):
            del rows[keep:]
        self.saved = {f: state for f, state in self.saved.items() if f < frame}
        self.tops, self.version, self.full = {}, self.version + 1, False

    def _remember(self, f):
        """Keep the newest state for good, if its turn has come."""
        if f % CHECK == 0 or not self.saved:
            self.saved[f] = self.states[-1]
        if len(self.saved) > 400:       # on a very long run fewer of them do
            self.saved = {f: state for k, (f, state) in enumerate(sorted(self.saved.items())) if k % 2 == 0}
        if len(self.states) % 25 == 3 or not self.weight:
            size = sum(rows[-1].nbytes for rec in self.records.values() for rows in rec.values() if rows)
            size += sum(rows[-1].nbytes for rows in self.rides.values() if rows)
            self.weight = size + _size(self.states[-1])

    def used(self):
        """Bytes that the frames take."""
        return self.weight * (len(self.states) + len(self.saved))

    def make_room(self, scene):
        """Drop the oldest frames when all together take more than the user allows. Returns whether there is room for more."""
        most = max(int(scene.flow_net.memory * 1e6 / max(self.weight, 1.0)), 20)
        if watch.own(scene):
            most = min(most, math.ceil(KEPT * scene.render.fps / scene.render.fps_base))
        if len(self.states) < most:
            self.full = False
            return True
        behind = min(self.last - self.base - 2, len(self.states) - 2)
        if behind < max(most // 10, 1):         # what is still to be shown fills it all, so wait for the playhead
            self.full = len(self.states) >= most + most // 10
            return not self.full
        drop = min(behind, max(most // 4, len(self.states) - most))
        self.said, self.lasting = self.warnings(), True
        for rec in self.records.values():
            for rows in rec.values():
                del rows[:drop]
        for rows in (self.states, self.notes, *self.rides.values()):
            del rows[:drop]
        self.base += drop
        self.probe, self.full = None, False
        self.version += 1
        return True

    def back_to(self, frame):
        """Work out a frame again that was dropped, from the closest state before it. Returns whether that is possible."""
        near = max((f for f in self.saved if f <= frame), default=None)
        if near is None or self.sim is None:
            return False
        state, tops, saved = self.saved[near], self.tops, self.saved
        self.cut(0)
        self.base, self.tops, self.saved = near, tops, {f: s for f, s in saved.items() if f <= near}
        self.onward = {}
        self.sim.adopt(state)
        self.sim.past = self.past
        self.compute(frame - near + 1)
        return True

    def wrap(self, frame):
        """Playback is back at a frame, but the simulation goes on from the last one that was seen."""
        self.leave()
        seen = self.last + 1 - self.base        # what was worked out beyond that happens again
        if 0 <= seen < len(self.states):
            state = self.states[seen]
        else:
            seen, state = len(self.states), self.sim.state()
        self.said, self.lasting = self.warnings(), False
        for d, rides in self.rides.items():
            if 0 < seen <= len(rides) and d in self.routes:
                self.onward[d] = rides[seen - 1] + self.routes[d].follow(
                    self.records[d]['q'][seen - 1][None], self.tops.get((d, 'push'), 0.0))[1][0]
        self.past += self.base + seen - frame
        tops = self.tops
        self.cut(0)
        self.base, self.edited, self.tops = frame, True, tops       # the same colors mean the same as before
        self.sim.adopt(state)
        self.sim.past = self.past

    def programs(self):
        """The brains that run a program."""
        parts = self.sim.parts['ELECTRIC'].values() if self.sim else ()
        return [p.brain for p in parts if p.role == 'MCU' and getattr(p.brain, 'timed', False)]

    def over(self):
        """Number of frames after which all programs have ended, with a moment to see how, or None."""
        ends = [getattr(brain, 'over', None) for brain in self.programs()]
        if not ends or None in ends:
            return None
        fps = self.sim.scene.render.fps / self.sim.scene.render.fps_base
        return max(math.ceil(max(ends) / self.sim.step_seconds) - self.past + round(fps), _state['least'])

    def seconds(self, frame=None):
        """Simulated seconds since the start, at a frame of this round."""
        frame = self.last if frame is None else frame
        return (self.past + frame) * self.sim.step_seconds if self.sim else 0.0

    def legs(self):
        """[(part name, leg)] on the breadboard, in the order of the records."""
        if self.cache.get('legs', (None,))[0] is not self.sim:
            self.cache['legs'] = self.sim, [(p.obj.name, leg) for p, leg, _spots in self.sim.legs()]
        return self.cache['legs'][1]

    def compute(self, count=1, seconds=None):
        """Work out frames after the last one, all of them or until the time is up. A frame that is not done by then goes on the next time."""
        sim, end = self.sim, time.perf_counter() + (seconds or 1e9)
        for _ in range(count):
            f = self.ready()
            if self.half is None:
                self.half = sim.state(), sim.stepping(f), (None if sim.conc is None else sim.conc.copy(), getattr(sim.engine, 'wait', None))
            state, work, _more = self.half
            old = self.setup.pose(self.start + f) if self.setup.keyed else ()
            try:
                for _pause in work:
                    if time.perf_counter() > end and not old:       # animated settings hold their value for a whole frame
                        return
            except BaseException:
                self.half = None
                raise
            finally:
                _put_back(old)
            self.half = None
            self.states.append(state)
            self.notes.append(sim.notes)
            sim.notes, sim.minds = [], None
            self._keep()
            self._remember(f)
            if time.perf_counter() > end:
                break

    def leave(self):
        """Forget a frame that is only half done. The simulation is back at the state before it."""
        if self.half is None:
            return
        (state, work, (conc, wait)), self.half = self.half, None
        work.close()
        sim = self.sim
        if sim is None:
            return
        for rec in sim.record.values():
            for rows in rec.values():
                rows.clear()
        for part in sim.parts['FLUID'].values():
            if getattr(part, 'still', None):
                part.still = {}         # what settled in the half frame
        sim.adopt(state)
        sim.conc = conc
        if wait is not None:
            sim.engine.wait = wait
        sim.notes, sim.minds = [], None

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
            first = self.onward.get(d, 0)
            before = (first if np.shape(first) == (len(routes.paths),) else 0) if not i else rides[i - 1] + routes.follow(self.records[d]['q'][i - 1][None], top)[1][0]
            rides.append(np.zeros(len(routes.paths)) + before)
            key = d, display.color_of(self.sim.net, d), self.sim.net.color_chemical
            if key in self.tops:
                now = self.tints[d].values(self._slice(d, i))
                self.tops[key] = max(self.tops[key], display.largest(now, self.sim.net))

    def _slice(self, d, i, count=1):
        rec = self.records[d]
        return {key: np.array(rows[i:i + count]) for key, rows in rec.items()}

    # ---- the objects

    def _lay_out(self, scene, create, laid):
        """Fill the objects that show the network. They are kept as long as it runs."""
        sim, net = self.sim, scene.flow_net
        from . import add_colors
        add_colors(net, sim.mix.names)
        shapes = (tuple(part.shape.serial for d in KEYS for part in sim.parts[d].values()),
                  tuple((d, a.obj.name, i, b.obj.name, j) for d in KEYS for a, i, b, j in sim.joints[d]),
                  tuple((n, p.role, p.obj.data.get('flow_model')) for d in KEYS for n, p in sim.parts[d].items()),
                  net.particles, net.detail, net.show_ground, tuple(sim.mix.names))
        self.points, self.routes, self.tints, self.layers, self.laid_out = {}, {}, {}, {}, set()
        own = watch.own(scene)
        for d, key in KEYS.items():
            if not sim.shows(d):
                continue
            self.points[d], self.routes[d], few, layer = laid[d]
            self.tints[d] = few or self.points[d]
            if layer:
                self.layers[d] = layer
        own = own and len(self.layers) == len(self.points)
        if own:
            flow_view.shown[scene.name] = self.layers
        else:
            flow_view.forget(scene.name)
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
            whole = whole and (seen.get('flow_look') == look.VERSION or not create) and bool(field.get('flow_empty')) == own
            if not whole and not create:
                raise LookupError("Its objects are missing")
            if not whole:
                for obj in (field, seen):
                    build.remove_result(obj)
            if own:
                self._stand_in(scene, d, key, field if whole else None)
                continue
            self._fill(scene, d, key, field if whole else None, seen if whole else None,
                       self.shapes == shapes)
        if self.shapes != shapes:
            look.clear(self.laid_out)
        self.shapes = shapes

    def _stand_in(self, scene, d, key, field):
        """Empty objects in place of those that show a network. What a network says is kept with them, as always."""
        props = {**display.describe(self.sim, d, self.points[d].parts), 'flow_kind': 'FIELD', 'flow_live': True, 'flow_empty': True,
                 'flow_frames': 1, 'flow_frame_start': self.start, 'flow_points': 0}
        if field is None:
            name = f"{'Fluid' if d == 'FLUID' else 'Electric'}"
            field = build.live_object(scene, f"{name} Network", bpy.data.meshes.new(f"{name} Network"), props)
            seen = build.live_object(scene, f"{name} Look", bpy.data.meshes.new(f"{name} Look"),
                                     {'flow_kind': 'LOOK', 'flow_look': look.VERSION, 'flow_unit_type': d, 'flow_live': True, 'flow_empty': True})
            setattr(scene.flow_net, f"{key}_field", field)
            setattr(scene.flow_net, f"{key}_carriers", seen)
            for obj in (field, seen):
                obj.hide_viewport = obj.hide_render = obj.hide_select = True
        for name, val in props.items():
            if name not in field or _plain(field[name]) != _plain(val):
                field[name] = val
        display.live[field.name] = self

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
            mesh = look.fill(self.sim, d, points, self.routes[d], rows, seen and seen.data, self.laid_out)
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
        self.moved[d] = moved[0]
        frame = self.start + self.base + i if self.sim.stands is None else self.sim.stands
        return look.table(self.points[d].parts, display.levels(self.sim, self.points[d].parts, rec),
                          rec['table'], share, self.rides[d][i][None], moved, top[d, 'through'],
                          look.tracks(self.sim.scene, self.points[d].parts, [frame]), look.fizz(self.sim, d, rec))

    def _top(self, d, net):
        """The strongest value of the shown colour so far."""
        key = d, display.color_of(net, d), net.color_chemical
        if key not in self.tops:
            some = [display.largest(self.tints[d].values(self._slice(d, i, 100)), net)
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
        for d, points in self.tints.items():
            rows = self._rows(d, i)
            said = self.put(net, d, points, points.values(self._slice(d, i)), rows, self._top(d, net), self.moved[d])
            note = note or said
        self.color_note = note
        self.shown = i

    def put(self, net, d, points, now, rows, top, moved=0.0):
        """Write the values of one moment into the objects of a network, or hand them to what draws itself. Returns a note."""
        if d in self.layers:
            color, _value, note = display.tones(now, net, top)
            self.layers[d].set(rows, color[0], moved, flow_view.settings(net, d))
            return note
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

    def board(self, name, frame):
        """(what the pins of a board do, its brain, seconds since the start) at a frame."""
        i = frame - self.start - self.base
        part = self.sim.parts['ELECTRIC'].get(name) if self.sim else None
        if part is None or not hasattr(part, 'brain') or not 0 <= i < len(self.states):
            return {}, None, 0.0
        # A state holds what was true just before its frame
        after = self.states[i + 1] if i + 1 < len(self.states) else self.half[0] if self.half else None
        later = after['parts'].get(('ELECTRIC', name)) if after else None
        now = later[1].get('now', {}) if later else part.now
        return now, part.brain, (self.past + i + self.base + 1) * self.sim.step_seconds

    def tables(self, d):
        """(table, mixture, life) of all frames so far."""
        if self.cache.get(d, (None,))[0] != self.version:
            rec, parts = self.records[d], self.points[d].parts
            self.cache[d] = self.version, (self._pile(d, 'table', rec['table']),
                                           self._pile(d, 'conc', rec['conc'], lambda c: display.mixtures(self.sim, parts, c)),
                                           self._pile(d, 'life', rec['life'], lambda x: np.nan_to_num(x, nan=-1.0)))
        return self.cache[d][1]

    def _pile(self, d, key, rows, change=None):
        """The rows of all frames as one array. Only those that came since the last time are added."""
        if not rows or key == 'conc' and not np.size(rows[0]):
            self.piles.pop((d, key), None)
            return np.zeros((0, 0, 0)) if key == 'table' else None
        n, (kept, same) = len(rows), self.piles.get((d, key), (None, []))
        # The same rows are the same objects. What was cut off and worked out again is not
        good = min(len(same), n)
        while good and same[good - 1] is not rows[good - 1]:
            good -= 1
        if good and same[0] is not rows[0]:
            good = 0
        new = [row if change is None else change(row) for row in rows[good:]]
        shape = np.shape(new[0]) if new else kept.shape[1:]
        if kept is None or len(kept) < n or kept.shape[1:] != shape:
            more = np.empty((n + n // 2 + 32, *shape))
            if good:
                more[:good] = kept[:good]
            kept = more
        if new:
            kept[good:n] = new
        self.piles[d, key] = kept, list(rows)
        return kept[:n]

    def warnings(self):
        out = list(self.first_notes) if self.sim else []
        for notes in self.notes:
            out += notes
        if self.sim:
            held = {d: (self.sim.record[d]['table'], self.sim.record[d]['pins']) for d in self.records}      # of a frame that is half done
            for d, rec in self.records.items():     # the ratings look at the whole run
                self.sim.record[d].update(table=rec['table'], pins=rec['pins'])
            self.sim.first = self.start + self.base
            out += self.sim.late_notes()
            for d, (table, pins) in held.items():
                self.sim.record[d].update(table=table, pins=pins)
            if self.sim.unsettled > 0.01 * len(self.states) * self.sim.steps:
                out.append(f"{self.sim.unsettled} steps did not fully settle, so treat those numbers "
                           "with care")
            out.append(self.color_note)
        out = [text for text in dict.fromkeys(out) if text]
        # What the last round found counts until this one has been as far
        if self.said and (self.lasting or self.ready() < last_frame(bpy.data.scenes[self.scene_name]) - self.start):
            known = {_worded(text) for text in out}
            out += [text for text in self.said if _worded(text) not in known]
        return out

    # ---- the oscilloscope

    def look_closer(self, scene, frame, seconds):
        """Work on a Close Up at a frame. Returns whether there is more to do."""
        net = scene.flow_net
        if 'ELECTRIC' not in self.points or net.scope.view != 'CLOSE' or not scope.places():
            self.probe = None
            return False
        i = int(np.clip(frame - self.base, 0, len(self.states) - 1))
        want = i, self.sim.serial, self.turned, net.scope.waves, net.scope.window, net.scope.follow
        if self.probe is None or self.probe['done']:
            if self.probe and self.probe['want'] == want:
                return False
            sim = model.Simulation(bpy.context)
            sim.begin()
            sim.adopt(self.states[i])
            for part in sim.parts['ELECTRIC'].values():
                part.obj = _Still(part.obj)
            fine, settle = ACCURACY[net.live_accuracy][2:]
            work = scope.tracing(sim, net.scope.waves, net.scope.window / 1000, fine, settle)
            self.probe = dict(want=want, done=False, work=work, names=[*self.sim.parts['ELECTRIC']], frame=self.start + self.base + i)
        end = time.perf_counter() + seconds
        old = self.setup.pose(self.probe['frame']) if self.setup.keyed else ()
        try:
            for found in self.probe['work']:
                if found:
                    data, dt, hertz = found
                    self.close_up = data, (len(data), dt, hertz, self.probe['frame'])
                    # What has already run through the screen stays as it was.
                    since = math.ceil(scope.phase(scene)) if _playing() and self.waves else -math.inf
                    same = [w for w in self.waves if w[1].shape[1] == data.shape[1]]
                    if turning() or time.perf_counter() - _state['taken'] < 1:
                        # Under a hand all of the screen follows at once. A pulse turned down to nothing stays a flat line beside the scale of the last one
                        since = -math.inf
                        self.waves = [(since, *w[1:]) for w in same if w[2][2]][-1:] if not hertz else []
                    else:
                        self.waves = [w for w in same if w[0] < since][-40:]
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

class _Still:
    """A part, or its settings, as it was at one moment: what a hand turns keeps its value, so that a close look at it makes sense."""

    def __init__(self, obj, part=False):
        own = {key: getattr(obj, key) for key in TURNS} if part else {'flow_part': _Still(obj.flow_part, True)}
        self.__dict__.update(own, _real=obj)

    def __getattr__(self, key):
        return getattr(self._real, key)

    def __getitem__(self, key):
        return self._real[key]

    def __contains__(self, key):
        return key in self._real

    def __eq__(self, other):
        return self._real == getattr(other, '_real', other)

    def __hash__(self):
        return hash(self._real)


def _worded(text):
    """A warning without its numbers, which are a little different every time."""
    return "".join(c for c in text if not c.isdigit() and c not in ".,-")


def seconds(scene):
    """Simulated seconds since the start, at the playhead."""
    return _run.seconds() if _run and _run.scene_name == scene.name else 0.0


def past(scene):
    """Frames of the earlier rounds of playback."""
    return _run.past if _run and _run.scene_name == scene.name else 0


def last_frame(scene):
    return scene.frame_preview_end if scene.use_preview_range else scene.frame_end


def board(scene, name):
    """(what the pins of a board do, its brain, seconds since the start) at the playhead."""
    if _run is None or _run.scene_name != scene.name:
        return {}, None, 0.0
    return _run.board(name, watch.frame(scene))


def wanted(scene):
    return scene is not None and scene.flow_net.live


def stored(net):
    """Whether the scene has a result from Calculate, which live mode leaves alone."""
    return any(obj and not obj.get('flow_live') for obj in (net.electric_field, net.fluid_field))


_playing = watch.playing


def _held():
    """Whether the user is in the middle of dragging something."""
    return any(op is not None and op.bl_idname.startswith(HOLDING) and not op.bl_idname.endswith("_watch") for w in bpy.context.window_manager.windows
               for op in getattr(w, 'modal_operators', ()))


def shaping():
    """Whether the user is moving, turning or resizing a part, with the mouse or by a value. Every step on the way would need a new
    simulation, so the old one goes on until the last."""
    if time.perf_counter() - _state['shaped'] < SHAPED:
        return True
    return any(op is not None and op.bl_idname.startswith("TRANSFORM_OT_") for w in bpy.context.window_manager.windows
               for op in getattr(w, 'modal_operators', ()))


def turning():
    """Whether the user is turning a knob or a slider of a part. The 3D animation waits meanwhile, so that the values can keep up."""
    return time.perf_counter() - _state['turned'] < _state['rest']


def hold():
    """A knob is in the hand, also while it stands still."""
    _state['turned'] = time.perf_counter()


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
    return max(watch.frame(scene) - scene.flow_net.frame_start, 0)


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
    run = _run
    if not run.layers:
        shine.show(scene)       # these follow a knob even while the rest waits
    elif time.perf_counter() - _state['lit'] > LIGHTS or again or not _playing():      # Blender draws the whole scene again for them
        _state['lit'] = time.perf_counter()
        shine.show(scene)
    if (turning() or shaping()) and _playing() and not run.layers:
        return
    field = scene.flow_net.electric_field
    now = run.slow if scene.flow_net.slow and run.slow and run.slow.ready else None
    if field and field.name in display.live:
        if display.live[field.name] is not (now or run):
            display.live[field.name], again = now or run, True
    run.show(scene, _spot(scene), again)
    if now:
        now.show(again)
    if run.layers:
        watch.redraw()


def _place(obj, depsgraph):
    """Something that changes with the shape or place of a part. An animated panel may move while all runs on."""
    shape = geometry.shape_of(obj, depsgraph)
    if obj.flow_part.role == 'SOLAR' and sun.moving(obj) and not sun.odd(obj):
        return shape.key[:2]
    return shape.serial


def _due(scene):
    """Whether the settings may have changed since they were read last. Blender tells of most changes. For the others, such as in a text,
    programs are asked every time, and all is read again now and then."""
    now = time.perf_counter()
    if _state['rough'] and not turning():
        return True
    programs = [brain.key_of(o) for o in bench.items(scene) if o.flow_bench.brain]
    if _state['lazy'] and not _state['touched'] and not _state['moved'] and programs == _state['programs'] \
            and now - _state['checked'] < (0.5 if pace.rests() > 0.5 else 2.0):
        return False
    _state.update(touched=False, checked=now, programs=programs)
    return True


def refresh(scene, create=True, seconds=None):
    """Bring the run up to date with the scene. Returns whether anything changed. With seconds a change may take several calls,
    and the run stays as it was until then."""
    global _run
    if _run is None or _run.scene_name != scene.name:
        _run = Run(scene)
    run = _run
    if run.next and seconds and not run.stale:
        return _take_over(scene, run, create, seconds)
    if run.next:
        run.next, _state['touched'] = None, True
    if run.setup and not run.stale and run.redo is None and not _due(scene):
        return False
    setup, settle = Setup(scene), _state['rough'] and not turning()
    if not run.stale and run.setup and run.setup.fixed == setup.fixed and not settle:
        if run.setup.turns != setup.turns and seconds and run.sim and run.states:
            spot = _spot(scene) if run.redo is None else min(_spot(scene), run.redo)
            run.redo = None
            _state.update(turned=time.perf_counter(), rough=True)
            # The next frame comes right away, so the one that shows needs no second reckoning. An own clock waits for that next one, so it stays
            run.turn(spot + _playing() * (2 if run.layers else 1), setup)
            return True
    if not run.stale and run.setup and run.setup.numbers == setup.numbers and not settle:
        if not _state['moved'] or turning():        # the model of a knob turns along, which is no move
            return False
        _state['moved'] = False
        depsgraph = bpy.context.evaluated_depsgraph_get()
        try:
            places = [_place(obj, depsgraph) for obj in setup.objs]
        except ValueError:
            places = None
        if places == run.places:
            return False
    first, spot = run.setup is None, _spot(scene)
    if run.redo is not None:        # an input counts from its own moment, also when the playhead has moved on since
        spot, run.redo = max(min(spot, run.redo), run.base), None
    _state.update(moved=False, rough=False)
    work = run.rebuilding(scene, spot, setup, create)
    if seconds and run.sim and run.states and not run.stale:
        run.next = work
        return _take_over(scene, run, create, seconds)
    for _pause in work:
        pass
    _taken(scene, run, create, first)
    return True


def _take_over(scene, run, create, seconds):
    """Go on with a change of the scene for a moment. Returns whether it is done."""
    work, end = run.next, time.perf_counter() + seconds
    for _pause in work:
        run.next = work
        if time.perf_counter() > end:
            return False
    run.next = None
    _taken(scene, run, create, False)
    return True


def _taken(scene, run, create, first):
    _state['taken'] = time.perf_counter()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    try:
        run.places = [_place(obj, depsgraph) for obj in run.setup.objs]
    except ValueError:
        run.places = None
    if create:
        _dress(scene, run)
        shine.sync(scene)
        if first and run.sim:
            _open(scene, run)
    _show(scene, True)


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
    for area in (a for s in {screen, *(w.screen for w in bpy.context.window_manager.windows)} for a in s.areas):
        if area.type == 'VIEW_3D' and area.spaces.active.shading.type == 'SOLID':
            area.spaces.active.shading.type = 'MATERIAL'


def _follow(scene, seconds):
    """Show the current frame, working out what is missing."""
    run, f = _run, _spot(scene)
    end = last_frame(scene) - scene.flow_net.frame_start
    begin = (scene.frame_preview_start if scene.use_preview_range else scene.frame_start) - scene.flow_net.frame_start
    # Playback may leave out frames, so it need not have been at the very last one
    looped = not watch.own(scene) and f < run.last and run.last > end - 0.2 * (end - begin) and f < begin + 0.2 * (end - begin)
    if scene.flow_net.run_length == 'ENDLESS' and looped and run.sim and run.states and (_playing() or _state['loop']):
        run.wrap(f)
    elif 0 < f < run.base and run.back_to(f):
        pass
    elif f < run.base or f == 0 and run.last and run.edited and not run.layers:
        _restart(scene)
    run.last = f
    if run.sim is None:
        return
    if f >= run.ready():
        run.compute(f - run.ready() + 1, seconds)
        run.make_room(scene)
    if scene.flow_net.slow and seconds is None:
        _slow(scene, None)
    _show(scene)


def _restart(scene):
    """Start over from the first frame, with the settings as they are now."""
    run = _run
    run.cut(0)
    run.base = run.past = 0
    run.rebuild(scene, 0, Setup(scene), False)


def beat(scene):
    """Show the next picture of an endless run, which has its own clock. Returns whether a new frame began."""
    run = _run
    if run is None or run.scene_name != scene.name or run.stale or run.sim is None or not run.states:
        watch.advance(scene, 0)
        return False
    before = watch.frame(scene)
    if not watch.advance(scene, math.inf if scene.flow_net.slow else run.ready()):
        return False
    new = watch.frame(scene) != before
    if new or scene.flow_net.slow:
        _follow(scene, 0.0)
    return new


@timed("Live simulation")
def tick():
    """Runs again and again while Blender waits for the user."""
    try:
        return _tick()
    except ReferenceError:      # something was deleted meanwhile
        if _run:
            _run.stale = True
        return 0.05
    except Exception:           # Blender never calls a timer again that has failed
        traceback.print_exc()
        if _run:
            _run.stale = True
        return 1.0


def _tick():
    scene = bpy.context.scene
    if not scene.flow_net.dressed:
        from . import defaults
        defaults.dress(scene)
    if not wanted(scene) or bpy.app.is_job_running('RENDER'):
        return 0.25
    net = scene.flow_net
    if stored(net):
        set_live(net, False)
        return 0.25
    objs = model.parts_in(scene)
    if len(objs) < 2 and _run is None and not any(o.flow_bench.kind == 'CONTROLLER' for o in objs) or bpy.context.mode != 'OBJECT':
        return 0.25
    if _held() and (_run is None or not _run.points or _missing(net)):
        return 0.1      # making objects now could upset what the user is doing
    if watch.own(scene):
        watch.take_over()
    now, playing = time.perf_counter(), _playing()
    hand = pace.rests() < 0.4 or _held()       # then the window has to follow the mouse, and this can wait
    spare = min(max(SHARE * (now - _state['at']), 0.004), 0.06) if playing else HAND if hand else IDLE
    _state.update(busy=True, rest=min(max(REST, 3 * (now - _state['at'])), 1.2) if playing else REST, at=now)     # longer where drawing is slow
    try:
        wait = _run is not None and _run.sim is not None and not _run.stale and shaping()
        if wait and _run.next:
            _run.next = None        # what it takes over is out of date already
            _state.update(touched=True, moved=True)
        changed = not wait and refresh(scene, seconds=max(spare, CHANGE[hand]))
        run = _run
        if wait and not playing:
            return 0.05
        if run.sim is None:
            _tell(net, run)
            return 0.1
        if playing and run.layers and run.ready() <= _spot(scene) + 1:
            spare = max(spare, BEHIND)
        _follow(scene, spare)
        more = bool(run.next)
        end = _goal(scene, run)
        if not more and run.ready() < end and (run.layers or not run.setup.driven) and run.make_room(scene):
            run.compute(end - run.ready(), spare)
            more = run.ready() < end
            if net.run_length == 'FIT' and not turning():
                _fit(scene, run, end)
            if not more and not playing:
                _show(scene, True)     # with the final range of colours
                nodes.redraw()
        closer = (not run.next or run.probe and not run.probe['done']) and run.look_closer(scene, _spot(scene), max(spare, IDLE) if turning() else spare)
        if not run.next and _slow(scene, spare):
            closer = True
            if run.slow.done:
                _show(scene, True)
                nodes.redraw()
        if (changed or not more) and not turning():
            _tell(net, run)
        if changed:
            nodes.redraw()
        if not (changed or playing or more or closer or _held()):
            closer = fix.work(bpy.context, spare)
        if changed or playing or more or closer:
            _state['calm'] = time.perf_counter()
        calm = time.perf_counter() - _state['calm'] > 1
        return 0.02 if playing else (0.012 if hand else 0.0) if more or closer else 0.1 if calm else 0.05
    finally:
        _state['busy'] = False


def _goal(scene, run):
    """How many frames are worth working out ahead."""
    net = scene.flow_net
    if watch.own(scene):
        return _spot(scene) + (2 if turning() or shaping() or run.setup.driven else AHEAD)
    if turning() or shaping():      # what lies ahead changes again right away
        return min(_spot(scene) + 1, last_frame(scene) - net.frame_start + 1)
    if net.run_length != 'FIT' or not run.programs():
        return last_frame(scene) - net.frame_start + 1
    over = run.over()
    most = math.ceil(net.fit_most * scene.render.fps / scene.render.fps_base)
    return min(most, over) if over else most


def _fit(scene, run, end):
    """Make the timeline as long as the programs run. While they are worked out ahead it grows along."""
    if not run.programs():
        return
    last = scene.flow_net.frame_start + (end if run.ready() >= end or run.full else max(run.ready(), _state['least'])) - 1
    if run.ready() < end and last <= scene.frame_end:
        return
    if scene.frame_end != last:
        scene.frame_end = last
        if scene.use_preview_range:
            scene.use_preview_range = False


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
    ready, end = _run.ready(), _spot(scene) + 2 if watch.own(scene) else last_frame(scene) - scene.flow_net.frame_start + 1
    use = f"{_run.used() / 1e6:.0f} of {scene.flow_net.memory} MB"
    if _run.last or _run.past:
        return f"Has run for {clock(_run.seconds())}, {use}"
    if watch.own(scene):
        return "Ready to play" if ready >= end else "Getting ready"
    return f"Ready to play up to frame {_run.start + ready - 1}" if ready < end else "Ready to play"


def baked_size(scene):
    """About how many bytes a result of Calculate adds to the file, or 0 while nobody knows."""
    if _run is None or _run.scene_name != scene.name or not _run.points:
        return 0
    points = sum(len(p.place) for p in _run.points.values())
    routes = sum(len(r.paths) for r in _run.routes.values())
    return scene.flow_net.frames * (BAKED_POINT * points + BAKED_ROUTE * routes)


def clock(seconds):
    """Such as 1:05, 2:03:10 or 4 d 02:10."""
    s = int(seconds + 1e-6)
    if s >= 86400:
        return f"{s // 86400} d {s % 86400 // 3600:02}:{s % 3600 // 60:02}"
    return f"{s // 3600}:{s % 3600 // 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"


def press(context, obj, key):
    """Turn a setting of a part on or off. During a run that will be played again it becomes keyframes."""
    scene, net, part = context.scene, context.scene.flow_net, obj.flow_part
    path, frame = f"flow_part.{key}", watch.frame(scene)
    keyed = not watch.own(scene) and any(p == path for p, _curve in _curves(obj)[0])
    if keyed or net.live and net.record_inputs and net.run_length != 'ENDLESS' and _playing():
        if not keyed and frame > net.frame_start:
            obj.keyframe_insert(path, frame=net.frame_start)
        setattr(part, key, not getattr(part, key))
        obj.keyframe_insert(path, frame=frame)
        redo(scene, frame - net.frame_start)
    else:
        setattr(part, key, not getattr(part, key))


def turn(context, obj, key, value, first=False):
    """Give a setting of a part another value while it is in the hand. first: the first change since it was taken, so that a recorded turn begins here."""
    scene, net, part = context.scene, context.scene.flow_net, obj.flow_part
    path, frame = f"flow_part.{key}", watch.frame(scene)
    keyed = not watch.own(scene) and any(p == path for p, _curve in _curves(obj)[0])
    if keyed or net.live and net.record_inputs and net.run_length != 'ENDLESS' and _playing():
        if first and frame > net.frame_start:       # it holds its old value up to now
            if not keyed:
                obj.keyframe_insert(path, frame=net.frame_start)
            obj.keyframe_insert(path, frame=frame - 1)
        setattr(part, key, value)
        obj.keyframe_insert(path, frame=frame)
        redo(scene, frame - net.frame_start)
    else:
        setattr(part, key, value)


def redo(scene, frame=None):
    """What a program or a part gets has changed from a frame on, or from the one that shows now."""
    if _run and _run.scene_name == scene.name and _run.sim:
        frame = _run.last if frame is None else frame
        _run.redo = frame if _run.redo is None else min(frame, _run.redo)


def restart(scene):
    """Everything starts from zero: levels, charges and programs. The playhead goes to the start."""
    if _run is None or _run.scene_name != scene.name:
        return
    brain.restart(scene)
    _state['busy'] = True           # so that the jump does not count as a loop
    try:
        if watch.own(scene):
            watch.go(scene, scene.flow_net.frame_start)
        else:
            scene.frame_set(scene.frame_preview_start if scene.use_preview_range else scene.frame_start)
    finally:
        _state['busy'] = False
    _restart(scene)
    _run.last = 0
    _follow(scene, LATE)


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
    flow_view.forget()
    watch.reset()
    _state['moved'] = _state['touched'] = True
    display.live.clear()


def repaint(scene):
    """The user picked other colours."""
    if _run and _run.sim and not _run.stale and _run.scene_name == scene.name:
        _show(scene, True)
        _run.told = None


# ---- handlers

@persistent
@timed("Live on frame")
def _on_frame(scene, _depsgraph=None):
    if not wanted(scene) or _state['busy'] or stored(scene.flow_net):
        return
    if watch.own(scene):        # only what is animated has other values now
        _state['touched'] = True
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
@timed("Live on change")
def _on_change(_scene, depsgraph):
    sun.changed(depsgraph.updates)
    if not _state['touched'] and any(_ours(u.id) for u in depsgraph.updates):
        _state['touched'] = True
    # While parts wait for the end of a move, the time of the latest step counts
    if (not _state['moved'] or _state['lazy'] and not _state['busy']) and any(
            u.is_updated_transform or u.is_updated_geometry for u in depsgraph.updates
            if isinstance(u.id, bpy.types.Object) and u.id.type == 'MESH' and u.id.original.flow_part.role != 'NONE'):
        _state['moved'] = True
        if _state['lazy'] and not _state['busy']:
            _state['shaped'] = time.perf_counter()


def _ours(thing):
    """Whether a change of this may change the numbers. The objects that show the network change at every frame."""
    if isinstance(thing, (bpy.types.Mesh, bpy.types.Material, bpy.types.NodeTree, bpy.types.Image)):
        return False
    return 'flow_kind' not in thing if isinstance(thing, (bpy.types.Object, bpy.types.Light)) else True


@persistent
def _before_swap(*_):
    if _run:
        _run.half = _run.next = None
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
