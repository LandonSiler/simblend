# SPDX-License-Identifier: GPL-3.0-or-later
"""Draws the oscilloscope: a white screen that the signals run through, a lane for each unit."""
import math

import bpy
import numpy as np
from bpy.app.handlers import persistent

from . import added, clock, display, guide, holo, hover, model, scope, signals, slow
from .canvas import Canvas, margins
from .guide import CYAN, ICE, INK, SOFT, WHITE, _mix, _panel
from .pace import timed

PEN = 0.93          # where on the screen the pen writes
MOST = 1500         # points in a trace
LANES = (('VOLTS', "VOLTS", "V", '電圧'), ('RIPPLE', "RIPPLE", "V", '脈動'), ('AMPS', "AMPS", "A", '電流'),
         ('WATTS', "WATTS", "W", '電力'))
VIEWS = (('ROLL', "Roll"), ('CLOSE', "Waves"), ('RUN', "Whole Run"))
GOOD, BAD = (0.0, 0.54, 0.09), (0.93, 0.27, 0.28)

_held = {}          # the picture that Stop froze, by scene
_canvas = {}        # {region pointer: (Canvas with the places to click, lanes with their traces)}


class Trace:
    """One channel. x goes from 0 to 1 across the screen, the values are in their own unit."""

    def __init__(self, index, name, what, role, pair, x, values, whole, now):
        self.index, self.name, self.what = index, name, what
        self.words, self.across = scope.meant(role, what, pair[0] == pair[1] and role not in signals.PASSING)
        self.role = role
        self.signal = pair[0] if what == 'INPUT' else pair[1]
        self.tone = signals.tone(self.signal)
        self.dashed = self.across and pair[0] != pair[1]
        if np.abs(whole).max() < (1e-8 if what == 'AMPS' else 1e-5):       # only rounding, which would fill the screen otherwise
            values, whole, now = np.zeros_like(values), np.zeros(1), 0.0
        self.x, self.values, self.now = x, values, now
        self.low, self.high = float(whole.min()), float(whole.max())
        self.mean, self.rms = float(whole.mean()), math.sqrt(float((whole ** 2).mean()))
        self.later = None           # (x, values) that are worked out but not played yet
        self.limit = scope._limit(name) if what == 'RIPPLE' else 0.0

    @property
    def lane(self):
        return 'VOLTS' if self.what in {'INPUT', 'OUTPUT'} else self.what


class Picture:
    """All that is on the screen at one moment, so that Stop can keep it."""

    def __init__(self, title, note, pen, ticks, traces, foot=""):
        self.title, self.note, self.pen, self.ticks, self.traces, self.foot = title, note, pen, ticks, traces, foot
        seen = set()
        for trace in traces:        # the same signal twice in a lane
            key = trace.lane, trace.signal, trace.dashed
            if key in seen:
                trace.dashed = True
            seen.add(key)
        self.lanes = []
        for key, title_, unit, small in LANES:
            own = [t for t in traces if t.lane == key]
            if own:
                self.lanes.append((title_, unit, small, own))


# ---- what is on the screen

def picture(context):
    """The Picture for now, or a note."""
    net, field, scene = context.scene.flow_net, scope.field_of(context), context.scene
    if field is None:
        return "Connect some electric parts to see their signals" if net.live else \
            "Press Calculate or turn on Live to see the signals"
    wanted = scope.channels(context, field)
    if isinstance(wanted, str):
        return wanted
    names, roles, found = list(field['flow_part_names']), list(field['flow_part_roles']), signals.of_field(field)
    rows = [(k, name, what, roles[names.index(name)], found.get(name, (k, k)), names.index(name))
            for k, (name, what) in enumerate(wanted)]
    if net.scope.view == 'CLOSE':
        return _waves(scene, field, rows, len(names))
    table, first = scope.run_of(context, field)
    if not len(table):
        return "Working it out"
    note = "AC as RMS values" if table.shape[2] > 8 and table[:, :, 8].any() else ""
    start, count = scope.extent(scene, field, first, len(table))
    frame, each = scope.frame_of(scene), field['flow_seconds_per_frame']
    at = int(np.clip(frame - first, 0, len(table) - 1))
    whole = net.scope.view == 'RUN'
    if whole:
        begin, across, pen = start, max(count - 1, 1), min(max((frame - start) / max(count - 1, 1), 0), 1)
        low, high = 0, len(table)
    else:
        # The pen moves until it is near the edge. From then on it stays, and the trace moves.
        across = max(net.scope.span * slow.fps(scene), 2)
        pen = min(max(frame - start, 0) / across, PEN)
        begin = frame - pen * across
        low, high = max(math.floor(begin) - first, 0), at + 1
    traces = []
    for k, name, what, role, pair, column in rows:
        values = scope.rows_of(table, column, role, what)
        pick = _thin(low, high)
        trace = Trace(k, name, what, role, pair, (first + pick - begin) / across, values[pick], values, float(values[at]))
        if whole:
            done = pick <= at
            trace.later = trace.x[pick >= at], trace.values[pick >= at]
            trace.x, trace.values = trace.x[done], trace.values[done]
        traces.append(trace)
    step = scope._round(across * each / 6)
    ticks = [((t * step / each + start - begin) / across, scope.seconds_text(t * step) if t else "0")
             for t in range(max(math.ceil((begin - start) * each / step), 0), math.floor((begin + across - start) * each / step) + 1)]
    return Picture("WHOLE RUN" if whole else "ROLL", note, pen, ticks, traces,
                   f"{scope.seconds_text(max(frame - start, 0) * each)} into the run")


def _thin(low, high):
    """Rows from low to high, evenly thinned where there are more than the screen can show."""
    stride = max((high - low) // MOST, 1)
    pick = np.arange(math.ceil(low / stride) * stride, high, stride)
    return np.append(pick, high - 1) if not len(pick) or pick[-1] != high - 1 else pick


def _waves(scene, field, rows, count):
    """The signals in true shape, running through the screen far slower than they are."""
    net, close = scene.flow_net, scope._close_up(field)
    live = field.get('flow_live')
    if close is None:
        return "Working it out" if live else "Click Capture in the sidebar to look closer at this frame"
    data, (steps, dt, hertz, at) = close
    steps = int(steps)
    if data.shape[1] != count:
        return "Working it out"
    now = display.live.get(field.name)
    run = getattr(now, 'run', now)
    looks = [w for w in run.waves if w[1].shape[1] == count] if live and getattr(run, 'waves', None) else []
    looks = looks or [(-math.inf, data, close[1])]
    phase, across = scope.phase(scene), net.scope.waves
    beats = [w[2][2] for w in looks if w[2][2]]     # a pulse that was turned down to nothing is a flat part of the trace
    if not beats:
        return _short_look(scene, close, rows)
    hertz = hertz or beats[-1]
    begin, traces = phase - PEN * across, []
    since = np.array([w[0] for w in looks])
    for k, name, what, role, pair, column in rows:
        xs, ys = [], []
        for n, (own, values, (length, step, beat, _frame)) in enumerate(looks):
            low = begin if n == 0 else max(own, begin)
            high = phase if n == len(looks) - 1 else min(since[n + 1], phase)
            if low >= high:
                continue
            signal = scope.picked(values, column, what)
            if not beat:
                xs.append((np.array([low, high]) - begin) / across)
                ys.append(np.full(2, signal[int(length) - 1]))
                continue
            fine = 1 / (beat * step)        # steps in a wave
            total = int(length) - 1         # all the waves that were worked out, which repeat
            stride = max(int((high - low) * fine / MOST), 1)
            index = np.arange(math.ceil(low * fine / stride) * stride, high * fine, stride)
            index = np.concatenate(([low * fine], index, [high * fine]))
            spot = index % total
            xs.append((index / fine - begin) / across)
            ys.append(np.interp(spot, np.arange(total + 1), signal[:total + 1]))
        whole = scope.picked(looks[-1][1], column, what)
        y = np.concatenate(ys) if ys else np.array([whole[0]])
        traces.append(Trace(k, name, what, role, pair, np.concatenate(xs) if xs else np.array([PEN]), y, whole, float(y[-1])))
    ticks = [((t - begin) / across, "") for t in range(math.ceil(begin), math.floor(begin + across) + 1)]
    speed = net.scope.rate if not net.slow else 1 / net.slow_seconds
    kind = f"{hertz:g} HZ" if hertz < 1000 else f"{hertz / 1000:g} KHZ"
    return Picture(f"WAVES  {kind}", f"{slow._round(hertz / speed):,} times slower than real", PEN, ticks, traces,
                   f"One column is {scope.seconds_text(1 / hertz)}, {scope.moment(scene, looks[-1][2][3])}")


def _short_look(scene, close, rows):
    """Nothing swings here, so the pen follows the stretch that was worked out, again and again."""
    data, (steps, dt, _hertz, at) = close
    steps = int(steps)
    pen = (scope.phase(scene) * 0.25) % 1.0
    upto, traces, every = int(pen * (steps - 1)), [], np.arange(steps) / max(steps - 1, 1)
    for k, name, what, role, pair, column in rows:
        values = scope.picked(data, column, what)
        trace = Trace(k, name, what, role, pair, every[:upto + 1], values[:upto + 1], values, float(values[upto]))
        trace.later = every[upto:], values[upto:]
        traces.append(trace)
    whole = (steps - 1) * dt
    step = scope._round(whole / 5)
    ticks = [(t * step / whole, scope.seconds_text(t * step) if t else "0") for t in range(int(whole / step + 1e-6) + 1)]
    return Picture("CLOSE LOOK", "no waves here", pen, ticks, traces, f"The first {scope.seconds_text(whole)} from here, {scope.moment(scene, at)}")


def shown(context):
    """The picture on the screen: the frozen one after Stop."""
    kept = _held.get(context.scene.name)
    return kept or picture(context)


# ---- run and stop

def playing():
    return clock.playing()


def resting(context):
    """Whether the traces stand still, because of Stop or because nothing plays."""
    return context.scene.name in _held or not playing()


def release(scene):
    """Let a picture that Stop froze move again."""
    _held.pop(scene.name, None)


class FLOW_OT_scope_run(bpy.types.Operator):
    bl_idname = "flow_sim.scope_run"
    bl_label = "Run or Stop"
    bl_description = "Stop freezes the traces so that you can read them, while the scene plays on. Run lets them go on, and " \
                     "plays the scene if it stands still"

    def execute(self, context):
        name = context.scene.name
        if name in _held:
            del _held[name]
        elif playing():
            now = picture(context)
            if not isinstance(now, str):
                _held[name] = now
            scope.redraw()
            return {'FINISHED'}
        if not playing() and not bpy.app.background:
            bpy.ops.flow_sim.play()
        scope.redraw()
        return {'FINISHED'}


# ---- before there is anything to measure

# (title, what it shows, color, the line that it draws, example, view)
FIRST = (("Direct Current", "A solar panel and a battery push one way only, so the line is nearly flat", (0.95, 0.62, 0.1), lambda t: 0.45 + 0.05 * math.sin(3 * t), 'SOLAR POWER', 'ROLL'),
         ("Alternating Current", "A generator pushes back and forth, as an outlet in the wall does. The line is a wave", (0.12, 0.58, 0.95), lambda t: 0.9 * math.sin(2 * t), 'AC BACKUP', 'CLOSE'),
         ("Fast Switching", "A switch turns the power on and off, and a filter smooths it into less voltage", (0.5, 0.42, 0.95), lambda t: 0.8 if t % math.pi < 1.7 else -0.6, 'STEP DOWN', 'CLOSE'))


def _nothing(context):
    """Whether the scene has no part at all, so that there is nothing to measure."""
    return scope.field_of(context) is None and not model.parts_in(context.scene)


def _first(pen, x0, y0, x1, y1, ui):
    """What an oscilloscope is for, and three examples to look at."""
    wide, high = x1 - x0, y1 - y0
    many = 3 if wide > 560 * ui else 1
    s = ui * min(max(min(high / (250 * ui), wide / (820 * ui) if many == 3 else 9), 0.6), 1.25)
    each, tall, gap = min((wide - 40 * s - 18 * s * (many - 1)) / many, 260 * s), 150 * s, 18 * s
    cx, y = (x0 + x1) / 2, min((y0 + y1) / 2 + (tall + 66 * s) / 2, y1 - 4 * s)
    for text, size, down, color, bold in (("See electricity over time", 20 * s, 20 * s, INK, True),
                                          ("Volts are the push, amps are the flow, watts are both together. Each gets a line that moves while the simulation plays", 11 * s, 41 * s, _mix(SOFT, INK, 0.35), False)):
        text = pen.fit(text, size, wide - 24 * s, 0, bold)
        pen.text(cx - pen.wide(text, size, 0, bold) / 2, y - down, text, size, (*color, 1), bold)
    y -= 58 * s
    left, over = cx - (many * each + (many - 1) * gap) / 2, hover.now['pick']
    for k, (title, text, tone, wave, _kind, _view) in enumerate(FIRST):
        a, b = left + (k % many) * (each + gap), y - (k // many) * (tall + gap)
        if b - tall < y0:
            break
        lit = 1.0 if over == ('FIRST', k) else 0.0
        holo.card(pen, a, b - tall, a + each, b, tone, s, lit, 0.0)
        middle, reach = b - 32 * s, each - 36 * s
        pen.line([(a + 18 * s, middle), (a + 18 * s + reach, middle)], (*SOFT, 0.3))
        points = [(a + 18 * s + reach * j / 96, middle + 15 * s * wave(4 * math.pi * j / 96)) for j in range(97)]
        for out in (0.0, 0.8 * s):
            pen.line([(px, py + out) for px, py in points], (*tone, 1))
        pen.text(a + 18 * s, b - 72 * s, pen.fit(title, 13 * s, reach, 0, True), 13 * s, (*INK, 1), True)
        pen.paragraph(a + 18 * s, b - 84 * s, reach, text, 10 * s, (*_mix(SOFT, INK, 0.3), 1))
        pen.text(a + 18 * s, b - tall + 14 * s, "Build It", 11 * s, (*_mix(tone, INK, 0.45), 1), True)
        pen.icon('NEXT', a + (26 + 5 * lit) * s + pen.wide("Build It", 11 * s, 0, True), b - tall + 13.5 * s, 8.5 * s, (*_mix(tone, INK, 0.3), 1))
        pen.spot(a, b - tall, a + each, b, 'FIRST', k)


def begin(context, k):
    """Build an example and show its signals."""
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.flow_sim.example('INVOKE_DEFAULT', kind=FIRST[k][4])
    context.scene.flow_net.scope.view = FIRST[k][5]


# ---- drawing

def _pieces(points, long=7.0, gap=4.0):
    """A line as dashes: pairs of points."""
    points = np.asarray(points, float)
    way = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    if way[-1] < 1:
        return np.repeat(points[:1], 2, axis=0)
    starts = np.arange(0, way[-1], long + gap)
    stops = np.minimum(starts + long, way[-1])
    # Corners inside a dash stay corners
    out = []
    inner = np.searchsorted(way, starts, 'right'), np.searchsorted(way, stops, 'left')
    ends = [np.stack((np.interp(s, way, points[:, 0]), np.interp(s, way, points[:, 1])), 1) for s in (starts, stops)]
    for a, b, i, j in zip(*ends, *inner):
        ring = [a, *points[i:j], b]
        for one, two in zip(ring, ring[1:]):
            out += [one, two]
    return np.array(out)


class _Pen:
    """Thick lines with one color, for the traces."""

    def __init__(self):
        import gpu
        self.gpu, self.shader = gpu, gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')

    def draw(self, points, color, wide, dashes=False, scale=1.0):
        from gpu_extras.batch import batch_for_shader
        if len(points) < 2:
            return
        points = _pieces(points, 7 * scale, 4 * scale) if dashes else np.asarray(points, float)
        flat = np.zeros((len(points), 3), np.float32)
        flat[:, :2] = points
        self.gpu.state.blend_set('ALPHA')
        self.shader.bind()
        self.shader.uniform_float("viewportSize", self.gpu.state.viewport_get()[2:])
        self.shader.uniform_float("lineWidth", wide)
        self.shader.uniform_float("color", color)
        batch_for_shader(self.shader, 'LINES' if dashes else 'LINE_STRIP', {"pos": flat}).draw(self.shader)


def _capsule(pen, x, y, text, icon, action, what, ui, on=False, tone=CYAN):
    """A small button. Returns where it ends."""
    lit = 1.0 if hover.now['pick'] == (action, what) else 0.0
    wide, tall = pen.wide(text, 10 * ui, 0, True) + (30 if icon else 18) * ui, 19 * ui
    fill = 0.9 if on else 0.3 * lit
    if lit or on:
        for k in (2, 1):
            pen.box(x - k * 1.5 * ui, y - k * 1.5 * ui, x + wide + k * 1.5 * ui, y + tall + k * 1.5 * ui, (*tone, 0.1), tall)
    pen.box(x, y, x + wide, y + tall, (*_mix(WHITE, tone, fill), 1), tall / 2, (*tone, 0.8), (*_mix(ICE, tone, fill), 1))
    ink = WHITE if on else INK
    if icon:
        pen.icon(icon, x + 9 * ui, y + 5.5 * ui, 8 * ui, (*ink, 1))
    pen.text(x + (21 if icon else 9) * ui, y + 6 * ui, text, 10 * ui, (*ink, 1), True)
    pen.spot(x, y, x + wide, y + tall, action, what)
    return x + wide + 5 * ui


def _value(x, unit):
    """A number for reading, with a unit that keeps it short."""
    if unit != "W" and abs(x) >= 1000 or abs(x) >= 1e6:
        return f"{x / 1000:.3g} k{unit}"
    if 5e-7 <= abs(x) < 0.0995:
        return f"{x * 1e3:.3g} m{unit}" if abs(x) >= 1e-3 else f"{x * 1e6:.3g} u{unit}"
    return f"{0 if abs(x) < 5e-7 else x:.3g} {unit}" if abs(x) < 1000 else f"{x:,.0f} {unit}"


def _lights(traces, field):
    """{index of a trace: how far it is lit}, from what the mouse points at anywhere."""
    out, name = {}, hover.now['name']
    for t in traces:
        if hover.now['where'] == 'SCOPE':
            out[t.index] = hover.lit(t.name) if hover.now['trace'] and hover.now['trace'][0] == t.index else 0.0
        else:
            out[t.index] = hover.lit(t.name)
    if name and hover.now['where'] == 'VIEW' and not any(t.name == name for t in traces) and field:
        # Pointing at a cable lights up what is measured on it
        pair = signals.of_field(field).get(name, ())
        for t in traces:
            if t.signal in pair:
                out[t.index] = 0.8 * hover.lit(name)
    return out


def _why(trace):
    """A line that explains what surprises people."""
    if trace.low < -0.02 * max(trace.high, 1e-9) and trace.across:
        if trace.role == 'INDUCTOR':
            return "A negative voltage is correct: while the switch is off, the inductor keeps the current flowing, so its Out side is above its In side."
        return "A negative voltage means that its Out side is above its In side at that moment."
    if trace.what == 'RIPPLE':
        return "Ripple, the variation of the voltage around its average."
    if trace.across:
        return "The voltage drop across this part, and not the voltage of the cable to ground."
    return ""


def _cards(pen, picture, lights, x0, y0, x1, y1, ui):
    """The channels at the left, with their numbers."""
    top, count = y1, len(picture.traces)
    tall = min((y1 - y0) / max(count, 1) - 6 * ui, 74 * ui)
    small = tall < 56 * ui
    if tall < 22 * ui:
        tall = 22 * ui
    for t in picture.traces:
        low, k = top - tall, lights.get(t.index, 0.0)
        if low < y0 - 2:
            break
        unit = scope.UNITS[t.what]
        out = 2.5 * ui * k
        for s in (4, 3, 2, 1) if k > 0.02 else ():
            pen.fan(_panel(x0 - s * 2 * ui, low - s * 2 * ui, x1 + s * 2 * ui, top + s * 2 * ui, 10 * ui), (*t.tone, 0.06 * k))
        ring = _panel(x0, low, x1 + out, top, 9 * ui)
        pen.fan(ring, (1, 1, 1, 0.95), low=(*_mix(ICE, t.tone, 0.1 + 0.2 * k), 0.95))
        pen.line(ring, (*_mix(_mix(ICE, CYAN, 0.45), t.tone, 0.3 + 0.7 * k), 0.95), True)
        if t.dashed:
            for j in range(3):
                a = low + 4 * ui + (tall - 16 * ui) * j / 3
                pen.box(x0 + 4 * ui, a, x0 + 7.5 * ui, a + (tall - 16 * ui) / 3 * 0.65, (*t.tone, 1))
        else:
            pen.box(x0 + 4 * ui, low + 4 * ui, x0 + 7.5 * ui, top - 11 * ui, (*t.tone, 1))
        left, room = x0 + 14 * ui, x1 - x0 - 22 * ui
        value = _value(max(t.high - t.low, 0.0) if t.what == 'RIPPLE' and picture.title.startswith("WAVES") else t.now, unit)
        wide = pen.wide(value, 13 * ui, 0, True)
        if small:
            pen.text(x1 - 8 * ui - wide, top - 16 * ui, value, 13 * ui, (*INK, 1), True)
            pen.text(left, top - 15 * ui, pen.fit(t.name, 10.5 * ui, room - wide - 6 * ui, 0, True), 10.5 * ui, (*INK, 1), True)
            if tall > 32 * ui:
                pen.text(left, top - 28 * ui, pen.fit(t.words, 9 * ui, room), 9 * ui, (*SOFT, 1))
        else:
            pen.text(left, top - 16 * ui, pen.fit(t.name, 11 * ui, room, 0, True), 11 * ui, (*INK, 1), True)
            pen.text(left, top - 29 * ui, pen.fit(t.words, 9 * ui, room), 9 * ui, (*SOFT, 1))
            pen.text(left, top - 48 * ui, value, 14 * ui, (*INK, 1), True)
            if t.limit:
                swing = t.high - t.low if picture.title.startswith("WAVES") else t.high
                fine = swing <= t.limit * 1.02
                pen.icon('CHECK' if fine else 'WARNING', left, low + 8 * ui, 8 * ui, (*(GOOD if fine else BAD), 1))
                words = f"{'within' if fine else 'over'} the {_value(t.limit, unit)} you accept"
                pen.text(left + 13 * ui, low + 8 * ui, pen.fit(words, 9 * ui, room - 13 * ui), 9 * ui, (*SOFT, 1))
            else:
                words = f"{_value(t.low, unit)} to {_value(t.high, unit)}, average {_value(0.0 if abs(t.mean) < 1e-4 * t.rms else t.mean, unit)}"
                pen.text(left, low + 8 * ui, pen.fit(words, 9 * ui, room), 9 * ui, (*SOFT, 1))
        pen.spot(x0, low, x1, top, 'TRACE', (t.index, t.name, t.signal))
        top = low - 6 * ui


def _lane(back, lines, front, lane, picture, lights, box, ui):
    """One screen with its own scale. Returns {trace index: its points}, for the mouse."""
    x0, y0, x1, y1 = box
    title, unit, small, traces = lane
    for s in (3, 2, 1):
        back.fan(_panel(x0 - s * 1.5 * ui, y0 - s * 1.5 * ui - ui, x1 + s * 1.5 * ui, y1 + s * 1.5 * ui - ui, 12 * ui), (0.35, 0.55, 0.7, 0.035))
    ring = _panel(x0, y0, x1, y1, 12 * ui)
    back.fan(ring, (1, 1, 1, 0.97), low=(*_mix(WHITE, ICE, 0.6), 0.97))
    count = 8 if y1 - y0 > 230 * ui else 4 if y1 - y0 > 62 * ui else 2
    waves = picture.title.startswith("WAVES")
    limits = [t.limit for t in traces if t.limit]
    sets = [np.array((t.low, t.high)) for t in traces] + [t.values for t in traces] \
        + [np.array((-x / 2, x / 2) if waves else (0, x)) for x in limits]
    step, base = scope.scale_of(sets, count)

    def height(v):
        return y0 + np.clip((np.asarray(v) - base) / (count * step), 0, 1) * (y1 - y0)
    for k in range(1, count):
        y, zero = y0 + (y1 - y0) * k / count, abs(base + k * step) < 1e-9 * step
        back.line([(x0, y), (x1, y)], (*_mix(CYAN, INK, 0.35 if zero else 0.0), 0.6 if zero else 0.2))
    for share, _text in picture.ticks:
        if 0.002 < share < 0.998:
            x = x0 + (x1 - x0) * share
            back.line([(x, y0), (x, y1)], (*CYAN, 0.22))
    back.line(ring, (*CYAN, 0.7), True)
    any_lit, spots = max((lights.get(t.index, 0.0) for t in traces), default=0.0), {}
    any_lit = max(any_lit, max(lights.values(), default=0.0))
    for t in sorted(traces, key=lambda t: lights.get(t.index, 0.0)):
        k = lights.get(t.index, 0.0)
        fade = 1 - 0.7 * any_lit * (1 - k)
        for edge in ((-t.limit / 2, t.limit / 2) if waves else (t.limit,)) if t.limit else ():
            y = float(height(edge))
            lines.draw([(x0, y), (x1, y)], (*BAD, 0.6 * fade), 1.0 * ui, True, 0.6 * ui)
        if t.later is not None and len(t.later[0]) > 1:
            lines.draw(np.c_[x0 + (x1 - x0) * t.later[0], height(t.later[1])], (*t.tone, 0.28 * fade), 1.4 * ui, t.dashed, ui)
        points = np.c_[x0 + (x1 - x0) * np.clip(t.x, 0, 1), height(t.values)]
        spots[t.index] = points
        if len(points) > 1:
            lines.draw(points, (*t.tone, (0.12 + 0.2 * k) * fade), (6 + 6 * k) * ui)
            lines.draw(points, (*t.tone, fade), (2.0 + 1.0 * k) * ui, t.dashed, ui)
        x, y = points[-1]
        if 0 <= picture.pen <= 1:
            for r, a in ((8, 0.1), (6, 0.16)):
                front.circle(x, y, (r + 2 * k) * ui, (*t.tone, a * fade), 20)
            front.circle(x, y, 4 * ui, (1, 1, 1, fade), 20)
            front.circle(x, y, 2.8 * ui, (*t.tone, fade), 20)
    # The scale at the left edge, and what the lane shows
    size = 8.5 * ui
    for k in range(count + 1):
        y = y0 + (y1 - y0) * k / count
        if (y1 - y0) / count < 15 * ui and k % 2:
            continue
        words = f"{(base + k * step) + 0.0:.4g}"
        front.text(x0 - 5 * ui - front.wide(words, size), min(max(y - 3 * ui, y0), y1 - 7 * ui), words, size, (*SOFT, 1))
    at = front.text(x0 + 16 * ui, y1 - 14 * ui, title, 9 * ui, (*_mix(CYAN, INK, 0.35), 1), True, apart=1.4 * ui)
    front.text(at + 6 * ui, y1 - 14 * ui, small, 8 * ui, (*CYAN, 1), apart=2 * ui)
    front.spot(x0, y0, x1, y1, 'LANE', title)
    return spots


@timed("Oscilloscope")
def draw():
    """Draw the scope over its whole editor."""
    context = bpy.context
    if context.space_data.tree_type != scope.EDITOR or added.cover(scope.EDITOR):
        return
    ui, region = context.preferences.system.ui_scale, context.region
    x0, y0, x1, y1 = margins(context)
    if x1 - x0 < 60 * ui or y1 - y0 < 60 * ui:
        return
    back, front, lines = Canvas(ui), Canvas(ui), _Pen()
    guide.backdrop(back, 0, 0, region.width, region.height)
    now, net = shown(context), context.scene.flow_net
    held, still = context.scene.name in _held, resting(context)
    # The bar on top
    y, x = y1 - 30 * ui, x0 + 20 * ui
    rail = 196 * ui if x1 - x0 > 430 * ui else 0
    if rail:
        front.text(x, y + 5 * ui, "OSCILLOSCOPE", 12.5 * ui, (*INK, 1), True, apart=1.5 * ui)
        front.text(x, y - 7 * ui, "波形測定", 8 * ui, (*CYAN, 1), apart=3.5 * ui)
        x += rail
    x = _capsule(front, x, y, "Run" if still else "Stop", 'PLAY' if still else 'PAUSE', 'RUN', None, ui, True,
                 (0.98, 0.45, 0.18) if held else (0.0, 0.62, 0.5) if still else CYAN)
    for key, words in VIEWS:
        x = _capsule(front, x, y, words, None, 'VIEW', key, ui, net.scope.view == key)
    if x < x1 - 60 * ui:
        x = _capsule(front, x + 6 * ui, y, "Selected", 'PLUS', 'ADD', None, ui)
    front.line([(x0 + 10 * ui, y - 11 * ui), (x1 - 10 * ui, y - 11 * ui)], (*CYAN, 0.4))
    high, low = y - 19 * ui, y0 + 24 * ui
    if isinstance(now, str) and not held and _nothing(context):
        _first(front, x0, y0, x1, high, ui)
        back.draw(1.0)
        front.draw(1.4)
        _canvas[region.as_pointer()] = front, {}, None
        return
    if isinstance(now, str):
        middle = (y0 + high) / 2
        front.text(x0 + rail + 24 * ui, middle, front.fit(now, 13 * ui, x1 - x0 - rail - 40 * ui), 13 * ui, (*INK, 1), True)
        back.draw(1.0)
        front.draw(1.4)
        _canvas[region.as_pointer()] = front, {}, None
        return
    lights = _lights(now.traces, net.electric_field)
    if rail:
        _cards(front, now, lights, x0 + 12 * ui, y0 + 8 * ui, x0 + rail - 8 * ui, high, ui)
    # What stands above and below the lanes
    left, right = x0 + rail + 34 * ui, x1 - 14 * ui
    words = now.title + ("   HELD" if held else "")
    end = front.text(left, high - 9 * ui, words, 9 * ui, (*((0.85, 0.32, 0.08) if held else INK), 1), True, apart=1.2 * ui)
    if now.note:
        front.text(end + 10 * ui, high - 9 * ui, front.fit(now.note, 9 * ui, max(right - end - 12 * ui, 1)), 9 * ui, (*SOFT, 1))
    high -= 16 * ui
    back.draw(1.0)
    under, spots, boxes, gap = Canvas(ui), {}, {}, 9 * ui
    tall = (high - low - gap * (len(now.lanes) - 1)) / max(len(now.lanes), 1)
    for k, lane in enumerate(now.lanes):
        top = high - k * (tall + gap)
        boxes[lane[0]] = (left, top - tall, right, top), lane
    for key, (box, lane) in boxes.items():      # all of the white first, so that no lane hides a glow
        under = Canvas(ui)
        later = _Later()
        spots[key] = _lane(under, later, front, lane, now, lights, box, ui)
        under.draw(1.0)
        later.draw_all(lines)
    x = left + (right - left) * now.pen
    front.line([(x, low), (x, high)], (*CYAN, 0.55))
    room = 0.0
    for share, words in now.ticks:
        at = left + (right - left) * share
        wide = front.wide(words, 8.5 * ui)
        if words and at - wide / 2 > room and at + wide / 2 < right + 10 * ui and share >= 0:
            front.text(at - wide / 2, low - 12 * ui, words, 8.5 * ui, (*SOFT, 1))
            room = at + wide / 2 + 8 * ui
    if not any(words for _share, words in now.ticks):
        front.text(left, low - 13 * ui, front.fit(now.foot, 9 * ui, right - left), 9 * ui, (*SOFT, 1))
    if still and not held and now.title == "ROLL" and now.pen < 0.02:
        words = "Press Run to let the signals run through"
        front.text((left + right - front.wide(words, 11 * ui)) / 2, high - tall / 2, words, 11 * ui, (*SOFT, 1))
    _pointer(front, region, now, boxes, spots, ui)
    front.draw(1.4)
    _canvas[region.as_pointer()] = front, spots, now


class _Later:
    """Collects thick lines, to draw them once the lane below them is there."""

    def __init__(self):
        self.rows = []

    def draw(self, *row):
        self.rows.append(row)

    def draw_all(self, pen):
        for row in self.rows:
            pen.draw(*row)


def _pointer(pen, region, now, boxes, spots, ui):
    """The value of the trace under the mouse, and why it may look strange."""
    pick, mouse = hover.now['pick'], hover.now['mouse']
    if not pick or pick[0] != 'TRACE' or not mouse or mouse[0] != region.as_pointer():
        return
    trace = next((t for t in now.traces if t.index == pick[1][0] and t.name == pick[1][1]), None)
    if trace is None:
        return
    key, points = next(((key, own[trace.index]) for key, own in spots.items() if trace.index in own), (None, None))
    if key is None:
        return
    (x0, y0, x1, y1), _lane_ = boxes[key]
    unit, mx = scope.UNITS[trace.what], mouse[1]
    if x0 <= mx <= x1:
        k = int(np.abs(points[:, 0] - mx).argmin())
        x, y = points[k]
        pen.line([(x, y0), (x, y1)], (*INK, 0.35))
        pen.circle(x, y, 4.5 * ui, (1, 1, 1, 1), 20)
        pen.circle(x, y, 3.2 * ui, (*trace.tone, 1), 20)
        head = f"{_value(float(trace.values[k]), unit)}  {trace.name}"
    else:
        x, y, head = x0 + 20 * ui, (y0 + y1) / 2, trace.name
    rows = [trace.words, *pen.wrap(_why(trace), 9 * ui, 230 * ui)]
    wide = max([pen.wide(head, 11 * ui, 0, True)] + [pen.wide(r, 9 * ui) for r in rows]) + 20 * ui
    tall = (24 + 13 * len(rows)) * ui
    left = x + 12 * ui if x + 12 * ui + wide < x1 else max(x - 12 * ui - wide, x0)
    low = min(max(y + 10 * ui, y0), max(b[0][3] for b in boxes.values()) - tall)
    for s in (3, 2, 1):
        pen.box(left - s * ui, low - s * ui - ui, left + wide + s * ui, low + tall + s * ui - ui, (0.2, 0.4, 0.55, 0.07), 6 * ui)
    pen.box(left, low, left + wide, low + tall, (1, 1, 1, 1), 5 * ui, (*trace.tone, 1), (*_mix(ICE, WHITE, 0.4), 1))
    pen.text(left + 10 * ui, low + tall - 16 * ui, head, 11 * ui, (*INK, 1), True)
    for k, row in enumerate(rows):
        pen.text(left + 10 * ui, low + tall - (30 + 13 * k) * ui, row, 9 * ui, (*SOFT, 1))


# ---- the mouse

def pick(region, x, y):
    """(action, what) at a place of an oscilloscope. Near a trace, that trace."""
    found = _canvas.get(region.as_pointer())
    if not found:
        return None
    pen, spots, now = found
    spot = pen.hit(x, y)
    if spot is None or spot[4] != 'LANE':
        return spot and (spot[4], spot[5])
    best = None
    for index, points in spots.get(spot[5], {}).items():
        a, b = points[:-1], points[1:]
        if not len(a):
            continue
        near = (np.minimum(a[:, 0], b[:, 0]) < x + 16 * pen.ui) & (np.maximum(a[:, 0], b[:, 0]) > x - 16 * pen.ui)
        a, d = a[near], (b - a)[near]
        if not len(a):
            continue
        t = np.clip(((x, y) - a) * d, None, None).sum(1) / np.maximum((d * d).sum(1), 1e-9)
        far = np.linalg.norm(a + np.clip(t, 0, 1)[:, None] * d - (x, y), axis=1).min()
        if best is None or far < best[0]:
            best = far, index
    if best and best[0] < 14 * pen.ui:
        trace = next(t for t in now.traces if t.index == best[1])
        return 'TRACE', (trace.index, trace.name, trace.signal)
    return 'LANE', spot[5]


class FLOW_OT_scope_click(bpy.types.Operator):
    bl_idname = "flow_sim.scope_click"
    bl_label = "Use the Oscilloscope"
    bl_description = "Press a button of the oscilloscope, or select the part of a trace"
    bl_options = {'INTERNAL', 'UNDO'}
    wheel: bpy.props.IntProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return space and space.type == 'NODE_EDITOR' and space.tree_type == scope.EDITOR and context.region.type == 'WINDOW'

    def invoke(self, context, event):
        from . import tags
        settings = context.scene.flow_net.scope
        if self.wheel:
            if settings.view == 'CLOSE':
                settings.waves = min(max(settings.waves + self.wheel, 1), 20)
            else:
                settings.span = min(max(settings.span * 1.25 ** self.wheel, 0.5), 120)
            return {'FINISHED'}
        found = pick(context.region, event.mouse_region_x, event.mouse_region_y)
        action, what = found or (None, None)
        if action == 'RUN':
            bpy.ops.flow_sim.scope_run()
        elif action == 'VIEW':
            release(context.scene)
            settings.view = what
        elif action == 'ADD':
            bpy.ops.flow_sim.channel()
        elif action == 'FIRST':
            begin(context, what)
        elif action == 'TRACE' and context.mode == 'OBJECT':
            tags.choose(context, context.view_layer.objects.get(what[1]), event.shift)
        context.area.tag_redraw()
        return {'FINISHED'}


# ---- handlers

@persistent
@timed("Oscilloscope on frame")
def _on_frame(_scene, _depsgraph=None):
    scope.redraw()


@persistent
def _on_load(*_):
    _held.clear()
    _canvas.clear()


CLASSES = (FLOW_OT_scope_run, FLOW_OT_scope_click)
_handle, _keys = None, []


def start():
    global _handle
    if bpy.app.background:
        return
    _handle = bpy.types.SpaceNodeEditor.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL')
    bpy.app.handlers.frame_change_post.append(_on_frame)
    clock.listeners.append(_on_frame)
    bpy.app.handlers.load_post.append(_on_load)
    keys = bpy.context.window_manager.keyconfigs.addon
    if keys:
        own = keys.keymaps.new(name="Node Editor", space_type='NODE_EDITOR')
        flat = keys.keymaps.new(name="View2D")      # it takes the wheel before the editor does
        for kind, wheel in (('LEFTMOUSE', 0), ('WHEELUPMOUSE', -1), ('WHEELDOWNMOUSE', 1)):
            table = flat if wheel else own
            item = table.keymap_items.new(FLOW_OT_scope_click.bl_idname, kind, 'PRESS', head=True)
            item.properties.wheel = wheel
            _keys.append((table, item))


def stop():
    global _handle
    for table, item in _keys:
        table.keymap_items.remove(item)
    _keys.clear()
    for handlers, func in ((clock.listeners, _on_frame), (bpy.app.handlers.frame_change_post, _on_frame), (bpy.app.handlers.load_post, _on_load)):
        if func in handlers:
            handlers.remove(func)
    if _handle:
        bpy.types.SpaceNodeEditor.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
    _on_load()
