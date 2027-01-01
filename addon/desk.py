# SPDX-License-Identifier: GPL-3.0-or-later
"""The sim views in windows of their own, with a menu at the left that leads to every view and opens more windows.

They are windows of Blender: same scene, same memory, and they are saved with the file. Blender's own bars are hidden in them.
"""
import math
import time
from types import SimpleNamespace

import bpy
from bpy.props import StringProperty

from . import canvas, clock, guide, holo, theme, theming, views
from .canvas import Canvas
from .guide import CYAN, ICE, INK, SOFT, WARM, WHITE, _mix
from .pace import timed, touch

FLAG, WIDE = 'simblend', 'simblend_menu'        # on the screen of a window: that it is one of ours, and whether its menu is wide (1) or narrow (0)
OPEN, THIN, ROOMY = 178, 54, 1080               # widths of the menu, and from which width of the view it is wide by itself
GREEN = (0.1, 0.65, 0.55)
ITEMS = (           # key, name, symbol, operator, what it is for, whether it lies in the group above it
    ('HOME', "Home", 'HOME', 'flow_sim.home', "Where to begin, and every view at a glance", False),
    ('NETWORK', "Network", 'LINKS', 'flow_sim.network', "All parts as nodes, and what connects them", False),
    ('SCHEMATIC', "Schematic", 'SHEET', 'flow_sim.schematic', "Draw circuits to scale, or as a diagram", True),
    ('BREADBOARD', "Breadboard", 'BOARD', 'flow_sim.bench', "Plug parts and boards together", True),
    ('OSCILLOSCOPE', "Oscilloscope", 'RIPPLE', 'flow_sim.scope_tab', "Signals as curves over time", True),
    ('PARTS_GUIDE', "Parts Guide", 'BOOK', 'flow_sim.guide', "What each part does and how to use it", True),
    ('CHEMISTRY', "Chemistry", 'CHEMICAL', 'flow_sim.chemistry', "Elements, chemicals and reactions", False),
    ('STRUCTURE', "Structure", 'BUILD', 'flow_sim.structure', "What beams and columns carry", False),
    ('MODULES', "Modules", 'PUZZLE', 'flow_sim.modules', "Ready-made and saved setups", False),
    ('CONFIG', "Sim Config", 'TUNE', 'flow_sim.extensions', "All settings, extensions and updates", False))
TOOLS = (('PLAY', "Play"), ('LIVE', "Live"), ('VIEW', "View Options"), ('THEME', "Theme"), ('NEW', "New Window"))

now = {'pick': None, 'where': None, 'fly': None, 'tick': 0.0, 'clock': 0.0}     # the mouse is over one menu at a time. where: the region of that one
_ease, _pens, _windows, _fitted = {}, {}, set(), set()


def editor_of(key):
    from . import bench_view, chem_view, extend_view, home, loads_view, modules_view, schematic_view
    return {'HOME': home.EDITOR, 'NETWORK': guide.nodes.TREE, 'SCHEMATIC': schematic_view.EDITOR, 'BREADBOARD': bench_view.EDITOR, 'OSCILLOSCOPE': guide.SCOPE, 'PARTS_GUIDE': guide.EDITOR,
            'CHEMISTRY': chem_view.EDITOR, 'STRUCTURE': loads_view.EDITOR, 'MODULES': modules_view.EDITOR, 'CONFIG': extend_view.EDITOR}[key]


def key_of(editor):
    return next((row[0] for row in ITEMS if editor_of(row[0]) == editor), None)


def inline():
    """Whether the views open in Blender's own editors instead, as tabs."""
    found = bpy.context.preferences.addons.get(__package__)
    return bpy.app.background or bool(found and found.preferences.inline)


# ---- windows

def framed(window):
    """Whether a window is one of ours. An editor that fills it has a screen of its own for that time."""
    return bool(window and window.screen and (window.screen.get(FLAG) or window.as_pointer() in _windows and window.parent))


def window_of(area):
    return next((w for w in bpy.context.window_manager.windows if area in w.screen.areas[:]), None)


def main_of(window):
    return window.parent or window


def open_window(editor=None):
    """A new sim window. Returns its editor, or None."""
    manager = bpy.context.window_manager
    source = bpy.context.window or manager.windows[0]
    before = {w.as_pointer() for w in manager.windows}
    with bpy.context.temp_override(window=main_of(source)):
        bpy.ops.wm.window_new()
    window = next((w for w in manager.windows if w.as_pointer() not in before), None)
    if window is None:
        return None
    _windows.intersection_update(before)
    _windows.add(window.as_pointer())
    window.screen[FLAG] = 1
    area = window.screen.areas[0]
    area.type = 'NODE_EDITOR'
    area.spaces.active.show_region_header = False
    guide.turn(area, editor or editor_of('HOME'))
    return area


def place(context, editor):
    """The node editor that a view opens in: the one that asks when it shows a view itself, else a sim window, which is made when there is none."""
    here = context.area if context.area and context.area.type == 'NODE_EDITOR' else None
    known, config = guide.own() | {guide.nodes.TREE}, editor_of('CONFIG')
    if inline() or editor == config:
        if here is None:
            here = next((a for a in context.screen.areas if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type in known), None)
        return here if here or bpy.app.background else open_window(editor)
    if here and (framed(context.window) or here.spaces.active.tree_type in (known | {guide.SCOPE}) - {config}):
        return here
    found = [a for w in context.window_manager.windows if framed(w) for a in w.screen.areas if a.type == 'NODE_EDITOR']
    return next((a for a in found if a.spaces.active.tree_type == editor), None) or max(found, key=lambda a: a.width * a.height, default=None) or open_window(editor)


def fit(area):
    """The first time that an editor of a sim window shows the network, show all of it, beside the menu."""
    window, key = window_of(area), area.spaces.active.as_pointer()
    if not framed(window) or key in _fitted:
        return
    _fitted.add(key)

    def run():
        if area in window.screen.areas[:] and area.type == 'NODE_EDITOR' and area.spaces.active.tree_type == guide.nodes.TREE:
            with bpy.context.temp_override(window=window, area=area, region=region_of(area)):
                bpy.ops.node.view_all()
                bpy.ops.view2d.zoom_out(zoomfacx=-0.08, zoomfacy=-0.08)
                bpy.ops.view2d.pan(deltax=-int(width(bpy.context) / 2), deltay=0)
    bpy.app.timers.register(run, first_interval=0.15)


def region_of(area):
    return next(r for r in area.regions if r.type == 'WINDOW')


def play():
    """Start or stop what runs."""
    bpy.ops.flow_sim.play()


def roll():
    """Start or stop the timeline, in the window that plays."""
    windows = bpy.context.window_manager.windows
    window = next((w for w in windows if w.screen.is_animation_playing), None) or main_of(bpy.context.window)
    with bpy.context.temp_override(window=window, screen=window.screen):
        bpy.ops.screen.animation_play()


def playing():
    return clock.playing()


# ---- where the menu is

def _menu(window, area):
    """(whether this view has the menu, whether it is wide)"""
    if area.type != 'NODE_EDITOR' or not framed(window) or key_of(area.spaces.active.tree_type) is None:
        return False, False
    ui, kept = bpy.context.preferences.system.ui_scale, window.screen.get(WIDE, -1)
    if area.width < 300 * ui:
        return False, False
    return True, bool(kept) if kept >= 0 and area.width > 560 * ui else area.width > ROOMY * ui


def width(context):
    """How much of the left side of a view the menu takes."""
    if not context.area or not context.window:
        return 0
    there, wide = _menu(context.window, context.area)
    return (OPEN if wide else THIN) * context.preferences.system.ui_scale if there else 0


def covers(area, x, y):
    """Whether the menu lies over this spot of the region of a view, or a list that it opened."""
    window = bpy.context.window
    if window is None or not framed(window):
        return False
    there, wide = _menu(window, area)
    return there and (x < (OPEN if wide else THIN) * bpy.context.preferences.system.ui_scale or bool(now['fly']) and now['where'] == region_of(area).as_pointer())


# ---- drawing

def _lit(what, region):
    return _ease.get(what, 0.0) if now['where'] == region.as_pointer() else 0.0


def _row(pen, x0, y0, x1, y1, icon, text, ui, lit, on, tone, out=None, child=False):
    """One line of the menu. In the narrow one only its symbol."""
    wide, middle = text is not None, (y0 + y1) / 2
    left, k = x0 + (26 if child and wide else 10) * ui, max(0.55 * lit, float(on))
    right, half = x1 - 10 * ui, (y1 - y0) / 2 - 1.5 * ui
    if k > 0.01:
        cut = min(8 * ui, half)
        pen.fan([(left, middle - half), (right - cut, middle - half), (right, middle - half + cut), (right, middle + half), (left, middle + half)], (*tone, 0.30 * k), low=(*tone, 0.12 * k))
    if on:
        pen.box(left, middle - half, left + 3 * ui, middle + half, (*tone, 1))
    size = min(15 * ui, 1.5 * half)
    ink = (*_mix(_mix(SOFT, INK, 0.55), _mix(tone, INK, 0.4), k), 1)
    if not wide:
        pen.icon(icon, (x0 + x1 - size) / 2, middle - size / 2, size, ink)
        return
    pen.icon(icon, left + 11 * ui, middle - size / 2, size, ink)
    letters = min(11.5 * ui, 1.35 * half)
    pen.text(left + (35 + 2 * lit) * ui, middle - letters * 0.36, pen.fit(text, letters, right - left - 52 * ui, 0, on), letters, (*_mix(SOFT, INK, 0.5 + 0.5 * k), 1), on)
    if out is not None and lit > 0.02:
        glow = _ease.get(out, 0.0)
        pen.icon('WINDOW', right - 21 * ui, middle - 5.5 * ui, 11 * ui, (*_mix(tone, INK, 0.2 + 0.6 * glow), min(lit * 1.2 + glow, 1.0)))


def lay(pen, region, editor, wide, ui):
    """Draw the menu at the left of a region."""
    from . import added
    high, across = region.height, (OPEN if wide else THIN) * ui
    lit = lambda *what: _lit(what, region)
    pen.fan([(0, 0), (across, 0), (across, high), (0, high)], (*WHITE, 0.97), low=(*_mix(ICE, WHITE, 0.3), 0.97))
    pen.line([(across, 0), (across, high)], (*CYAN, 0.5))
    pen.line([(across - 3 * ui, high * 0.3), (across - 3 * ui, high * 0.7)], (*CYAN, 0.25))
    tab = added.editors().get(editor)
    pages = [(p, p.title) for p in added.pages(tab)] if tab in {'NETWORK', 'SCHEMATIC', 'BREADBOARD', 'OSCILLOSCOPE'} else []     # the other ones have them in their own menu
    open_page = added.now['page'] if added.page(editor) else None
    many = len(ITEMS) + 0.7 * wide + len(pages) + (1.5 if wide else 1 + len(TOOLS))
    head = min(54 * ui, high * 0.13)
    each = min((high - head - 12 * ui) / many, 32 * ui)
    y, size = high - head, min(head * 0.5, 24 * ui)
    k = lit('FOLD', None)
    if k > 0.01:
        pen.box(6 * ui, y + 3 * ui, across - 6 * ui, high - 5 * ui, (*CYAN, 0.16 * k), 6 * ui)
    holo.cell(pen, (26 * ui if wide else across / 2), y + head * 0.5, size * 0.62, CYAN, 0.3 + 0.5 * k, now['clock'], 0.4)
    if wide:
        pen.text(47 * ui, y + head * 0.5 - 1 * ui, "SimBlend", 14 * ui, (*INK, 1), True)
        pen.text(47 * ui, y + head * 0.5 - 13 * ui, "SIM VIEW", 7 * ui, (*_mix(CYAN, INK, 0.35), 1), True, apart=1.6 * ui)
    pen.spot(0, y, across, high, 'FOLD', None)
    grouped = False
    for key, name, icon, _op, _about, child in ITEMS:
        if child and not grouped and wide:
            y -= 0.7 * each
            pen.text(18 * ui, y + 0.16 * each, "ELECTRIC", min(7.5 * ui, each * 0.4), (*_mix(CYAN, INK, 0.35), 1), True, apart=1.4 * ui)
        elif child != grouped and not wide:
            pen.line([(across * 0.3, y), (across * 0.7, y)], (*CYAN, 0.5))
        grouped = child
        on = editor == editor_of(key) and not (open_page and pages)
        _row(pen, 0, y - each, across, y, icon, name if wide else None, ui, max(lit('GO', key), lit('OUT', key)), on, CYAN, ('OUT', key), child)
        pen.spot(0, y - each, across, y, 'GO', key)
        if wide:
            pen.spot(across - 36 * ui, y - each, across - 8 * ui, y, 'OUT', key)
        y -= each
        if editor == editor_of(key):
            for one, title in pages:
                _row(pen, 0, y - each, across, y, 'NEXT', title if wide else None, ui, lit('PAGE', one.id), one.id == open_page, (0.5, 0.42, 0.95), None, True)
                pen.spot(0, y - each, across, y, 'PAGE', one.id)
                y -= each
    _tools(pen, across, each, wide, ui, lit)
    if not wide or now['pick'] and now['pick'][0] == 'TOOL':
        _tip(pen, region, across, ui)


def _tools(pen, across, each, wide, ui, lit):
    """The line at the bottom: playback, live, options of the view, theme, one more window."""
    net, runs = bpy.context.scene.flow_net, playing()
    n = len(TOOLS)
    low = 8 * ui
    if wide:
        pen.line([(14 * ui, low + 1.35 * each), (across - 14 * ui, low + 1.35 * each)], (*CYAN, 0.35))
    for k, (key, _name) in enumerate(TOOLS):
        icon = {'PLAY': 'PAUSE' if runs else 'PLAY', 'LIVE': 'POWER', 'VIEW': 'EYE', 'THEME': 'PALETTE', 'NEW': 'PLUS'}[key]
        on, glow = {'PLAY': runs, 'LIVE': net.live, 'THEME': now['fly'] == 'THEME'}.get(key, False), lit('TOOL', key)
        tone = GREEN if key in {'PLAY', 'LIVE'} else CYAN
        if wide:
            step = (across - 20 * ui) / n
            x0, y0, x1, y1 = 10 * ui + k * step + 2 * ui, low, 10 * ui + (k + 1) * step - 2 * ui, low + 1.15 * each
        else:
            x0, y0, x1, y1 = 9 * ui, low + (n - 1 - k) * each + 1.5 * ui, across - 9 * ui, low + (n - k) * each - 1.5 * ui
        full = max(float(on), 0.5 * glow)
        pen.box(x0, y0, x1, y1, (*_mix(WHITE, tone, 0.06 + 0.75 * full), 0.95), 5 * ui, (*tone, 0.35 + 0.6 * full))
        size = min(13 * ui, (y1 - y0) * 0.6)
        pen.icon(icon, (x0 + x1 - size) / 2, (y0 + y1 - size) / 2, size, (*(WHITE if on else _mix(INK, tone, 0.35)), 1))
        pen.spot(x0, y0, x1, y1, 'TOOL', key)


def _tip(pen, region, across, ui):
    """The name of what the mouse is on, where the menu itself does not say it."""
    pick = now['pick'] if now['where'] == region.as_pointer() and not now['fly'] else None
    spot = next((s for s in pen.spots if pick and s[4:6] == pick), None)
    if spot is None:
        return
    kind, key = pick
    more = ""
    if kind == 'FOLD':
        text = "Wide Menu"
    elif kind == 'TOOL':
        net = bpy.context.scene.flow_net
        text = {'PLAY': "Pause" if playing() else "Play", 'LIVE': "Live Is On" if net.live else "Live Is Off"}.get(key, dict(TOOLS)[key])
    elif kind == 'PAGE':
        from . import added
        text = added._pages[key].title
    else:
        row = next(r for r in ITEMS if r[0] == key)
        text, more = row[1], "Right click: in a new window"
    wide = max(pen.wide(text, 11.5 * ui, 0, True), pen.wide(more, 9.5 * ui) if more else 0) + 24 * ui
    tall = (40 if more else 26) * ui
    x, y = across + 8 * ui, min(max((spot[1] + spot[3] - tall) / 2, 4 * ui), region.height - tall - 4 * ui)
    pen.box(x, y, x + wide, y + tall, (*WHITE, 0.98), 5 * ui, (*CYAN, 0.9), (*ICE, 0.98))
    pen.text(x + 12 * ui, y + tall - 17 * ui, text, 11.5 * ui, (*INK, 1), True)
    if more:
        pen.text(x + 12 * ui, y + 9 * ui, more, 9.5 * ui, (*SOFT, 1))


def _themes(pen, real, region, across, ui):
    """The list of themes, each with its colors."""
    rows = theming.every()
    chosen = theming.chosen()
    buttons = [("Load a File", 'PLUS', 'LOAD'), ("Save as a File", 'COPY', 'SAVE'), *([("Remove", 'MINUS', 'REMOVE')] if chosen.startswith('FILE:') else [])]
    s = min(ui, (region.height - 16 * ui) / (78 + 46 * len(rows)))
    wide, tall, x = min(330 * s, region.width - across - 16 * ui), (78 + 46 * len(rows)) * s, across + 8 * ui
    y = 8 * ui
    lit = lambda *what: _lit(what, region)
    holo.panel(pen, x, y, x + wide, y + tall, CYAN, s)
    pen.text(x + 20 * s, y + tall - 26 * s, "Theme", 14 * s, (*INK, 1), True)
    high = y + tall - 38 * s
    for key, one in rows.items():
        on, glow = key == chosen, lit('PAINT', key)
        k = max(float(on), 0.5 * glow)
        if k > 0.01:
            pen.box(x + 10 * s, high - 43 * s, x + wide - 10 * s, high - 1 * s, (*CYAN, 0.20 * k), 6 * s, (*CYAN, 0.8 * k))
        real.box(x + 20 * s, high - 35 * s, x + 74 * s, high - 9 * s, (*one['paper'], 1), 5 * s, (*one['accent'], 1), (*one['panel'], 1))
        for n, name in enumerate(('ink', 'accent', 'warm')):
            real.circle(x + (34 + 13 * n) * s, high - 22 * s, 4.5 * s, (*one[name], 1))
        pen.text(x + 86 * s, high - 18 * s, pen.fit(one['name'], 11.5 * s, wide - 118 * s, 0, True), 11.5 * s, (*INK, 1), True)
        pen.text(x + 86 * s, high - 33 * s, pen.fit(one['about'] or "Your own", 9.5 * s, wide - 106 * s), 9.5 * s, (*_mix(SOFT, INK, 0.25), 1))
        if on:
            pen.icon('CHECK', x + wide - 32 * s, high - 20 * s, 11 * s, (*_mix(CYAN, INK, 0.3), 1))
        pen.spot(x + 10 * s, high - 44 * s, x + wide - 10 * s, high, 'PAINT', key)
        high -= 46 * s
    left = x + 20 * s
    for text, icon, key in buttons:
        left = guide._button(pen, left, y + 9 * s, text, icon, 'FILE', key, s * 0.9, WARM if key == 'REMOVE' else CYAN, False, lit('FILE', key)) + 8 * s


@timed("Menu")
def draw():
    context = bpy.context
    window, area, region = context.window, context.area, context.region
    there, wide = _menu(window, area) if window and area else (False, False)
    if not there:
        return
    ui = context.preferences.system.ui_scale
    pen = Canvas(ui)
    with views.at(area):
        lay(pen, region, context.space_data.tree_type, wide, ui)
    pen.draw(1.3)
    if now['fly'] == 'THEME' and now['where'] == region.as_pointer():
        front, real = Canvas(ui), Canvas(ui, real=True)
        _themes(front, real, region, width(context), ui)
        front.draw(1.3)
        real.draw(1.3)
        pen.spots += front.spots
    _pens[region.as_pointer()] = pen


# ---- the mouse

def _animate():
    at = time.perf_counter()
    seconds, now['tick'] = min(at - now['tick'], 0.1), at
    now['clock'] += seconds
    busy, near = False, 1 - math.exp(-seconds * 13)
    if now['pick']:
        _ease.setdefault(now['pick'], 0.0)
    for what, value in list(_ease.items()):
        goal = 1.0 if what == now['pick'] else 0.0
        value += (goal - value) * near
        if abs(goal - value) < 0.01:
            value = goal
        else:
            busy = True
        _ease[what] = value
        if not value and not goal:
            del _ease[what]
    if busy:
        _redraw()
    return 1 / 40 if busy else None


def _redraw(every=False):
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas if framed(window) else ():
            if area.type == 'NODE_EDITOR' and (every or region_of(area).as_pointer() == now['where']):
                area.tag_redraw()


def point(pick, where):
    if (pick, where) != (now['pick'], now['where']):
        if where != now['where']:
            _redraw()
            _ease.clear()
            now['fly'] = None
        now.update(pick=pick, where=where)
        _redraw()
        if not bpy.app.timers.is_registered(_animate):
            now['tick'] = time.perf_counter()
            bpy.app.timers.register(_animate, first_interval=0.01)


def _call(name, **props):
    space, _dot, op = name.partition(".")
    return getattr(getattr(bpy.ops, space), op)('INVOKE_DEFAULT', **props)


def go(key):
    """Show a view in the editor that is at work."""
    row = next(r for r in ITEMS if r[0] == key)
    _call(row[3])


def pop_out(key):
    """Show a view in a new window."""
    area = open_window(editor_of(key))
    if area:
        with bpy.context.temp_override(window=window_of(area), area=area, region=region_of(area)):
            views.enter(area)
            go(key)
    return area


def click(context, action, what, event=None):
    if action != 'PAINT':
        now['fly'] = None if action != 'TOOL' or what != 'THEME' or now['fly'] else 'THEME'
    if action == 'FOLD':
        _there, wide = _menu(context.window, context.area)
        context.window.screen[WIDE] = int(not wide)
    elif action == 'GO' and event and event.ctrl or action == 'OUT':
        pop_out(what)
    elif action == 'GO':
        go(what)
    elif action == 'PAGE':
        from . import added
        added.close() if added.now['page'] == what else added.open_(what)
    elif action == 'PAINT':
        theming.choose(what)
    elif action == 'FILE':
        _call({'LOAD': 'flow_sim.theme_load', 'SAVE': 'flow_sim.theme_save', 'REMOVE': 'flow_sim.theme_remove'}[what])
    elif what == 'PLAY':
        play()
    elif what == 'LIVE':
        net = context.scene.flow_net
        net.live = not net.live
    elif what == 'VIEW':
        bpy.ops.wm.call_panel(name="FLOW_PT_view", keep_open=True)
    elif what == 'NEW':
        open_window()
    _redraw(True)


class FLOW_OT_menu_watch(bpy.types.Operator):
    """Follows the mouse over the menu of a sim window, and ends when it leaves"""
    bl_idname = "flow_sim.menu_watch"
    bl_label = "Sim Menu"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return bool(context.region and context.region.type == 'WINDOW' and context.window and framed(context.window) and context.space_data and context.space_data.type == 'NODE_EDITOR')

    def invoke(self, context, event):
        self.area, self.region = context.area, context.region
        if not self._over(context, event):
            return {'PASS_THROUGH'}
        touch()
        self.modal(context, event)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _over(self, context, event):
        if self.area not in context.screen.areas[:] or self.area.type != 'NODE_EDITOR':
            return False
        x, y = event.mouse_x - self.region.x, event.mouse_y - self.region.y
        if not (0 <= x < self.region.width and 0 <= y < self.region.height) or any(
                r.type != 'WINDOW' and r.width > 1 and r.height > 1 and 0 <= event.mouse_x - r.x < r.width and 0 <= event.mouse_y - r.y < r.height for r in self.area.regions):
            return False
        return covers(self.area, x, y)

    def modal(self, context, event):
        if not self._over(context, event):
            point(None, now['where'])
            if not now['fly']:
                return {'FINISHED', 'PASS_THROUGH'}
            return {'PASS_THROUGH'}
        where = self.region.as_pointer()
        pen = _pens.get(where)
        found = pen.hit(event.mouse_x - self.region.x, event.mouse_y - self.region.y) if pen else None
        pick = found[4:6] if found else None
        point(pick, where)
        if event.value != 'PRESS' or event.type not in {'LEFTMOUSE', 'RIGHTMOUSE', 'ESC'}:
            return {'RUNNING_MODAL'} if event.type in {'MOUSEMOVE', 'LEFTMOUSE', 'RIGHTMOUSE', 'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'TRACKPADPAN'} else {'PASS_THROUGH'}
        if event.type == 'ESC' or pick is None:
            if event.type == 'ESC' and not now['fly']:
                return {'PASS_THROUGH'}
            now['fly'] = None
            self.area.tag_redraw()
            return {'RUNNING_MODAL'}
        views.enter(self.area)
        try:
            if event.type == 'RIGHTMOUSE':
                if pick[0] in {'GO', 'OUT'}:
                    click(context, 'OUT', pick[1])
            else:
                click(context, *pick, event)
        except (RuntimeError, theme.ThemeError) as err:
            self.report({'WARNING'}, str(err).strip().split("\n")[0].removeprefix("Error: "))
        return {'RUNNING_MODAL'}

    def cancel(self, _context):
        now.update(pick=None, fly=None)


class FLOW_OT_open_view(bpy.types.Operator):
    bl_idname = "flow_sim.open_view"
    bl_label = "Open Sim View"
    bl_description = "Open the sim views in a window of their own. You can move it to another screen, and open as many as you like"
    view: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, _context):
        return not bpy.app.background

    def execute(self, _context):
        return {'FINISHED'} if (pop_out(self.view) if self.view else open_window()) else {'CANCELLED'}


class FLOW_OT_header(bpy.types.Operator):
    bl_idname = "flow_sim.header"
    bl_label = "Blender's Bar"
    bl_description = "Show or hide the bar of Blender with its menus in this window"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        space = context.area.spaces.active
        space.show_region_header = not space.show_region_header
        return {'FINISHED'}


class FLOW_PT_view(bpy.types.Panel):
    bl_idname = "FLOW_PT_view"
    bl_label = "View Options"
    bl_space_type = 'NODE_EDITOR'
    bl_region_type = 'HEADER'
    bl_ui_units_x = 22

    def draw(self, context):
        layout = self.layout
        row = next((r for r in ITEMS if editor_of(r[0]) == context.space_data.tree_type), None)
        layout.label(text=row[1] if row else "View Options")
        col = layout.row()           # side by side, as in a header, for which they are made
        guide.options(col, context)
        if context.space_data.tree_type == guide.nodes.TREE:
            from . import draw_header
            draw_header(SimpleNamespace(layout=col), context)
        layout.separator()
        layout.operator("flow_sim.header", depress=context.area.spaces.active.show_region_header, icon='TOPBAR')
        layout.operator("screen.screen_full_area", text="Normal Size" if context.screen.show_fullscreen else "Fill Window", icon='FULLSCREEN_ENTER').use_hide_panels = False


CLASSES = (FLOW_OT_menu_watch, FLOW_OT_open_view, FLOW_OT_header, FLOW_PT_view)
_handles, _keys = [], []


def start():
    canvas.menu = width
    if not bpy.app.background:
        _handles.append(bpy.types.SpaceNodeEditor.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL'))
    keys = bpy.context.window_manager.keyconfigs.addon
    if keys:
        table = keys.keymaps.new(name="Node Editor", space_type='NODE_EDITOR')
        for kind, value in (('MOUSEMOVE', 'ANY'), ('LEFTMOUSE', 'PRESS'), ('LEFTMOUSE', 'DOUBLE_CLICK'), ('RIGHTMOUSE', 'PRESS'), ('WHEELUPMOUSE', 'PRESS'), ('WHEELDOWNMOUSE', 'PRESS')):
            _keys.append((table, table.keymap_items.new(FLOW_OT_menu_watch.bl_idname, kind, value, any=True, head=True)))


def stop():
    canvas.menu = None
    if bpy.app.timers.is_registered(_animate):
        bpy.app.timers.unregister(_animate)
    for table, item in _keys:
        table.keymap_items.remove(item)
    _keys.clear()
    for handle in _handles:
        bpy.types.SpaceNodeEditor.draw_handler_remove(handle, 'WINDOW')
    _handles.clear()
    for store in (_ease, _pens, _windows, _fitted):
        store.clear()
    now.update(pick=None, where=None, fly=None)
