# SPDX-License-Identifier: GPL-3.0-or-later
"""The breadboard from above: a node editor of its own, drawn by the add-on, where parts and wires are placed by hand.

What it shows are the objects on the bench. Every change goes straight to their places, so the models in 3D follow.
"""
import math
import time
from types import SimpleNamespace

import bpy
import numpy as np
from bpy.app.handlers import persistent
from bpy.props import EnumProperty, StringProperty

from . import added, bench, bench_make, bench_plans, boards, brain, check, display, fix, guide, guide_text, holo, hover, leads, live, components, model, models, nodes, pin_label, pin_menu, pinout, scenery, signals, views
from .canvas import Canvas, clipped, margins, stencil
from .canvas import step as step_of
from .guide import CYAN, ICE, INK, SOFT, WARM, WHITE, _mix
from .pace import timed

EDITOR = 'FlowBenchTree'
LOOSE = {'SUPPLY', 'BLOCK9V', 'FOURAA', 'LIPO', 'MOTOR', 'BOARD'}      # these lie beside the breadboard
CARDS = {'NPN': "NPN", 'MOSFET': "FET", 'TEMPERATURE': "TEMP", 'LIGHT': "LIGHT", 'DISTANCE': "DIST", 'MOTION': "MOVE",
         'MOISTURE': "SOIL", 'LEVEL': "LEVEL", 'FLOW': "FLOW", 'PRESSURE': "PSI", 'PH': "pH", 'PROBE': "TEMP", 'SALT': "EC"}     # they stand on edge, so from above they get a card
GLOWS = {'RED': (1.0, 0.2, 0.12), 'YELLOW': (1.0, 0.78, 0.1), 'GREEN': (0.15, 0.9, 0.3), 'BLUE': (0.2, 0.5, 1.0),
         'WHITE': (0.75, 0.9, 1.0)}
CAPS = (('D', "digital output"), ('P', "PWM"), ('A', "analog input"), ('U', "pull-up"))
RAIL, TILE = 208, 106       # width of the list of groups, and of a part in the grid
SHORT = {'HIGH': "ON", 'LOW': "OFF", 'BLINK': "BLINK", 'PWM': "PWM", 'FADE': "FADE", 'RULE': "RULE", 'FOLLOW': "FOLLOW",
         'PULLUP': "PULL UP"}

# Where the view is, in steps on the bench, and what the mouse does there
now = views.Own({'x': 31.0, 'y': 2.0, 'zoom': 0.0, 'pick': None, 'mouse': None, 'tool': None, 'turn': 0, 'open': 'BOARDS', 'drag': None,
       'note': "", 'region': None, 'menu': None,
       'scroll': 0.0, 'most': 0.0, 'rail': 0.0, 'rail_most': 0.0, 'tray': (0.0, 0.0, 0.0), 'spun': 0.0,
       'code': "", 'side': 1e9}, fresh={'pick', 'mouse', 'tool', 'drag', 'menu', 'region', 'note'})       # the board whose program is open, and where that panel begins
_rode = [0.0]       # when the dots in the wires last moved, for all views together
_spin = {}          # {page: [how far its model in the grid is turned, how lit up it is]}
_shapes, _bounds, _canvas, _rides = {}, {}, {}, {}


# ---- places on the screen

class Eye:
    """Turns places on the bench into places on the screen and back."""

    def __init__(self, region, ui):
        self.region, self.ui = region, ui
        self.z = max(now['zoom'], 1.0) * ui
        self.cx, self.cy = region.width / 2, region.height / 2

    def to(self, x, y):
        return self.cx + (x - now['x']) * self.z, self.cy + (y - now['y']) * self.z

    def back(self, px, py):
        return now['x'] + (px - self.cx) / self.z, now['y'] + (py - self.cy) / self.z


def places():
    return [(w, a) for w in bpy.context.window_manager.windows for a in w.screen.areas
            if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type == EDITOR]


def redraw():
    if not bpy.app.background:
        for _window, area in places():
            area.tag_redraw()


def loose(kind, board='UNO'):
    return kind in LOOSE or kind == 'CONTROLLER' and not boards.BOARDS[board].plugs


def bounds(kind, board='UNO', turn=0):
    """(left, low, right, high) of a model around its first leg, in steps. Not for parts with two free ends."""
    key = kind, board if kind == 'CONTROLLER' else ''
    if key not in _bounds:
        verts = np.array(bench_make.usual(kind, board).verts)
        _bounds[key] = (*verts[:, :2].min(0), *verts[:, :2].max(0))
        if kind in CARDS:
            _bounds[key] = -1.0, 0.0, 3.0, 4.4
    x0, y0, x1, y1 = _bounds[key]
    a, b = bench._turned(x0, y0, turn), bench._turned(x1, y1, turn)
    return min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])


def rect(place):
    x0, y0, x1, y1 = bounds(place.kind, place.board, place.turn)
    return place.x + x0, place.y + y0, place.x + x1, place.y + y1


# ---- where something fits

class Room:
    """Which holes are empty, without the objects in but."""

    def __init__(self, found, but=()):
        self.found = [o for o in found if o not in but]
        self.layout = bench.Layout(self.found)
        self.plugs, self.sockets = {}, {}
        for obj in self.found:
            b = obj.flow_bench
            into = self.sockets if loose(b.kind, b.board) else self.plugs
            for k, (x, y, _side, _label) in enumerate(bench.legs(obj)):
                into[x, y] = obj, k
        self.solid = [rect(o.flow_bench) for o in self.found if loose(o.flow_bench.kind, o.flow_bench.board)]

    def empty(self, x, y):
        """Whether a leg or the end of a wire can go there."""
        return (x, y) not in self.plugs and ((x, y) in self.sockets or self.layout.on_board(x, y))

    def fits(self, place):
        kind = place.kind
        if loose(kind, place.board):
            x0, y0, x1, y1 = rect(place)
            return not any(x0 < b[2] and b[0] < x1 and y0 < b[3] and b[1] < y1 for b in self.solid)
        legs = bench.legs_of(kind, place)
        spots = [(x, y) for x, y, _side, _label in legs]
        if not bench.KINDS[kind].reach:     # turned across the ditch, a strip would join two legs that belong apart
            sides = {}
            if any(sides.setdefault(self.layout.net(x, y), side) != side for x, y, side, _label in legs):
                return False
        return len(set(spots)) == len(spots) and all(self.empty(*p) and (bench.KINDS[kind].reach or p not in self.sockets) for p in spots)

    def near(self, place, far=5):
        """Move a place to the closest one where it fits. Returns whether there is one."""
        if self.fits(place):
            return True
        if loose(place.kind, place.board):
            return False
        x, y = place.x, place.y
        for dx, dy in sorted(((a, b) for a in range(-far, far + 1) for b in range(-far, far + 1)), key=lambda d: (d[0] ** 2 + d[1] ** 2, d)):
            place.x, place.y = x + dx, y + dy
            if self.fits(place):
                return True
        place.x, place.y = x, y
        return False

    def hole(self, x, y, far=0.75):
        """The hole or socket at a place, whether it is empty or not."""
        spot = round(x), round(y)
        if math.hypot(spot[0] - x, spot[1] - y) <= far and (spot in self.plugs or spot in self.sockets or self.layout.on_board(*spot)):
            return spot
        return None

    def landing(self, x, y):
        """Where the end of a wire goes when it is let go here."""
        spot = self.hole(x, y)
        if spot is None or self.empty(*spot):
            return spot
        return bench.free_near(self.layout, self.plugs, *spot)


def ghost(kind, x, y, x2=0, y2=0, turn=0, board='UNO'):
    return SimpleNamespace(kind=kind, x=x, y=y, x2=x2, y2=y2, turn=turn, board=board)


# ---- what is under the mouse

def _distance(p, a, b):
    ax, ay, bx, by = *a, *b
    long = (bx - ax) ** 2 + (by - ay) ** 2
    k = min(max(((p[0] - ax) * (bx - ax) + (p[1] - ay) * (by - ay)) / long, 0), 1) if long else 0
    return math.hypot(p[0] - ax - k * (bx - ax), p[1] - ay - k * (by - ay))


def pick(scene, x, y):
    """(what, object, leg or place) at a place on the bench: END, PIN, PART, HOLE, BOARD or None."""
    found = bench.items(scene)
    room = Room(found)
    ends, best = [], None
    for obj in found:
        b = obj.flow_bench
        if bench.KINDS[b.kind].reach:
            chosen = obj.select_get()
            for k, (ex, ey, _side, _label) in enumerate(bench.legs(obj)):
                far = math.hypot(ex - x, ey - y)
                if far < 0.6:
                    ends.append((far - 0.3 * chosen, obj.name, k))
    if ends:
        _far, name, k = min(ends)
        return 'END', name, k
    for obj in found:
        if obj.flow_bench.kind == 'CONTROLLER':
            for k, (px, py, _side, _label) in enumerate(bench.legs(obj)):
                if math.hypot(px - x, py - y) < 0.6:
                    return 'PIN', obj.name, k
    for obj in found:       # wires lie on top of the rest
        b = obj.flow_bench
        if bench.KINDS[b.kind].reach:
            path = bench_make.wire_path(b)[:, :2] if b.kind == 'WIRE' else [(b.x, b.y), (b.x2, b.y2)]
            far = min(_distance((x, y), p, q) for p, q in zip(path, path[1:]))
            limit = 0.55 if b.kind == 'WIRE' else 1.0
            if far < limit and (best is None or far / limit < best[0]):
                best = far / limit, obj.name
    if best:
        return 'PART', best[1], None
    spot = room.hole(x, y, 0.55)
    if spot and spot in room.sockets and spot not in room.plugs:
        return 'HOLE', room.sockets[spot][0].name, spot
    small = [(r, o) for r, o in ((rect(o.flow_bench), o) for o in found if o.flow_bench.kind != 'BOARD' and not bench.KINDS[o.flow_bench.kind].reach)
             if r[0] <= x <= r[2] and r[1] <= y <= r[3]]
    if small:
        obj = min(small, key=lambda row: (row[0][2] - row[0][0]) * (row[0][3] - row[0][1]))[1]
        near = [(math.hypot(leg[0] - x, leg[1] - y), k) for k, leg in enumerate(bench.legs(obj))]
        far, k = min(near) if near else (9, 0)
        return 'PART', obj.name, k if far < 0.45 and obj.flow_bench.kind not in bench.TOGGLES else None
    if spot:
        return 'HOLE', "", spot
    for obj in found:
        r = rect(obj.flow_bench)
        if obj.flow_bench.kind == 'BOARD' and r[0] <= x <= r[2] and r[1] <= y <= r[3]:
            return 'BOARD', obj.name, None
    return None


# ---- values

def values(scene):
    """{(part name, leg): (volts, amps in, most amps in a pulse)} at the playhead."""
    field = scene.flow_net.electric_field
    return display.pins_of(field, scene.frame_current) if field else {}


def row_of(scene, name):
    field = scene.flow_net.electric_field
    return display.row_of(field, name, scene.frame_current) if field else None


def net_volts(found, net, pins):
    """The volts of a strip, or None while nothing that runs is plugged in."""
    for obj, leg, *_rest in bench.nets(found).get(net, ()):
        if (obj.name, leg) in pins:
            return pins[obj.name, leg][0]
    return None


# ---- drawing

def _look(tone):
    return tuple(max(c, 0.0) ** (1 / 2.2) for c in tone)


def _from_above(obj):
    """The model seen from above, as triangles for the graphics card, with places in steps."""
    from gpu_extras.batch import batch_for_shader
    import gpu
    key = obj.data.get('flow_body')
    if _shapes.get(obj.name, (None,))[0] != key:
        mesh = obj.data
        mesh.calc_loop_triangles()
        n = len(mesh.loop_triangles)
        spots, faces = np.empty(len(mesh.vertices) * 3, 'f'), np.empty(n * 3, 'i')
        paint, normals = np.empty(n, 'i'), np.empty(n * 3, 'f')
        mesh.vertices.foreach_get("co", spots)
        mesh.loop_triangles.foreach_get("vertices", faces)
        mesh.loop_triangles.foreach_get("material_index", paint)
        mesh.loop_triangles.foreach_get("normal", normals)
        corners, normals = spots.reshape(-1, 3)[faces.reshape(-1, 3)] / bench.STEP, normals.reshape(-1, 3)
        up = normals[:, 2] > 0.02
        order = np.argsort(corners[up][:, :, 2].max(1), kind='stable')
        tones = np.array([_look(models.MATERIALS.get(m.name.removeprefix("Flow "), ((0.5, 0.5, 0.5),))[0]) if m else (0.5, 0.5, 0.5)
                          for m in mesh.materials])
        light = 0.62 + 0.38 * np.clip(normals @ (-0.25, 0.35, 0.9), 0, 1)
        color = np.ones((n, 4), 'f')
        color[:, :3] = np.clip(tones[paint] * light[:, None], 0, 1)
        flat = corners[up][order].reshape(-1, 3).copy()
        flat[:, 2] = 0
        batch = batch_for_shader(gpu.shader.from_builtin('SMOOTH_COLOR'), 'TRIS',
                                 {"pos": flat, "color": np.repeat(color[up][order], 3, axis=0)})
        if len(_shapes) > 400:
            _shapes.clear()
        _shapes[obj.name] = key, batch
    return _shapes[obj.name][1]


def _stamp(eye, obj):
    import gpu
    b = obj.flow_bench
    x, y = eye.to(b.x, b.y)
    batch, shader = _from_above(obj), gpu.shader.from_builtin('SMOOTH_COLOR')
    gpu.matrix.push()
    gpu.matrix.translate((x, y))
    gpu.matrix.scale((eye.z, eye.z))
    shader.bind()
    batch.draw(shader)
    gpu.matrix.pop()


def _ribbon(pen, points, wide, color, low=None):
    """A thick line with round ends."""
    pts = np.array(points, float)
    way = np.gradient(pts, axis=0)
    way /= np.maximum(np.sqrt((way * way).sum(1)), 1e-9)[:, None]
    side = np.stack((-way[:, 1], way[:, 0]), 1) * wide / 2
    left, right, tone = (pts + side).tolist(), (pts - side).tolist(), pen._dim(color)
    for a, b, c, d in zip(left, right, left[1:], right[1:]):
        pen.tris += [a, b, c, b, d, c]
    pen.tones += [tone] * (6 * (len(pts) - 1))
    for p in (pts[0], pts[-1]):
        pen.circle(*p, wide / 2, color, 10)


def _halo(pen, x, y, r, color, strong):
    for k, share in enumerate((1.0, 0.72, 0.48, 0.3)):
        pen.circle(x, y, r * share, (*color, strong * (0.1 + 0.09 * k)), 24)


def _tilted(rows):
    """Texts that stand upright: [(x, y, text, size, color, whether it ends there)]."""
    import blf
    blf.enable(0, blf.ROTATION)
    blf.rotation(0, math.pi / 2)
    for x, y, text, size, color, ends in rows:
        blf.size(0, size)
        blf.color(0, *color)
        wide, tall = blf.dimensions(0, text)[0], size * 0.36
        for step in (0, 0.05):
            blf.position(0, x + tall + step * size, y - (wide if ends else 0), 0)
            blf.draw(0, text)
    blf.disable(0, blf.ROTATION)


def _prints(pen, left, low, z):
    """The letters and numbers on a breadboard."""
    size = min(z * 0.62, 13 * pen.ui) if z >= 7 * pen.ui else 0

    def to(x, y):
        return left + x * z, low + y * z
    for y, tone in ((-0.72, (0.2, 0.45, 0.9)), (1.68, (0.9, 0.25, 0.25)), (15.3, (0.2, 0.45, 0.9)), (17.7, (0.9, 0.25, 0.25))):
        pen.line([to(0, y), to(61, y)], (*tone, 0.75))
    if size:
        for y, letter in bench.LETTERS.items():
            for x in (-0.75, 62.75):
                px, py = to(x, y)
                pen.text(px - size * 0.3, py - size * 0.36, letter, size, (*SOFT, 0.9))
        for x in (0, *range(4, 63, 5)):
            for y in (2.35, 14.65):
                px, py = to(x, y)
                text = str(x + 1)
                pen.text(px - pen.wide(text, size * 0.8) / 2, py - size * 0.3, text, size * 0.8, (*SOFT, 0.9))


def _ruled(b):
    return {p.name: SHORT[p.mode] + (f" {p.duty:.0f}%" if p.mode == 'PWM' else "") for p in b.pins if p.mode != 'INPUT'}


def doing(obj, rules=True):
    """{pin label: what it does in a word} of a board, by its rules or by its program."""
    b = obj.flow_bench
    out = {}
    if not brain.maker_of(obj):
        return _ruled(b) if rules else out
    for label, (how, share) in live.board(bpy.context.scene, obj.name)[0].items():
        out[label] = "PULL UP" if how == 'UP' else "HIGH" if share >= 1 else "LOW" if share <= 0 else f"PWM {100 * share:.0f}%"
    return out or (_ruled(b) if rules and brain.by_rules(obj) else out)


def _pins(eye, pen, over, tilted, obj, pins):
    """The print beside the pins of a board, and what each of them does now."""
    b, board = obj.flow_bench, boards.BOARDS[obj.flow_bench.board]
    middle, size = sum({p.y for p in board.pins}) / len({p.y for p in board.pins}), min(eye.z * 0.68, 11 * eye.ui)
    does = doing(obj)
    for k, ((x, y, _side, label), pin) in enumerate(zip(bench.legs(obj), board.pins)):
        px, py = eye.to(x, y)
        word, volts = does.get(label), pins.get((obj.name, k), (None,))[0]
        if word:
            high = min(max((volts or 0.0) / board.logic, 0), 1)
            over.circle(px, py, eye.z * 0.5, (*WARM, 0.95), 18)
            over.circle(px, py, eye.z * 0.32, (*_mix((0.18, 0.12, 0.1), (1.0, 0.9, 0.5), high), 1), 14)
        if eye.z >= 8 * eye.ui and (b.turn % 2 == 0):
            up = (pin.y < middle) != (b.turn % 4 == 2)
            shown = label.partition('.')[0]
            tone = (1.0, 0.62, 0.55) if pin.rail in {'V5', 'V3', 'VIN'} else (0.75, 0.8, 0.85) if pin.rail else \
                (1.0, 1.0, 1.0) if pin.gpio is not None else (0.6, 0.68, 0.74)
            if pin.x >= 37 and b.board == 'MEGA':
                continue
            tilted.append((px, py + (0.75 if up else -0.75) * eye.z, shown, size, (*tone, 1), not up))
            if word and eye.z >= 10 * eye.ui and not board.plugs:
                tilted.append((px, py + (-0.9 if up else 0.9) * eye.z, word, size * 0.85, (0.82, 0.26, 0.04, 1), up))
    x0, y0, x1, y1 = rect(b)
    text = board.label
    size = min(eye.z * 1.3, 17 * eye.ui)
    if (x1 - x0) * eye.z > pen.wide(text, size) * 1.2 and b.turn % 2 == 0:
        px, py = eye.to((x0 + x1) / 2, (y0 + y1) / 2 - (2.2 if not board.plugs else 0.4))
        if not board.plugs:
            pen.text(px - pen.wide(text, size) / 2, py, text, size, (*WHITE, 0.92), True)


def _card(eye, pen, obj, lit):
    """A part that stands on edge, laid down so that one can see what it is."""
    b = obj.flow_bench
    x0, y0, x1, y1 = rect(b)
    dx, dy = bench._turned(0, 1, b.turn)
    x0, x1, y0, y1 = x0 + 0.7 * (dx > 0), x1 - 0.7 * (dx < 0), y0 + 0.7 * (dy > 0), y1 - 0.7 * (dy < 0)
    a, c = eye.to(x0, y0), eye.to(x1, y1)
    for x, y, _side, _label in bench.legs(obj):
        pen.line([eye.to(x, y), eye.to(x + dx * 1.2, y + dy * 1.2)], (0.45, 0.5, 0.56, 1))
        pen.circle(*eye.to(x, y), eye.z * 0.22, (0.5, 0.54, 0.6, 1), 10)
    dark = b.kind in {'NPN', 'MOSFET'}
    back = (0.16, 0.18, 0.22) if dark else (0.1, 0.42, 0.3)
    pen.box(*a, *c, (*_mix(back, WHITE, 0.15 + 0.2 * lit), 0.95), 0.4 * eye.z, (*CYAN, 0.6 + 0.4 * lit), (*back, 0.95))
    text, size = CARDS[b.kind], min(eye.z * 0.95, 12 * eye.ui)
    cx, cy = (a[0] + c[0]) / 2, (a[1] + c[1]) / 2
    pen.text(cx - pen.wide(text, size, 0, True) / 2, cy + size * 0.35, text, size, (*WHITE, 1), True)
    if eye.z > 9 * eye.ui:
        for x, y, _side, label in bench.legs(obj):
            px, py = eye.to(x + dx * 1.35, y + dy * 1.35)
            pen.text(px - pen.wide(label, size * 0.62) / 2, py - size * 0.2, label, size * 0.62, (*ICE, 0.95))


def _terminal(eye, pen, obj, lit):
    """A screw terminal, and where its wire goes."""
    b, target = obj.flow_bench, leads.goes_to(obj)
    x0, y0, x1, y1 = rect(b)
    a, c = eye.to(x0, y0), eye.to(x1, y1)
    pen.box(*a, *c, (*_mix((0.16, 0.66, 0.4), WHITE, 0.3 * lit), 1), 0.2 * eye.z, (*INK, 0.5), (0.1, 0.5, 0.3, 1))
    dx, dy = bench._turned(0, 0.75, b.turn)
    pen.circle(*eye.to(b.x + dx, b.y + dy), eye.z * 0.34, (0.78, 0.82, 0.86, 1), 14)
    pen.line([eye.to(b.x + dx - 0.25, b.y + dy), eye.to(b.x + dx + 0.25, b.y + dy)], (*INK, 0.8))
    text, size = target.name if target else "Choose a part", min(eye.z * 0.85, 11 * eye.ui)
    text = pen.fit(text, size, 9 * eye.z if not lit else 1e4)
    wide = pen.wide(text, size, 0, True) + 14 * eye.ui + size
    color = bench_make.WIRES[b.tint][2] if target else WARM
    dx, dy = bench._turned(0, 2.2, b.turn)
    x, y = eye.to(b.x + dx, b.y + dy)
    x -= wide / 2 if not dx else 0 if dx > 0 else wide
    pen.box(x, y - size * 0.85, x + wide, y + size * 0.85, (*WHITE, 0.96), size * 0.8, (*color, 1), (*ICE, 0.96))
    pen.icon('NEXT', x + 6 * eye.ui, y - size * 0.4, size * 0.8, (*color, 1))
    pen.text(x + 8 * eye.ui + size, y - size * 0.36, text, size, (*INK, 1), True)


def _live_marks(eye, pen, obj, pins, scene):
    """What a part does right now: light, turning and sound."""
    b, s = obj.flow_bench, obj.flow_part
    amps = abs(pins.get((obj.name, 0), (0, 0, 0))[1])
    x, y = eye.to((b.x + b.x2) / 2, (b.y + b.y2) / 2)
    if b.kind == 'LED' and amps > 1e-5:
        k = min(amps / max(s.led_amps, 1e-6), 1.0) ** 0.5
        tone = GLOWS.get(s.led_color, GLOWS['RED'])
        _halo(pen, x, y, eye.z * (1.4 + 3.0 * k), tone, k)
        pen.circle(x, y, eye.z * 0.75, (*_mix(tone, WHITE, 0.55 * k), 0.4 + 0.6 * k), 18)
    elif b.kind == 'LAMP':
        k = min(amps * s.volts / max(s.watts, 1e-9), 1.0)
        if k > 0.02:
            _halo(pen, x, y, eye.z * (2 + 4 * k), (1.0, 0.75, 0.3), k)
    elif b.kind == 'BUZZER' and amps > 0.3 * s.watts / s.volts:
        for k in range(3):
            r = eye.z * (2.0 + ((scene.frame_current * 0.3 + k) % 3) * 0.9)
            pen.line([(x + r * math.cos(a / 12 * math.pi), y + r * math.sin(a / 12 * math.pi)) for a in range(25)], (*CYAN, 0.55 - 0.15 * k))
    elif b.kind == 'MOTOR':
        row = row_of(scene, obj.name)
        speed = row['fill'] if row else 0.0
        dx, dy = bench._turned(1.5, 11.2, b.turn)
        x, y = eye.to(b.x + dx, b.y + dy)
        turn = _rides.get(obj.name, 0.0)
        for k in range(3):
            a = turn + k * 2 * math.pi / 3
            tip = x + eye.z * 1.9 * math.cos(a), y + eye.z * 1.9 * math.sin(a)
            _ribbon(pen, [(x, y), tip], eye.z * 0.55, (*_mix(SOFT, CYAN, min(speed, 1)), 0.9))
        pen.circle(x, y, eye.z * 0.45, (*INK, 1), 12)
    elif b.kind == 'POT':
        x0, y0, x1, y1 = rect(b)
        x, y = eye.to((x0 + x1) / 2, (y0 + y1) / 2)
        a = math.radians(225 - 2.7 * s.position)
        _ribbon(pen, [(x, y), (x + eye.z * 1.25 * math.cos(a), y + eye.z * 1.25 * math.sin(a))], eye.z * 0.34, (*WARM, 1))
    elif b.kind == 'BUTTON' and s.closed:
        x0, y0, x1, y1 = rect(b)
        pen.circle(*eye.to((x0 + x1) / 2, (y0 + y1) / 2), eye.z * 1.1, (*WARM, 0.85), 18)
    elif b.kind == 'MOTION' and s.motion:
        x0, y0, x1, y1 = rect(b)
        pen.circle(*eye.to(x1 - 0.6, y1 - 0.6), eye.z * 0.35, (*WARM, 1), 12)


def _wires(eye, pen, found, pins, scene, picked):
    field = scene.flow_net.electric_field
    tones = signals.of_field(field) if field else {}
    order = sorted((o for o in found if o.flow_bench.kind == 'WIRE'), key=lambda o: (o.select_get(), o.name == picked))
    for obj in order:
        b = obj.flow_bench
        lit, at = step_of(max(hover.lit(obj.name), 0.8 * obj.select_get())), eye.to(b.x, b.y)
        ends = b.x2 - b.x, b.y2 - b.y
        stencil((pen,), ('WIRE', ends, b.tint, lit, eye.z), *at, lambda pen, x, y: _wire(pen, x, y, ends, b.tint, lit, eye.z))
        amps = pins.get((obj.name, 0), (0, 0, 0))[1]
        if abs(amps) > 1e-5:
            pts, far = _way(ends)
            tone = signals.tone(tones[obj.name][0]) if obj.name in tones else CYAN
            along = np.arange(_rides.get(obj.name, 0.0) % 1.7, far[-1], 1.7)
            for x, y in zip((at[0] + np.interp(along, far, pts[:, 0]) * eye.z).tolist(), (at[1] + np.interp(along, far, pts[:, 1]) * eye.z).tolist()):
                stencil((pen,), ('DOT', tone, eye.z), x, y, lambda pen, x, y: _dot(pen, x, y, tone, eye.z))


_ways = {}          # {where a wire goes: (points along it, how far each is from its start)}, in steps


def _way(ends):
    if ends not in _ways:
        if len(_ways) > 1000:
            _ways.clear()
        pts = bench_make.wire_path(SimpleNamespace(x=0.0, y=0.0, x2=ends[0], y2=ends[1]))[1:-1, :2]
        _ways[ends] = pts, np.concatenate(([0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))))
    return _ways[ends]


def _wire(pen, x, y, ends, tint, lit, z):
    color, path = bench_make.WIRES[tint][2], [(x + a * z, y + b * z) for a, b in _way(ends)[0].tolist()]
    if lit > 0.02:
        _ribbon(pen, path, z * 0.6 + 8 * pen.ui * lit, (*CYAN, 0.35 * lit))
    _ribbon(pen, path, z * 0.62, (*_mix(color, INK, 0.45), 0.95))
    _ribbon(pen, path, z * 0.44, (*color, 1))
    for p in (path[0], path[-1]):
        pen.circle(*p, z * 0.42, (*_mix(color, INK, 0.55), 1), 12)
        pen.circle(*p, z * 0.2, (0.85, 0.88, 0.92, 1), 10)


def _dot(pen, x, y, tone, z):
    pen.circle(x, y, z * 0.24, (1, 1, 1, 0.95), 10)
    pen.circle(x, y, z * 0.15, (*tone, 1), 8)


def pace(amps):
    """Steps a second for the dots in a wire. A thousand times the current is only a few times faster."""
    return math.copysign(min(max(1.5 * math.log10(max(abs(amps), 1e-9) / 1e-5), 0.0), 7.0), amps)


def _ride(scene, pins):
    """Move the dots and the motors on while the animation plays."""
    at = time.perf_counter()
    gone, _rode[0] = min(at - _rode[0], 0.1), at
    screen = bpy.context.screen
    if not (screen and screen.is_animation_playing):
        return
    for (name, leg), (_volts, amps, _most) in pins.items():
        if leg == 0:
            obj = bpy.data.objects.get(name)
            if obj and obj.flow_bench.kind == 'WIRE':
                _rides[name] = _rides.get(name, 0.0) + pace(amps) * gone
            elif obj and obj.flow_bench.kind == 'MOTOR':
                row = row_of(scene, name)
                _rides[name] = _rides.get(name, 0.0) + (row['fill'] if row else 0.0) * 14 * gone


def _strip(eye, pen, layout, spot, color, strong=1.0):
    """Light up all holes that share the metal of a place."""
    holes = layout.holes(layout.net(*spot))
    if len(holes) > 1:
        x0, y0, x1, y1 = min(h[0] for h in holes), min(h[1] for h in holes), max(h[0] for h in holes), max(h[1] for h in holes)
        a, b = eye.to(x0 - 0.5, y0 - 0.5), eye.to(x1 + 0.5, y1 + 0.5)
        pen.box(*a, *b, (*color, 0.28 * strong), 0.4 * eye.z, (*color, 0.9 * strong))
    pen.circle(*eye.to(*spot), eye.z * 0.42, (*color, 0.9 * strong), 14)


def _tip(pen, x, y, lines, room, ui, page=None):
    """A small card beside the mouse. The first line is its title. page: whose pinout stands below."""
    lines = [line for line in lines if line]
    size, pad = 11.5 * ui, 14 * ui
    wide = max(pen.wide(line, size, 0, k == 0) for k, line in enumerate(lines)) + 2 * pad
    deep = pinout.tall(pen, page, 0, ui, True) + 4 * ui if page else 0
    if page:
        wide = max(wide, pinout.broad(pen, page, ui) + 2 * pad)
    tall = len(lines) * size * 1.5 + 18 * ui + deep
    if tall > room[3] - room[1] - 12 * ui and page:
        page, tall = None, tall - deep
    x, y = max(x + 18 * ui, room[0] + 8 * ui if page else 0), y + 14 * ui
    x, y = min(x, room[2] - wide - 8 * ui), min(max(y, room[1] + 8 * ui), room[3] - tall - 8 * ui)
    pen.box(x + 2 * ui, y - 2 * ui, x + wide + 2 * ui, y + tall - 2 * ui, (*INK, 0.12), 7 * ui)
    pen.box(x, y, x + wide, y + tall, (*WHITE, 0.98), 7 * ui, (*CYAN, 0.9), (*ICE, 0.98))
    pen.box(x, y + 7 * ui, x + 3 * ui, y + tall - 7 * ui, (*CYAN, 1))
    for k, line in enumerate(lines):
        pen.text(x + pad, y + tall - 5 * ui - (k + 1) * size * 1.5, line, size, (*(INK if k < 2 else SOFT), 1), k == 0)
    if page:
        middle, half = x + wide / 2, min(wide / 2 - pad, max(120 * ui, pinout.broad(pen, page, ui) / 2))
        pinout.draw(pen, page, middle - half, y + deep + 2 * ui, middle + half, ui, True)


def pin_at(found, spot):
    """(board, number of the pin) at a place, or None."""
    for obj in found:
        if obj.flow_bench.kind == 'CONTROLLER':
            for k, leg in enumerate(bench.legs(obj)):
                if leg[:2] == spot:
                    return obj, k
    return None


def rule_text(rule, board):
    mode = rule.mode
    if mode == 'BLINK':
        return f"blinks every {rule.seconds:.3g} s"
    if mode == 'PWM':
        return f"PWM, on {rule.duty:.0f}% of the time"
    if mode == 'FADE':
        return f"fades every {rule.seconds:.3g} s"
    if mode == 'RULE':
        return f"{'off' if rule.flipped else 'on'} while {rule.source or '?'} is {rule.when.lower()} {rule.volts:.3g} V"
    if mode == 'FOLLOW':
        return f"follows {rule.source or '?'}" + (", turned around" if rule.flipped else "")
    return {'HIGH': f"on ({board.logic:g} V)", 'LOW': "off (0 V)", 'PULLUP': "listens, pulled up"}.get(mode, "listens")


def chosen(scene):
    obj = bpy.context.view_layer.objects.active
    if obj and obj.name in scene.objects and bench.is_bench(obj) and obj.select_get():
        return obj
    return next((o for o in bench.items(scene) if o.select_get()), None)


# ---- the panels over the bench

ROWS = [*bench.GROUPS, ('PLANS', "Ready-Made", "見本")]
ROW_ICONS = {'BOARDS': 'CHIP', 'POWER': 'ENERGY', 'WIRES': 'LINKS', 'BASIC': 'COIL', 'INPUT': 'TARGET', 'OUTPUT': 'SUN', 'PLANS': 'PUZZLE'}


def _rows_of(group):
    if group == 'PLANS':
        return [(('PLAN', key), row[0], row[1], 'BOOK') for key, row in bench_plans.PLANS.items()]
    out = []
    for key, info in bench.KINDS.items():
        if info.group != group:
            continue
        if key == 'CONTROLLER':
            out += [(('KIND', f"CONTROLLER {name}"), b.label, b.text, 'MCU') for name, b in boards.BOARDS.items()]
        else:
            out.append((('KIND', key), info.label, info.text, info.role))
    return sorted(out, key=lambda row: row[0][1] != 'BOARD')


def _page(what):
    """The page in the Parts Guide of a row, such as "CONTROLLER UNO"."""
    kind, _space, board = what.partition(" ")
    return guide_text.page_of(kind, board)


def _prefs():
    found = bpy.context.preferences.addons.get(__package__)
    return found.preferences if found else None


def _style():
    prefs = _prefs()
    return prefs.parts_view if prefs else 'GRID'


def _tray(wide, ui):
    """(columns, width) of the parts of the open group, for the width of the editor."""
    if not now['open']:
        return 0, 0.0
    count = 3 if wide > 1250 * ui else 2 if wide > 640 * ui else 1
    if _style() == 'LIST' or now['open'] == 'PLANS':
        return 1, (290 if count > 1 else 170) * ui
    return count, (count * TILE + (count - 1) * 12 + 40) * ui


def _coded(scene):
    """The board whose program is open at the right, and the add-on that draws it, or None."""
    obj = scene.objects.get(now['code']) if now['code'] else None
    maker = brain.maker_of(obj) if obj and bench.is_bench(obj) else None
    return (obj, maker) if maker and hasattr(maker, 'panel') else None


def _side(room, ui, scene=None):
    """How much of the right is taken by a program."""
    if not _coded(scene or bpy.context.scene):
        return 0.0
    wide = room[2] - room[0]
    return min(max(0.4 * wide, 380 * ui), 620 * ui, wide - 20 * ui)


def _program(pen, scene, room, ui):
    """The panel with the program of a board. The add-on that runs it draws what is inside of the frame."""
    obj, maker = _coded(scene)
    x0, y0, x1, y1 = room[2] - _side(room, ui, scene), room[1], room[2], room[3]
    now['side'] = x0
    for k in range(4):
        pen.box(x0 - (3 + 3 * k) * ui, y0, x0, y1, (0.1, 0.3, 0.45, 0.05))
    pen.fan([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (1, 1, 1, 0.985), low=(*ICE, 0.985))
    pen.box(x0, y0, x0 + 3 * ui, y1, (*CYAN, 1), low=(*_mix(CYAN, WHITE, 0.6), 1))
    pen.spot(x0, y0, x1, y1, 'NOTHING')
    left, right, y = x0 + 26 * ui, x1 - 24 * ui, y1 - 32 * ui
    at = pen.text(left, y, "PROGRAM", 15 * ui, (*INK, 1), True, apart=1.5 * ui)
    pen.text(at + 10 * ui, y + 1 * ui, "プログラム", 9 * ui, (*CYAN, 1), apart=2 * ui)
    size = 24 * ui
    lit = now['pick'] == ('CODE', obj.name, None)
    pen.box(right - size, y - 7 * ui, right, y + 17 * ui, (*_mix(WHITE, WARM if lit else CYAN, 0.35 if lit else 0.1), 1), 7 * ui, (*(WARM if lit else CYAN), 0.9))
    for a, b in ((8, 16), (16, 8)):
        pen.line([(right - size + 8 * ui, y - 7 * ui + a * ui), (right - size + 16 * ui, y - 7 * ui + b * ui)], (*INK, 1))
    pen.spot(right - size, y - 7 * ui, right, y + 17 * ui, 'CODE', obj.name)
    room_ = right - size - at - 90 * ui
    if room_ > 60 * ui:
        name = pen.fit(obj.name, 11 * ui, room_)
        pen.text(right - size - 14 * ui - pen.wide(name, 11 * ui), y + 1 * ui, name, 11 * ui, (*SOFT, 1))
    pen.line([(left, y - 14 * ui), (right, y - 14 * ui)], (*CYAN, 0.6))
    pick_ = now['pick'][1] if now['pick'] and now['pick'][0] == 'BRAIN' else None
    try:
        return maker.panel(pen, (left, y0 + 18 * ui, right, y - 26 * ui), ui, scene, obj, pick_)
    except Exception as err:       # code of another add-on must not stop the drawing
        pen.text(left, y - 50 * ui, pen.fit(f"This program can't be shown: {err}", 11 * ui, right - left), 11 * ui, (*INK, 1))
    return None


def _covered(room, ui):
    """How much of the left is taken by the list and the parts."""
    wide = room[2] - room[0]
    if wide - _side(room, ui) < 560 * ui and _coded(bpy.context.scene):
        return 0.0
    return RAIL * ui + _tray(wide, ui)[1] if wide > 420 * ui else 0.0


def _palette(pen, room, ui):
    """The groups of parts at the left, and the parts of the open one. Returns ((the groups, the box that they
    stay in), (what lies under the pictures, the pictures, what lies over them, their box) or None)."""
    x0, y0, y1 = room[0], room[1], room[3]
    x1 = x0 + RAIL * ui
    pen.fan([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (1, 1, 1, 0.95), low=(*ICE, 0.95))
    pen.line([(x1, y0), (x1, y1)], (*CYAN, 0.35))
    top = guide.heading(pen, x0 + 22 * ui, x1 - 22 * ui, y0, y1, "BREADBOARD", "電子工作台", ui)
    pen.spot(x0, y0, x1, y1, 'NOTHING')
    room_high = top - y0 - 14 * ui
    tall = min(max(room_high / len(ROWS), 24 * ui), 38 * ui)
    now['rail_most'] = max(tall * len(ROWS) - room_high, 0.0)
    now['rail'] = min(max(now['rail'], 0.0), now['rail_most'])
    y, menu, rail = top + now['rail'], Canvas(ui), (x0, y0, x1, top + 2 * ui)
    if now['rail_most'] > 1:
        size = room_high * room_high / (tall * len(ROWS))
        at = top - (room_high - size) * now['rail'] / now['rail_most']
        pen.box(x1 - 7 * ui, at - size, x1 - 4 * ui, at, (*CYAN, 0.6), 1.5 * ui)
    a, c = x0 + 14 * ui, x1 - 14 * ui
    for key, title, _small in ROWS:
        low, open_, lit = y - tall + 5 * ui, now['open'] == key, now['pick'] == ('GROUP', key, None)
        if open_ or lit:
            menu.fan([(a, low), (c - 8 * ui, low), (c, (low + y) / 2), (c - 8 * ui, y), (a, y)], (*CYAN, 0.3 if open_ else 0.16), low=(*CYAN, 0.08))
        menu.box(a, low, a + (4 if open_ else 3) * ui, y, (*CYAN, 1 if open_ else 0.5))
        menu.icon(ROW_ICONS.get(key, 'PUZZLE'), a + 11 * ui, (low + y) / 2 - 6 * ui, 13 * ui, (*_mix(CYAN, INK, 0.45), 1))
        menu.text(a + 31 * ui, (low + y) / 2 - 4 * ui, menu.fit(title, 11.5 * ui, c - a - 52 * ui, 0, open_), 11.5 * ui, (*INK, 1), open_)
        menu.icon('NEXT', c - 18 * ui, (low + y) / 2 - 4 * ui, 8 * ui, (*CYAN, 1 if open_ else 0.6))
        menu.spot(a, low, c, y, 'GROUP', key)
        y -= tall
    menu.cut(rail)
    now['tray'] = x0, x1, x1
    count, wide = _tray(room[2] - room[0], ui)
    if not count:
        return (menu, rail), None
    # The parts of the group
    x0, x1 = x1, x1 + wide
    now['tray'] = *now['tray'][:2], x1
    pen.fan([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (*ICE, 0.93), low=(1, 1, 1, 0.93))
    pen.line([(x1, y0), (x1, y1)], (*CYAN, 0.5))
    pen.spot(x0, y0, x1, y1, 'NOTHING')
    title, small = next(row[1:] for row in ROWS if row[0] == now['open'])
    flat = y1 - y0 < 300 * ui
    left, right, y = x0 + 20 * ui, x1 - 20 * ui, y1 - (30 if flat else 38) * ui
    switch = now['open'] != 'PLANS'
    pen.text(left, y, pen.fit(title, 13 * ui, right - left - (66 * ui if switch else 0), 0, True), 13 * ui, (*INK, 1), True)
    if not flat:
        pen.text(left, y - 17 * ui, small, 9 * ui, (*CYAN, 1), apart=4 * ui)
    if switch:
        for k, view in enumerate(('GRID', 'LIST')):
            x, on, lit = right - (56 - 30 * k) * ui, _style() == view, now['pick'] == ('VIEW', view, None)
            pen.box(x, y - 8 * ui, x + 26 * ui, y + 14 * ui, (*_mix(WHITE, CYAN, 0.75 if on else 0.25 if lit else 0.0), 1), 6 * ui, (*CYAN, 0.8))
            ink = (*(WHITE if on else INK), 1)
            for m in range(3):
                if view == 'LIST':
                    pen.box(x + 7 * ui, y + (6.5 - 5 * m) * ui, x + 19 * ui, y + (8.5 - 5 * m) * ui, ink)
                elif m < 2:
                    for n in range(2):
                        pen.box(x + (7 + 7 * n) * ui, y + (4 - 7 * m) * ui, x + (12 + 7 * n) * ui, y + (9 - 7 * m) * ui, ink)
            pen.spot(x, y - 8 * ui, x + 26 * ui, y + 14 * ui, 'VIEW', view)
    top = y - (13 if flat else 30) * ui
    pen.line([(left, top + 1 * ui), (right, top + 1 * ui)], (*CYAN, 0.6))
    under, over, pictures, rows = Canvas(ui), Canvas(ui), [], _rows_of(now['open'])
    gap, high = 12 * ui, top - 12 * ui
    size = TILE * ui
    grid = switch and _style() == 'GRID'
    each = size + 18 * ui if grid else 46 * ui
    if not grid:
        gap = 8 * ui
    lines = math.ceil(len(rows) / count)
    now['most'] = max(lines * (each + gap) + 6 * ui - (high - y0), 0.0)
    now['scroll'] = min(max(now['scroll'], 0.0), now['most'])
    for k, ((action, what), label, about, role) in enumerate(rows):
        lit, held = now['pick'] == (action, what, None), action == 'KIND' and now['tool'] == what
        tone = WARM if held else CYAN
        y = high - (k // count + 1) * (each + gap) + gap + now['scroll']
        if y > top or y + each < y0:
            continue
        x = left + (k % count) * (size + gap) if grid else left
        end = x + size if grid else right
        glow = _spin.get(_page(what), (0, 0))[1] if grid else float(lit)
        for n in range(3):
            off = (n + 1) * (1.2 + 1.2 * glow) * ui
            under.fan(guide._panel(x - off, y - off - 1.5 * ui, end + off, y + each + off - 1.5 * ui, 10 * ui), (*_mix((0.35, 0.55, 0.7), tone, glow), 0.05 + 0.06 * glow))
        ring = guide._panel(x, y, end, y + each, 10 * ui)
        under.fan(ring, (1, 1, 1, 0.97), low=(*_mix(ICE, tone, 0.5 if held else 0.08 + 0.2 * glow), 0.97))
        under.line(ring, (*_mix(_mix(ICE, CYAN, 0.5), tone, max(glow, held)), 0.95), True)
        if grid:
            shot = size * (0.9 + 0.08 * glow)
            pictures.append((what, (x + end) / 2 - shot / 2, y + 30 * ui + (each - 30 * ui - shot) / 2, shot, glow))
            words = over.wrap(label, 10.5 * ui, size - 14 * ui)
            words = [over.fit(w, 10.5 * ui, size - 14 * ui) for w in (words if len(words) < 3 else [words[0], " ".join(words[1:])])]
            for n, word in enumerate(words):
                over.text((x + end - over.wide(word, 10.5 * ui)) / 2, y + (10 + 12.5 * (len(words) - 1 - n) + (5 if len(words) == 1 else 0)) * ui, word, 10.5 * ui, (*INK, 1))
        else:
            sign = guide_text.SYMBOLS.get(_page(what) if action == 'KIND' else '')
            if sign:
                over.shape(sign, x + 13 * ui, y + 13 * ui, 20 * ui, (*_mix(INK, CYAN, 0.45), 1))
            else:
                over.icon('BOOK', x + 14 * ui, y + 15 * ui, 17 * ui, (*_mix(INK, CYAN, 0.45), 1))
            over.text(x + 46 * ui, y + 26 * ui, over.fit(label, 11.5 * ui, end - x - 58 * ui, 0, True), 11.5 * ui, (*INK, 1), True)
            over.text(x + 46 * ui, y + 11 * ui, over.fit(about, 9.5 * ui, end - x - 58 * ui), 9.5 * ui, (*SOFT, 1))
        over.spot(x, y, end, y + each, action, what)
    box = x0, y0, x1, top
    over.cut(box)
    if now['most'] > 1:
        size = (top - y0 - 12 * ui) * (top - y0) / (top - y0 + now['most'])
        at = top - 6 * ui - (top - y0 - 12 * ui - size) * now['scroll'] / now['most']
        pen.box(x1 - 9 * ui, at - size, x1 - 6 * ui, at, (*CYAN, 0.7), 1.5 * ui)
    return (menu, rail), (under, pictures, over, box)


@timed("Breadboard timer")
def _turning():
    """Turns the model under the mouse in the grid, and the others back."""
    pick, at = now['pick'], time.perf_counter()
    seconds, now['spun'] = min(at - now['spun'], 0.1), at
    page = _page(pick[1]) if pick and pick[0] == 'KIND' and places() else None
    if page:
        _spin.setdefault(page, [0.0, 0.0])
    near = 1 - math.exp(-seconds * 10)
    for key, (angle, lit) in list(_spin.items()):
        if key == page:
            _spin[key] = [angle + (0 if bpy.context.window_manager.flow_guide_still else seconds * 1.5), lit + (1 - lit) * near]
            continue
        angle = (angle + math.pi) % (2 * math.pi) - math.pi
        _spin[key] = [angle * (1 - near * 0.7), lit * (1 - near)]
        if abs(angle) < 0.004 and lit < 0.01:
            del _spin[key]
    redraw()
    return 1 / 40 if _spin else None


def _info(pen, scene, obj, x0, x1, y0, y1, ui, pins):
    """The card of the selected part, with what the circuit check says and the fixes it tried. Its pinout stands beside it."""
    net, wide, size, edge = scene.flow_net, 290 * ui, 11 * ui, 18 * ui
    wide = min(wide, x1 - x0 - 2 * edge)
    rows = [r for r in check.rows(net) if obj is None or r[1] == obj.name]
    if obj is None:
        rows = rows[:3]
        if not rows:
            return
    right, pad = x1 - edge, 16 * ui
    x0, first = right - wide, x0
    title = obj.name if obj else "Circuit Check"
    lines = display.lines_for(net.electric_field, obj.name, scene.frame_current) if obj and net.electric_field else []
    about = bench.KINDS[obj.flow_bench.kind].text if obj else ""
    if obj and obj.flow_bench.kind == 'CONTROLLER':
        about = boards.BOARDS[obj.flow_bench.board].text
    texts = [(line, INK) for line in lines[:4]] + [(line, SOFT) for line in pen.wrap(about, size * 0.95, wide - 2 * pad)]
    blocks, tall = [], 44 * ui + (40 * ui if obj else 10 * ui)
    for serious, name, text in rows[:3]:
        text = text if obj else f"{name} {text}"
        words, good = pen.wrap(text, size * 0.95, wide - 2 * pad - 18 * ui), fix.offers(name, text if obj else text[len(name) + 1:])[0]
        blocks.append((serious, name, words, good, text if obj else text[len(name) + 1:]))
        tall += len(words) * size * 1.4 + len(good) * 28 * ui + 10 * ui
    while texts and tall + len(texts) * size * 1.5 > y1 - y0 - 2 * edge:
        texts.pop()
    tall = min(tall + len(texts) * size * 1.5, y1 - y0 - 2 * edge)
    low, y = y0 + edge, y0 + edge + tall
    _sheet(pen, x0, low, right, y, ui)
    page = pinout.of(obj.flow_bench.kind) if obj and obj.flow_bench.kind not in {'CONTROLLER', 'WIRE'} else None
    if page:
        broad, deep = min(max(210 * ui, pinout.broad(pen, page, ui) + 2 * pad), 340 * ui), pinout.tall(pen, page, 0, ui, True) + 44 * ui
        if x0 - 10 * ui - broad > first + 10 * ui and deep < y1 - y0 - 2 * edge:
            a, c = x0 - 10 * ui - broad, x0 - 10 * ui
            _sheet(pen, a, low, c, low + deep, ui)
            pen.text(a + pad, low + deep - 23 * ui, "Pinout", 12 * ui, (*INK, 1), True)
            pen.text(a + pad + pen.wide("Pinout", 12 * ui, 0, True) + 9 * ui, low + deep - 22.5 * ui, "端子", 8.5 * ui, (*CYAN, 1), apart=2 * ui)
            pinout.draw(pen, page, a + pad, low + deep - 32 * ui, c - pad, ui, True)
    y -= 25 * ui
    pen.text(x0 + pad, y, pen.fit(title, 13 * ui, wide - 2 * pad, 0, True), 13 * ui, (*INK, 1), True)
    pen.line([(x0 + pad, y - 8 * ui), (right - pad, y - 8 * ui)], (*CYAN, 0.5))
    y -= 11 * ui
    for text, tone in texts:
        y -= size * 1.5
        pen.text(x0 + pad, y, text, size if tone == INK else size * 0.95, (*tone, 1))
    for serious, name, words, good, text in blocks:
        y -= 8 * ui
        tone = (0.9, 0.16, 0.14) if serious else (0.95, 0.62, 0.05)
        pen.icon('WARNING', x0 + pad, y - size * 1.4, size * 1.2, (*tone, 1))
        for line in words:
            y -= size * 1.4
            pen.text(x0 + pad + 18 * ui, y, line, size * 0.95, (*INK, 1))
        for k, idea in enumerate(good):
            y -= 28 * ui
            _button(pen, x0 + pad, y - 1 * ui, wide - 2 * pad, idea.label, 'FIX', (name, text, k), ui, WARM)
    if obj:
        kind, y = obj.flow_bench.kind, low + 13 * ui
        buttons = [("Settings", 'SETTINGS'), ("Guide", 'READ')]
        if kind == 'TERMINAL':
            buttons[0] = "Leads To", 'LEAD'
        elif obj.flow_part.role == 'SENSOR' and obj.flow_part.sensor_type in components.WATCHERS:
            buttons[0] = "Watch", 'LEAD'
        elif kind == 'CONTROLLER' and brain.makers():
            buttons.insert(0, ("Code", 'CODE'))
        elif not bench.KINDS[kind].reach and kind != 'BOARD':
            buttons.append(("Turn", 'TURN'))
        buttons.append(("Delete", 'DELETE'))
        each = (wide - 2 * pad - 7 * ui * (len(buttons) - 1)) / len(buttons)
        for k, (text, action) in enumerate(buttons):
            _button(pen, x0 + pad + k * (each + 7 * ui), y, each, text, action, obj.name, ui)


def _sheet(pen, x0, y0, x1, y1, ui):
    """The white card that things stand on."""
    ring = guide._panel(x0, y0, x1, y1, 11 * ui)
    pen.fan(ring, (*WHITE, 0.97), low=(*ICE, 0.97))
    pen.line(ring, (*CYAN, 0.85), True)
    pen.spot(x0, y0, x1, y1, 'NOTHING')


def _button(pen, x, y, wide, text, action, what, ui, color=CYAN, tall=22):
    lit = now['pick'] == (action, what, None)
    pen.box(x, y, x + wide, y + tall * ui, (*_mix(WHITE, color, 0.55 if lit else 0.12), 1), tall / 2 * ui, (*color, 0.95), (*_mix(ICE, color, 0.6 if lit else 0.2), 1))
    size = (10.5 if tall < 30 else 12) * ui
    text = pen.fit(text, size, wide - 12 * ui, 0, True)
    pen.text(x + (wide - pen.wide(text, size, 0, True)) / 2, y + tall / 2 * ui - size * 0.38, text, size, (*INK, 1), True)
    pen.spot(x, y, x + wide, y + tall * ui, action, what)


HINTS = {None: "Click a hole or a pin to add parts there. Drag from a hole to a hole for a wire. Drag parts to move them. Scroll to zoom, middle mouse to move the view",
         'PART': "Drag to move, R turns, X deletes, right click opens its page in the Parts Guide", 'END': "Drag this end to another hole",
         'PIN': "Click to add parts or set its rule, drag for a wire, right click for the Parts Guide",
         'HOLE': "Click to add parts, drag to another hole for a wire", 'BOARD': "Drag to move the breadboard"}


def _welcome(pen, room, ui):
    """What an empty bench offers: a card with buttons, roomy where there is room."""
    ui *= min(max((room[3] - room[1]) / (300 * ui), 0.6), 1.0)
    plans = list(bench_plans.PLANS.items())
    across = min(room[2] - room[0] - 40 * ui, 780 * ui)
    each = 3 if across > 640 * ui else 2 if across > 400 * ui else 1
    space = room[3] - room[1] - 32 * ui
    for each, high in ((each, 34), (each, 30), (each + (across > 600 * ui), 30), (each + (across > 600 * ui), 26)):     # tighter where the editor is low
        lines = math.ceil(len(plans) / each)
        whole = lambda k, lines=lines, high=high: (2 * (12 + 18 * k) + 26 + 24 * k + 40 + 20 * k + 16 + 12 * k + lines * (high + 12 * k) - 12 * k) * ui
        if whole(0.3) <= space:
            break
    k = min(max((space - whole(0)) / (whole(1) - whole(0)), 0.12), 1.0)      # how generous the gaps can be
    pad, tall = (12 + 18 * k) * ui, whole(k)
    pad_x = max(pad, 22 * ui)
    cx, cy = (room[0] + room[2]) / 2, (room[1] + room[3]) / 2
    x0, x1, top = cx - across / 2, cx + across / 2, min(cy + tall / 2, room[3] - 8 * ui)
    holo.panel(pen, x0, top - tall, x1, top, CYAN, ui, fill=0.05)
    y = top - pad - 20 * ui
    for text, size, drop, tone in (("Build a circuit on the breadboard", 19, 0, INK),
                                   ("Drag a part in from the left, or start with one of these", 11.5, 22, SOFT)):
        y -= drop * ui
        text = pen.fit(text, size * ui, across - 2 * pad_x)
        pen.text(cx - pen.wide(text, size * ui, 0, size > 15) / 2, y, text, size * ui, (*tone, 1), size > 15)
    y -= (24 * k + 40) * ui
    wide = min(250 * ui, across - 2 * pad_x)
    _button(pen, cx - wide / 2, y, wide, "Empty Breadboard and Uno", 'START', None, ui, WARM, 36)
    y -= (20 * k + 16) * ui
    pen.line([(x0 + pad_x, y + (10 * k + 8) * ui), (x1 - pad_x, y + (10 * k + 8) * ui)], (*CYAN, 0.35))
    gap = 14 * ui
    wide = (across - 2 * pad_x - gap * (each - 1)) / each
    for n, (key, row) in enumerate(plans):
        if n % each == 0:
            y -= high * ui + (12 * k * ui if n else 0)
            left = min(each, len(plans) - n)
            x = cx - (left * wide + (left - 1) * gap) / 2       # a last line that is not full stands in the middle
        _button(pen, x, y, wide, pen.fit(row[0], 11 * ui, wide - 16 * ui, 0, True), 'PLAN', key, ui, CYAN, high)
        x += wide + gap


def _landing(pen, eye, ui):
    """Shows where a part goes that is dragged onto an empty bench."""
    kind, _space, board = now['tool'].partition(" ")
    ground = _ground([], kind, board or 'UNO')
    if ground:
        x0, y0, x1, y1 = rect(ground.flow_bench)
        a, b = eye.to(x0, y0), eye.to(x1, y1)
        pen.box(*a, *b, (*WHITE, 0.55), 8 * ui, (*CYAN, 0.8), (*ICE, 0.55))
        for low, high in ((0.12, 0.44), (0.56, 0.88)):
            pen.box(a[0] + 10 * ui, a[1] + (b[1] - a[1]) * low, b[0] - 10 * ui, a[1] + (b[1] - a[1]) * high, (*CYAN, 0.1), 6 * ui)


@timed("Breadboard")
@views.here
def draw():
    context = bpy.context
    space = context.space_data
    if space.tree_type != EDITOR:
        return
    if added.cover(EDITOR):
        return
    scene, region, ui = context.scene, context.region, context.preferences.system.ui_scale
    room = margins(context)
    found = bench.items(scene)
    if not now['zoom']:
        fit(region, room, found, ui)
    eye, pins = Eye(region, ui), values(scene)
    _ride(scene, pins)
    back, low, mid, top, over = (Canvas(ui) for _ in range(5))
    scenery.draw(region, eye.to(0, 0), eye.z * 2, ui, (room[0] + _covered(room, ui), room[2] - _side(room, ui, scene)))
    kinds = {}
    for obj in found:
        kinds.setdefault('BOARD' if obj.flow_bench.kind == 'BOARD' else 'WIRE' if obj.flow_bench.kind == 'WIRE' else
                         'BIG' if loose(obj.flow_bench.kind, obj.flow_bench.board) or obj.flow_bench.kind == 'CONTROLLER' else 'PART', []).append(obj)
    rows, picked, tilted = check.rows(scene.flow_net), now['pick'][1] if now['pick'] and now['pick'][0] in {'PART', 'END', 'BOARD'} else None, []
    layout = bench.Layout(found)
    for group in ('BOARD', 'BIG'):      # shadows
        for obj in kinds.get(group, ()):
            x0, y0, x1, y1 = rect(obj.flow_bench)
            a, b = eye.to(x0, y0), eye.to(x1, y1)
            for k in range(3):
                off = (3 + 3 * k) * ui
                back.box(a[0] - off + 3 * ui, a[1] - off - 4 * ui, b[0] + off + 3 * ui, b[1] + off - 4 * ui, (0.1, 0.25, 0.4, 0.07), 10 * ui)
    back.draw(1.0)
    import gpu
    gpu.state.blend_set('ALPHA')
    for obj in kinds.get('BOARD', ()):
        _stamp(eye, obj)
        stencil((low,), ('PRINTS', eye.z), *eye.to(obj.flow_bench.x, obj.flow_bench.y), lambda pen, x, y: _prints(pen, x, y, eye.z))
    if now['pick'] and now['pick'][0] in {'HOLE', 'END'}:
        spot = now['pick'][2] if now['pick'][0] == 'HOLE' else None
        if spot is None:
            obj = scene.objects.get(now['pick'][1])
            spot = bench.legs(obj)[now['pick'][2]][:2] if obj else None
        if spot:
            _strip(eye, low, layout, spot, CYAN)
    drag = now['drag']
    if drag and drag['kind'] in {'NEW', 'END'} and drag.get('to'):
        _strip(eye, low, layout, drag['to'], WARM)
    low.draw(1.2)
    gpu.state.blend_set('ALPHA')
    for group in ('BIG', 'PART'):
        for obj in kinds.get(group, ()):
            if obj.flow_bench.kind not in CARDS and obj.flow_bench.kind != 'TERMINAL':
                _stamp(eye, obj)
    for group in ('BIG', 'PART'):
        for obj in kinds.get(group, ()):
            b, lit = obj.flow_bench, max(hover.lit(obj.name), 0.7 * (obj.name == picked))
            if b.kind in CARDS:
                _card(eye, mid, obj, lit)
            elif b.kind == 'TERMINAL':
                _terminal(eye, top, obj, max(lit, obj.select_get()))
            if b.kind == 'CONTROLLER':
                _pins(eye, mid, mid, tilted, obj, pins)
            _live_marks(eye, mid, obj, pins, scene)
            if obj.select_get() or lit > 0.05:
                r = _around(b)
                a, c = eye.to(*r[:2]), eye.to(*r[2:])
                guide._brackets(mid, *a, *c, 3 * ui, 9 * ui, (*(WARM if obj.select_get() else CYAN), 1 if obj.select_get() else lit))
    mid.draw(1.4)
    _tilted(tilted)
    _wires(eye, top, found, pins, scene, picked)
    _legs(eye, top, found, picked)
    if not found and now['tool']:
        _landing(top, eye, ui)
    _ghosts(eye, top, scene, found)
    for obj in found:
        level = check.level(rows, obj.name)
        if level:
            r = _around(obj.flow_bench)
            x, y = eye.to((r[0] + r[2]) / 2, r[3])
            tone = (0.9, 0.12, 0.1) if level == 2 else (1.0, 0.72, 0.08)
            _halo(top, x, y + 9 * ui, 17 * ui, tone, 1.0)
            top.circle(x, y + 9 * ui, 8 * ui, (*tone, 1), 8 if level == 2 else 18)
            top.text(x - 1.8 * ui, y + 4.5 * ui, "!", 12 * ui, (*(WHITE if level == 2 else INK), 1), True)
            top.spot(x - 9 * ui, y, x + 9 * ui, y + 18 * ui, 'CHOOSE', obj.name)
    top.draw(1.3)
    tray, menu, covered = None, None, _covered(room, ui)
    full, side = room, _side(room, ui, scene)
    now['tray'] = 0.0, 0.0, 0.0
    if covered:
        menu, tray = _palette(over, room, ui)
        room = (room[0] + covered, *room[1:])
    room, now['side'] = (*room[:2], room[2] - side, room[3]), 1e9
    if not found and not now['tool']:
        _welcome(over, room, ui)
    elif not drag:
        _info(over, scene, chosen(scene), room[0], room[2], room[1], room[3], ui, pins)
    _status(over, scene, found, room, ui)
    clipped_ = _program(over, scene, full, ui) if side else None
    over.draw(1.3)
    for pen, box in clipped_ or ():
        pen.cut(box)
        pen.draw(1.3, clip=box)
        over.spots += pen.spots
    if menu:
        menu[0].draw(1.3, clip=menu[1])
        over.spots += menu[0].spots
    if tray:
        under, pictures, words, box = tray
        under.draw(1.2, clip=box)
        words.draw(1.3, clip=box)
        shots = [(guide._picture("@" + what, _spin.get(_page(what), (0, 0))[0] + guide.START, lit, 2.0), x, y, size) for what, x, y, size, lit in pictures]
        with clipped(box):
            for shot in shots:
                guide._stamp(*shot)
        over.spots += words.spots
    if now['menu'] and now['region'] == region.as_pointer():
        card = Canvas(ui)
        pin_menu.draw(card, full, ui, now['pick'])
        card.draw(1.3)
        over.spots += card.spots
    elif now['mouse'] and not drag and now['region'] == region.as_pointer():
        tip = Canvas(ui)
        _hover_tip(tip, scene, found, layout, pins, room, ui)
        tip.draw(1.3)
    over.spots = top.spots + over.spots
    _canvas[region.as_pointer()] = over


def _legs(eye, pen, found, picked):
    """Marks the legs of the part under the mouse and of the selected ones."""
    for obj in found:
        b = obj.flow_bench
        if b.kind in {'WIRE', 'CONTROLLER', 'BOARD'} or obj.name != picked and not obj.select_get():
            continue
        legs, marks, size = bench.legs(obj), pinout.marks(b.kind), min(max(eye.z * 0.62, 8 * eye.ui), 12 * eye.ui)
        x0, y0, x1, y1 = _around(b)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        level = len({y for _x, y, _s, _l in legs}) == 1
        for (x, y, _side, _label), (mark, color) in zip(legs, marks):
            if color == pinout.GRAY:
                continue
            px, py = eye.to(x, y)
            far = max(1.5 * eye.z, eye.z * 0.5 + size)
            if bench.KINDS[b.kind].reach:       # beyond the ends
                a = math.atan2(y - cy, x - cx)
                px, py = px + far * 1.15 * math.cos(a), py + far * 1.15 * math.sin(a)
            elif len(legs) == 3 or loose(b.kind):       # in front of the row, as it is turned
                a = math.radians(-90 + 90 * b.turn)
                px, py = px + far * math.cos(a), py + far * math.sin(a)
            elif level:
                py -= far
            else:
                py += far if y > cy else -far
            pinout._tag(pen, px, py, mark, color, size)


def _around(b):
    """A box around something, in steps."""
    if bench.KINDS[b.kind].reach:
        return min(b.x, b.x2) - 0.6, min(b.y, b.y2) - 0.8, max(b.x, b.x2) + 0.6, max(b.y, b.y2) + 0.8
    return rect(b)


def _status(pen, scene, found, room, ui):
    what = now['pick'][0] if now['pick'] else None
    text = now['note'] or HINTS.get(what, HINTS[None])
    net = scene.flow_net
    if now['tool'] and not found:
        kind, _space, board = now['tool'].partition(" ")
        text = "Put it anywhere here to start a circuit" + (". A breadboard comes along with it" if _ground(found, kind, board or 'UNO') else "")
    elif now['tool']:
        kind = now['tool'].split()[0]
        text = ("Drag from one hole to the other" if bench.KINDS[kind].reach else "Click where it goes") + ". R turns it, Esc puts it away, Shift keeps it for more"
    elif found and not net.live and not net.electric_field and not now['note']:
        text = "Turn on Live at the top to see it work"
    if text and found or now['tool'] or now['note']:
        text = pen.fit(text, 11 * ui, room[2] - room[0] - 64 * ui)
        wide = pen.wide(text, 11 * ui) + 28 * ui
        x, y = room[0] + 18 * ui, room[3] - 40 * ui
        pen.box(x, y, x + wide, y + 24 * ui, (*WHITE, 0.92), 12 * ui, (*(WARM if now['note'] else CYAN), 0.7), (*ICE, 0.92))
        pen.text(x + 14 * ui, y + 8 * ui, text, 11 * ui, (*INK, 1))


def _hover_tip(pen, scene, found, layout, pins, room, ui):
    if not now['pick']:
        return
    kind, name, what = now['pick']
    x, y = now['mouse']
    obj = scene.objects.get(name) if isinstance(name, str) and name else None
    if kind == 'KIND':
        key = name.split()
        about = boards.BOARDS[key[1]] if len(key) > 1 else bench.KINDS[key[0]]
        page = _page(name)
        _tip(pen, x, y, [about.label, about.text, "Drag it onto the board. Right click to read about it"], room, ui, page if page in pinout.PINS else None)
    elif kind == 'PLAN':
        _tip(pen, x, y, [bench_plans.PLANS[name][0], bench_plans.PLANS[name][1]], room, ui)
    elif kind in {'PIN', 'HOLE'} or obj and (kind == 'END' or what is not None and kind == 'PART'):
        spot = what if kind == 'HOLE' else bench.legs(obj)[what][:2]
        at = pin_at(found, spot)
        obj, what = at if at else (Room(found).sockets.get(spot, (None, None)) if kind == 'HOLE' else (obj, what))
        pin_label.draw(pen, x, y, pin_label.describe(scene, found, layout, spot, obj, what), room, ui, "Click to add parts. Drag to add a wire" if kind in {'PIN', 'HOLE'} else "Click to add parts")
    elif kind == 'PART' and obj:
        lines = display.lines_for(scene.flow_net.electric_field, name, scene.frame_current) if scene.flow_net.electric_field else []
        flip = bench.TOGGLES.get(obj.flow_bench.kind)
        _tip(pen, x, y, [name, *lines[:3], "Click to press it" if obj.flow_bench.kind == 'BUTTON' else "Click to turn it on or off" if flip else ""], room, ui)


def _ghosts(eye, pen, scene, found):
    """What is being placed or drawn right now."""
    drag, spot = now['drag'], now['mouse']
    if drag and drag['kind'] in {'NEW', 'END'}:
        a = drag['from']
        b = drag.get('to') or drag['at']
        pts = [eye.to(*p) for p in (a, b)]
        good = bool(drag.get('to'))
        color = bench_make.WIRES[drag['tint']][2] if good else SOFT
        _ribbon(pen, [pts[0], ((pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2), pts[1]], eye.z * 0.55, (*color, 0.9 if good else 0.5))
        for p in pts:
            pen.circle(*p, eye.z * 0.45, (*color, 1), 12)
        return
    if not now['tool'] or drag and drag['kind'] != 'OUT' or not spot or now['pick'] and now['pick'][0] in PANEL:
        return
    place, good = _held(scene, found, *eye.back(*spot))
    tone = CYAN if good else (0.9, 0.2, 0.15)
    r = _around(place)
    a, c = eye.to(*r[:2]), eye.to(*r[2:])
    pen.box(*a, *c, (*tone, 0.22), 0.4 * eye.z, (*tone, 0.95))
    for x, y, _side, _label in bench.legs_of(place.kind, place):
        pen.circle(*eye.to(x, y), eye.z * 0.34, (*tone, 0.95), 12)


PANEL = {'KIND', 'PLAN', 'GROUP', 'NOTHING', 'SETTINGS', 'TURN', 'DELETE', 'FIX', 'START', 'CHOOSE', 'READ', 'VIEW', 'LEAD', 'CODE', 'BRAIN', 'ADD'}


def _ground(found, kind, board='UNO'):
    """The breadboard that comes along with a part that needs one, while there is none yet. Not a real object."""
    if loose(kind, board) or kind == 'TERMINAL' or any(o.flow_bench.kind == 'BOARD' for o in found):
        return None
    place, room = ghost('BOARD', 0, 0), Room(found)
    if not room.fits(place):
        place.y = min(o.flow_bench.y for o in found) - 30
    return SimpleNamespace(name="new", flow_bench=place)


def _held(scene, found, x, y):
    """(place, whether it fits) of the part in hand with the mouse at x, y."""
    kind, _space, board = now['tool'].partition(" ")
    ground = _ground(found, kind, board or 'UNO')
    if ground:              # it goes to the closest place there, wherever it is let go
        found, (x0, y0, x1, y1) = [*found, ground], rect(ground.flow_bench)
        x, y = round(min(max(x, x0 + 2), x1 - 2 - bench.KINDS[kind].reach)), round(min(max(y, y0 + 2), y1 - 2))
    info, x, y = bench.KINDS[kind], round(x), round(y)
    place = ghost(kind, x, y, x + info.reach, y, now['turn'], board or 'UNO')
    if loose(kind, place.board):
        x0, y0, x1, y1 = bounds(kind, place.board, now['turn'])
        place.x, place.y = round(x - (x0 + x1) / 2), round(y - (y0 + y1) / 2)
    room = Room(found)
    if info.reach:
        if now['turn'] % 2:
            place.x2, place.y2 = x, y + info.reach
        if ground:
            for step in range(9):       # the lines at the rim and the ditch have no holes everywhere
                for dy in (-step, step):
                    moved = ghost(kind, place.x, place.y + dy, place.x2, place.y2 + dy, now['turn'], place.board)
                    if room.fits(moved):
                        return moved, True
        return place, room.fits(place)
    return place, room.near(place, 9 if ground else 5)


# ---- the view

def fit(region, room, found, ui):
    """Show everything that is on the bench."""
    boxes = [_around(o.flow_bench) for o in found] or [(-1.2, -1.3, 63.2, 18.3)]
    x0, y0, x1, y1 = min(b[0] for b in boxes) - 2, min(b[1] for b in boxes) - 2, max(b[2] for b in boxes) + 2, max(b[3] for b in boxes) + 2
    left = room[0] + _covered(room, ui)
    room = (*room[:2], max(room[2] - _side(room, ui), left + 50), room[3])
    wide, tall = max(room[2] - left, 50), max(room[3] - room[1] - 52 * ui, 50)
    z = min(wide / (x1 - x0), tall / (y1 - y0), 26 * ui)
    now['zoom'] = max(z / ui, 1.0)
    now['x'] = (x0 + x1) / 2 - ((left + room[2]) / 2 - region.width / 2) / z
    now['y'] = (y0 + y1) / 2 - ((room[1] + room[3] - 52 * ui) / 2 - region.height / 2) / z


def show(context, area=None):
    """Turn a node editor to the breadboard."""
    area = area or (context.area if context.area and context.area.type == 'NODE_EDITOR' else next(
        (a for a in context.screen.areas if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type in guide.own() | {nodes.TREE}), None))
    if area is None:
        return False
    views.enter(area)
    space = area.spaces.active
    if space.tree_type != EDITOR:
        guide.turn(area, EDITOR)
    else:
        added.close()
    return True


def take(what):
    """Hold a new part, ready to be placed. what: (kind, board)."""
    now.update(tool=" ".join(what).strip(), turn=0, note="")
    redraw()


def read(context, obj):
    """Open the page of something on the bench. The view here stays as it is."""
    now.update(tool=None, mouse=None, pick=None)
    return look_up(context, guide_text.page_of(obj.flow_bench.kind, obj.flow_bench.board))


def look_up(context, page):
    """Open a page. In a guide that is open already, if there is one, and a note says so."""
    if any(area != context.area for _window, area in guide.places()):
        now['note'] = f"{guide.names[page]} is open in the Parts Guide"
    with views.at(None):
        return guide.show(context, page, context.area)


# ---- changes

def after(context, message):
    """Once something on the bench has changed."""
    context.view_layer.update()
    bpy.ops.ed.undo_push(message=message)
    redraw()


def select(context, obj, extend=False):
    if not extend:
        for other in context.selected_objects:
            other.select_set(False)
    if obj:
        obj.select_set(True)
        context.view_layer.objects.active = obj


def tint_for(room, spot, obj=None):
    """A usual color for a wire that starts here: red for the positive supply, black for ground."""
    net = room.layout.net(*spot)
    if net[1:] and net[1] == 'RAIL':
        return 'RED' if bench.RAILS[net[2]] == '+' else 'BLACK'
    owner = room.sockets.get(spot) or room.plugs.get(spot)
    if owner and owner[0].flow_bench.kind in {'CONTROLLER', *LOOSE}:
        obj, k = owner
        label = bench.legs(obj)[k][3].partition('.')[0]
        if label in {'GND', 'G', '-'}:
            return 'BLACK'
        if label in {'5V', '3V3', 'VIN', '+', '3V'}:
            return 'RED'
    wires = sum(o.flow_bench.kind == 'WIRE' for o in room.found)
    return ('GREEN', 'YELLOW', 'BLUE', 'ORANGE', 'PURPLE', 'WHITE')[wires % 6]


def riders(found, obj):
    """[(object, end)] of what comes along when something is moved: the wires in its sockets, or all on a breadboard."""
    b = obj.flow_bench
    if b.kind == 'BOARD':
        layout = bench.Layout([obj])
        spots = [(o, k, layout.on_board(x, y)) for o in found if o != obj for k, (x, y, _s, _l) in enumerate(bench.legs(o))]
        out = []
        for other in {o.name: o for o, _k, _on in spots}.values():
            rows = [(k, on) for o, k, on in spots if o == other]
            if bench.KINDS[other.flow_bench.kind].reach:
                out += [(other, k) for k, on in rows if on]
            elif any(on for _k, on in rows):
                out.append((other, None))
        return out
    if not loose(b.kind, b.board):
        return []
    mine = {(x, y) for x, y, _s, _l in bench.legs(obj)}
    return [(o, k) for o in found if bench.KINDS[o.flow_bench.kind].reach for k, (x, y, _s, _l) in enumerate(bench.legs(o)) if (x, y) in mine]


def turn(context, obj):
    b = obj.flow_bench
    if bench.KINDS[b.kind].reach or b.kind == 'BOARD':
        return False
    found = bench.items(context.scene)
    room = Room(found, (obj,))
    along = riders(found, obj)
    for k in range(1, 4):
        place = ghost(b.kind, b.x, b.y, turn=(b.turn + k) % 4, board=b.board)
        for axis, name in enumerate('xy'):      # about its middle, not about its first leg
            was, new = (sorted(leg[axis] for leg in bench.legs_of(b.kind, p)) for p in (b, place))
            setattr(place, name, getattr(b, name) + int((was[0] + was[-1] - new[0] - new[-1]) / 2))
        if room.near(place):
            old = [leg[:2] for leg in bench.legs(obj)]
            b.x, b.y, b.turn = place.x, place.y, place.turn
            fresh = [leg[:2] for leg in bench.legs(obj)]
            for wire, end in along:
                w = wire.flow_bench
                spot = fresh[old.index((w.x, w.y) if end == 0 else (w.x2, w.y2))]
                _put_end(w, end, *spot)
            return True
    return False


def _put_end(b, end, x, y):
    if end == 0:
        if (b.x, b.y) != (x, y):
            b.x, b.y = x, y
    elif (b.x2, b.y2) != (x, y):
        b.x2, b.y2 = x, y


def wake(context):
    """The first thing on the bench turns live mode on, so that it works without another click."""
    net = context.scene.flow_net
    if not net.live and not net.electric_field and not bpy.app.background:
        net.live = True


def make(context, kind, place, tint=None):
    first = not bench.items(context.scene)
    obj = bench_make.add(context.scene, kind, place.x, place.y, place.x2, place.y2, place.turn, place.board, tint)
    select(context, obj)
    if first:
        now.all(zoom=0.0)
        frame(context)
    wake(context)
    after(context, f"Add {bench.KINDS[kind].label}")
    return obj


def frame(context):
    """Look at the bench in the 3D views."""
    from mathutils import Vector
    found = bench.items(context.scene)
    if not found or not context.screen:
        return
    context.view_layer.update()
    corners = np.array([o.matrix_world @ Vector(c) for o in found for c in o.bound_box])
    for area in context.screen.areas:
        if area.type == 'VIEW_3D':
            view = area.spaces.active.region_3d
            area.spaces.active.overlay.show_relationship_lines = False      # else a line leads from every part to the bench
            view.view_location = (corners.min(0) + corners.max(0)) / 2
            view.view_distance = float(np.linalg.norm(np.ptp(corners, axis=0))) * 1.1
            view.view_perspective = 'PERSP'
            view.view_rotation = (0.89, 0.45, 0.03, 0.06)


def plan(context, key):
    made = bench_plans.build(context.scene, key)
    select(context, None)
    now.all(zoom=0.0)
    frame(context)
    wake(context)
    after(context, f"Add {bench_plans.PLANS[key][0]}")
    return made


def delete(context, objs):
    names = [o.name for o in objs]
    if objs:
        bench_make.remove(objs)
        now['pick'] = None
        after(context, f"Delete {names[0]}" if len(names) == 1 else "Delete Parts")


# ---- the mouse and the keys

def _here(context):
    space = context.space_data
    return space and space.type == 'NODE_EDITOR' and space.tree_type == EDITOR and context.region and context.region.type == 'WINDOW' \
        and context.mode == 'OBJECT'


def look(context, region, x, y):
    """The mouse is at x, y of a region. Called by hover.py."""
    ui = context.preferences.system.ui_scale
    views.enter(next((a for _w, a in places() if any(r == region for r in a.regions)), None))
    for other in now.kept.values():
        if other['mouse'] and other['region'] != region.as_pointer():
            other.update(mouse=None, pick=None)
    pen, old = _canvas.get(region.as_pointer()), now['pick']
    now['mouse'], now['region'] = (x, y), region.as_pointer()
    scenery.touch()
    found = pen.hit(x, y) if pen else None
    if found:
        now['pick'] = found[4], found[5], None
    else:
        now['pick'] = pick(context.scene, *Eye(region, ui).back(x, y)) if now['zoom'] and context.mode == 'OBJECT' else None
    what = now['pick']
    name = what[1] if what and what[0] in {'PART', 'END', 'CHOOSE', 'PIN'} else None
    hover.point(name, 'BENCH' if name else None)
    if now['pick'] != old:
        now['note'] = ""
        if what and what[0] == 'KIND' and not bpy.app.timers.is_registered(_turning):
            now['spun'] = time.perf_counter()
            bpy.app.timers.register(_turning, first_interval=0.01)
    redraw()


def away():
    """The mouse left the breadboard."""
    found = [d for d in now.kept.values() if d['mouse']]
    for d in found:
        d.update(mouse=None, pick=None)
    if found:
        redraw()


class FLOW_OT_bench(bpy.types.Operator):
    bl_idname = "flow_sim.bench"
    bl_label = "Breadboard"
    bl_description = "Build circuits on a breadboard, with Arduino and ESP boards. They are built in 3D and simulated at once"

    def execute(self, context):
        if not show(context):
            self.report({'WARNING'}, "Open a node editor first, for example in the Sim tab")
            return {'CANCELLED'}
        return {'FINISHED'}


class FLOW_OT_bench_press(bpy.types.Operator):
    """Place, move and wire up parts on the breadboard"""
    bl_idname = "flow_sim.bench_press"
    bl_label = "Use the Breadboard"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return _here(context)

    def invoke(self, context, event):
        views.enter(context.area)
        self.region, self.start = context.region, (event.mouse_region_x, event.mouse_region_y)
        self.ui = context.preferences.system.ui_scale
        now['note'] = ""
        look(context, self.region, *self.start)
        what = now['pick']
        if now['menu'] and not (what and what[0] == 'ADD'):
            if not (what and what[0] == 'NOTHING') or event.type != 'LEFTMOUSE':        # beside it
                now['menu'] = None
                redraw()
            return {'FINISHED'}
        if event.type == 'MIDDLEMOUSE' or event.type == 'LEFTMOUSE' and event.alt:
            return self._begin(context, dict(kind='PAN', x=now['x'], y=now['y']))
        if what and what[0] in PANEL:
            self._click(context, *what[:2])
            if what[0] == 'KIND' and now['tool']:       # hold on to it to drag it out of the list
                return self._begin(context, dict(kind='OUT'))
            return {'FINISHED'}
        scene, eye = context.scene, Eye(self.region, self.ui)
        found, (x, y) = bench.items(scene), eye.back(*self.start)
        self.found = found
        if now['tool']:
            kind = now['tool'].split()[0]
            if not bench.KINDS[kind].reach or _ground(found, kind):
                return self._drop(context, event, x, y)
            room = Room(found)
            spot = room.landing(x, y)
            if spot is None:
                now['note'] = "Start at a hole of a breadboard or at a pin"
                redraw()
                return {'FINISHED'}
            tint = tint_for(room, spot) if kind == 'WIRE' else 'YELLOW'
            return self._begin(context, {'kind': 'NEW', 'part': kind, 'from': spot, 'at': (x, y), 'to': None, 'tint': tint})
        if what is None:
            select(context, None)
            return self._begin(context, dict(kind='PAN', x=now['x'], y=now['y']))
        kind, name, more = what
        obj = scene.objects.get(name) if name else None
        if kind == 'HOLE' or kind == 'PIN':
            spot = more if kind == 'HOLE' else bench.legs(obj)[more][:2]
            room = Room(found)
            if obj:
                select(context, obj)
            start = spot if room.empty(*spot) else bench.free_near(room.layout, room.plugs, *spot)
            if start is None and kind == 'PIN' and not self._end_at(spot):
                now['note'] = "This strip has no empty hole left"
            return self._begin(context, {'kind': 'NEW', 'part': 'WIRE', 'from': start, 'at': (x, y), 'to': None,
                                         'tint': tint_for(room, spot), 'click': spot, 'pin': (name, more) if kind == 'PIN' else room.sockets.get(spot)})
        if kind == 'END':
            select(context, obj, event.shift)
            b = obj.flow_bench
            pin = pin_at(found, bench.legs(obj)[more][:2]) or (obj, more)       # a click there opens its menu
            return self._begin(context, {'kind': 'END', 'obj': name, 'end': more, 'from': (b.x2, b.y2) if more == 0 else (b.x, b.y), 'at': (x, y),
                                         'to': None, 'tint': b.tint if b.kind == 'WIRE' else 'YELLOW', 'pin': (pin[0].name, pin[1])})
        extend = event.shift
        if kind == 'PART':
            if not obj.select_get() or extend:
                select(context, obj, extend)
            context.view_layer.objects.active = obj
        else:
            select(context, None)
        moved = [obj] if kind == 'BOARD' else [o for o in found if o.select_get()] or [obj]
        parts, along = {o.name: None for o in moved}, []
        for one in moved:
            along += [(o.name, k) for o, k in riders(found, one) if o.name not in parts]
        self.old = {n: self._state(scene.objects[n]) for n in {*parts, *(n for n, _k in along)}}
        return self._begin(context, dict(kind='MOVE', parts=list(parts), along=list(dict.fromkeys(along)), press=(x, y), name=name, last=(0, 0), leg=more))

    def _end_at(self, spot):
        return any(o.flow_bench.kind == 'WIRE' and spot in [leg[:2] for leg in bench.legs(o)] for o in self.found)

    @staticmethod
    def _state(obj):
        b = obj.flow_bench
        return b.x, b.y, b.x2, b.y2

    def _begin(self, context, drag):
        now['drag'], self.moved = drag, False
        self.end = 'MIDDLEMOUSE' if drag['kind'] == 'PAN' and now['pick'] is not None else None
        context.window_manager.modal_handler_add(self)
        redraw()
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        views.enter(context.area)
        drag = now['drag']
        if drag is None:
            return {'CANCELLED'}
        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            if drag['kind'] == 'MOVE':
                self._restore(context)
            now['drag'] = None
            redraw()
            return {'CANCELLED'}
        x, y = event.mouse_x - self.region.x, event.mouse_y - self.region.y
        if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            if math.hypot(x - self.start[0], y - self.start[1]) > 4 * self.ui:
                self.moved = True
            self._move(context, drag, x, y)
            return {'RUNNING_MODAL'}
        if event.type in {'LEFTMOUSE', 'MIDDLEMOUSE'} and event.value == 'RELEASE':
            now['drag'] = None
            self._finish(context, event, drag, x, y)
            redraw()
            return {'FINISHED'}
        return {'RUNNING_MODAL'}

    def cancel(self, _context):
        now['drag'] = None

    def _move(self, context, drag, x, y):
        eye = Eye(self.region, self.ui)
        if drag['kind'] == 'PAN':
            now['x'] = drag['x'] - (x - self.start[0]) / eye.z
            now['y'] = drag['y'] - (y - self.start[1]) / eye.z
        elif drag['kind'] == 'OUT':
            look(context, self.region, x, y)
        elif drag['kind'] in {'NEW', 'END'}:
            drag['at'] = eye.back(x, y)
            if self.moved:
                own = (context.scene.objects[drag['obj']],) if drag['kind'] == 'END' else ()
                spot = Room(self.found, own).landing(*drag['at'])
                drag['to'] = spot if spot != drag['from'] else None
        elif drag['kind'] == 'MOVE' and self.moved:
            at = eye.back(x, y)
            step = round(at[0] - drag['press'][0]), round(at[1] - drag['press'][1])
            if step != drag['last']:
                drag['last'] = step
                self._shift(context, drag, *step)
        redraw()

    def _shift(self, context, drag, dx, dy):
        """Move the parts to where they fit best near the mouse."""
        objects = context.scene.objects
        own = {*drag['parts'], *(n for n, _k in drag['along'])}
        room = Room(self.found, [objects[n] for n in own])
        spots = []
        for name in drag['parts']:
            b, (x, y, x2, y2) = objects[name].flow_bench, self.old[name]
            spots.append(ghost(b.kind, x + dx, y + dy, x2 + dx, y2 + dy, b.turn, b.board))
        if len(spots) == 1 and not bench.KINDS[spots[0].kind].reach:
            good = room.near(spots[0], 3)
        else:
            good = all(room.fits(p) for p in spots) or any(
                self._try(room, spots, *off) for off in ((0, 1), (0, -1), (1, 0), (-1, 0), (0, 2), (0, -2)))
        if not good:
            return
        for name, spot in zip(drag['parts'], spots):
            b = objects[name].flow_bench
            _put_end(b, 0, spot.x, spot.y)
            _put_end(b, 1, spot.x2, spot.y2)
        first = self.old[drag['parts'][0]]
        dx, dy = spots[0].x - first[0], spots[0].y - first[1]
        for name, end in drag['along']:
            x, y, x2, y2 = self.old[name]
            b = objects[name].flow_bench
            if end in {0, None}:
                _put_end(b, 0, x + dx, y + dy)
            if end in {1, None}:
                _put_end(b, 1, x2 + dx, y2 + dy)

    @staticmethod
    def _try(room, spots, dx, dy):
        moved = [ghost(p.kind, p.x + dx, p.y + dy, p.x2 + dx, p.y2 + dy, p.turn, p.board) for p in spots]
        if all(room.fits(p) for p in moved):
            spots[:] = moved
            return True
        return False

    def _restore(self, context):
        for name, (x, y, x2, y2) in self.old.items():
            b = context.scene.objects[name].flow_bench
            _put_end(b, 0, x, y)
            _put_end(b, 1, x2, y2)

    def _drop(self, context, event, x, y):
        """Put down the part in hand."""
        place, good = _held(context.scene, bench.items(context.scene), x, y)
        if not good:
            now['note'] = "It lies beside the breadboard, where nothing else is" if loose(place.kind, place.board) \
                else "Its leads need empty holes on a breadboard"
            redraw()
            return {'FINISHED'}
        if not event.shift:
            now['tool'] = None
        ground = _ground(bench.items(context.scene), place.kind, place.board)
        if ground:
            make(context, 'BOARD', ground.flow_bench)
        made = make(context, place.kind, place, tint_for(Room(bench.items(context.scene)), (place.x, place.y)) if place.kind == 'WIRE' else None)
        if ground:
            now['zoom'] = 0.0
            frame(context)
        if place.kind == 'TERMINAL':
            choose_part(context, made)
        return {'FINISHED'}

    def _finish(self, context, event, drag, x, y):
        eye, kind, scene = Eye(self.region, self.ui), drag['kind'], context.scene
        if kind == 'OUT':
            look(context, self.region, x, y)
            if self.moved and now['tool'] and not (now['pick'] and now['pick'][0] in PANEL):
                self._drop(context, event, *eye.back(x, y))
        elif kind == 'NEW':
            if drag['to'] and drag['from']:
                (ax, ay), (bx, by) = drag['from'], drag['to']
                if not event.shift:
                    now['tool'] = None
                make(context, drag['part'], ghost(drag['part'], ax, ay, bx, by), drag['tint'] if drag['part'] == 'WIRE' else None)
            elif not self.moved:
                if drag.get('click'):
                    self._menu(context, drag['click'], drag['pin'])
                elif now['tool']:       # a click puts it down with its usual length
                    place, good = _held(scene, self.found, *eye.back(x, y))
                    if good:
                        now['tool'] = None if not event.shift else now['tool']
                        make(context, place.kind, place, drag['tint'] if place.kind == 'WIRE' else None)
                    else:
                        now['note'] = "Drag to the hole for its other lead"
                else:
                    select(context, None)
            else:
                now['note'] = "A wire ends in a hole of a breadboard or at a pin"
        elif kind == 'END':
            if drag['to']:
                _put_end(scene.objects[drag['obj']].flow_bench, drag['end'], *drag['to'])
                after(context, "Move Leg")
            elif not self.moved and not event.shift:
                self._menu(context, None, drag['pin'])
        elif kind == 'MOVE':
            if self.moved:
                after(context, "Move Parts")
            else:
                obj = scene.objects.get(drag['name'])
                key = obj and bench.TOGGLES.get(obj.flow_bench.kind)
                if key and not event.shift:
                    live.press(context, obj, key)
                    bench_make.refresh(obj)
                    after(context, "Press Button" if key == 'closed' else "Switch")
                elif obj and drag['leg'] is not None and not event.shift:
                    self._menu(context, None, (obj, drag['leg']))

    @staticmethod
    def items(scene):
        return bench.items(scene)

    @staticmethod
    def _menu(context, spot, pin):
        """Ask what to add at a hole, or at a lead: (object or its name, number)."""
        obj, k = pin or (None, 0)
        obj = context.scene.objects.get(obj) if isinstance(obj, str) else obj
        pin_menu.open_menu(context, bench.legs(obj)[k][:2] if obj else spot, obj, k)

    def _middle(self, context):
        return _covered(margins(context), self.ui) / 2

    def _stay(self, context, was):
        """Keep the bench in the middle of what the list leaves free."""
        if now['zoom']:
            now['x'] -= (self._middle(context) - was) / Eye(self.region, self.ui).z

    def _click(self, context, action, what):
        scene = context.scene
        if action == 'GROUP':
            was = self._middle(context)
            now['open'], now['scroll'] = None if now['open'] == what else what, 0.0
            self._stay(context, was)
        elif action == 'VIEW':
            was, prefs = self._middle(context), _prefs()
            if prefs:
                prefs.parts_view = what
            now['scroll'] = 0.0
            self._stay(context, was)
        elif action == 'READ':
            read(context, scene.objects[what])
        elif action == 'KIND':
            now['tool'], now['turn'] = (None, 0) if now['tool'] == what else (what, 0)
        elif action == 'PLAN':
            plan(context, what)
            now['pick'] = None
        elif action == 'START':
            now['pick'] = None
            bench_plans.empty(scene, 0, 0)
            frame(context)
            now['zoom'] = 0.0
            wake(context)
            after(context, "Add Breadboard")
        elif action == 'SETTINGS':
            bpy.ops.wm.call_panel(name="FLOW_PT_bench", keep_open=True)
        elif action == 'ADD':
            pin_menu.choose(what)
        elif action == 'BRAIN':
            coded = _coded(scene)
            if coded:
                coded[1].click(context, coded[0], what)
        elif action == 'CODE':
            _code(context, scene.objects[what])
        elif action == 'LEAD':
            choose_part(context, scene.objects[what])
        elif action == 'TURN':
            if turn(context, scene.objects[what]):
                after(context, "Turn Part")
            else:
                now['note'] = "It has no room to turn here"
        elif action == 'DELETE':
            delete(context, [scene.objects[what]])
        elif action == 'CHOOSE':
            select(context, scene.objects.get(what))
        elif action == 'FIX':
            name, text, k = what
            bpy.ops.flow_sim.fix('EXEC_DEFAULT', True, name=name, text=text, index=k)
        redraw()


def open_rule(context, obj, k):
    """Show what a pin of a board does: its rule, or the program."""
    if not brain.by_rules(obj):
        _code(context, obj, True)
    else:
        bpy.ops.flow_sim.bench_pin('INVOKE_DEFAULT', name=obj.name, pin=boards.BOARDS[obj.flow_bench.board].pins[k].label)


def _code(context, obj, keep=False):
    """Let the add-on that runs programs show the one of a board. The first one, where none is chosen yet."""
    maker = brain.maker_of(obj) or next(iter(brain.makers().values()))
    if now['pick'] != ('CODE', obj.name, None) or now['code'] != obj.name:
        select(context, obj)
        maker.open(context, obj)
    now['code'] = "" if now['code'] == obj.name and hasattr(maker, 'panel') and not keep else obj.name
    now['zoom'], now['pick'] = 0.0, None
    redraw()


class FLOW_OT_bench_key(bpy.types.Operator):
    """Keys and the wheel over the breadboard"""
    bl_idname = "flow_sim.bench_key"
    bl_label = "Breadboard Keys"
    bl_options = {'INTERNAL'}
    action: StringProperty()

    @classmethod
    def poll(cls, context):
        return _here(context)

    def invoke(self, context, event):
        views.enter(context.area)
        ui, do = context.preferences.system.ui_scale, self.action
        eye, spot = Eye(context.region, ui), (event.mouse_region_x, event.mouse_region_y)
        scene = context.scene
        picked = [o for o in bench.items(scene) if o.select_get()]
        under = scene.objects.get(now['pick'][1]) if now['pick'] and now['pick'][0] in {'PART', 'END'} else None
        if do in {'ZOOM', 'PAN'} and event.type.startswith(('WHEEL', 'TRACKPADPAN')) and spot[0] >= now['side'] and _coded(scene):
            move = event.mouse_y - event.mouse_prev_y if do == 'PAN' else 54 * ui * (1 if event.type == 'WHEELDOWNMOUSE' else -1)
            obj, maker = _coded(scene)
            maker.scroll(obj, move, spot, ui)
        elif now['menu'] and do not in {'DROP', 'MENU'}:
            pass        # the menu waits for an answer
        elif do in {'ZOOM', 'PAN'} and event.type.startswith(('WHEEL', 'TRACKPADPAN')) and now['tray'][0] <= spot[0] < now['tray'][2]:
            move = event.mouse_y - event.mouse_prev_y if do == 'PAN' else 70 * ui * (1 if event.type == 'WHEELDOWNMOUSE' else -1)
            what = 'rail' if spot[0] < now['tray'][1] else 'scroll'
            now[what] = min(max(now[what] + move, 0.0), now['rail_most' if what == 'rail' else 'most'])
        elif do == 'ZOOM':
            at = eye.back(*spot)
            closer = event.type in {'WHEELUPMOUSE', 'NUMPAD_PLUS'}
            change = 1.15 if closer else 1 / 1.15
            if event.type == 'TRACKPADZOOM':
                change = 1 + (event.mouse_x - event.mouse_prev_x) * 0.01
            now['zoom'] = min(max(now['zoom'] * change, 2.0), 60.0)
            here = Eye(context.region, ui).back(*spot)
            now['x'] += at[0] - here[0]
            now['y'] += at[1] - here[1]
        elif do == 'PAN':
            now['x'] -= (event.mouse_x - event.mouse_prev_x) / eye.z
            now['y'] -= (event.mouse_y - event.mouse_prev_y) / eye.z
        elif do == 'FIT':
            now['zoom'] = 0.0
        elif do == 'DROP':
            now['tool'], now['note'], now['menu'] = None, "", None
        elif do == 'TURN':
            if now['tool']:
                now['turn'] = (now['turn'] + 1) % 4
            else:
                obj = under or (picked[0] if picked else None)
                if obj and turn(context, obj):
                    after(context, "Turn Part")
                elif obj:
                    now['note'] = "It has no room to turn here" if not bench.KINDS[obj.flow_bench.kind].reach else "Drag its ends to turn it"
        elif do == 'DELETE':
            delete(context, picked or ([under] if under else []))
        elif do == 'ALL':
            for obj in bench.items(scene):
                obj.select_set(True)
        elif do == 'MENU' and now['menu']:
            now['menu'] = None
        elif do == 'MENU':
            now['tool'] = None
            name = now['pick'][1] if now['pick'] and now['pick'][0] in {'PART', 'END', 'PIN', 'BOARD', 'HOLE'} else None
            obj = scene.objects.get(name) if name else None
            if now['pick'] and now['pick'][0] == 'HOLE' and not now['pick'][1]:
                now['tool'] = None
                look_up(context, 'BREADBOARD')
            elif now['pick'] and now['pick'][0] == 'KIND':
                look_up(context, _page(now['pick'][1]))
            elif obj:
                select(context, obj)
                read(context, obj)
        redraw()
        return {'FINISHED'}


# ---- settings

def draw_rule(layout, obj, label):
    """The rule of one pin."""
    board, rule = boards.BOARDS[obj.flow_bench.board], bench_make.rule(obj, label)
    pin = boards.pin_of(obj.flow_bench.board, label)
    layout.use_property_split = True
    if rule is None or pin is None:
        layout.label(text="Pin not found", icon='ERROR')
        return
    layout.prop(rule, "mode")
    if rule.mode in {'PWM', 'BLINK'}:
        layout.prop(rule, "duty")
    if rule.mode in {'BLINK', 'FADE'}:
        layout.prop(rule, "seconds")
    if rule.mode == 'FADE':
        layout.prop(rule, "duty", text="Brightest")
    if rule.mode in {'RULE', 'FOLLOW'}:
        layout.prop(rule, "listen")
    if rule.mode == 'RULE':
        layout.row().prop(rule, "when", expand=True)
        layout.prop(rule, "volts")
    if rule.mode in brain.DRIVES - {'HIGH', 'LOW'}:
        layout.prop(rule, "flipped")
    for bad, text in ((rule.mode in brain.DRIVES and 'D' not in pin.caps, "This pin can only listen"),
                      (rule.mode in brain.PULSES and 'P' not in pin.caps, "This pin has no PWM, so it is only on or off"),
                      (rule.mode == 'PULLUP' and 'U' not in pin.caps, "This pin has no pull-up inside")):
        if bad:
            layout.label(text=text, icon='ERROR')
    if rule.mode in brain.DRIVES:
        layout.label(text=f"{board.logic:g} V, keep it under {board.usual * 1000:.0f} mA", icon='INFO')


class FLOW_OT_bench_pin(bpy.types.Operator):
    bl_idname = "flow_sim.bench_pin"
    bl_label = "Rule for a Pin"
    bl_description = "Choose what this pin does"
    bl_options = {'INTERNAL'}
    name: StringProperty()
    pin: StringProperty()

    def invoke(self, context, _event):
        obj = context.scene.objects.get(self.name)
        if obj is None:
            return {'CANCELLED'}
        bench_make.rule(obj, self.pin, True)
        return context.window_manager.invoke_popup(self, width=310)

    def execute(self, _context):
        return {'FINISHED'}

    def draw(self, context):
        obj = context.scene.objects.get(self.name)
        self.layout.label(text=f"Pin {self.pin} of {self.name}", icon='SETTINGS')
        if obj:
            draw_rule(self.layout, obj, self.pin)


class FLOW_OT_bench_forget(bpy.types.Operator):
    bl_idname = "flow_sim.bench_forget"
    bl_label = "Remove Rule"
    bl_description = "The pin only listens again"
    bl_options = {'INTERNAL', 'UNDO'}
    name: StringProperty()
    pin: StringProperty()

    def execute(self, context):
        pins = context.scene.objects[self.name].flow_bench.pins
        k = pins.find(self.pin)
        if k >= 0:
            pins.remove(k)
        redraw()
        return {'FINISHED'}


def _free_pins(_self, context):
    obj = chosen(context.scene) or context.object
    board = boards.BOARDS[obj.flow_bench.board] if obj and bench.is_bench(obj) else None
    used = {p.name for p in obj.flow_bench.pins} if board else ()
    _free_pins.held = [(p.label, p.label, "") for p in board.pins if p.gpio is not None and p.label not in used] if board else []
    return _free_pins.held or [('NONE', "None", "")]


class FLOW_OT_bench_more(bpy.types.Operator):
    bl_idname = "flow_sim.bench_more"
    bl_label = "Add a Rule for a Pin"
    bl_options = {'INTERNAL', 'UNDO'}
    bl_property = "pin"
    pin: EnumProperty(name="Pin", items=_free_pins)

    def invoke(self, context, _event):
        context.window_manager.invoke_search_popup(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        obj = chosen(context.scene) or context.object
        if obj and self.pin != 'NONE':
            bench_make.rule(obj, self.pin, True).mode = 'HIGH'
            redraw()
        return {'FINISHED'}


def draw_settings(layout, context, obj):
    """All settings of something on the bench."""
    from . import FIELDS, LABELS, fields
    b, s = obj.flow_bench, obj.flow_part
    layout.use_property_split = True
    if b.kind == 'CONTROLLER':
        layout.prop(b, "board")
        layout.prop(b, "usb")
        maker = brain.maker_of(obj)
        if brain.makers() or b.brain:
            layout.prop(b, "runs")
        if maker:
            maker.draw(layout, context, obj)
            if not brain.by_rules(obj):
                return
            layout.label(text="The program follows these pin rules until you edit it", icon='INFO')
        for rule in b.pins:
            if boards.pin_of(b.board, rule.name) is None:
                continue
            box = layout.box()
            row = box.row()
            row.label(text=f"Pin {rule.name}", icon='SETTINGS')
            op = row.operator("flow_sim.bench_forget", text="", icon='X', emboss=False)
            op.name, op.pin = obj.name, rule.name
            draw_rule(box, obj, rule.name)
        layout.operator("flow_sim.bench_more", icon='ADD')
        return
    if b.kind == 'WIRE':
        layout.prop(b, "tint")
        return
    if b.kind == 'TERMINAL':
        layout.prop(b, "out")
        if b.out and b.out.flow_part.role in model.TWO_SIDED and b.out.flow_part.role != 'PUMP':
            layout.prop(b, "out_side")
        layout.prop(b, "tint")
        return
    col = layout.column(align=True)
    hidden = {"axis", "unrealistic", "sensor_type", "diameter", "length", "metal", "transistor_type", "relay_rest" if b.kind != 'RELAY' else "axis"}
    for key in fields(s, FIELDS):
        if key not in hidden:
            col.prop(s, key, text=LABELS.get((s.role, key)))


NEW = ('RELAY', 'TRANSISTOR', 'LOAD', 'LED', 'MOTOR', 'BUZZER', 'GENERATOR', 'BATTERY')     # what the menu can make in the Network


def choose_part(context, obj):
    """Ask which part in 3D a wire leads to, or which one a sensor watches."""
    lead = obj.flow_bench.kind == 'TERMINAL'
    if lead:
        rows = [o for o in model.network_parts(context.scene) if leads.fits(o)]
    else:
        rows = [o for o in model.network_parts(context.scene) if leads.reads(obj.flow_part.sensor_type, o)]
    rows.sort(key=lambda o: (o.flow_part.role in model.TUBES and lead, o.name))

    def draw(menu, _context):
        from . import grow
        split = menu.layout.row() if lead else menu.layout
        col = split.column()
        col.label(text="In the Network" if rows else "Nothing in the Network fits yet")
        for part in rows[:24]:
            op = col.operator("flow_sim.bench_lead", text=part.name, icon=grow.ICONS.get(part.flow_part.role, 'MESH_CUBE'))
            op.name, op.target = obj.name, part.name
        if lead:
            col = split.column()
            col.label(text="Add a New One")
            for role in NEW:
                op = col.operator("flow_sim.bench_lead", text=nodes.NODES[role].bl_label, icon=grow.ICONS[role])
                op.name, op.role = obj.name, role
    context.window_manager.popup_menu(draw, title="Lead This Wire To" if lead else "Watch")


class FLOW_OT_bench_lead(bpy.types.Operator):
    bl_idname = "flow_sim.bench_lead"
    bl_label = "Choose Part in 3D"
    bl_description = "Join this with a part in the Network. Both are one simulation"
    bl_options = {'UNDO', 'INTERNAL'}
    name: StringProperty()
    target: StringProperty()
    role: StringProperty()

    def execute(self, context):
        obj, target = context.scene.objects.get(self.name), context.scene.objects.get(self.target)
        if obj is None:
            return {'CANCELLED'}
        if self.role:
            from . import grow
            title = nodes.NODES[self.role].bl_label
            target = grow.make(context, title, self.role, [])
            target.flow_part.role = self.role
            if self.role == 'RELAY':        # one that a 5 V pin can close
                volts = boards_of(context.scene)
                target.flow_part.coil_volts, target.flow_part.coil_watts = volts, 0.02 * volts
        if target is None:
            return {'CANCELLED'}
        if obj.flow_bench.kind == 'TERMINAL':
            if target.flow_part.role == 'PUMP':
                target.flow_part.powered = True
            obj.flow_bench.out = target
        else:
            obj.flow_part.watch = target
        context.view_layer.update()
        redraw()
        return {'FINISHED'}


def boards_of(scene):
    """The logic volts of the first board on the bench."""
    return next((boards.BOARDS[o.flow_bench.board].logic for o in bench.items(scene) if o.flow_bench.kind == 'CONTROLLER'), 5.0)


class FLOW_PT_bench(bpy.types.Panel):
    bl_label = "On the Breadboard"
    bl_space_type = 'NODE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Sim"

    @classmethod
    def poll(cls, context):
        return context.space_data and context.space_data.type == 'NODE_EDITOR' and context.space_data.tree_type == EDITOR

    def draw(self, context):
        obj = chosen(context.scene)
        if obj is None:
            self.layout.label(text="Select a part on the breadboard", icon='INFO')
            return
        self.layout.prop(obj, "name", text="")
        draw_settings(self.layout, context, obj)


class FLOW_PT_bench_check(bpy.types.Panel):
    bl_label = "Circuit Check"
    bl_space_type = 'NODE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Sim"
    poll = FLOW_PT_bench.poll

    def draw(self, context):
        from . import draw_findings
        draw_findings(self.layout, context.scene.flow_net, context.region.width / max(context.preferences.system.ui_scale, 0.1) - 40)


class FLOW_PT_scenery(bpy.types.Panel):
    bl_label = "Background"
    bl_description = "Choose the background of the breadboard and the network"
    bl_space_type = 'NODE_EDITOR'
    bl_region_type = 'HEADER'
    bl_ui_units_x = 10

    def draw(self, _context):
        prefs, col = _prefs(), self.layout.column()
        if prefs:
            col.label(text="Background")
            col.column(align=True).prop(prefs, "scenery", expand=True)
            col.prop(prefs, "scenery_moves")
            col.prop(prefs, "scenery_grid", slider=True)
            col.prop(prefs, "scenery_network")


def draw_header(layout, context):
    """The part of the header that belongs to the breadboard."""
    net = context.scene.flow_net
    playing = context.screen.is_animation_playing
    layout.operator("screen.animation_play", text="Pause" if playing else "Play", icon='PAUSE' if playing else 'PLAY')
    layout.prop(net, "live", icon='RADIOBUT_ON' if net.live else 'RADIOBUT_OFF', toggle=True)
    if net.live:
        layout.operator("flow_sim.restart", text="", icon='FILE_REFRESH')
    layout.operator("flow_sim.bench_key", text="", icon='FULLSCREEN_ENTER').action = 'FIT'
    layout.popover("FLOW_PT_pin_label", text="", icon='INFO')
    layout.popover("FLOW_PT_scenery", text="", icon='COLOR')


class FlowBenchTree(bpy.types.NodeTree):
    """A breadboard from above, with Arduino and ESP boards. What you build here is built in 3D too"""
    bl_idname = EDITOR
    bl_label = "Breadboard"
    bl_icon = 'MESH_GRID'


CLASSES = (FlowBenchTree, *pin_label.CLASSES, *pin_menu.CLASSES, FLOW_PT_scenery, FLOW_OT_bench_lead, FLOW_OT_bench, FLOW_OT_bench_press, FLOW_OT_bench_key, FLOW_OT_bench_pin, FLOW_OT_bench_forget,
           FLOW_OT_bench_more, FLOW_PT_bench, FLOW_PT_bench_check)
_handle, _keys, _stale = None, [], set()


@persistent
@timed("Breadboard on frame")
def _on_frame(*_):
    redraw()


@persistent
@timed("Breadboard on change")
def _on_change(_scene, depsgraph):
    """Models follow settings that change their looks, such as the ohms of a resistor."""
    if not depsgraph.id_type_updated('OBJECT'):
        return
    for change in depsgraph.updates:
        obj = change.id
        if isinstance(obj, bpy.types.Object) and obj.type == 'MESH' and obj.flow_bench.kind:
            _stale.add(obj.name)
    if _stale and not bpy.app.timers.is_registered(_freshen):
        bpy.app.timers.register(_freshen, first_interval=0.01)
    redraw()


@timed("Breadboard models")
def _freshen():
    names = set(_stale)
    _stale.clear()
    for name in names:
        obj = bpy.data.objects.get(name)
        if obj and not bpy.context.mode.startswith('EDIT'):
            bench_make.refresh(obj)
    redraw()


@persistent
def _on_load(*_):
    views.reset()
    now.update(zoom=0.0, pick=None, tool=None, drag=None, note="", menu=None)
    for store in (_shapes, _canvas, _rides, _stale):
        store.clear()


def start():
    global _handle
    bpy.app.handlers.load_post.append(_on_load)
    if bpy.app.background:
        return
    _handle = bpy.types.SpaceNodeEditor.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL')
    scenery.start()
    bpy.app.handlers.frame_change_post.append(_on_frame)
    bpy.app.handlers.depsgraph_update_post.append(_on_change)
    keys = bpy.context.window_manager.keyconfigs.addon
    if not keys:
        return
    own = keys.keymaps.new(name="Node Editor", space_type='NODE_EDITOR')
    flat = keys.keymaps.new(name="View2D")      # zooms and pans before the keys of the editor get their turn
    for table, kind, more in ((own, 'LEFTMOUSE', dict(any=True)), (flat, 'MIDDLEMOUSE', dict(any=True))):
        _keys.append((table, table.keymap_items.new(FLOW_OT_bench_press.bl_idname, kind, 'PRESS', head=True, **more)))
    for kind, action, more in (
            ('WHEELUPMOUSE', 'ZOOM', {}), ('WHEELDOWNMOUSE', 'ZOOM', {}), ('TRACKPADZOOM', 'ZOOM', {}), ('TRACKPADPAN', 'PAN', {}),
            ('NUMPAD_PLUS', 'ZOOM', {}), ('NUMPAD_MINUS', 'ZOOM', {}), ('HOME', 'FIT', {}), ('ESC', 'DROP', {}), ('R', 'TURN', {}),
            ('X', 'DELETE', {}), ('DEL', 'DELETE', {}), ('A', 'ALL', {}), ('RIGHTMOUSE', 'MENU', {})):
        table = flat if action in {'ZOOM', 'PAN'} else own
        item = table.keymap_items.new(FLOW_OT_bench_key.bl_idname, kind, 'ANY' if kind.startswith('TRACKPAD') else 'PRESS', head=True, **more)
        item.properties.action = action
        _keys.append((table, item))


def stop():
    global _handle
    for _window, area in places():
        guide.leave(area)
    for table, item in _keys:
        table.keymap_items.remove(item)
    _keys.clear()
    for timer in (_freshen,):
        if bpy.app.timers.is_registered(timer):
            bpy.app.timers.unregister(timer)
    for rows, own in ((bpy.app.handlers.load_post, _on_load), (bpy.app.handlers.frame_change_post, _on_frame),
                      (bpy.app.handlers.depsgraph_update_post, _on_change)):
        if own in rows:
            rows.remove(own)
    if _handle:
        bpy.types.SpaceNodeEditor.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
    _on_load()
    scenery.stop()
    _bounds.clear()
