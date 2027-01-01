# SPDX-License-Identifier: GPL-3.0-or-later
"""What an empty Network shows: how a simulation comes about, and examples of each field to begin with."""
import math
import time

import bpy

from . import desk, guide, holo, scenery, theme, views
from .canvas import Canvas, margins
from .guide import CYAN, INK, SOFT, WARM, _mix, _smooth
from .pace import timed, touch

CARDS = (           # (name, what it shows, symbol, color, operator, its settings, the tab that opens then)
    ("Electricity", "A solar panel charges a battery that runs a motor and a light", 'VOLTS', (0.95, 0.62, 0.1), 'flow_sim.example', {'kind': 'SOLAR POWER'}, None),
    ("Fluids", "A pump lifts water into a high tank", 'FLOW', (0.12, 0.58, 0.95), 'flow_sim.example', {'kind': 'WATER'}, None),
    ("Chemistry", "An acid and a base mix in a pipe and turn into salt water", 'CHEMICAL', (0.5, 0.42, 0.95), 'flow_sim.example', {'kind': 'CHEMICALS'}, None),
    ("Structure", "A steel frame carries a concrete floor and a machine", 'BUILD', (0.42, 0.5, 0.62), 'flow_sim.load_example', {'kind': 'FRAME'}, 'flow_sim.structure'))
MORE = (("Add a Part", 'PLUS', 'wm.call_menu', {'name': 'NODE_MT_add'}), ("Use Selected Meshes", 'CHECK', 'wm.call_menu', {'name': 'FLOW_MT_selected'}),
        ("More Ready-Made", 'PUZZLE', 'flow_sim.modules', {}), ("How It Works", 'BOOK', 'flow_sim.extensions', {'page': '@SIM'}))

now = views.Own({'pick': None, 'opened': -9.0, 'clock': 0.0, 'tick': 0.0, 'seen': 0.0, 'note': ""}, fresh={'pick', 'note'})
_ease, _canvas = views.Own({}, None), {}


def _lit(what):
    return _ease.get(what, 0.0)


def shown(context):
    """Whether this editor shows the start page: an empty Network, without a page of an extension over it."""
    from . import added
    space = context.space_data
    tree = context.scene.flow_net.tree
    return bool(space and space.type == 'NODE_EDITOR' and space.tree_type == guide.nodes.TREE and tree and not tree.nodes and added.page(guide.nodes.TREE) is None)


def lay(pen, room, ui):
    """Draw it into a room."""
    x0, y0, x1, y1 = room
    wide, high = x1 - x0, y1 - y0
    many = 4 if wide > 620 * ui else 2 if wide > 330 * ui else 1
    rows = math.ceil(len(CARDS) / many)
    s = ui * min(max(min(high / ((150 + 168 * rows) * ui), wide / (1000 * ui) if many == 4 else 9), 0.55), 1.25)
    gap, tall, each = 18 * s, 150 * s, min((wide - 60 * s - 18 * s * (many - 1)) / many, 250 * s)
    whole = 62 * s + rows * (tall + gap) + 40 * s
    cx, top = (x0 + x1) / 2, min((y0 + y1) / 2 + whole / 2, y1 - 8 * s)
    if each < 90 * s:
        return
    light = scenery.wanted() or theme.now['paint'].dark         # Blender's own dark grid may be behind it
    title, line = "What do you want to simulate?", now['note'] or "Pick an example. It is built in the 3D view, and you can change every part of it"
    pen.text(cx - pen.wide(title, 20 * s, 0, True) / 2, top - 22 * s, title, 20 * s, (*(INK if light else (0.94, 0.97, 1.0)), 1), True)
    line = pen.fit(line, 11.5 * s, wide - 40 * s)
    pen.text(cx - pen.wide(line, 11.5 * s) / 2, top - 44 * s, line, 11.5 * s, (*(WARM if now['note'] else _mix(SOFT, INK, 0.35) if light else (0.75, 0.8, 0.86)), 1))
    left, y = cx - (many * each + (many - 1) * gap) / 2, top - 62 * s
    age = now['clock'] - now['opened']
    for k, (name, text, icon, tone, *_rest) in enumerate(CARDS):
        a, b, lit = left + (k % many) * (each + gap), y - (k // many) * (tall + gap), _lit(('CARD', k))
        pen.fade = _smooth((age - 0.07 * k) / 0.35)
        holo.card(pen, a, b - tall, a + each, b, tone, s, lit, now['clock'])
        holo.cell(pen, a + 36 * s, b - 38 * s, 23 * s, tone, 0.15 + 0.6 * lit, now['clock'], 0.28)
        pen.icon(icon, a + 26 * s, b - 48 * s, 20 * s, (*_mix(INK, tone, 0.5), 1))
        pen.text(a + 68 * s, b - 42 * s, pen.fit(name, 14 * s, each - 80 * s, 0, True), 14 * s, (*INK, 1), True)
        pen.paragraph(a + 18 * s, b - 70 * s, each - 36 * s, text, 10.5 * s, (*_mix(SOFT, INK, 0.3), 1))
        pen.text(a + 18 * s, b - tall + 18 * s, "Build It", 11 * s, (*_mix(tone, INK, 0.45), 1), True)
        pen.icon('NEXT', a + (26 + 5 * lit) * s + pen.wide("Build It", 11 * s, 0, True), b - tall + 17.5 * s, 8.5 * s, (*_mix(tone, INK, 0.3), 1))
        pen.spot(a, b - tall, a + each, b, 'CARD', k)
    pen.fade = 1.0
    y -= rows * (tall + gap)
    longs = [pen.wide(t[0], 11.5 * s, 0, True) + 50 * s for t in MORE]
    small = s * min((wide - 24 * s) / sum(longs), 1.0)
    x = cx - sum(longs) * small / s / 2
    for k, (text, icon, *_rest) in enumerate(MORE):
        guide._button(pen, x, y - 26 * small, text, icon, 'MORE', k, small, CYAN, False, _lit(('MORE', k)))
        x += longs[k] * small / s


@timed("Network")
@views.here
def draw():
    context = bpy.context
    if context.space_data.tree_type != guide.nodes.TREE or not shown(context):
        return
    at = time.perf_counter()
    if at - now['seen'] > 2.0 and now['clock'] - now['opened'] > 2.0:
        now['opened'] = now['clock']
    now['seen'] = at
    if not bpy.app.timers.is_registered(_animate):
        now['tick'] = at
        bpy.app.timers.register(_animate, first_interval=0.02)
    ui, pen = context.preferences.system.ui_scale, Canvas(context.preferences.system.ui_scale)
    lay(pen, margins(context), ui)
    pen.draw(1.3)
    _canvas[context.region.as_pointer()] = pen


def places():
    return [(w, a) for w in bpy.context.window_manager.windows for a in w.screen.areas if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type == guide.nodes.TREE]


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
    return busy or now['clock'] - now['opened'] < 1.0


def _step_on(area):
    at = time.perf_counter()
    seconds, now['tick'] = min(at - now['tick'], 0.1), at
    busy = step(seconds)
    if busy:
        area.tag_redraw()
        now['seen'] = at
    return busy


def _animate():
    tree = bpy.context.scene.flow_net.tree
    found = places()
    if not found or tree is None or tree.nodes:
        return None
    if any(views.each(found, _step_on)):
        return 1 / 40
    return None         # the mouse starts it again


def _call(name, props):
    space, _dot, op = name.partition(".")
    return getattr(getattr(bpy.ops, space), op)('INVOKE_DEFAULT', True, **props) if name != 'wm.call_menu' else bpy.ops.wm.call_menu(**props)


def click(action, what):
    now['note'] = ""
    try:
        if action == 'CARD':
            *_words, name, props, then = CARDS[what]
            if bpy.context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            _call(name, props)
            if then:
                _call(then, {})
            guide.nodes.show_all(bpy.context, wait=0.7)      # again once the new nodes know their size
        elif action == 'MORE':
            _call(*MORE[what][2:])
    except RuntimeError as err:
        now['note'] = str(err).strip().split("\n")[0].removeprefix("Error: ")


class FLOW_OT_start_watch(bpy.types.Operator):
    """Follows the mouse over the start page of an empty Network, and ends when it leaves"""
    bl_idname = "flow_sim.start_watch"
    bl_label = "Start Page"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return bool(context.region and context.region.type == 'WINDOW' and context.scene and shown(context))

    def invoke(self, context, event):
        touch()
        with views.at(context.area):
            pen = _canvas.get(context.region.as_pointer())
            found = pen.hit(event.mouse_region_x, event.mouse_region_y) if pen and not desk.covers(context.area, event.mouse_region_x, event.mouse_region_y) else None
            pick = found[4:6] if found else None
            if pick != now['pick']:
                now['pick'] = pick
                context.area.tag_redraw()
                if not bpy.app.timers.is_registered(_animate):
                    now['tick'] = time.perf_counter()
                    bpy.app.timers.register(_animate, first_interval=0.01)
            if event.type == 'LEFTMOUSE' and pick:
                click(*pick)
                return {'FINISHED'}
        return {'PASS_THROUGH'}


CLASSES = (FLOW_OT_start_watch,)
_handles, _keys = [], []


def start():
    if not bpy.app.background:
        _handles.append(bpy.types.SpaceNodeEditor.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL'))
    keys = bpy.context.window_manager.keyconfigs.addon
    if keys:
        table = keys.keymaps.new(name="Node Editor", space_type='NODE_EDITOR')
        for kind, value in (('MOUSEMOVE', 'ANY'), ('LEFTMOUSE', 'PRESS')):
            _keys.append((table, table.keymap_items.new(FLOW_OT_start_watch.bl_idname, kind, value, head=True)))


def stop():
    if bpy.app.timers.is_registered(_animate):
        bpy.app.timers.unregister(_animate)
    for table, item in _keys:
        table.keymap_items.remove(item)
    _keys.clear()
    for handle in _handles:
        bpy.types.SpaceNodeEditor.draw_handler_remove(handle, 'WINDOW')
    _handles.clear()
    _canvas.clear()
