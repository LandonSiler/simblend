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


def _mesh(name, points, attributes):
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(points))
    mesh.vertices.foreach_set("co", np.ascontiguousarray(points, np.float32).ravel())
    for key, kind, data in attributes:
        attr = mesh.attributes.new(key, kind, 'POINT')
        field, dtype = FIELDS[kind]
        attr.data.foreach_set(field, np.ascontiguousarray(data, dtype).ravel())
    mesh.update()
    return mesh


def _socket(sockets, name):
    for s in sockets:
        if s.name == name and s.enabled:
            return s
    raise KeyError(name)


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
    tree = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    tree.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    tree.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    link = tree.links.new
    column = {'x': 0}

    def node(kind, **props):
        n = tree.nodes.new(kind)
        for key, val in props.items():
            setattr(n, key, val)
        n.location = (column['x'], 0)
        column['x'] += 190
        return n

    def math(op, a, b=None):
        n = node("ShaderNodeMath", operation=op)
        for i, item in enumerate((a, b)):
            if item is None:
                continue
            if isinstance(item, (int, float)):
                n.inputs[i].default_value = item
            else:
                link(item, n.inputs[i])
        return n.outputs[0]

    def value(label, number):
        n = node("ShaderNodeValue", label=label)
        n.name = label
        n.outputs[0].default_value = number
        return n.outputs[0]

    def compare(op, a, b):
        n = node("FunctionNodeCompare", data_type='INT', operation=op)
        link(a, _socket(n.inputs, "A"))
        link(b, _socket(n.inputs, "B"))
        return n.outputs[0]

    def named(kind, attribute):
        n = node("GeometryNodeInputNamedAttribute", data_type=kind)
        n.inputs["Name"].default_value = attribute
        return _socket(n.outputs, "Attribute")

    inp = node("NodeGroupInput")
    now = node("GeometryNodeInputSceneTime").outputs["Frame"]
    frame = math('SUBTRACT', now, value("Start Frame", start))
    frame = math('FLOOR', math('ADD', frame, 0.001))
    frame = math('MINIMUM', math('MAXIMUM', frame, 0), frames - 1)
    first = math('MULTIPLY', frame, points)
    end = math('ADD', first, points)
    idx = node("GeometryNodeInputIndex").outputs[0]
    both = node("FunctionNodeBooleanMath", operation='AND')
    link(compare('GREATER_EQUAL', idx, first), both.inputs[0])
    link(compare('LESS_THAN', idx, end), both.inputs[1])
    keep = node("GeometryNodeSeparateGeometry", domain='POINT')
    link(inp.outputs[0], keep.inputs["Geometry"])
    link(both.outputs[0], keep.inputs["Selection"])
    current = keep.outputs["Selection"]

    ball = node("GeometryNodeMeshIcoSphere")
    ball.inputs["Radius"].default_value = 1.0
    ball.inputs["Subdivisions"].default_value = 2
    paint = node("GeometryNodeSetMaterial")
    paint.inputs["Material"].default_value = material
    link(ball.outputs["Mesh"], paint.inputs["Geometry"])

    amount = named('FLOAT', scale_attribute)
    radius = math('MULTIPLY', amount, value("Dot Size", size))
    scale = node("ShaderNodeCombineXYZ")
    link(radius, scale.inputs[0])
    link(radius, scale.inputs[1])
    put = node("GeometryNodeInstanceOnPoints")
    if stretch:
        speed = named('FLOAT', "flow_speed")
        longer = math('ADD', math('MULTIPLY', speed, stretch), 1.0)
        link(math('MULTIPLY', radius, longer), scale.inputs[2])
        align = node("FunctionNodeAlignRotationToVector", axis='Z')
        link(named('FLOAT_VECTOR', "flow_velocity"), align.inputs["Vector"])
        link(align.outputs[0], put.inputs["Rotation"])
    else:
        link(radius, scale.inputs[2])
    link(current, put.inputs["Points"])
    link(paint.outputs[0], put.inputs["Instance"])
    link(scale.outputs[0], put.inputs["Scale"])
    visible = compare_float(node, link, radius)
    link(visible, put.inputs["Selection"])

    join = node("GeometryNodeJoinGeometry")
    link(put.outputs[0], join.inputs[0])
    link(current, join.inputs[0])
    out = node("NodeGroupOutput")
    link(join.outputs[0], out.inputs[0])
    return tree


def compare_float(node, link, radius):
    n = node("FunctionNodeCompare", data_type='FLOAT', operation='GREATER_THAN')
    link(radius, _socket(n.inputs, "A"))
    _socket(n.inputs, "B").default_value = 1e-5
    return n.outputs[0]


def playback_object(scene, name, points, attributes, stretch, start, glow, show, props):
    """One object that plays back points of shape (frames, count, 3)."""
    frames, count = points.shape[:2]
    mesh = _mesh(name, points.reshape(-1, 3), attributes)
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


def _shell_material():
    mat = bpy.data.materials.get("Flow See-Through")
    if mat:
        return mat
    mat = bpy.data.materials.new("Flow See-Through")
    if not mat.node_tree:
        mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    edge = tree.nodes.new("ShaderNodeLayerWeight")
    edge.inputs["Blend"].default_value = 0.25
    dim = tree.nodes.new("ShaderNodeMath")
    dim.operation = 'MULTIPLY'
    dim.inputs[1].default_value = 0.35
    clear = tree.nodes.new("ShaderNodeBsdfTransparent")
    rim = tree.nodes.new("ShaderNodeEmission")
    rim.inputs["Color"].default_value = (0.45, 0.6, 0.8, 1)
    rim.inputs["Strength"].default_value = 0.6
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
            slot.link = 'OBJECT'
            slot.material = shell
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
