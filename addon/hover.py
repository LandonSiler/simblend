# SPDX-License-Identifier: GPL-3.0-or-later
"""What the mouse points at, shared by the 3D view and the oscilloscope.

Pointing at a trace lights up its part in 3D, and pointing at a part lights up its traces.
"""
import math
import time

import bpy
import numpy as np

from . import geometry, model, pace, signals, tags
from .pace import timed

PACE = 0.03         # seconds between two looks for a part under the mouse
now = {'name': None, 'trace': None, 'where': None, 'mouse': None, 'pick': None, 'looked': 0.0, 'tick': 0.0}
_ease, _bodies, _shader = {}, {}, {}


def lit(name):
    """How far a part is lit up, from 0 to 1."""
    return _ease.get(name, 0.0)


def _goals():
    """{part: how strongly it should be lit}. The cables with the signal of a trace join in."""
    name, out = now['name'], {}
    if name is None:
        return out
    if now['where'] == 'SCOPE' and now['trace']:
        field = bpy.context.scene.flow_net.electric_field
        for other, pair in signals.of_field(field).items() if field else ():
            obj = bpy.data.objects.get(other)
            if pair[0] == now['trace'][1] and obj and obj.flow_part.role in model.TUBES:
                out[other] = 0.6
    out[name] = 1.0
    return out


def point(name, where=None, trace=None):
    """Something else is under the mouse now. trace: (channel, signal) on the oscilloscope."""
    if (name, where, trace) == (now['name'], now['where'], now['trace']):
        return
    now.update(name=name, where=where, trace=trace)
    if not bpy.app.background and not bpy.app.timers.is_registered(_animate):
        now['tick'] = time.perf_counter()
        bpy.app.timers.register(_animate)


def step(seconds):
    """Let the lights follow. Returns whether anything still changes."""
    goals, busy = _goals(), False
    for name in {*goals, *_ease}:
        goal, value = goals.get(name, 0.0), _ease.get(name, 0.0)
        value += (goal - value) * (1 - math.exp(-seconds * 14))
        if abs(goal - value) < 0.01:
            value = goal
        else:
            busy = True
        _ease[name] = value
        if not value:
            del _ease[name]
    return busy


@timed("Glow timer")
def _animate():
    from . import bench_view, schematic_view, scope
    at = time.perf_counter()
    busy = step(min(at - now['tick'], 0.1))
    now['tick'] = at
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()
    scope.redraw()
    bench_view.redraw()
    schematic_view.redraw()
    return 1 / 40 if busy else None


# ---- finding the part under the mouse

def under(context, area, region, x, y):
    """The name of the part at a place of a 3D view."""
    from bpy_extras.view3d_utils import region_2d_to_origin_3d, region_2d_to_vector_3d
    view = area.spaces.active.region_3d
    pen = tags.canvas_of(region)
    label = pen.hit(x, y) if pen and area.spaces.active.overlay.show_overlays else None
    if label:
        return label[5]
    parts = [o for o in model.parts_in(context.scene) if o.visible_get()]
    depsgraph, ui = context.evaluated_depsgraph_get(), context.preferences.system.ui_scale
    best = None
    # Cables are thin, so just beside one counts too.
    for off in ((0, 0), (5, 0), (-5, 0), (0, 5), (0, -5)):
        spot = x + off[0] * ui, y + off[1] * ui
        start, way = region_2d_to_origin_3d(region, view, spot), region_2d_to_vector_3d(region, view, spot)
        for obj in parts:
            if off != (0, 0) and obj.flow_part.role not in model.TUBES:
                continue
            inverse = obj.matrix_world.inverted_safe()
            origin, ahead = inverse @ start, inverse.to_3x3() @ way
            if not _in_box(origin, ahead, obj.bound_box):
                continue
            hit, place, _normal, _face = obj.ray_cast(origin, ahead.normalized(), depsgraph=depsgraph)
            if hit:
                far = (obj.matrix_world @ place - start).length
                if best is None or far < best[0]:
                    best = far, obj.name
        if best:
            return best[1]
    return None


def _in_box(origin, way, box):
    low, high = -math.inf, math.inf
    for k in range(3):
        a, b = min(c[k] for c in box), max(c[k] for c in box)
        if abs(way[k]) < 1e-12:
            if not a - 1e-6 <= origin[k] <= b + 1e-6:
                return False
            continue
        s, t = sorted(((a - origin[k]) / way[k], (b - origin[k]) / way[k]))
        low, high = max(low, s), min(high, t)
    return low <= high + 1e-6 and high >= 0


def _inside(region, x, y):
    return region.width > 1 and region.height > 1 and 0 <= x - region.x < region.width and 0 <= y - region.y < region.height


class FLOW_OT_hover(bpy.types.Operator):
    """Follows the mouse, so that parts and their signals can light up together"""
    bl_idname = "flow_sim.hover"
    bl_label = "Point at Parts"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        from . import bench_view, desk, nodes, scenery, schematic_view, scope, scope_view
        pace.touch()
        net, x, y = context.scene.flow_net, event.mouse_x, event.mouse_y
        area = next((a for a in context.window.screen.areas if a.x <= x < a.x + a.width and a.y <= y < a.y + a.height), None)
        region = area and next((r for r in area.regions if r.type == 'WINDOW' and _inside(r, x, y)), None)
        if region and (any(r.type != 'WINDOW' and _inside(r, x, y) for r in area.regions) or desk.covers(area, x - region.x, y - region.y)):
            region = None
        if region and area.type == 'NODE_EDITOR' and area.ui_type == bench_view.EDITOR:
            if not bench_view.now['drag']:
                bench_view.look(context, region, x - region.x, y - region.y)
            return {'PASS_THROUGH'}
        bench_view.away()
        if region and area.type == 'NODE_EDITOR' and area.ui_type == schematic_view.EDITOR:
            if not schematic_view.now['drag']:
                schematic_view.look(context, region, x - region.x, y - region.y)
            return {'PASS_THROUGH'}
        schematic_view.away()
        if region and area.type == 'NODE_EDITOR' and area.ui_type == nodes.TREE:
            scenery.touch()
        old = now['pick'], now['mouse']
        now.update(pick=None, mouse=None)
        if region and area.type == 'NODE_EDITOR' and area.ui_type == scope.EDITOR:
            now['mouse'] = region.as_pointer(), x - region.x, y - region.y
            now['pick'] = scope_view.pick(region, x - region.x, y - region.y)
            what = now['pick']
            if what and what[0] == 'TRACE':
                point(what[1][1], 'SCOPE', (what[1][0], what[1][2]))
            else:
                point(None)
            if (now['pick'], now['mouse']) != old:
                area.tag_redraw()
            return {'PASS_THROUGH'}
        if old[1]:
            scope.redraw()
        if region and area.type == 'VIEW_3D' and context.mode == 'OBJECT' and (net.electric_field and (scope.places() or bench_view.places()) or schematic_view.places()):
            if time.perf_counter() - now['looked'] > PACE:
                name = under(context, area, region, x - region.x, y - region.y)
                now['looked'] = time.perf_counter()
                point(name, 'VIEW' if name else None)
        else:
            point(None)
        return {'PASS_THROUGH'}


# ---- the light around a part

def _shine():
    if 'shine' not in _shader:
        import gpu
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('MAT4', "view")
        info.push_constant('MAT4', "turn")
        info.push_constant('VEC4', "tone")
        info.push_constant('FLOAT', "swell")
        info.vertex_in(0, 'VEC3', "pos")
        info.vertex_in(1, 'VEC3', "normal")
        between = gpu.types.GPUStageInterfaceInfo("flow_hover_between")
        between.smooth('VEC3', "side")
        between.smooth('VEC3', "ahead")
        info.vertex_out(between)
        info.fragment_out(0, 'VEC4', "result")
        info.vertex_source("""void main() {
            vec4 at = turn * vec4(pos + normal * swell, 1.0);
            side = (turn * vec4(normal, 0.0)).xyz;
            ahead = at.xyz;
            gl_Position = view * at;
        }""")
        info.fragment_source("""void main() {
            float facing = abs(dot(normalize(side), normalize(ahead)));
            float rim = pow(1.0 - facing, 1.6);
            result = vec4(mix(tone.rgb, vec3(1.0), 0.25 * rim), tone.a * (0.28 + 0.72 * rim));
        }""")
        _shader['shine'] = gpu.shader.create_from_info(info)
    return _shader['shine']


def _body(obj):
    """The surface of a part for the graphics card. It is only made again when the mesh changed."""
    from gpu_extras.batch import batch_for_shader
    shape = geometry.shape_of(obj, bpy.context.evaluated_depsgraph_get())
    if _bodies.get(obj.name, (None,))[0] != shape.key:
        mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
        try:
            mesh.calc_loop_triangles()
            spots, normals = np.empty(len(mesh.vertices) * 3, 'f'), np.empty(len(mesh.vertices) * 3, 'f')
            faces = np.empty(len(mesh.loop_triangles) * 3, 'i')
            mesh.vertices.foreach_get("co", spots)
            mesh.vertices.foreach_get("normal", normals)
            mesh.loop_triangles.foreach_get("vertices", faces)
        finally:
            obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh_clear()
        spots = spots.reshape(-1, 3)
        batch = batch_for_shader(_shine(), 'TRIS', {"pos": spots, "normal": normals.reshape(-1, 3)},
                                 indices=faces.reshape(-1, 3))
        if len(_bodies) > 60:
            _bodies.clear()
        _bodies[obj.name] = shape.key, batch, float(np.ptp(spots, axis=0).max(initial=0))
    return _bodies[obj.name][1:]


@timed("Glow in 3D")
def draw():
    """Light up what the mouse points at, over a 3D view."""
    context = bpy.context
    if not _ease or not context.space_data.overlay.show_overlays:
        return
    import gpu
    field = context.scene.flow_net.electric_field
    found = signals.of_field(field) if field else {}
    view = context.region_data
    shader = _shine()
    gpu.state.depth_mask_set(False)
    gpu.state.face_culling_set('BACK')
    for name, k in _ease.items():
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != 'MESH' or not obj.visible_get():
            continue
        try:
            batch, size = _body(obj)
        except ValueError:
            continue        # a mesh without faces
        signal = now['trace'][1] if now['trace'] else found.get(name, (0, 0))[1]
        tone = signals.tone(signal)
        if obj.flow_part.role == 'MCU':     # a large part, whose pins all have signals of their own
            tone, k = (0.16, 0.68, 0.92), 0.35 * k
        shader.bind()
        shader.uniform_float("view", view.window_matrix)
        shader.uniform_float("turn", view.view_matrix @ obj.matrix_world)
        # Once through everything in front of it, then brighter where it is in plain sight
        for test, swell, strong in (('NONE', 0.05, 0.4), ('LESS_EQUAL', 0.02, 0.75), ('LESS_EQUAL', 0.06, 0.35)):
            gpu.state.depth_test_set(test)
            gpu.state.blend_set('ALPHA')
            thick = min(size, 4 * float(min(d for d in obj.dimensions if d > 0) if any(obj.dimensions) else size))
            shader.uniform_float("swell", swell * thick * k)
            shader.uniform_float("tone", (*tone, strong * k))
            batch.draw(shader)
    gpu.state.face_culling_set('NONE')
    gpu.state.depth_test_set('NONE')
    gpu.state.blend_set('NONE')


CLASSES = (FLOW_OT_hover,)
_keys, _handle = [], None


def start():
    global _handle
    if not bpy.app.background:
        _handle = bpy.types.SpaceView3D.draw_handler_add(draw, (), 'WINDOW', 'POST_VIEW')
    keys = bpy.context.window_manager.keyconfigs.addon
    if keys:
        table = keys.keymaps.new(name="Window", space_type='EMPTY')
        _keys.append((table, table.keymap_items.new(FLOW_OT_hover.bl_idname, 'MOUSEMOVE', 'ANY', any=True)))


def stop():
    global _handle
    for table, item in _keys:
        table.keymap_items.remove(item)
    _keys.clear()
    if bpy.app.timers.is_registered(_animate):
        bpy.app.timers.unregister(_animate)
    if _handle:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
    now.update(name=None, trace=None, where=None, mouse=None, pick=None)
    for store in (_ease, _bodies, _shader):
        store.clear()
