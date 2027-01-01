# SPDX-License-Identifier: GPL-3.0-or-later
"""The Schematic page: the network from above, to scale and with the standard symbols, where parts and wires are placed and shaped.

What it shows are the objects in 3D themselves, see schematic.py. A part that is moved here moves there, and the other way round.
"""
import math
import time

import bpy
import numpy as np
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, StringProperty

from . import added, bench, check, clock, desk, diagram, display, fix, guide, guide_text, holo, hover, model, models, nodes, routes, scenery, schematic_keys, signals, tags, views
from . import schematic as sheet
from .bench_view import _halo, _ribbon, pace as pace_of, wake
from .canvas import Canvas, margins
from .guide import CYAN, ICE, INK, SOFT, WARM, WHITE, _mix
from .pace import timed

EDITOR = 'FlowSchematicTree'
RAIL = 208
WATER, WIRE = (0.1, 0.55, 0.88), (0.32, 0.43, 0.56)
RED = (0.9, 0.2, 0.15)
GROUPS = [row for row in guide_text.CHAPTERS if row[0] not in {'BOARD', 'BENCH'}]
SIGNS = {'SOURCE': 'POWER', 'WIRING': 'LINKS', 'LOAD': 'SUN', 'SHAPE': 'COIL', 'CONVERT': 'RIPPLE', 'SENSE': 'EYE', 'FLUID': 'FLOW'}
TOOLS = (('SELECT', "Select", 'ARROWS', "Move parts, drag from a terminal for a wire, drag a wire to shape it"),
         ('WIRE', "Wire", 'LINKS', "Draw a cable or pipe from anywhere to anywhere"),
         ('SHAPE', "Shape", 'TUNE', "A brush that pushes all wires under it. Hold Shift to smooth them"))
# Where the leads of a symbol are, in its square: In, Out and what steers it. Those in UPRIGHT are never turned.
LEADS = {'SWITCH': ((0, 0.4), (1, 0.4)), 'LED': ((0, 0.4), (1, 0.4)), 'INDUCTOR': ((0, 0.42), (1, 0.42)), 'POTENTIOMETER': ((0, 0.36), (1, 0.36)),
         'PWM': ((0, 0.25), (1, 0.25)), 'VALVE': ((0.1, 0.45), (0.9, 0.45)), 'RELAY': ((0.62, 0.95), (0.62, 0.05), (0.08, 0.3)),
         'TRANSISTOR': ((0.68, 1), (0.68, 0), (0, 0.5)), 'MOSFET': ((0.75, 1), (0.75, 0), (0, 0.3))}
UPRIGHT = {'CONVERTER', 'INVERTER', 'RECTIFIER', 'SENSOR', 'CELL', 'MCU'}

# How a part that hangs between a wire and ground is drawn: the lead at the wire and the one at ground
HUNG = {'GENERATOR': ((0.5, 1), (0.5, 0)), 'BATTERY': ((0, 0.5), (1, 0.5)), 'LOAD': ((0, 0.5), (1, 0.5)), 'MOTOR': ((0, 0.5), (1, 0.5))}

now = views.Own({'x': 0.0, 'y': 0.0, 'zoom': 0.0, 'pick': None, 'mouse': None, 'tool': 'SELECT', 'part': None, 'turn': 0, 'open': 'SOURCE', 'drag': None, 'note': "",
                 'region': None, 'plane': 'TOP', 'last': 'TOP', 'brush': 46.0, 'scroll': 0.0, 'most': 0.0, 'list': None, 'side': 0.0, 'menu': None},
                fresh={'menu', 'pick', 'mouse', 'part', 'drag', 'region', 'note'})
_canvas, _rides, _rode = {}, {}, [0.0]


class Eye:
    """Turns places in the world into places on the screen and back."""

    def __init__(self, region, ui):
        self.region, self.ui, self.z = region, ui, max(now['zoom'], 1e-3) * ui
        self.cx, self.cy = region.width / 2, region.height / 2

    def to(self, x, y):
        return self.cx + (x - now['x']) * self.z, self.cy + (y - now['y']) * self.z

    def line(self, points):
        """The same for many points of the world."""
        a, b = sheet.PLANES[now['plane']]
        out = points[:, (a, b)] - (now['x'], now['y'])
        return out * self.z + (self.cx, self.cy)

    def back(self, px, py):
        return now['x'] + (px - self.cx) / self.z, now['y'] + (py - self.cy) / self.z


def places():
    return [(w, a) for w in bpy.context.window_manager.windows for a in w.screen.areas if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type == EDITOR]


def redraw():
    if not bpy.app.background:
        for _window, area in places():
            area.tag_redraw()


def flat():
    """Whether this view shows the diagram, not the layout to scale."""
    return now['plane'] == 'DIAGRAM'


def geo():
    """Where things are in the drawing: the layout or the diagram."""
    return diagram if flat() else sheet


def grid_of(scene):
    if flat():
        return 1.0
    return scene.flow_net.sheet_grid if scene.flow_net.sheet_lock else 0.0


def say(scene, value, digits=3):
    """A length in the units of the scene."""
    units = scene.unit_settings
    value = value * (units.scale_length or 1.0)
    if units.system == 'NONE':
        return f"{value:.{digits}g}"
    return bpy.utils.units.to_string(units.system, 'LENGTH', value, precision=digits, split_unit=units.use_separate, compatible_unit=False)


def symbol_of(obj):
    part = obj.flow_part
    if part.role == 'TRANSISTOR' and part.transistor_type == 'MOSFET':
        return 'MOSFET'
    return part.role


def bench_boxes(scene):
    """What stands on the breadboard, as (name, box), only to know where it is."""
    from mathutils import Vector
    a, b = sheet.PLANES[now['plane']]
    out = []
    if flat():
        return out
    for obj in bench.items(scene):
        if obj.flow_bench.kind != 'WIRE' and obj.visible_get():
            corners = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
            out.append((obj.name, obj.flow_bench.kind, (min(c[a] for c in corners), min(c[b] for c in corners), max(c[a] for c in corners), max(c[b] for c in corners))))
    return out


# ---- what is under the mouse

def _gap(line, x, y):
    """(how far a place is from a line on the screen, the stretch that is closest)"""
    a, d = line[:-1], np.diff(line, axis=0)
    p = np.array((x, y))
    u = np.clip(((p - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-9), 0, 1)
    gap = np.linalg.norm(a + u[:, None] * d - p, axis=1)
    k = int(gap.argmin())
    return float(gap[k]), k


def pick(scene, eye, x, y):
    """(kind, name, more) of what is at a place of the region: END, TERMINAL, PART or WIRE."""
    ui, plane, found = eye.ui, now['plane'], sheet.parts(scene)
    tubes, solids = [o for o in found if sheet.is_tube(o)], [o for o in found if not sheet.is_tube(o)]
    near = lambda p, r: math.hypot(p[0] - x, p[1] - y) < r * ui
    for obj in tubes:
        if obj.select_get():
            line = eye.line(geo().route(obj)[0])
            for k in (0, 1):
                if near(line[-k], 9):
                    return 'END', obj.name, k
            for k in range(1, len(line) - 1) if not flat() else ():
                if near(line[k], 7):
                    return 'POINT', obj.name, k
    best = None
    for obj in solids:
        x0, y0, x1, y1 = _spread(eye, obj)
        middle = math.hypot((x0 + x1) / 2 - x, (y0 + y1) / 2 - y)       # the inside of a small part is the part
        for k, (_side, spot, _way) in enumerate(geo().terminals(obj, plane)):
            px, py = eye.to(*sheet.flat(spot, plane))
            gap = math.hypot(px - x, py - y)
            if gap < 9 * ui and gap < 0.8 * middle and (best is None or gap < best[0]):
                best = gap, obj.name, k
    if best:
        return 'TERMINAL', best[1], best[2]
    on = []
    for obj in solids:
        x0, y0, x1, y1 = _spread(eye, obj)
        if x0 <= x <= x1 and y0 <= y <= y1:
            on.append(((x1 - x0) * (y1 - y0), obj.name))
    if on:
        return 'PART', min(on)[1], None
    best = None
    for obj in tubes:
        points, _line, wide = geo().route(obj)
        gap, k = _gap(eye.line(points), x, y)
        if gap < max(wide * eye.z, 6 * ui) and (best is None or gap < best[0]):
            best = gap, obj.name, k
    return ('WIRE', best[1], best[2]) if best else None


def _spread(eye, obj):
    """The box of a part on the screen, never too small to click."""
    x0, y0, x1, y1 = geo().box(obj, now['plane'])
    a, b = eye.to(x0, y0), eye.to(x1, y1)
    grow_x, grow_y = max(13 * eye.ui - (b[0] - a[0]) / 2, 0), max(13 * eye.ui - (b[1] - a[1]) / 2, 0)
    return a[0] - grow_x, a[1] - grow_y, b[0] + grow_x, b[1] + grow_y


def landing(scene, eye, x, y, kind, but=()):
    """Where the end of a wire goes: (part or None, its side, [(point, way out)], place to show). Snaps to terminals, then to wires, and there to the grid."""
    plane, best = now['plane'], None
    for obj in sheet.parts(scene):
        if obj in but or sheet.is_tube(obj):
            continue
        for side, spot, way in geo().terminals(obj, plane):
            if carries(obj, side) != kind:
                continue
            px, py = eye.to(*sheet.flat(spot, plane))
            gap = math.hypot(px - x, py - y)
            if gap < 17 * eye.ui and (best is None or gap < best[0]):
                best = gap, obj, side, way, (px, py), spot
    if best:
        return best[1], best[2], None, best[4]
    for obj in sheet.parts(scene):          # anywhere on a part with only one terminal
        if obj in but or sheet.is_tube(obj) or carries(obj, 'AUTO') != kind or obj.flow_part.role in model.TWO_SIDED:
            continue
        x0, y0, x1, y1 = _spread(eye, obj)
        if x0 <= x <= x1 and y0 <= y <= y1:
            return obj, 'AUTO', None, ((x0 + x1) / 2, (y0 + y1) / 2)
    for obj in sheet.parts(scene):
        if obj in but or obj.flow_part.role != kind:
            continue
        points = geo().route(obj)[1]
        gap, k = _gap(eye.line(points), x, y)
        if gap < 10 * eye.ui and (best is None or gap < best[0]):
            a, b = points[k], points[k + 1]
            fa, fb = (np.array(eye.to(*sheet.flat(p, plane))) for p in (a, b))
            u = min(max(float((np.array((x, y)) - fa) @ (fb - fa)) / max(float((fb - fa) @ (fb - fa)), 1e-9), 0), 1)
            spot = a + u * (b - a)
            best = gap, obj, spot, eye.to(*sheet.flat(spot, plane))
    if best:
        if grid_of(scene) and not flat():
            spot = sheet.notch(best[1], eye.back(x, y), plane, grid_of(scene))
            return best[1], 'AUTO', [(spot, None)], eye.to(*sheet.flat(spot, plane))
        return best[1], 'AUTO', [(best[2], None)], best[3]
    grid, axes = grid_of(scene), sheet.axes_of(plane)
    spot = np.array(scene.cursor.location)
    spot[axes] = routes.snap(eye.back(x, y), grid)
    return None, 'AUTO', [(spot, None)], eye.to(*spot[axes])


def carries(obj, side):
    """The kind of tube that goes on a side of a part."""
    if side == 'POWER' or obj.flow_part.role in model.ELECTRIC:
        return 'CABLE'
    return 'PIPE'


# ---- drawing

def fit(region, room, scene, ui):
    """Show everything that is there."""
    boxes = [geo().box(o, now['plane']) for o in sheet.parts(scene)] + [b for _n, _k, b in bench_boxes(scene)]
    if boxes:
        x0, y0, x1, y1 = min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)
    if boxes and flat():
        x1, y0 = x1 + diagram.ACROSS - 2 * diagram.HALF, y0 - 1.5       # the names at the right, and the grounds
    elif flat():
        x0, y0, x1, y1 = -12.0, -8.0, 12.0, 8.0
    elif not boxes:
        a, b = sheet.flat(scene.cursor.location, now['plane'])
        x0, y0, x1, y1 = a - 2.5, b - 1.5, a + 2.5, b + 1.5
    left = room[0] + _covered(room, ui)
    high = room[3] - room[1]
    under, above = min(62 * ui, 0.24 * high), min(52 * ui, 0.24 * high)      # for the labels and the tools
    wide, tall = max(room[2] - left - 90 * ui, 60), max(high - under - above, 40)
    z = min(wide / max(x1 - x0, 1e-3), tall / max(y1 - y0, 1e-3))
    if flat():
        z = min(z, 26 * ui)
    now['zoom'] = max(z / ui, 1e-3)
    now['x'] = (x0 + x1) / 2 - ((left + room[2]) / 2 - region.width / 2) / z
    now['y'] = (y0 + y1) / 2 - ((room[1] + under + room[3] - above) / 2 - region.height / 2) / z


def _covered(room, ui):
    wide = room[2] - room[0]
    shown = now['list'] if now['list'] is not None else wide > 640 * ui
    return RAIL * ui if shown and wide > 300 * ui else 0.0


def _rows(scene):
    """{part name: its values} at the playhead, from both networks."""
    out = {}
    for field in (scene.flow_net.electric_field, scene.flow_net.fluid_field):
        if field:
            out.update({name: (field, row) for name, row in display.rows_at(field, clock.frame(scene)).items()})
    return out


def _tone(obj, tones):
    if obj.flow_part.role == 'PIPE':
        return WATER
    return signals.tone(tones[obj.name][0]) if obj.name in tones else WIRE


def _ride(tubes, rows, eye):
    """Move the dots in the wires on while the animation plays."""
    at = time.perf_counter()
    gone, _rode[0] = min(at - _rode[0], 0.1), at
    if not desk.playing():
        return
    for obj in tubes:
        if obj.name in rows:
            row = rows[obj.name][1]
            flow = row['flow'] * (1 if obj.flow_part.role == 'CABLE' else 1 / (20 * model.GPM))
            _rides[obj.name] = _rides.get(obj.name, 0.0) + pace_of(flow * row['state']) * gone * 9 * eye.ui


def _wire(eye, pen, obj, points, wide, tone, lit, chosen):
    line = eye.line(points)
    size = max(2 * wide * eye.z, 3.2 * eye.ui)
    if chosen or lit > 0.02:
        _ribbon(pen, line, size + (9 if chosen else 8 * lit) * eye.ui, (*(WARM if chosen else CYAN), 0.4 if chosen else 0.35 * lit))
    _ribbon(pen, line, size + 1.6 * eye.ui, (*_mix(tone, INK, 0.5), 0.95))
    _ribbon(pen, line, size, (*tone, 1))
    if obj.flow_part.role == 'PIPE' and size > 5 * eye.ui:
        _ribbon(pen, line, size * 0.45, (*_mix(tone, WHITE, 0.55), 0.9))
    return line, size


def _dots(eye, pen, name, line, tone):
    far = np.concatenate(([0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))))
    step = 26 * eye.ui
    if far[-1] < step * 0.5 or far[-1] > 400 * step:
        return
    along = np.arange(_rides.get(name, 0.0) % step, far[-1], step)
    for x, y in zip(np.interp(along, far, line[:, 0]).tolist(), np.interp(along, far, line[:, 1]).tolist()):
        pen.circle(x, y, 3.4 * eye.ui, (1, 1, 1, 0.95), 10)
        pen.circle(x, y, 2.1 * eye.ui, (*tone, 1), 8)


def _symbol(pen, key, cx, cy, size, angle, color, leads):
    """A standard symbol, turned around the middle between its leads. Returns where its leads are on the screen."""
    middle = ((leads[0][0] + leads[1][0]) / 2, (leads[0][1] + leads[1][1]) / 2) if leads else (0.5, 0.5)
    c, s = math.cos(angle) * size, math.sin(angle) * size

    def put(p):
        a, b = p[0] - middle[0], p[1] - middle[1]
        return cx + a * c - b * s, cy + a * s + b * c
    for kind, points in guide_text.SYMBOLS.get(key, guide_text.SYMBOLS['LOAD']):
        spots = [put(p) for p in points]
        if kind == 'FILL':
            pen.fan(spots, color)
        else:
            pen.line(spots, color, kind == 'LOOP')
    return [put(p) for p in leads]


def _under(eye, solids):
    """Names of the parts that lie under or in a larger one from here, so their labels would lie on each other."""
    boxes, out = [(_spread(eye, o), o.name) for o in solids], set()
    boxes.sort(key=lambda b: -(b[0][2] - b[0][0]) * (b[0][3] - b[0][1]))
    for k, ((x0, y0, x1, y1), name) in enumerate(boxes):
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        if any(b[0] < x < b[2] and b[1] < y < b[3] for b, _name in boxes[:k]):
            out.add(name)
    return out


def _part(eye, back, pen, obj, rows, wired, lit, chosen, scene, tell, names):
    """The true outline of a part with its symbol, its terminals and its values."""
    ui, plane, role = eye.ui, now['plane'], obj.flow_part.role
    if not flat():
        s, home = sheet.shape(obj, plane), sheet.flat(obj.matrix_world.translation, plane)
        ring = [eye.to(home[0] + a, home[1] + b) for a, b in s.outline]
    else:
        ring = ()
    x0, y0, x1, y1 = _spread(eye, obj)
    tone = next((row[3] for row in guide_text.CHAPTERS if role in row[4]), CYAN)
    edge = WARM if chosen else tone
    if chosen or lit > 0.02:
        for k in range(3):
            off = (2 + 3 * k) * ui
            back.box(x0 - off, y0 - off, x1 + off, y1 + off, (*(WARM if chosen else CYAN), (0.16 if chosen else 0.14 * lit) / (k + 1) + 0.03), 8 * ui)
    if len(ring) > 2:
        back.fan(ring, (*WHITE, 0.94), low=(*_mix(ICE, tone, 0.2), 0.94))
        back.line(ring, (*_mix(edge, INK, 0.12), 0.95), True)
    ends = geo().terminals(obj, plane)
    key, size = symbol_of(obj), min(max(min(x1 - x0, y1 - y0) * 0.72, 20 * ui), 74 * ui)
    port = ((x0 + x1) / 2, (y0 + y1) / 2) if flat() else eye.to(home[0] + s.port[sheet.PLANES[plane][0]], home[1] + s.port[sheet.PLANES[plane][1]])
    if not (x0 <= port[0] <= x1 and y0 <= port[1] <= y1):
        port = (x0 + x1) / 2, (y0 + y1) / 2
    ink, spots = (*_mix(INK, tone, 0.12), 1), [eye.to(*sheet.flat(p, plane)) for _side, p, _w in ends]
    if flat():
        _hung(back, pen, eye, obj, ink, tone, wired)
    elif role in model.TWO_SIDED and len(ends) > 1:
        a, b = spots[0], spots[1]
        far = math.hypot(b[0] - a[0], b[1] - a[1])
        level = far > 6 * ui
        if key in UPRIGHT or not level:
            _symbol(pen, key, *port, size, 0.0, ink, ())
            if level:
                for p in spots[:2]:
                    k = min(size * 0.4 / max(math.hypot(p[0] - port[0], p[1] - port[1]), 1e-6), 1)
                    pen.line([p, (port[0] + (p[0] - port[0]) * k, port[1] + (p[1] - port[1]) * k)], ink)
        else:
            leads = LEADS.get(key, ((0, 0.5), (1, 0.5)))
            own = math.atan2(leads[1][1] - leads[0][1], leads[1][0] - leads[0][0])
            middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            at = _symbol(pen, key, *middle, size, math.atan2(b[1] - a[1], b[0] - a[0]) - own, ink, leads)
            for p, q in zip(spots, at):
                pen.line([p, q], ink)
    else:
        _symbol(pen, key, *port, size, 0.0, ink, ())
    ground = not flat() and role in model.ELECTRIC and scene.flow_net.show_ground and (
        role in nodes.SOURCES | {'BATTERY', 'LOAD', 'MOTOR', 'BUZZER'} or role in model.RETURNS and (obj.name, 'OUT') not in wired and (obj.name, 'IN') in wired)
    if ground and x1 - x0 > 30 * ui:
        pen.icon('GROUND', x1 - 14 * ui, y0 + 3 * ui, 10 * ui, (*_mix(SOFT, INK, 0.3), 0.9))
    many = role not in model.TWO_SIDED
    for (side, _spot, _way), p in zip(ends, spots):
        busy = (obj.name, side) in wired
        over = now['pick'] == ('TERMINAL', obj.name, spots.index(p))
        if many and not (lit > 0.3 or chosen or (now['drag'] or {}).get('kind') in {'NEW', 'END'} or now['tool'] == 'WIRE' or over) and max(x1 - x0, y1 - y0) < 400 * ui:
            pen.circle(*p, 1.8 * ui, (*_mix(tone, INK, 0.2), 0.8), 8)
            continue
        r = (5.4 if over else 4.0) * ui
        pen.circle(*p, r + 1.4 * ui, (*_mix(tone, INK, 0.4), 1), 14)
        pen.circle(*p, r, (*(tone if busy and not many else WHITE), 1), 14)
        if over:
            _halo(back, *p, 13 * ui, CYAN, 1.0)
    if side_names(role) and x1 - x0 > 60 * ui:
        for (side, _spot, _way), p in zip(ends, spots):
            word = {'IN': "In", 'OUT': "Out", 'COIL': "Gate" if key == 'MOSFET' else "Base" if key == 'TRANSISTOR' else "Coil", 'POWER': "Power"}.get(side, "")
            k = 0.2
            x, y = p[0] + (port[0] - p[0]) * k, p[1] + (port[1] - p[1]) * k
            pen.text(x - pen.wide(word, 8 * ui) / 2, y + 5 * ui, word, 8 * ui, (*SOFT, 0.95))
    if flat() and diagram.hangs(obj):       # beside it, because its ground is below
        return _beside(back, pen, eye, obj, rows, scene, names, chosen or lit > 0.3)
    if tell and max(x1 - x0, y1 - y0) > 22 * ui or chosen or lit > 0.3:
        text = pen.fit(obj.name, 10.5 * ui, max(x1 - x0 + 60 * ui, 90 * ui), 0, True)
        y, lines = y0 - 14 * ui, []
        above = flat() and (role in model.COILED or role in {'PUMP', 'TANK'}) and diagram.spot(obj)[2] % 4 != 2      # its lower side has a terminal
        if obj.name in rows:
            lines = [t for t in display.lines_for(rows[obj.name][0], obj.name, clock.frame(scene)) if len(t) < 26][:2]
        if above:
            y = y1 + (18 if lines else 5) * ui
        for lines in (lines, []) if lines else (lines,):        # without its values, or not at all, where another label is
            wide = max(pen.wide(text, 10.5 * ui, 0, True), pen.wide("  ".join(lines), 9.5 * ui)) + 12 * ui
            card = (x0 + x1 - wide) / 2, y - (17 if lines else 4) * ui, (x0 + x1 + wide) / 2, y + 11 * ui
            if not any(card[0] < b[2] and b[0] < card[2] and card[1] < b[3] and b[1] < card[3] for b in names):
                break
        else:
            if not chosen and lit <= 0.3:
                return
        names.append(card)
        back.box(*card, (*WHITE, 0.62), 6 * ui)
        pen.text((x0 + x1 - pen.wide(text, 10.5 * ui, 0, True)) / 2, y, text, 10.5 * ui, (*INK, 1), True)
        if lines:
            text = "  ".join(lines)
            pen.text((x0 + x1 - pen.wide(text, 9.5 * ui)) / 2, y - 12.5 * ui, text, 9.5 * ui, (*_mix(CYAN, INK, 0.55), 1))


def _beside(back, pen, eye, obj, rows, scene, names, always):
    """The name and values of a part at its right."""
    ui, (_x0, y0, x1, y1) = eye.ui, _spread(eye, obj)
    most = (diagram.ACROSS - 2 * diagram.HALF - 0.4) * eye.z
    if most < 34 * ui and not always:
        return
    most = max(most, 60 * ui)
    lines = [t for t in display.lines_for(rows[obj.name][0], obj.name, clock.frame(scene)) if len(t) < 26][:2] if obj.name in rows else []
    text, x, y = pen.fit(obj.name, 10.5 * ui, most, 0, True), x1 + 5 * ui, (y0 + y1) / 2 + 6 * ui
    for lines in ([pen.fit(t, 9.5 * ui, most) for t in lines], []):      # without its values, or not at all, where another label is
        wide = max([pen.wide(text, 10.5 * ui, 0, True)] + [pen.wide(t, 9.5 * ui) for t in lines])
        card = x - 4 * ui, y - (5 + 12.5 * len(lines)) * ui, x + wide + 5 * ui, y + 12 * ui
        if not any(card[0] < b[2] and b[0] < card[2] and card[1] < b[3] and b[1] < card[3] for b in names):
            break
    else:
        if not always:
            return
    names.append(card)
    back.box(*card, (*WHITE, 0.62), 6 * ui)
    pen.text(x, y, text, 10.5 * ui, (*INK, 1), True)
    for k, line in enumerate(lines):
        pen.text(x, y - 12.5 * (k + 1) * ui, line, 9.5 * ui, (*_mix(CYAN, INK, 0.55), 1))


def _hung(back, pen, eye, obj, ink, tone, wired):
    """The symbol of a part in the diagram, with its leads and its ground."""
    ui, role, key, z = eye.ui, obj.flow_part.role, symbol_of(obj), eye.z
    x, y, quarter = diagram.spot(obj)
    cx, cy = eye.to(x, y)
    ends = [eye.to(p[0], p[1]) for _side, p, _w in diagram.terminals(obj)]
    out = lambda k: eye.to(*(np.array((x, y)) + k * np.array(diagram._turned(0, -1, quarter))))
    if diagram.hangs(obj):
        low = out(diagram.REACH)
        if key in HUNG:
            leads = HUNG[key]
            own = math.atan2(leads[1][1] - leads[0][1], leads[1][0] - leads[0][0])
            at = _symbol(pen, key, cx, cy, 2.9 * z, (quarter - 1) * math.pi / 2 - own, ink, leads)
            pen.line([ends[0], at[0]], ink)
            pen.line([low, at[1]], ink)
        else:
            _symbol(pen, key, cx, cy, 2.7 * z, 0.0, ink, ())
            pen.line([ends[0], out(-1.15)], ink)
            pen.line([low, out(1.15)], ink)
        _ground(pen, low, quarter, z, ink)
    elif role in model.TWO_SIDED:
        if key in UPRIGHT:
            _symbol(pen, key, cx, cy, 2.9 * z, 0.0, ink, ())
            for p in ends[:2]:
                pen.line([p, (cx + (p[0] - cx) * 0.55, cy + (p[1] - cy) * 0.55)], ink)
        else:
            leads = LEADS.get(key, ((0, 0.5), (1, 0.5)))
            own = math.atan2(leads[1][1] - leads[0][1], leads[1][0] - leads[0][0])
            at = _symbol(pen, key, cx, cy, 2.9 * z, quarter * math.pi / 2 - own, ink, leads)
            for p, q in zip(ends, at):
                pen.line([p, q], ink)
        if role == 'PUMP':
            pen.line([ends[2], (cx + (ends[2][0] - cx) * 0.52, cy + (ends[2][1] - cy) * 0.52)], ink)
        if role in model.RETURNS and (obj.name, 'OUT') not in wired and (obj.name, 'IN') in wired:
            _ground(pen, ends[1], 0, z, ink)
    else:
        _symbol(pen, key, cx, cy, 3.0 * z, 0.0, ink, ())
        for p in ends:
            if any(math.hypot(p[0] - q[0], p[1] - q[1]) < 0.3 * z for q in _touched(eye)):
                pen.line([p, (cx + (p[0] - cx) * 0.55, cy + (p[1] - cy) * 0.55)], ink)


def _touched(eye):
    """The places where a wire of the diagram ends."""
    lines = list(diagram._now['ways'].values()) + [line for _n, line in diagram._now['stubs']]
    return [eye.to(line[k][0], line[k][1]) for line in lines for k in (0, -1)]


def _ground(pen, p, quarter, z, ink):
    """Three bars that get shorter: the way back to the source."""
    dx, dy = diagram._turned(0, -1, quarter)
    for k, half in ((0.4, 0.75), (0.68, 0.48), (0.96, 0.2)):
        x, y = p[0] + k * z * dx, p[1] + k * z * dy
        pen.line([(x - dy * half * z, y + dx * half * z), (x + dy * half * z, y - dx * half * z)], ink)
    pen.line([p, (p[0] + 0.4 * z * dx, p[1] + 0.4 * z * dy)], ink)


def side_names(role):
    return role in model.COILED | model.LINKED | {'SENSOR', 'DIODE', 'LED', 'PUMP'}


@timed("Schematic")
@views.here
def draw():
    context = bpy.context
    if context.space_data.tree_type != EDITOR or added.cover(EDITOR):
        return
    scene, region, ui = context.scene, context.region, context.preferences.system.ui_scale
    room = margins(context)
    if flat():
        if scene.flow_net.tree is None and not bpy.app.timers.is_registered(_begin_tree):      # who is connected is kept there
            bpy.app.timers.register(_begin_tree)
        diagram.refresh(scene)
    if not now['zoom']:
        fit(region, room, scene, ui)
    eye, found, grid = Eye(region, ui), sheet.parts(scene), 1.0 if flat() else scene.flow_net.sheet_grid
    left = room[0] + _covered(room, ui)
    scenery.draw(region, eye.to(0, 0), grid * eye.z, ui, (left, room[2]))
    low, wires, mid, top, over = (Canvas(ui) for _ in range(5))
    tubes, solids = [o for o in found if sheet.is_tube(o)], [o for o in found if not sheet.is_tube(o)]
    rows, wired = _rows(scene), sheet.joined(scene) | {end for a, i, b, j in diagram.pairs(scene) for end in ((a, i), (b, j))}
    _ride(tubes, rows, eye)
    for name, kind, (x0, y0, x1, y1) in bench_boxes(scene):
        a, b = eye.to(x0, y0), eye.to(x1, y1)
        low.box(*a, *b, (*WHITE, 0.35), 4 * ui, (*_mix(SOFT, WHITE, 0.3), 0.6))
        if kind in {'BOARD', 'CONTROLLER'} and b[0] - a[0] > 60 * ui:
            low.text(a[0] + 7 * ui, b[1] - 15 * ui, low.fit(name, 9.5 * ui, b[0] - a[0] - 14 * ui), 9.5 * ui, (*SOFT, 1))
    field, picked = scene.flow_net.electric_field, now['pick'][1] if now['pick'] and now['pick'][0] in SEEN else None
    tones = signals.of_field(field) if field else {}
    held = now['drag'] or {}
    for obj in sorted(tubes, key=lambda o: (o.select_get(), o.name == picked)):
        points, line, wide = geo().route(obj)
        lit, tone = max(hover.lit(obj.name), 0.8 * (obj.name == picked)), _tone(obj, tones)
        line, size = _wire(eye, wires, obj, line, wide, tone, lit, obj.select_get())
        if obj.name in rows and rows[obj.name][1]['flow'] * abs(rows[obj.name][1]['state']) > (1e-5 if obj.flow_part.role == 'CABLE' else 1e-9):
            _dots(eye, wires, obj.name, line, tone)
        if obj.select_get() or obj.name == picked and now['tool'] == 'SELECT':
            bends = eye.line(points)
            for k, p in enumerate(bends[1:-1], 1):
                on = now['pick'] == ('POINT', obj.name, k)
                wires.circle(*p, (6.4 if on else 4.6) * ui, (*(CYAN if on else _mix(tone, INK, 0.5)), 1), 14)
                wires.circle(*p, (4.4 if on else 3.2) * ui, (*WHITE, 1), 12)
        for k, host in enumerate(sheet.hosts(obj)):
            p = line[-k]
            if obj.select_get():
                top.circle(*p, 6 * ui, (*WARM, 1), 14)
                top.circle(*p, 3.6 * ui, (*WHITE, 1), 12)
            elif host is None:       # a loose end
                wires.circle(*p, 5.4 * ui, (*RED, 0.9), 14)
                wires.circle(*p, 3.4 * ui, (*WHITE, 1), 12)
            elif host is not None and sheet.is_tube(host) and not flat():      # a dot says that they are joined, as in every schematic
                wires.circle(*p, max(size * 0.75, 4 * ui), (*_mix(tone, INK, 0.5), 1), 14)
    for name, line in diagram._now['stubs'] if flat() else ():     # parts that touch without a wire
        obj = scene.objects.get(name)
        if obj:
            _wire(eye, wires, obj, line, 0.07, _tone(obj, tones), 0.0, False)
    for x, y in diagram._now['dots'] if flat() else ():
        wires.circle(*eye.to(x, y), max(0.2 * eye.z, 3.4 * ui), (*_mix(WIRE, INK, 0.7), 1), 14)
    low.draw(1.0)
    wires.draw(1.2)
    back, covered = Canvas(ui), _under(eye, solids)
    names = []
    for obj in sorted(solids, key=lambda o: -(2 * o.select_get() + (o.name == picked))):
        lit = max(hover.lit(obj.name), 0.8 * (obj.name == picked))
        _part(eye, back, mid, obj, rows, wired, lit, obj.select_get(), scene, obj.name not in covered, names)
    back.draw(1.4)
    mid.draw(1.6)
    findings = check.rows(scene.flow_net)
    for obj in solids:
        level = check.level(findings, obj.name)
        if level:
            _x0, _y0, x1, y1 = _spread(eye, obj)
            tone = (0.9, 0.12, 0.1) if level == 2 else (1.0, 0.72, 0.08)
            _halo(top, x1, y1, 15 * ui, tone, 1.0)
            top.circle(x1, y1, 7.5 * ui, (*tone, 1), 8 if level == 2 else 18)
            top.text(x1 - 1.8 * ui, y1 - 4.2 * ui, "!", 11 * ui, (*(WHITE if level == 2 else INK), 1), True)
    _ghosts(eye, top, scene)
    top.draw(1.5)
    menu = _palette(over, room, ui) if _covered(room, ui) else None
    inner = left, room[1], room[2], room[3]
    _tools(over, inner, ui, scene, menu is not None)
    if not found and not now['part'] and not held:
        _welcome(over, inner, ui)
    card = 0.0 if held or not found else _info(over, scene, inner, ui, findings)
    _status(over, scene, eye, inner, ui, bool(found), card)
    over.draw(1.3)
    if menu:
        menu[0].draw(1.3, clip=menu[1])
        over.spots += menu[0].spots
    if now['menu']:
        if now['menu']['region'] == region.as_pointer():
            pen = now['menu']['pen'] = Canvas(ui)
            schematic_keys.draw(pen, room, ui, now['menu'])
            pen.draw(1.3)
    elif now['mouse'] and now['region'] == region.as_pointer() and not held:
        tip = Canvas(ui)
        _tip(tip, scene, rows, inner, ui)
        tip.draw(1.3)
    _canvas[region.as_pointer()] = over


def _begin_tree():
    nodes.ensure(bpy.context.scene)
    now.all(zoom=0.0)
    redraw()


SEEN = {'PART', 'WIRE', 'POINT', 'END', 'TERMINAL', 'CHOOSE'}


def _ghosts(eye, pen, scene):
    """What is being placed or drawn right now, with its size in the units of the scene."""
    ui, drag, spot = eye.ui, now['drag'], now['mouse']
    if drag and drag['kind'] in {'NEW', 'END'} and drag.get('points') is not None:
        tone = WATER if drag['tube'] == 'PIPE' else CYAN
        line = eye.line(drag['points'])
        _ribbon(pen, line, max(2 * drag['wide'] * eye.z, 4 * ui), (*tone, 0.75))
        x, y = line[-1]
        on = drag['to'][0] is not None
        _halo(pen, x, y, 15 * ui, CYAN if on else SOFT, 1.0 if on else 0.5)
        pen.circle(x, y, 4.5 * ui, (*(CYAN if on else WHITE), 1), 14)
        if not flat():
            _bubble(pen, x + 14 * ui, y + 12 * ui, say(scene, float(routes.lengths(drag['points'])[-1])), ui)
    elif drag and drag['kind'] == 'MOVE' and drag.get('step') is not None and spot and not flat():
        dx, dy = drag['step']
        word = f"{say(scene, abs(dx))} across" * bool(abs(dx) > 1e-9) + ", " * bool(abs(dx) > 1e-9 and abs(dy) > 1e-9) + f"{say(scene, abs(dy))} {'up' if dy > 0 else 'down'}" * bool(abs(dy) > 1e-9)
        if drag.get('on') is not None:
            px, py = eye.to(*drag['on'])
            _halo(pen, px, py, 13 * ui, CYAN, 1.0)
            for dx, dy in ((1, 0), (0, 1)):
                pen.line([(px - 9 * ui * dx, py - 9 * ui * dy), (px + 9 * ui * dx, py + 9 * ui * dy)], (*WARM, 1))
        if word:
            _bubble(pen, spot[0] + 16 * ui, spot[1] + 16 * ui, word, ui)
    elif drag and drag['kind'] in {'BEND', 'BRUSH', 'POINT'} and drag.get('long') and spot:
        _bubble(pen, spot[0] + 16 * ui, spot[1] + 16 * ui, say(scene, drag['long']), ui)
    if now['tool'] == 'SHAPE' and spot and not (now['pick'] and now['pick'][0] in PANEL):
        r = now['brush'] * ui
        ring = [(spot[0] + r * math.cos(k * math.pi / 24), spot[1] + r * math.sin(k * math.pi / 24)) for k in range(48)]
        pen.line(ring, (*CYAN, 0.95), True)
        pen.line([(spot[0] + (a - spot[0]) * 0.5, spot[1] + (b - spot[1]) * 0.5) for a, b in ring], (*CYAN, 0.35), True)
    if now['part'] and spot and not (now['pick'] and now['pick'][0] in PANEL):
        w, h = (diagram.HALF, diagram.HALF) if flat() else sheet.footprint(scene, now['part'], now['plane'])
        if now['turn'] % 2:
            w, h = h, w
        x, y = _set_down(scene, eye.back(*spot), w, h)
        a, b = eye.to(x - w, y - h), eye.to(x + w, y + h)
        pen.box(*a, *b, (*CYAN, 0.2), 4 * ui, (*CYAN, 0.95))
        size = min(max(min(b[0] - a[0], b[1] - a[1]) * 0.72, 20 * ui), 74 * ui)
        _symbol(pen, now['part'], (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, size, now['turn'] * math.pi / 2, (*INK, 0.9), ())
        if not flat():
            _bubble(pen, b[0] + 8 * ui, b[1], f"{say(scene, 2 * w)} x {say(scene, 2 * h)}", ui)


def _set_down(scene, spot, w, h):
    """Where the middle of a new part goes, so that what should snap lies on the grid. w, h: half of its size"""
    if flat():
        return routes.snap(spot, 1.0)
    rows = {'CENTER': [(0, 0)], 'TERMINALS': [(-w, 0), (w, 0), (0, -h), (0, h)], 'CORNERS': [(-w, -h), (w, -h), (w, h), (-w, h)]}
    places = [np.array(p, float) for p in rows.get(scene.flow_net.sheet_snap) or sum(rows.values(), [])]
    return sheet.onto(places, np.array(spot, float), grid_of(scene))[0]


def _bubble(pen, x, y, text, ui):
    wide = pen.wide(text, 10.5 * ui, 0, True) + 16 * ui
    pen.box(x, y, x + wide, y + 20 * ui, (*WHITE, 0.95), 10 * ui, (*CYAN, 0.8), (*ICE, 0.95))
    pen.text(x + 8 * ui, y + 6.4 * ui, text, 10.5 * ui, (*INK, 1), True)


def _palette(pen, room, ui):
    """The parts at the left: groups that open, each part with its symbol. Returns (the list, the box that it stays in)."""
    x0, y0, y1 = room[0], room[1], room[3]
    x1 = x0 + RAIL * ui
    pen.fan([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (1, 1, 1, 0.95), low=(*ICE, 0.95))
    pen.line([(x1, y0), (x1, y1)], (*CYAN, 0.35))
    top = guide.heading(pen, x0 + 22 * ui, x1 - 22 * ui, y0, y1, "SCHEMATIC", "回路図", ui)
    pen.spot(x0, y0, x1, y1, 'NOTHING')
    menu, clip, a, c = Canvas(ui), (x0, y0, x1, top + 2 * ui), x0 + 14 * ui, x1 - 14 * ui
    flat = y1 - y0 < 300 * ui
    head, row = (26 if flat else 34) * ui, (26 if flat else 30) * ui
    whole = sum(head + (row * len(g[4]) + 6 * ui if now['open'] == g[0] else 0) for g in GROUPS)
    room_high = top - y0 - 12 * ui
    now['most'] = max(whole - room_high, 0.0)
    now['scroll'] = min(max(now['scroll'], 0.0), now['most'])
    now['side'] = x1
    y = top + now['scroll']
    for key, title, _small, tone, roles in GROUPS:
        low, open_, lit = y - head + 5 * ui, now['open'] == key, now['pick'] == ('GROUP', key, None)
        if open_ or lit:
            menu.fan([(a, low), (c - 8 * ui, low), (c, (low + y) / 2), (c - 8 * ui, y), (a, y)], (*CYAN, 0.3 if open_ else 0.16), low=(*CYAN, 0.08))
        menu.box(a, low, a + (4 if open_ else 3) * ui, y, (*tone, 1 if open_ else 0.6))
        menu.icon(SIGNS[key], a + 11 * ui, (low + y) / 2 - 6 * ui, 13 * ui, (*_mix(tone, INK, 0.45), 1))
        menu.text(a + 31 * ui, (low + y) / 2 - 4 * ui, menu.fit(title, 11 * ui, c - a - 50 * ui, 0, open_), 11 * ui, (*INK, 1), open_)
        menu.icon('DOWN' if open_ else 'NEXT', c - 18 * ui, (low + y) / 2 - 4 * ui, 8 * ui, (*CYAN, 1 if open_ else 0.6))
        menu.spot(a, low, c, y, 'GROUP', key)
        y -= head
        if not open_:
            continue
        for role in roles:
            low, on, lit = y - row + 3 * ui, now['part'] == role, now['pick'] == ('KIND', role, None)
            if on or lit:
                menu.box(a + 10 * ui, low, c, y, (*_mix(WHITE, WARM if on else CYAN, 0.3), 1), 6 * ui, (*(WARM if on else CYAN), 0.8))
            menu.shape(guide_text.SYMBOLS[role], a + 18 * ui, (low + y) / 2 - 9 * ui, 18 * ui, (*_mix(INK, tone, 0.35), 1))
            menu.text(a + 45 * ui, (low + y) / 2 - 4 * ui, menu.fit(guide.names.get(role, role.title()), 10.5 * ui, c - a - 52 * ui), 10.5 * ui, (*INK, 1))
            menu.spot(a + 10 * ui, low, c, y, 'KIND', role)
            y -= row
        y -= 6 * ui
    menu.cut(clip)
    if now['most'] > 1:
        size = room_high * room_high / whole
        at = top - (room_high - size) * now['scroll'] / now['most']
        pen.box(x1 - 7 * ui, at - size, x1 - 4 * ui, at, (*CYAN, 0.6), 1.5 * ui)
    return menu, clip


def _tools(pen, room, ui, scene, listed):
    """The strip at the top: what the mouse does, the grid, and which side it is seen from."""
    x, y, net = room[0] + 14 * ui, room[3] - 34 * ui, scene.flow_net
    wide = room[2] - room[0]
    words = wide > 760 * ui
    grid = net.sheet_lock
    wiring = flat()
    rows = [('PARTS', "Parts", 'PLUS', listed, "Show or hide the list of parts"),
            (('MODE', 'LAYOUT'), "Layout", None, not wiring, "To scale. What you move here moves in 3D"),
            (('MODE', 'DIAGRAM'), "Diagram", None, wiring, "The same circuit, spaced for reading. The parts in 3D stay where they are"), None]
    rows += [(('TOOL', key), text, icon, now['tool'] == key, about) for key, text, icon, about in TOOLS if key != 'SHAPE' or not wiring]
    if wiring:
        rows += [None, ('ARRANGE', "Arrange", 'TUNE', False, "Put everything in order again")]
    else:
        rows += [None]
    rows += [] if wiring else [('LOCK', f"Grid {say(scene, net.sheet_grid)}" if grid else "Free", 'TABLE' if grid else 'RIPPLE', grid,
              "Wires lie on the lines of a grid. Click to shape them freely" if grid else "Wires go where you push them. Click to lock them to the grid")]
    if grid and not wiring:
        kind = net.bl_rna.properties['sheet_snap'].enum_items[net.sheet_snap]
        rows += [('SNAP', f"Snap {kind.name}", 'TARGET', False, f"{kind.description}. Click for the next. The key works while you move a part too")]
    rows += [] if wiring else [('SET', "" if not words else "Size", 'TUNE', False, "Grid size, and the units of the scene"), None]
    rows += [(('PLANE', key), key.title(), None, now['plane'] == key, about) for key, about in
             (('TOP', "From above"), ('FRONT', "From the front, for what stands upright"), ('SIDE', "From the right"))] if wide > 430 * ui and not wiring else []
    rows += [None, ('KEYS', "Keys", 'TABLE', False, "All keys of this page, and how to change them")]
    _abouts.clear()
    for one in rows:
        if one is None:
            pen.line([(x + 2 * ui, y + 4 * ui), (x + 2 * ui, y + 20 * ui)], (*CYAN, 0.5))
            x += 10 * ui
            continue
        what, text, icon, on, about = one
        text = text if words or icon is None else ""
        action, more = what if isinstance(what, tuple) else (what, None)
        lit = now['pick'] == (action, more, None)
        size = (pen.wide(text, 10.5 * ui, 0, on) if text else 0) + (20 if icon else 0) * ui + (16 if text else 10) * ui
        if x + size > room[2] - 8 * ui:
            break
        tone = WARM if on and action == 'TOOL' else CYAN
        pen.box(x, y, x + size, y + 24 * ui, (*_mix(WHITE, tone, 0.5 if on else 0.3 if lit else 0.05), 0.96), 12 * ui, (*tone, 0.95 if on or lit else 0.6), (*_mix(ICE, tone, 0.55 if on else 0.3 if lit else 0.05), 0.96))
        at = x + 9 * ui
        if icon:
            pen.icon(icon, at, y + 6 * ui, 12 * ui, (*_mix(INK, tone, 0.2), 1))
            at += 18 * ui
        if text:
            pen.text(at, y + 8 * ui, text, 10.5 * ui, (*INK, 1), on)
        pen.spot(x, y, x + size, y + 24 * ui, action, more)
        _abouts[action, more] = about
        x += size + 6 * ui


_abouts = {}


def _status(pen, scene, eye, room, ui, some, card):
    """The scale at the bottom left, with what the mouse can do here."""
    x, y = room[0] + 18 * ui, room[1] + 16 * ui
    if flat():
        return _hint(pen, scene, x - 8 * ui, y, room, ui, some, card)
    base = _nice(scene, 90 * ui / eye.z)
    long = base * eye.z
    pen.box(x - 8 * ui, y - 7 * ui, x + long + 12 * ui, y + 19 * ui, (*WHITE, 0.85), 8 * ui)
    pen.line([(x, y + 5 * ui), (x, y), (x + long, y), (x + long, y + 5 * ui)], (*INK, 0.9))
    text = say(scene, base)
    pen.text(x + (long - pen.wide(text, 9.5 * ui)) / 2, y + 5 * ui, text, 9.5 * ui, (*INK, 1))
    _hint(pen, scene, x + long + 24 * ui, y, room, ui, some, card)


def _hint(pen, scene, x, y, room, ui, some, card):
    """What the mouse can do here."""
    what, text = now['pick'][0] if now['pick'] else None, now['note']
    if not text:
        lock = scene.flow_net.sheet_lock
        text = "Click where it goes. R turns it, Esc puts it away, Shift keeps it for more" if now['part'] else \
            {'SHAPE': "Push wires with the brush, Shift smooths them, [ and ] change its size", 'WIRE': "Drag from one terminal to another. An end can also join a wire"}.get(now['tool']) or \
            {'PART': "Drag to move it in the diagram, R turns, X deletes, right click opens the Parts Guide", 'TERMINAL': "Drag to another terminal for a wire",
             'WIRE': "Wires find their own way here. Click to select, X deletes", 'END': "Drag this end to another terminal or wire"}.get(what if flat() else None) or \
            {'PART': "Drag to move, R turns, X deletes, right click opens the Parts Guide", 'TERMINAL': "Drag to another terminal for a wire",
             'WIRE': "Drag to move this stretch along the grid. Ctrl + click adds a point" if lock else "Drag to push the wire. Ctrl + click adds a point",
             'POINT': "Drag to move this point. Ctrl + click takes it away", 'END': "Drag this end to another terminal or wire"}.get(what) or \
            ("Scroll to zoom, middle mouse to move the view, Home shows all" if some else "")
    space = room[2] - x - 18 * ui - card
    if text and space > 90 * ui:
        text = pen.fit(text, 10.5 * ui, space - 24 * ui)
        size = pen.wide(text, 10.5 * ui) + 24 * ui
        pen.box(x, y - 7 * ui, x + size, y + 17 * ui, (*WHITE, 0.92), 12 * ui, (*(WARM if now['note'] else CYAN), 0.7), (*ICE, 0.92))
        pen.text(x + 12 * ui, y + 1 * ui, text, 10.5 * ui, (*INK, 1))


def _nice(scene, most):
    """The longest round length in the units of the scene that is at most so long."""
    units = scene.unit_settings
    scale = units.scale_length or 1.0
    steps = [f * 0.3048 for f in (1 / 96, 1 / 48, 1 / 24, 1 / 12, 0.25, 0.5, 1, 2, 5, 10, 20, 50, 100, 500, 5280)] if units.system == 'IMPERIAL' else \
        [m * 10 ** e for e in range(-4, 5) for m in (1, 2, 5)]
    fits = [s / scale for s in steps if s / scale <= most]
    return fits[-1] if fits else steps[0] / scale


def _info(pen, scene, room, ui, findings):
    """The card of the selected part or wire: values, sizes, and what can be done with it. Returns how much room it takes at the bottom."""
    obj = bpy.context.view_layer.objects.active
    if obj is None or not obj.select_get() or obj.type != 'MESH' or obj.flow_part.role == 'NONE' or obj.flow_bench.kind or room[2] - room[0] < 380 * ui:
        return 0.0
    from . import readout
    size, pad, edge = 11 * ui, 16 * ui, 16 * ui
    wide, tube = min(280 * ui, room[2] - room[0] - 2 * edge), sheet.is_tube(obj)
    if tube:
        first = [f"{say(scene, sheet.length(obj))} long, {say(scene, 2 * sheet.route(obj)[2])} thick"]
        names = [h.name if h else "loose" for h in sheet.hosts(obj)]
        first.append(f"{names[0]} to {names[1]}")
    else:
        dims = sheet.shape(obj, 'TOP' if flat() else now['plane']).size
        first = [" x ".join(say(scene, float(d)) for d in dims)]
    lines = [(t, SOFT) for t in first] + [(t, INK) for t in readout(bpy.context, obj)[:4]]
    rows = [r for r in findings if r[1] == obj.name][:2]
    blocks = [(serious, text, pen.wrap(text, size * 0.95, wide - 2 * pad - 18 * ui), fix.offers(obj.name, text)[0][:2]) for serious, _name, text in rows]
    buttons = [] if tube and flat() else [("Smooth", 'SMOOTH'), ("Straighten", 'STRAIGHT'), ("To Grid", 'SQUARE')] if tube else [("Turn", 'TURN'), ("Settings", 'SETTINGS'), ("Guide", 'READ')]
    if tube:
        buttons += [("Settings", 'SETTINGS'), ("Guide", 'READ')]
    buttons.append(("Delete", 'DELETE'))
    if room[2] - room[0] < 760 * ui or room[3] - room[1] < 250 * ui:        # only a strip where there is little room
        space, gap = room[2] - room[0] - 160 * ui, 6 * ui
        broad = min(76 * ui, (space - 16 * ui) / len(buttons) - gap)
        title = min(pen.wide(obj.name, size, 0, True) + 14 * ui, space - len(buttons) * (broad + gap) - 16 * ui)
        title = title if title > 50 * ui else 0
        wide = title + len(buttons) * (broad + gap) + 16 * ui
        x1, low = room[2] - 14 * ui, room[1] + 7 * ui
        x = x1 - wide
        pen.box(x, low, x1, low + 34 * ui, (*WHITE, 0.95), 10 * ui, (*CYAN, 0.85), (*ICE, 0.95))
        pen.spot(x, low, x1, low + 34 * ui, 'NOTHING')
        if title:
            pen.text(x + 12 * ui, low + 13 * ui, pen.fit(obj.name, size, title - 8 * ui, 0, True), size, (*INK, 1), True)
        for k, (text, action) in enumerate(buttons):
            _button(pen, x + 10 * ui + title + k * (broad + gap), low + 6 * ui, broad, text, action, obj.name, ui)
        return wide + 10 * ui
    each = 3
    deep = math.ceil(len(buttons) / each)
    most = room[3] - room[1] - 2 * edge - 40 * ui
    tall = lambda: 46 * ui + len(lines) * size * 1.5 + sum(8 * ui + len(b[2]) * size * 1.4 + len(b[3]) * 28 * ui for b in blocks) + deep * 28 * ui + 10 * ui
    while tall() > most and (blocks or lines):
        (blocks or lines).pop()
    x1, x0, low = room[2] - edge, room[2] - edge - wide, room[1] + edge
    y = low + tall()
    holo.panel(pen, x0, low, x1, y, CYAN, ui)
    pen.spot(x0, low, x1, y, 'NOTHING')
    y -= 25 * ui
    pen.text(x0 + pad, y, pen.fit(obj.name, 13 * ui, wide - 2 * pad, 0, True), 13 * ui, (*INK, 1), True)
    pen.line([(x0 + pad, y - 8 * ui), (x1 - pad, y - 8 * ui)], (*CYAN, 0.5))
    y -= 11 * ui
    for text, tone in lines:
        y -= size * 1.5
        pen.text(x0 + pad, y, pen.fit(text, size, wide - 2 * pad), size, (*tone, 1))
    for serious, text, words, good in blocks:
        y -= 8 * ui
        pen.icon('WARNING', x0 + pad, y - size * 1.4, size * 1.2, (*(RED if serious else (0.95, 0.62, 0.05)), 1))
        for line in words:
            y -= size * 1.4
            pen.text(x0 + pad + 18 * ui, y, line, size * 0.95, (*INK, 1))
        for k, idea in enumerate(good):
            y -= 28 * ui
            _button(pen, x0 + pad, y, wide - 2 * pad, idea.label, 'FIX', (obj.name, text, k), ui, WARM)
    broad = (wide - 2 * pad - 7 * ui * (each - 1)) / each
    for k, (text, action) in enumerate(buttons):
        _button(pen, x0 + pad + k % each * (broad + 7 * ui), low + 12 * ui + (deep - 1 - k // each) * 28 * ui, broad, text, action, obj.name, ui)
    return wide + edge


def _button(pen, x, y, wide, text, action, what, ui, color=CYAN, tall=22):
    lit = now['pick'] == (action, what, None)
    pen.box(x, y, x + wide, y + tall * ui, (*_mix(WHITE, color, 0.55 if lit else 0.12), 1), tall / 2 * ui, (*color, 0.95), (*_mix(ICE, color, 0.6 if lit else 0.2), 1))
    size = (10.5 if tall < 30 else 12) * ui
    text = pen.fit(text, size, wide - 12 * ui, 0, True)
    pen.text(x + (wide - pen.wide(text, size, 0, True)) / 2, y + tall / 2 * ui - size * 0.38, text, size, (*INK, 1), True)
    pen.spot(x, y, x + wide, y + tall * ui, action, what)


def _welcome(pen, room, ui):
    """What an empty page offers."""
    wide, tall = min(room[2] - room[0] - 40 * ui, 560 * ui), min(room[3] - room[1] - 90 * ui, 190 * ui)
    if wide < 200 * ui or tall < 70 * ui:
        return
    cx, cy = (room[0] + room[2]) / 2, (room[1] + room[3]) / 2
    x0, y1 = cx - wide / 2, cy + tall / 2
    holo.panel(pen, x0, y1 - tall, x0 + wide, y1, CYAN, ui, fill=0.05)
    y = y1 - min(tall * 0.24, 42 * ui)
    for text, size, tone in (("Draw a circuit" if flat() else "Draw a circuit to scale", 19, INK), ("Pick a part at the left and click where it goes, then drag from terminal to terminal.", 11.5, SOFT),
                             ("Every part and wire is built in 3D too." if flat() else "Everything you draw is built in 3D at the same size.", 11.5, SOFT)):
        text = pen.fit(text, size * ui, wide - 44 * ui, 0, size > 15)
        pen.text(cx - pen.wide(text, size * ui, 0, size > 15) / 2, y, text, size * ui, (*tone, 1), size > 15)
        y -= (24 if size > 15 else 18) * ui
    if tall > 130 * ui:
        each = min((wide - 60 * ui) / 2, 190 * ui)
        _button(pen, cx - each - 7 * ui, y1 - tall + 24 * ui, each, "Electric Example", 'EXAMPLE', 'ELECTRICITY', ui, WARM, 32)
        _button(pen, cx + 7 * ui, y1 - tall + 24 * ui, each, "Water Example", 'EXAMPLE', 'WATER', ui, CYAN, 32)


BUTTONS = {'TURN': "Turn it by a quarter", 'SETTINGS': "Its settings", 'READ': "Read about it in the Parts Guide", 'DELETE': "Delete it, here and in 3D",
           'SMOOTH': "Make the wire a smooth curve", 'STRAIGHT': "Make the wire a straight line", 'SQUARE': "Lay the wire onto the lines of the grid"}


def _tip(pen, scene, rows, room, ui):
    from .bench_view import _tip as tip
    if not now['pick']:
        return
    kind, name, more = now['pick']
    if (kind, name) in _abouts:
        key = schematic_keys.words('MODE' if kind == 'MODE' else 'DROP' if name == 'SELECT' else name if kind in {'TOOL', 'PLANE'} else kind)
        return tip(pen, *now['mouse'], [_abouts[kind, name], key and f"Key: {key}"], room, ui)
    if kind in BUTTONS:
        key = schematic_keys.words(kind)
        return tip(pen, *now['mouse'], [BUTTONS[kind], key and f"Key: {key}"], room, ui)
    if kind == 'KIND':
        return tip(pen, *now['mouse'], [guide.names.get(name, name), guide_text.PAGES[name][0], "Click, then click where it goes. Right click to read about it"], room, ui)
    obj = scene.objects.get(name) if isinstance(name, str) and kind in SEEN else None
    if obj is None:
        return None
    lines = display.lines_for(rows[name][0], name, clock.frame(scene))[:3] if name in rows else []
    if kind in {'WIRE', 'END', 'POINT'}:
        lines = [f"{say(scene, sheet.length(obj))} long", *lines]
    if kind == 'TERMINAL':
        side = geo().terminals(obj, now['plane'])[more][0]
        word = {'IN': "In", 'OUT': "Out", 'COIL': "Coil", 'POWER': "Power", 'AUTO': "Terminal"}[side]
        lines = [word if side == 'AUTO' else f"{word} terminal", *lines[:2]]
    return tip(pen, *now['mouse'], [name, *lines], room, ui)


# ---- the view

PANEL = {'NOTHING', 'GROUP', 'KIND', 'PARTS', 'TOOL', 'LOCK', 'SNAP', 'SET', 'KEYS', 'PLANE', 'MODE', 'ARRANGE', 'TURN', 'SETTINGS', 'READ', 'DELETE', 'SMOOTH', 'STRAIGHT', 'SQUARE', 'FIX', 'CHOOSE', 'EXAMPLE'}


def show(context, area=None):
    """Turn a node editor to the Schematic."""
    area = area or desk.place(context, EDITOR)
    if area is None:
        return False
    views.enter(area)
    if area.spaces.active.tree_type != EDITOR:
        net = context.scene.flow_net
        if context.scene.unit_settings.system == 'IMPERIAL' and not net.is_property_set("sheet_grid"):
            net.sheet_grid = 0.1016     # 4 in
        guide.turn(area, EDITOR)
        now['zoom'] = 0.0
    else:
        added.close()
    return True


def after(context, message):
    context.view_layer.update()
    bpy.ops.ed.undo_push(message=message)
    redraw()


def _here(context):
    space = context.space_data
    return space and space.type == 'NODE_EDITOR' and space.tree_type == EDITOR and context.region and context.region.type == 'WINDOW' and context.mode == 'OBJECT'


def look(context, region, x, y):
    """The mouse is at x, y of a region. Called by hover.py."""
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
        now['pick'] = pick(context.scene, Eye(region, context.preferences.system.ui_scale), x, y) if now['zoom'] and context.mode == 'OBJECT' else None
    what = now['pick']
    name = what[1] if what and what[0] in SEEN else None
    hover.point(name, 'SHEET' if name else None)
    if now['pick'] != old:
        now['note'] = ""
    redraw()


def away():
    found = [d for d in now.kept.values() if d['mouse']]
    for d in found:
        d.update(mouse=None, pick=None)
    if found:
        redraw()


class FLOW_OT_schematic(bpy.types.Operator):
    bl_idname = "flow_sim.schematic"
    bl_label = "Schematic"
    bl_description = "Draw circuits and pipes to scale, with the standard symbols. Parts and wires move in 3D along with it"

    def execute(self, context):
        if not show(context):
            self.report({'WARNING'}, "Open a node editor first, for example in the Sim tab")
            return {'CANCELLED'}
        return {'FINISHED'}


class FLOW_OT_schematic_press(bpy.types.Operator):
    """Place, move and wire up parts on the Schematic, and shape its wires"""
    bl_idname = "flow_sim.schematic_press"
    bl_label = "Use the Schematic"
    bl_options = {'INTERNAL'}
    grab: BoolProperty(options={'SKIP_SAVE'})        # move what is selected without a pressed button

    @classmethod
    def poll(cls, context):
        return _here(context)

    def invoke(self, context, event):
        views.enter(context.area)
        self.region, self.start, self.ui = context.region, (event.mouse_region_x, event.mouse_region_y), context.preferences.system.ui_scale
        self.moved, self.shift = False, None
        now['note'] = ""
        look(context, self.region, *self.start)
        what, scene, eye = now['pick'], context.scene, Eye(self.region, self.ui)
        if self.grab:
            obj = _held_by_key(context)
            if obj is None:
                now['note'] = "Select a part to move it. Drag a wire to shape it"
                redraw()
                return {'CANCELLED'}
            return self._carry(context, eye, obj)
        if event.type == 'MIDDLEMOUSE' or event.type == 'LEFTMOUSE' and event.alt:
            return self._begin(context, dict(kind='PAN', x=now['x'], y=now['y']))
        if what and what[0] in PANEL:
            click(context, *what[:2])
            if what[0] == 'KIND' and now['part']:
                return self._begin(context, dict(kind='OUT'))
            return {'FINISHED'}
        if now['part'] and now['part'] not in model.TUBES:
            return self._drop(context, event, *eye.back(*self.start))
        if now['tool'] == 'SHAPE':
            return self._begin(context, dict(kind='BRUSH', last=eye.back(*self.start), ways={}, long=0.0))
        kind, name, more = what or (None, None, None)
        obj = scene.objects.get(name) if name else None
        if kind == 'TERMINAL' or now['tool'] == 'WIRE' or now['part']:
            return self._wire(context, eye, obj if kind == 'TERMINAL' else None, more)
        if kind is None:
            if not event.shift:
                tags.choose(context, None)
                for other in context.selected_objects:
                    other.select_set(False)
            return self._begin(context, dict(kind='BOX' if event.ctrl else 'PAN', x=now['x'], y=now['y']))
        if kind == 'END':
            points, _line, wide = geo().route(obj)
            return self._begin(context, dict(kind='END', obj=name, end=more, tube=obj.flow_part.role, wide=wide, points=points, to=(None, 'AUTO', None, None), old=points))
        if event.shift or not obj.select_get():
            tags.choose(context, obj, event.shift)
        context.view_layer.objects.active = obj
        if kind in {'WIRE', 'POINT'} and not flat() and (kind == 'POINT' or event.ctrl):
            if not obj.select_get():
                tags.choose(context, obj)
            context.view_layer.objects.active = obj
            points, new = sheet.route(obj)[0].copy(), kind == 'WIRE'
            if new:
                points, more = routes.add_point(points, more, eye.back(*self.start), sheet.axes_of(now['plane']), grid_of(scene))
                self.shift = sheet.Shift(context, [], now['plane'])
                self.shift.give(context, {obj: points})
            return self._begin(context, dict(kind='POINT', obj=name, part=more, press=eye.back(*self.start), points=points, new=new, take=event.ctrl and not new, long=0.0))
        if kind == 'WIRE' and flat():
            return self._begin(context, dict(kind='PAN', x=now['x'], y=now['y']))
        if kind == 'WIRE':
            return self._begin(context, dict(kind='BEND', obj=name, part=more, press=eye.back(*self.start), points=sheet.route(obj)[0].copy(), long=0.0))
        return self._carry(context, eye, obj)

    def _carry(self, context, eye, obj):
        """Begin to move the selected parts, held at this one."""
        scene, name = context.scene, obj.name
        if flat():
            diagram.pin(scene)
            homes = {o.name: diagram.spot(o) for o in sheet.parts(scene) if o.select_get() and not sheet.is_tube(o)}
            return self._begin(context, dict(kind='MOVE', name=name, press=eye.back(*self.start), homes=homes, step=None))
        return self._begin(context, dict(kind='MOVE', name=name, press=eye.back(*self.start), step=None, places=sheet.anchors(obj, now['plane'], scene.flow_net.sheet_snap)))

    def _begin(self, context, drag):
        now['drag'] = drag
        context.window_manager.modal_handler_add(self)
        redraw()
        return {'RUNNING_MODAL'}

    def _wire(self, context, eye, obj, end):
        """Begin a new cable or pipe at a terminal, on a wire or anywhere."""
        scene, plane = context.scene, now['plane']
        if obj:
            side = geo().terminals(obj, plane)[end][0]
            kind, start = carries(obj, side), (obj, side, None)
        else:
            kind = now['part'] or 'CABLE'
            for option in (kind,) if now['part'] else ('CABLE', 'PIPE'):
                found = landing(scene, eye, *self.start, option)
                if found[0] is not None:
                    kind = option
                    break
            else:
                found = landing(scene, eye, *self.start, kind)
            start = found[:3]
        return self._begin(context, dict(kind='NEW', tube=kind, start=start, to=(None, 'AUTO', None, None), points=None, wide=sheet.thick(scene, kind, [start[0]])))

    def modal(self, context, event):
        views.enter(context.area)
        drag = now['drag']
        if drag is None:
            return {'CANCELLED'}
        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            if self.shift:
                self.shift.undo(context)
            for name, spot in drag.get('homes', {}).items():
                diagram.put(context.scene.objects[name], *spot)
            now['drag'] = None
            redraw()
            return {'CANCELLED'}
        x, y = event.mouse_x - self.region.x, event.mouse_y - self.region.y
        if drag['kind'] == 'MOVE' and drag.get('places') and schematic_keys.is_key(context, event, 'SNAP'):       # another spot of the part snaps
            next_snap(context.scene)
            obj = context.scene.objects[drag['name']]
            home = (obj.matrix_world.translation - self.shift.homes[obj][1].translation) if self.shift else (0, 0, 0)
            drag['places'] = [p - sheet.flat(home, now['plane']) for p in sheet.anchors(obj, now['plane'], context.scene.flow_net.sheet_snap)]
            self._move(context, event, drag, x, y)
            return {'RUNNING_MODAL'}
        if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            if math.hypot(x - self.start[0], y - self.start[1]) > 4 * self.ui:
                self.moved = True
            if event.type == 'MOUSEMOVE' or drag['kind'] == 'BRUSH':
                now['mouse'] = x, y
                self._move(context, event, drag, x, y)
            return {'RUNNING_MODAL'}
        if event.type in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER'} and event.value == 'PRESS' if self.grab else event.type in {'LEFTMOUSE', 'MIDDLEMOUSE'} and event.value == 'RELEASE':
            now['drag'] = None
            self._finish(context, event, drag, x, y)
            redraw()
            return {'FINISHED'}
        return {'RUNNING_MODAL'}

    def cancel(self, _context):
        now['drag'] = None

    def _move(self, context, event, drag, x, y):
        scene, eye, kind, plane = context.scene, Eye(self.region, self.ui), drag['kind'], now['plane']
        grid, axes = grid_of(scene), sheet.axes_of(plane)
        if kind == 'PAN' or kind == 'BOX':
            now['x'] = drag['x'] - (x - self.start[0]) / eye.z
            now['y'] = drag['y'] - (y - self.start[1]) / eye.z
        elif kind == 'OUT':
            look(context, self.region, x, y)
        elif kind == 'NEW' and self.moved:
            to = landing(scene, eye, x, y, drag['tube'], () if drag['start'][0] is None or sheet.is_tube(drag['start'][0]) else (drag['start'][0],))
            drag['to'], drag['points'] = to, self._lay(scene, drag, drag['start'], to, grid)
        elif kind == 'END' and self.moved:
            obj = scene.objects[drag['obj']]
            to = landing(scene, eye, x, y, drag['tube'], (obj,))
            if to[0] is None:       # a loose end stays as deep in the view as it was
                spot, k = np.array(drag['old'][-drag['end']]), 3 - sum(axes)
                to[2][0][0][k] = spot[k]
            goal = self._spots(to, drag['wide'])
            goal = min(goal, key=lambda g: float(np.linalg.norm(g[0][axes] - eye.back(x, y))))[0]
            drag['to'] = to
            if flat():
                drag['points'] = routes.carry_end(drag['old'], drag['end'], goal, axes, 1.0)
                return redraw()
            points = routes.carry_end(drag['old'], drag['end'], goal, axes, grid)
            drag['points'] = points if drag['end'] else points
        elif kind == 'MOVE' and self.moved and flat():
            at = eye.back(x, y)
            step = round(at[0] - drag['press'][0]), round(at[1] - drag['press'][1])
            if step != drag['step']:
                drag['step'] = step
                for name, (px, py, quarter) in drag['homes'].items():
                    diagram.put(scene.objects[name], px + step[0], py + step[1], quarter)
        elif kind == 'MOVE' and self.moved:
            if self.shift is None:
                obj = scene.objects[drag['name']]
                self.shift = sheet.Shift(context, [o for o in sheet.parts(scene) if o.select_get()] or [obj], plane)
            at = eye.back(x, y)
            step = np.array((at[0] - drag['press'][0], at[1] - drag['press'][1]))
            step, drag['on'] = sheet.onto(drag['places'], step, grid)
            if drag['step'] is None or np.abs(step - drag['step']).max() > 1e-9:
                drag['step'] = step
                whole = np.zeros(3)
                whole[axes] = step
                self.shift.move(context, whole, grid)
        elif kind == 'BEND' and self.moved:
            obj, at = scene.objects[drag['obj']], eye.back(x, y)
            self.shift = self.shift or sheet.Shift(context, [], plane)
            step = np.array((at[0] - drag['press'][0], at[1] - drag['press'][1]))
            if grid:
                points = routes.shift_stretch(drag['points'], drag['part'], step, axes, grid)
            else:
                reach = max(now['brush'] * 1.6 / eye.z * self.ui, 1.5 * float(np.linalg.norm(step)))
                points = routes.neat(routes.push(drag['points'], drag['press'], step, reach, axes), reach)
            self.shift.give(context, {obj: points}, not grid)
            drag['long'] = sheet.length(obj)
        elif kind == 'POINT' and self.moved:
            obj, at = scene.objects[drag['obj']], eye.back(x, y)
            self.shift = self.shift or sheet.Shift(context, [], plane)
            self.shift.give(context, {obj: routes.move_point(drag['points'], drag['part'], (at[0] - drag['press'][0], at[1] - drag['press'][1]), axes, grid)})
            drag['long'] = sheet.length(obj)
        elif kind == 'BRUSH':
            self._brush(context, event, drag, eye, x, y, axes)
        redraw()

    def _brush(self, context, event, drag, eye, x, y, axes):
        """Push or smooth every wire under the brush."""
        scene, at, reach = context.scene, eye.back(x, y), now['brush'] * self.ui / eye.z
        step = np.array((at[0] - drag['last'][0], at[1] - drag['last'][1]))
        self.shift = self.shift or sheet.Shift(context, [], now['plane'])
        new = {}
        for obj in sheet.parts(scene):
            if not sheet.is_tube(obj):
                continue
            points = drag['ways'].get(obj.name)
            points = sheet.route(obj)[0] if points is None else points
            if _gap(points[:, axes], *drag['last'])[0] < reach:
                points = routes.smooth(points, at, reach, axes) if event.shift else routes.push(points, drag['last'], step, reach, axes)
                drag['ways'][obj.name] = points
                new[obj] = routes.neat(points, reach)
                drag['long'] = float(routes.lengths(new[obj])[-1])
        drag['last'] = at
        if new:
            self.shift.give(context, new, True)

    @staticmethod
    def _spots(end, wide):
        obj, side, given = end[:3]
        return given or ([(p, w) for s, p, w in diagram.terminals(obj) if s == side] if flat() else sheet.spots(obj, side, now['plane'], wide))

    def _lay(self, scene, drag, start, to, grid):
        """The way of a new wire as it would be now."""
        plane, (a, _side, given) = now['plane'], start
        if to[0] is None and a is None and np.linalg.norm(to[2][0][0] - given[0][0]) < 1e-9:
            return None
        wide = drag['wide'] = sheet.thick(scene, drag['tube'], [start[0], to[0]])
        first, last = self._spots(start, wide), self._spots(to, wide)
        axis = 3 - sum(sheet.PLANES[plane])
        for one, other in ((first, last), (last, first)):       # a loose end lies as high as the other one
            if (to if one is last else start)[0] is None:
                one[0][0][axis] = other[0][0][axis]
        boxes = [geo().box(o, plane) for o in sheet.parts(scene) if not sheet.is_tube(o)]
        return sheet.lay(plane, first, last, grid, _inner(boxes))

    def _drop(self, context, event, x, y):
        """Put down the part in hand."""
        scene, spot = context.scene, routes.snap((x, y), grid_of(context.scene))
        first = not sheet.parts(scene)
        if flat():
            diagram.pin(scene)
            obj = sheet.add(context, now['part'], diagram.room_for(scene, now['part']), 'TOP')
            diagram.put(obj, *spot, now['turn'])
        else:
            obj = sheet.add(context, now['part'], (x, y), now['plane'], now['turn'])
            step = sheet.onto(sheet.anchors(obj, now['plane'], scene.flow_net.sheet_snap), np.zeros(2), grid_of(scene))[0]
            if np.abs(step).max() > 1e-9:
                shift, whole = sheet.Shift(context, [obj], now['plane']), np.zeros(3)
                whole[sheet.axes_of(now['plane'])] = step
                shift.move(context, whole, grid_of(scene))
                shift.end(context)
        tags.choose(context, obj)
        if not event.shift:
            now.update(part=None, turn=0)
        if first:
            wake(context)
        after(context, f"Add {obj.name}")
        return {'FINISHED'}

    def _finish(self, context, event, drag, x, y):
        scene, kind, plane = context.scene, drag['kind'], now['plane']
        if kind == 'OUT':
            look(context, self.region, x, y)
            if self.moved and now['part'] and not (now['pick'] and now['pick'][0] in PANEL) and now['part'] not in model.TUBES:
                self._drop(context, event, *Eye(self.region, self.ui).back(x, y))
        elif kind == 'NEW':
            points = drag['points']
            if points is None or routes.lengths(points)[-1] < (0.5 if flat() else 4 * drag['wide']) or flat() and None in (drag['start'][0], drag['to'][0]):
                now['note'] = "Drag to another terminal, or to a wire" if not self.moved or flat() else "That is too short for a wire"
                if not self.moved and drag['start'][0] is not None:
                    tags.choose(context, drag['start'][0], event.shift)
                return
            one, two = ((e[0], e[1]) if e[0] is not None else None for e in (drag['start'], drag['to']))
            if flat():
                diagram.pin(scene)
            obj = diagram.cable(context, drag['tube'], one, two) if flat() else sheet.wire(context, drag['tube'], points, one, two)
            if not event.shift:
                now['part'] = None
            tags.choose(context, obj)
            wake(context)
            now['note'] = "" if one and two else "One end is loose. Drag it to a terminal or a wire"
            after(context, f"Add {obj.name}")
        elif kind == 'END' and self.moved:
            to, points = drag['to'], drag['points']
            if flat():
                diagram.pin(scene)
                points = diagram.led(scene, scene.objects[drag['obj']], drag['end'], to)
            sheet.replug(context, scene.objects[drag['obj']], drag['end'], points, (to[0], to[1]) if to[0] is not None else None)
            after(context, "Move Wire End")
        elif kind == 'MOVE' and drag.get('homes') and drag['step'] not in {None, (0, 0)}:
            after(context, "Move in the Diagram")
        elif kind == 'POINT' and drag['take'] and not self.moved:
            shift = sheet.Shift(context, [], plane)
            shift.give(context, {scene.objects[drag['obj']]: np.delete(drag['points'], drag['part'], 0)})
            shift.end(context)
            after(context, "Take Away Point")
        elif kind in {'MOVE', 'BEND', 'BRUSH', 'POINT'} and self.shift:
            if kind == 'BRUSH' and grid_of(scene):      # locked, so what was pushed goes back onto the lines
                grid, axes = grid_of(scene), sheet.axes_of(plane)
                new = {scene.objects[n]: routes.squared(p, axes, grid) for n, p in drag['ways'].items()}
                if new:
                    self.shift.give(context, new, False)
            if self.shift.changed:
                self.shift.end(context)
                after(context, {'POINT': "Add Point" if drag.get('new') else "Move Point", 'MOVE': "Move Parts", 'BEND': "Shape Wire", 'BRUSH': "Shape Wires"}[kind])


def click(context, action, what=None):
    """Do what a button says."""
    scene = context.scene
    obj = scene.objects.get(what) if isinstance(what, str) and action in {'TURN', 'SETTINGS', 'READ', 'DELETE', 'SMOOTH', 'STRAIGHT', 'SQUARE', 'CHOOSE'} else None
    if action == 'GROUP':
        now['open'], now['scroll'] = None if now['open'] == what else what, 0.0
    elif action == 'KIND':
        now.update(part=None if now['part'] == what else what, turn=0, tool='SELECT')
        if now['part'] in model.TUBES:
            now['note'] = "Drag from one terminal to another"
    elif action == 'PARTS':
        room = margins(context)
        now['list'] = not _covered(room, context.preferences.system.ui_scale)
    elif action == 'TOOL':
        now.update(tool=what, part=None)
    elif action == 'LOCK':
        scene.flow_net.sheet_lock = not scene.flow_net.sheet_lock
    elif action == 'SNAP':
        next_snap(scene)
    elif action == 'KEYS':
        bpy.ops.flow_sim.schematic_menu('INVOKE_DEFAULT', kind='KEYS')
    elif action == 'SET':
        bpy.ops.wm.call_panel(name="FLOW_PT_schematic", keep_open=True)
    elif action == 'PLANE':
        now.update(plane=what, zoom=0.0)
    elif action == 'MODE':
        mode(what)
    elif action == 'ARRANGE':
        diagram.tidy(scene)
        now['zoom'] = 0.0
        after(context, "Arrange the Diagram")
    elif action == 'TURN' and obj:
        turn(context, [obj])
    elif action == 'SETTINGS' and obj:
        bpy.ops.wm.call_panel(name="FLOW_PT_schematic_part", keep_open=True)
    elif action == 'READ' and obj:
        read(context, obj)
    elif action == 'DELETE' and obj:
        delete(context, [obj])
    elif action in {'SMOOTH', 'STRAIGHT', 'SQUARE'} and obj:
        reshape(context, [obj], action)
    elif action == 'FIX':
        name, text, k = what
        bpy.ops.flow_sim.fix('EXEC_DEFAULT', True, name=name, text=text, index=k)
    elif action == 'EXAMPLE':
        bpy.ops.flow_sim.example(kind=what)
        now['zoom'] = 0.0
        after(context, "Add Example")
    redraw()


def mode(kind):
    """Turn this view to the layout or to the diagram."""
    if kind == 'DIAGRAM' and not flat():
        nodes.ensure(bpy.context.scene)
        now.update(last=now['plane'], plane='DIAGRAM', zoom=0.0, tool='SELECT')
    elif kind == 'LAYOUT' and flat():
        now.update(plane=now['last'], zoom=0.0)


def next_snap(scene):
    net = scene.flow_net
    kinds = [i.identifier for i in net.bl_rna.properties['sheet_snap'].enum_items]
    net.sheet_snap = kinds[(kinds.index(net.sheet_snap) + 1) % len(kinds)]


def _inner(boxes):
    """Boxes a little smaller, so that a wire may go along a wall."""
    return [(a + 0.02 * (c - a), b + 0.02 * (d - b), c - 0.02 * (c - a), d - 0.02 * (d - b)) for a, b, c, d in boxes]


def turn(context, objs, quarter=1):
    solid = [o for o in objs if not sheet.is_tube(o)]
    if solid and flat():
        diagram.pin(context.scene)
        for obj in solid:
            x, y, had = diagram.spot(obj)
            diagram.put(obj, x, y, had + quarter)
        after(context, "Turn in the Diagram")
    elif solid:
        shift = sheet.Shift(context, solid, now['plane'])
        shift.turn(context, quarter, grid_of(context.scene))
        shift.end(context)
        after(context, "Turn Part")


def _held_by_key(context):
    """The part that a key moves the selected ones by. With nothing selected, the one under the mouse."""
    solid = [o for o in sheet.parts(context.scene) if o.select_get() and not sheet.is_tube(o)]
    under = context.scene.objects.get(now['pick'][1]) if now['pick'] and now['pick'][0] in SEEN else None
    if not solid and under and not sheet.is_tube(under):
        tags.choose(context, under)
        return under
    return under if under in solid else context.view_layer.objects.active if context.view_layer.objects.active in solid else solid[0] if solid else None


def reshape(context, objs, how):
    """Smooth whole wires, make them straight, or lay them onto the grid."""
    shift = sheet.Shift(context, [], now['plane'])
    shift.give(context, {obj: _reshaped(context.scene, sheet.route(obj)[0], how) for obj in objs}, how == 'SMOOTH')
    shift.end(context)
    after(context, "Shape Wire")


def _reshaped(scene, points, how):
    axes = sheet.axes_of(now['plane'])
    if how == 'STRAIGHT':
        points = np.array((points[0], points[-1]))
    elif how == 'SQUARE':
        points = routes.squared(points, axes, scene.flow_net.sheet_grid)
    else:
        reach = float(routes.lengths(points)[-1])
        points = routes.dense(points, reach / 60)
        for _ in range(25):
            points[1:-1, axes] = (points[:-2, axes] + points[2:, axes]) / 2 * 0.5 + points[1:-1, axes] * 0.5
        points = routes.neat(points, reach / 8)
    return points


def delete(context, objs):
    names = [o.name for o in objs]
    if objs:
        sheet.delete(context, objs)
        now['pick'] = None
        after(context, f"Delete {names[0]}" if len(names) == 1 else "Delete Parts")


def read(context, obj):
    """Open the page of a part in the Parts Guide. In one that is open already, if there is one."""
    from . import bench_view
    now.update(part=None, mouse=None, pick=None)
    if any(area != context.area for _window, area in guide.places()):
        now['note'] = f"{guide.names[obj.flow_part.role]} is open in the Parts Guide"
    return bench_view.look_up(context, obj.flow_part.role)


class FLOW_OT_schematic_key(bpy.types.Operator):
    """Keys and the wheel over the Schematic"""
    bl_idname = "flow_sim.schematic_key"
    bl_label = "Schematic Keys"
    bl_options = {'INTERNAL'}
    action: StringProperty()

    @classmethod
    def poll(cls, context):
        return _here(context)

    def invoke(self, context, event):
        views.enter(context.area)
        ui, do, scene = context.preferences.system.ui_scale, self.action, context.scene
        eye, spot = Eye(context.region, ui), (event.mouse_region_x, event.mouse_region_y)
        picked = [o for o in sheet.parts(scene) if o.select_get()]
        under = scene.objects.get(now['pick'][1]) if now['pick'] and now['pick'][0] in SEEN else None
        room = margins(context)
        wheel = event.type.startswith(('WHEEL', 'TRACKPADPAN'))
        if do not in {'ZOOM', 'PAN', 'FIT'}:
            now['note'] = ""
        if do in {'ZOOM', 'PAN'} and wheel and _covered(room, ui) and spot[0] < room[0] + _covered(room, ui):
            move = event.mouse_y - event.mouse_prev_y if do == 'PAN' else 60 * ui * (1 if event.type == 'WHEELDOWNMOUSE' else -1)
            now['scroll'] = min(max(now['scroll'] + move, 0.0), now['most'])
        elif do == 'ZOOM':
            at, closer = eye.back(*spot), event.type in {'WHEELUPMOUSE', 'NUMPAD_PLUS'}
            change = 1 + (event.mouse_x - event.mouse_prev_x) * 0.01 if event.type == 'TRACKPADZOOM' else 1.15 if closer else 1 / 1.15
            now['zoom'] = min(max(now['zoom'] * change, 0.05), 20000.0)
            here = Eye(context.region, ui).back(*spot)
            now['x'] += at[0] - here[0]
            now['y'] += at[1] - here[1]
        elif do == 'PAN':
            now['x'] -= (event.mouse_x - event.mouse_prev_x) / eye.z
            now['y'] -= (event.mouse_y - event.mouse_prev_y) / eye.z
        elif do == 'FIT':
            now['zoom'] = 0.0
        elif do == 'DROP':
            now.update(part=None, note="", tool='SELECT')
        elif do == 'ADD':
            bpy.ops.flow_sim.schematic_menu('INVOKE_DEFAULT', kind='ADD')
        elif do == 'GRAB':
            bpy.ops.flow_sim.schematic_press('INVOKE_DEFAULT', grab=True)
        elif do in {'PARTS', 'KEYS', 'SET'}:
            click(context, do)
        elif do == 'ARRANGE':
            if flat():
                click(context, do)
            else:
                now['note'] = "Only the diagram arranges itself"
        elif do in {'TOP', 'FRONT', 'SIDE'}:
            if flat():
                now['note'] = "Only the layout has sides to look from"
            else:
                click(context, 'PLANE', do)
        elif do == 'LIVE':
            scene.flow_net.live = not scene.flow_net.live
        elif do in {'SMOOTH', 'STRAIGHT', 'SQUARE'}:
            some = [o for o in picked or [under] if o and sheet.is_tube(o)]
            if some and not flat():
                reshape(context, some, do)
            else:
                now['note'] = "Wires find their own way in the diagram" if flat() else "Select a wire first"
        elif do in {'SETTINGS', 'READ', 'FIX'}:
            obj = context.view_layer.objects.active if context.view_layer.objects.active in picked else picked[0] if picked else under
            if obj is None:
                now['note'] = "Select a part first"
            elif do == 'FIX':
                ideas = [(row[2], fix.offers(obj.name, row[2])[0]) for row in check.rows(scene.flow_net) if row[1] == obj.name]
                text = next((text for text, some in ideas if some), None)
                if text:
                    click(context, 'FIX', (obj.name, text, 0))
                else:
                    now['note'] = f"There is no suggested fix for {obj.name}"
            else:
                tags.choose(context, obj)
                click(context, do, obj.name)
        elif do == 'NONE':
            tags.choose(context, None)
            for obj in picked:
                obj.select_set(False)
        elif do in {'WIRE', 'SHAPE'}:
            now.update(tool='SELECT' if now['tool'] == do or do == 'SHAPE' and flat() else do, part=None)
        elif do == 'MODE':
            mode('LAYOUT' if flat() else 'DIAGRAM')
        elif do == 'SNAP':
            next_snap(scene)
        elif do == 'LOCK' and not flat():
            scene.flow_net.sheet_lock = not scene.flow_net.sheet_lock
        elif do in {'LESS', 'MORE'}:
            now['brush'] = min(max(now['brush'] * (1.2 if do == 'MORE' else 1 / 1.2), 8.0), 300.0)
        elif do == 'TURN':
            if now['part']:
                now['turn'] = (now['turn'] + 1) % 4
            else:
                turn(context, picked or ([under] if under else []))
        elif do == 'DELETE':
            delete(context, picked or ([under] if under else []))
        elif do == 'ALL':
            for obj in sheet.parts(scene):
                obj.select_set(True)
        elif do == 'MENU':
            if now['part'] or now['tool'] != 'SELECT' and not under:
                now.update(part=None, tool='SELECT')
            elif now['pick'] and now['pick'][0] == 'KIND':
                from . import bench_view
                bench_view.look_up(context, now['pick'][1])
            elif under:
                tags.choose(context, under)
                read(context, under)
        redraw()
        return {'FINISHED'}


# ---- settings

class FLOW_PT_schematic(bpy.types.Panel):
    bl_label = "Schematic"
    bl_description = "The grid and the units of the Schematic"
    bl_space_type = 'NODE_EDITOR'
    bl_region_type = 'HEADER'
    bl_ui_units_x = 11

    def draw(self, context):
        net, col = context.scene.flow_net, self.layout.column()
        col.use_property_split = True
        col.label(text="Grid")
        col.prop(net, "sheet_lock")
        col.prop(net, "sheet_grid")
        col.prop(net, "sheet_snap")
        col.separator()
        col.label(text="Units of the Scene")
        col.prop(context.scene.unit_settings, "system", text="System")
        col.prop(context.scene.unit_settings, "length_unit", text="Length")


class FLOW_PT_schematic_part(bpy.types.Panel):
    bl_label = "Part"
    bl_space_type = 'NODE_EDITOR'
    bl_region_type = 'HEADER'
    bl_ui_units_x = 15

    def draw(self, context):
        from . import FLOW_PT_part
        FLOW_PT_part.draw(self, context)


def draw_header(layout, context):
    """The part of the header that belongs to the Schematic."""
    net, playing = context.scene.flow_net, desk.playing()
    layout.operator("flow_sim.play", text="Pause" if playing else "Play", icon='PAUSE' if playing else 'PLAY')
    layout.prop(net, "live", icon='RADIOBUT_ON' if net.live else 'RADIOBUT_OFF', toggle=True)
    if net.live:
        layout.operator("flow_sim.restart", text="", icon='FILE_REFRESH')
    layout.operator("flow_sim.schematic_key", text="", icon='FULLSCREEN_ENTER').action = 'FIT'
    layout.popover("FLOW_PT_scenery", text="", icon='COLOR')


class FlowSchematicTree(bpy.types.NodeTree):
    """Circuits and pipes to scale, with the standard symbols. What you draw here is built in 3D too"""
    bl_idname = EDITOR
    bl_label = "Schematic"
    bl_icon = 'OUTLINER_DATA_LIGHTPROBE'


CLASSES = (FlowSchematicTree, *schematic_keys.CLASSES, FLOW_PT_schematic, FLOW_PT_schematic_part, FLOW_OT_schematic, FLOW_OT_schematic_press, FLOW_OT_schematic_key)
_handle, _keys = None, []


@persistent
@timed("Schematic on frame")
def _on_frame(*_):
    redraw()


@persistent
@timed("Schematic on change")
def _on_change(_scene, depsgraph):
    if depsgraph.id_type_updated('OBJECT') or depsgraph.id_type_updated('SCENE'):
        redraw()


@persistent
def _on_load(*_):
    now.update(zoom=0.0, pick=None, part=None, drag=None, note="", menu=None)
    for store in (_canvas, _rides):
        store.clear()
    sheet.forget()
    diagram.forget()


def start():
    global _handle
    bpy.app.handlers.load_post.append(_on_load)
    if bpy.app.background:
        return
    _handle = bpy.types.SpaceNodeEditor.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL')
    bpy.app.handlers.frame_change_post.append(_on_frame)
    clock.listeners.append(_on_frame)
    bpy.app.handlers.depsgraph_update_post.append(_on_change)
    keys = bpy.context.window_manager.keyconfigs.addon
    if not keys:
        return
    own, flat = keys.keymaps.new(name="Node Editor", space_type='NODE_EDITOR'), keys.keymaps.new(name="View2D")
    first = keys.keymaps.new(name="Node Generic", space_type='NODE_EDITOR')
    for table, kind in ((own, 'LEFTMOUSE'), (flat, 'MIDDLEMOUSE')):
        _keys.append((table, table.keymap_items.new(FLOW_OT_schematic_press.bl_idname, kind, 'PRESS', head=True, any=True)))
    for kind, action, more in (
            ('WHEELUPMOUSE', 'ZOOM', {}), ('WHEELDOWNMOUSE', 'ZOOM', {}), ('TRACKPADZOOM', 'ZOOM', {}), ('TRACKPADPAN', 'PAN', {}), ('NUMPAD_PLUS', 'ZOOM', {}), ('NUMPAD_MINUS', 'ZOOM', {}),
            ('RIGHTMOUSE', 'MENU', {}), *schematic_keys.rows()):
        table = flat if action in {'ZOOM', 'PAN'} else first if action == 'PARTS' else own
        item = table.keymap_items.new(FLOW_OT_schematic_key.bl_idname, kind, 'ANY' if kind.startswith('TRACKPAD') else 'PRESS', head=True, **more)
        item.properties.action = action
        _keys.append((table, item))


def stop():
    global _handle
    for _window, area in places():
        guide.leave(area)
    for table, item in _keys:
        table.keymap_items.remove(item)
    _keys.clear()
    for rows, own in ((bpy.app.handlers.load_post, _on_load), (clock.listeners, _on_frame), (bpy.app.handlers.frame_change_post, _on_frame), (bpy.app.handlers.depsgraph_update_post, _on_change)):
        if own in rows:
            rows.remove(own)
    if _handle:
        bpy.types.SpaceNodeEditor.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
    _on_load()
