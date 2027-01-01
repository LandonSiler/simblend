# SPDX-License-Identifier: GPL-3.0-or-later
"""The background of the breadboard and the network: soft gradients that drift, and a grid that fades out toward the edges.

One small program on the graphics card draws it all, so it costs next to nothing.
"""
import time

import bpy

from . import theme
from .pace import timed

# name, text, three colors that drift over the white, grid
LOOKS = {
    'CLEAR': ("White", "White with a hint of blue at the bottom", ((1, 1, 1), (0.93, 0.965, 0.99), (0.97, 0.985, 1.0)), (0.3, 0.6, 0.8)),
    'SKY': ("Clear Sky", "White and light blue", ((0.55, 0.84, 1.0), (0.80, 0.93, 1.0), (0.62, 0.90, 0.98)), (0.16, 0.62, 0.9)),
    'AURORA': ("Aurora", "Mint, blue and violet", ((0.58, 0.95, 0.86), (0.60, 0.80, 1.0), (0.82, 0.76, 1.0)), (0.2, 0.6, 0.82)),
    'SAKURA': ("Sakura", "Pink and lilac", ((1.0, 0.76, 0.87), (0.88, 0.80, 1.0), (0.80, 0.90, 1.0)), (0.72, 0.42, 0.75)),
    'DUSK': ("Dusk", "Peach, rose and violet", ((1.0, 0.82, 0.66), (1.0, 0.75, 0.80), (0.78, 0.76, 1.0)), (0.75, 0.42, 0.6)),
    'CITRUS': ("Citrus", "Lime, yellow and aqua", ((0.86, 0.97, 0.62), (1.0, 0.94, 0.68), (0.64, 0.94, 0.94)), (0.3, 0.62, 0.5)),
}
RATE = 12               # pictures a second while nothing else moves
_kept = {}
REST = 30               # seconds without the mouse after which it stands still
_seen = {'at': 0.0, 'mouse': 0.0}       # when it was drawn last, and when the mouse moved over it last


def items():
    return [(key, row[0], row[1]) for key, row in LOOKS.items()]


def _prefs():
    found = bpy.context.preferences.addons.get(__package__)
    return found.preferences if found else None


def redraw(_self=None, _context=None):
    from . import bench_view, schematic_view
    bench_view.redraw()
    schematic_view.redraw()
    for area in networks():
        area.tag_redraw()


def networks():
    """The editors on the screen that show the network."""
    from . import nodes
    if bpy.app.background:
        return []
    return [a for w in bpy.context.window_manager.windows for a in w.screen.areas if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type == nodes.TREE]


def touch():
    """The mouse moves over the breadboard or the network."""
    _seen['mouse'] = time.monotonic()


def _shader():
    import gpu
    if 'shader' not in _kept:
        info = gpu.types.GPUShaderCreateInfo()
        for name in ("one", "two", "three", "lines", "place", "free", "paper", "glow"):
            info.push_constant('VEC4', name)        # w of the colors: time, width, height, strength of the grid. free: left, right, whether what is written gets encoded. paper: the ground, glow: the color of the light. With these it is full: 128 bytes are allowed
        info.vertex_in(0, 'VEC2', "pos")
        between = gpu.types.GPUStageInterfaceInfo("flow_scenery_between")
        between.smooth('VEC2', "spot")
        info.vertex_out(between)
        info.fragment_out(0, 'VEC4', "result")
        info.vertex_source("void main() { spot = pos * 0.5 + 0.5; gl_Position = vec4(pos, 0.0, 1.0); }")
        info.fragment_source("""
        float blob(vec2 at, vec2 middle, float size) { vec2 d = (at - middle) / vec2(size * 1.9, size); return exp(-dot(d, d)); }
        float rule(vec2 at, float step_, float wide) {      // lines at every step, as wide as so many pixels
            vec2 off = abs(fract(at / step_ + 0.5) - 0.5) * step_;
            vec2 on = clamp(wide - off + 0.5, 0.0, 1.0);
            return max(on.x, on.y);
        }
        void main() {
            float t = one.w;
            vec2 size = vec2(two.w, three.w), px = spot * size;
            float tall = max(free.y - free.x, 1.0) / max(size.y, 1.0);
            vec2 open = vec2((px.x - free.x) / max(free.y - free.x, 1.0), spot.y);      // what no list covers
            vec2 at = vec2(open.x * tall, open.y);
            float a = blob(at, vec2(tall * (0.22 + 0.13 * sin(t * 0.21)), 0.20 + 0.18 * cos(t * 0.17)), 0.80);
            float b = blob(at, vec2(tall * (0.80 + 0.12 * cos(t * 0.15 + 1.0)), 0.78 + 0.18 * sin(t * 0.19)), 0.85);
            float c = blob(at, vec2(tall * (0.62 + 0.20 * sin(t * 0.11 + 2.0)), 0.08 + 0.20 * sin(t * 0.13)), 0.80);
            vec3 color = paper.rgb;
            color = mix(color, one.rgb, 0.85 * a);
            color = mix(color, two.rgb, 0.85 * b);
            color = mix(color, three.rgb, 0.80 * c);
            // broad shafts of light that lean
            float lean = (px.x - px.y * 0.6) / size.y;
            float shaft = pow(0.5 + 0.5 * sin(lean * 2.3 - t * 0.10), 6.0) + 0.6 * pow(0.5 + 0.5 * sin(lean * 5.1 + t * 0.07 + 1.3), 12.0);
            color = mix(color, glow.rgb, clamp(shaft * 0.42, 0.0, 0.6));
            // the grid: strongest in the middle, gone at the rim, with a slow wave of light running over it
            vec2 far = clamp(abs(open * 2.0 - 1.0), 0.0, 1.0);
            float inside = (1.0 - smoothstep(0.35, 1.0, far.x)) * (1.0 - smoothstep(0.35, 1.0, far.y));
            float wave = 0.75 + 0.5 * pow(0.5 + 0.5 * sin((px.x + px.y) / size.y * 2.0 - t * 0.5), 8.0);
            vec2 on = px - place.xy;
            float fine = rule(on, place.z, 0.5), bold = rule(on, place.z * 5.0, 0.7);
            float dots = 0.0;
            vec2 off = (fract(on / (place.z * 5.0) + 0.5) - 0.5) * place.z * 5.0;
            dots = clamp(2.6 * place.w - length(off) + 0.5, 0.0, 1.0);
            float grid = max(max(fine * 0.13, bold * 0.30), dots * 0.55) * inside * wave * lines.w;
            color = mix(color, lines.rgb, clamp(grid, 0.0, 0.75));
            color += (fract(sin(dot(px, vec2(12.9898, 78.233))) * 43758.5453) - 0.5) / 255.0;      // no bands
            color = clamp(color, 0.0, 1.0);
            if (free.z > 0.5) color = mix(color / 12.92, pow((color + 0.055) / 1.055, vec3(2.4)), step(0.04045, color));
            result = vec4(color, 1.0);
        }""")
        _kept['shader'] = gpu.shader.create_from_info(info)
        from gpu_extras.batch import batch_for_shader
        _kept['batch'] = batch_for_shader(_kept['shader'], 'TRI_FAN', {"pos": [(-1, -1), (1, -1), (1, 1), (-1, 1)]})
    return _kept['shader'], _kept['batch']


def draw(region, origin, step, ui, free, linear=True):
    """Fill the region. origin, step: a corner and the size of the squares of the grid, in pixels. free: (left, right) of what is seen of it."""
    import gpu
    own = _prefs()
    look = LOOKS[own.scenery if own else 'SKY']
    moving, grid = (own.scenery_moves, own.scenery_grid) if own else (True, 1.0)
    now = time.monotonic()
    if moving:
        _kept['time'] = _kept.get('time', 20.0) + min(now - _seen['at'], 0.25)
    _seen['at'] = now
    (one, two, three), lines, paper, glow = look[2], look[3], (1, 1, 1), (1, 1, 1)
    if not theme.now['paint'].plain:        # a theme brings its own colors
        its = theme.now['paint'].theme
        (one, two, three), lines, paper = its['sky'], its['grid'], its['panel' if theme.now['paint'].dark else 'paper']
        glow = tuple(a + (b - a) * 0.2 for a, b in zip(paper, its['accent'])) if theme.now['paint'].dark else paper
    while step < 14 * ui:
        step *= 5
    shader, batch = _shader()
    gpu.state.blend_set('NONE')
    shader.bind()
    shader.uniform_float("one", (*one, _kept.get('time', 20.0)))
    shader.uniform_float("two", (*two, region.width))
    shader.uniform_float("three", (*three, region.height))
    shader.uniform_float("lines", (*lines, grid))
    shader.uniform_float("place", (origin[0] % (step * 5), origin[1] % (step * 5), step, ui))
    shader.uniform_float("free", (*free, float(linear), 0.0))
    shader.uniform_float("paper", (*paper, 0.0))
    shader.uniform_float("glow", (*glow, 0.0))
    batch.draw(shader)
    gpu.state.blend_set('ALPHA')
    if moving and now - _seen['mouse'] < REST and not bpy.app.timers.is_registered(_beat):
        bpy.app.timers.register(_beat, first_interval=1 / RATE)


def wanted():
    """Whether the network has this background too."""
    own = _prefs()
    return own is None or own.scenery_network


@timed("Background")
def behind():
    """The same behind the nodes of the network. Blender draws its own grid, the wires and the nodes over it. Other node editors stay as they are."""
    from . import nodes
    context = bpy.context
    if context.space_data.tree_type != nodes.TREE or not wanted():
        return
    region, ui = context.region, context.preferences.system.ui_scale
    view = region.view2d
    x, y = view.view_to_region(0, 0, clip=False)
    step = (view.view_to_region(1000 * ui, 0, clip=False)[0] - x) / 50     # a step is 20 units of the editor
    left = right = 0
    for other in context.area.regions:      # these lie over it
        if other.width > 1 and other.type == 'TOOLS':
            left = other.width
        elif other.width > 1 and other.type == 'UI':
            right = other.width
    draw(region, (x, y), max(step, 0.5), ui, (left, region.width - right), linear=False)      # before the nodes, Blender takes colors as they are


_handle = None


def start():
    global _handle
    if not bpy.app.background:
        _handle = bpy.types.SpaceNodeEditor.draw_handler_add(behind, (), 'WINDOW', 'PRE_VIEW')


@timed("Background timer")
def _beat():
    """Keeps it moving while the breadboard or the network is on the screen and in use. A playing timeline draws it anyway."""
    own = _prefs()
    at = time.monotonic()
    if own is None or not own.scenery_moves or at - _seen['at'] > 1.0 or at - _seen['mouse'] > REST:
        return None
    if not any(w.screen.is_animation_playing for w in bpy.context.window_manager.windows):
        redraw()
    return 1 / RATE


def stop():
    global _handle
    if _handle:
        bpy.types.SpaceNodeEditor.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
    if bpy.app.timers.is_registered(_beat):
        bpy.app.timers.unregister(_beat)
    _kept.clear()
