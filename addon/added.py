# SPDX-License-Identifier: GPL-3.0-or-later
"""Pages and panels that extensions add to the tabs. api.py has the functions for it, and API.md describes them.

An added page takes the place of the content of its tab. Tabs with a menu at the left keep it and list the page there. In the others,
and in narrow views, its button is in the header. Panels stand on a page of the tab itself, beside its own.
"""
import math
import time
import traceback

import bpy

from . import extend, guide, views
from .canvas import ICONS, Canvas, margins
from .forms import Form, scroll_bar
from .guide import CYAN, INK, SOFT, WARM, _mix, _smooth
from .pace import timed, touch

TABS = {'NETWORK': "Network", 'SCHEMATIC': "Schematic", 'BREADBOARD': "Breadboard", 'OSCILLOSCOPE': "Oscilloscope", 'PARTS_GUIDE': "Parts Guide", 'CHEMISTRY': "Chemistry",
        'STRUCTURE': "Structure", 'MODULES': "Modules"}
PLACES = {('STRUCTURE', 'EDIT'), ('STRUCTURE', 'SETUP'), ('CHEMISTRY', 'PART')}
MARK = "EXT:"                       # begins the key of settings that belong to an extension
VIOLET = (0.5, 0.42, 0.95)
_pages, _panels, _said = {}, {}, set()      # {"extension:name": Page}, {(tab, place): [(extension, func, own)]}
now = views.Own({'page': None, 'pick': None, 'hold': None, 'scroll': 0.0, 'goal': 0.0, 'most': 0.0, 'clock': 0.0, 'tick': 0.0, 'opened': 0.0, 'left': 0.0, 'first': 0, 'foot': 0.0, 'turn': 90.0,
                 'mark': None, 'looked': 0.0, 'note': ("", False, -99.0)}, fresh={'pick', 'hold', 'note'})
_ease, _canvas, _owns = views.Own({}, None), {}, {}


class Page:
    def __init__(self, key, tab, name, title, rows, line, icon, buttons, click):
        self.key, self.tab, self.name, self.title = key, tab, name, title
        self.rows, self.line, self.icon, self.buttons, self.click = rows, line, icon if icon in ICONS else 'PUZZLE', buttons, click

    @property
    def id(self):
        return f"{self.key}:{self.name}"


# ---- what extensions add

def _text(what, value, most):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} has to be text")
    return " ".join(value.split())[:most]


def add_page(key, tab, name, title, rows, line="", icon='PUZZLE', buttons=None, click=None, own=None):
    if tab not in TABS:
        raise ValueError(f"There is no tab {tab!r}. Choose one of {', '.join(TABS)}")
    if not callable(rows):
        raise ValueError("rows has to be a function")
    key, name = _text("key", key, 40), _text("name", name, 40)
    page = Page(key, tab, name, _text("title", title, 40), rows, line, icon, buttons, click)
    _pages[page.id] = page
    if own:
        _owns[key] = own
    redraw()
    return page.id


def add_panel(key, tab, place, rows, click=None, own=None):
    if (tab, place) not in PLACES:
        raise ValueError(f"There are panels only at {', '.join(' '.join(p) for p in sorted(PLACES))}")
    if not callable(rows):
        raise ValueError("rows has to be a function")
    _panels.setdefault((tab, place), []).append((_text("key", key, 40), rows, click))
    if own:
        _owns[key] = own
    redraw()


def drop(key):
    """Take out all that an extension added."""
    for name in [n for n, p in _pages.items() if p.key == key]:
        del _pages[name]
    for place in list(_panels):
        _panels[place] = [p for p in _panels[place] if p[0] != key]
    _owns.pop(key, None)
    _said.difference_update({s for s in _said if s[0] == key})
    redraw()


def pages(tab):
    return [p for p in _pages.values() if p.tab == tab]


def editors():
    """{editor: tab}"""
    from . import bench_view, chem_view, loads_view, modules_view, schematic_view
    return {schematic_view.EDITOR: 'SCHEMATIC', guide.nodes.TREE: 'NETWORK', bench_view.EDITOR: 'BREADBOARD', guide.SCOPE: 'OSCILLOSCOPE', guide.EDITOR: 'PARTS_GUIDE', chem_view.EDITOR: 'CHEMISTRY',
            loads_view.EDITOR: 'STRUCTURE', modules_view.EDITOR: 'MODULES'}


def page(editor):
    """The page that covers this tab in the view at work, or None."""
    found = _pages.get(now['page']) if now['page'] else None
    return found if found and editors().get(editor) == found.tab else None


def _failed(key, where):
    """An extension made a mistake. It is told once, and SimBlend goes on."""
    whole = traceback.format_exc()
    if (key, where, whole) not in _said:
        _said.add((key, where, whole))
        print(f"The extension {key} made a mistake in {where}:\n{whole}")
    return whole.strip().split("\n")[-1][:300]


def own(key):
    """The settings behind a key that begins with MARK: EXT:extension or EXT:extension:name."""
    key, _colon, name = key[len(MARK):].partition(":")
    try:
        return _owns[key](name) if name and key in _owns else extend.settings(key)
    except Exception:       # noqa: BLE001
        _failed(key, "own")
        return None


def changed(key):
    """A setting of an extension is different now. What belongs to the scene can be undone, the rest is kept in the preferences."""
    group = own(key)
    if group is not None and isinstance(group.id_data, bpy.types.ID):
        bpy.ops.ed.undo_push(message="Change a Setting")
    else:
        extend.save()
    redraw()


def _row(key, one, where):
    """A line as the extension gave it, for forms.py."""
    kind = one[0]
    if kind in {'SET', 'SLIDE', 'FIELD'}:       # (kind, setting, name for own(), label, note)
        mark = MARK + key + (f":{one[2]}" if len(one) > 2 and one[2] else "")
        return (kind, one[1], mark, *one[3:])
    if kind == 'DO':
        return 'ACT', [(text, icon if icon in ICONS else 'NEXT', 'ADDED_DO', (key, where, what)) for text, icon, what in one[1]]
    if kind == 'CHOICE':
        return 'CHIPS', one[1], [(text, bool(on), 'ADDED_DO', (key, where, what)) for text, on, what in one[2]]
    if kind == 'ITEM':                          # (kind, title, note, value, what)
        return 'ITEM', one[1], one[2], one[3], (key, where, one[4]) if len(one) > 4 and one[4] is not None else None
    if kind in {'TEXT', 'GOOD', 'WARN', 'FACT', 'BUTTON', 'BIG', 'SHARE'}:
        return tuple(one)
    raise ValueError(f"There is no line of the kind {kind!r}")


def _plans(key, func, where, color, title):
    """[(title, small title, icon, color, lines)] of what func(context) gives."""
    out = []
    try:
        for one in func(bpy.context) or ():
            if one[0] == 'TITLE':
                out.append((str(one[1]), one[3] if len(one) > 3 else "", one[2] if len(one) > 2 and one[2] in ICONS else 'TUNE', color, []))
            else:
                if not out:
                    out.append((title, "", 'TUNE', color, []))
                out[-1][4].append(_row(key, one, where))
    except Exception:       # noqa: BLE001  whatever it does wrong, the tab stays usable
        return [("This extension made a mistake", "異常", 'WARNING', WARM, [('WARN', _failed(key, where)), ('TEXT', "The whole error is in Blender's console.")])]
    return [p for p in out if p[4]]


def panels(tab, place, color=VIOLET):
    """The panels that extensions add to a page of a tab."""
    return [plan for k, (key, rows, _click) in enumerate(_panels.get((tab, place), ())) for plan in _plans(key, rows, f"{tab}/{place}/{k}", color, key)]


# ---- how a tab shows them

def strip(pen, x0, y0, x1, ui, tab, lit):
    """The added pages at the foot of the menu of a tab. Returns where the rest of the menu ends."""
    every = pages(tab)
    now['foot'] = 0.0
    if not every:
        return y0
    high = bpy.context.region.height if bpy.context.region else 900 * ui
    a, c, each, open_ = x0 + 14 * ui, x1 - 14 * ui, (31 if high > 480 * ui else 27) * ui, now['page']
    fit = min(max(int((0.4 * high - 30 * ui) / each), 1), len(every))        # the rest of the menu needs room too
    now['first'] = min(max(now['first'], 0), len(every) - fit)
    rows = every[now['first']:now['first'] + fit]
    top = y0 + 12 * ui + each * fit
    pen.text(a, top + 7 * ui, "EXTENSIONS", 8 * ui, (*_mix(VIOLET, INK, 0.3), 1), True, apart=1.2 * ui)
    end = c
    if fit < len(every):
        now['foot'] = top + 18 * ui
        for sign, icon, x, more in ((1, 'DOWN', c - 20 * ui, now['first'] + fit < len(every)), (-1, 'UP', c - 42 * ui, now['first'] > 0)):
            glow = lit(('ADDED_ROW', sign)) if more else 0.0
            pen.box(x, top + 1 * ui, x + 19 * ui, top + 19 * ui, (*VIOLET, 0.12 + 0.2 * glow if more else 0.05), 9 * ui)
            _arrow(pen, x + 9.5 * ui, top + 10 * ui, sign, ui, (*_mix(VIOLET, INK, 0.4), 1.0 if more else 0.3))
            if more:
                pen.spot(x, top, x + 20 * ui, top + 20 * ui, 'ADDED_ROW', sign)
        text = f"{now['first'] + 1}-{now['first'] + fit} of {len(every)}" if fit > 1 else f"{now['first'] + 1} of {len(every)}"
        end = c - 50 * ui - pen.wide(text, 8.5 * ui)
        pen.text(end, top + 7 * ui, text, 8.5 * ui, (*SOFT, 1))
        end -= 8 * ui
    if end > a + 92 * ui:
        pen.line([(a + 88 * ui, top + 10 * ui), (end, top + 10 * ui)], (*VIOLET, 0.3))
    for k, one in enumerate(rows):
        high = top - k * each
        low, on, glow = high - each + 4 * ui, one.id == open_, lit(('ADDED', one.id))
        g = max(0.6 * glow, 1.0 if on else 0.0)
        if g > 0.01:
            pen.fan([(a, low), (c - 9 * ui, low), (c, (low + high) / 2), (c - 9 * ui, high), (a, high)], (*VIOLET, 0.26 * g), low=(*VIOLET, 0.1 * g))
        pen.box(a, low, a + (3 + 2 * g) * ui, high, (*VIOLET, 0.55 + 0.45 * g))
        middle = (low + high) / 2 - 4 * ui
        pen.icon(one.icon, a + 13 * ui, middle - 2 * ui, 12 * ui, (*_mix(VIOLET, INK, 0.4), 1))
        pen.text(a + (34 + 3 * glow) * ui, middle, pen.fit(one.title, 11.5 * ui, c - a - 48 * ui, 0, True), 11.5 * ui, (*_mix(SOFT, INK, 0.5 + 0.5 * g), 1), True)
        pen.spot(a, low, c, high, 'ADDED', one.id)
    return top + 18 * ui


def _arrow(pen, x, y, down, ui, color):
    pen.line([(x - 4 * ui, y + 2 * ui * down), (x, y - 2 * ui * down), (x + 4 * ui, y + 2 * ui * down)], color)


def reel(pen, state, x1, low, top, tall, ui):
    """How far the menu of a tab is scrolled, when it is taller than its room. Shows that there is more."""
    most = max(tall - (top - low), 0.0)
    state['rail_most'], now['turn'] = most if most > 1 else 0.0, max(top - low - 30 * ui, 14 * ui)
    state['rail'] = min(max(state['rail'], 0.0), state['rail_most'])
    if most > 1:
        room = top - low
        size = room * room / tall
        high = top - (room - size) * state['rail'] / most
        pen.box(x1 - 8 * ui, high - size, x1 - 5 * ui, high, (*CYAN, 0.6), 1.5 * ui)
        more(pen, x1, low, state['rail'] < most - 1, ui)
    return state['rail']


def more(pen, x1, low, below, ui):
    """An arrow at the foot of a menu that goes on below."""
    if below:
        pen.circle(x1 - 22 * ui, low + 9 * ui, 8 * ui, (1, 1, 1, 0.9), 20)
        _arrow(pen, x1 - 22 * ui, low + 9 * ui, 1, ui, (*_mix(CYAN, INK, 0.35), 1))


def roll(state, spot, move):
    """The wheel over the menu of a tab. Returns whether the menu took it."""
    if spot[0] >= state['side']:
        return False
    if spot[1] < now['foot']:
        now['first'] += 1 if move > 0 else -1
    elif state.get('rail_most'):
        turn = now['turn']          # no row is jumped over in a very low view
        state['rail'] = min(max(state['rail'] + min(max(move, -turn), turn), 0.0), state['rail_most'])
    else:
        return False
    return True


def header(layout, context):
    """Buttons for the pages of a tab that has no menu, or no room for one."""
    ui = context.preferences.system.ui_scale
    tab = editors().get(context.space_data.tree_type)
    rows = pages(tab)
    least = {'STRUCTURE': 720, 'CHEMISTRY': 760, 'MODULES': 440, 'PARTS_GUIDE': 440}.get(tab)
    if not rows or least and context.area.width > least * ui:
        return
    with views.at(context.area):
        open_ = now['page']
    line = layout.row(align=True)
    for one in rows[:2]:
        line.operator("flow_sim.added", text=one.title, icon='PLUGIN', depress=one.id == open_).page = one.id
    if len(rows) > 2:
        line.menu("FLOW_MT_added", text="", icon='DOWNARROW_HLT')


def redraw():
    for _window, area in places():
        area.tag_redraw()


def places():
    """Where a page is open, or can be."""
    known = editors()
    return [(w, a) for w in bpy.context.window_manager.windows for a in w.screen.areas if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type in known]


def say(text, bad=False):
    now['note'] = str(text), bad, now['clock']
    redraw()


form = Form('ADDED', _ease, lambda key: own(key), lambda: redraw(), say)


def _lit(what):
    return _ease.get(what, 0.0)


def _call(value):
    return value(bpy.context) if callable(value) else value


def _head(one):
    """(line below the title, [(text, icon, what, strong)])"""
    try:
        return str(_call(one.line) or ""), [(str(b[0]), b[1] if b[1] in ICONS else 'NEXT', b[2], len(b) > 3 and bool(b[3])) for b in _call(one.buttons) or ()]
    except Exception:       # noqa: BLE001
        _failed(one.key, "line or buttons")
        return "", []


def _mark(line, plans):
    """What a page shows right now."""
    from . import config_pages
    return line, tuple(config_pages.digest(plans))


def paint(back, room, ui, region, rail):
    """Draw the open page into the room beside the menu. back is what the tab drew so far, its backdrop."""
    one = _pages[now['page']]
    if not bpy.app.timers.is_registered(_animate):
        now['tick'] = time.perf_counter()
        bpy.app.timers.register(_animate, first_interval=0.02)
    body, front, pen = Canvas(ui), Canvas(ui), Canvas(ui)
    x0, y0, x1, y1 = room
    now['left'] = x0 if rail else -1.0
    edge, bar = min(max((x1 - x0) * 0.04, 24 * ui), 90 * ui), y1 - 58 * ui
    pen.fan([(x0, bar), (x1, bar), (x1, y1), (x0, y1)], (1, 1, 1, 0.9), low=(1, 1, 1, 0.82))
    pen.line([(x0 + edge, bar), (x1 - edge, bar)], (*VIOLET, 0.5))
    line, buttons = _head(one)
    buttons = [(text, icon, 'ADDED_DO', (one.key, one.id, what), strong) for text, icon, what, strong in buttons]
    if not rail:
        buttons.insert(0, (f"Back to {TABS[one.tab]}", 'BACK', 'CLOSE', "", False))
    total = sum(pen.wide(t[0], 11.5 * ui, 0, True) + 50 * ui for t in buttons)
    small = min((x1 - x0 - 2 * edge) * 0.72 / max(total, 1), 1.0) * ui
    x = x1 - edge - total * small / ui + 10 * small
    space = x - x0 - edge - 20 * ui
    text, bad, at = now['note']
    noted = bool(text) and now['clock'] - at < 8
    if space > 60 * ui:
        pen.text(x0 + edge, y1 - 27 * ui, pen.fit(one.title, 16 * ui, space, 0, True), 16 * ui, (*INK, 1), True)
        pen.text(x0 + edge, y1 - 46 * ui, pen.fit(text if noted else line, 10.5 * ui, space), 10.5 * ui, (*((WARM if bad else _mix(CYAN, INK, 0.4)) if noted else SOFT), 1), noted)
    for text, icon, action, what, strong in buttons:
        x = guide._button(pen, x, y1 - 29 * ui - 12 * small, text, icon, action, what, small, VIOLET, strong, _lit((action, what))) + 10 * small
    plans = _plans(one.key, one.rows, one.id, VIOLET, one.title)
    now['mark'] = _mark(line, plans)
    grow = ui * min(max(min((bar - y0) / (560 * ui), (x1 - x0) / (1150 * ui)), 1.0), 1.4)
    gap, low, high = 16 * grow, y0 + 4 * grow, bar - 14 * grow
    count = max(min(max(int((x1 - x0 - 2 * edge) / (300 * grow)), 1), 3, len(plans)), 1)
    wide = min((x1 - x0 - 2 * edge - gap * (count - 1)) / count, 460 * grow)
    rows = form.panels(front, plans, MARK + one.key, wide, grow, region, (low, high))
    tall = guide.columns(body, front, rows, x0 + edge, wide, gap, count, low, high, now['clock'] - now['opened'], now['scroll'], grow)
    now['most'] = max(tall + 24 * grow - (high - low), 0.0)
    scroll_bar(now, pen, x1, low, high, ui)
    box = x0, y0, x1, bar
    front.cut(box)
    back.draw(1.0)
    body.draw(1.2, clip=box)
    front.draw(1.4, clip=box)
    pen.draw(1.4)
    pen.spots = front.spots + pen.spots
    _canvas[region.as_pointer()] = pen


@timed("Extension page")
@views.here
def cover(editor):
    """Draw the open page over a whole tab that has no menu. Returns whether there is one."""
    if page(editor) is None:
        return False
    context = bpy.context
    ui, region, back = context.preferences.system.ui_scale, context.region, Canvas(context.preferences.system.ui_scale)
    guide.backdrop(back, 0, 0, region.width, region.height, now['clock'])
    paint(back, margins(context), ui, region, False)
    return True


@views.here
def _draw_network():
    if bpy.context.space_data.tree_type == guide.nodes.TREE:
        cover(guide.nodes.TREE)


# ---- movement

def step(seconds):
    now['clock'] += seconds
    busy, near = False, 1 - math.exp(-seconds * 11)
    if now['pick']:
        _ease.setdefault(now['pick'], 0.0)
    for what, value in list(_ease.items()):
        stays = what[0] == 'AT'
        goal = form.goal(what) if stays else 1.0 if what == now['pick'] else 0.0
        value += (goal - value) * near
        if abs(goal - value) < 0.004:
            value = goal
        else:
            busy = True
        _ease[what] = value
        if not value and not goal and not stays:
            del _ease[what]
    now['goal'] = min(max(now['goal'], 0.0), now['most'])
    move = now['goal'] - now['scroll']
    now['scroll'] = now['goal'] if abs(move) < 0.5 else now['scroll'] + move * (1 - math.exp(-seconds * 16))
    return busy or abs(move) >= 0.5 or now['clock'] - now['opened'] < 1.2 or bool(now['note'][0]) and now['clock'] - now['note'][2] < 9


@timed("Extension page timer")
def _animate():
    if not now_open():
        return None
    return 1 / 40 if any(views.each(places(), _step_on)) else 0.25


def now_open():
    return any(d['page'] for d in now.kept.values())


def _step_on(area):
    at = time.perf_counter()
    seconds, now['tick'] = min(at - now['tick'], 0.1), at
    one = page(area.spaces.active.tree_type)
    if one is None:
        return False
    busy = step(seconds)
    if not busy and at - now['looked'] > 0.5:       # what it tells can change by itself
        now['looked'] = at
        if _mark(_head(one)[0], _plans(one.key, one.rows, one.id, VIOLET, one.title)) != now['mark']:
            area.tag_redraw()
    if busy:
        area.tag_redraw()
    return busy


# ---- opening, closing and the mouse

def open_(name):
    one = _pages.get(name)
    if one is None:
        return False
    form.leave()
    now.update(page=name, scroll=0.0, goal=0.0, pick=None, hold=None, note=("", False, -99.0), opened=now['clock'], tick=time.perf_counter(), mark=None)
    redraw()
    return True


def close():
    if now['page']:
        form.leave()
        now.update(page=None, pick=None, hold=None)
        redraw()


def show(context, name):
    """Open a page in its tab, in this editor or the first one that fits."""
    one = _pages.get(name)
    known = {editor: tab for editor, tab in editors().items()}
    area = context.area if context.area and context.area.type == 'NODE_EDITOR' else next(
        (a for a in context.screen.areas if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type in known), None)
    if one is None or area is None:
        return False
    views.enter(area)
    if known.get(area.spaces.active.tree_type) != one.tab:
        guide.turn(area, next(editor for editor, tab in known.items() if tab == one.tab))
    return open_(name)


def click(context, action, what, tell=None):
    """What a button of a page or a panel does. tell(text, bad): how the tab talks to the user. Returns whether it was one of them."""
    tell = tell or say
    if action == 'ADDED':
        open_(what)
    elif action == 'ADDED_ROW':
        now['first'] += what
    elif action == 'CLOSE':
        close()
    elif action == 'ADDED_DO':
        key, where, do = what
        func = _pages[where].click if where in _pages else next((c for k, (e, _r, c) in enumerate(_panels.get(tuple(where.split("/")[:2]), ()))
                                                               if e == key and where.endswith(f"/{k}")), None)
        try:
            said = func(context, do) if func else None
        except Exception:       # noqa: BLE001
            tell(_failed(key, where), True)
        else:
            if said:
                tell(*(said if isinstance(said, tuple) else (said, False)))
    elif action == 'DO':
        space, _dot, name = what[2].partition(".")
        try:
            done = getattr(getattr(bpy.ops, space), name)('INVOKE_DEFAULT', **dict(what[3]))
        except (RuntimeError, AttributeError, TypeError) as err:
            tell(str(err).strip().split("\n")[0].removeprefix("Error: "), True)
        else:
            if 'FINISHED' in done and what[4]:
                tell(what[4], False)
    else:
        return False
    redraw()
    return True


PASSES = {'SPACE', 'LEFT_ARROW', 'RIGHT_ARROW', 'F1', 'F2', 'F3', 'F4', 'F11', 'F12', 'TIMER', 'WINDOW_DEACTIVATE', 'NONE'}


def mouse(watch, context, event, spot):
    """The mouse or a key over a tab. watch has the area and the region. Returns what the operator of the tab gives back, or None
    when it is not about an added page."""
    if page(watch.area.spaces.active.tree_type) is None or spot[0] < now['left']:
        if now['pick'] is not None and not now['hold']:
            now['pick'] = None
        if not now['hold']:
            return None
    ui, kind = context.preferences.system.ui_scale, event.type
    pen = _canvas.get(watch.region.as_pointer())
    found = pen.hit(*spot) if pen else None
    pick = (found[4], found[5]) if found else None
    if pick != now['pick']:
        now['pick'] = pick
        watch.area.tag_redraw()
        if not bpy.app.timers.is_registered(_animate):
            bpy.app.timers.register(_animate, first_interval=0.02)
    if now['hold']:                 # a slider is being dragged
        form.slide(now['hold'][1], now['hold'][0], spot[0], ui)
        if kind == 'LEFTMOUSE' and event.value == 'RELEASE' or kind in {'ESC', 'RIGHTMOUSE'}:
            changed(now['hold'][1][0])
            now['hold'] = None
        watch.area.tag_redraw()
        return {'RUNNING_MODAL'}
    if kind in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'TRACKPADPAN'}:
        now['goal'] += event.mouse_y - event.mouse_prev_y if kind == 'TRACKPADPAN' else 90 * ui * (1 if kind == 'WHEELDOWNMOUSE' else -1)
        return {'RUNNING_MODAL'}
    if kind == 'LEFTMOUSE' and event.value in {'PRESS', 'DOUBLE_CLICK'} and pick:
        if pick[0] == 'SLIDE':
            form.leave()
            now['hold'] = found[:4], pick[1]
            form.slide(pick[1], found[:4], spot[0], ui)
        else:
            with context.temp_override(area=watch.area, region=watch.region):
                form.click(*pick) or click(bpy.context, *pick)
        watch.area.tag_redraw()
    if kind in {'ESC', 'BUTTON4MOUSE'} and event.value == 'PRESS':
        close()
        return {'RUNNING_MODAL'}
    # Keys that would delete or move what lies below the page don't get there
    return {'PASS_THROUGH'} if kind in PASSES or event.ctrl or event.oskey else {'RUNNING_MODAL'}


class FLOW_OT_added(bpy.types.Operator):
    bl_idname = "flow_sim.added"
    bl_label = "Extension Page"
    bl_options = {'INTERNAL'}
    page: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, _context, own_):
        one = _pages.get(own_.page)
        return f"A page of the extension {(extend.find(one.key) or {'name': one.key})['name']}" if one else "A page of an extension"

    def execute(self, context):
        views.enter(context.area)
        if now['page'] == self.page and page(context.area.spaces.active.tree_type):
            close()
            return {'FINISHED'}
        return {'FINISHED'} if show(context, self.page) else {'CANCELLED'}


class FLOW_MT_added(bpy.types.Menu):
    bl_idname = "FLOW_MT_added"
    bl_label = "Extensions"
    bl_description = "The other pages that extensions add to this tab"

    def draw(self, context):
        for one in pages(editors().get(context.space_data.tree_type))[2:]:
            self.layout.operator("flow_sim.added", text=one.title, icon='PLUGIN').page = one.id


class FLOW_OT_added_watch(bpy.types.Operator):
    """Follows the mouse over an added page in a tab without a menu, and ends when it leaves"""
    bl_idname = "flow_sim.added_watch"
    bl_label = "Extension Page"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        space = context.space_data
        if not (now_open() and space and space.type == 'NODE_EDITOR' and context.region and context.region.type == 'WINDOW'
                and editors().get(space.tree_type) in {'NETWORK', 'SCHEMATIC', 'BREADBOARD', 'OSCILLOSCOPE'}):
            return False
        with views.at(context.area):
            return page(space.tree_type) is not None

    def invoke(self, context, event):
        touch()
        self.area, self.region = context.area, context.region
        views.enter(self.area)
        self.view = views.key()
        done = self.modal(context, event)
        if 'FINISHED' in done:
            return done
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        views.back(self.view)
        area = next((a for a in context.screen.areas if a == self.area), None)
        x, y = event.mouse_x - self.region.x, event.mouse_y - self.region.y
        inside = area is not None and area.type == 'NODE_EDITOR' and page(area.spaces.active.tree_type) is not None \
            and (now['hold'] or 0 <= x < self.region.width and 0 <= y < self.region.height and not any(
                r.type != 'WINDOW' and r.width > 1 and r.height > 1 and 0 <= event.mouse_x - r.x < r.width and 0 <= event.mouse_y - r.y < r.height for r in area.regions))
        if not inside:
            self.cancel(context)
            return {'FINISHED', 'PASS_THROUGH'}
        return mouse(self, context, event, (x, y)) or {'PASS_THROUGH'}

    def cancel(self, _context):
        views.back(self.view)
        now['pick'] = now['hold'] = None


CLASSES = (FLOW_OT_added, FLOW_MT_added, FLOW_OT_added_watch)
_handles, _keys = [], []


def start():
    if not bpy.app.background:
        _handles.append(bpy.types.SpaceNodeEditor.draw_handler_add(_draw_network, (), 'WINDOW', 'POST_PIXEL'))
    keys = bpy.context.window_manager.keyconfigs.addon
    if keys:
        table, flat = keys.keymaps.new(name="Node Editor", space_type='NODE_EDITOR'), keys.keymaps.new(name="View2D")
        for one, kind, value in ((table, 'MOUSEMOVE', 'ANY'), (table, 'LEFTMOUSE', 'PRESS'), (table, 'RIGHTMOUSE', 'PRESS'), (flat, 'WHEELUPMOUSE', 'PRESS'), (flat, 'WHEELDOWNMOUSE', 'PRESS')):
            _keys.append((one, one.keymap_items.new(FLOW_OT_added_watch.bl_idname, kind, value, head=True)))


def stop():
    if bpy.app.timers.is_registered(_animate):
        bpy.app.timers.unregister(_animate)
    for table, item in _keys:
        table.keymap_items.remove(item)
    _keys.clear()
    for handle in _handles:
        bpy.types.SpaceNodeEditor.draw_handler_remove(handle, 'WINDOW')
    _handles.clear()
    for store in (_pages, _panels, _owns, _said, _canvas, _ease):
        store.clear()
    now.all(page=None, pick=None, hold=None)
