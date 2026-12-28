# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender objects for the result: baked meshes, playback nodes, materials.

Every frame is stored in the mesh itself. A geometry nodes modifier keeps the
vertices of the current frame, so playback and rendering need no handlers and
also work where the add-on is not installed.
"""
import time

import bpy
import numpy as np

FIELDS = {'FLOAT_VECTOR': ("vector", np.float32), 'BYTE_COLOR': ("color", np.float32),
          'INT': ("value", np.int32), 'FLOAT': ("value", np.float32)}


def point_mesh(name, points, attributes, mesh=None):
    """Loose points with attributes, in a new mesh or in a given one."""
    if mesh:
        mesh.clear_geometry()
    mesh = mesh or bpy.data.meshes.new(name)
    mesh.vertices.add(len(points))
    mesh.vertices.foreach_set("co", np.ascontiguousarray(points, np.float32).ravel())
    for key, kind, data in attributes:
        attr = mesh.attributes.new(key, kind, 'POINT')
        field, dtype = FIELDS[kind]
        attr.data.foreach_set(field, np.ascontiguousarray(data, dtype).ravel())
    mesh.update()
    return mesh


def socket(sockets, name):
    """The input or output in use, for nodes that hide one per data type."""
    for s in sockets:
        if s.name == name and s.enabled:
            return s
    raise KeyError(name)


class Nodes:
    """Short ways to add and connect nodes, in a new geometry tree or a given one."""

    def __init__(self, name="", tree=None):
        self.x = 0
        self.tree = tree
        if tree:
            tree.nodes.clear()
            return
        self.tree = bpy.data.node_groups.new(name, 'GeometryNodeTree')
        for way in ('INPUT', 'OUTPUT'):
            self.tree.interface.new_socket("Geometry", in_out=way,
                                           socket_type='NodeSocketGeometry')

    def link(self, a, b):
        self.tree.links.new(a, b)

    def node(self, kind, **props):
        n = self.tree.nodes.new(kind)
        for key, val in props.items():
            setattr(n, key, val)
        n.location = (self.x % 6000, -(self.x // 6000) * 400)
        self.x += 190
        return n

    def put(self, item, target):
        """Connect a socket or set a plain value."""
        if isinstance(item, bpy.types.NodeSocket):
            self.link(item, target)
        elif item is not None:
            target.default_value = item

    def math(self, op, a, b=None):
        n = self.node("ShaderNodeMath", operation=op)
        self.put(a, n.inputs[0])
        self.put(b, n.inputs[1])
        return n.outputs[0]

    def vector(self, op, a, b):
        n = self.node("ShaderNodeVectorMath", operation=op)
        self.put(a, n.inputs[0])
        self.put(b, socket(n.inputs, "Scale") if op == 'SCALE' else n.inputs[1])
        return n.outputs[0]

    def value(self, label, number):
        n = self.node("ShaderNodeValue", label=label)
        n.outputs[0].default_value = number
        return n.outputs[0]

    def integer(self, label):
        return self.node("FunctionNodeInputInt", label=label).outputs[0]

    def compare(self, op, a, b, kind='FLOAT'):
        n = self.node("FunctionNodeCompare", data_type=kind, operation=op)
        self.put(a, socket(n.inputs, "A"))
        self.put(b, socket(n.inputs, "B"))
        return n.outputs[0]

    def both(self, a, b):
        n = self.node("FunctionNodeBooleanMath", operation='AND')
        self.link(a, n.inputs[0])
        self.link(b, n.inputs[1])
        return n.outputs[0]

    def named(self, kind, attribute):
        n = self.node("GeometryNodeInputNamedAttribute", data_type=kind)
        n.inputs["Name"].default_value = attribute
        return socket(n.outputs, "Attribute")

    def mix(self, factor, a, b, kind):
        n = self.node("ShaderNodeMix", data_type=kind)
        self.put(factor, socket(n.inputs, "Factor"))
        self.put(a, socket(n.inputs, "A"))
        self.put(b, socket(n.inputs, "B"))
        return socket(n.outputs, "Result")

    def part(self, vector, axis):
        n = self.node("ShaderNodeSeparateXYZ")
        self.link(vector, n.inputs[0])
        return n.outputs[axis]

    def join_xyz(self, *items):
        n = self.node("ShaderNodeCombineXYZ")
        for item, target in zip(items, n.inputs):
            self.put(item, target)
        return n.outputs[0]

    def join(self, *parts):
        n = self.node("GeometryNodeJoinGeometry")
        for part in parts:
            self.link(part, n.inputs[0])
        return n.outputs[0]

    def paint(self, geometry, material):
        n = self.node("GeometryNodeSetMaterial")
        self.link(geometry, n.inputs["Geometry"])
        n.inputs["Material"].default_value = material
        return n.outputs[0]

    def primitive(self, kind, material, smooth=False, **settings):
        n = self.node(kind)
        for key, val in settings.items():
            n.inputs[key].default_value = val
        out = n.outputs["Mesh"]
        if smooth:
            soft = self.node("GeometryNodeSetShadeSmooth")
            self.link(out, soft.inputs[0])
            out = soft.outputs[0]
        return self.paint(out, material)

    def instances(self, points, piece, scale, where, turn=None):
        n = self.node("GeometryNodeInstanceOnPoints")
        for item, name in ((points, "Points"), (piece, "Instance"), (scale, "Scale"),
                           (where, "Selection"), (turn, "Rotation")):
            self.put(item, n.inputs[name])
        return n.outputs[0]

    def frame(self, now, frames, start):
        """Number of the stored frame to show, from 0."""
        m = self.math
        frame = m('FLOOR', m('ADD', m('SUBTRACT', now, self.value("Start Frame", start)), 0.001))
        return m('MINIMUM', m('MAXIMUM', frame, 0), frames - 1)


def _material(name, glow):
    """Glowing material coloured by the baked flow_color attribute."""
    mat = bpy.data.materials.new(name)
    if not mat.node_tree:
        mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    attr = tree.nodes.new("ShaderNodeAttribute")
    attr.attribute_type = 'INSTANCER'
    attr.attribute_name = "flow_color"
    emit = tree.nodes.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = glow
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    for i, node in enumerate((attr, emit, out)):
        node.location = (i * 260, 0)
    tree.links.new(attr.outputs["Color"], emit.inputs["Color"])
    tree.links.new(emit.outputs[0], out.inputs["Surface"])
    return mat


def _playback_nodes(name, points, frames, start, size, scale_attribute, stretch, material):
    """Keep the current frame, then draw one small sphere per point."""
    n = Nodes(name)
    m = n.math
    inp = n.node("NodeGroupInput")
    frame = n.frame(n.node("GeometryNodeInputSceneTime").outputs["Frame"], frames, start)
    first = m('MULTIPLY', frame, points)
    idx = n.node("GeometryNodeInputIndex").outputs[0]
    keep = n.node("GeometryNodeSeparateGeometry", domain='POINT')
    n.link(inp.outputs[0], keep.inputs["Geometry"])
    n.link(n.both(n.compare('GREATER_EQUAL', idx, first, 'INT'),
                  n.compare('LESS_THAN', idx, m('ADD', first, points), 'INT')),
           keep.inputs["Selection"])
    current = keep.outputs["Selection"]
    ball = n.primitive("GeometryNodeMeshIcoSphere", material, Radius=1.0, Subdivisions=2)
    dots = n.node("ShaderNodeValue", label="Dot Size")
    dots.name = "Dot Size"
    dots.outputs[0].default_value = size
    radius = m('MULTIPLY', n.named('FLOAT', scale_attribute), dots.outputs[0])
    length, turn = radius, None
    if stretch:
        length = m('MULTIPLY', radius,
                   m('ADD', m('MULTIPLY', n.named('FLOAT', "flow_speed"), stretch), 1.0))
        align = n.node("FunctionNodeAlignRotationToVector", axis='Z')
        n.link(n.named('FLOAT_VECTOR', "flow_velocity"), align.inputs["Vector"])
        turn = align.outputs[0]
    put = n.instances(current, ball, n.join_xyz(radius, radius, length),
                      n.compare('GREATER_THAN', radius, 1e-5), turn)
    # The data rides along on points of no size. Loose vertices would show as black squares.
    data = n.node("GeometryNodeMeshToPoints")
    n.link(current, data.inputs["Mesh"])
    data.inputs["Radius"].default_value = 0.0
    n.link(n.join(put, data.outputs[0]), n.node("NodeGroupOutput").inputs[0])
    return n.tree


def playback_object(scene, name, points, attributes, stretch, start, glow, show, props):
    """One object that plays back points of shape (frames, count, 3)."""
    frames, count = points.shape[:2]
    mesh = point_mesh(name, points.reshape(-1, 3), attributes)
    mat = _material(name, glow)
    mesh.materials.append(mat)
    tree = _playback_nodes(name, count, frames, start, 1.0 if show else 0.0, "flow_size",
                           stretch, mat)
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.modifiers.new("Flow Playback", 'NODES').node_group = tree
    obj.hide_select = True
    for key, val in props.items():
        obj[key] = val
    obj['flow_points'] = count
    obj['flow_stamp'] = time.time()
    return obj


def live_object(scene, name, mesh, props):
    """An object with the values of one moment, for a network that runs live."""
    n = Nodes(name)
    # Points of no size carry the data. Loose vertices would show as black squares.
    data = n.node("GeometryNodeMeshToPoints")
    n.link(n.node("NodeGroupInput").outputs[0], data.inputs["Mesh"])
    data.inputs["Radius"].default_value = 0.0
    n.link(data.outputs[0], n.node("NodeGroupOutput").inputs[0])
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.modifiers.new("Flow Playback", 'NODES').node_group = n.tree
    obj.hide_select = True
    for key, val in props.items():
        obj[key] = val
    return obj


def set_shown(obj, show):
    """Hide the drawn dots but keep the data readable by other tools."""
    for mod in obj.modifiers:
        if mod.type == 'NODES' and mod.node_group and "Dot Size" in mod.node_group.nodes:
            mod.node_group.nodes["Dot Size"].outputs[0].default_value = 1.0 if show else 0.0


def remove_result(obj):
    if obj is None or 'flow_kind' not in obj:
        return
    mesh = obj.data
    trees = [m.node_group for m in obj.modifiers if m.type == 'NODES' and m.node_group]
    mats = [m for m in mesh.materials if m]
    bpy.data.objects.remove(obj)
    for item, pool in ([(mesh, bpy.data.meshes)] + [(t, bpy.data.node_groups) for t in trees]
                       + [(m, bpy.data.materials) for m in mats]):
        if item.users == 0:
            pool.remove(item)


def _shell_material(tint=None):
    """tint: a material whose color still shows, as on the wires of a breadboard."""
    title = "Flow See-Through" + (tint.name.removeprefix("Flow") if tint else "")
    mat = bpy.data.materials.get(title)
    if mat:
        return mat
    mat = bpy.data.materials.new(title)
    if not mat.node_tree:
        mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    edge = tree.nodes.new("ShaderNodeLayerWeight")
    edge.inputs["Blend"].default_value = 0.25
    dim = tree.nodes.new("ShaderNodeMath")
    dim.operation = 'MULTIPLY'
    dim.inputs[1].default_value = 0.35
    if tint:
        dim.operation = 'MULTIPLY_ADD'
        dim.inputs[1].default_value, dim.inputs[2].default_value = 0.5, 0.3
    clear = tree.nodes.new("ShaderNodeBsdfTransparent")
    rim = tree.nodes.new("ShaderNodeEmission")
    rim.inputs["Color"].default_value = (0.45, 0.6, 0.8, 1)
    rim.inputs["Strength"].default_value = 0.6
    if tint:
        rim.inputs["Color"].default_value = tint.diffuse_color
        rim.inputs["Strength"].default_value = 1.0
    mix = tree.nodes.new("ShaderNodeMixShader")
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    link = tree.links.new
    link(edge.outputs["Facing"], dim.inputs[0])
    link(dim.outputs[0], mix.inputs[0])
    link(clear.outputs[0], mix.inputs[1])
    link(rim.outputs[0], mix.inputs[2])
    link(mix.outputs[0], out.inputs["Surface"])
    for i, node in enumerate((edge, dim, clear, rim, mix, out)):
        node.location = (i * 200, 0)
    mat.surface_render_method = 'BLENDED'
    mat.diffuse_color = (0.6, 0.75, 0.9, 0.15)
    return mat


def show_shell(obj, on):
    """Swap in a see-through material per object; the mesh keeps its own."""
    if on and 'flow_shell' not in obj:
        added = not obj.material_slots
        if added:
            obj.data.materials.append(None)
        # Remember each slot as "link|object-level material" to restore later.
        obj['flow_shell'] = [
            f"{s.link}|{s.material.name if s.link == 'OBJECT' and s.material else ''}"
            for s in obj.material_slots]
        obj['flow_shell_added'] = added
        shell = _shell_material()
        for slot in obj.material_slots:
            if slot.material and slot.material.get('flow_solid'):
                continue        # the frames and machines of the simple models
            tint = slot.material if slot.material and slot.material.name.startswith("Flow Wire ") else None
            slot.link = 'OBJECT'
            slot.material = _shell_material(tint) if tint else shell
    elif not on and 'flow_shell' in obj:
        for slot, saved in zip(obj.material_slots, list(obj['flow_shell'])):
            link, _, name = saved.partition("|")
            slot.link = 'OBJECT'
            slot.material = bpy.data.materials.get(name) if name else None
            slot.link = link
        if obj.get('flow_shell_added') and len(obj.data.materials) == 1:
            obj.data.materials.pop()
        del obj['flow_shell']
        del obj['flow_shell_added']
