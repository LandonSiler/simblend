# SPDX-License-Identifier: GPL-3.0-or-later
"""Step Down: works out the parts that lower a voltage, and builds them already wired.

design() has the formulas and knows nothing of Blender. The operator finds the voltage and the
load around the selected part, shows what the choice costs, and places the parts.
"""
import math

import bpy
import numpy as np
from bpy.props import BoolProperty, EnumProperty, FloatProperty, StringProperty
from mathutils import Vector

from . import anchor, components, display, geometry, grow, model, models, nodes, power, scope
from .batteries import short

SWING = 0.3         # of a coil's current, next to the load: the usual middle between size and ripple
MARGIN = 1.25       # that a capacitor's rating stays above the highest voltage it could see
E6 = (1.0, 1.5, 2.2, 3.3, 4.7, 6.8, 10.0)       # the steps that capacitors and coils are sold in
RATINGS = (6.3, 10, 16, 25, 35, 50, 63, 100, 160, 200, 250, 400, 450, 630, 1000, 1600, 2500)
METHODS = (
    ('RC', "PWM + Resistor", "A PWM switch, a resistor and a capacitor. The On Time sets the voltage"),
    ('LC', "PWM + LC Filter", "A PWM switch with an inductor and a capacitor, as in a real buck converter. High efficiency"),
    ('R', "Resistor", "One resistor. Simple, but right for one current only"))


def _up(x):
    """The next larger value that parts are sold in."""
    if x <= 0:
        return x
    ten = 10 ** math.floor(math.log10(x))
    return next(k * ten for k in E6 if k * ten >= x * 0.9999)


def _three(x):
    return float(f"{x:.3g}")


def design(method, source, target, amps, khz=20.0, ripple=0.5):
    """The parts that bring source volts down to target volts for a load that draws amps.

    Returns a dict with the settings of each part, the watts it wastes, the volts that the load
    would get at half the current, and the ripple.
    """
    if not 0 < target < source:
        raise ValueError("The target must be lower than the voltage that comes in")
    if amps <= 0:
        raise ValueError("Set the current that the load draws, as the parts depend on it")
    over, load, hertz = source - target, target / amps, khz * 1000
    rated = next((v for v in RATINGS if v >= MARGIN * source), MARGIN * source)
    if method == 'R':
        ohms = _three(over / amps)
        return dict(resistor=dict(resistance=ohms), heat=over * amps, waste=over * amps, ripple=0.0,
                    half=source * 2 * load / (2 * load + ohms))
    if method == 'RC':
        # Current flows during the pulses only: amps = share * over / ohms. Half on leaves the
        # most room to turn it up or down later.
        ohms = _three(0.5 * over / amps)
        share = amps * (ohms + model.PWM_OHMS) / over
        farads = _up(amps * (1 - share) / (hertz * ripple) * 1e6) / 1e6
        return dict(pwm=dict(duty=100 * share, khz=khz), resistor=dict(resistance=ohms),
                    capacitor=dict(microfarads=farads * 1e6, rated_volts=rated, ripple_volts=ripple,
                                   start_volts=target),
                    heat=over * amps, waste=over * amps, ripple=amps * (1 - share) / (hertz * farads),
                    half=source * share * 2 * load / (ohms + share * 2 * load))
    drop = components.DIODES['SCHOTTKY'][1]
    wire = _three(0.01 * load)
    share = (target + drop + amps * (wire + model.PWM_OHMS)) / (source + drop)
    if share >= 1:
        raise ValueError("The target is too close to the voltage that comes in for a PWM switch")
    across = (source - target) * share / hertz         # volt-seconds on the coil in each pulse
    henries = _up(across / (SWING * amps) * 1e3) / 1e3
    swing = across / henries
    farads = _up(swing / (8 * hertz * ripple) * 1e6) / 1e6
    return dict(pwm=dict(duty=100 * share, khz=khz, diode_type='SCHOTTKY'),
                coil=dict(millihenries=henries * 1e3, coil_ohms=wire),
                capacitor=dict(microfarads=farads * 1e6, rated_volts=rated, ripple_volts=ripple,
                                   start_volts=target),
                heat=0.0, waste=(1 - share) * drop * amps + amps ** 2 * (wire + model.PWM_OHMS),
                ripple=swing / (8 * hertz * farads), half=target, least=swing / 2)


def report(method, source, target, amps, khz, ripple):
    """[(line, icon)] that tell what a design is and what it costs."""
    plan = design(method, source, target, amps, khz, ripple)
    out = []
    if 'pwm' in plan:
        out.append((f"PWM switch, on {plan['pwm']['duty']:.1f}% of the time", 'DOT'))
    if 'resistor' in plan:
        out.append((f"Resistor, {short(plan['resistor']['resistance'])} ohm", 'DOT'))
    if 'coil' in plan:
        out.append((f"Inductor, {short(plan['coil']['millihenries'])} mH", 'DOT'))
    if 'capacitor' in plan:
        out.append((f"Capacitor, {short(plan['capacitor']['microfarads'])} uF, "
                    f"{short(plan['capacitor']['rated_volts'])} V", 'DOT'))
        out.append((f"Ripple about {short(plan['ripple'])} V", 'DOT'))
    used = target * amps
    share = 100 * used / (used + plan['waste'])
    out.append((f"The load gets {short(used)} W. {short(plan['waste'])} W turns into heat "
                f"({share:.0f}% efficient)", 'CHECKMARK' if share > 80 else 'ERROR'))
    if method != 'LC':
        out.append((f"Only right near {short(amps)} A: at half of that it gives {short(plan['half'])} V", 'ERROR'))
        if share <= 80:
            try:
                other = design('LC', source, target, amps, khz, ripple)
                out.append((f"PWM + LC Filter would waste about {short(other['waste'])} W instead", 'INFO'))
            except ValueError:
                pass
    else:
        out.append((f"Holds its voltage down to about {short(plan['least'])} A", 'INFO'))
    return out


# ---- what is there already

def _after(node):
    """[(mesh, side of it)] that a node's Out side is wired to."""
    return [(end.node.part, nodes._end(end)) for _link, start, end in nodes._wires(node.id_data)
            if start.node == node and end.node.part and start.bl_idname == nodes.SOCKETS['ELECTRIC']]


def _before(node):
    return [start.node for _link, start, end in nodes._wires(node.id_data)
            if end.node == node and start.node.part and end.bl_idname == nodes.SOCKETS['ELECTRIC']]


def place_of(context, obj):
    """The node to build after, for the selected part. A load means the cable in front of it."""
    tree = nodes.ensure(context.scene)
    node = nodes.part_nodes(tree).get(obj)
    if node is None or 'ELECTRIC' not in model.domains(obj):
        return None
    if node.role in {'LOAD', 'MOTOR', 'LED', 'PUMP', 'CAPACITOR', 'BUZZER', 'SENSOR'}:
        near = _before(node)
        node = next((n for n in near if n.role == 'CABLE'), None) or next(iter(near), None)
    return node


def _behind(node):
    """Every node that can be reached through Out sides, except by a way back to this one."""
    held, seen, todo = nodes.part_nodes(node.id_data), {}, [node]
    while todo:
        for obj, _side in _after(todo.pop()):
            near = held.get(obj)
            if near and near != node and near.name not in seen:
                seen[near.name] = near
                todo.append(near)
    return list(seen.values())


def _loads(node):
    """[(role, settings)] of everything behind a node that uses power."""
    out, seen, todo = [], {node.name}, [obj for obj, _side in _after(node)]
    held = nodes.part_nodes(node.id_data)
    while todo:
        near = held.get(todo.pop())
        if near is None or near.name in seen:
            continue
        seen.add(near.name)
        if near.role in {'LOAD', 'MOTOR', 'PUMP', 'LED', 'BUZZER', 'SENSOR'}:
            out.append((near.role, near.part.flow_part))
        elif near.role in model.WIRES:
            todo += [obj for obj, _side in _after(near)]
    return out


def rated_volts(loads):
    """What the most delicate load is made for."""
    return min((components.LEDS[s.led_color][1] * s.led_count if role == 'LED'
                else components.SENSORS[s.sensor_type].high if role == 'SENSOR' else s.volts
                for role, s in loads), default=0.0)


def amps_at(loads, volts):
    """What the loads draw together at a voltage."""
    total = 0.0
    for role, s in loads:
        if role == 'MOTOR':
            total += s.watts / (s.efficiency / 100) / s.volts * min(s.motor_load, 100) / 100
        elif role == 'LED':
            total += s.led_amps
        elif role == 'SENSOR':
            total += components.SENSORS[s.sensor_type].amps
        else:
            total += volts * s.watts / s.volts ** 2
    return total


def volts_at(context, node):
    """The volts at a node: from the result, or else from the sources that it is wired to."""
    net, name = context.scene.flow_net, node.part.name
    field = net.electric_field
    if field is not None and name in field['flow_part_names'] and display.span(field)[1]:
        table = display.table_of(field)[0]
        volts = float(table[:, list(field['flow_part_names']).index(name), 0].max())
        if volts > 0.5:
            return volts
    kinds = nodes._power_of(node.id_data)
    group, best = kinds.group(node.name, power.OUT if node.role in model.TWO_SIDED else power.IN), 0.0
    for other in node.id_data.nodes:
        if getattr(other, 'part', None):
            s = other.part.flow_part
            for side in power.makes(other.role, s):
                if kinds.group(other.name, side) == group:
                    best = max(best, {'CONVERTER': s.out_volts, 'INVERTER': s.ac_volts,
                                      'SOLAR': s.panel_volts}.get(other.role, s.volts))
    return best


# ---- building it

def build(context, node, plan, volts, amps, add_load):
    """Place the parts behind a node. Returns the new objects by what they are."""
    net, first = context.scene.flow_net, node.part
    after, made, pairs = _after(node), {}, []
    room = _open_up(context, node, after)

    def make(key, name, role, near, larger=1.0, **settings):
        obj = grow.make(context, name, role, near, larger)
        obj.flow_part.role = role
        for what, value in settings.items():
            setattr(obj.flow_part, what, value)
        made[key] = obj
        pairs.extend((other, obj, side) for other, side in near)
        context.view_layer.update()
        return obj

    def wire(key, name, last, *onto):
        return make(key, name, 'CABLE', [(last, 'OUT'), *onto])

    with nodes.quiet():
        for obj, _side in after:        # take the old connections apart
            nodes._remove(first, obj, "links")
            nodes._remove(first, obj, "cuts")
            first.flow_part.cuts.add().target = obj
        last = first
        if node.role != 'CABLE':
            last = wire('lead', "Step Down Cable", last)
        steps = [(key, name, role, plan[key]) for key, name, role in (
            ('pwm', "PWM Switch", 'PWM'), ('resistor', "Step Down Resistor", 'RESISTOR'),
            ('coil', "Filter Inductor", 'INDUCTOR')) if key in plan]
        for k, (key, name, role, settings) in enumerate(steps):
            larger = 1.0
            if role == 'RESISTOR':      # large enough to get rid of its heat, with room to spare
                larger = _larger(plan['heat'] * 1.5, geometry.shape_of(
                    last, context.evaluated_depsgraph_get()))
            last = make(key, name, role, [(last, 'OUT')], larger, **settings)
            if k < len(steps) - 1:
                last = wire('between', "PWM Cable", last)
        middle = last
        if 'capacitor' in plan:
            last = middle = wire('middle', "Filter Cable", last)
        if room:
            _close_up(context, room, middle)
        for k, (obj, side) in enumerate(after):
            wire(f'output{k or ""}', "Output Cable", middle, (obj, side))
        if not after:
            last = wire('output', "Output Cable", last)
            if add_load:
                make('load', "Load", 'LOAD', [(last, 'OUT')], volts=volts, watts=volts * amps)
        if 'capacitor' in plan:         # hangs on the middle of the cable, now that both its ends are taken
            make('capacitor', "Filter Capacitor", 'CAPACITOR', [(middle, 'OUT')], **plan['capacitor'])
        _settle(context, net, made, pairs)
    return made


FAR = 1000.0        # where parts wait while others are built in their place


def _open_up(context, node, after):
    """Make room behind a part: its cable ends earlier, and what is behind it steps aside for a moment.

    Returns (objects that wait, the way they went, where they were met), or None where nothing can move.
    """
    first, depsgraph = node.part, context.evaluated_depsgraph_get()
    if not after:
        return None
    anchor.capture(context.scene)
    shape = geometry.shape_of(first, depsgraph)
    spots = [geometry.nearest_spot(shape, geometry.shape_of(obj, depsgraph)) for obj, _side in after]
    meet = np.mean(spots, axis=0)
    behind = {other.part for other in _behind(node)}
    if node.role == 'CABLE':
        path, across = geometry.tube(shape)
        total = float(geometry.path_lengths(path)[-1])
        along = [geometry.project(path, spot) / total for spot in spots]
        end = 1 if min(along) > 0.75 else 0 if max(along) < 0.25 else None
        if end is None:
            return None         # they hang on its middle, so it has to stay
        stay = min(max(0.3 * total, 4 * across), 0.8 * total)
        spot, more = geometry.along(path, np.array((stay, stay * 1.02) if end else (total - stay, total - stay * 1.02)))
        way = more - spot
        anchor.move_end(first, end, spot)
    else:
        way = meet - np.array(shape.centre)
        way[2] = 0.0 if np.hypot(*way[:2]) > 1e-3 else way[2]
        for obj, _side in after:        # these start at the new parts from now on
            for tie in (obj.flow_part.tie_a, obj.flow_part.tie_b):
                if tie.part == first:
                    tie.part = None
    way = way / max(float(np.linalg.norm(way)), 1e-9)
    if any(_fixed(obj, behind) for obj in behind) or first in behind:
        context.view_layer.update()
        return None
    _shift(context, behind, way * FAR)
    return behind, way, meet


def _close_up(context, room, last):
    """Bring back what waited, no nearer than there is room for one more cable behind the last new part."""
    behind, way, meet = room
    context.view_layer.update()
    shape = geometry.shape_of(last, context.evaluated_depsgraph_get())
    across = geometry.tube(shape)[1] if last.flow_part.role == 'CABLE' else float(min(shape.high - shape.low)) / 4
    more = max(float((shape.verts @ way).max() - meet @ way) + 9 * across, 0.0)
    _shift(context, behind, way * (more - FAR))


def _fixed(obj, group):
    """Whether something else says where a part is."""
    data = obj.animation_data
    if obj.constraints or obj.parent and obj.parent not in group or data and data.drivers:
        return True
    return any(path.split('.')[-1] in {"location", "matrix_world"} for path in _paths(obj))


def _paths(obj):
    data = obj.animation_data
    action = data and data.action
    if not action:
        return []
    if getattr(action, 'layers', None):
        slot = data.action_slot
        bags = [strip.channelbag(slot) for layer in action.layers for strip in layer.strips] if slot else []
        return [c.data_path for bag in bags if bag for c in bag.fcurves]
    return [c.data_path for c in getattr(action, 'fcurves', ())]


def _shift(context, objs, by):
    with anchor.still():
        for obj in objs:
            if obj.parent not in objs:
                obj.matrix_world.translation += Vector(by)
        context.view_layer.update()


def _larger(watts, shape):
    """How much larger than usual a resistor has to be to stand this heat."""
    unit = bpy.context.scene.unit_settings.scale_length or 1.0
    size = grow.SIZE * geometry.tube(shape)[1] / 2 / grow.ACROSS['ELECTRIC']
    mesh = models.build('RESISTOR', "Size", [size * k for k in models.MODELS['RESISTOR'][2]])
    area = sum(p.area for p in mesh.polygons) * unit ** 2
    bpy.data.meshes.remove(mesh)
    return max(1.0, math.sqrt(watts / (components.RESISTOR_HEAT * area)))


def _settle(context, net, made, pairs, turned=None):
    """Keep the connections that were meant, and cut any that the new shapes make by accident.

    turned: a part whose Out side faces what was there before.
    """
    new, meant = set(made.values()), {frozenset(pair[:2]): pair for pair in pairs}
    touching = set()
    for a, b, _i, _j in model.touching(context.scene):
        pair = frozenset((a, b))
        if pair in meant:
            touching.add(pair)
        elif pair & new:
            a.flow_part.cuts.add().target = b
    for pair, (one, two, side) in meant.items():
        # Naming the sides keeps the direction right, wherever the shapes happen to meet.
        named = side in power.SIDES and one.flow_part.role in model.TWO_SIDED
        if pair in touching and all(model.connect_mode(o, net) in {'TOUCH', 'BOTH'} for o in pair) \
                and not named and two.flow_part.role not in model.TWO_SIDED:
            continue
        for obj in pair:
            if model.connect_mode(obj, net) == 'TOUCH':
                obj.flow_part.connect = 'BOTH'
        item = two.flow_part.links.add()
        item.target, item.target_end = one, side if named else 'AUTO'
        if two.flow_part.role in model.TWO_SIDED:
            item.end = 'OUT' if two == turned else 'IN'


def _retarget(self, _context):
    """Follow with the current that the loads draw at the new voltage, unless it was typed in."""
    if self.per_volt and abs(self.amps - self.guess) < 1e-4 * max(self.guess, 1e-6):
        self.guess = self.amps = self.fixed + self.per_volt * self.target


class FLOW_OT_step_down(bpy.types.Operator):
    bl_idname = "flow_sim.step_down"
    bl_label = "Step Down"
    bl_description = "Work out and build what lowers the voltage behind the selected cable or source, such as " \
                     "from 120 V to 50 V. Select a load to protect just that one"
    bl_options = {'REGISTER', 'UNDO'}

    part: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    source: FloatProperty(name="Input Voltage (V)", min=0.01, options={'SKIP_SAVE'})
    target: FloatProperty(name="Output Voltage (V)", min=0.01, options={'SKIP_SAVE'}, update=_retarget)
    amps: FloatProperty(name="Load (A)", min=0.0001, precision=3, options={'SKIP_SAVE'},
                        description="What the load draws at the wanted voltage. The parts depend on it")
    guess: FloatProperty(options={'HIDDEN', 'SKIP_SAVE'})
    per_volt: FloatProperty(options={'HIDDEN', 'SKIP_SAVE'})
    fixed: FloatProperty(options={'HIDDEN', 'SKIP_SAVE'})
    method: EnumProperty(name="With", items=METHODS, default='RC')
    khz: FloatProperty(name="PWM Frequency (kHz)", default=20.0, min=0.1, soft_max=500.0,
                       description="Faster pulses need smaller parts for the same ripple")
    ripple: FloatProperty(name="Most Ripple (V)", default=0.5, min=0.0001, precision=3,
                          description="Largest ripple or noise to accept, from the lowest to the highest point")
    add_load: BoolProperty(name="Add a Test Load", default=True,
                           description="End with a load that draws this current, as nothing is connected yet")
    show: BoolProperty(name="Show on the Oscilloscope", default=True)

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def _find(self, context):
        obj = bpy.data.objects.get(self.part) or nodes.chosen(context)
        node = place_of(context, obj) if obj and obj.type == 'MESH' else None
        if node is None:
            raise ValueError("Select an electric cable, source or load first")
        self.part = obj.name
        return node

    def invoke(self, context, _event):
        try:
            node = self._find(context)
        except ValueError as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        self._fill(context, node)
        return context.window_manager.invoke_props_dialog(self, width=380)

    def _fill(self, context, node):
        """Start from what is there."""
        loads = _loads(node)
        self.source = self.source or volts_at(context, node) or 120.0
        if not self.target:
            rated = rated_volts(loads)
            self.target = rated if 0 < rated < 0.98 * self.source else _three(self.source / 2)
        self.fixed = amps_at(loads, 0.0)
        self.per_volt = amps_at(loads, 1.0) - self.fixed
        if not self.amps or self.amps <= 0.00011:
            self.amps = self.guess = self.fixed + self.per_volt * self.target or 1.0

    def _alternating(self, context):
        node = nodes.part_nodes(context.scene.flow_net.tree).get(bpy.data.objects.get(self.part))
        return node and nodes.power_kind(node, node.outputs[0]) == 'AC'

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        alternating = self._alternating(context)
        row = layout.row()
        row.use_property_split = False
        row.prop(self, "method", expand=True)
        col = layout.column(align=True)
        col.prop(self, "source")
        col.prop(self, "target")
        col.prop(self, "amps")
        if self.method != 'R':
            col = layout.column(align=True)
            col.prop(self, "ripple")
            col.prop(self, "khz")
        box = layout.box().column(align=True)
        if alternating and self.method != 'R':
            box.label(text="This is AC. PWM needs DC, so add a rectifier first", icon='ERROR')
        else:
            try:
                for line, icon in report(self.method, self.source, self.target, self.amps, self.khz, self.ripple):
                    box.label(text=line, icon=icon)
            except ValueError as err:
                box.label(text=str(err), icon='ERROR')
        obj = bpy.data.objects.get(self.part)
        node = place_of(context, obj) if obj else None
        if node and not _after(node):
            layout.prop(self, "add_load")
        layout.prop(self, "show")

    def execute(self, context):
        try:
            node = self._find(context)
            self._fill(context, node)
            if self.method != 'R' and self._alternating(context):
                raise ValueError("This is alternating current. PWM needs DC, so add a rectifier first")
            plan = design(self.method, self.source, self.target, self.amps, self.khz, self.ripple)
            behind = _behind(node)
            made = build(context, node, plan, self.target, self.amps, self.add_load)
            row = [key for key in made if key != 'capacitor' and (key == 'output' or 'output' not in key)]
            with nodes.quiet():         # the tree still has the old wires
                for other in behind:        # make room, so the wires keep going to the right
                    other.location.x += len(row) * (nodes.WIDTH + nodes.ROW)
        except ValueError as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        nodes.refresh(context.scene, True)
        if self.show:
            self._watch(context, made)
        nodes.show_all(context, model.parts_in(context.scene), wait=0.4)
        self.report({'INFO'}, f"{short(self.source)} V to {short(self.target)} V for {short(self.amps)} A, "
                              f"wasting {short(plan['waste'])} W")
        return {'FINISHED'}

    def _watch(self, context, made):
        look = context.scene.flow_net.scope
        if 'capacitor' in made:
            rows = ((made['pwm'], 'VOLTS'), (made['capacitor'], 'VOLTS'), (made['capacitor'], 'RIPPLE'))
            look.view = 'CLOSE'
        else:
            rows = ((made.get('load') or made['output'], 'VOLTS'), (made['resistor'], 'AMPS'))
        for row in look.traces:
            row.use = False         # still there, but this is what matters now
        for obj, what in rows:
            row = look.traces.add()
            row.part, row.show = obj, what
        if not bpy.app.background:
            bpy.app.timers.register(scope.show_beside, first_interval=0.02)
