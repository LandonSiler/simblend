# SPDX-License-Identifier: GPL-3.0-or-later
"""The oscilloscope, an editor of its own that fits in any area or window. scope_view.py draws it.

Blender has no way to add a new kind of editor, but every kind of node tree shows up as one.
So the oscilloscope is a node editor for a tree that never exists, and draws over its space.

Roll and Whole Run draw the values that are stored for every frame. One wave of the mains is
far shorter than a frame, so Waves works the network out again in tiny steps, starting from
the state that it had at one frame.
"""
import json
import math

import bpy
import numpy as np

from . import bench, clock, display, model, slow
from .solver import together

STEPS = 320         # in each wave
SETTLE = 4          # waves that pass before the picture begins
CALM = 1e-4         # of the largest value: a circuit that changes less than this until the end is left as it is
EDITOR = 'FlowScopeTree'
STEPPING = {'RESISTOR', 'INDUCTOR', 'DIODE', 'TRANSISTOR'}      # the volts before and after these say more than the difference
UNITS = {'VOLTS': "V", 'AMPS': "A", 'WATTS': "W", 'INPUT': "V", 'OUTPUT': "V", 'RIPPLE': "V"}


# ---- the short run in tiny steps

def capture(context, frame):
    """Trace a few waves at a frame and keep them with the electric result."""
    net, scene = context.scene.flow_net, context.scene
    field = net.electric_field
    if field is None or 'flow_states' not in field:
        raise ValueError("Calculate a network with electricity first")
    spot = int(np.clip(frame - field['flow_frame_start'], 0, field['flow_frames'] - 1))
    home, at = scene.frame_current, field['flow_frame_start'] + spot
    try:
        if home != at:
            scene.frame_set(at)
        sim = model.Simulation(context)
        sim.lit, parts = at, sim.parts['ELECTRIC']
        if list(parts) != list(field['flow_part_names']):
            raise ValueError("The network has changed, so calculate it again first")
        kept = np.array(field['flow_states'][:]).reshape(
            field['flow_frames'], len(parts), len(model.STATE) + 1)[spot]
        for part, row in zip(parts.values(), kept):
            for key, value in zip(model.STATE, row):
                setattr(part, key, bool(value) if key in {'blown', 'pulled'} else float(value))
            if part.role == 'BATTERY':
                part.energy = float(row[-1])
        for name, rows in json.loads(field.get('flow_minds', "{}")).items():
            for key, value in rows[spot].items():
                setattr(parts[name], key, value)
        traces, dt, hertz = trace(sim, net.scope.waves, net.scope.window / 1000)
    finally:
        if scene.frame_current != home:
            scene.frame_set(home)
    field['flow_scope'] = traces.ravel().tolist()
    field['flow_scope_info'] = [float(traces.shape[0]), dt, hertz, float(at)]
    return sim


def trace(*args):
    """The whole result of tracing() at once."""
    for found in tracing(*args):
        pass
    return found


def tracing(sim, waves, window, fine=STEPS, settle=SETTLE, watch=None):
    """Follow the electricity in steps far shorter than a wave.

    Gives None after every step, so a caller can do something else in between, and at last
    (values, step length, frequency). The values are (steps, parts, 4): volts, amps and the volts
    to ground on the In side and on the Out side. Without alternating current or PWM they cover window seconds. watch gets
    (network, potentials, flows, step length) of every one of these steps.
    """
    net = sim.net
    slow = net.time_scale / (sim.scene.render.fps / sim.scene.render.fps_base) / net.substeps
    sim.clock, sim.starved, sim.step_seconds = 0.0, {}, slow * net.substeps
    parts = list(sim.parts['ELECTRIC'].values())
    head, q, network = yield from _quiet(sim._apart(sim._settling_links, None, slow))
    fresh = [p for p in parts if p.role == 'MCU' and not p.now]
    if fresh:       # at the very start a board has not told its pins what to do yet
        for part in fresh:
            bench.remember(part, head)
            bench.decide(part, 0.0)
        head, q, network = yield from _quiet(sim._apart(sim._settling_links, None, slow))
    hertz = max((p.hertz for p in parts), default=0.0)
    chops = [beat for beat in map(bench.beat, parts) if beat]
    pulses = bool(chops) and not (hertz and net.scope.follow == 'WAVES')
    root = math.sqrt(2)
    if pulses:      # let the capacitors find their level within this one frame
        for turn in range(6):
            for part in parts if turn else ():
                sim._hold(part, head, q, slow / 6)
            head, q, network = yield from _quiet(sim._apart(sim._settling_links, q, slow / 6))
            yield None
    for part in parts:
        s = part.obj.flow_part
        if part.off:
            continue
        if pulses:      # thousands of times faster than any wave, so AC stays an RMS value here
            sim._hold(part, head, q, slow / 6)
            continue
        ends = [network.wave_head[n] for n in part.nodes] if network.alternating else [0, 0]
        if part.kinds[0] == 'AC':
            if part.role == 'CAPACITOR':
                part.charge = root * (ends[0] - (ends[1] if part.through else 0)).imag
            elif part.role == 'INDUCTOR':
                part.amps = root * network.wave_q[part.main].imag
            elif part.role == 'MOTOR':
                part.load = min(head[part.nodes[0]] / max(abs(q[part.main]), 1e-9), 1e9)
        if part.role == 'RECTIFIER' and part.splits:
            part.charge = float(head[part.nodes[1]])
    if pulses:
        hertz = min(beat[0] for beat in chops)
        yield from _follow_pulses(sim, parts, chops, hertz, waves, fine, settle, watch)
        return
    if hertz:
        dt, count, skip = 1 / hertz / fine, int(waves * fine) + 1, settle * fine
    else:
        dt, count, skip = window / 800, 801, 0
    out = np.zeros((count, len(parts), 4))
    sim.instant = 0.0
    loops = _loops(sim, parts, dt, lambda p: p.hertz, hertz, fine)
    for step in _steps(loops, skip, count, fine, watch):
        sim.instant = step * dt
        for loop in loops:
            with loop:
                if not loop.rests:
                    loop.take(*_bridged(sim, loop, dt))
        _note(loops, step, out[step - skip] if step >= skip else None, watch, dt)
        for loop in loops:
            with loop:
                if not loop.rests:
                    sim._advance('ELECTRIC', *loop.found, dt)
        yield None
    sim.instant = None
    _done(sim)
    yield out, dt, hertz


def _quiet(work):
    """The pauses of a part of the simulation, as those of tracing()."""
    while True:
        try:
            next(work)
        except StopIteration as end:
            return end.value
        yield None


class _Loop:
    """One circuit that is followed in tiny steps. Use it in a with statement, so that the simulation works on it alone.

    beats: how often what swings or pulses in it does so in a second. A circuit without any is left alone as soon as all that it
    would still do until the end is too little to see. One whose waves have become the same repeats the last of them."""

    def __init__(self, sim, circuit, parts, beats, hertz, fine):
        self.sim, self.circuit, self.moves = sim, circuit, bool(beats)
        self.whole = bool(hertz and beats) and all(abs(b / hertz - round(b / hertz)) < 1e-9 for b in beats)
        own = {id(p) for p in circuit.parts} if circuit else None
        self.fine = fine                # steps in a wave
        self.parts = [(k, p) for k, p in enumerate(parts) if own is None or id(p) in own]
        self.places = [k for k, _p in self.parts]
        self.bridges = [p for _k, p in self.parts if p.splits and not p.off]
        self.found = self.q = None      # (network, potentials, flows) of the newest step, and the flows that the next one starts from
        self.same, self.still = 0, False
        self.left = 0                   # steps until the end
        self.rows, self.wave, self.again = [], None, False      # of this wave, all of the last one, whether the next ones are like it
        self.repeats = False            # whether that wave is used instead of working out more
        self.plain = None               # what it shows while it is still

    def __enter__(self):
        self.sim.only = self.circuit

    def __exit__(self, *_error):
        self.sim.only = None

    @property
    def rests(self):
        return self.still or self.repeats

    def take(self, network, head, q):
        if not self.moves and self.q is not None:
            calm = _alike(head, self.found[1], self.left, 1e-7) and _alike(q, self.q, self.left, 1e-9)
            self.same = self.same + 1 if calm else 0
            self.still = self.same > 2
        self.found, self.q = (network, head, q), q

    def row(self, at):
        """What its parts show now. at: the step within the wave."""
        if self.repeats:
            return self.wave[at]
        if self.still and self.plain is not None:
            return self.plain
        _network, head, q = self.found
        self.plain = np.array([_probe(part, head, q) for _k, part in self.parts], float)
        return self.plain

    def turn(self, waves):
        """A wave is over. Compare it with the one before. waves: how many are still to come."""
        if self.repeats or not self.whole:
            return
        wave, self.rows = np.array(self.rows), []
        if self.wave is not None and len(wave) == len(self.wave):
            size = np.abs(wave).max(axis=0)
            size = np.maximum(size, 1e-5 * size.max(axis=0))
            self.again = bool((np.abs(wave - self.wave) * max(waves, 1) <= CALM * size + 1e-12).all())
        self.wave = wave


def _alike(now, old, times, least):
    """Whether values that go on changing as they just did would still look the same in the end."""
    size = np.abs(now)
    return bool((np.abs(now - old) * times <= CALM * np.maximum(size, 1e-5 * size.max(initial=0.0)) + least).all())


def _loops(sim, parts, dt, beat, hertz, fine):
    """A loop for each circuit. Tells them first where their numbers are, which is not the same at one moment as for averages."""
    def own(some):
        return [b for b in map(beat, some) if b]
    if len(sim.circuits) < 2:
        return [_Loop(sim, None, parts, own(parts), hertz, fine)]
    sim._build('ELECTRIC', dt)
    return [_Loop(sim, c, parts, own(c.parts), hertz, fine) for c in sim.circuits]


def _steps(loops, skip, count, fine, watch):
    """The steps to work out. Once all is settled, the rest of the waves before the picture is left out."""
    step = 0
    while step < skip + count:
        for loop in loops:
            loop.left = skip + count - step
        yield step
        step += 1
        if step % fine == 0:
            for loop in loops:
                loop.turn((skip + count - step) / fine)
                loop.repeats = loop.again and not watch
            if step < skip and all(loop.still or loop.again for loop in loops):
                step = skip


def _done(sim):
    for circuit in sim.circuits:
        circuit.within = None


def _note(loops, step, row, watch, dt):
    """Write down what every part shows at this moment. row is None before the picture begins."""
    for loop in loops:
        if row is None and (loop.rests or not loop.whole):
            continue
        now = loop.row(step % loop.fine)
        if loop.whole and not loop.rests:
            loop.rows.append(now)
        if row is not None:
            row[loop.places] = now
    if watch and row is not None:
        watch(*(loops[0].found if len(loops) == 1 else together([loop.found for loop in loops])), dt)


def _bridged(sim, loop, dt):
    """One short step, with each rectifier bridge turned the way that the wave has now."""
    q = loop.q
    for _ in range(3):
        network = sim._build('ELECTRIC', dt)
        network.q = q
        head, q = network.solve()
        wrong = [p for p in loop.bridges if head[p.nodes[0]] * p.sign < -1e-9]
        for part in wrong:
            part.sign = -part.sign
        if not wrong:
            break
    return network, head, q


def _edges(beats, seconds):
    """When the switches of these (pulses a second, shares of the time) turn on or off."""
    edges = set()
    for own, shares in beats:
        for turn in range(int(seconds * own + 1e-6) + 2):
            edges |= {edge / own for share in shares for edge in (turn + share / 2, turn + 1 - share / 2)}
    return sorted(edges)


def _follow_pulses(sim, parts, chops, hertz, waves, fine, settle, watch=None):
    """The same for PWM. Steps end just where a switch turns on or off, so no pulse gets too long."""
    dt, count, skip = 1 / hertz / fine, int(waves * fine) + 1, settle * fine
    out = np.zeros((count, len(parts), 4))
    sim.phase = 0.0
    loops = _loops(sim, parts, dt, lambda p: (bench.beat(p) or (0.0,))[0], hertz, fine)
    for loop in loops:
        loop.at, loop.cuts = 0, ()
        beats = [beat for beat in (bench.beat(p) for _k, p in loop.parts) if beat]
        loop.edges = _edges(beats, (settle + waves) / hertz)
        if beats:
            own = min(beat[0] for beat in beats)
            with loop:
                yield from _balance(sim, [p for _k, p in loop.parts], own, fine, _edges(beats, 1 / own), beats)
    for step in _steps(loops, skip, count, fine, watch):
        start, stop = step * dt, (step + 1) * dt
        for loop in loops:
            if loop.rests:
                continue
            loop.cuts, edges = [start], loop.edges
            while loop.at < len(edges) and edges[loop.at] < stop:
                if edges[loop.at] > start + 1e-6 * dt:
                    loop.cuts.append(edges[loop.at])
                loop.at += 1
            loop.cuts.append(stop)
            one, two = loop.cuts[:2]
            sim.phase = (one + two) / 2
            with loop:
                loop.take(*_solve(sim, two - one, loop.q))
        sim.phase = (start + min((loop.cuts[1] for loop in loops if not loop.rests), default=stop)) / 2
        _note(loops, step, out[step - skip] if step >= skip else None, watch, dt)
        for loop in loops:
            if loop.rests:
                continue
            with loop:
                for k, (one, two) in enumerate(zip(loop.cuts, loop.cuts[1:])):
                    sim.phase = (one + two) / 2
                    if k:
                        loop.take(*_solve(sim, two - one, loop.q))
                    sim._advance('ELECTRIC', *loop.found, two - one)
        yield None
    sim.phase = None
    _done(sim)
    yield out, dt, hertz


def _solve(sim, dt, q):
    """One short step. A transistor that a board steers switches within it."""
    steered = [p for p in sim._electric() if p.role == 'TRANSISTOR' and (p.bench or sim.pulsed) and not p.off]
    for _turn in range(20 if steered else 1):
        network = sim._build('ELECTRIC', dt)
        network.q = q
        head, q = network.solve()
        if max((sim._relink(network, p, head, q, False) for p in steered), default=0) < 1e-3:
            break
    return network, head, q


def _balance(sim, parts, hertz, fine, edges, chops):
    """Take away the small swing that is left when the averages do not quite fit the pulses.

    Works out one pulse, and one more for a nudge to each capacitor and coil. Those tell at
    which values a pulse would end just as it began. What is still charging is left alone.
    """
    held = [(p, 'charge') for p in parts if p.role == 'CAPACITOR' and p.kinds[0] != 'AC' and not p.off] \
        + [(p, 'amps') for p in parts if p.role == 'INDUCTOR' and p.kinds[0] != 'AC' and not p.off]
    if not 0 < len(held) <= 8 or len({beat[0] for beat in chops}) > 1:
        return
    begin = np.array([getattr(p, key) for p, key in held])
    kept = [(p, {key: getattr(p, key) for key in model.KEPT if hasattr(p, key)}) for p in parts]
    cuts = sorted({k / hertz / fine for k in range(fine + 1)} | {e for e in edges if e < 1 / hertz})

    def after(values):
        for (part, key), value in zip(held, values):
            setattr(part, key, float(value))
        q = None
        for one, two in zip(cuts, cuts[1:]):
            if two - one < 1e-6 / hertz / fine:
                continue
            sim.phase = (one + two) / 2
            network, head, q = _solve(sim, two - one, q)
            sim._advance('ELECTRIC', network, head, q, two - one)
            yield None
        yield np.array([getattr(p, key) for p, key in held])

    def run(values):
        for found in after(values):
            if found is None:
                yield None
        ends.append(found)

    ends = []
    yield from run(begin)
    nudge = 1e-3 * np.maximum(np.abs(begin), 1e-3)
    for k in range(len(held)):
        yield from run(begin + nudge * (np.arange(len(held)) == k))
    grown = np.stack([(end - ends[0]) / size for end, size in zip(ends[1:], nudge)], 1)
    try:
        better = begin + np.linalg.solve(np.eye(len(held)) - grown, ends[0] - begin)
    except np.linalg.LinAlgError:
        better = begin
    small = np.abs(better - begin) < 0.02 * np.abs(begin) + 1e-3 * np.abs(begin).max()
    for part, values in kept:
        for key, value in values.items():
            setattr(part, key, value)
    if small.all():
        for (part, key), value in zip(held, better):
            setattr(part, key, float(value))
    sim.phase = None


def _probe(part, head, q):
    """Volts, amps and the volts to ground on the In and Out side of a part at one instant."""
    here = head[part.nodes[0]]
    if part.role in model.TUBES:
        flows = [q[row[0]] for row in part.segments]
        return here, max(flows, key=abs, default=0.0), here, here
    there, amps = head[part.nodes[1]] if len(part.nodes) > 1 else here, q[part.main]
    if part.off:
        return here, 0.0, here, there
    if len(part.nodes) > 1 and part.role in {'SENSOR', 'POTENTIOMETER'}:
        return there, amps, here, there
    if part.role in model.LINKED or part.splits:
        if part.role == 'RECTIFIER' and part.splits and part.second is not None:
            amps = amps - q[part.second]        # what its own capacitor takes stays inside
        if part.role == 'PWM':
            amps = amps + q[part.second]        # through its transistor or its diode
        return there, amps, here, there
    return here - there if len(part.nodes) > 1 else here, amps, here, there


# ---- what to show

_cache = {}


def _close_up(field):
    """(values, info) of the last capture, or None."""
    now = display.live.get(field.name) if field.get('flow_live') else None
    if now:
        return now.close_up
    if 'flow_scope' not in field:
        return None
    key = (field.name, field.data.name, field.get('flow_stamp', 0), tuple(field['flow_scope_info']),
           field.get('flow_scope_stamp', 0))
    if _cache.get('key') != key:
        steps = int(field['flow_scope_info'][0])
        _cache.update(key=key, data=np.array(field['flow_scope'][:]).reshape(steps, len(field['flow_part_names']), -1))
    return _cache['data'], field['flow_scope_info'][:]


def channels(context, field):
    """[(name, what)] to show now, or a note."""
    scope, names = context.scene.flow_net.scope, list(field['flow_part_names'])
    if any(row.part for row in scope.traces):
        wanted = [(row.part.name, row.show) for row in scope.traces if row.use and row.part and row.part.name in names]
        return wanted or "No channel is on"
    obj = context.view_layer.objects.active
    if obj is None or obj.name not in names:
        return "Select an electric part, or add channels"
    return [(obj.name, what) for what in usual(field['flow_part_roles'][names.index(obj.name)])]


def usual(role):
    """What tells the most about a part."""
    if role in model.LINKED:
        return 'INPUT', 'VOLTS', 'AMPS'
    if role in STEPPING:        # both of its sides, as you would hold two probes there
        return 'INPUT', 'OUTPUT', 'AMPS'
    return 'VOLTS', 'AMPS'


def meant(role, what, free=False):
    """(short words for where a signal is measured, whether it is between the two sides of the part).

    free: nothing is connected to its Out side, so that leads to ground."""
    if what == 'INPUT':
        return "volts coming in, to ground", False
    if what == 'OUTPUT' or what == 'VOLTS' and role in model.LINKED | {'SENSOR', 'POTENTIOMETER'}:
        return "volts going out, to ground", False
    if what == 'VOLTS':
        return ("volts across it, In minus Out", True) if role in display.IN_LINE and not free else ("volts to ground", False)
    return {'AMPS': "amps through it", 'WATTS': "watts", 'RIPPLE': "ripple, the swing of its volts"}[what], False


def picked(data, k, what):
    """The values of one channel out of a close look (steps, parts, volts amps in out)."""
    volts = data[:, k, 0]
    if what == 'WATTS':
        return volts * data[:, k, 1]
    if what == 'RIPPLE':
        return volts - volts.mean()
    at = {'VOLTS': 0, 'AMPS': 1, 'INPUT': 2, 'OUTPUT': 3}[what]
    return data[:, k, at if at < data.shape[2] else 0]


def rows_of(table, k, role, what):
    """The values of one channel at every frame."""
    key = {'AMPS': 'flow', 'WATTS': 'watts', 'INPUT': 'entry', 'OUTPUT': 'exit', 'RIPPLE': 'ripple'}.get(
        what, 'across' if role in display.IN_LINE else 'pot')
    if key == 'watts' and role in display.IN_LINE:
        key = 'loss'
    at = model.COLUMNS.index(key)
    if at >= table.shape[2]:        # calculated before version 0.15.0
        at = model.COLUMNS.index('across' if what == 'INPUT' else 'pot') if key in {'entry', 'exit'} else 0
    return table[:, k, at]


def run_of(context, field):
    """(table, first frame) of what is worked out so far."""
    now = display.live.get(field.name)
    if hasattr(now, 'swing'):       # slow motion shows one moment, the run goes on behind it
        return now.run.tables('ELECTRIC')[0], now.run.span()[0]
    return display.table_of(field)[0], display.span(field)[0]


def moment(scene, frame):
    """'at frame 40', or the time where the timeline stands still."""
    if not clock.own(scene):
        return f"at frame {frame:.0f}"
    return f"{seconds_text((frame - scene.flow_net.frame_start) * scene.flow_net.time_scale / slow.fps(scene))} into the run"


def frame_of(scene):
    return scene.flow_net.slow_frame if scene.flow_net.slow else clock.frame(scene)


def extent(scene, field, first, count):
    """(first frame, number of frames) that the whole run is going to have."""
    if not field.get('flow_live'):
        return first, count
    start = scene.flow_net.frame_start
    return start, max(scene.frame_end - start + 1, first + count - start, 2)


def phase(scene):
    """How many waves have run through the screen up to now."""
    if scene.flow_net.slow:
        return sum(slow.place(scene))
    from . import live
    return (live.past(scene) + clock.exact(scene) - scene.flow_net.frame_start) / slow.fps(scene) * scene.flow_net.scope.rate


def field_of(context):
    """The electric network, or None while there is nothing to measure."""
    field = context.scene.flow_net.electric_field
    return None if field is None or field.get('flow_live') and field.name not in display.live else field


def lines(context):
    """All that is known of the signals on show: (title, seconds, [(name, what, values)], share of the
    playhead) or a note."""
    net, field = context.scene.flow_net, field_of(context)
    if field is None:
        return "Connect some electric parts to see their signals"
    wanted = channels(context, field)
    if isinstance(wanted, str):
        return wanted
    names, roles = list(field['flow_part_names']), list(field['flow_part_roles'])
    if net.scope.view == 'CLOSE':
        found = _close_up(field)
        if found is None:
            return "Working it out" if field.get('flow_live') else \
                "Click Capture in the sidebar to look closer at this frame"
        data, (steps, dt, hertz, at) = found
        if data.shape[1] != len(names):
            return "Working it out"
        kind = "steady" if not hertz else f"{hertz:g} Hz" if hertz < 1000 else f"{hertz / 1000:g} kHz"
        return f"Waves {moment(context.scene, at)}, {kind}", (steps - 1) * dt, \
            [(name, what, picked(data, names.index(name), what)) for name, what in wanted], None
    table, first = run_of(context, field)
    if not len(table):
        return "Working it out"
    out = [(name, what, rows_of(table, names.index(name), roles[names.index(name)], what)) for name, what in wanted]
    start, count = extent(context.scene, field, first, len(table))
    title = "Whole Run" + (", AC as RMS values" if table.shape[2] > 8 and table[:, :, 8].any() else "")
    return title, (count - 1) * field['flow_seconds_per_frame'], out, \
        min(max((frame_of(context.scene) - start) / max(count - 1, 1), 0), 1)


# ---- numbers and words

def _round(x):
    """The next 1, 2 or 5 step."""
    if x <= 0:
        return 1.0
    power_ = 10 ** math.floor(math.log10(x))
    return next(k * power_ for k in (1, 2, 5, 10) if k * power_ >= x * 0.9999)


def scale_of(sets, count=8):
    """(units per division, value at the lowest line) for that many divisions."""
    low = min(min(float(v.min()) for v in sets), 0.0)
    high = max(max(float(v.max()) for v in sets), 0.0)
    if low > -0.02 * high:      # small undershoots do not need half the screen
        step = _round(max(high, 1e-9) / (0.94 * count))
        return step, 0.0
    if high < -0.02 * low:
        step = _round(-low / (0.94 * count))
        return step, -count * step
    step = (high - low) / count
    while True:         # zero stays on a line
        step = _round(step)
        under = math.ceil(-low / step - 0.02)
        if under + math.ceil(high / step - 0.02) <= count:
            return step, -under * step
        step *= 1.01


def seconds_text(x):
    for size, unit in ((86400, "days"), (3600, "h"), (60, "min"), (1, "s"), (1e-3, "ms")):
        if x >= size * 0.9995:
            return f"{x / size:.3g} {unit}"
    return f"{x * 1e6:.3g} us"


def _limit(name):
    obj = bpy.data.objects.get(name)
    return obj.flow_part.ripple_volts if obj and obj.flow_part.role == 'CAPACITOR' else 0.0


def _short(x):
    return "0" if abs(x) < 5e-7 else f"{x:.3g}" if abs(x) < 1000 else f"{x:,.0f}"


# ---- settings and buttons

def places():
    """[(window, area)] of every oscilloscope that is open."""
    return [(w, a) for w in bpy.context.window_manager.windows for a in w.screen.areas
            if a.type == 'NODE_EDITOR' and a.ui_type == EDITOR]


def redraw():
    for _window, area in places():
        area.tag_redraw()


def _redraw(_self, _context):
    redraw()


def _region(area):
    return next(r for r in area.regions if r.type == 'WINDOW')


def show_beside(auto=True):
    """Open the oscilloscope beside the 3D view of the Sim tab, unless one is open already.

    There it takes no room from the nodes.
    """
    from . import desk, guide
    if bpy.app.background or places() or auto and not desk.inline():        # its view has a window of its own
        return
    context = bpy.context
    for window in context.window_manager.windows:
        areas = list(window.screen.areas)
        sim = None if desk.framed(window) else next((a for a in areas if a.type == 'NODE_EDITOR' and a.ui_type in guide.own() | {'FlowNodeTree'}), None)
        if sim is None:
            continue
        area = max((a for a in areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height, default=sim)
        had = {a.as_pointer() for a in areas}
        with context.temp_override(window=window, area=area, region=_region(area)):
            bpy.ops.screen.area_split(direction='VERTICAL', factor=0.42)
        new = next((a for a in window.screen.areas if a.as_pointer() not in had), None)
        if new:
            new.ui_type = EDITOR
            new.spaces.active.show_region_ui = False
        return


class FlowScopeTree(bpy.types.NodeTree):
    """The volts, amps and watts of the network as curves"""
    bl_idname = EDITOR
    bl_label = "Oscilloscope"
    bl_icon = 'FORCE_HARMONIC'


class FLOW_OT_scope(bpy.types.Operator):
    bl_idname = "flow_sim.scope"
    bl_label = "Oscilloscope"
    bl_description = "Open or close the oscilloscope beside the 3D view. It is an editor of its own, so you " \
                     "can also choose it in any other area"
    detach: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, _context, props):
        return "Move the oscilloscope to its own window, for example on a second screen" \
            if props.detach else cls.bl_description

    def execute(self, context):
        from . import desk, guide
        found = []
        if self.detach and any(guide.tabbed(a) and desk.framed(w) for w, a in places()):
            return {'FINISHED'} if desk.open_window(EDITOR) else {'CANCELLED'}
        for window, area in places():
            if guide.tabbed(area):      # the sub tab goes back to the network, its area stays
                guide.leave(area)
            else:
                found.append((window, area))
        if self.detach:
            for window, area in found:
                if len(window.screen.areas) == 1:       # it has one already
                    return {'CANCELLED'}
            if not desk.open_window(EDITOR):
                return {'CANCELLED'}
        elif not found:
            show_beside(False)
        for window, area in found:
            with context.temp_override(window=window, area=area, region=_region(area)):
                if len(window.screen.areas) == 1:
                    bpy.ops.wm.window_close()
                else:
                    bpy.ops.screen.area_close()
        return {'FINISHED'}


class FLOW_OT_scope_tab(bpy.types.Operator):
    bl_idname = "flow_sim.scope_tab"
    bl_label = "Oscilloscope"
    bl_description = "The signals of your parts as curves. It can also stay open beside the 3D view or in a window of its own"

    def execute(self, context):
        from . import desk, guide, views
        area = desk.place(context, EDITOR)
        if area is None:
            self.report({'WARNING'}, "Open a node editor first, for example in the Sim tab")
            return {'CANCELLED'}
        views.enter(area)
        if area.spaces.active.tree_type != EDITOR:
            guide.turn(area, EDITOR)
        return {'FINISHED'}


def draw_header(self, context):
    """What the header of the oscilloscope offers."""
    if context.space_data.tree_type != EDITOR:
        return
    from . import guide
    if guide.tabbed(context.area):
        row = self.layout.row(align=True)
        row.operator("flow_sim.scope", text="Beside the 3D View", icon='SPLIT_VERTICAL')
        row.operator("flow_sim.scope", text="In a Window", icon='WINDOW').detach = True
        return
    row = self.layout.row(align=True)
    row.operator("flow_sim.scope", text="", icon='WINDOW').detach = True
    row.operator("flow_sim.scope", text="", icon='X')


class FlowTrace(bpy.types.PropertyGroup):
    use: bpy.props.BoolProperty(name="Show", default=True, update=_redraw)
    part: bpy.props.PointerProperty(name="Part", type=bpy.types.Object, update=_redraw)
    show: bpy.props.EnumProperty(name="Signal", default='VOLTS', update=_redraw, items=(
        ('VOLTS', "Volts", "Between both sides of a component, or from the Out side of a converting part to ground"),
        ('AMPS', "Amps", "Through the part"), ('WATTS', "Watts", "Volts times amps"),
        ('INPUT', "Volts In", "From the In side to ground"),
        ('RIPPLE', "Ripple", "Only what the volts swing around their average, with the most that a capacitor "
                             "is set to accept as dotted lines"),
        ('OUTPUT', "Output Voltage", "From the Out side to ground")))


class FlowScope(bpy.types.PropertyGroup):
    view: bpy.props.EnumProperty(name="View", default='ROLL', update=_redraw, items=(
        ('ROLL', "Roll", "Draws the signals while the scene plays, frame by frame", '', 2),
        ('CLOSE', "Waves", "The true pulses and waves, slowed down so that you can watch them run", '', 1),
        ('RUN', "Whole Run", "Every frame from the first to the last", '', 0)))
    span: bpy.props.FloatProperty(name="Seconds Across", default=4.0, min=0.5, max=120.0, update=_redraw,
                                  description="How much playing time fits on the screen of Roll")
    rate: bpy.props.FloatProperty(name="Waves per Second", default=1.0, min=0.02, max=20.0, update=_redraw,
                                  description="How fast the waves run through the screen while the scene plays")
    waves: bpy.props.IntProperty(name="Waves", default=3, min=1, max=20,
                                 description="How many waves of alternating current, or pulses of PWM, fit "
                                             "on the screen")
    follow: bpy.props.EnumProperty(name="Follow", default='PULSES', update=_redraw, items=(
        ('PULSES', "PWM Pulses", "Shows the pulses, and alternating current as RMS values"),
        ('WAVES', "AC Waves", "Shows the waves, and PWM as its average")))
    window: bpy.props.FloatProperty(name="Window (ms)", default=100.0, min=0.001,
                                    description="Length of a capture without alternating current")
    traces: bpy.props.CollectionProperty(type=FlowTrace)


class FLOW_OT_capture(bpy.types.Operator):
    bl_idname = "flow_sim.capture"
    bl_label = "Capture at This Frame"
    bl_description = "Work out the true waves at the current frame, in tiny steps"

    @classmethod
    def poll(cls, context):
        field = context.scene.flow_net.electric_field
        return context.mode == 'OBJECT' and field is not None and not field.get('flow_live')

    def execute(self, context):
        try:
            capture(context, clock.frame(context.scene))
        except ValueError as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        field = context.scene.flow_net.electric_field
        field['flow_scope_stamp'] = field.get('flow_scope_stamp', 0) + 1
        context.scene.flow_net.scope.view = 'CLOSE'
        return {'FINISHED'}


class FLOW_OT_channel(bpy.types.Operator):
    bl_idname = "flow_sim.channel"
    bl_label = "Oscilloscope Channel"
    bl_description = "Show the signals of the selected part, or remove a channel"
    bl_options = {'REGISTER', 'UNDO'}
    index: bpy.props.IntProperty(default=-1, options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        rows = context.scene.flow_net.scope.traces
        if self.index >= 0:
            if self.index < len(rows):
                rows.remove(self.index)
            _redraw(self, context)
            return {'FINISHED'}
        obj = context.view_layer.objects.active
        if obj is None or obj.type != 'MESH' or 'ELECTRIC' not in model.domains(obj):
            self.report({'ERROR'}, "Select an electric part first")
            return {'CANCELLED'}
        have = {(row.part, row.show) for row in rows}
        for what in usual(obj.flow_part.role):
            if (obj, what) not in have:
                row = rows.add()
                row.part, row.show = obj, what
        return {'FINISHED'}


class FLOW_PT_scope(bpy.types.Panel):
    bl_space_type = 'NODE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Sim"
    bl_label = "Oscilloscope"

    @classmethod
    def poll(cls, context):
        return context.space_data.tree_type == EDITOR

    def draw(self, context):
        from . import scope_view
        layout, scope = self.layout, context.scene.flow_net.scope
        layout.row().prop(scope, "view", expand=True)
        layout.operator("flow_sim.scope_run", text="Run" if scope_view.resting(context) else "Stop",
                        icon='PLAY' if scope_view.resting(context) else 'PAUSE')
        field = context.scene.flow_net.electric_field
        found = field and _close_up(field)
        hertz = found and found[1][2]
        if not (field and field.get('flow_live')):      # live, it follows along by itself
            layout.operator("flow_sim.capture", icon='RESTRICT_RENDER_OFF')
        col = layout.column(align=True)
        if scope.view == 'ROLL':
            col.prop(scope, "span")
        elif scope.view == 'CLOSE':
            col.prop(scope, "waves")
            col.prop(scope, "rate")
            if not hertz:
                col.prop(scope, "window")
        roles = {o.flow_part.role for o in model.parts_in(context.scene)}
        if roles & {'PWM', 'MCU'} and roles & {'GENERATOR', 'INVERTER'}:
            layout.row().prop(scope, "follow", expand=True)
        col = layout.column(align=True)
        if not scope.traces:
            col.label(text="Shows the selected part", icon='INFO')
        for k, item in enumerate(scope.traces):
            row = col.row(align=True)
            row.prop(item, "use", text="")
            row.label(text=item.part.name if item.part else "Missing")
            row.prop(item, "show", text="")
            row.operator("flow_sim.channel", text="", icon='X').index = k
        col.operator("flow_sim.channel", text="Add Selected Part", icon='ADD')


CLASSES = (FlowTrace, FlowScope, FLOW_OT_capture, FLOW_OT_channel, FLOW_OT_scope, FLOW_OT_scope_tab, FLOW_PT_scope,
           FlowScopeTree)


def start():
    bpy.types.NODE_HT_header.append(draw_header)


def stop():
    bpy.types.NODE_HT_header.remove(draw_header)
    _cache.clear()
