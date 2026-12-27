# SPDX-License-Identifier: GPL-3.0-or-later
"""Flow Through Mediums: animate electricity, chemicals and fluids in a mesh."""
import time

import bpy
import numpy as np
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, IntProperty,
                       PointerProperty, StringProperty)
from mathutils import Matrix, Vector

from . import build, solver, voxel

UNITS = (
    ('ELECTRICITY', "Electricity", "Pulses of charge racing from sources to sinks"),
    ('CHEMICAL', "Chemical", "A substance spreading out from its sources"),
    ('FLUID', "Fluid", "A front that fills the medium from sources to sinks"),
)
RATE_NAME = {'ELECTRICITY': "Conductivity", 'CHEMICAL': "Diffusivity", 'FLUID': "Permeability"}
MAX_BAKED = 8_000_000


def _resize_field(self, _context):
    build.set_size(self.field, self.dot_size if self.show_field else 0.0)


def _resize_carriers(self, _context):
    build.set_size(self.carriers, self.carrier_size if self.show_carriers else 0.0)


def _toggle_shell(self, _context):
    if self.field:
        build.show_shell(self.id_data, self.see_through)


class FlowSettings(bpy.types.PropertyGroup):
    unit: EnumProperty(name="Unit", items=UNITS, default='ELECTRICITY',
                       description="What moves through the medium")
    rate: FloatProperty(name="Medium", default=1.0, min=0.05, max=10.0, soft_max=4.0,
                        description="How easily the medium lets it through. "
                                    "1 is normal, 2 is twice as fast")
    variation: FloatProperty(name="Unevenness", default=0.2, min=0.0, max=1.5, subtype='FACTOR',
                             description="Random patches that conduct better or worse")
    decay: FloatProperty(name="Decay", default=0.0, min=0.0, max=0.5, precision=3,
                         description="Share of the chemical that breaks down each frame")
    pulse: FloatProperty(name="Pulse Spacing", default=24.0, min=4.0, max=200.0,
                         description="Frames between pulses of charge")
    resolution: IntProperty(name="Resolution", default=22, min=6, max=64,
                            description="Cells along the longest side. "
                                        "Raise it for thin or detailed shapes")
    frame_start: IntProperty(name="Start Frame", default=1)
    frames: IntProperty(name="Length", default=120, min=2, max=2000,
                        description="Number of frames to simulate")
    carrier_count: IntProperty(name="Carriers", default=600, min=0, max=20000,
                               description="Moving particles to show")
    seed: IntProperty(name="Seed", default=0, min=0)
    dot_size: FloatProperty(name="Field Dots", default=0.16, min=0.0, max=1.0,
                            description="Size of the dots that show how much is where",
                            update=_resize_field)
    carrier_size: FloatProperty(name="Carrier Size", default=0.11, min=0.0, max=1.0,
                                update=_resize_carriers)
    show_field: BoolProperty(name="Show Field", default=True, update=_resize_field)
    show_carriers: BoolProperty(name="Show Carriers", default=True, update=_resize_carriers)
    see_through: BoolProperty(name="See-Through Medium", default=True, update=_toggle_shell,
                              description="Show the medium as a clear shell. "
                                          "Its own materials come back when this is off")
    field: PointerProperty(type=bpy.types.Object)
    carriers: PointerProperty(type=bpy.types.Object)
    summary: StringProperty()


class FlowTerminal(bpy.types.PropertyGroup):
    role: EnumProperty(name="Role", items=(
        ('NONE', "None", "Not part of a flow"),
        ('SOURCE', "Source", "Where it enters the medium"),
        ('SINK', "Sink", "Where it leaves the medium"),
        ('REGION', "Region", "A part of the medium with its own properties"),
    ), default='NONE')
    medium: PointerProperty(type=bpy.types.Object)
    strength: FloatProperty(name="Strength", default=1.0, min=0.01, max=10.0,
                            description="Voltage, concentration or pressure, "
                                        "compared with the other sources")
    factor: FloatProperty(name="Region Factor", default=0.1, min=0.0, max=10.0,
                          description="Multiplies the medium inside this mesh. 0 blocks it")


def terminals(scene, medium, role=None):
    return [o for o in scene.objects
            if o.flow_terminal.medium == medium
            and o.flow_terminal.role != 'NONE'
            and (role is None or o.flow_terminal.role == role)]


def active_medium(context):
    """The medium of the active object: itself, or the one it belongs to."""
    obj = context.object
    if obj is None:
        return None
    if obj.flow_terminal.role != 'NONE' and obj.flow_terminal.medium:
        return obj.flow_terminal.medium
    if 'flow_kind' in obj and obj.parent:
        return obj.parent
    return obj if obj.type == 'MESH' else None


def terminal_radius(obj):
    size = max(abs(s) for s in obj.matrix_world.to_scale())
    if obj.type == 'EMPTY':
        return obj.empty_display_size * size
    return max(obj.dimensions) / 2


def run(context, medium):
    """Simulate one medium and replace its previous result."""
    scene = context.scene
    s = medium.flow_sim
    sources = terminals(scene, medium, 'SOURCE')
    sinks = terminals(scene, medium, 'SINK')
    if not sources:
        raise ValueError("Add at least one source first")
    notes = []
    began = time.perf_counter()

    # Work in the medium's place and rotation, but with real-world size.
    loc, rot, _scale = medium.matrix_world.decompose()
    rigid = Matrix.Translation(loc) @ rot.to_matrix().to_4x4()
    to_sim = rigid.inverted()
    depsgraph = context.evaluated_depsgraph_get()
    tree, verts = voxel.tree_from_object(medium, depsgraph, to_sim @ medium.matrix_world)
    if tree is None:
        raise ValueError("The medium has no faces")
    low, high = verts.min(axis=0), verts.max(axis=0)
    size = high - low
    spacing = float(size.max()) / s.resolution
    if spacing <= 0:
        raise ValueError("The medium has no size")
    dims = np.ceil(size / spacing - 1e-6).astype(int) + 2
    dims = np.maximum(dims, 3)
    origin = (low + high) / 2 - spacing * (dims - 1) / 2
    mask, unsure = voxel.fill(tree, origin, spacing, dims, (low, high))
    count = int(mask.sum())
    if count < 8:
        raise ValueError("Too few cells fit inside. Raise Resolution or use a closed, thicker mesh")
    if unsure > 0.15:
        notes.append("the mesh seems to have holes, so its inside is a guess")
    if (count + s.carrier_count) * s.frames > MAX_BAKED:
        raise ValueError(f"{count} cells for {s.frames} frames is too much. "
                         "Lower Resolution or Length")

    rng = np.random.default_rng(s.seed)
    medium_grid = np.where(mask, solver.uneven_medium(mask, s.variation, rng), 0.0)
    for region in terminals(scene, medium, 'REGION'):
        rtree, rverts = voxel.tree_from_object(region, depsgraph, to_sim @ region.matrix_world) \
            if region.type == 'MESH' else (None, None)
        if rtree is None:
            notes.append(f"{region.name} is not a mesh and was skipped")
            continue
        inside, _ = voxel.fill(rtree, origin, spacing, dims,
                               (rverts.min(axis=0), rverts.max(axis=0)))
        medium_grid[inside] *= region.flow_terminal.factor

    cells = np.argwhere(mask)
    is_open = medium_grid[tuple(cells.T)] > solver.BLOCKED
    if not is_open.any():
        raise ValueError("The whole medium is blocked")
    open_cells = cells[is_open]
    places = origin + spacing * open_cells

    def cover(obj):
        centre = np.array(to_sim @ obj.matrix_world.translation)
        dist = np.linalg.norm(places - centre, axis=1)
        hit = dist <= terminal_radius(obj)
        if not hit.any():
            hit = dist <= dist.min() + spacing * 0.5
            notes.append(f"{obj.name} is outside the open medium, so the nearest part was used")
        return tuple(open_cells[hit].T)

    source_grid = np.zeros(mask.shape)
    sink_grid = np.zeros(mask.shape, bool)
    for obj in sources:
        where = cover(obj)
        source_grid[where] = np.maximum(source_grid[where], obj.flow_terminal.strength)
    for obj in sinks:
        sink_grid[cover(obj)] = True
    if s.unit != 'CHEMICAL' and not (sink_grid & (source_grid == 0)).any():
        # Something has to give way, so let it leave at the far end.
        inlets = np.argwhere(source_grid > 0).mean(axis=0)
        dist = np.linalg.norm(open_cells - inlets, axis=1)
        far = dist >= np.percentile(dist, 97)
        sink_grid[tuple(open_cells[far].T)] = True
        notes.append("no sink was set, so it leaves at the far end")

    wm = context.window_manager
    wm.progress_begin(0, 100)
    try:
        result = solver.simulate(
            s.unit, mask, medium_grid, source_grid, sink_grid, frames=s.frames, rate=s.rate,
            decay=s.decay if s.unit == 'CHEMICAL' else 0.0, pulse=s.pulse,
            carriers=s.carrier_count, seed=s.seed,
            progress=lambda f: wm.progress_update(int(f * 100)))
    finally:
        wm.progress_end()
    result['dims'] = dims
    build.remove_result(s.field, medium)
    build.remove_result(s.carriers, medium)
    s.field, s.carriers = build.create(
        medium, s.unit, result, origin, spacing, rigid, s.frame_start,
        s.dot_size if s.show_field else 0.0, s.carrier_size if s.show_carriers else 0.0)
    build.show_shell(medium, s.see_through)
    s.summary = f"{count} cells, {s.frames} frames, {time.perf_counter() - began:.1f} s"
    return notes


def clear(medium):
    s = medium.flow_sim
    build.remove_result(s.field, medium)
    build.remove_result(s.carriers, medium)
    s.field = s.carriers = None
    s.summary = ""
    build.show_shell(medium, False)


def add_terminal(context, medium, role, location, radius, name=None):
    obj = bpy.data.objects.new(name or f"{medium.name} {role.title()}", None)
    obj.empty_display_type = 'SPHERE'
    obj.empty_display_size = radius
    for coll in (medium.users_collection or (context.scene.collection,)):
        coll.objects.link(obj)
    obj.parent = medium
    # Cancel the medium's scale so the sphere stays round.
    loc, rot, _s = medium.matrix_world.decompose()
    rigid = Matrix.Translation(loc) @ rot.to_matrix().to_4x4()
    obj.matrix_parent_inverse = medium.matrix_world.inverted() @ rigid
    obj.location = rigid.inverted() @ Vector(location)
    obj.flow_terminal.role = role
    obj.flow_terminal.medium = medium
    return obj


def show_materials(context):
    """Solid shading hides the colours, so switch such viewports."""
    screen = context.screen
    for area in (screen.areas if screen else ()):
        if area.type == 'VIEW_3D' and area.spaces.active.shading.type == 'SOLID':
            area.spaces.active.shading.type = 'MATERIAL'


class FLOW_OT_run(bpy.types.Operator):
    bl_idname = "flow_sim.run"
    bl_label = "Run Simulation"
    bl_description = "Simulate the flow and bake it into animated objects inside the medium"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and active_medium(context) is not None

    def execute(self, context):
        medium = active_medium(context)
        try:
            notes = run(context, medium)
        except ValueError as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        show_materials(context)
        if notes:
            self.report({'WARNING'}, "Done, but " + "; ".join(notes))
        else:
            self.report({'INFO'}, f"Done: {medium.flow_sim.summary}. Press Space to play")
        return {'FINISHED'}


class FLOW_OT_clear(bpy.types.Operator):
    bl_idname = "flow_sim.clear"
    bl_label = "Clear Result"
    bl_description = "Remove the animated result and give the medium its materials back"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and active_medium(context) is not None

    def execute(self, context):
        medium = active_medium(context)
        # The active object may be a result that is about to go away.
        context.view_layer.objects.active = medium
        clear(medium)
        return {'FINISHED'}


class FLOW_OT_add_terminal(bpy.types.Operator):
    bl_idname = "flow_sim.add_terminal"
    bl_label = "Add Source or Sink"
    bl_description = "Add a sphere at the 3D cursor. Move and scale it to cover part of the medium"
    bl_options = {'REGISTER', 'UNDO'}
    role: EnumProperty(items=(('SOURCE', "Source", ""), ('SINK', "Sink", "")))

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and active_medium(context) is not None

    def execute(self, context):
        medium = active_medium(context)
        radius = max(max(medium.dimensions) * 0.1, 1e-3)
        obj = add_terminal(context, medium, self.role, context.scene.cursor.location, radius)
        for other in context.selected_objects:
            other.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        return {'FINISHED'}


class FLOW_OT_mark(bpy.types.Operator):
    bl_idname = "flow_sim.mark"
    bl_label = "Use Selected"
    bl_description = "Give the other selected objects a role in the active medium"
    bl_options = {'REGISTER', 'UNDO'}
    role: EnumProperty(items=(('SOURCE', "Source", ""), ('SINK', "Sink", ""),
                              ('REGION', "Region", ""), ('NONE', "None", "")))

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and active_medium(context) is not None

    def execute(self, context):
        medium = active_medium(context)
        chosen = [o for o in context.selected_objects if o != medium and 'flow_kind' not in o]
        if not chosen:
            self.report({'ERROR'}, "Select the objects first, then Shift-click the medium last")
            return {'CANCELLED'}
        for obj in chosen:
            obj.flow_terminal.role = self.role
            obj.flow_terminal.medium = None if self.role == 'NONE' else medium
            if self.role == 'REGION':
                obj.display_type = 'WIRE'
                obj.hide_render = True
        return {'FINISHED'}


class FLOW_OT_example(bpy.types.Operator):
    bl_idname = "flow_sim.example"
    bl_label = "Add Example"
    bl_description = "Build a ready-made medium at the 3D cursor and run it"
    bl_options = {'REGISTER', 'UNDO'}
    unit: EnumProperty(name="Unit", items=UNITS)

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def execute(self, context):
        at = context.scene.cursor.location.copy()

        def place(name):
            obj = context.object
            obj.name = name
            return obj

        if self.unit == 'ELECTRICITY':
            bpy.ops.mesh.primitive_torus_add(location=at, major_radius=2.0, minor_radius=0.55,
                                             major_segments=64, minor_segments=24)
            medium = place("Conductor Ring")
            medium.flow_sim.resolution = 34
            spots = (('SOURCE', (-2, 0, 0), 0.5), ('SINK', (2, 0, 0), 0.5))
            blob = None
        elif self.unit == 'CHEMICAL':
            bpy.ops.mesh.primitive_uv_sphere_add(location=at, radius=2.0, segments=48,
                                                 ring_count=24)
            medium = place("Gel Ball")
            medium.flow_sim.resolution = 24
            spots = (('SOURCE', (-0.9, 0, 0.3), 0.35),)
            blob = ((0.8, 0, 0), (0.35, 1.6, 1.6), 0.05)
        else:
            bpy.ops.mesh.primitive_cylinder_add(location=at, radius=1.3, depth=4.0, vertices=48)
            medium = place("Porous Rock")
            medium.flow_sim.resolution = 28
            medium.flow_sim.variation = 0.6
            spots = (('SOURCE', (0, 0, 1.8), 0.7), ('SINK', (0, 0, -1.8), 0.7))
            blob = ((0.2, 0, 0.1), (0.75, 0.75, 0.45), 0.0)
        medium.flow_sim.unit = self.unit
        medium.flow_sim.frame_start = context.scene.frame_start
        context.view_layer.update()
        for role, offset, radius in spots:
            add_terminal(context, medium, role, at + Vector(offset), radius)
        if blob:
            offset, scale, factor = blob
            bpy.ops.mesh.primitive_uv_sphere_add(location=at + Vector(offset), radius=1.0,
                                                 scale=scale, segments=24, ring_count=12)
            region = place(f"{medium.name} Region")
            region.flow_terminal.role = 'REGION'
            region.flow_terminal.medium = medium
            region.flow_terminal.factor = factor
            region.display_type = 'WIRE'
            region.hide_render = True
            region.select_set(False)
        medium.select_set(True)
        context.view_layer.objects.active = medium
        context.view_layer.update()
        try:
            run(context, medium)
        except ValueError as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        show_materials(context)
        self.report({'INFO'}, f"{medium.name}: {medium.flow_sim.summary}. Press Space to play")
        return {'FINISHED'}


class FlowPanel:
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Flow"


class FLOW_PT_main(FlowPanel, bpy.types.Panel):
    bl_label = "Flow Through Mediums"
    bl_idname = "FLOW_PT_main"

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        medium = active_medium(context)
        if medium is None:
            layout.label(text="Select a mesh to use as the medium", icon='INFO')
            return
        s = medium.flow_sim
        layout.label(text=medium.name, icon='MESH_DATA')
        layout.prop(s, "unit")
        layout.prop(s, "rate", text=RATE_NAME[s.unit])
        layout.prop(s, "variation")
        if s.unit == 'CHEMICAL':
            layout.prop(s, "decay")
        elif s.unit == 'ELECTRICITY':
            layout.prop(s, "pulse")
        col = layout.column(align=True)
        col.prop(s, "resolution")
        col.prop(s, "frame_start")
        col.prop(s, "frames")
        col.prop(s, "carrier_count")
        col.prop(s, "seed")
        row = layout.row()
        row.scale_y = 1.4
        row.operator("flow_sim.run", icon='PLAY')
        if s.field:
            layout.label(text=s.summary)
            layout.operator("flow_sim.clear", icon='TRASH')


class FLOW_PT_terminals(FlowPanel, bpy.types.Panel):
    bl_label = "Sources, Sinks and Regions"
    bl_parent_id = "FLOW_PT_main"

    @classmethod
    def poll(cls, context):
        return active_medium(context) is not None

    def draw(self, context):
        layout = self.layout
        medium = active_medium(context)
        row = layout.row(align=True)
        row.operator("flow_sim.add_terminal", text="Source", icon='ADD').role = 'SOURCE'
        row.operator("flow_sim.add_terminal", text="Sink", icon='ADD').role = 'SINK'
        layout.label(text="Use other selected objects as:")
        row = layout.row(align=True)
        for role in ('SOURCE', 'SINK', 'REGION', 'NONE'):
            row.operator("flow_sim.mark", text=role.title()).role = role
        for obj in terminals(context.scene, medium):
            t = obj.flow_terminal
            row = layout.row()
            row.label(text=f"{obj.name} ({t.role.lower()})")
            if t.role == 'SOURCE':
                row.prop(t, "strength", text="")
            elif t.role == 'REGION':
                row.prop(t, "factor", text="")


class FLOW_PT_display(FlowPanel, bpy.types.Panel):
    bl_label = "Display"
    bl_parent_id = "FLOW_PT_main"

    @classmethod
    def poll(cls, context):
        return active_medium(context) is not None

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        s = active_medium(context).flow_sim
        for key in ("show_carriers", "carrier_size", "show_field", "dot_size", "see_through"):
            layout.prop(s, key)


class FLOW_PT_examples(FlowPanel, bpy.types.Panel):
    bl_label = "Examples"

    def draw(self, _context):
        col = self.layout.column(align=True)
        for unit, label, _d in UNITS:
            col.operator("flow_sim.example", text=label).unit = unit


CLASSES = (FlowSettings, FlowTerminal, FLOW_OT_run, FLOW_OT_clear, FLOW_OT_add_terminal,
           FLOW_OT_mark, FLOW_OT_example, FLOW_PT_main, FLOW_PT_terminals, FLOW_PT_display,
           FLOW_PT_examples)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Object.flow_sim = PointerProperty(type=FlowSettings)
    bpy.types.Object.flow_terminal = PointerProperty(type=FlowTerminal)


def unregister():
    del bpy.types.Object.flow_terminal
    del bpy.types.Object.flow_sim
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
