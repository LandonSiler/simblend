# SPDX-License-Identifier: GPL-3.0-or-later
"""The Parts Guide: a directory of all parts, drawn by the add-on itself in an editor of its own."""
import math
import time

import bpy
import numpy as np

from . import bench, boards, datasheets, guide_text, holo, model, models, nodes, pinout, views
from .canvas import Canvas, clipped, margins, stencil
from .canvas import step as step_of
from .pace import timed, touch

EDITOR = 'FlowGuideTree'
WHITE, ICE = (1.0, 1.0, 1.0), (0.84, 0.925, 0.98)
CYAN, INK, SOFT, WARM = (0.16, 0.68, 0.92), (0.1, 0.19, 0.3), (0.4, 0.5, 0.61), (1.0, 0.42, 0.18)
CHAPTER = {role: chapter for chapter in guide_text.CHAPTERS for role in chapter[4]}
ORDER = [role for chapter in guide_text.CHAPTERS for role in chapter[4]]
RAIL = 196          # width of the list of chapters
PICTURE = 384       # pixels of a model's picture

# What is on the screen. hover and the like go from 0 to 1 and follow their goals over a few frames.
SCOPE = 'FlowScopeTree'
now = views.Own({'back': False, 'page': None, 'chapter': 'ALL', 'pick': None, 'scroll': 0.0, 'goal': 0.0, 'most': 0.0, 'opened': 0.0,
       'clock': 0.0, 'tick': 0.0, 'added': None, 'home': 0.0, 'from': None, 'rail': 0.0, 'rail_most': 0.0, 'side': 0.0, 'electric': None}, fresh={'pick', 'added'})
_ease = views.Own({}, None)          # {what: how far it is lit up}
_turn = views.Own({}, None)          # {role: how far its model is turned}
_canvas = {}        # {region pointer: Canvas with the places to click}
names, field_names, roles = {}, None, ()       # filled by __init__


def fill(rows, field):
    """Take over the names of all parts."""
    global field_names, roles
    names.clear()
    names.update({role: label for role, label, _text in rows})
    for page in ORDER:
        if page not in names:
            kind, board = guide_text.bench_kind(page)
            names[page] = boards.BOARDS[board].label if board else bench.KINDS[kind].label
    field_names, roles = field, rows


def _field(page, key):
    if page in {r[0] for r in roles}:
        return field_names(page, key)
    return field_names(bench.KINDS[guide_text.bench_kind(page)[0]].role, key)


def _mix(a, b, k):
    return tuple(x + (y - x) * k for x, y in zip(a, b))


def _smooth(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


# ---- models

_shapes, _pictures, _shaders = {}, {}, {}


def _tube(path, radius, paint, sides=10):
    """A bent tube along points in the XZ plane or beyond."""
    path = np.array(path, float)
    way = np.gradient(path, axis=0)
    way /= np.linalg.norm(way, axis=1)[:, None]
    side = np.cross(way, (0.13, 0.97, 0.21))
    side /= np.linalg.norm(side, axis=1)[:, None]
    up, n = np.cross(way, side), sides
    verts = [p + radius * (math.cos(2 * math.pi * k / n) * s + math.sin(2 * math.pi * k / n) * u)
             for p, s, u in zip(path, side, up) for k in range(n)]
    faces = [(r * n + k, r * n + (k + 1) % n, (r + 1) * n + (k + 1) % n, (r + 1) * n + k)
             for r in range(len(path) - 1) for k in range(n)]
    faces += [tuple(range(n))[::-1], tuple(range((len(path) - 1) * n, len(path) * n))]
    return verts, faces, [paint] * len(faces)


def _body(role):
    """(vertices, faces, colors by name) of the model that stands for a part."""
    made = models.Model()
    if role.startswith('@'):        # as it looks on the breadboard
        from . import bench_make
        kind, _space, board = role[1:].partition(" ")
        made = bench_make.usual(kind, board or 'UNO')
    elif role == 'CABLE':
        turn = np.linspace(0, 5 * math.pi, 70)
        made._add(*_tube(np.c_[0.62 * np.cos(turn), 0.62 * np.sin(turn), 0.035 * turn - 0.27], 0.075, 'Cable'))
        for z, a in ((-0.27, 0.0), (0.035 * 5 * math.pi - 0.27, math.pi)):
            x = 0.62 * math.cos(a)
            made._add(*_tube([(x, -0.02, z), (x, -0.16 if a == 0 else 0.16, z)], 0.045, 'Copper'))
    elif role == 'PIPE':
        bend = [(-0.7, 0, 0), (-0.45, 0, 0), *[(-0.2 + 0.35 * math.sin(a), 0, 0.35 - 0.35 * math.cos(a))
                                               for a in np.linspace(0, math.pi / 2, 8)], (0.15, 0, 0.6), (0.15, 0, 0.8)]
        made._add(*_tube(bend, 0.17, 'Pipe', 16))
        made.rod(-0.74, -0.62, 0.25, 'Steel', sides=16)
        made.rod(0.7, 0.82, 0.25, 'Steel', axis='Z', at=(0.15, 0, 0), sides=16)
    elif role == 'MCU':
        from . import bench_make
        made = bench_make.sample('UNO')
    elif role not in {r[0] for r in roles}:
        from . import bench_make
        made = bench_make.usual(*guide_text.bench_kind(role))
    else:
        key = models.usual(role)
        models.MODELS[key][0](made)
        verts = np.array(made.verts)
        size = np.ptp(verts, axis=0)
        return verts * (np.array(models.MODELS[key][2]) / size), made.faces, made.paint
    return np.array(made.verts), made.faces, made.paint


# Dark colors are lifted, so that the models look like glazed toys and not like holes in the white page.
def _paint(name):
    color = np.array(models.MATERIALS[name][0]) ** (1 / 2.2)
    return color * 0.86 + 0.14


def _shape(role):
    """Triangles with normals and colors, and the edges worth drawing, for the graphics card."""
    if role in _shapes:
        return _shapes[role]
    verts, faces, paint = _body(role)
    verts = np.asarray(verts, float)
    verts = verts - (verts.min(0) + verts.max(0)) / 2
    verts /= np.linalg.norm(verts, axis=1).max()
    spots, normals, tones, sides = [], [], [], {}
    for face, name in zip(faces, paint):
        ring = verts[list(face)]
        normal = np.cross(ring, np.roll(ring, -1, 0)).sum(0)
        size = np.linalg.norm(normal)
        if size < 1e-12:
            continue
        normal /= size
        color = _paint(name)
        for k in range(1, len(face) - 1):
            spots += [ring[0], ring[k], ring[k + 1]]
            normals += [normal] * 3
            tones += [color] * 3
        for a, b in zip(face, (*face[1:], face[0])):
            sides.setdefault((min(a, b), max(a, b)), []).append(normal)
    edges = [verts[k] for pair, found in sides.items() if len(found) != 2 or found[0] @ found[1] < 0.75 for k in pair]
    _shapes[role] = np.array(spots, 'f'), np.array(normals, 'f'), np.array(tones, 'f'), np.array(edges, 'f') * 1.004
    return _shapes[role]


def _shader():
    if 'model' not in _shaders:
        import gpu
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('MAT4', "view")
        info.push_constant('MAT4', "turn")
        info.push_constant('VEC4', "glow")          # color, and how lit up it is
        info.push_constant('FLOAT', "sweep")        # height of the bright line that runs over it
        info.vertex_in(0, 'VEC3', "pos")
        info.vertex_in(1, 'VEC3', "normal")
        info.vertex_in(2, 'VEC3', "tone")
        between = gpu.types.GPUStageInterfaceInfo("flow_guide_between")
        between.smooth('VEC3', "side")
        between.smooth('VEC3', "paint")
        between.smooth('FLOAT', "height")
        info.vertex_out(between)
        info.fragment_out(0, 'VEC4', "result")
        info.vertex_source("""void main() {
            vec4 at = turn * vec4(pos, 1.0);
            side = (turn * vec4(normal, 0.0)).xyz;
            paint = tone;
            height = at.y;
            gl_Position = view * at;
        }""")
        info.fragment_source("""void main() {
            vec3 n = normalize(side);
            float key = clamp(dot(n, normalize(vec3(-0.45, 0.75, 0.6))), 0.0, 1.0);
            float sky = 0.5 + 0.5 * n.y;
            vec3 color = paint * (0.42 + 0.62 * key) + vec3(0.16, 0.2, 0.24) * sky;
            float rim = pow(1.0 - clamp(n.z, 0.0, 1.0), 2.5);
            color += rim * mix(vec3(0.3, 0.38, 0.42), glow.rgb, 0.65) * (0.5 + 0.7 * glow.a);
            float shine = pow(clamp(dot(n, normalize(vec3(-0.3, 0.5, 1.0))), 0.0, 1.0), 24.0);
            color += shine * 0.28;
            float line = exp(-pow((height - sweep) / 0.07, 2.0));
            color += line * (glow.rgb * 0.7 + 0.35);
            result = vec4(clamp(color, 0.0, 1.0), 1.0);
        }""")
        _shaders['model'] = gpu.shader.create_from_info(info)
    return _shaders['model']


def _matrices(angle, grow):
    from mathutils import Matrix
    turn = Matrix.Rotation(math.radians(20), 4, 'X') @ Matrix.Rotation(angle, 4, 'Y') @ Matrix.Rotation(-math.pi / 2, 4, 'X')
    r = 1.0 / grow
    view = Matrix(((1 / r, 0, 0, 0), (0, 1 / r, 0, 0), (0, 0, -0.5, 0), (0, 0, 0, 1)))
    return view, turn


def _color(role):
    if role.startswith('%'):        # a module
        return CYAN
    if role.startswith('@'):
        kind, _space, board = role[1:].partition(" ")
        role = guide_text.page_of(kind, board)
    return CHAPTER[role][3]


def _looks(page):
    """What picture a page shows. For a reader who comes from the breadboard it is the part as it looks there."""
    what = guide_text.bench_kind(page) if now['from'] == 'BENCH' else None
    return "@" + " ".join(what).strip() if what else page


@timed("Parts Guide pictures")
def _again():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'NODE_EDITOR':
                area.tag_redraw()


def _picture(role, angle, lit, sweep):
    """The model in a square of its own. It is only drawn again when something about it changed."""
    import gpu
    from gpu_extras.batch import batch_for_shader
    state = round(angle, 3), round(lit, 3), round(sweep, 3)
    found = _pictures.get(role)
    if found and found[1] == state:
        return found[0].texture_color
    if not found:       # what is drawn right after a new square is made gets lost, so the editor is drawn once more
        if not bpy.app.timers.is_registered(_again):
            bpy.app.timers.register(_again, first_interval=0.01)
    canvas = found[0] if found else gpu.types.GPUOffScreen(PICTURE, PICTURE)
    shader = _shader()
    if ('body', role) not in _shaders:
        spots, normals, tones, edges = _shape(role)
        _shaders['body', role] = batch_for_shader(shader, 'TRIS', {"pos": spots, "normal": normals, "tone": tones})
        _shaders['edges', role] = batch_for_shader(gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR'), 'LINES', {"pos": edges}) \
            if len(edges) else None
    view, turn = _matrices(angle, 0.86 + 0.1 * lit)
    glow = _color(role)
    with canvas.bind():
        gpu.state.active_framebuffer_get().clear(color=(0, 0, 0, 0), depth=1.0)
        gpu.state.depth_test_set('LESS_EQUAL')
        gpu.state.depth_mask_set(True)
        gpu.state.blend_set('NONE')
        shader.bind()
        shader.uniform_float("view", view)
        shader.uniform_float("turn", turn)
        shader.uniform_float("glow", (*glow, lit))
        shader.uniform_float("sweep", sweep)
        _shaders['body', role].draw(shader)
        edges = _shaders['edges', role]
        if edges:
            gpu.state.blend_set('ALPHA')
            with gpu.matrix.push_pop(), gpu.matrix.push_pop_projection():
                gpu.matrix.load_projection_matrix(view)
                gpu.matrix.load_matrix(turn)
                lines = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
                lines.bind()
                lines.uniform_float("viewportSize", (PICTURE, PICTURE))
                lines.uniform_float("lineWidth", 1.6 + 0.8 * lit)
                lines.uniform_float("color", (*_mix((0.3, 0.42, 0.52), _mix(glow, WHITE, 0.45), lit), 0.35 + 0.55 * lit))
                edges.draw(lines)
        gpu.state.depth_mask_set(False)
        gpu.state.depth_test_set('NONE')
        gpu.state.blend_set('NONE')
    _pictures[role] = canvas, state
    return canvas.texture_color


def _stamper():
    """Copies a picture as it is. The shader that Blender 4.5 has for this makes the colors pale."""
    if bpy.app.version >= (5, 0, 0):
        import gpu
        return gpu.shader.from_builtin('IMAGE_COLOR')
    if 'stamp' not in _shaders:
        import gpu
        info = gpu.types.GPUShaderCreateInfo()
        info.push_constant('MAT4', "place")
        info.push_constant('FLOAT', "fade")
        info.sampler(0, 'FLOAT_2D', "image")
        info.vertex_in(0, 'VEC2', "pos")
        info.vertex_in(1, 'VEC2', "texCoord")
        between = gpu.types.GPUStageInterfaceInfo("flow_stamp_between")
        between.smooth('VEC2', "spot")
        info.vertex_out(between)
        info.fragment_out(0, 'VEC4', "result")
        info.vertex_source("void main() { spot = texCoord; gl_Position = place * vec4(pos, 0.0, 1.0); }")
        info.fragment_source("""void main() {
            vec4 color = texture(image, spot);
            color.rgb /= max(color.a, 0.001);
            color.rgb = mix(color.rgb / 12.92, pow((color.rgb + 0.055) / 1.055, vec3(2.4)), step(0.04045, color.rgb));
            result = vec4(color.rgb * color.a, color.a) * fade;
        }""")
        _shaders['stamp'] = gpu.shader.create_from_info(info)
    return _shaders['stamp']


def _stamp(texture, x, y, size, fade=1.0):
    import gpu
    from gpu_extras.batch import batch_for_shader
    shader = _stamper()
    gpu.state.blend_set('ALPHA_PREMULT')
    shader.bind()
    shader.uniform_sampler("image", texture)
    if bpy.app.version >= (5, 0, 0):
        shader.uniform_float("color", (fade, fade, fade, fade))
    else:
        shader.uniform_float("place", gpu.matrix.get_projection_matrix() @ gpu.matrix.get_model_view_matrix())
        shader.uniform_float("fade", fade)
    batch_for_shader(shader, 'TRI_FAN', {"pos": [(x, y), (x + size, y), (x + size, y + size), (x, y + size)],
                                         "texCoord": [(0, 0), (1, 0), (1, 1), (0, 1)]}).draw(shader)
    gpu.state.blend_set('NONE')


# ---- pages

def _lit(what):
    return _ease.get(what, 0.0)


def shown():
    """The parts that the home page lists now."""
    wanted = bpy.context.window_manager.flow_guide_search.strip().lower()
    out = []
    for role in ORDER:
        if now['chapter'] not in {'ALL', CHAPTER[role][0]}:
            continue
        page = guide_text.PAGES[role]
        sheet = datasheets.SHEETS[role]
        words = " ".join((names[role], page.line, page.what, page.niche, *page.uses, *page.caveats, sheet.part, *sheet.others,
                          *(text for row in sheet.specs for text in row))).lower()
        if all(w in words for w in wanted.split()):
            out.append(role)
    return out


def backdrop(pen, x0, y0, x1, y1, beat=None):
    pen.fan([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (*WHITE, 1), low=(*ICE, 1))
    beat, wide, tall = now['clock'] if beat is None else beat, x1 - x0, y1 - y0
    for k, (share, thick) in enumerate(((0.12, 0.09), (0.38, 0.05), (0.55, 0.14), (0.86, 0.07))):     # shafts of light
        x = x0 + wide * ((share + 0.012 * math.sin(beat * 0.25 + k)) % 1.0)
        lean = tall * 0.6
        pen.fan([(x, y0), (x + wide * thick, y0), (x + wide * thick + lean, y1), (x + lean, y1)], (1, 1, 1, 0.55),
                low=(1, 1, 1, 0.0))
    holo.comb(pen, x0, y0, x1, y1, pen.ui, beat)
    cx, cy, size = x1 - 0.1 * wide, y0 + 0.1 * tall, max(tall, 240 * pen.ui)
    for k, (r, start, long, speed) in enumerate(((0.5, 20, 200, 3), (0.56, 90, 120, -5), (0.72, 0, 300, 2), (0.76, 200, 60, 7))):
        a = start + beat * speed
        pen.line([(cx + size * r * math.cos(math.radians(a + long * j / 40)), cy + size * r * math.sin(math.radians(a + long * j / 40)))
                  for j in range(41)], (*CYAN, 0.2))
    for j in range(36):
        a = math.radians(j * 10 + beat * 2)
        pen.line([(cx + size * r * math.cos(a), cy + size * r * math.sin(a)) for r in (0.62, 0.64 if j % 3 else 0.67)], (*CYAN, 0.22))


def _brackets(pen, x0, y0, x1, y1, out, arm, color):
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        x, y = (x0 - out if sx < 0 else x1 + out), (y0 - out if sy < 0 else y1 + out)
        pen.line([(x - sx * arm, y), (x, y), (x, y - sy * arm)], color)


def _panel(x0, y0, x1, y1, cut):
    """A panel with two cut corners."""
    return [(x0, y0), (x1 - cut, y0), (x1, y0 + cut), (x1, y1), (x0 + cut, y1), (x0, y1 - cut)]


def heading(pen, x0, x1, y0, y1, title, small, ui):
    """The title of a list at the left. Returns where the list starts. A low editor gets a flatter one."""
    flat = y1 - y0 < 300 * ui
    y = y1 - (30 if flat else 38) * ui
    pen.text(x0, y, title, 14 * ui, (*INK, 1), True, apart=1.5 * ui)
    if not flat:
        y -= 17 * ui
        pen.text(x0, y, small, 9 * ui, (*CYAN, 1), apart=4 * ui)
    pen.line([(x0, y - 12 * ui), (x1, y - 12 * ui)], (*CYAN, 0.6))
    return y - 23 * ui


def _rail(pen, items, x0, y0, x1, y1, ui):
    """The list of chapters at the left. Returns the box that its rows stay in."""
    pen.fan([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (1, 1, 1, 0.75), low=(1, 1, 1, 0.35))
    pen.line([(x1, y0), (x1, y1)], (*CYAN, 0.35))
    top = heading(pen, x0 + 22 * ui, x1 - 22 * ui, y0, y1, "PARTS GUIDE", "部品図鑑", ui)
    from . import added
    y0, covered = added.strip(pen, x0, y0, x1, ui, 'PARTS_GUIDE', _lit), added.page(EDITOR) is not None
    rows = [('ALL', "All Parts", "全部", CYAN, ORDER), *guide_text.CHAPTERS]
    low_end = y0 + 14 * ui
    tall = min(max((top - low_end) / len(rows), 30 * ui), 40 * ui)
    now['rail_most'] = max(tall * len(rows) - (top - low_end), 0.0)
    now['rail'] = min(max(now['rail'], 0.0), now['rail_most'])
    now['side'] = x1
    a, c = x0 + 14 * ui, x1 - 14 * ui
    for k, (key, title, _small, color, parts) in enumerate(rows):
        high = top - k * tall + now['rail']
        low, chosen, lit = high - tall + 5 * ui, now['chapter'] == key and not covered, _lit(('CHAPTER', key))
        k = max(lit * 0.6, 1.0 if chosen else 0.0)
        if k > 0.01:
            items.fan([(a, low), (c - 8 * ui, low), (c, (low + high) / 2), (c - 8 * ui, high), (a, high)],
                      (*color, 0.26 * k), low=(*color, 0.1 * k))
        items.box(a, low, a + (3 + 2 * k) * ui, high, (*color, 0.55 + 0.45 * k))
        middle = (low + high) / 2 - 4 * ui
        items.text(a + (14 + 4 * lit) * ui, middle, title, 11.5 * ui, (*_mix(SOFT, INK, 0.45 + 0.55 * k), 1), chosen)
        count = f"{len(parts):02d}"
        items.text(c - 14 * ui - items.wide(count, 9 * ui), middle + 0.5 * ui, count, 9 * ui, (*color, 1))
        items.spot(a, low, c, high, 'CHAPTER', key)
    box = x0, y0, x1, top + 2 * ui
    items.cut(box)
    if now['rail_most'] > 1:
        size = (top - low_end) ** 2 / (tall * len(rows))
        high = top - (top - low_end - size) * now['rail'] / now['rail_most']
        pen.box(x1 - 7 * ui, high - size, x1 - 4 * ui, high, (*CYAN, 0.6), 1.5 * ui)
        added.more(items, x1, y0, now['rail'] < now['rail_most'] - 1, ui)
    return box


def _card(under, over, role, x, y, wide, tall, ui, fade):
    """One part on the home page. Returns where its picture goes."""
    lit, turn = step_of(_lit(('PART', role))), round((x + y) * 0.0007 % 1.0, 2)
    stencil((under, over), None if lit > 0.3 else ('PART', role, wide, tall, ui, lit, turn), x, y,
            lambda low, high, x, y: _part(low, high, role, x, y, wide, tall, ui, lit, turn), fade)
    size, (cx, cy) = tall - 64 * ui, _core(x, y, wide, tall, ui, lit)
    grow = size * (1.02 + 0.2 * lit)
    return cx - grow / 2, cy - grow / 2 + 3 * ui * lit, grow


def _core(x, y, wide, tall, ui, lit):
    """The middle of the picture on a card."""
    out = 4 * ui * lit
    return x + wide / 2, y - out + 50 * ui + (tall + 2 * out - 50 * ui) / 2 - 2 * ui


def _part(under, over, role, x, y, wide, tall, ui, lit, turn):
    page, color = guide_text.PAGES[role], CHAPTER[role][3]
    out = 4 * ui * lit
    x0, y0, x1, y1 = x - out, y - out, x + wide + out, y + tall + out
    holo.card(under, x0, y0, x1, y1, color, ui, lit, now['clock'], turn)
    size, (cx, cy) = tall - 64 * ui, _core(x, y, wide, tall, ui, lit)
    for r, thin in ((0.5, 0.5), (0.41, 0.25)):
        under.line([(cx + size * r * (1 + 0.12 * lit) * math.cos(a) * 1.25, cy - size * 0.33 + size * r * 0.3 * math.sin(a))
                    for a in np.linspace(0, 2 * math.pi, 36)], (*color, thin * (0.35 + 0.65 * lit)))
    if lit > 0.02:
        _brackets(over, x0, y0, x1, y1, 5 * ui * lit, 12 * ui, (*color, lit))
    over.shape(guide_text.SYMBOLS[role], x0 + 16 * ui, y1 - 36 * ui, 19 * ui, (*_mix(INK, color, 0.25 + 0.5 * lit), 0.95))
    title = over.fit(names[role], 13 * ui, wide - 56 * ui, 0, True)
    over.text(x0 + 16 * ui, y0 + 32 * ui, title, 13 * ui, (*INK, 1), True)
    line = over.fit(page.line, 9.5 * ui, x1 - x0 - 36 * ui)
    over.text(x0 + 16 * ui, y0 + 15 * ui, line, 9.5 * ui, (*SOFT, 1))
    number = f"{ORDER.index(role) + 1:02d}"
    over.text(x1 - 16 * ui - over.wide(number, 9 * ui), y0 + 33 * ui, number, 9 * ui, (*color, 1))
    over.spot(x, y, x + wide, y + tall, 'PART', role)


def _home(under, over, room, ui):
    x0, y0, x1, y1 = room
    roles, plain = shown(), ui
    for more in (1.9, 1.7, 1.5, 1.35, 1.2, 1.1, 1.0):       # as large as fits without scrolling
        ui = plain * more
        gap, edge = 20 * ui, 28 * ui
        inner = x1 - x0 - 2 * edge
        count = max(int((inner + gap) / (196 * ui)), 1)
        wide, tall = (inner - gap * (count - 1)) / count, 168 * ui
        rows = math.ceil(len(roles) / count)
        if rows * (tall + gap) - gap + 2 * edge <= y1 - y0:
            break
    wide = min(wide, 250 * ui)
    now['most'] = max(rows * (tall + gap) - gap + 2 * edge - (y1 - y0), 0.0)
    pictures = []
    for k, role in enumerate(roles):
        x = x0 + edge + (k % count) * (wide + gap)
        y = y1 - edge - tall - (k // count) * (tall + gap) + now['scroll']
        if y > y1 or y + tall < y0:
            continue
        come = _smooth((now['clock'] - now['home'] - 0.025 * k) / 0.35)
        spot = _card(under, over, role, x, y - (1 - come) * 18 * ui, wide, tall, ui, come)
        pictures.append((role, *spot, come))
    if not roles:
        over.text(x0 + gap * 2, (y0 + y1) / 2, "Nothing found. Try another word", 13 * plain, (*SOFT, 1))
    _bar(over, x1, y0, y1, plain)
    return pictures


def _bar(pen, x1, y0, y1, ui):
    if now['most'] > 1:
        tall = y1 - y0
        size = tall * tall / (tall + now['most'])
        high = y1 - (tall - size) * now['scroll'] / now['most']
        pen.box(x1 - 9 * ui, high - size, x1 - 6 * ui, high, (*CYAN, 0.7), 1.5 * ui)


def _button(pen, x, y, text, icon, action, what, ui, color=CYAN, strong=False, lit=None):
    """A capsule. Returns where it ends."""
    lit = _lit((action, what)) if lit is None else lit
    wide, tall = pen.wide(text, 11.5 * ui, 0, True) + 40 * ui, 24 * ui
    if lit > 0.02:
        for k in (3, 2, 1):
            s = k * 1.8 * ui
            pen.box(x - s, y - s, x + wide + s, y + tall + s, (*color, 0.1 * lit), tall)
    fill = 0.85 + 0.15 * lit if strong else 0.35 * lit
    pen.box(x, y, x + wide, y + tall, (*_mix(WHITE, color, fill), 1), tall / 2, (*color, 0.9), (*_mix(ICE, color, fill), 1))
    ink = WHITE if strong else INK
    pen.icon(icon, x + 12 * ui, y + 7 * ui, 10 * ui, (*ink, 1))
    pen.text(x + 28 * ui, y + 8 * ui, text, 11.5 * ui, (*ink, 1), True)
    pen.spot(x, y, x + wide, y + tall, action, what)
    return x + wide


def _actions(role):
    """The buttons of a page: [(text, icon, action, what)], the most important one last."""
    kind, added = guide_text.bench_kind(role), now['added'] == role
    out = [("All Parts", 'BACK', 'HOME', "")]
    if now['back']:
        out[0] = ("All Parts", 'BOOK', 'HOME', "")
        out.append(("Back to the Breadboard", 'BACK', 'RETURN', ""))
    elif role in {r[0] for r in roles} and role != 'MCU' and now['from'] != 'BENCH':
        out.append(("Added" if added else "Add to Scene", 'CHECK' if added else 'PLUS', 'ADD', role))
    if role == 'MCU' and now['from'] != 'BENCH':
        out.append(("Open the Breadboard", 'NEXT', 'RETURN', ""))
    elif kind:
        out.append(("Put on the Breadboard", 'PLUS', 'PUT', role))
    return out


def _detail(under, over, body, front, role, room, ui):
    """The page of one part. body and front scroll. Returns the pictures, and the box that those two stay in."""
    x0, y0, x1, y1 = room
    ui *= min(max(min((y1 - y0) / (460 * ui), (x1 - x0) / (1300 * ui)), 1.0), 1.7)     # larger where there is room
    page, (_key, chapter, small, color, _roles) = guide_text.PAGES[role], CHAPTER[role]
    age, wide, tall = now['clock'] - now['opened'], x1 - x0, y1 - y0
    edge = 28 * ui          # free on all sides
    stage = min(max(wide * 0.27, 210 * ui), 380 * ui) if wide > 600 * ui else 0
    come = _smooth(age / 0.45)
    pictures = []
    if stage:
        floor, roof = y0 + edge + 44 * ui, y1 - edge       # the symbol lies below the rings
        size = min(stage - 1.6 * edge, roof - floor) / 1.24
        cx, cy = x0 + stage / 2 + 4 * ui, (floor + roof) / 2
        beat = now['clock']
        for r, start, long, speed, strong in ((0.55, 0, 100, 25, 0.9), (0.55, 180, 100, 25, 0.9), (0.6, 40, 60, -18, 0.6),
                                              (0.6, 220, 60, -18, 0.6), (0.49, 0, 360, 0, 0.3)):
            a0 = start + beat * speed + (1 - come) * 160
            under.line([(cx + size * r * come * math.cos(math.radians(a0 + long * j / 48)),
                         cy + size * r * come * math.sin(math.radians(a0 + long * j / 48))) for j in range(49)], (*color, strong * come))
        for j in range(60):
            a = math.radians(j * 6 - beat * 4)
            r = 0.51, 0.53 if j % 5 else 0.545
            under.line([(cx + size * q * come * math.cos(a), cy + size * q * come * math.sin(a)) for q in r], (*color, 0.4 * come))
        for k in range(10, 0, -1):
            under.circle(cx, cy, size * 0.047 * k * come, (*_mix(WHITE, color, 0.3), 0.07), 36)
        lit = _lit(('MODEL', role))
        grow = size * (0.5 + 0.35 * come + 0.13 * lit)
        pictures.append((role, cx - grow / 2, cy - grow / 2, grow, come))
        over.spot(cx - size / 2, cy - size / 2, cx + size / 2, cy + size / 2, 'MODEL', role)
        low = y0 + edge - 4 * ui
        over.shape(guide_text.SYMBOLS[role], x0 + edge, low, 30 * ui, (*INK, come))
        over.text(x0 + edge + 42 * ui, low + 18 * ui, "SYMBOL", 8 * ui, (*color, come), True, apart=1.2 * ui)
        over.text(x0 + edge + 42 * ui, low + 4 * ui, "In pipe drawings" if CHAPTER[role][0] == 'FLUID' else "In circuit drawings" if role != 'BREADBOARD' else "Not part of circuit drawings",
                  9.5 * ui, (*SOFT, come))
    left, right = x0 + (stage + 12 * ui if stage else edge), x1 - edge
    # Buttons sit at the right of the title, or below it where there is no room
    slide = (1 - _smooth(age / 0.3)) * 30 * ui
    top = y1 - edge - 18 * ui
    texts = _actions(role)
    total = sum(over.wide(t[0], 11.5 * ui, 0, True) + 50 * ui for t in texts) - 10 * ui
    name = over.fit(names[role], 22 * ui, right - left, 0, True)
    ends = left + over.wide(name, 22 * ui, 0, True)
    x, y, line = right - total, top - 2 * ui, right - left
    small_too = ends + over.wide(f"{chapter.upper()}  {small}", 9 * ui) + 50 * ui
    title, free = top, x
    if x < ends + 24 * ui:
        x, y, free = left, top - 62 * ui, right
        top -= 38 * ui
    over.fade = _smooth(age / 0.3)
    end = over.text(left + slide, title, name, 22 * ui, (*INK, 1), True)
    if small_too < free:
        over.text(end + 14 * ui, title + 1 * ui, f"{chapter.upper()}  {small}", 9 * ui, (*color, 1), True, apart=1 * ui)
    over.text(left + slide, title - 20 * ui, over.fit(page.line, 12.5 * ui, line), 12.5 * ui, (*SOFT, 1))
    over.fade = 1.0
    under.line([(left, top - 32 * ui), (left + (right - left) * come, top - 32 * ui)], (*color, 0.8))
    under.fan([(left, top - 33 * ui), (left + 60 * ui * come, top - 33 * ui), (left + 56 * ui * come, top - 36 * ui),
               (left, top - 36 * ui)], (*color, 1))
    for text, icon, action, what in texts:
        x = _button(over, x, y, text, icon, action, what, ui, color, (action, what) == texts[-1][2:]) + 10 * ui
    low, high = y0, top - 48 * ui
    count = max(min(int((right - left) / (260 * ui)), 3), 1)
    gap = 18 * ui
    room_wide = (right - left - gap * (count - 1)) / count
    blocks = _blocks(front, body, role, page, color, room_wide, ui)
    tall = columns(body, front, blocks, left, room_wide, gap, count, low, high, age, now['scroll'], ui)
    now['most'] = max(tall + edge - (high - low), 0.0)
    box = left - 10 * ui, low, x1, high + 6 * ui
    front.cut(box)
    _bar(over, x1, low + 10 * ui, high, ui)
    return pictures, box


def columns(body, front, blocks, left, wide, gap, count, low, high, age, move, ui):
    """Draw panels in columns that are about as long as each other. Returns the height of the longest."""
    # Every split of the blocks into columns, for the one whose longest column is shortest
    talls, best = [b[4] for b in blocks], None
    cuts = [()] if count == 1 else [(a,) for a in range(1, len(blocks))] if count == 2 else \
        [(a, b) for a in range(1, len(blocks) - 1) for b in range(a + 1, len(blocks))]
    for cut in cuts:
        marks = (0, *cut, len(blocks))
        most = max(sum(talls[a:b]) + gap * (b - a - 1) for a, b in zip(marks, marks[1:]))
        if best is None or most < best[0] - 1:
            best = most, marks
    order = 0
    for c, (a, b) in enumerate(zip(best[1], best[1][1:])):
        x, y = left + c * (wide + gap), high + move
        for title, jp, icon, tone, block, fill in blocks[a:b]:
            order += 1
            k = _smooth((age - 0.05 * order) / 0.35)
            sx, y_low = x + (1 - k) * 24 * ui, y - block
            if y_low < high + 8 * ui and y > low:
                body.fade = front.fade = k
                holo.panel(body, sx, y_low, sx + wide, y, tone, ui, 0.0, 12, sweep=(age - 0.05 * order) / 0.8 if age < 1.4 else None)
                at = y - 25 * ui
                front.icon(icon, sx + 16 * ui, at - 1 * ui, 11 * ui, (*tone, 1))
                stop = front.text(sx + 35 * ui, at, title, 11.5 * ui, (*INK, 1), True)
                front.text(stop + 9 * ui, at + 0.5 * ui, jp, 8.5 * ui, (*tone, 0.9), apart=2 * ui)
                fill(sx + 16 * ui, at - 10 * ui, sx + wide - 16 * ui)
            y = y_low - gap
    body.fade = front.fade = 1.0
    return best[0]


def _blocks(front, body, role, page, color, wide, ui):
    """The panels of a page: [(title, small title, icon, color, height, what fills it from x, y to a right edge)]."""
    size, step, inner = 11 * ui, 16 * ui, wide - 32 * ui
    head, foot = 35 * ui, 14 * ui
    ink = (*_mix(INK, SOFT, 0.35), 1)
    sheet, out = datasheets.SHEETS[role], []

    def text(title, jp, icon, tone, texts, dots):
        lines = []
        for one in texts:
            name, one = one if isinstance(one, tuple) else (None, one)
            for k, line in enumerate(front.wrap(f"{name}: {one}" if name else one, size, inner - (12 * ui if dots else 0))):
                lines.append((line, k == 0, len(name) + 1 if name and k == 0 else 0))

        def fill(x, y, _right):
            for line, first, bold in lines:
                y -= step
                tx = x
                if dots:
                    if first:
                        front.fan([(tx, y + 1 * ui), (tx + 5 * ui, y + 4 * ui), (tx, y + 7 * ui)], (*tone, 1))
                    tx += 12 * ui
                if bold:
                    tx = front.text(tx, y, line[:bold], size, (*INK, 1), True)
                    line = line[bold:]
                front.text(tx, y, line, size, ink)
        if lines:
            out.append((title, jp, icon, tone, head + step * len(lines) + foot, fill))

    text("What it does", "機能", 'STATE', color, [page.what], False)
    for key in pinout.rows(role):
        high = pinout.tall(front, key, inner, ui)
        out.append(("Pinout" if key == role else f"Pinout: {names[key]}", "端子", 'LINKS', color, head + high + foot,
                    lambda x, y, right, key=key: pinout.draw(front, key, x, y - 2 * ui, right, ui)))
    rows = [(name, front.wrap(value, size, inner * 0.6 - 4 * ui)) for name, value in sheet.specs]
    part = front.wrap(sheet.part, size, inner)
    note = front.wrap(f"Numbers from {sheet.maker}" if sheet.maker else "", 9 * ui, inner)
    names_wide = inner * 0.4 - 6 * ui
    rows = [(front.wrap(name, size, names_wide), value) for name, value in rows]

    def specs(x, y, right):
        for line in part:
            y -= step
            front.text(x, y, line, size, (*color, 1) if sum(color) < 1.6 else (*_mix(color, INK, 0.35), 1), True)
        y -= 7 * ui
        for k, (name, value) in enumerate(rows):
            deep = max(len(name), len(value)) * step + 5 * ui
            if k % 2 == 0:
                body.box(x - 7 * ui, y - deep, right + 7 * ui, y, (*color, 0.09), 3 * ui)
            for n, line in enumerate(name):
                front.text(x, y - (n + 1) * step + 2 * ui, line, size, (*SOFT, 1))
            for n, line in enumerate(value):
                front.text(x + inner * 0.4, y - (n + 1) * step + 2 * ui, line, size, (*INK, 1))
            y -= deep
        y -= 3 * ui
        for line in note:
            y -= 13 * ui
            front.text(x, y, line, 9 * ui, (*SOFT, 1))
    out.append(("Specs", "仕様", 'TUNE', color, head + step * len(part) + 10 * ui + sum(max(len(n), len(v)) * step + 5 * ui for n, v in rows)
                + 13 * ui * len(note) + foot, specs))
    text("Part numbers", "型番", 'TARGET', color, sheet.others, True)
    text("In this simulation", "計算", 'STATE', color, sheet.here, True)
    text("Use it for", "用途", 'TARGET', color, page.uses, True)
    text("Where it fits best", "特徴", 'BOOK', color, [page.niche], False)
    text("Watch out for", "注意", 'WARNING', WARM, page.caveats, True)
    text("Settings that matter", "設定", 'TUNE', color, [(_field(role, key), one) for key, one in page.settings.items()], True)

    def chips(x, y, right):
        for other in page.related:
            y -= 31 * ui
            _chip(front, x, y, right - x, names[other], other, ui)
    out.append(("Goes well with", "関連", 'LINKS', color, head + 31 * ui * len(page.related) + foot, chips))
    return out


def _chip(pen, x, y, wide, text, role, ui, lit=None):
    lit, color = _lit(('LINK', role)) if lit is None else lit, CHAPTER[role][3]
    pen.box(x, y, x + wide, y + 23 * ui, (*_mix(WHITE, color, 0.3 * lit), 1), 11 * ui, (*color, 0.45 + 0.55 * lit),
            (*_mix(ICE, color, 0.1 + 0.4 * lit), 1))
    pen.shape(guide_text.SYMBOLS[role], x + 10 * ui, y + 4 * ui, 15 * ui, (*_mix(INK, color, 0.4), 1))
    pen.text(x + 33 * ui, y + 7.5 * ui, text, 11 * ui, (*INK, 1), True)
    pen.icon('NEXT', x + wide - (18 - 4 * lit) * ui, y + 7.5 * ui, 8 * ui, (*color, 1))
    pen.spot(x, y, x + wide, y + 23 * ui, 'LINK', role)


@timed("Parts Guide")
@views.here
def draw():
    context = bpy.context
    space = context.space_data
    if space.tree_type != EDITOR:
        return
    if not bpy.app.timers.is_registered(_animate):
        now['tick'] = time.perf_counter()
        bpy.app.timers.register(_animate, first_interval=0.02)
    ui, region = context.preferences.system.ui_scale, context.region
    x0, y0, x1, y1 = margins(context)
    back, under, over, items, body, front = (Canvas(ui) for _ in range(6))
    backdrop(back, 0, 0, region.width, region.height)
    rail, side, box = RAIL * ui if x1 - x0 > 440 * ui else 0, None, None
    now['side'] = 0.0
    if rail:
        side = _rail(over, items, x0, y0, x0 + rail, y1, ui)
    room = x0 + rail, y0, x1, y1
    from . import added
    if added.page(EDITOR):
        added.paint(back, room, ui, region, bool(rail))
        over.draw(1.4)
        items.draw(1.4)
        over.spots += items.spots
        _canvas[region.as_pointer()] = over
        return
    if now['page']:
        pictures, box = _detail(under, over, body, front, now['page'], room, ui)
    else:
        pictures = _home(under, over, room, ui)
    back.draw(1.0)
    under.draw(1.2)
    body.draw(1.2, clip=box)
    for role, x, y, size, fade in pictures:
        lit = _lit(('PART', role)) if not now['page'] else 0.35 + 0.65 * _lit(('MODEL', role))
        sweep = 2.0
        if now['page']:
            since = (now['clock'] - now['opened']) % 4.0
            sweep = 1.3 - since * 1.8
        elif lit > 0.01:
            sweep = 1.3 - 2.8 * lit if now['pick'] == ('PART', role) else 2.0
        _stamp(_picture(_looks(role) if now['page'] else role, _turn.get(role, 0.0) + START, lit, max(sweep, -2.0)), x, y, size, fade)
    front.draw(1.4, clip=box)
    over.draw(1.4)
    items.draw(1.4, clip=side)
    over.spots = front.spots + over.spots + items.spots
    _canvas[region.as_pointer()] = over


START = math.radians(-32)


# ---- movement

def places():
    return [(w, a) for w in bpy.context.window_manager.windows for a in w.screen.areas
            if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type == EDITOR]


def step(seconds):
    """Move everything on by that many seconds. Returns whether anything still moves."""
    now['clock'] += seconds
    busy, near = False, 1 - math.exp(-seconds * 11)
    if now['pick']:
        _ease.setdefault(now['pick'], 0.0)
    for what, value in list(_ease.items()):
        goal = 1.0 if what == now['pick'] else 0.0
        value += (goal - value) * near
        if abs(goal - value) < 0.004:
            value = goal
        else:
            busy = True
        _ease[what] = value
        if not value and not goal:
            del _ease[what]
    still = bpy.context.window_manager.flow_guide_still
    spin = now['page'] if now['page'] else now['pick'][1] if now['pick'] and now['pick'][0] == 'PART' else None
    for role in {*_turn, *((spin,) if spin else ())}:
        angle = _turn.get(role, 0.0)
        if role == spin and not still:
            angle += seconds * (0.55 + 0.9 * _lit(('MODEL', role)) if now['page'] else 1.5)
            busy = True
        else:       # back to the front, the short way around
            angle = (angle + math.pi) % (2 * math.pi) - math.pi
            angle -= angle * near * 0.7
            busy |= abs(angle) > 0.003
        _turn[role] = angle
        if role != spin and abs(angle) <= 0.003:
            del _turn[role]
    now['goal'] = min(max(now['goal'], 0.0), now['most'])
    move = now['goal'] - now['scroll']
    now['scroll'] = now['goal'] if abs(move) < 0.5 else now['scroll'] + move * (1 - math.exp(-seconds * 16))
    fresh = min(now['clock'] - now['opened'], now['clock'] - now['home']) < 1.6
    return busy or abs(move) >= 0.5 or fresh or now['page'] is not None and not still


@timed("Parts Guide timer")
def _animate():
    found = places()
    if not found:
        _pictures.clear()
        return None
    return 1 / 40 if any(views.each(found, _move)) else 0.15


def _move(area):
    at = time.perf_counter()
    busy = step(min(at - now['tick'], 0.1))
    now['tick'] = at
    if busy:
        area.tag_redraw()
    return busy


def _redraw(*_):
    now['goal'] = now['scroll'] = 0.0
    for _window, area in places():
        area.tag_redraw()


def turn_to(role):
    """Open the page of a part, or the home page with None."""
    from . import added
    added.close()
    now.update(page=role, scroll=0.0, goal=0.0, pick=None, added=None)
    now['opened' if role else 'home'] = now['clock']
    if role:
        _turn[role] = -1.2      # it swings in
    _redraw()


def show(context, role=None, area=None, fresh=False):
    """Open the guide at a part. A guide that is open already takes the page, so that the editor which asks stays as it is.

    area: the node editor that asks, which is turned to the guide when there is none. fresh: turn it in any case.
    """
    from . import bench_view
    asks = area or (context.area if context.area and context.area.type == 'NODE_EDITOR' else None)
    bench = asks is not None and asks.spaces.active.tree_type == bench_view.EDITOR
    if not fresh:
        found = sorted(places(), key=lambda row: (row[1] != asks, row[0] != context.window))
        if found:
            views.enter(found[0][1])
            if found[0][1] != asks:
                now.update({'from': 'BENCH' if bench else None, 'back': False})
            turn_to(role)
            return True
    from . import desk
    area = desk.place(context, EDITOR) if asks is None or asks == context.area else asks
    if area is None:
        return False
    views.enter(area)
    if area.spaces.active.tree_type != EDITOR:
        bench = area.spaces.active.tree_type == bench_view.EDITOR
        now.update({'from': 'BENCH' if bench else None, 'back': bench})
        turn(area, EDITOR)
    turn_to(role)
    return True


_bars = {}      # {area: whether its sidebar and toolbar were open in the network}


def own():
    """The sub tabs beside the network. An oscilloscope counts only where it was opened as a tab."""
    from . import bench_view, chem_view, extend_view, home, loads_view, modules_view, schematic_view
    return {home.EDITOR, schematic_view.EDITOR, loads_view.EDITOR, EDITOR, bench_view.EDITOR, modules_view.EDITOR, extend_view.EDITOR, chem_view.EDITOR}


def tabbed(area):
    """Whether an oscilloscope is a sub tab, and not an editor of its own beside the 3D view or in a window."""
    from . import desk
    if area.as_pointer() in _bars or desk.framed(desk.window_of(area)):
        return True
    # A file that was saved like that: it is the tab when the screen has no other editor with the tabs
    areas = next((w.screen.areas for w in bpy.context.window_manager.windows if area in w.screen.areas[:]), ())
    return len(areas) > 1 and not any(a.type == 'NODE_EDITOR' and a.spaces.active.tree_type in own() | {nodes.TREE} for a in areas)


def turn(area, editor):
    """Change what a node editor shows. The sub tabs need no sidebar and no toolbar."""
    space, key, tabs = area.spaces.active, area.as_pointer(), own() | {SCOPE}
    if space.tree_type not in tabs:
        _bars[key] = space.show_region_ui, space.show_region_toolbar
    from . import desk
    if desk.framed(desk.window_of(area)):
        area.ui_type = editor       # the same, and the title of the window follows
    else:
        space.tree_type = editor
    want = (False, False) if editor in tabs or desk.framed(desk.window_of(area)) else _bars.pop(key, (True, False))
    for name, value in zip(("show_region_ui", "show_region_toolbar"), want):
        if getattr(space, name) != value:       # setting the same again can open a bar that is about to close
            setattr(space, name, value)


def leave(area):
    turn(area, nodes.TREE)


class FlowGuideTree(bpy.types.NodeTree):
    """What each part does, what it is good for and what to watch out for"""
    bl_idname = EDITOR
    bl_label = "Parts Guide"
    bl_icon = 'HELP'


class FLOW_OT_guide(bpy.types.Operator):
    bl_idname = "flow_sim.guide"
    bl_label = "Parts Guide"
    bl_description = "Read what each part does, what it is good for and what to watch out for"
    role: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, _context, props):
        return f"Read about this part in the Parts Guide: {names[props.role]}" if props.role in names else cls.bl_description

    def execute(self, context):
        if not show(context, self.role or None, fresh=not self.role and context.area is not None and context.area.type == 'NODE_EDITOR'):
            self.report({'WARNING'}, "Open a node editor first, for example in the Sim tab")
            return {'CANCELLED'}
        return {'FINISHED'}


class FLOW_OT_network(bpy.types.Operator):
    bl_idname = "flow_sim.network"
    bl_label = "Network"
    bl_description = "The nodes and wires of your parts"

    def execute(self, context):
        from . import added, desk
        area = desk.place(context, nodes.TREE)
        if area is None:
            return {'CANCELLED'}
        if area.spaces.active.tree_type != nodes.TREE:
            leave(area)
            desk.fit(area)
        else:
            views.enter(area)
            added.close()
        return {'FINISHED'}


class FLOW_OT_guide_watch(bpy.types.Operator):
    """Follows the mouse over the guide, and ends when it leaves"""
    bl_idname = "flow_sim.guide_watch"
    bl_label = "Parts Guide"
    bl_options = {'INTERNAL'}
    seen = -1.0         # when the running one last got an event

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return space and space.type == 'NODE_EDITOR' and space.tree_type == EDITOR and context.region.type == 'WINDOW'

    def invoke(self, context, event):
        touch()
        cls = FLOW_OT_guide_watch
        if time.perf_counter() - cls.seen < 0.5:
            return {'PASS_THROUGH'}
        self.area, self.region = context.area, context.region
        views.enter(self.area)
        self.view = views.key()
        done = self.modal(context, event)
        if 'FINISHED' in done:
            return done
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL', *(done & {'PASS_THROUGH'})}

    def _over(self, context, event):
        """Where the mouse is in the guide, or None outside of it."""
        from . import desk
        area = next((a for a in context.screen.areas if a == self.area), None)
        if area is None or area.type != 'NODE_EDITOR' or area.spaces.active.tree_type != EDITOR:
            return None
        x, y = event.mouse_x - self.region.x, event.mouse_y - self.region.y
        if not (0 <= x < self.region.width and 0 <= y < self.region.height) or desk.covers(area, x, y):
            return None
        for other in area.regions:
            if other.type != 'WINDOW' and other.width > 1 and other.height > 1 \
                    and 0 <= event.mouse_x - other.x < other.width and 0 <= event.mouse_y - other.y < other.height:
                return None
        return x, y

    def cancel(self, _context):
        FLOW_OT_guide_watch.seen = -1.0
        views.back(self.view)
        now['pick'] = None

    def modal(self, context, event):
        views.back(self.view)
        spot = self._over(context, event)
        if spot is None:
            self.cancel(context)
            return {'FINISHED', 'PASS_THROUGH'}
        FLOW_OT_guide_watch.seen = time.perf_counter()
        from . import added
        done = added.mouse(self, context, event, spot)
        if done:
            now['pick'] = None
            return done
        pen = _canvas.get(self.region.as_pointer())
        found = pen.hit(*spot) if pen else None
        pick = (found[4], found[5]) if found else None
        if pick != now['pick']:
            now['pick'] = pick
            self.area.tag_redraw()
        kind = event.type
        if kind in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'TRACKPADPAN'}:
            move = 90 * context.preferences.system.ui_scale * (1 if kind == 'WHEELDOWNMOUSE' else -1)
            move = event.mouse_y - event.mouse_prev_y if kind == 'TRACKPADPAN' else move
            if added.roll(now, spot, move):
                self.area.tag_redraw()
            else:
                now['goal'] += move
            return {'RUNNING_MODAL'}
        if kind == 'LEFTMOUSE':
            if event.value == 'PRESS' and pick:
                self._click(context, *pick)
            return {'RUNNING_MODAL'}
        if kind in {'ESC', 'BACK_SPACE', 'BUTTON4MOUSE'} and event.value == 'PRESS' and now['page']:
            if now['back']:
                self._click(context, 'RETURN', "")
            else:
                turn_to(None)
            return {'RUNNING_MODAL'}
        if kind in {'LEFT_ARROW', 'RIGHT_ARROW'} and event.value == 'PRESS' and now['page']:
            turn_to(ORDER[(ORDER.index(now['page']) + (1 if kind == 'RIGHT_ARROW' else -1)) % len(ORDER)])
            return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}

    def _click(self, context, action, what):
        from . import added
        if added.click(context, action, what):
            return
        if action in {'PART', 'LINK'}:
            turn_to(what)
        elif action == 'CHAPTER':
            now['chapter'] = what
            turn_to(None)
        elif action == 'HOME':
            turn_to(None)
        elif action == 'ADD':
            add(context, what)
        elif action in {'RETURN', 'PUT'}:
            from . import bench_view
            if action == 'RETURN' or not bench_view.places():      # a breadboard that is open already takes the part
                bench_view.show(context, self.area)
            if action == 'PUT':
                bench_view.take(guide_text.bench_kind(what))


def add(context, role):
    """Put a part into the scene from the guide."""
    if context.mode != 'OBJECT':
        return
    bpy.ops.flow_sim.add_model('INVOKE_DEFAULT', model=role if role in model.TUBES else models.usual(role))
    nodes.schedule(survey=True)
    bpy.ops.ed.undo_push(message=f"Add {names[role]}")
    now['added'] = role


def electric():
    """(operator, icon, editor) of the views inside of the Electric tab."""
    from . import bench_view, schematic_view
    return (("flow_sim.schematic", 'SNAP_GRID', schematic_view.EDITOR), ("flow_sim.bench", 'MESH_GRID', bench_view.EDITOR), ("flow_sim.scope_tab", 'FORCE_HARMONIC', SCOPE), ("flow_sim.guide", 'HELP', EDITOR))


def tabs():
    """(operator, icon, editors) of every sub tab, the most important ones first."""
    from . import chem_view, extend_view, home, loads_view, modules_view
    return (("flow_sim.home", 'HOME', {home.EDITOR}), ("flow_sim.network", 'NODETREE', {nodes.TREE}), ("flow_sim.electric", 'FORCE_CHARGE', {row[2] for row in electric()}),
            ("flow_sim.chemistry", 'MOD_FLUIDSIM', {chem_view.EDITOR}), ("flow_sim.structure", 'MOD_BUILD', {loads_view.EDITOR}),
            ("flow_sim.modules", 'ASSET_MANAGER', {modules_view.EDITOR}), ("flow_sim.extensions", 'PREFERENCES', {extend_view.EDITOR}))


def roomy(width, kind):
    """Whether the views of the Electric tab stand beside the tabs in a header of that many units. Otherwise they are in its menu."""
    return width > 1360 and any(kind == row[2] for row in electric())


def split(width, kind):
    """(the sub tabs that are buttons, those in the menu) for a header of that many units. The open one is always a button."""
    rows = tabs()
    fits = min(max(int((width - (910 if roomy(width, kind) else 430)) / 118), 2), len(rows))
    first = list(rows[:fits])
    if not any(kind in row[2] for row in first):
        first[-1] = next(row for row in rows if kind in row[2])
    return first, [row for row in rows if row not in first]


class FLOW_MT_tabs(bpy.types.Menu):
    bl_idname = "FLOW_MT_tabs"
    bl_label = "More"
    bl_description = "The other views of the Sim tab"

    def draw(self, context):
        for name, icon, _editors in split(context.area.width / context.preferences.system.ui_scale, context.space_data.tree_type)[1]:
            self.layout.operator(name, icon=icon)


class FLOW_MT_electric(bpy.types.Menu):
    bl_idname = "FLOW_MT_electric"
    bl_label = "Electric"
    bl_description = "Schematic, Breadboard, Oscilloscope and Parts Guide"

    def draw(self, _context):
        for name, icon, _editor in electric():
            self.layout.operator(name, icon=icon)


class FLOW_OT_electric(bpy.types.Operator):
    bl_idname = "flow_sim.electric"
    bl_label = "Electric"
    bl_description = "Everything for circuits: Schematic, Breadboard, Oscilloscope and Parts Guide. Opens the one that you used last"

    def execute(self, context):
        if context.area:
            views.enter(context.area)
        kind = context.space_data.tree_type if context.space_data and context.space_data.type == 'NODE_EDITOR' else None
        if any(kind == row[2] for row in electric()):
            return {'FINISHED'}
        name = next((row[0] for row in electric() if row[2] == now['electric']), "flow_sim.bench")
        return getattr(bpy.ops.flow_sim, name.partition(".")[2])()


def draw_tabs(self, context):
    """The sub tabs, at the left of the header."""
    from . import desk, extend_view, updater
    kind = context.space_data.tree_type
    if kind not in own() | {nodes.TREE} and not (kind == SCOPE and tabbed(context.area)):
        return
    self.layout.separator(factor=0.6)
    if desk.framed(context.window):         # its menu leads to the views
        return options(self.layout, context)
    if not desk.inline():
        row = self.layout.row(align=True)
        row.scale_x = 1.12
        row.operator("flow_sim.extensions", icon='PREFERENCES', depress=kind == extend_view.EDITOR)
        row.operator("flow_sim.open_view", icon='WINDOW')
        updater.draw_notice(self.layout)
        self.layout.separator(factor=1.2)
        return options(self.layout, context)
    row = self.layout.row(align=False)
    row.scale_x = 1.12
    width = context.area.width / context.preferences.system.ui_scale
    (first, more), wide, inside = split(width, kind), roomy(width, kind), [r for r in electric() if r[2] == kind]
    if inside:
        with views.at(context.area):
            now['electric'] = kind
    for name, icon, editors in first:
        if name != "flow_sim.electric":
            row.operator(name, icon=icon, depress=kind in editors)
            continue
        part = row.row(align=True)
        part.operator(name, icon=icon, depress=kind in editors)
        if wide:
            for view, sign, editor in electric():
                part.operator(view, icon=sign, depress=kind == editor)
        elif inside:
            part.menu("FLOW_MT_electric", text={'flow_sim.schematic': "Schematic", 'flow_sim.bench': "Breadboard", 'flow_sim.scope_tab': "Oscilloscope", 'flow_sim.guide': "Parts Guide"}[inside[0][0]])
        else:
            part.menu("FLOW_MT_electric", text="", icon='DOWNARROW_HLT')
    if more:
        self.layout.menu("FLOW_MT_tabs")
    updater.draw_notice(self.layout)
    self.layout.separator(factor=1.2)
    options(self.layout, context)


def options(layout, context):
    """What the open view has to offer, for a header or a menu."""
    from . import added, bench_view, chem_view, extend_view, loads_view, modules_view, schematic_view
    kind = context.space_data.tree_type
    added.header(layout, context)
    if kind == nodes.TREE:
        layout.popover("FLOW_PT_scenery", text="", icon='COLOR')
    if kind == bench_view.EDITOR:
        bench_view.draw_header(layout, context)
    if kind == schematic_view.EDITOR:
        schematic_view.draw_header(layout, context)
    if kind == modules_view.EDITOR:
        modules_view.draw_header(layout, context)
    if kind == chem_view.EDITOR:
        chem_view.draw_header(layout, context)
    if kind == loads_view.EDITOR:
        loads_view.draw_header(layout, context)
    if kind == extend_view.EDITOR:
        extend_view.draw_header(layout, context)
    if kind == EDITOR:
        window = context.window_manager
        layout.prop(window, "flow_guide_search", text="", icon='VIEWZOOM')
        layout.prop(window, "flow_guide_still", text="", icon='PAUSE')
        full = layout.operator("screen.screen_full_area", text="Normal Size" if context.screen.show_fullscreen else
                                    "Fill Window", icon='FULLSCREEN_EXIT' if context.screen.show_fullscreen else 'FULLSCREEN_ENTER')
        full.use_hide_panels = False


CLASSES = (FLOW_MT_tabs, FLOW_MT_electric, FLOW_OT_electric, FlowGuideTree, FLOW_OT_guide, FLOW_OT_network, FLOW_OT_guide_watch)
_handle, _keys = None, []


def start():
    global _handle
    window = bpy.types.WindowManager
    window.flow_guide_search = bpy.props.StringProperty(name="Search", description="Find parts by any word on their page, such as heat or dim",
                                                        update=_search, options={'SKIP_SAVE', 'TEXTEDIT_UPDATE'})
    window.flow_guide_still = bpy.props.BoolProperty(name="Hold Still", description="Stop the models from turning",
                                                     options={'SKIP_SAVE'})
    if not bpy.app.background:
        _handle = bpy.types.SpaceNodeEditor.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL')
    bpy.types.NODE_HT_header.prepend(draw_tabs)
    keys = bpy.context.window_manager.keyconfigs.addon
    if keys:
        table = keys.keymaps.new(name="Node Editor", space_type='NODE_EDITOR')
        for kind, value in (('MOUSEMOVE', 'ANY'), ('LEFTMOUSE', 'PRESS'), ('WHEELUPMOUSE', 'PRESS'), ('WHEELDOWNMOUSE', 'PRESS')):
            _keys.append((table, table.keymap_items.new(FLOW_OT_guide_watch.bl_idname, kind, value, head=True)))


def _search(_self, _context):
    if now['page']:
        turn_to(None)
    now['home'] = now['clock'] - 1.0
    _redraw()


def stop():
    global _handle
    FLOW_OT_guide_watch.seen = -1.0
    if bpy.app.timers.is_registered(_animate):
        bpy.app.timers.unregister(_animate)
    for _window, area in places():
        leave(area)
    for table, item in _keys:
        table.keymap_items.remove(item)
    _keys.clear()
    bpy.types.NODE_HT_header.remove(draw_tabs)
    if _handle:
        bpy.types.SpaceNodeEditor.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
    for store in (_shapes, _pictures, _shaders, _canvas, _ease, _turn, _bars):
        store.clear()
    del bpy.types.WindowManager.flow_guide_search, bpy.types.WindowManager.flow_guide_still
