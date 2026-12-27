# SPDX-License-Identifier: GPL-3.0-or-later
"""Turns a per-point value into display objects inside a mesh."""

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

from . import field

DOT_NODES = "Entropy Dots"
DOT_MATERIAL = "Entropy Dots"
SHEET_MATERIAL = "Entropy Slice"
SHELL_MATERIAL = "Entropy Shell"
COLORS = "Entropy Colors"
SHEET_SAMPLES = 128
AXES = {'X': 0, 'Y': 1, 'Z': 2}

RAY_FLAGS = ("visible_camera", "visible_diffuse", "visible_glossy",
             "visible_transmission", "visible_volume_scatter", "visible_shadow")

# Color scale: dark violet, purple, red, orange, pale yellow (linear values).
RAMP = (
    (0.0, (0.010, 0.006, 0.045, 1.0)),
    (0.3, (0.130, 0.010, 0.190, 1.0)),
    (0.55, (0.560, 0.030, 0.090, 1.0)),
    (0.8, (0.960, 0.260, 0.012, 1.0)),
    (1.0, (0.985, 0.900, 0.400, 1.0)),
)

_cache = {}   # object session id -> computed grid data, never saved


class ViewError(Exception):
    """A problem to show to the user in the panel."""


# --- region inside the object ----------------------------------------------

class Region:
    """A grid of cells covering the inside of a closed mesh."""

    def __init__(self, bvh, low, high, resolution):
        self.bvh = bvh
        self.low, self.high = low, high
        size = high - low
        longest = float(size.max())
        if longest <= 0.0:
            raise ViewError("The object has no size")
        self.cell = longest / resolution
        self.shape = tuple(int(n) for n in np.maximum(np.ceil(size / self.cell - 1e-4), 1))
        self.origin = (low + high) / 2.0 - np.array(self.shape) * self.cell / 2.0
        self.h = 1.0 / resolution
        self.mask = self._fill()
        if self.mask.sum() < 8:
            raise ViewError("No inside found. Use a closed mesh with some thickness")
        self.index = np.nonzero(self.mask)
        self.points = self.origin + (np.stack(self.index, axis=1) + 0.5) * self.cell
        self.point_depth = np.array([bvh.find_nearest(p)[3] for p in self.points])

    def _fill(self):
        votes = np.zeros(self.shape, dtype=np.int8)
        for axis in range(3):
            p, q = [a for a in range(3) if a != axis]
            along = self.origin[axis] + (np.arange(self.shape[axis]) + 0.5) * self.cell
            for i in range(self.shape[p]):
                for j in range(self.shape[q]):
                    start = np.empty(3)
                    # The small offset keeps rays from running along edges.
                    start[p] = self.origin[p] + (i + 0.5017) * self.cell
                    start[q] = self.origin[q] + (j + 0.4979) * self.cell
                    start[axis] = self.low[axis] - self.cell
                    line = [0, 0, 0]
                    line[axis], line[p], line[q] = slice(None), i, j
                    votes[tuple(line)] += self.inside_along(start, axis, along)
        return votes >= 2

    def inside_along(self, start, axis, positions):
        """True for each position on an axis-aligned ray that is inside."""
        direction = Vector((0.0, 0.0, 0.0))
        direction[axis] = 1.0
        reach = float(self.high[axis] - self.low[axis]) + 4.0 * self.cell
        step = self.cell * 1e-3
        at = Vector(start)
        hits = []
        while len(hits) < 256:
            hit, _normal, _face, _distance = self.bvh.ray_cast(at, direction, reach)
            if hit is None:
                break
            hits.append(hit[axis])
            at[axis] = hit[axis] + step
        if len(hits) % 2:
            return np.zeros(len(positions), dtype=bool)
        return np.searchsorted(np.array(hits), positions) % 2 == 1


def _get_region(obj, depsgraph, resolution, entry):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        if mesh is None or not mesh.polygons:
            raise ViewError("Pick a mesh object that has faces")
        co = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
        mesh.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3).astype(np.float64)
        low, high = co.min(axis=0), co.max(axis=0)
        key = (resolution, len(co), len(mesh.polygons),
               tuple(np.round(np.concatenate((low, high)), 5)))
        if entry.get("region_key") != key:
            faces = [tuple(p.vertices) for p in mesh.polygons]
            bvh = BVHTree.FromPolygons([tuple(v) for v in co], faces)
            entry.clear()
            entry["region"] = Region(bvh, low, high, resolution)
            entry["region_key"] = key
    finally:
        evaluated.to_mesh_clear()
    return entry["region"]


# --- reading the input -----------------------------------------------------

def _source_geometry(source, depsgraph):
    data = source.evaluated_get(depsgraph).data
    if not isinstance(data, (bpy.types.Mesh, bpy.types.PointCloud)):
        raise ViewError("The source must be a mesh or a point cloud")
    return data


def attribute_names(source, depsgraph):
    """Float attributes stored per point on the evaluated source."""
    try:
        data = _source_geometry(source, depsgraph)
    except ViewError:
        return []
    return [a.name for a in data.attributes
            if a.domain == 'POINT' and a.data_type == 'FLOAT']


def find_flow_result(obj):
    """The result object that the flow add-on parents to a medium, if any."""
    return next((c for c in obj.children if c.get("flow_kind") == "FIELD"), None)


def _baked_frame(source, frame):
    """The slice of points for one frame of a baked flow result, or None.

    The flow add-on stores every frame in the original mesh and lets a modifier
    keep one. Reading the original works even if the result is hidden.
    """
    points, frames = source.get("flow_points"), source.get("flow_frames")
    if source.type != 'MESH' or not points or not frames:
        return None
    if len(source.data.vertices) != points * frames:
        return None
    step = min(max(frame - source.get("flow_frame_start", 1), 0), frames - 1)
    return slice(step * points, (step + 1) * points)


def _is_hidden(source, depsgraph):
    if depsgraph.mode == 'RENDER':
        return source.hide_render
    return source.hide_viewport or not source.visible_get()


def read_attribute(source, name, depsgraph):
    """Positions (local to the source) and values of a float point attribute."""
    part = _baked_frame(source, depsgraph.scene.frame_current)
    if part is not None:
        data = source.data
    else:
        # Blender skips the modifiers of hidden objects, so their values
        # would be wrong without any warning.
        if source.modifiers and _is_hidden(source, depsgraph):
            raise ViewError(f'Unhide "{source.name}" so that its values can be read')
        data = _source_geometry(source, depsgraph)
    attribute = data.attributes.get(name)
    if attribute is None:
        raise ViewError(f'"{source.name}" has no attribute "{name}"')
    if attribute.domain != 'POINT' or attribute.data_type != 'FLOAT':
        raise ViewError(f'"{name}" must be a float stored on points')
    count = len(attribute.data)
    if count == 0:
        raise ViewError(f'"{source.name}" has no points on this frame')
    values = np.empty(count, dtype=np.float32)
    attribute.data.foreach_get("value", values)
    position = np.empty(count * 3, dtype=np.float32)
    data.attributes["position"].data.foreach_get("vector", position)
    position = position.reshape(-1, 3)
    if part is not None:
        position, values = position[part], values[part]
    return position, np.nan_to_num(values)


def _spread_to_cells(points, values, region, entry):
    """Fill every cell from the four nearest source points."""
    stamp = entry.get("source_points")
    if stamp is None or stamp.shape != points.shape or not np.allclose(stamp, points, atol=1e-6):
        tree = KDTree(len(points))
        for i, p in enumerate(points):
            tree.insert(p, i)
        tree.balance()
        near = min(4, len(points))
        index = np.empty((len(region.points), near), dtype=np.int64)
        distance = np.empty((len(region.points), near))
        for row, p in enumerate(region.points):
            for col, (_co, i, d) in enumerate(tree.find_n(p, near)):
                index[row, col] = i
                distance[row, col] = d
        weight = 1.0 / (distance ** 2 + (0.05 * region.cell) ** 2)
        entry["source_index"] = index
        entry["source_weight"] = weight / weight.sum(axis=1, keepdims=True)
        entry["source_points"] = points.copy()
    return (values[entry["source_index"]] * entry["source_weight"]).sum(axis=1)


def _fraction(obj, settings, region, scene, depsgraph, entry):
    """The input as a 0 to 1 fraction in every cell."""
    if settings.source_type == 'SAMPLE':
        key = (settings.sample_start, round(settings.diffusion, 6), round(settings.stirring, 6))
        if entry.get("sample_key") != key:
            entry["sample"] = field.SampleField(
                region.mask, region.h, settings.sample_start,
                settings.diffusion, settings.stirring)
            entry["sample_key"] = key
        step = scene.frame_current - settings.start_frame
        return entry["sample"].at(step).astype(np.float64)

    source = settings.source_object or obj
    points, values = read_attribute(source, settings.attribute, depsgraph)
    if source != obj:
        to_local = (obj.evaluated_get(depsgraph).matrix_world.inverted_safe()
                    @ source.evaluated_get(depsgraph).matrix_world)
        m = np.array(to_local)
        points = (points @ m[:3, :3].T + m[:3, 3]).astype(np.float32)
    span = settings.value_max - settings.value_min
    if abs(span) < 1e-12:
        raise ViewError("Value min and max are the same")
    c = np.zeros(region.shape)
    c[region.index] = (_spread_to_cells(points, values, region, entry) - settings.value_min) / span
    return np.clip(c, 0.0, 1.0)


# --- node setups -----------------------------------------------------------

def _colors_group():
    group = bpy.data.node_groups.get(COLORS)
    if group:
        return group
    group = bpy.data.node_groups.new(COLORS, 'ShaderNodeTree')
    group.interface.new_socket("Entropy", in_out='INPUT', socket_type='NodeSocketFloat')
    group.interface.new_socket("Color", in_out='OUTPUT', socket_type='NodeSocketColor')
    start = group.nodes.new('NodeGroupInput')
    ramp = group.nodes.new('ShaderNodeValToRGB')
    ramp.name = "Scale"
    end = group.nodes.new('NodeGroupOutput')
    start.location.x, end.location.x = -200, 300
    elements = ramp.color_ramp.elements
    while len(elements) < len(RAMP):
        elements.new(0.5)
    for element, (position, color) in zip(elements, RAMP):
        element.position = position
        element.color = color
    group.links.new(start.outputs[0], ramp.inputs[0])
    group.links.new(ramp.outputs[0], end.inputs[0])
    return group


def color_ramp_node():
    group = bpy.data.node_groups.get(COLORS)
    return group.nodes.get("Scale") if group else None


def _new_material(name):
    """An existing material, or a new empty one plus its tree and output."""
    material = bpy.data.materials.get(name)
    if material:
        return material, None, None
    material = bpy.data.materials.new(name)
    if material.node_tree is None:
        material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    output = tree.nodes.new('ShaderNodeOutputMaterial')
    output.location.x = 700
    return material, tree, output


def _color_emission(tree, attribute_type):
    attribute = tree.nodes.new('ShaderNodeAttribute')
    attribute.attribute_type = attribute_type
    attribute.attribute_name = "entropy"
    attribute.location.x = -300
    colors = tree.nodes.new('ShaderNodeGroup')
    colors.node_tree = _colors_group()
    colors.location.x = -80
    emission = tree.nodes.new('ShaderNodeEmission')
    emission.location.x = 200
    tree.links.new(attribute.outputs['Fac'], colors.inputs[0])
    tree.links.new(colors.outputs[0], emission.inputs['Color'])
    return emission


def _dot_material():
    material, tree, output = _new_material(DOT_MATERIAL)
    if tree:
        emission = _color_emission(tree, 'INSTANCER')
        # Darker rims give the dots a round look without needing lights.
        facing = tree.nodes.new('ShaderNodeLayerWeight')
        facing.location = (-300, -250)
        shade = tree.nodes.new('ShaderNodeMapRange')
        shade.location = (-80, -250)
        shade.inputs['To Min'].default_value = 1.0
        shade.inputs['To Max'].default_value = 0.25
        tree.links.new(facing.outputs['Facing'], shade.inputs['Value'])
        tree.links.new(shade.outputs['Result'], emission.inputs['Strength'])
        tree.links.new(emission.outputs[0], output.inputs['Surface'])
    return material


def _sheet_material():
    material, tree, output = _new_material(SHEET_MATERIAL)
    if tree:
        emission = _color_emission(tree, 'GEOMETRY')
        depth = tree.nodes.new('ShaderNodeAttribute')
        depth.attribute_name = "depth"
        depth.location = (-300, -250)
        inside = tree.nodes.new('ShaderNodeMath')
        inside.operation = 'GREATER_THAN'
        inside.inputs[1].default_value = 0.0
        inside.location = (-80, -250)
        clear = tree.nodes.new('ShaderNodeBsdfTransparent')
        clear.location = (200, -200)
        mix = tree.nodes.new('ShaderNodeMixShader')
        mix.location.x = 450
        tree.links.new(depth.outputs['Fac'], inside.inputs[0])
        tree.links.new(inside.outputs[0], mix.inputs[0])
        tree.links.new(clear.outputs[0], mix.inputs[1])
        tree.links.new(emission.outputs[0], mix.inputs[2])
        tree.links.new(mix.outputs[0], output.inputs['Surface'])
    return material


def _shell_material():
    material, tree, output = _new_material(SHELL_MATERIAL)
    if tree:
        facing = tree.nodes.new('ShaderNodeLayerWeight')
        facing.inputs['Blend'].default_value = 0.12
        facing.location = (-100, 200)
        clear = tree.nodes.new('ShaderNodeBsdfTransparent')
        clear.location = (200, 0)
        rim = tree.nodes.new('ShaderNodeEmission')
        rim.inputs['Color'].default_value = (0.45, 0.65, 0.9, 1.0)
        rim.inputs['Strength'].default_value = 0.6
        rim.location = (200, -150)
        mix = tree.nodes.new('ShaderNodeMixShader')
        mix.location.x = 450
        tree.links.new(facing.outputs['Facing'], mix.inputs[0])
        tree.links.new(clear.outputs[0], mix.inputs[1])
        tree.links.new(rim.outputs[0], mix.inputs[2])
        tree.links.new(mix.outputs[0], output.inputs['Surface'])
        material.surface_render_method = 'BLENDED'
        material.use_transparency_overlap = False
        material.diffuse_color = (0.45, 0.65, 0.9, 0.15)
    return material


def _dot_nodes():
    group = bpy.data.node_groups.get(DOT_NODES)
    if group:
        return group
    group = bpy.data.node_groups.new(DOT_NODES, 'GeometryNodeTree')
    group.is_modifier = True
    group.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    group.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    nodes, links = group.nodes, group.links
    start = nodes.new('NodeGroupInput')
    end = nodes.new('NodeGroupOutput')
    radius = nodes.new('GeometryNodeInputNamedAttribute')
    radius.data_type = 'FLOAT'
    radius.inputs['Name'].default_value = "radius"
    radius_out = next(s for s in radius.outputs if s.enabled and s.name == 'Attribute')
    visible = nodes.new('ShaderNodeMath')
    visible.operation = 'GREATER_THAN'
    visible.inputs[1].default_value = 0.0
    ball = nodes.new('GeometryNodeMeshIcoSphere')
    ball.inputs['Radius'].default_value = 1.0
    ball.inputs['Subdivisions'].default_value = 2
    smooth = nodes.new('GeometryNodeSetShadeSmooth')
    paint = nodes.new('GeometryNodeSetMaterial')
    paint.inputs['Material'].default_value = _dot_material()
    instance = nodes.new('GeometryNodeInstanceOnPoints')
    for node, spot in ((start, (0, 200)), (radius, (-200, -100)), (visible, (0, 0)),
                       (ball, (-400, -300)), (smooth, (-200, -300)), (paint, (0, -300)),
                       (instance, (250, 100)), (end, (450, 100))):
        node.location = spot
    links.new(start.outputs[0], instance.inputs['Points'])
    links.new(radius_out, visible.inputs[0])
    links.new(visible.outputs[0], instance.inputs['Selection'])
    links.new(radius_out, instance.inputs['Scale'])
    links.new(ball.outputs['Mesh'], smooth.inputs[0])
    links.new(smooth.outputs[0], paint.inputs['Geometry'])
    links.new(paint.outputs[0], instance.inputs['Instance'])
    links.new(instance.outputs[0], end.inputs[0])
    return group


# --- display objects -------------------------------------------------------

def _display_object(obj, suffix, material):
    mesh = bpy.data.meshes.new(f"{obj.name} {suffix}")
    mesh.materials.append(material)
    child = bpy.data.objects.new(mesh.name, mesh)
    child.parent = obj
    child.hide_select = True
    for collection in obj.users_collection:
        collection.objects.link(child)
    return child


def attach(obj, depsgraph):
    """Create the display objects and make the original see-through."""
    settings = obj.entropy_view
    evaluated = obj.evaluated_get(depsgraph)
    if obj.type != 'MESH' or not evaluated.data.polygons:
        raise ViewError("Pick a mesh object that has faces")
    settings.old_display = obj.display_type
    settings.old_rays = "".join("1" if getattr(obj, f) else "0" for f in RAY_FLAGS)
    settings.dots = _display_object(obj, "Entropy Dots", _dot_material())
    modifier = settings.dots.modifiers.new("Entropy Dots", 'NODES')
    modifier.node_group = _dot_nodes()
    settings.sheet = _display_object(obj, "Entropy Slice", _sheet_material())
    shell_mesh = bpy.data.meshes.new_from_object(evaluated, depsgraph=depsgraph)
    settings.shell = _display_object(obj, "Entropy Shell", _shell_material())
    empty = settings.shell.data
    shell_mesh.name = empty.name
    shell_mesh.materials.clear()
    shell_mesh.materials.append(_shell_material())
    settings.shell.data = shell_mesh
    bpy.data.meshes.remove(empty)
    obj.display_type = 'BOUNDS'
    # Hidden from the camera rather than disabled, so that Blender keeps
    # evaluating its modifiers and attributes during a render.
    for flag in RAY_FLAGS:
        setattr(obj, flag, False)
    settings.enabled = True


def detach(obj):
    """Remove the display objects and restore how the original looked."""
    settings = obj.entropy_view
    for child in (settings.dots, settings.sheet, settings.shell):
        if child:
            mesh = child.data
            bpy.data.objects.remove(child)
            if mesh and mesh.users == 0:
                bpy.data.meshes.remove(mesh)
    obj.display_type = settings.old_display or 'TEXTURED'
    for flag, value in zip(RAY_FLAGS, settings.old_rays or "1" * len(RAY_FLAGS)):
        setattr(obj, flag, value == "1")
    settings.enabled = False
    _cache.pop(obj.session_uid, None)


def forget(obj=None):
    if obj is None:
        _cache.clear()
    else:
        _cache.pop(obj.session_uid, None)


def _write_float(mesh, name, values):
    attribute = mesh.attributes.get(name)
    if attribute is None:
        attribute = mesh.attributes.new(name, 'FLOAT', 'POINT')
    attribute.data.foreach_set("value", np.asarray(values, dtype=np.float32))


def _update_dots(settings, region, shown):
    mesh = settings.dots.data
    if len(mesh.vertices) != len(region.points):
        mesh.clear_geometry()
        mesh.vertices.add(len(region.points))
    mesh.vertices.foreach_set("co", region.points.astype(np.float32).ravel())
    level = shown[region.index]
    radius = settings.dot_size * 0.5 * region.cell * (0.35 + 0.65 * level)
    radius = np.minimum(radius, region.point_depth * 0.9)   # stay inside the surface
    axis, cut = _cut(settings, region)
    side = region.points[:, axis] - cut
    if settings.flip:
        side = -side
    hidden = (side < 0.0) if settings.show_sheet else np.zeros(len(level), dtype=bool)
    hidden |= level < settings.threshold
    _write_float(mesh, "entropy", level)
    _write_float(mesh, "radius", np.where(hidden, 0.0, radius))
    mesh.update_tag()


def _cut(settings, region):
    axis = AXES[settings.slice_axis]
    low, high = region.low[axis], region.high[axis]
    position = min(max(settings.slice_position, 0.001), 0.999)
    return axis, float(low + (high - low) * position)


def _update_sheet(settings, region, shown, entry):
    mesh = settings.sheet.data
    axis, cut = _cut(settings, region)
    key = (axis, round(cut, 7))
    if entry.get("sheet_key") != key or len(mesh.vertices) != SHEET_SAMPLES ** 2:
        _build_sheet(mesh, region, axis, cut, entry)
        entry["sheet_key"] = key
    smooth = field.extend_outside(shown, region.mask)
    _write_float(mesh, "entropy", field.sample_trilinear(smooth, entry["sheet_coords"]))
    mesh.update_tag()


def _build_sheet(mesh, region, axis, cut, entry):
    p, q = [a for a in range(3) if a != axis]
    n = SHEET_SAMPLES
    margin = region.cell * 0.25
    gp = np.linspace(region.low[p] - margin, region.high[p] + margin, n)
    gq = np.linspace(region.low[q] - margin, region.high[q] + margin, n)
    points = np.empty((n, n, 3))
    points[:, :, axis] = cut
    points[:, :, p] = gp[:, None]
    points[:, :, q] = gq[None, :]
    inside = np.zeros((n, n), dtype=bool)
    for i in range(n):
        start = points[i, 0].copy()
        start[q] = region.low[q] - region.cell
        start[axis] += region.cell * 1.3e-3
        inside[i] = region.inside_along(start, q, gq)
    flat = points.reshape(-1, 3)
    distance = np.array([region.bvh.find_nearest(co)[3] for co in flat])
    depth = np.where(inside.ravel(), distance, -distance)

    # Quads that lie fully outside are never seen, so leave them out.
    corner = np.arange(n * n).reshape(n, n)
    quads = np.stack((corner[:-1, :-1], corner[1:, :-1], corner[1:, 1:], corner[:-1, 1:]),
                     axis=-1).reshape(-1, 4)
    quads = quads[(depth[quads] > 0.0).any(axis=1)]
    mesh.clear_geometry()
    mesh.vertices.add(len(flat))
    mesh.vertices.foreach_set("co", flat.astype(np.float32).ravel())
    mesh.loops.add(quads.size)
    mesh.loops.foreach_set("vertex_index", quads.astype(np.int32).ravel())
    mesh.polygons.add(len(quads))
    mesh.polygons.foreach_set("loop_start", np.arange(0, quads.size, 4, dtype=np.int32))
    mesh.update(calc_edges=True)
    _write_float(mesh, "depth", depth)
    entry["sheet_coords"] = (flat - region.origin) / region.cell - 0.5


# --- refresh ---------------------------------------------------------------

def refresh(obj, scene, depsgraph):
    """Recompute entropy for the current frame and update the display."""
    settings = obj.entropy_view
    if not settings.enabled:
        return
    settings.message = ""
    try:
        if not (settings.dots and settings.sheet and settings.shell):
            raise ViewError("Display objects are missing. Remove the view and add it again")
        entry = _cache.setdefault(obj.session_uid, {})
        region = _get_region(obj, depsgraph, settings.resolution, entry)
        c = _fraction(obj, settings, region, scene, depsgraph, entry)
        if settings.measure == 'MIXING':
            raw = field.mixing_entropy(c)
            shown = raw
        elif settings.measure == 'PRODUCTION':
            raw = field.entropy_production(c, region.mask, region.h)
            shown = 1.0 - np.exp(-raw * settings.gain / 100.0)
        else:
            raw = c
            shown = c
        _update_dots(settings, region, shown)
        _update_sheet(settings, region, shown, entry)
        settings.average = float(raw[region.mask].mean())
        settings.mixed = field.mixed_fraction(c, region.mask) * 100.0
    except ViewError as error:
        settings.message = str(error)
    for child, show in ((settings.dots, settings.show_dots),
                        (settings.sheet, settings.show_sheet),
                        (settings.shell, settings.show_shell)):
        if child:
            show = show and not settings.message
            child.hide_viewport = not show
            child.hide_render = not show
