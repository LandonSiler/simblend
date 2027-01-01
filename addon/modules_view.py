# SPDX-License-Identifier: GPL-3.0-or-later
"""The Modules tab: circuits and pipe networks to add again, as cards with a turning model, a page for each, and a form to save one."""
import math
import os
import time

import bpy
import numpy as np

from . import added, api, bench, desk, field, guide, guide_text, holo, modules, views
from .canvas import Canvas, margins, stencil
from .canvas import step as step_of
from .guide import CYAN, ICE, INK, SOFT, WARM, WHITE, _mix, _smooth
from .pace import timed, touch

EDITOR = 'FlowModuleTree'
CHAPTERS = (('ALL', "All Modules", CYAN), ('OWN', "My Modules", WARM), ('ELECTRIC', "Electrical", (0.95, 0.68, 0.1)),
            ('BOARDS', "With a Board", (0.5, 0.42, 0.95)), ('FLUID', "Fluid", (0.12, 0.58, 0.95)), ('CHEMISTRY', "Chemistry", (0.1, 0.68, 0.5)),
            ('EXAMPLES', "Example Scenes", (0.93, 0.45, 0.62)))
ICONS = {'ALL': 'PUZZLE', 'OWN': 'BOOK', 'ELECTRIC': 'VOLTS', 'BOARDS': 'CHIP', 'FLUID': 'FLOW', 'CHEMISTRY': 'CHEMICAL', 'EXAMPLES': 'BUILD'}
EXAMPLES = {            # what each shows, and the symbol of a part in it
    'ELECTRICITY': ("A generator and a battery share two loads, until a switch closes", 'GENERATOR'), 'SOLAR POWER': ("A solar panel charges a battery that runs a motor and a light. A cloud passes, and a fuse blows", 'SOLAR'),
    'AC BACKUP': ("The generator stops, and an inverter keeps the lamp on from a battery", 'INVERTER'), 'STEP DOWN': ("PWM, a resistor and a capacitor bring 120 V down to 50 V", 'PWM'),
    'MOTION LIGHT': ("A motion sensor switches a lamp through a transistor", 'SENSOR'), 'WATER': ("A battery runs a pump that lifts water to a high tank", 'PUMP'),
    'CHEMICALS': ("An acid and a base mix in a pipe and turn into salt water", 'TANK')}
COLOR = {row[0]: row[2] for row in CHAPTERS}
RAIL = 196
FORM = "%FORM"          # the picture of what is about to be saved
FIELDS = {              # name: (title, hint, height), in the order in which Enter goes through them
    'name': ("Name", "Such as Pump Controller", 28), 'line': ("In One Line", "What it does, for the card", 28), 'author': ("Made By", "Your name, if you share it", 28),
    'about': ("Description", "How it works, and what it is good for. Shift and Enter makes a new line", 96),
    'notes': ("More Information", "Part numbers, what to connect, links, anything else", 74)}
DRAG = 6                # pixels before a press becomes a drag

now = views.Own({'side': 0.0, 'rail': 0.0, 'rail_most': 0.0, 'page': None, 'chapter': 'ALL', 'pick': None, 'scroll': 0.0, 'goal': 0.0, 'most': 0.0, 'opened': 0.0, 'clock': 0.0, 'tick': 0.0,
       'form': None, 'sure': False, 'note': ("", False, 0.0), 'added': None, 'drag': None, 'list': None, 'read': 0.0, 'side': 0.0, 'shot': None}, fresh={'pick', 'drag', 'note', 'form', 'sure'})
_ease, _turn, _canvas = views.Own({}, None), views.Own({}, None), {}
_failed = {}            # {key: why there is no picture}


def _lit(what):
    return _ease.get(what, 0.0)


def say(text, bad=False):
    now['note'] = text, bad, now['clock']
    redraw()


def redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'NODE_EDITOR':
                area.tag_redraw()


def places():
    return [(w, a) for w in bpy.context.window_manager.windows for a in w.screen.areas
            if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type == EDITOR]


# ---- what there is

def listed(fresh=False):
    """All modules. The folder is looked at again now and then."""
    at = time.monotonic()
    if fresh or now['list'] is None or at - now['read'] > 3.0:
        now.update(list=modules.listed(), read=at)
    return now['list']


def find(key):
    return next((m for k, m in listed() if k == key), None)


def chapters(key, module):
    return modules.kinds(module) | {'ALL'} | ({'OWN'} if key.startswith("OWN:") else set())


def color_of(key, module):
    kinds = modules.kinds(module)
    return COLOR['CHEMISTRY' if 'CHEMISTRY' in kinds else 'FLUID' if 'FLUID' in kinds else 'BOARDS' if 'BOARDS' in kinds else 'ELECTRIC']


def shown():
    words = bpy.context.window_manager.flow_module_search.strip().lower().split()
    return [(k, m) for k, m in listed() if now['chapter'] in chapters(k, m) and (not words or all(w in modules.text_of(m) for w in words))]


def forget(role):
    """Drop the picture of a module, so that it is made from its file again."""
    for store, name in ((guide._shapes, role), (guide._pictures, role), (guide._shaders, ('body', role)), (guide._shaders, ('edges', role))):
        store.pop(name, None)


def _have(key):
    """Whether the model of a module can be drawn. Reads it when it is there."""
    role = "%" + key
    if role in guide._shapes:
        return True
    if key in _failed:
        return False
    found = modules.shape(key)
    if found is None:
        _failed[key] = None         # the timer makes it, as drawing must not change the scene
        return False
    guide._shapes[role] = found
    return True


@timed("Modules pictures")
def _make_missing():
    """Make one picture that is missing. Returns whether there was something to do."""
    key = next((k for k, why in _failed.items() if why is None), None)
    if key is None or bpy.context.mode != 'OBJECT' or desk.playing():
        return False
    try:
        modules.make_shape(key)
        _failed.pop(key)
        if modules.shape(key) is None:
            _failed[key] = "It has no picture"
    except (modules.ModuleError, OSError) as err:
        _failed[key] = str(err)
    return True


# ---- drawing

def _rail(pen, x0, y0, x1, y1, ui):
    pen.fan([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (1, 1, 1, 0.75), low=(1, 1, 1, 0.35))
    pen.line([(x1, y0), (x1, y1)], (*CYAN, 0.35))
    top = guide.heading(pen, x0 + 22 * ui, x1 - 22 * ui, y0, y1, "MODULES", "回路集", ui)
    y0 = added.strip(pen, x0, y0, x1, ui, 'MODULES', _lit)
    now['side'] = x1
    tall, covered = min(max((top - y0 - 14 * ui) / len(CHAPTERS), 26 * ui), 40 * ui), added.page(EDITOR) is not None
    a, c = x0 + 14 * ui, x1 - 14 * ui
    ceiling = top
    top += added.reel(pen, now, x1, y0, top, tall * len(CHAPTERS), ui)
    for n, (key, title, color) in enumerate(CHAPTERS):
        high = top - n * tall
        if high > ceiling + 1 or high - tall + 5 * ui < y0:
            continue
        low, chosen, lit = high - tall + 5 * ui, now['chapter'] == key and not covered, _lit(('CHAPTER', key))
        k = max(lit * 0.6, 1.0 if chosen else 0.0)
        if k > 0.01:
            pen.fan([(a, low), (c - 8 * ui, low), (c, (low + high) / 2), (c - 8 * ui, high), (a, high)], (*color, 0.26 * k), low=(*color, 0.1 * k))
        pen.box(a, low, a + (3 + 2 * k) * ui, high, (*color, 0.55 + 0.45 * k))
        middle = (low + high) / 2 - 4 * ui
        pen.icon(ICONS[key], a + 11 * ui, middle - 2.5 * ui, 13 * ui, (*_mix(color, INK, 0.4), 0.75 + 0.25 * k))
        pen.text(a + (31 + 3 * lit) * ui, middle, title, 11.5 * ui, (*_mix(SOFT, INK, 0.45 + 0.55 * k), 1), chosen)
        count = f"{len(_scenes()) if key == 'EXAMPLES' else sum(key in chapters(*row) for row in listed()):02d}"
        pen.text(c - 14 * ui - pen.wide(count, 9 * ui), middle + 0.5 * ui, count, 9 * ui, (*color, 1))
        pen.spot(a, low, c, high, 'CHAPTER', key)


def _button(pen, x, y, text, icon, action, what, ui, color=CYAN, strong=False):
    return guide._button(pen, x, y, text, icon, action, what, ui, color, strong, _lit((action, what)))


def _across(pen, texts, ui):
    return sum(pen.wide(t[0], 11.5 * ui, 0, True) + 50 * ui for t in texts) - 10 * ui


def _note(pen, x, y, room, ui):
    text, bad, at = now['note']
    if text and now['clock'] - at < 8.0:
        pen.text(x, y, pen.fit(text, 11 * ui, room), 11 * ui, (*(WARM if bad else _mix(CYAN, INK, 0.45)), 1), True)
        return True
    return False


def _card(under, over, key, module, x, y, wide, tall, ui, fade):
    lit, turn = step_of(_lit(('CARD', key))), round((x + y) * 0.0007 % 1.0, 2)
    words = module['name'], module['line'] or module['about'].split("\n")[0] or ", ".join(row[0] for row in modules.contents(module)[:4])
    stencil((under, over), None if lit > 0.02 else ('MODULE', key, *words, wide, tall, ui, turn), x, y,
            lambda low, high, x, y: _module(low, high, key, module, *words, x, y, wide, tall, ui, lit, turn), fade)
    size, (cx, cy) = min(tall - 58 * ui, wide - 24 * ui), _core(x, y, wide, tall, ui, lit)
    grow = _grown("%" + key, wide - 24 * ui, size) * (1 + 0.1 * lit)
    return cx - grow / 2, cy - grow / 2 + 2 * ui * lit, grow


def _core(x, y, wide, tall, ui, lit):
    """The middle of the picture on a card."""
    out = 4 * ui * lit
    return x + wide / 2, y - out + 52 * ui + (tall + 2 * out - 58 * ui) / 2


def _module(under, over, key, module, name, line, x, y, wide, tall, ui, lit, turn):
    color, out = color_of(key, module), 4 * ui * lit
    x0, y0, x1, y1 = x - out, y - out, x + wide + out, y + tall + out
    holo.card(under, x0, y0, x1, y1, color, ui, lit, now['clock'], turn)
    size, (cx, cy) = min(tall - 58 * ui, wide - 24 * ui), _core(x, y, wide, tall, ui, lit)
    holo.stand(under, cx, cy - size * 0.2, size * 0.66, color, lit, now['clock'])
    if lit > 0.02:
        guide._brackets(over, x0, y0, x1, y1, 5 * ui * lit, 12 * ui, (*color, lit))
    if key.startswith("OWN:"):
        text = "MINE"
        over.box(x0 + 14 * ui, y1 - 27 * ui, x0 + 24 * ui + over.wide(text, 8 * ui, 0, True), y1 - 13 * ui, (*WARM, 0.9), 7 * ui)
        over.text(x0 + 19 * ui, y1 - 23 * ui, text, 8 * ui, (*WHITE, 1), True)
    over.text(x0 + 16 * ui, y0 + 32 * ui, over.fit(name, 13 * ui, wide - 36 * ui, 0, True), 13 * ui, (*INK, 1), True)
    over.text(x0 + 16 * ui, y0 + 15 * ui, over.fit(line, 9.5 * ui, x1 - x0 - 32 * ui), 9.5 * ui, (*SOFT, 1))
    over.spot(x, y, x + wide, y + tall, 'CARD', key)


def _grown(role, wide, tall):
    """The side of a picture square in which a model fills that much room. Most circuits are wide and low."""
    found = guide._shapes.get(role)
    if found is None or not len(found[0]):
        return tall
    spots = found[0]
    radius, high = float(np.sqrt((spots[:, 0] ** 2 + spots[:, 1] ** 2).max())), float(np.ptp(spots[:, 2]))
    return min(wide / max(0.86 * radius, 0.01), tall / max(0.43 * (0.92 * high + 0.76 * radius), 0.01), tall * 2.2)


def _home(under, over, items, room, ui):
    """The cards. items stays in front of them, for the bar at the top."""
    x0, y0, x1, y1 = room
    edge, gap = 28 * ui, 20 * ui
    bar = y1 - 54 * ui
    some, all_ = len(modules.chosen(bpy.context.scene)), len(modules.whole(bpy.context.scene))
    texts = ([(f"Save Selected ({some})", 'PLUS', 'SAVE', 'SOME', WARM)] if some else []) + \
        ([("Save Everything as a Module", 'PLUS', 'SAVE', 'ALL', CYAN if some else WARM)] if all_ else []) + [("Import a File", 'BOOK', 'IMPORT', "", CYAN)]
    items.fan([(x0, bar), (x1, bar), (x1, y1), (x0, y1)], (1, 1, 1, 0.9), low=(1, 1, 1, 0.82))
    items.line([(x0 + edge, bar), (x1 - edge, bar)], (*CYAN, 0.4))
    small = min((x1 - x0 - 2 * edge) / max(_across(items, texts, ui), 1), 1.0) * ui
    x = x0 + edge
    for text, icon, action, what, color in texts:
        x = _button(items, x, y1 - 27 * ui - 12 * small, text, icon, action, what, small, color, color == WARM) + 10 * small
    room_ = x1 - edge - x - 10 * ui
    if room_ > 120 * ui and not _note(items, x + 10 * ui, y1 - 31 * ui, room_, ui):
        hint = "Click a module to read about it, or drag it into the 3D view" if now['chapter'] != 'EXAMPLES' else "Click one to build it at the 3D cursor and run it"
        items.text(x + 10 * ui, y1 - 31 * ui, items.fit(hint, 10.5 * ui, room_), 10.5 * ui, (*SOFT, 1))
    if now['chapter'] == 'EXAMPLES':
        return _example_cards(under, over, items, (x0, y0, x1, bar), edge, gap, ui), (x0, y0, x1, bar)
    rows, plain = shown(), ui
    for more in (1.7, 1.5, 1.35, 1.2, 1.1, 1.0):
        s = min(plain * more, max((bar - y0 - 1.6 * edge) / 184, 0.48 * plain))      # a row and its names always fit into a low editor
        count = max(int((x1 - x0 - 2 * edge + gap) / (236 * s)), 1)
        wide, tall = min((x1 - x0 - 2 * edge - gap * (count - 1)) / count, 300 * s), 184 * s
        lines = math.ceil(len(rows) / count)
        high = lines * (tall + gap) - gap + 2 * edge
        if high <= bar - y0:
            break
    now['most'] = max(high - (bar - y0), 0.0)
    pictures = []
    for k, (key, module) in enumerate(rows):
        x = x0 + edge + (k % count) * (wide + gap)
        y = bar - edge + 6 * ui - tall - (k // count) * (tall + gap) + now['scroll']
        if y > bar or y + tall < y0:
            continue
        come = _smooth((now['clock'] - now['opened'] - 0.025 * k) / 0.35)
        spot = _card(under, over, key, module, x, y - (1 - come) * 18 * ui, wide, tall, s, come)
        if _have(key):
            pictures.append(("%" + key, *spot, come, _lit(('CARD', key))))
        else:
            text = "No picture" if _failed.get(key) else "Making the picture"
            over.text(x + (wide - over.wide(text, 10 * ui)) / 2, y + tall * 0.6, text, 10 * ui, (*SOFT, 1))
    if not rows:
        text = "Nothing found. Try another word" if bpy.context.window_manager.flow_module_search.strip() else \
            "Nothing saved yet. Build a circuit, then press Save Everything as a Module"
        for k, line in enumerate(over.wrap(text, 13 * ui, x1 - x0 - 2 * edge)):
            over.text(x0 + edge, (y0 + bar) / 2 - k * 20 * ui, line, 13 * ui, (*SOFT, 1))
    _scroll(items, x1, y0, bar, ui)
    return pictures, (x0, y0, x1, bar)


def _scenes():
    """[(key, name, one line, symbol)] of the example scenes that fit the search."""
    from . import examples, packs
    rows = [(k, k.title().replace("Ac ", "AC "), *EXAMPLES.get(k, ("", 'TANK'))) for k in examples.BUILD] \
        + [(k, label, "Comes with an extension", 'TANK') for k, (label, _build) in packs.examples().items()]
    words = bpy.context.window_manager.flow_module_search.strip().lower().split()
    return [r for r in rows if all(w in f"{r[1]} {r[2]}".lower() for w in words)]


def _example_cards(under, over, items, view, edge, gap, ui):
    x0, y0, x1, bar = view
    count = max(int((x1 - x0 - 2 * edge + gap) / (310 * ui)), 1)
    wide, tall, rows = min((x1 - x0 - 2 * edge - gap * (count - 1)) / count, 430 * ui), 92 * ui, _scenes()
    now['most'] = max(math.ceil(len(rows) / count) * (tall + gap) - gap + 2 * edge - (bar - y0), 0.0)
    color = COLOR['EXAMPLES']
    for k, (key, name, line, symbol) in enumerate(rows):
        x, y = x0 + edge + (k % count) * (wide + gap), bar - edge + 6 * ui - tall - (k // count) * (tall + gap) + now['scroll']
        if y > bar or y + tall < y0:
            continue
        lit, come = _lit(('EXAMPLE', key)), _smooth((now['clock'] - now['opened'] - 0.04 * k) / 0.35)
        under.fade = over.fade = come
        y -= (1 - come) * 18 * ui
        holo.card(under, x, y, x + wide, y + tall, color, ui, lit, now['clock'], round((x + y) * 0.0007 % 1.0, 2))
        holo.cell(under, x + 44 * ui, y + tall / 2, 27 * ui, color, lit, now['clock'], 0.2)
        over.shape(guide_text.SYMBOLS[symbol], x + 31 * ui, y + tall / 2 - 13 * ui, 26 * ui, (*_mix(INK, color, 0.35), 1))
        over.text(x + 86 * ui, y + tall - 31 * ui, over.fit(name, 13 * ui, wide - 104 * ui, 0, True), 13 * ui, (*INK, 1), True)
        for n, text in enumerate(over.wrap(line, 10 * ui, wide - 104 * ui)[:3]):
            over.text(x + 86 * ui, y + tall - (48 + 13.5 * n) * ui, text, 10 * ui, (*SOFT, 1))
        over.spot(x, y, x + wide, y + tall, 'EXAMPLE', key)
    under.fade = over.fade = 1.0
    if not rows:
        over.text(x0 + edge, (y0 + bar) / 2, "Nothing found. Try another word", 13 * ui, (*SOFT, 1))
    _scroll(items, x1, y0, bar, ui)
    return []


def _scroll(pen, x1, y0, y1, ui):
    if now['most'] > 1:
        tall = y1 - y0 - 12 * ui
        size = tall * tall / (tall + now['most'])
        high = y1 - 6 * ui - (tall - size) * now['scroll'] / now['most']
        pen.box(x1 - 9 * ui, high - size, x1 - 6 * ui, high, (*CYAN, 0.7), 1.5 * ui)


def _stage(under, over, role, x0, y0, x1, y1, color, ui, come, ready):
    """The model with its rings. Returns its picture."""
    size = min(x1 - x0, y1 - y0) / 1.24
    cx, cy, beat = (x0 + x1) / 2, (y0 + y1) / 2, now['clock']
    for r, start, long, speed, strong in ((0.55, 0, 100, 25, 0.9), (0.55, 180, 100, 25, 0.9), (0.6, 40, 60, -18, 0.6), (0.6, 220, 60, -18, 0.6), (0.49, 0, 360, 0, 0.3)):
        a0 = start + beat * speed + (1 - come) * 160
        under.line([(cx + size * r * come * math.cos(math.radians(a0 + long * j / 48)), cy + size * r * come * math.sin(math.radians(a0 + long * j / 48)))
                    for j in range(49)], (*color, strong * come))
    for k in range(10, 0, -1):
        under.circle(cx, cy, size * 0.047 * k * come, (*_mix(WHITE, color, 0.3), 0.07), 36)
    holo.stand(under, cx, cy - size * 0.16, size * 0.46 * come, color, 0.6, beat)
    lit = _lit(('MODEL', role))
    grow = size * (0.6 + 0.4 * come + 0.13 * lit)
    over.spot(cx - size / 2, cy - size / 2, cx + size / 2, cy + size / 2, 'MODEL', role)
    return [(role, cx - grow / 2, cy - grow / 2, grow, come, 0.35 + 0.65 * lit)] if ready else []


def _title(under, over, left, right, y1, name, small, line, texts, color, ui, age):
    """The head of a page with its buttons. Returns where the rest begins."""
    edge, come = 28 * ui, _smooth(age / 0.45)
    top, slide = y1 - edge - 18 * ui, (1 - _smooth(age / 0.3)) * 30 * ui
    total = _across(over, texts, ui)
    name = over.fit(name, 22 * ui, right - left, 0, True)
    ends = left + over.wide(name, 22 * ui, 0, True)
    x, y, title, s = right - total, top - 2 * ui, top, ui
    if x < ends + 24 * ui:
        s = min((right - left) / max(total, 1), 1.0) * ui
        x, y = left, top - 62 * ui
        top -= 38 * ui
    over.fade = _smooth(age / 0.3)
    end = over.text(left + slide, title, name, 22 * ui, (*INK, 1), True)
    if end + over.wide(small, 9 * ui) + 60 * ui < (x if top == title else right):
        over.text(end + 14 * ui, title + 1 * ui, small, 9 * ui, (*color, 1), True, apart=1 * ui)
    if not _note(over, left + slide, title - 20 * ui, right - left, ui):
        over.text(left + slide, title - 20 * ui, over.fit(line, 12.5 * ui, right - left), 12.5 * ui, (*SOFT, 1))
    over.fade = 1.0
    under.line([(left, top - 32 * ui), (left + (right - left) * come, top - 32 * ui)], (*color, 0.8))
    under.fan([(left, top - 33 * ui), (left + 60 * ui * come, top - 33 * ui), (left + 56 * ui * come, top - 36 * ui), (left, top - 36 * ui)], (*color, 1))
    for k, (text, icon, action, what, tone) in enumerate(texts):
        x = _button(over, x, y, text, icon, action, what, s, tone, k == len(texts) - 1) + 10 * s
    return top - 48 * ui


def _detail(under, over, body, front, key, module, room, ui):
    x0, y0, x1, y1 = room
    ui *= min(max(min((y1 - y0) / (460 * ui), (x1 - x0) / (1300 * ui)), 1.0), 1.7)
    age, wide, edge, color = now['clock'] - now['opened'], x1 - x0, 28 * ui, color_of(key, module)
    stage = min(max(wide * 0.3, 210 * ui), 440 * ui) if wide > 600 * ui else 0
    pictures = _stage(under, over, "%" + key, x0 + edge * 0.6, y0 + edge * 0.6, x0 + stage, y1 - edge * 0.6, color, ui, _smooth(age / 0.45), _have(key)) if stage else []
    left, right, own = x0 + (stage + 14 * ui if stage else edge), x1 - edge, key.startswith("OWN:")
    added = now['added'] == key
    texts = [("All Modules", 'BACK', 'HOME', "", color), ("Export", 'BOOK', 'EXPORT', key, color)]
    if own:
        texts += [("Edit", 'TUNE', 'EDIT', key, color), ("Really Delete?" if now['sure'] else "Delete", 'WARNING', 'DELETE', key, WARM)]
    texts.append(("Added" if added else "Add to Scene", 'CHECK' if added else 'PLUS', 'ADD', key, color))
    made = " ".join(t for t in (f"BY {module['author'].upper()}" if module['author'] else "MY MODULE" if own else "READY-MADE", module['made']) if t)
    high = _title(under, over, left, right, y1, module['name'], made, module['line'], texts, color, ui, age)
    count, gap = max(min(int((right - left) / (260 * ui)), 3), 1), 18 * ui
    each = (right - left - gap * (count - 1)) / count
    blocks = _blocks(front, body, key, module, color, each, ui)
    count = min(count, len(blocks))
    tall = guide.columns(body, front, blocks, left, each, gap, count, y0, high, age, now['scroll'], ui) if blocks else 0
    now['most'] = max(tall + edge - (high - y0), 0.0)
    box = left - 10 * ui, y0, x1, high + 6 * ui
    front.cut(box)
    _scroll(over, x1, y0, high, ui)
    return pictures, box


def _blocks(front, body, key, module, color, wide, ui):
    size, step, inner = 11 * ui, 16 * ui, wide - 32 * ui
    head, foot, ink, out = 35 * ui, 14 * ui, (*_mix(INK, SOFT, 0.35), 1), []

    def text(title, jp, icon, rows):
        """rows: [(bold beginning or "", text)]"""
        lines = []
        for name, one in rows:
            for part in one.split("\n"):
                for k, line in enumerate(front.wrap(f"{name}: {part}" if name else part, size, inner) or [""]):
                    lines.append((line, len(name) + 1 if name and k == 0 else 0))
                name = ""

        def fill(x, y, _right):
            for line, bold in lines:
                y -= step
                at = front.text(x, y, line[:bold], size, (*INK, 1), True) if bold else x
                front.text(at, y, line[bold:], size, ink)
        if lines:
            out.append((title, jp, icon, color, head + step * len(lines) + foot, fill))
    if module['about']:
        text("What it does", "機能", 'STATE', [("", module['about'])])
    if module['ports']:
        text("Connect it here", "端子", 'LINKS', [(name, " ".join(t for t in (end + "." if end else "", about) if t)) for name, end, about in module['ports']])
    rows = [(front.wrap(name, size, inner * 0.36), front.wrap(value, size, inner * 0.6)) for name, value in modules.facts(module)]

    def facts(x, y, right):
        for k, (name, value) in enumerate(rows):
            deep = max(len(name), len(value)) * step + 5 * ui
            if k % 2 == 0:
                body.box(x - 7 * ui, y - deep, right + 7 * ui, y, (*color, 0.09), 3 * ui)
            for lines, at, tone in ((name, x, SOFT), (value, x + inner * 0.4, INK)):
                for n, line in enumerate(lines):
                    front.text(at, y - (n + 1) * step + 2 * ui, line, size, (*tone, 1))
            y -= deep
    out.append(("At a glance", "仕様", 'TUNE', color, head + sum(max(len(a), len(b)) * step + 5 * ui for a, b in rows) + foot, facts))
    if module['notes']:
        text("More information", "備考", 'BOOK', [("", module['notes'])])
    parts = modules.contents(module)

    def chips(x, y, right):
        for label, number, page in parts:
            y -= 31 * ui
            guide._chip(front, x, y, right - x, f"{number} x {label}", page, ui, _lit(('LINK', page)))
    if parts:
        out.append(("Contains", "部品", 'TARGET', color, head + 31 * ui * len(parts) + foot, chips))
    return out


def _form(under, over, body, front, room, region, ui):
    """Where a module gets its name and description."""
    x0, y0, x1, y1 = room
    form, age, wide, edge = now['form'], now['clock'] - now['opened'], x1 - x0, 28 * ui
    stage = min(max(wide * 0.3, 210 * ui), 440 * ui) if wide > 600 * ui else 0
    role = "%" + form['key'] if form['key'] else FORM
    pictures = _stage(under, over, role, x0 + edge * 0.6, y0 + edge * 0.6, x0 + stage, y1 - edge * 0.6, WARM, ui, _smooth(age / 0.45),
                      role in guide._shapes) if stage else []
    left, right = x0 + (stage + 14 * ui if stage else edge), x1 - edge
    texts = [("Cancel", 'BACK', 'HOME', "", CYAN), ("Save", 'CHECK', 'STORE', "", WARM)]
    line = "It is kept outside of this file, so you can use it in every project"
    high = _title(under, over, left, right, y1, "Edit Module" if form['key'] else "Save as Module", "", line, texts, WARM, ui, age)
    two = right - left > 760 * ui
    each, low = (right - left - 28 * ui) / 2 if two else right - left, high
    for part, names in enumerate((('name', 'line', 'author'), ('about', 'notes')) if two else (('name', 'line', 'about', 'notes', 'author'),)):
        x0_, y = left + part * (each + 28 * ui), high + now['scroll']
        if not form['key'] and part == 0:
            body.text(x0_, y - 13 * ui, "What to save", 10.5 * ui, (*INK, 1), True)
            some, all_ = len(modules.chosen(bpy.context.scene)), len(modules.whole(bpy.context.scene))
            y, x = y - 46 * ui, x0_
            for what, text in (('SOME', f"Selected parts ({some})"), ('ALL', f"Everything ({all_})")):
                on = form['what'] == what
                x = _button(front, x, y, text, 'CHECK' if on else 'TARGET', 'WHAT', what, ui, WARM if on else CYAN, on) + 10 * ui
            y -= 12 * ui
        for name in names:
            title, hint, tall = FIELDS[name]
            y -= 13 * ui
            body.text(x0_, y, title, 10.5 * ui, (*INK, 1), True)
            y -= (tall + 7) * ui
            key, spot = ('MODULE', name), (x0_, y, x0_ + each, y + tall * ui)
            if field.now['key'] == key:
                field.now['box'] = (region.x + spot[0], region.y + max(spot[1], y0), region.x + spot[2], region.y + min(spot[3], high))
                if form.get('at') != name:      # bring it into view
                    form['at'] = name
                    now['goal'] += max(y0 + 14 * ui - spot[1], 0) - max(spot[3] + 24 * ui - high, 0)
            if y < high and spot[3] > y0:
                field.draw(front, spot, ui, key, hint, 11.5)
                front.spot(*spot, 'FIELD', name)
            y -= 11 * ui
        low = min(low, y - now['scroll'])
    now['most'] = max(high - low - (high - y0) + 6 * ui, 0.0)
    box = left - 10 * ui, y0, x1, high + 6 * ui
    front.cut(box)
    _scroll(over, x1, y0, high, ui)
    return pictures, box


@timed("Modules")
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
    guide.backdrop(back, 0, 0, region.width, region.height, now['clock'])
    rail = RAIL * ui if x1 - x0 > 440 * ui else 0
    now['side'] = 0.0
    if rail:
        _rail(items, x0, y0, x0 + rail, y1, ui)
    room, box, cards = (x0 + rail, y0, x1, y1), None, None
    if added.page(EDITOR):
        added.paint(back, room, ui, region, bool(rail))
        items.draw(1.4)
        _canvas[region.as_pointer()] = items
        return
    module = find(now['page']) if now['page'] else None
    if now['form']:
        pictures, box = _form(under, over, body, front, room, region, ui)
    elif module:
        pictures, box = _detail(under, over, body, front, now['page'], module, room, ui)
    else:
        pictures, cards = _home(under, over, items, room, ui)
        over.cut(cards)
    back.draw(1.0)
    under.draw(1.2, clip=cards)
    body.draw(1.2 if module else 1.4, clip=box)
    stamp(pictures, bool(cards), cards)
    front.draw(1.4, clip=box)
    over.draw(1.4, clip=cards)
    items.draw(1.4)
    over.spots = front.spots + over.spots + items.spots
    _canvas[region.as_pointer()] = over


def stamp(pictures, cards, clip):
    from .canvas import clipped
    shots = []
    for role, x, y, size, fade, lit in pictures:
        since = (now['clock'] - now['opened']) % 4.0
        sweep = 2.0 if cards and lit < 0.01 else 1.3 - 2.8 * lit if cards else 1.3 - since * 1.8
        shots.append((guide._picture(role, _turn.get(role, 0.0) + guide.START, lit, max(sweep, -2.0)), x, y, size, fade))
    with clipped(clip):
        for shot in shots:
            guide._stamp(*shot)


def draw_drag():
    """The model that hangs on the mouse while a module is dragged."""
    drag, region = next((d['drag'] for d in now.kept.values() if d['drag']), None), bpy.context.region       # it may hang over any view
    if not drag or not drag['moving'] or region != drag['region'] or "%" + drag['key'] not in guide._shapes:
        return
    ui = bpy.context.preferences.system.ui_scale
    size, (x, y) = 170 * ui, drag['at']
    role = "%" + drag['key']
    guide._stamp(guide._picture(role, _turn.get(role, 0.0) + guide.START, 1.0, 2.0), x - size / 2, y - size / 2, size, 0.85)
    pen, text = Canvas(ui), drag['text']
    wide = pen.wide(text, 11 * ui, 0, True) + 24 * ui
    pen.box(x - wide / 2, y - size / 2 - 18 * ui, x + wide / 2, y - size / 2 + 6 * ui, (1, 1, 1, 0.94), 12 * ui, (*CYAN, 0.9))
    pen.text(x - wide / 2 + 12 * ui, y - size / 2 - 10 * ui, text, 11 * ui, (*INK, 1), True)
    pen.draw(1.4)


# ---- movement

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
    form, page = now['form'], now['page']
    spin = ("%" + form['key'] if form['key'] else FORM) if form else "%" + page if page else \
        "%" + now['pick'][1] if now['pick'] and now['pick'][0] == 'CARD' else None
    for role in {*_turn, *((spin,) if spin else ())}:
        angle = _turn.get(role, 0.0)
        if role == spin and not still:
            angle += seconds * (0.45 if form or page else 1.3)
            busy = True
        else:
            angle = (angle + math.pi) % (2 * math.pi) - math.pi
            angle -= angle * near * 0.7
            busy |= abs(angle) > 0.003
        _turn[role] = angle
        if role != spin and abs(angle) <= 0.003:
            del _turn[role]
    now['goal'] = min(max(now['goal'], 0.0), now['most'])
    move = now['goal'] - now['scroll']
    now['scroll'] = now['goal'] if abs(move) < 0.5 else now['scroll'] + move * (1 - math.exp(-seconds * 16))
    return busy or abs(move) >= 0.5 or now['clock'] - now['opened'] < 1.8 or now['clock'] - now['note'][2] < 9 and bool(now['note'][0])


@timed("Modules timer")
def _animate():
    found = places()
    if not found:
        for role in [r for r in guide._pictures if r.startswith("%")]:
            guide._pictures.pop(role)
        return None
    fresh = _make_missing()
    if fresh:
        for _window, area in found:
            area.tag_redraw()
    return 1 / 40 if any(views.each(found, _step_on)) or fresh else 0.15


def _step_on(area):
    at = time.perf_counter()
    busy = step(min(at - now['tick'], 0.1))
    now['tick'] = at
    if now['form'] and _preview():
        busy = True
    if busy:
        area.tag_redraw()
    return busy


def _form_parts(scene):
    form = now['form']
    return modules.whole(scene) if form['what'] == 'ALL' else modules.grown(scene, modules.chosen(scene))


def _preview():
    """Keep the picture of the form in line with what is selected. Returns whether it changed."""
    form, scene = now['form'], bpy.context.scene
    if form['key'] or bpy.context.mode != 'OBJECT':
        return False
    names = form['what'], tuple(sorted(o.name for o in (modules.whole(scene) if form['what'] == 'ALL' else modules.chosen(scene))))
    if names == now['shot']:
        return False
    now['shot'] = names
    forget(FORM)
    found = modules.solid(_form_parts(scene))
    if found is not None:
        guide._shapes[FORM] = found
    return True


# ---- what the buttons do

def go(page=None, form=None):
    added.close()
    if field.now['key'] and field.now['key'][0] == 'MODULE':
        field.stop()
    now.update(page=page, form=form, scroll=0.0, goal=0.0, pick=None, sure=False, added=None, opened=now['clock'], shot=None)
    if page:
        _turn["%" + page] = -1.2
    redraw()


def open_form(what='ALL', key=None):
    module = find(key) if key else None
    for name in FIELDS:
        field.kept[('MODULE', name)] = module[name] if module else field.kept.get(('MODULE', name), "") if name == 'author' else ""
    go(form={'key': key, 'what': what})
    if not key:
        write('name')


def write(name):
    """Type in a field of the form. Enter goes to the next one."""
    many = name in {'about', 'notes'}
    key = 'MODULE', name

    def done(text):
        field.now['text'] = text
        field.stop()
        order = list(FIELDS)
        if order.index(name) + 1 < len(order):
            write(order[order.index(name) + 1])
    field.begin(key, done, many=many)


def store(context):
    """Save what the form says."""
    form = now['form']
    if field.now['key'] and field.now['key'][0] == 'MODULE':
        field.stop()
    told = {name: field.text_of(('MODULE', name)) for name in FIELDS}
    try:
        if form['key']:
            modules.rewrite(form['key'], told)
            key = form['key']
        else:
            objs = None if form['what'] == 'ALL' else modules.chosen(context.scene)
            if objs is not None and not objs:
                raise modules.ModuleError("Select the parts first, or choose everything")
            key = modules.save(told, context.scene, objs)
    except (modules.ModuleError, OSError) as err:
        say(str(err), True)
        return
    for name in FIELDS:
        if name != 'author':
            field.kept.pop(('MODULE', name), None)
    forget("%" + key)
    _failed.pop(key, None)
    listed(True)
    go(page=key)
    say("Saved")


def add(context, key, at=None):
    """Put a module into the scene, and select it. Returns whether that worked."""
    from . import bench_view
    try:
        made = modules.add(key, context.scene, at)
    except (modules.ModuleError, api.SpecError) as err:
        say(err.problems[0] if isinstance(err, api.SpecError) else str(err), True)
        return False
    layer = context.view_layer
    for obj in layer.objects.selected:
        obj.select_set(False)
    for obj in made.values():
        if obj.name in layer.objects:
            obj.select_set(True)
            layer.objects.active = obj
    if any(bench.is_bench(o) for o in made.values()):
        bench_view.now.all(zoom=0.0)
        if at is None:
            bench_view.frame(context)
    bench_view.wake(context)
    now['added'] = key
    waits = sum(1 for o in made.values() if bench.is_bench(o) and o.flow_bench.brain and not _allowed(o))
    say("Added. Its program runs once you have looked at it and pressed Allow and Run" if waits else "Added to the scene. Its parts are normal parts now")
    return True


def _allowed(obj):
    from . import brain
    maker = brain.maker_of(obj)
    return not hasattr(maker, 'allowed') or maker.allowed(obj)


def click(context, action, what):
    if added.click(context, action, what, say):
        return
    if action == 'CHAPTER':
        now['chapter'] = what
        go()
    elif action == 'EXAMPLE':
        try:
            bpy.ops.flow_sim.example('INVOKE_DEFAULT', True, kind=what)
            say("Built at the 3D cursor. Press Space to play")
        except RuntimeError as err:
            say(str(err).strip().split("\n")[0].removeprefix("Error: "), True)
    elif action == 'HOME':
        go(page=now['form']['key'] if now['form'] else None)
    elif action == 'LINK':
        with views.at(None):
            guide.show(context, what, context.area)
    elif action == 'SAVE':
        open_form(what)
    elif action == 'EDIT':
        open_form(key=what)
    elif action == 'WHAT':
        now['form']['what'] = what
    elif action == 'FIELD':
        if field.now['key'] != ('MODULE', what):
            write(what)
    elif action == 'STORE':
        store(context)
    elif action == 'ADD':
        add(context, what)
    elif action == 'DELETE':
        if not now['sure']:
            now['sure'] = True
        else:
            try:
                modules.delete(what)
            except (modules.ModuleError, OSError) as err:
                say(str(err), True)
                return
            forget("%" + what)
            listed(True)
            go()
            say("Deleted")
    elif action == 'IMPORT':
        bpy.ops.flow_sim.module_import('INVOKE_DEFAULT')
    elif action == 'EXPORT':
        bpy.ops.flow_sim.module_export('INVOKE_DEFAULT', key=what)
    if action != 'DELETE':
        now['sure'] = False


def show(context, area=None):
    area = area or desk.place(context, EDITOR)
    if area is None:
        return False
    views.enter(area)
    if area.spaces.active.tree_type != EDITOR:
        guide.turn(area, EDITOR)
        now['opened'] = now['clock']
    else:
        added.close()
    return True


class FlowModuleTree(bpy.types.NodeTree):
    """Saved and ready-made circuits to use again"""
    bl_idname = EDITOR
    bl_label = "Modules"
    bl_icon = 'ASSET_MANAGER'


class FLOW_OT_modules(bpy.types.Operator):
    bl_idname = "flow_sim.modules"
    bl_label = "Modules"
    bl_description = "Save circuits to use them again in any project, and add ready-made ones"
    save: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        if not show(context):
            self.report({'WARNING'}, "Open a node editor first, for example in the Sim tab")
            return {'CANCELLED'}
        if self.save:
            open_form('SOME' if modules.chosen(context.scene) else 'ALL')
        return {'FINISHED'}


class FLOW_OT_module_import(bpy.types.Operator):
    bl_idname = "flow_sim.module_import"
    bl_label = "Import Module"
    bl_description = "Take a module from a file into your own modules"
    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    filter_glob: bpy.props.StringProperty(default="*.json", options={'HIDDEN'})

    def invoke(self, context, _event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, _context):
        try:
            key = modules.take_in(bpy.path.abspath(self.filepath))
        except (modules.ModuleError, OSError) as err:
            self.report({'ERROR'}, str(err))
            say(str(err), True)
            return {'CANCELLED'}
        listed(True)
        go(page=key)
        say("Imported")
        return {'FINISHED'}


class FLOW_OT_module_export(bpy.types.Operator):
    bl_idname = "flow_sim.module_export"
    bl_label = "Export Module"
    bl_description = "Write this module as one file, to share it"
    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    filter_glob: bpy.props.StringProperty(default="*.json", options={'HIDDEN'})
    key: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, _event):
        self.filepath = os.path.join(os.path.dirname(self.filepath), self.key.partition(":")[2])
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, _context):
        path = bpy.path.ensure_ext(bpy.path.abspath(self.filepath), ".json")
        try:
            modules.give_out(self.key, path)
        except (modules.ModuleError, OSError) as err:
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        say(f"Exported to {path}")
        return {'FINISHED'}


class FLOW_OT_module_drag(bpy.types.Operator):
    """Click to read about it, or drag it into the 3D view"""
    bl_idname = "flow_sim.module_drag"
    bl_label = "Module"
    bl_options = {'INTERNAL'}
    key: bpy.props.StringProperty()

    def invoke(self, context, event):
        self.start = event.mouse_x, event.mouse_y
        views.enter(context.area)
        now['drag'] = {'key': self.key, 'moving': False, 'region': None, 'at': (0, 0), 'text': ""}
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _under(self, context, event):
        """(area, region, x, y in it) below the mouse. Outside of this window it can be in another one."""
        own, x, y = context.window, event.mouse_x, event.mouse_y
        rest = [] if 0 <= x < own.width and 0 <= y < own.height else \
            sorted((w for w in context.window_manager.windows if w != own), key=lambda w: w.parent is None)      # the main window lies below the others
        for window in (own, *rest):
            a, b = (x, y) if window == own else (x + own.x - window.x, y + own.y - window.y)
            for area in window.screen.areas:
                if area.x <= a < area.x + area.width and area.y <= b < area.y + area.height:
                    region = next((r for r in area.regions if r.type == 'WINDOW'), None)
                    return area, region, a - region.x, b - region.y
        return None, None, 0, 0

    def _end(self, context):
        now['drag'] = None
        FLOW_OT_modules_watch.seen = time.perf_counter()
        context.window.cursor_modal_restore()
        for area in (a for w in context.window_manager.windows for a in w.screen.areas):
            area.tag_redraw()

    def modal(self, context, event):
        views.enter(context.area)
        drag = now['drag']
        if drag is None or event.type in {'ESC', 'RIGHTMOUSE'}:
            self._end(context)
            return {'CANCELLED'}
        area, region, x, y = self._under(context, event)
        if event.type == 'MOUSEMOVE':
            far = max(abs(event.mouse_x - self.start[0]), abs(event.mouse_y - self.start[1]))
            if not drag['moving'] and far > DRAG * context.preferences.system.ui_scale:
                drag['moving'] = True
                context.window.cursor_modal_set('SCROLL_XY')
            before = drag['region']
            drag.update(region=region, text=self._told(area), at=(x, y))
            for r in {before, region} - {None}:
                r.tag_redraw()
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            self._end(context)
            if not drag['moving']:
                go(page=self.key)
            elif area and self._told(area) != "Drop it in the 3D view":
                self._drop(context, area, region, (x, y))
            return {'FINISHED'}
        return {'RUNNING_MODAL'}

    def _told(self, area):
        from . import bench_view
        kind = area.spaces.active.tree_type if area and area.type == 'NODE_EDITOR' else None
        return "Release to add it" if area and area.type == 'VIEW_3D' or kind in {bench_view.EDITOR, guide.nodes.TREE} else "Drop it in the 3D view"

    def _drop(self, context, area, region, spot):
        at = None
        if area.type == 'VIEW_3D':
            from bpy_extras import view3d_utils
            from mathutils.geometry import intersect_line_plane
            view = area.spaces.active.region_3d
            eye, way = view3d_utils.region_2d_to_origin_3d(region, view, spot), view3d_utils.region_2d_to_vector_3d(region, view, spot)
            at = intersect_line_plane(eye, eye + way, (0, 0, 0), (0, 0, 1))
            if at is None or (at - eye).dot(way) < 0 or (at - eye).length > 1000:
                at = view3d_utils.region_2d_to_location_3d(region, view, spot, view.view_location)
        add(context, self.key, at)


class FLOW_OT_modules_watch(bpy.types.Operator):
    """Follows the mouse over the modules, and ends when it leaves"""
    bl_idname = "flow_sim.modules_watch"
    bl_label = "Modules"
    bl_options = {'INTERNAL'}
    seen = -1.0

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return space and space.type == 'NODE_EDITOR' and space.tree_type == EDITOR and context.region.type == 'WINDOW'

    def invoke(self, context, event):
        touch()
        cls = FLOW_OT_modules_watch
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
        FLOW_OT_modules_watch.seen = -1.0
        views.back(self.view)
        now['pick'] = None

    def modal(self, context, event):
        views.back(self.view)
        spot = self._over(context, event)
        if spot is None:
            self.cancel(context)
            return {'FINISHED', 'PASS_THROUGH'}
        FLOW_OT_modules_watch.seen = time.perf_counter()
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
            if event.value in {'PRESS', 'DOUBLE_CLICK'} and pick:
                if pick[0] == 'CARD':
                    bpy.ops.flow_sim.module_drag('INVOKE_DEFAULT', key=pick[1])
                else:
                    with context.temp_override(area=self.area, region=self.region):
                        click(bpy.context, *pick)
                self.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if kind in {'ESC', 'BACK_SPACE', 'BUTTON4MOUSE'} and event.value == 'PRESS' and (now['page'] or now['form']):
            click(context, 'HOME', "")
            return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}


def draw_header(layout, context):
    window = context.window_manager
    layout.prop(window, "flow_module_search", text="", icon='VIEWZOOM')
    layout.prop(window, "flow_guide_still", text="", icon='PAUSE')
    full = layout.operator("screen.screen_full_area", text="Normal Size" if context.screen.show_fullscreen else "Fill Window",
                           icon='FULLSCREEN_EXIT' if context.screen.show_fullscreen else 'FULLSCREEN_ENTER')
    full.use_hide_panels = False


def draw_menu(self, context):
    """In the right click menus of the 3D view and the Network."""
    if context.area.type == 'NODE_EDITOR' and context.space_data.tree_type != guide.nodes.TREE:
        return
    if modules.chosen(context.scene):
        self.layout.separator()
        self.layout.operator("flow_sim.modules", text="Save as Module", icon='ASSET_MANAGER').save = True


CLASSES = (FlowModuleTree, FLOW_OT_modules, FLOW_OT_module_import, FLOW_OT_module_export, FLOW_OT_module_drag, FLOW_OT_modules_watch)
_handles, _keys = [], []


def _search(_self, _context):
    if now['page'] or now['form']:
        go()
    now['opened'] = now['clock'] - 1.0
    now['goal'] = now['scroll'] = 0.0
    redraw()


def start():
    bpy.types.WindowManager.flow_module_search = bpy.props.StringProperty(
        name="Search", description="Find modules by any word about them, or by a part that they contain", update=_search, options={'SKIP_SAVE', 'TEXTEDIT_UPDATE'})
    if not bpy.app.background:
        _handles.append((bpy.types.SpaceNodeEditor, bpy.types.SpaceNodeEditor.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL')))
        for space in (bpy.types.SpaceNodeEditor, bpy.types.SpaceView3D):
            _handles.append((space, space.draw_handler_add(draw_drag, (), 'WINDOW', 'POST_PIXEL')))
    bpy.types.VIEW3D_MT_object_context_menu.append(draw_menu)
    bpy.types.NODE_MT_context_menu.append(draw_menu)
    keys = bpy.context.window_manager.keyconfigs.addon
    if keys:
        table = keys.keymaps.new(name="Node Editor", space_type='NODE_EDITOR')
        for kind, value in (('MOUSEMOVE', 'ANY'), ('LEFTMOUSE', 'PRESS'), ('WHEELUPMOUSE', 'PRESS'), ('WHEELDOWNMOUSE', 'PRESS')):
            _keys.append((table, table.keymap_items.new(FLOW_OT_modules_watch.bl_idname, kind, value, head=True)))


def stop():
    FLOW_OT_modules_watch.seen = -1.0
    if bpy.app.timers.is_registered(_animate):
        bpy.app.timers.unregister(_animate)
    for _window, area in places():
        guide.leave(area)
    for table, item in _keys:
        table.keymap_items.remove(item)
    _keys.clear()
    bpy.types.VIEW3D_MT_object_context_menu.remove(draw_menu)
    bpy.types.NODE_MT_context_menu.remove(draw_menu)
    for space, handle in _handles:
        space.draw_handler_remove(handle, 'WINDOW')
    _handles.clear()
    now.update(page=None, form=None, drag=None, list=None)
    for store_ in (_canvas, _ease, _turn, _failed, modules._seen):
        store_.clear()
    del bpy.types.WindowManager.flow_module_search
