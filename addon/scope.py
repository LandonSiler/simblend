# SPDX-License-Identifier: GPL-3.0-or-later
"""The oscilloscope of the Sim tab.

Whole Run draws the values that are stored for every frame. One wave of the mains is
far shorter than a frame, so Close Up works the network out again in tiny steps, starting
from the state that it had at one frame.
"""
import math

import bpy
import numpy as np

from . import display, model

STEPS = 320         # in each wave
SETTLE = 4          # waves that pass before the picture begins
COLORS = ((1.0, 0.82, 0.2), (0.25, 0.8, 1.0), (1.0, 0.4, 0.75), (0.45, 0.95, 0.45),
          (1.0, 0.55, 0.2), (0.75, 0.6, 1.0))
UNITS = {'VOLTS': "V", 'AMPS': "A", 'WATTS': "W", 'INPUT': "V"}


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
        parts = sim.parts['ELECTRIC']
        if list(parts) != list(field['flow_part_names']):
            raise ValueError("The network has changed, so calculate it again first")
        kept = np.array(field['flow_states'][:]).reshape(
            field['flow_frames'], len(parts), len(model.STATE) + 1)[spot]
        for part, row in zip(parts.values(), kept):
            for key, value in zip(model.STATE, row):
                setattr(part, key, bool(value) if key in {'blown', 'pulled'} else float(value))
            if part.role == 'BATTERY':
                part.energy = float(row[-1])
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


def tracing(sim, waves, window, fine=STEPS, settle=SETTLE):
    """Follow the electricity in steps far shorter than a wave.

    Gives None after every step, so a caller can do something else in between, and at last
    (values, step length, frequency). The values are (steps, parts, 3): volts, amps and volts
    on the In side. Without alternating current they cover window seconds.
    """
    net = sim.net
    slow = net.time_scale / (sim.scene.render.fps / sim.scene.render.fps_base) / net.substeps
    sim.clock, sim.starved, sim.step_seconds = 0.0, {}, slow * net.substeps
    parts = list(sim.parts['ELECTRIC'].values())
    head, q, network = sim._settle_links(None, slow)
    hertz = max((p.hertz for p in parts), default=0.0)
    root = math.sqrt(2)
    for part in parts:
        s = part.obj.flow_part
        if part.off:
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
    if hertz:
        dt, count, skip = 1 / hertz / fine, int(waves * fine) + 1, settle * fine
    else:
        dt, count, skip = window / 800, 801, 0
    out, q = np.zeros((count, len(parts), 3)), None
    bridges = [p for p in parts if p.splits and not p.off]
    for step in range(skip + count):
        sim.instant = step * dt
        for _ in range(3):
            network = sim._build('ELECTRIC', dt)
            network.q = q
            head, q = network.solve()
            wrong = [p for p in bridges if head[p.nodes[0]] * p.sign < -1e-9]
            for part in wrong:
                part.sign = -part.sign
            if not wrong:
                break
        if step >= skip:
            out[step - skip] = [_probe(p, head, q) for p in parts]
        sim._advance('ELECTRIC', network, head, q, dt)
        yield None
    sim.instant = None
    yield out, dt, hertz


def _probe(part, head, q):
    """Volts, amps and In side volts of a part at one instant."""
    if part.role in model.TUBES:
        flows = [q[row[0]] for row in part.segments]
        return head[part.nodes[0]], max(flows, key=abs, default=0.0), 0.0
    here, amps = head[part.nodes[0]], q[part.main]
    if part.off:
        return here, 0.0, here
    if part.role in model.LINKED or part.splits:
        if part.role == 'RECTIFIER' and part.splits and part.second is not None:
            amps = amps - q[part.second]        # what its own capacitor takes stays inside
        return head[part.nodes[1]], amps, here
    if len(part.nodes) > 1:
        return here - head[part.nodes[1]], amps, here
    return here, amps, here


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
        _cache.update(key=key, data=np.array(field['flow_scope'][:]).reshape(steps, -1, 3))
    return _cache['data'], field['flow_scope_info'][:]


def lines(context):
    """What the scope shows now: (title, seconds, [(name, what, values)], playhead) or a note."""
    net = context.scene.flow_net
    scope, field = net.scope, net.electric_field
    if field is None or field.get('flow_live') and field.name not in display.live:
        return "Connect some electric parts to see their signals"
    names = list(field['flow_part_names'])
    roles = list(field['flow_part_roles'])
    wanted = [(row.part.name, row.show) for row in scope.traces if row.use and row.part
              and row.part.name in names]
    if not any(row.part for row in scope.traces):
        obj = context.view_layer.objects.active
        if obj is None or obj.name not in names:
            return "Select an electric part, or add channels in the sidebar"
        wanted = [(obj.name, 'VOLTS'), (obj.name, 'AMPS')]
        if roles[names.index(obj.name)] in model.LINKED:
            wanted.insert(1, (obj.name, 'INPUT'))
    if not wanted:
        return "No channel is on"
    out = []
    if scope.view == 'CLOSE':
        found = _close_up(field)
        if found is None:
            return "Working it out" if field.get('flow_live') else \
                "Click Capture in the sidebar to look closer at this frame"
        data, (steps, dt, hertz, at) = found
        if data.shape[1] != len(names):
            return "Working it out"
        for name, what in wanted:
            k = names.index(name)
            column = {'VOLTS': 0, 'AMPS': 1, 'INPUT': 2}.get(what)
            volts = data[:, k, 0]
            values = volts * data[:, k, 1] if column is None else data[:, k, column]
            out.append((name, what, values))
        kind = f"{hertz:g} Hz" if hertz else "steady"
        return f"Close Up at frame {at:.0f}, {kind}", (steps - 1) * dt, out, None
    table, (start, frames) = display.table_of(field)[0], display.span(field)
    if not frames:
        return "Working it out"
    for name, what in wanted:
        k = names.index(name)
        role = roles[k]
        column = {'AMPS': 'flow', 'WATTS': 'watts', 'INPUT': 'across'}.get(
            what, 'across' if role in display.IN_LINE else 'pot')
        if column == 'watts' and role in display.IN_LINE:
            column = 'loss'
        at = model.COLUMNS.index(column)
        out.append((name, what, table[:, k, at if at < table.shape[2] else 0]))
    head = (context.scene.frame_current - start) / max(frames - 1, 1)
    alternating = table.shape[2] > 8 and table[:, :, 8].any()
    return ("Whole Run" + (", AC as RMS values" if alternating else ""),
            (frames - 1) * field['flow_seconds_per_frame'], out, min(max(head, 0), 1))


# ---- drawing

def _round(x):
    """The next 1, 2 or 5 step."""
    if x <= 0:
        return 1.0
    power_ = 10 ** math.floor(math.log10(x))
    return next(k * power_ for k in (1, 2, 5, 10) if k * power_ >= x * 0.9999)


def scale_of(sets):
    """(units per division, value at the lowest line) for 8 divisions."""
    low = min(min(float(v.min()) for v in sets), 0.0)
    high = max(max(float(v.max()) for v in sets), 0.0)
    if low > -0.02 * high:      # small undershoots do not need half the screen
        step = _round(max(high, 1e-9) / 7.5)
        return step, 0.0
    if high < -0.02 * low:
        step = _round(-low / 7.5)
        return step, -8 * step
    step = _round(max(high, -low) / 3.8)
    return step, -4 * step


def seconds_text(x):
    for size, unit in ((86400, "days"), (3600, "h"), (60, "min"), (1, "s"), (1e-3, "ms")):
        if x >= size * 0.9995:
            return f"{x / size:.3g} {unit}"
    return f"{x * 1e6:.3g} us"


def _text(x, y, size, text, color):
    import blf
    blf.size(0, size)
    blf.color(0, *color)
    blf.position(0, x, y, 0)
    blf.draw(0, text)


def _fit(text, size, wide):
    import blf
    blf.size(0, size)
    if blf.dimensions(0, text)[0] <= wide:
        return text
    while text and blf.dimensions(0, text + "...")[0] > wide:
        text = text[:-1]
    return text + "..."


def draw():
    """Draw the scope over the lower part of the Sim node editor."""
    context = bpy.context
    space = context.space_data
    if space.tree_type != 'FlowNodeTree' or not context.scene.flow_net.scope.show:
        return
    import gpu
    from gpu_extras.batch import batch_for_shader
    ui = context.preferences.system.ui_scale
    left, right = 10 * ui, context.region.width - 10 * ui
    for region in context.area.regions:     # sidebar and toolbar lie on top
        if region.type == 'UI' and region.width > 1:
            right -= region.width
        elif region.type == 'TOOLS' and region.width > 1:
            left += region.width
    low, tall = 10 * ui, context.region.height * context.scene.flow_net.scope.height
    legend, size = 190 * ui, 11 * ui
    if right - left < 1.6 * legend or tall < 110 * ui:
        return
    flat = gpu.shader.from_builtin('UNIFORM_COLOR')
    line = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')

    def block(x0, y0, x1, y1, color):
        flat.bind()
        flat.uniform_float("color", color)
        batch_for_shader(flat, 'TRI_STRIP',
                         {"pos": [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]}).draw(flat)

    def stroke(points, color, wide, kind='LINE_STRIP'):
        line.bind()
        line.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
        line.uniform_float("lineWidth", wide)
        line.uniform_float("color", color)
        batch_for_shader(line, kind, {"pos": [(float(x), float(y), 0.0) for x, y in points]}).draw(line)

    gpu.state.blend_set('ALPHA')
    block(left, low, right, low + tall, (0.035, 0.045, 0.05, 0.96))
    x0, x1, y0, y1 = left + legend, right - 10 * ui, low + 24 * ui, low + tall - 26 * ui
    block(x0, y0, x1, y1, (0.01, 0.05, 0.045, 1))
    grid = [p for k in range(11) for p in ((x0 + (x1 - x0) * k / 10, y0), (x0 + (x1 - x0) * k / 10, y1))]
    grid += [p for k in range(9) for p in ((x0, y0 + (y1 - y0) * k / 8), (x1, y0 + (y1 - y0) * k / 8))]
    stroke(grid, (0.25, 0.42, 0.4, 0.45), 1.0 * ui, 'LINES')
    white, grey = (0.95, 0.97, 0.97, 1), (0.65, 0.72, 0.72, 1)
    top = low + tall - 17 * ui
    found = lines(context)
    if isinstance(found, str):
        _text(left + 10 * ui, top, size, "Oscilloscope", white)
        _text(x0 + 12 * ui, (y0 + y1) / 2, size * 1.15, _fit(found, size * 1.15, x1 - x0 - 20 * ui), white)
        gpu.state.blend_set('NONE')
        return
    title, seconds, sets, playhead = found
    _text(left + 10 * ui, top, size, "Oscilloscope", white)
    _text(x0, top, size, _fit(title, size, (x1 - x0) * 0.7), grey)
    _text(x1 - 105 * ui, top, size, f"{seconds_text(seconds / 10)} / div", grey)
    scales = {unit: scale_of([v for _n, w, v in sets if UNITS[w] == unit])
              for unit in {UNITS[w] for _n, w, _v in sets}}
    y = top - 20 * ui
    for k, (name, what, values) in enumerate(sets):
        color, unit = COLORS[k % len(COLORS)], UNITS[what]
        step, base = scales[unit]
        level = y0 + (np.clip((values - base) / (8 * step), 0, 1)) * (y1 - y0)
        pick = np.unique(np.linspace(0, len(values) - 1, min(len(values), 1500)).astype(int))
        along = x0 + (x1 - x0) * pick / max(len(values) - 1, 1)
        stroke(list(zip(along, level[pick])), (*color, 0.95), 1.8 * ui)
        if y < low + 12 * ui:
            continue
        label = f"{name}{' in' if what == 'INPUT' else ''}, {step:g} {unit} / div"
        _text(left + 10 * ui, y, size, _fit(label, size, legend - 20 * ui), (*color, 1))
        rms = math.sqrt(float((values ** 2).mean()))
        mean = float(values.mean())
        mean = 0.0 if abs(mean) < 1e-4 * rms else mean
        for text in (f"{_short(values.min())} to {_short(values.max())} {unit}",
                     f"average {_short(mean)}, RMS {_short(rms)}"):
            y -= 14 * ui
            if y > low + 6 * ui:
                _text(left + 16 * ui, y, size * 0.92, text, grey)
        y -= 20 * ui
    for unit, (step, base) in scales.items():
        zero = y0 - base / (8 * step) * (y1 - y0)
        stroke([(x0, zero), (x1, zero)], (0.6, 0.75, 0.72, 0.5), 1.2 * ui)
    if playhead is not None:
        x = x0 + (x1 - x0) * playhead
        stroke([(x, y0), (x, y1)], (0.35, 0.6, 1.0, 0.9), 1.5 * ui)
    for k in range(0, 11, 2):
        _text(x0 + (x1 - x0) * k / 10 - (0 if k == 0 else 14 * ui if k < 10 else 40 * ui), low + 8 * ui,
              size * 0.9, seconds_text(seconds * k / 10) if k else "0", grey)
    gpu.state.blend_set('NONE')


def _short(x):
    return "0" if abs(x) < 5e-7 else f"{x:.3g}" if abs(x) < 1000 else f"{x:,.0f}"


# ---- settings and buttons

def _redraw(_self, context):
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'NODE_EDITOR':
                area.tag_redraw()


class FlowTrace(bpy.types.PropertyGroup):
    use: bpy.props.BoolProperty(name="Show", default=True, update=_redraw)
    part: bpy.props.PointerProperty(name="Part", type=bpy.types.Object, update=_redraw)
    show: bpy.props.EnumProperty(name="Signal", default='VOLTS', update=_redraw, items=(
        ('VOLTS', "Volts", "Between both sides of a component, or on the Out side of a converting part"),
        ('AMPS', "Amps", "Through the part"), ('WATTS', "Watts", "Volts times amps"),
        ('INPUT', "Volts In", "On the In side")))


class FlowScope(bpy.types.PropertyGroup):
    show: bpy.props.BoolProperty(name="Oscilloscope", default=False, update=_redraw,
                                 description="Draw the calculated signals over the lower part of "
                                             "this editor")
    view: bpy.props.EnumProperty(name="View", default='RUN', update=_redraw, items=(
        ('RUN', "Whole Run", "Every frame of the calculation"),
        ('CLOSE', "Close Up", "The true waves within a fraction of a second")))
    waves: bpy.props.IntProperty(name="Waves", default=3, min=1, max=20,
                                 description="How many waves of alternating current a capture holds")
    window: bpy.props.FloatProperty(name="Window (ms)", default=100.0, min=0.001,
                                    description="Length of a capture without alternating current")
    height: bpy.props.FloatProperty(name="Height", default=0.5, min=0.15, max=0.95, subtype='FACTOR',
                                    update=_redraw)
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
            capture(context, context.scene.frame_current)
        except ValueError as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        field = context.scene.flow_net.electric_field
        field['flow_scope_stamp'] = field.get('flow_scope_stamp', 0) + 1
        context.scene.flow_net.scope.view = 'CLOSE'
        context.scene.flow_net.scope.show = True
        return {'FINISHED'}


class FLOW_OT_channel(bpy.types.Operator):
    bl_idname = "flow_sim.channel"
    bl_label = "Oscilloscope Channel"
    bl_description = "Add the volts and amps of the selected part, or remove a channel"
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
        for what in ('VOLTS', 'AMPS'):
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
        return context.space_data.tree_type == 'FlowNodeTree'

    def draw_header(self, context):
        self.layout.prop(context.scene.flow_net.scope, "show", text="")

    def draw(self, context):
        layout, scope = self.layout, context.scene.flow_net.scope
        layout.row().prop(scope, "view", expand=True)
        field = context.scene.flow_net.electric_field
        found = field and _close_up(field)
        hertz = found and found[1][2]
        if not (field and field.get('flow_live')):      # live, it follows along by itself
            layout.operator("flow_sim.capture", icon='RESTRICT_RENDER_OFF')
        col = layout.column(align=True)
        col.prop(scope, "waves")
        if not hertz:
            col.prop(scope, "window")
        col.prop(scope, "height", slider=True)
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


CLASSES = (FlowTrace, FlowScope, FLOW_OT_capture, FLOW_OT_channel, FLOW_PT_scope)
_handle = None


def start():
    global _handle
    if not bpy.app.background:
        _handle = bpy.types.SpaceNodeEditor.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL')


def stop():
    global _handle
    if _handle:
        bpy.types.SpaceNodeEditor.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
    _cache.clear()
