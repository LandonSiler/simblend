# SPDX-License-Identifier: GPL-3.0-or-later
"""Create the result objects: baked meshes, playback nodes and materials.

Every frame is stored in the mesh itself. A geometry nodes modifier keeps the
vertices of the current frame, so playback and rendering need no handlers and
also work where the add-on is not installed.
"""
import bpy
import numpy as np

RAMPS = {
    'ELECTRICITY': ((0.0, (0.01, 0.03, 0.25)), (0.45, (0.03, 0.35, 1.0)), (1.0, (0.35, 0.85, 1.0))),
    'CHEMICAL': ((0.0, (0.10, 0.01, 0.22)), (0.45, (0.85, 0.05, 0.45)), (1.0, (1.0, 0.75, 0.15))),
    'FLUID': ((0.0, (0.0, 0.05, 0.12)), (0.45, (0.0, 0.12, 0.55)), (1.0, (0.01, 0.22, 0.85))),
}
GLOW = {'ELECTRICITY': 2.5, 'CHEMICAL': 1.4, 'FLUID': 1.6}
CARRIER_TOP = {'ELECTRICITY': (0.45, 0.9, 1.0), 'CHEMICAL': (1.0, 0.8, 0.25),
               'FLUID': (0.35, 0.95, 1.0)}
# A filled medium would hide the carriers, so fluid dots are drawn smaller.
FIELD_SCALE = {'ELECTRICITY': 1.0, 'CHEMICAL': 1.0, 'FLUID': 0.7}
STRETCH = {'ELECTRICITY': 5.0, 'CHEMICAL': 0.0, 'FLUID': 2.0}


def _mesh(name, points, attributes):
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(points))
    mesh.vertices.foreach_set("co", np.ascontiguousarray(points, np.float32).ravel())
    for key, kind, data in attributes:
        attr = mesh.attributes.new(key, kind, 'POINT')
        field = "vector" if kind == 'FLOAT_VECTOR' else "value"
        dtype = np.int32 if kind == 'INT' else np.float32
        attr.data.foreach_set(field, np.ascontiguousarray(data, dtype).ravel())
    mesh.update()
    return mesh


def _socket(sockets, name):
    for s in sockets:
        if s.name == name and s.enabled:
            return s
    raise KeyError(name)


def _material(name, kind, attribute, glow):
    mat = bpy.data.materials.new(name)
    if not mat.node_tree:
        mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    attr = tree.nodes.new("ShaderNodeAttribute")
    attr.attribute_type = 'INSTANCER'
    attr.attribute_name = attribute
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    stops = RAMPS[kind]
    elements = ramp.color_ramp.elements
    elements[0].position, elements[0].color = stops[0][0], (*stops[0][1], 1)
    elements[1].position, elements[1].color = stops[2][0], (*stops[2][1], 1)
    mid = elements.new(stops[1][0])
    mid.color = (*stops[1][1], 1)
    emit = tree.nodes.new("ShaderNodeEmission")
    emit.inputs["Strength"].default_value = glow
    out = tree.nodes.new("ShaderNodeOutputMaterial")
    for i, node in enumerate((attr, ramp, emit, out)):
        node.location = (i * 260, 0)
    tree.links.new(attr.outputs["Fac"], ramp.inputs[0])
    tree.links.new(ramp.outputs["Color"], emit.inputs["Color"])
    tree.links.new(emit.outputs[0], out.inputs["Surface"])
    mat.diffuse_color = (*stops[1][1], 1)
    return mat


def _playback_nodes(name, points, frames, start, size, scale_attribute, stretch, material,
                    scatter=0.0):
    """Keep the current frame, then draw one small sphere per point.

    scatter shifts the drawn spheres at random so the grid does not show. The
    vertices themselves, which other tools read, stay on the grid.
    """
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
    drawn = current
    if scatter:
        rand = node("FunctionNodeRandomValue", data_type='FLOAT_VECTOR')
        _socket(rand.inputs, "Min").default_value = (-scatter,) * 3
        _socket(rand.inputs, "Max").default_value = (scatter,) * 3
        shift = node("GeometryNodeSetPosition")
        link(current, shift.inputs["Geometry"])
        link(_socket(rand.outputs, "Value"), shift.inputs["Offset"])
        drawn = shift.outputs[0]
    link(drawn, put.inputs["Points"])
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


def _result_object(name, mesh, tree, material, medium, rigid, props):
    obj = bpy.data.objects.new(name, mesh)
    mesh.materials.append(material)
    for coll in (medium.users_collection or (bpy.context.scene.collection,)):
        coll.objects.link(obj)
    obj.parent = medium
    obj.matrix_parent_inverse = medium.matrix_world.inverted() @ rigid
    mod = obj.modifiers.new("Flow Playback", 'NODES')
    mod.node_group = tree
    for key, val in props.items():
        obj[key] = val
    return obj


def create(medium, kind, result, origin, spacing, rigid, start, dot_size, carrier_size):
    """Build the field and carrier objects from a solver result."""
    frames, n = result['value'].shape
    dims = result['dims']
    cells = result['cells']
    props = {
        'flow_unit_type': kind, 'flow_frames': frames, 'flow_frame_start': start,
        'flow_dims': [int(d) for d in dims], 'flow_spacing': float(spacing),
    }

    velocity = result['velocity'] * spacing
    speed = np.linalg.norm(velocity, axis=2)
    top = max(float(np.percentile(speed[speed > 0], 99)) if (speed > 0).any() else 0.0, 1e-9)
    points = origin + spacing * cells
    linear = (cells[:, 0] * dims[1] + cells[:, 1]) * dims[2] + cells[:, 2]
    name = f"{medium.name} Flow Field"
    mesh = _mesh(name, np.tile(points, (frames, 1)), (
        ("flow_value", 'FLOAT', result['value']),
        ("flow_speed", 'FLOAT', np.minimum(speed / top, 1)),
        ("flow_velocity", 'FLOAT_VECTOR', velocity),
        ("flow_potential", 'FLOAT', np.tile(result['potential'], frames)),
        ("flow_medium", 'FLOAT', np.tile(result['medium'], frames)),
        ("flow_cell", 'INT', np.tile(linear, frames)),
    ))
    mat = _material(name, kind, "flow_value", GLOW[kind] * 0.6)
    tree = _playback_nodes(name, n, frames, start, dot_size * spacing * FIELD_SCALE[kind], "flow_value", 0, mat,
                           scatter=0.3 * spacing)
    field = _result_object(name, mesh, tree, mat, medium, rigid,
                           {**props, 'flow_kind': 'FIELD', 'flow_points': n})

    carriers = None
    m = result['carrier_pos'].shape[1]
    if m:
        name = f"{medium.name} Flow Carriers"
        vel = result['carrier_vel'] * spacing
        size = np.linalg.norm(vel, axis=2)
        cap = max(float(np.percentile(size[size > 0], 99)) if (size > 0).any() else 0.0, 1e-9)
        mesh = _mesh(name, (origin + spacing * result['carrier_pos']).reshape(-1, 3), (
            ("flow_speed", 'FLOAT', np.minimum(size / cap, 1)),
            ("flow_velocity", 'FLOAT_VECTOR', vel),
            ("flow_alive", 'FLOAT', result['carrier_alive']),
        ))
        mat = _material(name, kind, "flow_speed", GLOW[kind])
        # Slow carriers stay readable: start the ramp above its darkest colour.
        ramp = next(x for x in mat.node_tree.nodes if x.type == 'VALTORGB').color_ramp
        ramp.elements[0].color = ramp.elements[1].color
        ramp.elements[2].color = (*CARRIER_TOP[kind], 1)
        tree = _playback_nodes(name, m, frames, start, carrier_size * spacing, "flow_alive",
                               STRETCH[kind], mat)
        carriers = _result_object(name, mesh, tree, mat, medium, rigid,
                                  {**props, 'flow_kind': 'CARRIERS', 'flow_points': m})
    return field, carriers


def set_size(obj, size):
    """Change the drawn size of a result without running it again."""
    if obj is None:
        return
    scale = FIELD_SCALE.get(obj.get('flow_unit_type'), 1.0) if obj.get('flow_kind') == 'FIELD' else 1.0
    for mod in obj.modifiers:
        if mod.type == 'NODES' and mod.node_group and "Dot Size" in mod.node_group.nodes:
            node = mod.node_group.nodes["Dot Size"]
            node.outputs[0].default_value = size * obj.get('flow_spacing', 1.0) * scale


def remove_result(obj, medium):
    if obj is None or obj.parent != medium or 'flow_kind' not in obj:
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


def show_shell(medium, on):
    """Swap in a see-through material per object; the mesh keeps its own."""
    if on and 'flow_shell' not in medium:
        added = not medium.material_slots
        if added:
            medium.data.materials.append(None)
        # Remember each slot as "link|object-level material" to restore later.
        medium['flow_shell'] = [
            f"{s.link}|{s.material.name if s.link == 'OBJECT' and s.material else ''}"
            for s in medium.material_slots]
        medium['flow_shell_added'] = added
        shell = _shell_material()
        for slot in medium.material_slots:
            slot.link = 'OBJECT'
            slot.material = shell
    elif not on and 'flow_shell' in medium:
        for slot, saved in zip(medium.material_slots, list(medium['flow_shell'])):
            link, _, name = saved.partition("|")
            slot.link = 'OBJECT'
            slot.material = bpy.data.materials.get(name) if name else None
            slot.link = link
        if medium.get('flow_shell_added') and len(medium.data.materials) == 1:
            medium.data.materials.pop()
        del medium['flow_shell']
        del medium['flow_shell_added']
