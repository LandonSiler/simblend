# SPDX-License-Identifier: GPL-3.0-or-later
"""Flow Network: electricity, fluids and chemicals moving between meshes."""
import csv
import math
import time

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
                       FloatVectorProperty, IntProperty, PointerProperty, StringProperty)

from . import batteries, build, chemistry, display, examples, geometry, look, model, packs, styles

ROLES = (
    ('NONE', "Not a Part", "This mesh takes no part in the network"),
    ('GENERATOR', "Generator", "Supplies a voltage, up to a largest current"),
    ('BATTERY', "Battery", "Stores energy. Charges when the network voltage is above its own"),
    ('CABLE', "Cable", "Carries current. Resistance comes from its metal, length and thickness"),
    ('SWITCH', "Switch", "Connects or separates its two sides. Can be animated"),
    ('LOAD', "Electric Load", "Uses power, such as a lamp, heater or machine"),
    ('SUPPLY', "Fluid Supply", "Endless fluid at a set pressure, such as a water main"),
    ('TANK', "Tank", "Holds fluid. Its size comes from the mesh"),
    ('PIPE', "Pipe", "Carries fluid. Friction comes from its length, bore and wall"),
    ('PUMP', "Pump", "Pushes fluid in one direction"),
    ('VALVE', "Valve", "Throttles or shuts off the flow. Can be animated"),
    ('DRAIN', "Drain", "Lets fluid out into the open through a hole"),
)
FIELDS = {
    'GENERATOR': ("running", "volts", "max_amps", "inner_ohms"),
    'BATTERY': ("technology", "volts", "fill", "battery_wh", "discharge_amps", "charge_amps",
                "battery_ohms", "unrealistic"),
    'CABLE': ("metal", "diameter", "length", "ohms", "rating", "unrealistic"),
    'SWITCH': ("closed",),
    'LOAD': ("running", "volts", "watts"),
    'SUPPLY': ("psi", "max_gpm"),
    'TANK': ("capacity", "unrealistic", "fill", "gas_psi"),
    'PIPE': ("pipe_wall", "diameter", "length", "fittings", "rating",
             "unrealistic"),
    'PUMP': ("running", "axis", "psi", "max_gpm", "powered"),
    'VALVE': ("opened", "diameter"),
    'DRAIN': ("opening",),
}
LABELS = {
    ('BATTERY', "fill"): "Charge (%)", ('TANK', "fill"): "Fill (%)",
    ('GENERATOR', "volts"): "Volts", ('LOAD', "volts"): "Rated Volts",
    ('LOAD', "watts"): "Rated Watts", ('PUMP', "volts"): "Motor Volts",
    ('CABLE', "diameter"): "Wire Diameter (mm)", ('PIPE', "diameter"): "Bore (mm)",
    ('CABLE', "rating"): "Rating (A)", ('PIPE', "rating"): "Rating (psi)",
    ('PUMP', "psi"): "Top Pressure (psi)", ('PUMP', "max_gpm"): "Top Flow (gpm)",
}
MEASURED = {'TANK', 'BATTERY', 'PIPE', 'CABLE'}
RESULTS = ("electric_field", "electric_carriers", "fluid_field", "fluid_carriers")


class FlowLink(bpy.types.PropertyGroup):
    target: PointerProperty(name="Part", type=bpy.types.Object)


class FlowContent(bpy.types.PropertyGroup):
    name: StringProperty(name="Chemical", description="A formula such as NaCl, or any name")
    grams: FloatProperty(name="g/L", default=1.0, min=0.0, soft_max=100.0, precision=3,
                         description="Grams in each litre")


class FlowSource(bpy.types.PropertyGroup):
    chemical: StringProperty(name="Chemical", description="A formula such as NH3, or any name")
    amount: FloatProperty(name="Amount", default=1.0, precision=3,
                          description="Per hour. Below 0 takes it away")
    kind: EnumProperty(name="Per Hour", default='GRAMS', items=(
        ('GRAMS', "g/h", "Grams each hour"),
        ('PERCENT', "%/h", "Percent of what is there, each hour")))


class FlowReaction(bpy.types.PropertyGroup):
    use: BoolProperty(name="Use", default=True)
    equation: StringProperty(name="Equation", default="A + B -> C",
                             description="For example: HCl + NaOH -> NaCl + H2O")
    rate: FloatProperty(name="Rate", default=1.0, min=0.0, soft_max=100.0, precision=4,
                        description="Speed constant, for amounts in mol/L and time in seconds")
    instant: BoolProperty(name="Instant", default=False,
                          description="React as soon as the chemicals meet")


class FlowChemical(bpy.types.PropertyGroup):
    name: StringProperty(name="Chemical")
    color: FloatVectorProperty(name="Color", subtype='COLOR', size=3, min=0, max=1,
                               default=(0.8, 0.3, 0.6))


CONNECT = (('TOUCH', "Touching", "Meshes that touch or overlap connect"),
           ('LINKS', "Chosen Links", "Only the connections you add yourself"),
           ('BOTH', "Both", "Touching meshes and the links you add"))


class FlowPart(bpy.types.PropertyGroup):
    role: EnumProperty(name="Type", items=ROLES, default='NONE')
    connect: EnumProperty(name="Connect By", default='SCENE', items=(
        ('SCENE', "Network Setting", "Use the setting of the whole network"),) + CONNECT)
    links: CollectionProperty(type=FlowLink)
    contents: CollectionProperty(type=FlowContent)
    running: BoolProperty(name="Running", default=True)
    volts: FloatProperty(name="Volts", default=120.0, min=0.1, soft_max=1000.0)
    max_amps: FloatProperty(name="Max Amps", default=100.0, min=0.001)
    inner_ohms: FloatProperty(name="Inner Resistance (ohm)", default=0.05, min=0.0001,
                              precision=4)
    watts: FloatProperty(name="Watts", default=100.0, min=0.01)
    watts_set: BoolProperty(name="Set Motor Watts", default=False,
                            description="Otherwise worked out from pressure and flow, "
                                        "at 65% efficiency")
    technology: EnumProperty(name="Technology", items=batteries.ITEMS, default='LFP')
    battery_wh: FloatProperty(name="Capacity (Wh)", default=0.0, min=0.0,
                              description="0 works it out from the mesh size and technology")
    discharge_amps: FloatProperty(name="Max Amps Out", default=0.0, min=0.0,
                                  description="0 works it out from capacity and technology")
    charge_amps: FloatProperty(name="Max Amps In", default=0.0, min=0.0,
                               description="0 works it out from capacity and technology")
    battery_ohms: FloatProperty(name="Inner Resistance (ohm)", default=0.0, min=0.0, precision=4,
                                description="0 works it out from capacity and technology")
    own_density: FloatProperty(name="Energy (Wh/L)", default=200.0, min=0.001)
    own_charge: FloatProperty(name="Charge Rate (C)", default=0.5, min=0.001,
                              description="1 C fills it in an hour")
    own_discharge: FloatProperty(name="Discharge Rate (C)", default=1.0, min=0.001,
                                 description="1 C empties it in an hour")
    own_efficiency: FloatProperty(name="Efficiency", default=90.0, min=1.0, max=100.0,
                                  subtype='PERCENTAGE',
                                  description="Share of the charge that you get back")
    unrealistic: BoolProperty(name="Unrealistic Amounts", default=False,
                              description="Allow more than the size of the mesh can hold or carry")
    measured: StringProperty()
    fill: FloatProperty(name="Fill", default=50.0, min=0.0, max=100.0, subtype='PERCENTAGE',
                        description="Level at the start")
    metal: EnumProperty(name="Metal", default='COPPER', items=(
        ('COPPER', "Copper", ""), ('ALUMINIUM', "Aluminium", ""), ('GOLD', "Gold", ""),
        ('SILVER', "Silver", ""), ('IRON', "Iron", ""), ('STEEL', "Steel", ""),
        ('CUSTOM', "Custom", "Set the resistivity yourself")))
    resistivity: FloatProperty(name="Resistivity (1e-8 ohm m)", default=1.68, min=0.0001)
    ohms: FloatProperty(name="Set Ohms", default=0.0, min=0.0, precision=4,
                        description="Total resistance. 0 works it out")
    diameter: FloatProperty(name="Diameter (mm)", default=0.0, min=0.0,
                            description="Inside size. 0 measures the mesh")
    length: FloatProperty(name="Length (m)", default=0.0, min=0.0,
                          description="0 measures the mesh")
    rating: FloatProperty(name="Rating", default=0.0, min=0.0,
                          description="Warn above this. 0 judges a cable by its "
                                      "thickness, and sets no limit for a pipe")
    closed: BoolProperty(name="Closed", default=True, description="Closed lets current through")
    psi: FloatProperty(name="Pressure (psi)", default=50.0, min=0.01)
    max_gpm: FloatProperty(name="Max Flow (gpm)", default=100.0, min=0.001)
    capacity: FloatProperty(name="Capacity (gal)", default=0.0, min=0.0,
                            description="US gallons. 0 measures the mesh, which is also the most "
                                        "it holds unless Unrealistic Amounts is on")
    gas_psi: FloatProperty(name="Gas Pressure (psi)", default=0.0, min=0.0,
                           description="Steady pressure above the fluid. 0 is open to the air")
    pipe_wall: EnumProperty(name="Wall", default='PLASTIC', items=(
        ('PLASTIC', "Plastic", ""), ('COPPER', "Copper", ""), ('STEEL', "Steel", ""),
        ('IRON', "Cast Iron", ""), ('CONCRETE', "Concrete", "")))
    fittings: FloatProperty(name="Bends and Fittings (K)", default=1.0, min=0.0,
                            description="Extra loss. An elbow adds about 0.5 to 1")
    axis: EnumProperty(name="Pushes Toward", default='+X',
                       items=[(k, k, "Local direction of the flow") for k in model.AXES])
    powered: BoolProperty(name="Needs Electricity", default=False,
                          description="Runs only when a cable or battery feeds it")
    behavior: StringProperty(name="Extension", description="What a pack adds to this tank")
    sources: CollectionProperty(type=FlowSource)
    opened: FloatProperty(name="Open", default=100.0, min=0.0, max=100.0, subtype='PERCENTAGE')
    opening: FloatProperty(name="Hole Diameter (mm)", default=25.0, min=0.1)


def _shown(self, _context):
    for name in RESULTS:
        obj = getattr(self, name)
        if obj and obj.get('flow_unit_type') == 'ELECTRIC':
            build.set_shown(obj, self.show_field if name.endswith("field")
                            else self.show_particles)
    show_look(self)


def show_look(net):
    look.apply(net.fluid_carriers, net.look, net.show_field, net.show_particles)


def _look(self, _context):
    show_look(self.id_data.flow_net)


def _shells(self, context):
    if any(getattr(self, name) for name in RESULTS):
        for obj in model.parts_in(context.scene):
            build.show_shell(obj, self.see_through)


def _amount(name, key, high, text="", low=0.0, **more):
    return FloatProperty(name=name, description=text, default=look.DEFAULTS[key], min=low,
                         max=high, update=_look, **more)


class FlowLook(bpy.types.PropertyGroup):
    """How the fluid is drawn. Every setting works at once, without calculating again."""
    style: StringProperty(name="Style", default="Particles")
    contents: EnumProperty(name="Inside Parts", default='DOTS', update=_look, items=(
        ('NONE', "Nothing", ""), ('DOTS', "Dots", "Loose drops that drift"),
        ('LIQUID', "Liquid", "A body of fluid with a moving surface"),
        ('BLOCKS', "Blocks", "Stacked cubes")))
    movers: EnumProperty(name="Moving Pieces", default='STREAKS', update=_look, items=(
        ('NONE', "Nothing", ""), ('STREAKS', "Streaks", "Longer where the flow is faster"),
        ('ARROWS', "Arrows", "Point the way the fluid goes"), ('BLOCKS', "Blocks", ""),
        ('BUBBLES', "Bubbles", "")))
    speed: _amount("Animation Speed", 'speed', 10.0, "For looks only. Does not change any number")
    amount: _amount("Pieces", 'amount', float(look.MOST), "How many moving pieces to show")
    size: _amount("Piece Size", 'size', 10.0, low=0.05)
    length: _amount("Streak Length", 'length', 40.0)
    dot_size: _amount("Dot Size", 'dot_size', 10.0, low=0.05)
    drift: _amount("Drift", 'drift', 2.0, "How far the dots wander")
    waves: _amount("Waves", 'waves', 2.0, "Higher in tanks with more flow through them")
    bubbles: _amount("Rising Bubbles", 'bubbles', 1.0)
    foam: _amount("Bright Surface", 'foam', 1.0)
    pulse: _amount("Pulses", 'pulse', 3.0, "Bright bands that travel along the pipes")
    pulse_spacing: _amount("Pulse Spacing", 'pulse_spacing', 50.0, "In pipe widths", low=0.5)
    swell: _amount("Pulse Swell", 'swell', 0.5, "How much the fluid bulges at each pulse. "
                                                "Large values can reach through the pipe wall")
    tint: _amount("Own Color", 'tint', 1.0, "0 shows the calculated colors, 1 only your color")
    tint_color: FloatVectorProperty(name="Color", subtype='COLOR', size=3, min=0, max=1,
                                    default=look.DEFAULTS['tint_color'], update=_look)
    opacity: _amount("Opacity", 'opacity', 1.0)
    gloss: _amount("Gloss", 'gloss', 1.0)
    glow: _amount("Glow", 'glow', 10.0)
    piece_opacity: _amount("Piece Opacity", 'piece_opacity', 1.0)
    piece_glow: _amount("Piece Glow", 'piece_glow', 10.0)
    softness: _amount("Soft Edges", 'softness', 1.0)


class FlowNet(bpy.types.PropertyGroup):
    look: PointerProperty(type=FlowLook)
    connect: EnumProperty(name="Connect By", items=CONNECT, default='BOTH')
    touch_distance: FloatProperty(name="Touch Distance", default=0.01, min=0.0001, precision=4,
                                  subtype='DISTANCE',
                                  description="Meshes closer than this count as touching")
    contact_ohms: FloatProperty(name="Contact Resistance (ohm)", default=0.001, min=1e-6,
                                precision=4, description="Lost at each electric connection")
    frame_start: IntProperty(name="Start Frame", default=1)
    frames: IntProperty(name="Length", default=200, min=2, max=5000)
    time_scale: FloatProperty(name="Seconds per Second", default=1.0, min=0.001,
                              soft_max=604800.0,
                              description="Simulated seconds in each second of playback. "
                                          "60 shows a minute every second, 86400 shows a day")
    substeps: IntProperty(name="Steps per Frame", default=2, min=1, max=50,
                          description="More steps follow fast changes more closely")
    chem_steps: IntProperty(name="Chemistry Steps", default=10, min=1, max=1000,
                            description="Most chemistry steps inside each step. "
                                        "Fast flow over long times needs more")
    color_chemical: StringProperty(name="Chemical", default="NaCl")
    liquid: EnumProperty(name="Fluid", default='WATER', items=(
        ('WATER', "Water", "At 20 C"), ('SEAWATER', "Sea Water", ""),
        ('GLYCOL', "Glycol Mix", "Half glycol, half water"), ('OIL', "Light Oil", ""),
        ('HONEY', "Honey", ""), ('CUSTOM', "Custom", "")))
    density: FloatProperty(name="Density (kg/m3)", default=1000.0, min=1.0)
    viscosity: FloatProperty(name="Viscosity (Pa s)", default=0.001, min=1e-6, precision=5)
    reactions: CollectionProperty(type=FlowReaction)
    chemicals: CollectionProperty(type=FlowChemical)
    electric_color: EnumProperty(name="Electricity", default='POTENTIAL', items=(
        ('POTENTIAL', "Volts", ""), ('FLOW', "Amps", ""), ('LOSS', "Watts Lost", "")))
    fluid_color: EnumProperty(name="Fluid", default='POTENTIAL', items=(
        ('POTENTIAL', "Pressure", ""), ('FLOW', "Flow", ""), ('LOSS', "Watts Lost", ""),
        ('MIXTURE', "Mixture", "Blend the colors of the chemicals"),
        ('CHEMICAL', "One Chemical", "Show how much there is of one chemical")))
    particles: IntProperty(name="Particles", default=700, min=0, max=20000)
    particle_speed: FloatProperty(name="Electricity Speed", default=1.0, min=0.05, max=10.0,
                                  description="For looks only. Does not change any number")
    show_field: BoolProperty(name="Show Contents", default=True, update=_shown)
    show_particles: BoolProperty(name="Show Particles", default=True, update=_shown)
    see_through: BoolProperty(name="See-Through Parts", default=True, update=_shells,
                              description="Their own materials come back when this is off")
    show_labels: BoolProperty(name="Show Numbers", default=True,
                              description="Write the live values next to each part")
    electric_field: PointerProperty(type=bpy.types.Object)
    electric_carriers: PointerProperty(type=bpy.types.Object)
    fluid_field: PointerProperty(type=bpy.types.Object)
    fluid_carriers: PointerProperty(type=bpy.types.Object)
    summary: StringProperty()
    warnings: StringProperty()


def add_starters(net):
    """Add the starter reactions that are not in the list yet."""
    have = {r.equation for r in net.reactions}
    for equation, rate, instant in chemistry.STARTERS:
        if equation not in have:
            item = net.reactions.add()
            item.equation, item.rate, item.instant = equation, rate, instant


def add_colors(net, names):
    for k, name in enumerate(names):
        if name not in net.chemicals:
            item = net.chemicals.add()
            item.name = name
            shade = (0.15 + 0.8 * ((k * 0.62 + d * 0.37) % 1.0) for d in range(3))
            item.color = packs.color(name) or chemistry.COLORS.get(name, tuple(shade))


def clear(context):
    net = context.scene.flow_net
    for name in RESULTS:
        build.remove_result(getattr(net, name))
        setattr(net, name, None)
    for obj in context.scene.objects:
        if 'flow_shell' in obj:
            build.show_shell(obj, False)
    net.summary = net.warnings = ""


def measure(obj, shape, unit):
    """Note on the part what its mesh can hold."""
    part = obj.flow_part
    if part.role == 'BATTERY':
        part.measured = batteries.Limits(part, shape.bulk() * unit ** 3 * 1000).text()
    elif part.role in {'PIPE', 'CABLE'}:
        path, dia = geometry.tube(shape)
        hold, flow, conduct = (x * unit for x in geometry.bore(shape, path, dia))
        length = float(geometry.path_lengths(path)[-1]) * unit
        part.measured = f"Mesh is {length:.3g} m long, "
        if part.role == 'PIPE':
            size = math.pi * hold ** 2 / 4 * length
            part.measured += (f"flows like a {flow * 1000:.3g} mm bore, "
                              f"holds {batteries.short(size / model.GALLON)} gal")
        else:
            rho = part.resistivity * 1e-8 if part.metal == 'CUSTOM' else \
                model.RESISTIVITY[part.metal]
            wide = min(part.diameter / 1000, hold) if part.diameter and not part.unrealistic \
                else part.diameter / 1000 or conduct
            part.measured += (f"{wide * 1000:.3g} mm wire, safe to about "
                              f"{batteries.short(model.safe_amps(math.pi * wide ** 2 / 4, rho))} A")
    else:
        size = shape.room()[0] * unit ** 3
        part.measured = f"Mesh holds {batteries.short(size / model.GALLON)} gal ({batteries.short(size * 1000)} L)"


def run(context):
    """Simulate the scene's network and replace the previous result."""
    net, wm = context.scene.flow_net, context.window_manager
    began = time.perf_counter()
    sim = model.Simulation(context)
    wm.progress_begin(0, 100)
    try:
        sim.run(lambda f: wm.progress_update(int(f * 95)))
    finally:
        wm.progress_end()
    clear(context)
    add_colors(net, sim.mix.names)
    for domain, key in (('ELECTRIC', "electric"), ('FLUID', "fluid")):
        field, carriers = display.bake(sim, domain, context.scene)
        setattr(net, f"{key}_field", field)
        setattr(net, f"{key}_carriers", carriers)
    show_look(net)
    for obj in model.parts_in(context.scene):
        build.show_shell(obj, net.see_through)
    for part in (p for d in sim.parts.values() for p in d.values()):
        if part.role in MEASURED:
            measure(part.obj, part.shape, sim.unit)
    joints = len({(a.obj.name, i, b.obj.name, j) for js in sim.joints.values()
                  for a, i, b, j in js})
    net.summary = (f"{len(model.parts_in(context.scene))} parts, {joints} connections, "
                   f"{sim.step_seconds * net.frames:,.0f} s simulated "
                   f"in {time.perf_counter() - began:.1f} s")
    net.warnings = "\n".join(dict.fromkeys(sim.notes))
    return sim


def finish(op, context):
    try:
        run(context)
    except ValueError as err:
        op.report({'ERROR'}, str(err))
        return {'CANCELLED'}
    screen = context.screen
    for area in (screen.areas if screen else ()):
        # Solid shading hides the colours.
        if area.type == 'VIEW_3D' and area.spaces.active.shading.type == 'SOLID':
            area.spaces.active.shading.type = 'MATERIAL'
    net = context.scene.flow_net
    if net.warnings:
        op.report({'WARNING'}, net.warnings.replace("\n", ". "))
    else:
        op.report({'INFO'}, f"{net.summary}. Press Space to play")
    return {'FINISHED'}


class ObjectMode:
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'


class FLOW_OT_run(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.run"
    bl_label = "Calculate"
    bl_description = "Work out the whole network over time, ready to play back"

    def execute(self, context):
        return finish(self, context)


class FLOW_OT_clear(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.clear"
    bl_label = "Clear Result"
    bl_description = "Remove the result and give the parts their own materials back"

    def execute(self, context):
        clear(context)
        return {'FINISHED'}


class FLOW_OT_set_role(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.set_role"
    bl_label = "Set Type of Selected"
    bl_description = "Give every selected mesh the same type and settings as the active one"

    def execute(self, context):
        source = context.object
        if source is None or source.type != 'MESH':
            self.report({'ERROR'}, "Make a mesh the active object first")
            return {'CANCELLED'}
        for obj in context.selected_objects:
            if obj != source and obj.type == 'MESH':
                obj.flow_part.role = source.flow_part.role
                obj.flow_part.behavior = source.flow_part.behavior
                for key in FIELDS.get(source.flow_part.role, ()):
                    setattr(obj.flow_part, key, getattr(source.flow_part, key))
                pack = packs.pack_of(source)
                if pack and hasattr(pack, 'copy'):
                    pack.copy(source, obj)
        return {'FINISHED'}


class FLOW_OT_link(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.link"
    bl_label = "Link Selected to Active"
    bl_description = "Connect the selected parts to the active one, even across a gap"

    def execute(self, context):
        active = context.object
        others = [o for o in context.selected_objects if o != active and o.type == 'MESH']
        if active is None or active.type != 'MESH' or not others:
            self.report({'ERROR'}, "Select the parts, then Shift-click the one to link them to")
            return {'CANCELLED'}
        have = {item.target for item in active.flow_part.links}
        for obj in others:
            if obj not in have:
                active.flow_part.links.add().target = obj
        return {'FINISHED'}


LISTS = {'LINK': ("part", "links"), 'CONTENT': ("part", "contents"),
         'SOURCE': ("part", "sources"),
         'REACTION': ("net", "reactions")}


class FLOW_OT_list(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.edit_list"
    bl_label = "Edit List"
    bl_description = "Add or remove a row"
    kind: EnumProperty(items=[(k, k.title(), "") for k in LISTS])
    index: IntProperty(default=-1, description="Row to remove, or -1 to add one")

    def execute(self, context):
        owner, name = LISTS[self.kind]
        if owner == "part" and context.object is None:
            return {'CANCELLED'}
        rows = getattr(context.scene.flow_net if owner == "net" else context.object.flow_part, name)
        if self.index < 0:
            rows.add()
        elif self.index < len(rows):
            rows.remove(self.index)
        return {'FINISHED'}


class FLOW_OT_starters(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.starters"
    bl_label = "Add Starter Reactions"
    bl_description = "Add a few common reactions to begin with"

    def execute(self, context):
        add_starters(context.scene.flow_net)
        return {'FINISHED'}


class FLOW_MT_behavior(bpy.types.Menu):
    bl_idname = "FLOW_MT_behavior"
    bl_label = "Tank Extension"

    def draw(self, _context):
        col = self.layout.column()
        col.operator("flow_sim.set_behavior", text="Plain Tank").behavior = ""
        for key, (_pack, label, _text) in packs.behaviors().items():
            col.operator("flow_sim.set_behavior", text=label).behavior = key


class FLOW_OT_set_behavior(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.set_behavior"
    bl_label = "Set Tank Extension"
    bl_description = "Let an extension pack act on the fluid in this tank"
    behavior: StringProperty()

    @classmethod
    def description(cls, _context, props):
        found = packs.behaviors().get(props.behavior)
        return found[2] if found else "Only holds fluid"

    def execute(self, context):
        if context.object is None or context.object.flow_part.role != 'TANK':
            self.report({'ERROR'}, "Select a tank first")
            return {'CANCELLED'}
        assign_behavior(context.object, self.behavior)
        return {'FINISHED'}


def assign_behavior(obj, key):
    obj.flow_part.behavior = key
    pack = packs.pack_of(obj)
    if pack:
        pack.assigned(obj, key.partition('.')[2])


class ConfigFile(ObjectMode):
    filepath: StringProperty(subtype='FILE_PATH')
    filter_glob: StringProperty(default="*.json", options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return super().poll(context) and context.object is not None \
            and context.object.flow_part.role == 'TANK'

    def invoke(self, context, _event):
        self.filepath = self.filepath or f"{context.object.name}.json"
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}


class FLOW_OT_load_config(ConfigFile, bpy.types.Operator):
    bl_idname = "flow_sim.load_config"
    bl_label = "Load"
    bl_description = "Add the sources and reactions of a configuration file to this tank"

    def execute(self, context):
        try:
            sources, reactions = packs.load_configuration(bpy.path.abspath(self.filepath))
            for row in reactions:
                chemistry.parse(row['equation'])
        except ValueError as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        net = context.scene.flow_net
        have = {r.equation for r in net.reactions}
        for rows, target in ((sources, context.object.flow_part.sources),
                             ([r for r in reactions if r['equation'] not in have],
                              net.reactions)):
            for row in rows:
                item = target.add()
                for key, val in row.items():
                    setattr(item, key, val)
        self.report({'INFO'}, f"Added {len(sources)} sources")
        return {'FINISHED'}


class FLOW_OT_save_config(ConfigFile, bpy.types.Operator):
    bl_idname = "flow_sim.save_config"
    bl_label = "Save"
    bl_description = "Save this tank's sources and the scene's reactions, to use elsewhere"

    def execute(self, context):
        path = bpy.path.ensure_ext(bpy.path.abspath(self.filepath), ".json")
        try:
            packs.save_configuration(path, context.object.name, context.object.flow_part.sources,
                                     context.scene.flow_net.reactions)
        except OSError as err:
            self.report({'ERROR'}, f"Could not save: {err}")
            return {'CANCELLED'}
        self.report({'INFO'}, f"Saved {path}")
        return {'FINISHED'}


class FLOW_OT_example(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.example"
    bl_label = "Add Example"
    bl_description = "Build a ready-made network at the 3D cursor and calculate it"
    kind: StringProperty()

    def execute(self, context):
        found = examples.BUILD.get(self.kind)
        extra = packs.examples().get(self.kind)
        if not found and not extra:
            self.report({'ERROR'}, f"There is no example called {self.kind}")
            return {'CANCELLED'}
        if self.kind == 'CHEMICALS':
            add_starters(context.scene.flow_net)
        made = found(context) if found else extra[1](context, examples)
        for obj in context.selected_objects:
            obj.select_set(False)
        context.view_layer.objects.active = made[0]
        made[0].select_set(True)
        context.view_layer.update()
        return finish(self, context)


def use_style(net, name):
    """Give the fluid one of the ready-made, pack or saved styles."""
    found = styles.every().get(name)
    if found is None:
        raise ValueError(f"There is no style called {name}")
    look.assign(net.look, found)
    net.look.style = name


class FLOW_OT_style(bpy.types.Operator):
    bl_idname = "flow_sim.style"
    bl_label = "Use Style"
    bl_description = "Change how the fluid looks. Nothing is calculated again"
    bl_options = {'REGISTER', 'UNDO'}
    name: StringProperty()

    def execute(self, context):
        try:
            use_style(context.scene.flow_net, self.name)
        except ValueError as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        return {'FINISHED'}


class FLOW_OT_save_style(bpy.types.Operator):
    bl_idname = "flow_sim.save_style"
    bl_label = "Save Style"
    bl_description = "Keep the current look under a name, for all your files"
    name: StringProperty(name="Name", default="My Style")

    def invoke(self, context, _event):
        now = context.scene.flow_net.look.style
        self.name = now if now in styles.saved() else f"My {now}"
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        name = self.name.strip()
        try:
            styles.save(name, look.values(context.scene.flow_net.look))
        except (ValueError, OSError) as err:
            self.report({'ERROR'}, f"Could not save: {err}")
            return {'CANCELLED'}
        context.scene.flow_net.look.style = name
        self.report({'INFO'}, f"Saved {name}")
        return {'FINISHED'}


class FLOW_OT_remove_style(bpy.types.Operator):
    bl_idname = "flow_sim.remove_style"
    bl_label = "Delete Saved Style"
    bl_description = "Delete this style from your saved styles. The current look stays"

    @classmethod
    def poll(cls, context):
        return context.scene.flow_net.look.style in styles.saved()

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        try:
            styles.remove(context.scene.flow_net.look.style)
        except OSError as err:
            self.report({'ERROR'}, f"Could not save: {err}")
            return {'CANCELLED'}
        return {'FINISHED'}


class FLOW_MT_style(bpy.types.Menu):
    bl_idname = "FLOW_MT_style"
    bl_label = "Style"

    def draw(self, _context):
        col = self.layout.column()
        for group in (look.STYLES, styles.from_packs(), styles.saved()):
            for name in group:
                col.operator("flow_sim.style", text=name).name = name
            if group:
                col.separator()


class FLOW_OT_measure(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.measure"
    bl_label = "Measure Size"
    bl_description = "Work out what the selected parts can hold or carry"

    def execute(self, context):
        unit = context.scene.unit_settings.scale_length or 1.0
        depsgraph = context.evaluated_depsgraph_get()
        found = [o for o in {context.object, *context.selected_objects}
                 if o and o.type == 'MESH' and o.flow_part.role in MEASURED]
        if not found:
            self.report({'ERROR'}, "Select a tank, battery, pipe or cable")
            return {'CANCELLED'}
        try:
            for obj in found:
                measure(obj, geometry.Shape(obj, depsgraph), unit)
        except ValueError as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        self.report({'INFO'}, "; ".join(f"{o.name}: {o.flow_part.measured}" for o in found))
        return {'FINISHED'}


class FLOW_OT_export(bpy.types.Operator):
    bl_idname = "flow_sim.export"
    bl_label = "Save Numbers as CSV"
    bl_description = "Save every part's values at every frame, one file per network"
    filepath: StringProperty(subtype='FILE_PATH')
    filter_glob: StringProperty(default="*.csv", options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        net = context.scene.flow_net
        return bool(net.electric_field or net.fluid_field)

    def invoke(self, context, _event):
        self.filepath = self.filepath or "flow_network.csv"
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        net = context.scene.flow_net
        base = bpy.path.abspath(self.filepath)
        base = base[:-4] if base.lower().endswith(".csv") else base
        saved = []
        for key in ("electric", "fluid"):
            obj = getattr(net, f"{key}_field")
            if obj:
                path = f"{base}_{key}.csv"
                try:
                    with open(path, "w", newline="", encoding="utf-8") as file:
                        csv.writer(file).writerows(display.export_rows(obj))
                except OSError as err:
                    self.report({'ERROR'}, f"Could not save: {err}")
                    return {'CANCELLED'}
                saved.append(path)
        self.report({'INFO'}, "Saved " + " and ".join(saved))
        return {'FINISHED'}


def readout(context, obj):
    """Lines of values for one part, from every network it belongs to."""
    net = context.scene.flow_net
    out = []
    for field in (net.electric_field, net.fluid_field):
        if field:
            out += display.lines_for(field, obj.name, context.scene.frame_current)
    return out


class FlowPanel:
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Flow"


class FLOW_PT_network(FlowPanel, bpy.types.Panel):
    bl_label = "Flow Network"

    def draw(self, context):
        layout, net = self.layout, context.scene.flow_net
        layout.use_property_split = True
        layout.prop(net, "connect")
        col = layout.column(align=True)
        col.prop(net, "frame_start")
        col.prop(net, "frames")
        col.prop(net, "time_scale")
        col.prop(net, "substeps")
        layout.prop(net, "chem_steps")
        layout.prop(net, "liquid")
        if net.liquid == 'CUSTOM':
            layout.prop(net, "density")
            layout.prop(net, "viscosity")
        row = layout.row()
        row.scale_y = 1.4
        row.operator("flow_sim.run", icon='PLAY')
        if net.summary:
            layout.label(text=net.summary)
            for line in filter(None, net.warnings.split("\n")):
                layout.label(text=line, icon='ERROR')
            row = layout.row(align=True)
            row.operator("flow_sim.export", icon='EXPORT')
            row.operator("flow_sim.clear", text="", icon='TRASH')


class FLOW_PT_part(FlowPanel, bpy.types.Panel):
    bl_label = "Selected Part"

    def draw(self, context):
        layout, obj = self.layout, context.object
        layout.use_property_split = True
        if obj is None or obj.type != 'MESH':
            layout.label(text="Select a mesh to make it a part", icon='INFO')
            return
        part = obj.flow_part
        layout.label(text=obj.name, icon='MESH_DATA')
        layout.prop(part, "role")
        if len(context.selected_objects) > 1:
            layout.operator("flow_sim.set_role", text="Copy to Other Selected")
        if part.role == 'NONE':
            return
        col = layout.column(align=True)
        for key in FIELDS[part.role]:
            col.prop(part, key, text=LABELS.get((part.role, key)))
        if part.role == 'CABLE' and part.metal == 'CUSTOM':
            col.prop(part, "resistivity")
        if part.role == 'BATTERY' and part.technology == 'CUSTOM':
            for key in ("own_density", "own_charge", "own_discharge", "own_efficiency"):
                col.prop(part, key)
        if part.role in MEASURED:
            row = layout.row()
            row.label(text=part.measured or "Size not measured yet")
            row.operator("flow_sim.measure", text="", icon='FILE_REFRESH')
        if part.role == 'PUMP' and part.powered:
            col.prop(part, "volts", text="Motor Volts")
            col.prop(part, "watts_set")
            if part.watts_set:
                col.prop(part, "watts", text="Motor Watts")
        if part.role == 'TANK' and (packs.behaviors() or part.behavior):
            found = packs.behaviors().get(part.behavior)
            layout.menu("FLOW_MT_behavior",
                        text=found[1] if found else part.behavior or "Plain Tank")
        if part.role in {'TANK', 'SUPPLY'}:
            for pack in packs.packs().values():
                pack.draw(layout, context, obj)
            box = layout.box()
            row = box.row()
            row.label(text="Added chemicals")
            op = row.operator("flow_sim.edit_list", text="", icon='ADD')
            op.kind, op.index = 'CONTENT', -1
            for k, item in enumerate(part.contents):
                row = box.row(align=True)
                row.use_property_split = False
                row.prop(item, "name", text="")
                row.prop(item, "grams")
                op = row.operator("flow_sim.edit_list", text="", icon='X')
                op.kind, op.index = 'CONTENT', k
        if part.role == 'TANK':
            box = layout.box()
            row = box.row()
            row.label(text="Sources and uses, per hour")
            op = row.operator("flow_sim.edit_list", text="", icon='ADD')
            op.kind, op.index = 'SOURCE', -1
            for k, item in enumerate(part.sources):
                row = box.row(align=True)
                row.use_property_split = False
                row.prop(item, "chemical", text="")
                row.prop(item, "amount", text="")
                row.prop(item, "kind", text="")
                op = row.operator("flow_sim.edit_list", text="", icon='X')
                op.kind, op.index = 'SOURCE', k
            row = box.row(align=True)
            row.operator("flow_sim.load_config", icon='IMPORT')
            row.operator("flow_sim.save_config", icon='EXPORT')
        lines = readout(context, obj)
        if lines:
            box = layout.box()
            box.label(text=f"At frame {context.scene.frame_current}")
            for line in lines:
                box.label(text=line)


class FLOW_PT_links(FlowPanel, bpy.types.Panel):
    bl_label = "Connections"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout, net, obj = self.layout, context.scene.flow_net, context.object
        layout.use_property_split = True
        if obj and obj.type == 'MESH' and obj.flow_part.role != 'NONE':
            layout.prop(obj.flow_part, "connect", text="This Part")
            mode = model.connect_mode(obj, net)
            if mode == 'TOUCH' and obj.flow_part.links:
                layout.label(text="Links are ignored in this mode", icon='INFO')
            for k, item in enumerate(obj.flow_part.links):
                row = layout.row(align=True)
                row.use_property_split = False
                row.prop(item, "target", text="")
                op = row.operator("flow_sim.edit_list", text="", icon='X')
                op.kind, op.index = 'LINK', k
            op = layout.operator("flow_sim.edit_list", text="Add Link", icon='ADD')
            op.kind, op.index = 'LINK', -1
        layout.operator("flow_sim.link", icon='LINKED')
        layout.prop(net, "touch_distance")
        layout.prop(net, "contact_ohms")


class FLOW_PT_chemistry(FlowPanel, bpy.types.Panel):
    bl_label = "Chemistry"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout, net = self.layout, context.scene.flow_net
        for k, item in enumerate(net.reactions):
            box = layout.box()
            row = box.row(align=True)
            row.prop(item, "use", text="")
            row.prop(item, "equation", text="")
            op = row.operator("flow_sim.edit_list", text="", icon='X')
            op.kind, op.index = 'REACTION', k
            row = box.row()
            row.prop(item, "instant")
            if not item.instant:
                row.prop(item, "rate")
        op = layout.operator("flow_sim.edit_list", text="Add Reaction", icon='ADD')
        op.kind, op.index = 'REACTION', -1
        layout.operator("flow_sim.starters")
        if len(net.chemicals) > 40:
            layout.label(text="Colors come from the extension")
        elif net.chemicals:
            layout.label(text="Colors")
            for item in net.chemicals:
                layout.prop(item, "color", text=item.name)


class FLOW_PT_look(FlowPanel, bpy.types.Panel):
    bl_label = "Fluid Style"

    def draw(self, context):
        layout, now = self.layout, context.scene.flow_net.look
        row = layout.row(align=True)
        row.menu("FLOW_MT_style", text=now.style)
        row.operator("flow_sim.save_style", text="", icon='ADD')
        row.operator("flow_sim.remove_style", text="", icon='TRASH')
        layout.use_property_split = True
        for keys in _look_settings(now):
            col = layout.column(align=True)
            for key in keys:
                col.prop(now, key)


def _look_settings(now):
    """The settings that do something in the current look, in groups."""
    liquid, dots = now.contents == 'LIQUID', now.contents == 'DOTS'
    yield ("contents", "movers", "speed")
    if now.movers != 'NONE':
        yield ("amount", "size") + (("length",) if now.movers == 'STREAKS' else ())
    if dots:
        yield ("dot_size", "drift")
    if liquid:
        yield ("waves", "foam", "bubbles")
        yield ("pulse", "pulse_spacing", "swell")
    yield ("tint", "tint_color") if now.tint else ("tint",)
    if liquid:
        yield ("opacity", "glow")
    if now.movers != 'NONE' or now.contents in {'DOTS', 'BLOCKS'} or (liquid and now.bubbles):
        yield ("piece_opacity", "piece_glow", "softness")
    yield ("gloss",)


class FLOW_PT_display(FlowPanel, bpy.types.Panel):
    bl_label = "Display"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout, net = self.layout, context.scene.flow_net
        layout.use_property_split = True
        for key in ("show_labels", "show_particles", "show_field", "see_through"):
            layout.prop(net, key)
        layout.label(text="Used the next time you calculate:")
        layout.prop(net, "electric_color")
        layout.prop(net, "fluid_color")
        if net.fluid_color == 'CHEMICAL':
            layout.prop_search(net, "color_chemical", net, "chemicals")
        layout.prop(net, "particles")
        layout.prop(net, "particle_speed")


class FLOW_PT_examples(FlowPanel, bpy.types.Panel):
    bl_label = "Examples"

    def draw(self, _context):
        col = self.layout.column(align=True)
        for kind in examples.BUILD:
            col.operator("flow_sim.example", text=kind.title()).kind = kind
        for kind, (label, _build) in packs.examples().items():
            col.operator("flow_sim.example", text=label).kind = kind


def draw_labels():
    """Write each part's values next to it in the 3D view."""
    import blf
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    context = bpy.context
    net = context.scene.flow_net
    if not net.show_labels or not (net.electric_field or net.fluid_field):
        return
    if not context.space_data.overlay.show_overlays:
        return
    size = 12 * context.preferences.system.ui_scale
    blf.size(0, size)
    blf.enable(0, blf.SHADOW)
    blf.shadow(0, 5, 0, 0, 0, 0.9)
    for obj in model.parts_in(context.scene):
        if not obj.visible_get():
            continue
        corners = [obj.matrix_world @ v for v in map(lambda c: type(obj.location)(c),
                                                     obj.bound_box)]
        middle = sum(corners, type(obj.location)()) / 8
        middle.z = max(c.z for c in corners)
        spot = location_3d_to_region_2d(context.region, context.region_data, middle)
        lines = readout(context, obj)
        if spot is None or not lines:
            continue
        for k, line in enumerate(reversed([obj.name] + lines[:4])):
            blf.color(0, *((1, 1, 1, 1) if k == min(len(lines), 4) else (0.8, 0.9, 1, 1)))
            blf.position(0, spot.x + 6, spot.y + 6 + k * size * 1.25, 0)
            blf.draw(0, line)
    blf.disable(0, blf.SHADOW)


CLASSES = (FlowLink, FlowContent, FlowSource, FlowReaction, FlowChemical, FlowPart, FlowLook, FlowNet,
           FLOW_OT_run,
           FLOW_OT_clear, FLOW_OT_set_role, FLOW_OT_link, FLOW_OT_list, FLOW_OT_starters,
           FLOW_MT_behavior, FLOW_OT_set_behavior, FLOW_OT_load_config, FLOW_OT_save_config,
           FLOW_OT_example, FLOW_OT_export, FLOW_OT_measure,
           FLOW_OT_style, FLOW_OT_save_style, FLOW_OT_remove_style, FLOW_MT_style,
           FLOW_PT_network, FLOW_PT_part, FLOW_PT_links,
           FLOW_PT_chemistry, FLOW_PT_look, FLOW_PT_display, FLOW_PT_examples)
_handle = None


def register():
    global _handle
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Object.flow_part = PointerProperty(type=FlowPart)
    bpy.types.Scene.flow_net = PointerProperty(type=FlowNet)
    if not bpy.app.background:
        _handle = bpy.types.SpaceView3D.draw_handler_add(draw_labels, (), 'WINDOW', 'POST_PIXEL')


def unregister():
    global _handle
    if _handle:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
    del bpy.types.Scene.flow_net
    del bpy.types.Object.flow_part
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
