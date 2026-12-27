# SPDX-License-Identifier: GPL-3.0-or-later
"""Flow Network: electricity, fluids and chemicals moving between meshes."""
import csv
import time

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
                       FloatVectorProperty, IntProperty, PointerProperty, StringProperty)

from . import build, chemistry, display, examples, model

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
    'BATTERY': ("volts", "max_amps", "inner_ohms", "battery_wh", "fill"),
    'CABLE': ("metal", "diameter", "length", "ohms", "rating"),
    'SWITCH': ("closed",),
    'LOAD': ("running", "volts", "watts"),
    'SUPPLY': ("psi", "max_gpm"),
    'TANK': ("capacity", "fill", "gas_psi"),
    'PIPE': ("pipe_wall", "diameter", "length", "fittings", "rating"),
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
RESULTS = ("electric_field", "electric_carriers", "fluid_field", "fluid_carriers")


class FlowLink(bpy.types.PropertyGroup):
    target: PointerProperty(name="Part", type=bpy.types.Object)


class FlowContent(bpy.types.PropertyGroup):
    name: StringProperty(name="Chemical", description="A formula such as NaCl, or any name")
    grams: FloatProperty(name="g/L", default=1.0, min=0.0, soft_max=100.0, precision=3,
                         description="Grams in each litre")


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
    battery_wh: FloatProperty(name="Capacity (Wh)", default=1000.0, min=0.001)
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
                          description="Warn above this. 0 means no limit")
    closed: BoolProperty(name="Closed", default=True, description="Closed lets current through")
    psi: FloatProperty(name="Pressure (psi)", default=50.0, min=0.01)
    max_gpm: FloatProperty(name="Max Flow (gpm)", default=100.0, min=0.001)
    capacity: FloatProperty(name="Capacity (gal)", default=0.0, min=0.0,
                            description="US gallons. 0 measures the mesh")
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
    opened: FloatProperty(name="Open", default=100.0, min=0.0, max=100.0, subtype='PERCENTAGE')
    opening: FloatProperty(name="Hole Diameter (mm)", default=25.0, min=0.1)


def _shown(self, _context):
    for name in RESULTS:
        obj = getattr(self, name)
        if obj:
            build.set_shown(obj, self.show_field if name.endswith("field")
                            else self.show_particles)


def _shells(self, context):
    if any(getattr(self, name) for name in RESULTS):
        for obj in model.parts_in(context.scene):
            build.show_shell(obj, self.see_through)


class FlowNet(bpy.types.PropertyGroup):
    connect: EnumProperty(name="Connect By", items=CONNECT, default='BOTH')
    touch_distance: FloatProperty(name="Touch Distance", default=0.01, min=0.0001, precision=4,
                                  subtype='DISTANCE',
                                  description="Meshes closer than this count as touching")
    contact_ohms: FloatProperty(name="Contact Resistance (ohm)", default=0.001, min=1e-6,
                                precision=4, description="Lost at each electric connection")
    frame_start: IntProperty(name="Start Frame", default=1)
    frames: IntProperty(name="Length", default=200, min=2, max=5000)
    time_scale: FloatProperty(name="Seconds per Second", default=1.0, min=0.001,
                              soft_max=3600.0,
                              description="Simulated seconds in each second of playback. "
                                          "60 shows a minute every second")
    substeps: IntProperty(name="Steps per Frame", default=2, min=1, max=50,
                          description="More steps follow fast changes more closely")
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
        ('MIXTURE', "Mixture", "Blend the colors of the chemicals")))
    particles: IntProperty(name="Particles", default=700, min=0, max=20000)
    particle_speed: FloatProperty(name="Particle Speed", default=1.0, min=0.05, max=10.0,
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
            item.color = chemistry.COLORS.get(name, tuple(shade))


def clear(context):
    net = context.scene.flow_net
    for name in RESULTS:
        build.remove_result(getattr(net, name))
        setattr(net, name, None)
    for obj in context.scene.objects:
        if 'flow_shell' in obj:
            build.show_shell(obj, False)
    net.summary = net.warnings = ""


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
    for obj in model.parts_in(context.scene):
        build.show_shell(obj, net.see_through)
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
                for key in FIELDS.get(source.flow_part.role, ()):
                    setattr(obj.flow_part, key, getattr(source.flow_part, key))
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


class FLOW_OT_example(ObjectMode, bpy.types.Operator):
    bl_idname = "flow_sim.example"
    bl_label = "Add Example"
    bl_description = "Build a ready-made network at the 3D cursor and calculate it"
    kind: EnumProperty(items=[(k, k.title(), f.__doc__) for k, f in examples.BUILD.items()])

    def execute(self, context):
        net = context.scene.flow_net
        if self.kind == 'CHEMICALS':
            add_starters(net)
        made = examples.BUILD[self.kind](context)
        for obj in context.selected_objects:
            obj.select_set(False)
        context.view_layer.objects.active = made[0]
        made[0].select_set(True)
        context.view_layer.update()
        return finish(self, context)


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
        if part.role == 'PUMP' and part.powered:
            col.prop(part, "volts", text="Motor Volts")
            col.prop(part, "watts_set")
            if part.watts_set:
                col.prop(part, "watts", text="Motor Watts")
        if part.role in {'TANK', 'SUPPLY'}:
            box = layout.box()
            row = box.row()
            row.label(text="Dissolved chemicals")
            op = row.operator("flow_sim.edit_list", text="", icon='ADD')
            op.kind, op.index = 'CONTENT', -1
            for k, item in enumerate(part.contents):
                row = box.row(align=True)
                row.use_property_split = False
                row.prop(item, "name", text="")
                row.prop(item, "grams")
                op = row.operator("flow_sim.edit_list", text="", icon='X')
                op.kind, op.index = 'CONTENT', k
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
        if net.chemicals:
            layout.label(text="Colors")
            for item in net.chemicals:
                layout.prop(item, "color", text=item.name)


class FLOW_PT_display(FlowPanel, bpy.types.Panel):
    bl_label = "Display"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout, net = self.layout, context.scene.flow_net
        layout.use_property_split = True
        for key in ("show_labels", "show_particles", "show_field", "see_through"):
            layout.prop(net, key)
        layout.label(text="Used the next time you calculate:")
        for key in ("electric_color", "fluid_color", "particles", "particle_speed"):
            layout.prop(net, key)


class FLOW_PT_examples(FlowPanel, bpy.types.Panel):
    bl_label = "Examples"

    def draw(self, _context):
        col = self.layout.column(align=True)
        for kind in examples.BUILD:
            col.operator("flow_sim.example", text=kind.title()).kind = kind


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


CLASSES = (FlowLink, FlowContent, FlowReaction, FlowChemical, FlowPart, FlowNet, FLOW_OT_run,
           FLOW_OT_clear, FLOW_OT_set_role, FLOW_OT_link, FLOW_OT_list, FLOW_OT_starters,
           FLOW_OT_example, FLOW_OT_export, FLOW_PT_network, FLOW_PT_part, FLOW_PT_links,
           FLOW_PT_chemistry, FLOW_PT_display, FLOW_PT_examples)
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
