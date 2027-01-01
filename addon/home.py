# SPDX-License-Identifier: GPL-3.0-or-later
"""The first page of a sim window: what to simulate, what is in the scene already, and the way to every view."""
import math
import time

import bpy

from . import check, config_pages, desk, guide, holo, live, start, views
from .canvas import Canvas, margins
from .guide import CYAN, INK, SOFT, WARM, _mix, _smooth
from .pace import timed, touch

EDITOR = 'FlowHomeTree'
GREEN, VIOLET = (0.1, 0.65, 0.55), (0.5, 0.42, 0.95)
FIELDS = ((config_pages.VOLTS, 'SCHEMATIC'), (config_pages.WATER, 'SCHEMATIC'), (config_pages.CHEM, 'CHEMISTRY'), (config_pages.LOADS, 'STRUCTURE'))      # in the order of start.CARDS, and the view for each
TILES = ('NETWORK', 'SCHEMATIC', 'BREADBOARD', 'OSCILLOSCOPE', 'PARTS_GUIDE', 'CHEMISTRY', 'STRUCTURE', 'MODULES')
LINKS = (("Add a Part", 'PLUS', 'wm.call_menu', {'name': 'FLOW_MT_add_model'}), ("Use Selected Meshes", 'CHECK', 'wm.call_menu', {'name': 'FLOW_MT_selected'}),
         ("How It Works", 'BOOK', 'flow_sim.extensions', {'page': '@SIM'}), ("New Window", 'WINDOW', 'flow_sim.open_view', {}))

now = views.Own({'pick': None, 'opened': -9.0, 'clock': 0.0, 'tick': 0.0, 'seen': 0.0, 'note': "", 'scroll': 0.0, 'goal': 0.0, 'most': 0.0, 'mark': None}, fresh={'pick', 'note'})
_ease, _pens = views.Own({}, None), {}


def _lit(*what):
    return _ease.get(what, 0.0)


def state(scene):
    """What the page tells about the scene: (how many parts of each field, what the simulation does, whether that is a warning)."""
    net, counts = scene.flow_net, config_pages._counts()
    rows = check.rows(net)
    if not any(counts.values()):
        text, bad = "", False
    elif rows and rows[0][0]:
        text, bad = f"{len(rows)} thing{'s' * (len(rows) != 1)} to look at in the circuit check", True
    elif net.live:
        text, bad = ("Live, and playing" if desk.playing() else "Live. Press Play, or Space, to watch it run"), False
    else:
        text, bad = "Live is off. Press Calculate in Sim Config, or turn on Live", False
    return tuple(counts[key] for key, _view in FIELDS), text, bad


def lay(pen, room, ui, told):
    """Draw the page into a room. told: what state() gives. Returns how high it is."""
    x0, y0, x1, y1 = room
    counts, line, bad = told
    any_, wide, age = any(counts), x1 - x0, now['clock'] - now['opened']
    many = 4 if wide > 760 * ui else 2 if wide > 380 * ui else 1
    rows, small = math.ceil(4 / many), 4 if wide > 760 * ui else 2 if wide > 330 * ui else 1
    edge, gap = min(44 * ui, wide * 0.05), 18 * ui
    inner = min(wide - 2 * edge, 1180 * ui)
    left = (x0 + x1 - inner) / 2
    each, tall = (inner - gap * (many - 1)) / many, 158 * ui
    tile, low = (inner - 12 * ui * (small - 1)) / small, 54 * ui
    lines = math.ceil(len(TILES) / small)
    whole = (92 + 40 + 56 + 30) * ui + rows * (tall + gap) + lines * (low + 12 * ui)
    y = y1 - max((y1 - y0 - whole) * 0.42, 14 * ui) + now['scroll']

    def head(text, sub, down):
        size = 22 * ui
        pen.text(left, y - 30 * ui, pen.fit(text, size, inner, 0, True), size, (*INK, 1), True)
        pen.text(left, y - 52 * ui, pen.fit(sub, 12 * ui, inner), 12 * ui, (*(WARM if bad or now['note'] else _mix(SOFT, INK, 0.35)), 1))
        pen.line([(left, y - 66 * ui), (left + inner, y - 66 * ui)], (*CYAN, 0.35))
        pen.box(left, y - 67.5 * ui, left + 60 * ui, y - 65 * ui, (*CYAN, 1))
        return y - down
    title = "Your Simulation" if any_ else "What do you want to simulate?"
    y = head(title, now['note'] or (line if any_ else "Pick one. An example is built in the 3D view, and you can change every part of it"), 84 * ui)
    for k, (name, text, icon, tone, *_rest) in enumerate(start.CARDS):
        a, b, lit = left + (k % many) * (each + gap), y - (k // many) * (tall + gap), max(_lit('CARD', k), _lit('BUILD', k))
        n = counts[k]
        come = pen.fade = _smooth((age - 0.06 * k) / 0.35)
        b -= (1 - come) * 14 * ui
        holo.card(pen, a, b - tall, a + each, b, tone, ui, lit, now['clock'])
        holo.cell(pen, a + 38 * ui, b - 40 * ui, 24 * ui, tone, 0.15 + 0.6 * lit, now['clock'], 0.28)
        pen.icon(icon, a + 27.5 * ui, b - 50.5 * ui, 21 * ui, (*_mix(INK, tone, 0.5), 1))
        pen.text(a + 72 * ui, b - (38 if n else 45) * ui, pen.fit(name, 15 * ui, each - 86 * ui, 0, True), 15 * ui, (*INK, 1), True)
        if n:
            pen.text(a + 72 * ui, b - 54 * ui, f"{n} part{'s' * (n != 1)}", 10.5 * ui, (*_mix(tone, INK, 0.4), 1), True)
        pen.paragraph(a + 20 * ui, b - 72 * ui, each - 40 * ui, text if not n else OPENED[k], 11 * ui, (*_mix(SOFT, INK, 0.3), 1))
        do = f"Open {desk_name(FIELDS[k][1])}" if n else "Build It"
        glow = _lit('CARD', k)
        pen.text(a + 20 * ui, b - tall + 18 * ui, do, 11.5 * ui, (*_mix(tone, INK, 0.45), 1), True)
        pen.icon('NEXT', a + (28 + 5 * glow) * ui + pen.wide(do, 11.5 * ui, 0, True), b - tall + 17.5 * ui, 9 * ui, (*_mix(tone, INK, 0.3), 1))
        pen.spot(a, b - tall, a + each, b, 'CARD', k)
        if n and each > 200 * ui:
            guide._button(pen, a + each - 18 * ui - pen.wide("Example", 9.8 * ui, 0, True) - 34 * ui, b - tall + 11 * ui, "Example", 'PLUS', 'BUILD', k, 0.85 * ui, tone, False, _lit('BUILD', k))
    y -= rows * (tall + gap) + 10 * ui
    pen.fade = _smooth((age - 0.25) / 0.35)
    pen.text(left, y - 14 * ui, "VIEWS", 9 * ui, (*_mix(CYAN, INK, 0.35), 1), True, apart=2 * ui)
    about = "Right click one to open it in a new window"
    if inner > 420 * ui:
        pen.text(left + inner - pen.wide(about, 10 * ui), y - 14 * ui, about, 10 * ui, (*SOFT, 1))
    y -= 28 * ui
    for k, key in enumerate(TILES):
        row = next(r for r in desk.ITEMS if r[0] == key)
        a, b, lit = left + (k % small) * (tile + 12 * ui), y - (k // small) * (low + 12 * ui), _lit('VIEW', key)
        holo.panel(pen, a, b - low, a + tile, b, CYAN, ui, lit, 9, deep=False, fill=0.05)
        pen.icon(row[2], a + 15 * ui, b - low / 2 - 8.5 * ui, 17 * ui, (*_mix(CYAN, INK, 0.45), 1))
        pen.text(a + 46 * ui, b - 23 * ui, pen.fit(row[1], 12 * ui, tile - 60 * ui, 0, True), 12 * ui, (*INK, 1), True)
        pen.text(a + 46 * ui, b - 40 * ui, pen.fit(row[4], 9.5 * ui, tile - 58 * ui), 9.5 * ui, (*_mix(SOFT, INK, 0.2), 1))
        pen.spot(a, b - low, a + tile, b, 'VIEW', key)
    y -= lines * (low + 12 * ui) + 8 * ui
    longs = [pen.wide(t[0], 11.5 * ui, 0, True) + 50 * ui for t in LINKS]
    s = ui * min(inner / sum(longs), 1.0)
    x = left
    for k, (text, icon, *_rest) in enumerate(LINKS):
        guide._button(pen, x, y - 26 * s, text, icon, 'LINK', k, s, CYAN, False, _lit('LINK', k))
        x += longs[k] * s / ui
    pen.fade = 1.0
    return whole


OPENED = ("Draw and shape the circuit to scale, or look at it as a diagram", "See pumps, pipes and tanks from above and connect them",
          "Look at what is in each tank, and what it turns into", "See what every piece carries, and where it is too much")


def desk_name(key):
    return next(r[1] for r in desk.ITEMS if r[0] == key)


@timed("Home")
@views.here
def draw():
    context = bpy.context
    if context.space_data.tree_type != EDITOR:
        return
    at = time.perf_counter()
    if at - now['seen'] > 3.0:
        now['opened'] = now['clock']
    now['seen'] = at
    if not bpy.app.timers.is_registered(_animate):
        now['tick'] = at
        bpy.app.timers.register(_animate, first_interval=0.02)
    ui, region = context.preferences.system.ui_scale, context.region
    back, pen, room = Canvas(ui), Canvas(ui), margins(context)
    guide.backdrop(back, 0, 0, region.width, region.height, now['clock'])
    now['mark'] = state(context.scene)
    s = ui * min(max((room[3] - room[1]) / (640 * ui), 0.8), 1.0)
    high = lay(pen, room, s, now['mark'])
    now['most'] = max(high + 28 * s - (room[3] - room[1]), 0.0)
    back.draw(1.0)
    pen.draw(1.3, clip=room)
    _pens[region.as_pointer()] = pen


def places():
    return [(w, a) for w in bpy.context.window_manager.windows for a in w.screen.areas if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type == EDITOR]


def step(seconds):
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
    now['goal'] = min(max(now['goal'], 0.0), now['most'])
    move = now['goal'] - now['scroll']
    now['scroll'] = now['goal'] if abs(move) < 0.5 else now['scroll'] + move * (1 - math.exp(-seconds * 16))
    return busy or abs(move) >= 0.5 or now['clock'] - now['opened'] < 1.0


def _step_on(area):
    at = time.perf_counter()
    seconds, now['tick'] = min(at - now['tick'], 0.3), at
    busy = step(seconds)
    now['seen'] = at
    if busy or now['mark'] != state(bpy.context.scene):
        area.tag_redraw()
    return busy


@timed("Home timer")
def _animate():
    found = places()
    if not found:
        return None
    return 1 / 40 if any(views.each(found, _step_on)) else 0.5


def _wake():
    if bpy.app.timers.is_registered(_animate):
        bpy.app.timers.unregister(_animate)
    bpy.app.timers.register(_animate, first_interval=0.01)


def build(k):
    """Put the example of a field into the scene and show it in the view that fits."""
    *_words, name, props, _then = start.CARDS[k]
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    start._call(name, props)
    desk.go(FIELDS[k][1])


def click(action, what):
    now['note'] = ""
    try:
        if action == 'BUILD' or action == 'CARD' and not now['mark'][0][what]:
            build(what)
        elif action == 'CARD':
            desk.go(FIELDS[what][1])
        elif action == 'VIEW':
            desk.go(what)
        elif action == 'LINK':
            start._call(*LINKS[what][2:])
    except RuntimeError as err:
        now['note'] = str(err).strip().split("\n")[0].removeprefix("Error: ")


class FlowHomeTree(bpy.types.NodeTree):
    """Where to begin, and every view at a glance"""
    bl_idname = EDITOR
    bl_label = "Sim Home"
    bl_icon = 'HOME'


class FLOW_OT_home(bpy.types.Operator):
    bl_idname = "flow_sim.home"
    bl_label = "Home"
    bl_description = "Where to begin, and every view at a glance"

    def execute(self, context):
        area = desk.place(context, EDITOR)
        if area is None:
            return {'CANCELLED'}
        views.enter(area)
        guide.turn(area, EDITOR)
        now['opened'] = now['clock']
        return {'FINISHED'}


class FLOW_OT_home_watch(bpy.types.Operator):
    """Follows the mouse over the home page"""
    bl_idname = "flow_sim.home_watch"
    bl_label = "Sim Home"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return bool(context.region and context.region.type == 'WINDOW' and space and space.type == 'NODE_EDITOR' and space.tree_type == EDITOR)

    def invoke(self, context, event):
        touch()
        with views.at(context.area):
            pen, x, y = _pens.get(context.region.as_pointer()), event.mouse_region_x, event.mouse_region_y
            found = pen.hit(x, y) if pen and not desk.covers(context.area, x, y) else None
            pick = found[4:6] if found else None
            if pick != now['pick']:
                now['pick'] = pick
                _wake()
            if event.type in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'TRACKPADPAN'}:
                move = 90 * context.preferences.system.ui_scale * (1 if event.type == 'WHEELDOWNMOUSE' else -1)
                now['goal'] += event.mouse_y - event.mouse_prev_y if event.type == 'TRACKPADPAN' else move
                _wake()
                return {'FINISHED'}
            if event.type == 'LEFTMOUSE' and pick:
                if event.ctrl and pick[0] in {'VIEW', 'CARD'}:
                    desk.pop_out(pick[1] if pick[0] == 'VIEW' else FIELDS[pick[1]][1])
                else:
                    click(*pick)
                context.area.tag_redraw()
                return {'FINISHED'}
            if event.type == 'RIGHTMOUSE':
                if pick and pick[0] == 'VIEW':
                    desk.pop_out(pick[1])
                return {'FINISHED'}
        return {'PASS_THROUGH'}


CLASSES = (FlowHomeTree, FLOW_OT_home, FLOW_OT_home_watch)
_handles, _keys = [], []


def begin():
    if not bpy.app.background:
        _handles.append(bpy.types.SpaceNodeEditor.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL'))
    keys = bpy.context.window_manager.keyconfigs.addon
    if keys:
        table = keys.keymaps.new(name="Node Editor", space_type='NODE_EDITOR')
        for kind, value in (('MOUSEMOVE', 'ANY'), ('LEFTMOUSE', 'PRESS'), ('RIGHTMOUSE', 'PRESS'), ('WHEELUPMOUSE', 'PRESS'), ('WHEELDOWNMOUSE', 'PRESS'), ('TRACKPADPAN', 'ANY')):
            _keys.append((table, table.keymap_items.new(FLOW_OT_home_watch.bl_idname, kind, value, any=True, head=True)))


def stop():
    if bpy.app.timers.is_registered(_animate):
        bpy.app.timers.unregister(_animate)
    for table, item in _keys:
        table.keymap_items.remove(item)
    _keys.clear()
    for handle in _handles:
        bpy.types.SpaceNodeEditor.draw_handler_remove(handle, 'WINDOW')
    _handles.clear()
    _pens.clear()
