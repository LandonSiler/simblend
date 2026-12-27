# SPDX-License-Identifier: GPL-3.0-or-later
"""Entropy View: shows entropy inside an object as it changes over time."""

import bpy
from bpy.app.handlers import persistent
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, IntProperty,
                       PointerProperty, StringProperty)

from . import view


def _changed(self, context):
    if self.enabled:
        view.refresh(self.id_data, context.scene, context.evaluated_depsgraph_get())


def _attribute_search(self, context, _text):
    source = self.source_object or self.id_data
    return view.attribute_names(source, context.evaluated_depsgraph_get())


class EntropyViewSettings(bpy.types.PropertyGroup):
    enabled: BoolProperty(options={'HIDDEN'})
    dots: PointerProperty(type=bpy.types.Object)
    sheet: PointerProperty(type=bpy.types.Object)
    shell: PointerProperty(type=bpy.types.Object)
    old_display: StringProperty()
    old_rays: StringProperty()
    message: StringProperty()
    average: FloatProperty()
    mixed: FloatProperty()

    source_type: EnumProperty(
        name="Input", update=_changed,
        items=(('SAMPLE', "Built-in sample", "Two substances that stir together and mix"),
               ('ATTRIBUTE', "Attribute", "A value stored on the points of an object")))
    source_object: PointerProperty(
        name="Source", type=bpy.types.Object, update=_changed,
        poll=lambda self, o: o.type in {'MESH', 'POINTCLOUD'},
        description="Object whose points carry the value. Empty means this object")
    attribute: StringProperty(
        name="Attribute", default="flow_value", update=_changed,
        search=_attribute_search, search_options={'SUGGESTION'},
        description="Float attribute stored on points")
    value_min: FloatProperty(name="Value Min", default=0.0, update=_changed,
                             description="Input value that counts as 0%")
    value_max: FloatProperty(name="Max", default=1.0, update=_changed,
                             description="Input value that counts as 100%")
    sample_start: EnumProperty(
        name="Start", update=_changed,
        items=(('HALVES', "Two halves", "One substance on each side"),
               ('DROP', "Drop", "A drop of one substance inside the other")))
    diffusion: FloatProperty(name="Diffusion", default=1.0, min=0.0, soft_max=5.0,
                             max=20.0, update=_changed,
                             description="How fast the substances spread into each other")
    stirring: FloatProperty(name="Stirring", default=1.0, min=0.0, soft_max=3.0,
                            max=10.0, update=_changed,
                            description="How fast the eddies turn")
    start_frame: IntProperty(name="Start Frame", default=1, update=_changed)

    measure: EnumProperty(
        name="Show", update=_changed,
        items=(('MIXING', "Mixing entropy",
                "How mixed each spot is: 0 when pure, 1 when half and half"),
               ('PRODUCTION', "Entropy production",
                "Where mixing is happening right now, from the steepness of the value"),
               ('VALUE', "Input value", "The input itself, without any entropy")))
    gain: FloatProperty(name="Brightness", default=1.0, min=0.001, soft_max=10.0,
                        update=_changed,
                        description="Scales entropy production to the color range")
    slice_axis: EnumProperty(name="Axis", default='Y', update=_changed,
                             items=(('X', "X", ""), ('Y', "Y", ""), ('Z', "Z", "")))
    slice_position: FloatProperty(name="Position", default=0.5, min=0.0, max=1.0,
                                  subtype='FACTOR', update=_changed)
    flip: BoolProperty(name="Flip Side", update=_changed)
    show_sheet: BoolProperty(name="Cutaway Slice", default=True, update=_changed)
    show_dots: BoolProperty(name="Dots", default=True, update=_changed)
    show_shell: BoolProperty(name="Outer Shell", default=True, update=_changed)
    dot_size: FloatProperty(name="Dot Size", default=0.6, min=0.05, max=2.0,
                            subtype='FACTOR', update=_changed)
    threshold: FloatProperty(name="Hide Below", default=0.0, min=0.0, max=1.0,
                             subtype='FACTOR', update=_changed,
                             description="Hide dots whose level is lower than this")
    resolution: IntProperty(name="Resolution", default=28, min=6, max=64, update=_changed,
                            description="Cells along the longest side. High values are slow")


def _view_object(context):
    """The object with the view, also when one of its parts is active."""
    obj = context.object
    if obj and obj.parent and obj.parent.entropy_view.enabled:
        if obj in {obj.parent.entropy_view.dots, obj.parent.entropy_view.sheet,
                   obj.parent.entropy_view.shell}:
            return obj.parent
    return obj


def _start_view(context, obj):
    view.attach(obj, context.evaluated_depsgraph_get())
    view.refresh(obj, context.scene, context.evaluated_depsgraph_get())
    # The display objects change on every frame, which is only safe while
    # rendering if the interface is locked.
    context.scene.render.use_lock_interface = True
    space = context.space_data
    if space and space.type == 'VIEW_3D' and space.shading.type in {'SOLID', 'WIREFRAME'}:
        space.shading.type = 'MATERIAL'


class ENTROPY_OT_add_sample(bpy.types.Operator):
    bl_idname = "entropy_view.add_sample"
    bl_label = "Add Sample Object"
    bl_description = "Add a sphere in which two substances mix over time"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def execute(self, context):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=1.0,
                                             location=context.scene.cursor.location)
        obj = context.object
        obj.name = "Entropy Sample"
        bpy.ops.object.shade_smooth()
        obj.entropy_view.source_type = 'SAMPLE'
        obj.entropy_view.start_frame = context.scene.frame_start
        _start_view(context, obj)
        return {'FINISHED'}


class ENTROPY_OT_add(bpy.types.Operator):
    bl_idname = "entropy_view.add"
    bl_label = "Show Entropy Inside"
    bl_description = "Show entropy inside the active object"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.object
        return (context.mode == 'OBJECT' and obj is not None and obj.type == 'MESH'
                and not _view_object(context).entropy_view.enabled)

    def execute(self, context):
        obj = context.object
        settings = obj.entropy_view
        depsgraph = context.evaluated_depsgraph_get()
        flow = view.find_flow_result(obj)
        if flow and settings.attribute in view.attribute_names(flow, depsgraph):
            settings.source_object = flow
            settings.source_type = 'ATTRIBUTE'
        elif settings.attribute in view.attribute_names(obj, depsgraph):
            settings.source_type = 'ATTRIBUTE'
        settings.start_frame = context.scene.frame_start
        try:
            _start_view(context, obj)
        except view.ViewError as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


class _ViewOperator:
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = _view_object(context)
        return context.mode == 'OBJECT' and obj is not None and obj.entropy_view.enabled


class ENTROPY_OT_remove(_ViewOperator, bpy.types.Operator):
    bl_idname = "entropy_view.remove"
    bl_label = "Remove View"
    bl_description = "Delete the display objects and restore the original object"

    def execute(self, context):
        obj = _view_object(context)
        view.detach(obj)
        context.view_layer.objects.active = obj
        return {'FINISHED'}


class ENTROPY_OT_rebuild(_ViewOperator, bpy.types.Operator):
    bl_idname = "entropy_view.rebuild"
    bl_label = "Rebuild"
    bl_description = "Start again from the current shape, after editing the object"

    def execute(self, context):
        obj = _view_object(context)
        view.detach(obj)
        context.view_layer.update()
        try:
            _start_view(context, obj)
        except view.ViewError as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


class ENTROPY_OT_fit_range(_ViewOperator, bpy.types.Operator):
    bl_idname = "entropy_view.fit_range"
    bl_label = "Fit Range to This Frame"
    bl_description = "Set min and max from the values on the current frame"

    def execute(self, context):
        settings = _view_object(context).entropy_view
        source = settings.source_object or settings.id_data
        try:
            _points, values = view.read_attribute(
                source, settings.attribute, context.evaluated_depsgraph_get())
        except view.ViewError as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        low, high = float(values.min()), float(values.max())
        settings.value_min = low
        settings.value_max = high if high > low else low + 1.0
        return {'FINISHED'}


class ENTROPY_PT_panel(bpy.types.Panel):
    bl_idname = "ENTROPY_PT_panel"
    bl_label = "Entropy View"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Entropy"

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        obj = _view_object(context)
        if obj is None or not obj.entropy_view.enabled:
            layout.operator("entropy_view.add_sample", icon='MESH_UVSPHERE')
            layout.operator("entropy_view.add", icon='SHADING_RENDERED')
            return
        s = obj.entropy_view
        if s.message:
            box = layout.box()
            box.alert = True
            box.label(text=s.message, icon='ERROR')

        layout.prop(s, "source_type")
        if s.source_type == 'SAMPLE':
            col = layout.column(align=True)
            col.prop(s, "sample_start")
            col.prop(s, "diffusion")
            col.prop(s, "stirring")
            col.prop(s, "start_frame")
        else:
            col = layout.column(align=True)
            col.prop(s, "source_object")
            col.prop(s, "attribute")
            col.prop(s, "value_min")
            col.prop(s, "value_max")
            col.operator("entropy_view.fit_range")

        layout.separator()
        layout.prop(s, "measure")
        if s.measure == 'PRODUCTION':
            layout.prop(s, "gain")
        ramp = view.color_ramp_node()
        if ramp:
            layout.template_color_ramp(ramp, "color_ramp", expand=False)
            ends = {'MIXING': ("Pure (0)", "Half and half (1)"),
                    'PRODUCTION': ("Still", "Mixing fast"),
                    'VALUE': ("Min", "Max")}[s.measure]
            row = layout.row()
            row.label(text=ends[0])
            right = row.row()
            right.alignment = 'RIGHT'
            right.label(text=ends[1])
        box = layout.box()
        box.label(text=f"Average on this frame: {s.average:.3f}")
        box.label(text=f"Mixed so far: {s.mixed:.0f}%")

        layout.separator()
        col = layout.column(align=True)
        col.prop(s, "show_sheet")
        sub = col.column(align=True)
        sub.active = s.show_sheet
        sub.row().prop(s, "slice_axis", expand=True)
        sub.prop(s, "slice_position")
        sub.prop(s, "flip")
        col = layout.column(align=True)
        col.prop(s, "show_dots")
        sub = col.column(align=True)
        sub.active = s.show_dots
        sub.prop(s, "dot_size")
        sub.prop(s, "threshold")
        layout.prop(s, "show_shell")
        layout.prop(s, "resolution")

        row = layout.row(align=True)
        row.operator("entropy_view.rebuild", icon='FILE_REFRESH')
        row.operator("entropy_view.remove", icon='X')


@persistent
def _on_frame(scene, depsgraph=None):
    views = [o for o in scene.objects if o.entropy_view.enabled]
    if not views:
        return
    if depsgraph is None:
        depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in views:
        view.refresh(obj, scene, depsgraph)


@persistent
def _on_load(*_args):
    view.forget()


CLASSES = (EntropyViewSettings, ENTROPY_OT_add_sample, ENTROPY_OT_add, ENTROPY_OT_remove,
           ENTROPY_OT_rebuild, ENTROPY_OT_fit_range, ENTROPY_PT_panel)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Object.entropy_view = PointerProperty(type=EntropyViewSettings)
    bpy.app.handlers.frame_change_post.append(_on_frame)
    bpy.app.handlers.load_post.append(_on_load)


def unregister():
    bpy.app.handlers.load_post.remove(_on_load)
    bpy.app.handlers.frame_change_post.remove(_on_frame)
    del bpy.types.Object.entropy_view
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    view.forget()
