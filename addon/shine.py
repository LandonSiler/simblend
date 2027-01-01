# SPDX-License-Identifier: GPL-3.0-or-later
"""Real lights for the parts that shine. Each LED and lamp gets a Blender light whose strength follows the simulation.

How much light, in lumens
- LED: in step with its current. The amount for each amp comes from data sheets of common 5 mm LEDs at 20 mA: typical candela and the angle at which
  half of it is left, summed over the beam (a beam that falls off like a power of the cosine). Cree C503B-RCN, ACN, GCN, BCN (30 degrees) and
  C513A-WSN cool white (55 degrees).
- Lamp with a filament: rated lumens for its watts from measured lamps (No. 47 miniature lamp, and the lamps of 7 to 150 W in the lighting handbook
  of the Lighting Research Center). Light goes with volts to the power of 3.4, so with watts to the power of 1.7, as lamp makers and Fink and
  Beaty's handbook give it. Its color follows the temperature of the filament, volts to the power of 0.42.

Blender lights are set in radiant watts: 179 lumens of white light make one watt, as in the lighting program Radiance.
"""
import math

import bpy
import numpy as np
from bpy.app.handlers import persistent
from mathutils import Vector

from . import bench, clock, display, pace

WHITE = 179.0           # lumens in a watt of white light
WEIGHT = (0.2126, 0.7152, 0.0722)      # how bright red, green and blue look
# color: (typical candela at 20 mA, degrees between the two sides where half of it is left, linear color of the light)
SHEETS = {'RED': (6.6, 30, (1.0, 0.012, 0.0)), 'YELLOW': (6.8, 30, (1.0, 0.36, 0.0)), 'GREEN': (20.0, 30, (0.01, 1.0, 0.09)),
          'BLUE': (4.8, 30, (0.0, 0.09, 1.0)), 'WHITE': (4.0, 55, (0.9, 0.96, 1.0))}
# rated watts and lumens of lamps with a filament
FILAMENT = ((0.945, 6.53), (7.0, 45.0), (40.0, 482.0), (60.0, 880.0), (75.0, 1205.0), (100.0, 1750.0), (150.0, 2850.0))
BENCH = bench.STEP / 0.00254            # how much larger the breadboard is than a real one
KINDS = {'LIGHT', 'GLOW'}
_known = {'marks': {}, 'mates': {}, 'said': {}}


# ---- how much light

def _beam(candela, angle):
    """Lumens of a round beam."""
    power = math.log(0.5) / math.log(math.cos(math.radians(angle / 2)))
    return 2 * math.pi * candela / (power + 1)


PER_AMP = {key: _beam(cd, angle) / 0.02 for key, (cd, angle, _color) in SHEETS.items()}


def rated(watts):
    """Lumens of a lamp with a filament at its rated volts."""
    w, lm = zip(*FILAMENT)
    each = np.interp(math.log(max(watts, 1e-6)), np.log(w), np.array(lm) / np.array(w))
    return float(each) * watts


def is_lamp(obj):
    p = obj.flow_part
    if p.role != 'LOAD' or p.shines == 'OFF':
        return False
    return p.shines == 'ON' or obj.flow_bench.kind == 'LAMP' or not obj.flow_bench.kind and obj.type == 'MESH' and obj.data.get('flow_model') == 'LAMP'


def shines(obj):
    return obj.flow_part.role == 'LED' or is_lamp(obj)


def lumens(obj, row):
    """The light that a part gives now. row: its values at a frame."""
    p = obj.flow_part
    if p.role == 'LED':
        amps = max(row['flow'], 0.0)
        return PER_AMP[p.led_color] * amps * p.led_count if amps > 1e-7 else 0.0
    share = max(row['watts'], 0.0) / max(p.watts, 1e-9)
    return rated(p.watts) * share ** 1.7 if share > 1e-4 else 0.0


def full(obj):
    """The light that it gives as its maker rates it."""
    p = obj.flow_part
    return PER_AMP[p.led_color] * p.led_amps * p.led_count if p.role == 'LED' else rated(p.watts)


def _hot(kelvin):
    """Linear color of something that glows at this temperature, with its brightest part at 1. Fit of the black body curve by Kim and others."""
    t = min(max(kelvin, 1000.0), 4000.0)
    fit = max(t, 1667.0)
    x = -0.2661239e9 / fit ** 3 - 0.2343589e6 / fit ** 2 + 0.8776956e3 / fit + 0.179910
    y = -1.1063814 * x ** 3 - 1.34811020 * x ** 2 + 2.18555832 * x - 0.20219683 if fit <= 2222 else \
        -0.9549476 * x ** 3 - 1.37418593 * x ** 2 + 2.09137015 * x - 0.16748867
    big_x, big_z = x / y, (1 - x - y) / y
    rgb = np.array((3.2406 * big_x - 1.5372 - 0.4986 * big_z, -0.9689 * big_x + 1.8758 + 0.0415 * big_z, 0.0557 * big_x - 0.2040 + 1.0570 * big_z))
    rgb = np.clip(rgb, 0.0, None) / rgb.max()
    if t < fit:         # redder than the fit reaches
        rgb[1:] *= (t - 700) / (fit - 700)
    return tuple(float(v) for v in rgb)


def color(obj, row):
    p = obj.flow_part
    if p.role == 'LED':
        return SHEETS[p.led_color][2]
    share = max(row['watts'], 0.0) / max(p.watts, 1e-9)
    return _hot(2750.0 * max(share, 1e-6) ** 0.21)


def _larger(scene, obj):
    """Blender units in one meter, as the model shows it. A model that is larger than the real thing also has more room to light."""
    unit = scene.unit_settings.scale_length or 1.0
    if scene.flow_net.light_size == 'TRUE':
        return 1 / unit
    size = obj.matrix_world.median_scale
    if obj.flow_bench.kind:
        return BENCH * size
    p = obj.flow_part
    real = 0.0087 if p.role == 'LED' else 0.11 if p.watts >= 15 else 0.03
    return max(max(obj.dimensions) / real, 1 / unit)


def watts(scene, obj, flux, tone):
    """What Blender's light is set to."""
    look = sum(a * b for a, b in zip(tone, WEIGHT))
    return flux / WHITE / look * _larger(scene, obj) ** 2 * scene.flow_net.light_gain


# ---- the lights

def _mark(scene, obj):
    """Changes when its light has to be made anew."""
    return obj.data.name, len(obj.data.vertices), scene.flow_net.light_shadows


def _bulb(obj):
    """(points, faces) of the part of the model that shines, or none for a model without one."""
    mesh = obj.data
    lit = {k for k, m in enumerate(mesh.materials) if m and m.name.startswith(("Flow Bulb", "Flow Lens"))}
    faces = [tuple(p.vertices) for p in mesh.polygons if p.material_index in lit]
    used = sorted({v for f in faces for v in f})
    at = {v: k for k, v in enumerate(used)}
    return np.array([mesh.vertices[v].co for v in used]).reshape(-1, 3), [tuple(at[v] for v in f) for f in faces]


def _material():
    """The shine of a bulb. The color of the object says how it looks, and its last number how strong it is."""
    mat = bpy.data.materials.get("Flow Shine")
    if mat:
        return mat
    mat = bpy.data.materials.new("Flow Shine")
    if not mat.node_tree:
        mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    new, link = (lambda kind: tree.nodes.new(kind)), tree.links.new
    info, edge, core, tone, strong, glow, clear, mix, out = (new(k) for k in (
        "ShaderNodeObjectInfo", "ShaderNodeLayerWeight", "ShaderNodeMath", "ShaderNodeMix", "ShaderNodeMath", "ShaderNodeEmission",
        "ShaderNodeBsdfTransparent", "ShaderNodeMixShader", "ShaderNodeOutputMaterial"))
    edge.inputs["Blend"].default_value = 0.35
    core.operation = 'MULTIPLY_ADD'
    link(edge.outputs["Facing"], core.inputs[0])
    core.inputs[1].default_value, core.inputs[2].default_value = 0.3, 0.9
    core.use_clamp = True
    tone.data_type = 'RGBA'
    link(core.outputs[0], tone.inputs[0])
    sockets = [s for s in tone.inputs if s.type == 'RGBA']
    sockets[0].default_value = (1, 1, 1, 1)         # the middle is so bright that it looks white
    link(info.outputs["Color"], sockets[1])
    link(next(s for s in tone.outputs if s.type == 'RGBA'), glow.inputs["Color"])
    strong.operation = 'MULTIPLY'
    link(info.outputs["Alpha"], strong.inputs[0])
    strong.inputs[1].default_value = 1.8
    link(strong.outputs[0], glow.inputs["Strength"])
    link(info.outputs["Alpha"], mix.inputs[0])
    link(clear.outputs[0], mix.inputs[1])
    link(glow.outputs[0], mix.inputs[2])
    link(mix.outputs[0], out.inputs["Surface"])
    for i, node in enumerate((info, edge, core, tone, strong, glow, clear, mix, out)):
        node.location = (i * 190, 0)
    mat.surface_render_method = 'BLENDED'
    return mat


def _add(scene, obj, data, kind, place):
    new = bpy.data.objects.new(data.name, data)
    new['flow_kind'] = kind
    data['flow_kind'] = kind
    (obj.users_collection[0] if obj.users_collection else scene.collection).objects.link(new)
    new.parent, new.location = obj, place
    new.hide_select = True
    return new


def _make(scene, obj):
    """The light of a part, and the skin of its bulb that shines."""
    points, faces = _bulb(obj)
    around = points if len(points) else np.array(obj.bound_box)
    low, high = around.min(0), around.max(0)
    middle, half = (low + high) / 2, (high - low) / 2
    place = Vector(middle)
    size = float(half[:2].max())
    if scene.flow_net.light_shadows:        # its own model would hold back all of the light
        place.z = float(high[2]) + 0.5 * size
    lamp = bpy.data.lights.new(f"{obj.name} Light", 'POINT')
    lamp.use_shadow = scene.flow_net.light_shadows
    lamp.shadow_soft_size = max(0.5 * size * obj.matrix_world.median_scale, 1e-4)
    lamp.energy = 0.0
    made = [_add(scene, obj, lamp, 'LIGHT', place)]
    if faces:
        mesh = bpy.data.meshes.new(f"{obj.name} Shine")
        mesh.from_pydata([tuple(p) for p in (points - middle) * 1.04], [], faces)
        mesh.materials.append(_material())
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        skin = _add(scene, obj, mesh, 'GLOW', Vector(middle))
        skin.visible_shadow = False
        skin.color = (1, 1, 1, 0)
        made.append(skin)
    return made


def _remove(obj):
    data = obj.data
    bpy.data.objects.remove(obj)
    if data and not data.users:
        (bpy.data.lights if isinstance(data, bpy.types.Light) else bpy.data.meshes).remove(data)


def _mates(scene):
    """{part: its light and skin} of what is in the file."""
    out = {}
    for obj in scene.objects:
        if obj.get('flow_kind') in KINDS:
            out.setdefault(obj.parent, []).append(obj)
    return out


def _wanted(scene):
    net = scene.flow_net
    if not net.real_lights or not (net.electric_field or net.live):
        return []
    return [o for o in scene.objects if o.type == 'MESH' and o.flow_part.role in {'LED', 'LOAD'} and shines(o)]


def sync(scene):
    """Every part that shines has its light, and no other has. Returns whether something changed."""
    want, have, changed = _wanted(scene), _mates(scene), False
    for obj, own in have.items():
        if obj not in want or _known['marks'].get(obj.name, _mark(scene, obj)) != _mark(scene, obj) or sum(o['flow_kind'] == 'LIGHT' for o in own) != 1:
            for o in own:
                _remove(o)
            changed = True
    left = _mates(scene) if changed else have
    for obj in want:
        if obj not in left:
            _make(scene, obj)
            changed = True
    _known['marks'] = {o.name: _mark(scene, o) for o in want}
    if changed:
        _known['said'].clear()
        if want:
            _see(scene)
    return changed


def _see(scene):
    """Material Preview leaves the lights of a scene out, so turn them on once. After that it is up to the user."""
    net = scene.flow_net
    if net.lights_seen or bpy.app.background:
        return
    net.lights_seen = True
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D' and window.scene == scene:
                area.spaces.active.shading.use_scene_lights = True


def show(scene, frame=None):
    """Set the lights to the values at a frame. Quick, and only where something changed."""
    net = scene.flow_net
    field = net.electric_field
    if not net.real_lights or not field:
        return
    now = None
    for obj, own in _mates(scene).items():
        if obj is None:
            continue
        if now is None:
            now = display.rows_at(field, clock.frame(scene) if frame is None else frame)
        row = now.get(obj.name)
        flux = lumens(obj, row) if row else 0.0
        tone = color(obj, row) if row else (1, 1, 1)
        power = watts(scene, obj, flux, tone)
        said = round(power, 9), tone
        if _known['said'].get(obj.name) == said:
            continue
        _known['said'][obj.name] = said
        level = min(flux / max(full(obj), 1e-9), 1.0) ** 0.45        # as the eye sees it
        for o in own:
            if o['flow_kind'] == 'LIGHT':
                o.data.energy, o.data.color = power, tone
            else:
                o.color = (*tone, 0.95 * level)


def again(scene):
    """A setting of the lights was changed."""
    sync(scene)
    _known['said'].clear()
    show(scene)


# ---- keeping up

@pace.steady(2.0)
def tick():
    scene = bpy.context.scene
    if bpy.app.is_job_running('RENDER') or bpy.context.mode != 'OBJECT' or scene.get('flow_kind'):
        return 0.5
    if sync(scene):
        show(scene)
    return 0.4


@persistent
def _on_frame(scene, _depsgraph=None):
    from . import live
    if live.stored(scene.flow_net):
        show(scene)


@persistent
def _on_load(*_):
    _known['marks'].clear()
    _known['said'].clear()


def start():
    bpy.app.handlers.frame_change_post.append(_on_frame)
    bpy.app.handlers.load_post.append(_on_load)
    bpy.app.timers.register(tick, first_interval=1.0, persistent=True)


def stop():
    for row, item in ((bpy.app.handlers.frame_change_post, _on_frame), (bpy.app.handlers.load_post, _on_load)):
        if item in row:
            row.remove(item)
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
