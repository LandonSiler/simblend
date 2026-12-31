# SPDX-License-Identifier: GPL-3.0-or-later
"""The Sim Config tab: what adds to SimBlend, with a switch, a page and the settings of each, and the updates."""
import math
import os
import time

import bpy

from . import added, config_pages, extend, guide, guide_text, help_text, holo, updater, views
from .canvas import ICONS, Canvas, margins, stencil
from .forms import GREEN, GREY, Form, scroll_bar
from .guide import CYAN, ICE, INK, SOFT, WARM, _mix, _smooth
from .pace import timed, touch

EDITOR = 'FlowExtensionTree'
RED = (0.88, 0.22, 0.24)
STATES = {'ON': ("ON", GREEN), 'OFF': ("OFF", GREY), 'FAULT': ("STOPPED BY AN ERROR", RED), 'ASK': ("WAITS FOR YOUR YES", WARM), 'SEPARATE': ("SEPARATE ADD-ON", WARM),
          'READY': ("UPDATE READY", WARM), 'NEWEST': ("NO NEWER ONE FOUND", GREEN)}
TONES = {'flow_controller': (0.5, 0.42, 0.95), 'flow_ai': (0.95, 0.5, 0.2), 'flow_aquaponics': (0.1, 0.65, 0.55)}
RAIL = 246

now = views.Own({'side': 0.0, 'rail': 0.0, 'rail_most': 0.0, 'low': False, 'only': None, 'page': config_pages.SIM, 'pick': None, 'scroll': 0.0, 'goal': 0.0, 'most': 0.0, 'opened': 0.0, 'clock': 0.0, 'tick': 0.0, 'sure': False, 'note': ("", False, 0.0), 'mark': None, 'open': True, 'look': True, 'sim': True, 'hold': None}, fresh={'pick', 'note', 'hold', 'sure'})
_ease, _canvas = views.Own({}, None), {}


def _lit(what):
    return _ease.get(what, 0.0)


def say(text, bad=False):
    now['note'] = text, bad, now['clock']
    redraw()


def places():
    return [(w, a) for w in bpy.context.window_manager.windows for a in w.screen.areas
            if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type == EDITOR]


def redraw():
    for _window, area in places():
        area.tag_redraw()


def _find(key):
    """An extension, or the page for updates."""
    if key in config_pages.PAGES:
        return config_pages.row(key)
    return updater.row() if key == updater.KEY else extend.find(key)


def _state(row):
    return None if row['id'] in config_pages.PAGES else row.get('state') or extend.state(row)


def _own(key):
    """The settings of a page, or of one line on it."""
    if key[:1] == '@' or key[:1].isupper():
        return config_pages.own(key)
    return updater.settings() if key == updater.KEY else extend.settings(key)


def color_of(row):
    return config_pages.PAGES[row['id']][3] if row['id'] in config_pages.PAGES else TONES.get(row['id'], CYAN)


def _changed():
    if now['page'] in config_pages.PAGES:
        bpy.ops.ed.undo_push(message="Change SimBlend Settings")
    else:
        extend.save()
    redraw()


STEPS = {'time_scale': 1, 'length': 1, 'frame_start': 1, 'substeps': 1, 'chem_steps': 1, 'particles': 100, 'memory': 100, 'fit_most': 5}
form = Form('EXTENSION', _ease, _own, _changed, say, STEPS, config_pages.explained)
put = form.put


# ---- drawing

def _inset(x0, x1, ui):
    """The margin at both sides of a page: wider in a wide editor, so that the lines don't run from edge to edge."""
    return min(max((x1 - x0) * 0.055, 28 * ui), 110 * ui)


def _button(pen, x, y, text, icon, action, what, ui, color=CYAN, strong=False):
    return guide._button(pen, x, y, text, icon, action, what, ui, color, strong, _lit((action, what)))


def _across(pen, texts, ui):
    return sum(pen.wide(t[0], 11.5 * ui, 0, True) + 50 * ui for t in texts) - 10 * ui


def _sign(pen, row, x, y, size, color):
    """The symbol of an extension, in a square of that size."""
    key = row['icon']
    if key in guide_text.SYMBOLS and row['id'] not in config_pages.PAGES:
        pen.shape(guide_text.SYMBOLS[key], x, y, size, color)
    else:
        pen.icon(key if key in ICONS else 'LINKS', x, y, size, color)


def _list(page):
    """The list of the menu that a page lies in: sim, look or open, or nothing for one that lies in none."""
    if page in config_pages.PAGES:
        return 'sim' if page == config_pages.SIM else config_pages.PAGES[page][4]
    return "" if page == updater.KEY else 'open'


def _open():
    """The list that is open in a low editor."""
    return _list(now['page']) if now['only'] is None else now['only']


def _rail(pen, x0, y0, x1, y1, ui):
    """The categories. Look and All Extensions open and fold, with what they hold indented below them."""
    pen.fan([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (1, 1, 1, 0.75), low=(1, 1, 1, 0.35))
    pen.line([(x1, y0), (x1, y1)], (*CYAN, 0.35))
    top = guide.heading(pen, x0 + 22 * ui, x1 - 22 * ui, y0, y1, "SIM CONFIG", "\u74b0\u5883\u8a2d\u5b9a", ui)
    folds, all_ = {w: _ease.setdefault(('AT', 'FOLD', w), float(now[w])) for w in ('sim', 'look', 'open')}, extend.rows()
    pages = [(key, name, color, None, icon, 1.0, inside) for key, (name, _line, icon, color, inside) in config_pages.PAGES.items()]
    low_ = now['low'] = (top - y0 - 14 * ui) < 21 * ui * (len(pages) + len(all_) + 3)
    if low_:                # a low editor opens one list at a time: the one that the page lies in, or the one that was clicked
        folds = {w: float(w == _open()) for w in folds}

    def inside(which):
        return [(*p[:4], {'icon': p[4], 'id': p[0]}, folds[which]) for p in pages if p[6] == which and folds[which] > 0.01]
    # (page, name, color, state, symbol, how far it is open)
    rows = [p[:6] for p in pages if p[0] == config_pages.SIM] + inside('sim') + [p[:6] for p in pages if p[0] == config_pages.PART] + [('look', "Look", CYAN, None, 'EYE', 1.0)] + inside('look')
    rows.append((None, "All Extensions", CYAN, None, 'PUZZLE', 1.0))
    if folds['open'] > 0.01:
        rows += [(r['id'], r['name'], color_of(r), extend.state(r), r, folds['open']) for r in all_]
    rows.append((updater.KEY, "Updates", CYAN, _state(updater.row()), 'UPDATE', 1.0))
    tall = min(max((top - y0 - 14 * ui) / sum(r[5] for r in rows), 24 * ui), 36 * ui)
    now['side'], ceiling = x1, top
    a, c, high = x0 + 14 * ui, x1 - 14 * ui, top + added.reel(pen, now, x1, y0, top, tall * sum(r[5] for r in rows), ui)
    stem = ceiling
    for key, title, color, state, sign, much in rows:
        child = isinstance(sign, dict)
        left = a + (20 * ui if child else 0)
        head = {None: 'open', 'look': 'look', config_pages.SIM: 'sim'}.get(key)          # what a click on its arrow opens
        low, lit = high - tall * much + min(5 * ui, tall * 0.14) * much, _lit(('PAGE', key))
        chosen = now['page'] == key or bool(head) and folds[head] < 0.5 and _list(now['page']) == head
        if low < y0 - 1:
            break
        if high > ceiling + 1:
            high -= tall * much
            continue
        pen.fade = much ** 2
        k = max(lit * 0.6, 1.0 if chosen else 0.0)
        if k > 0.01:
            pen.fan([(left, low), (c - 8 * ui, low), (c, (low + high) / 2), (c - 8 * ui, high), (left, high)], (*color, 0.26 * k), low=(*color, 0.1 * k))
        middle = (low + high) / 2 - 4 * ui
        if child:
            pen.line([(a + 9 * ui, stem), (a + 9 * ui, middle + 4 * ui), (left - 2 * ui, middle + 4 * ui)], (*CYAN, 0.45))
            stem = middle + 4 * ui
        pen.box(left, low, left + (3 + 2 * k) * ui, high, (*color, 0.55 + 0.45 * k))
        size, ink = (13 if child else 14) * ui, (*_mix(INK, color, 0.45), 0.7 + 0.3 * k)
        if child:
            _sign(pen, sign, left + 12 * ui, middle - 2.5 * ui, size, ink)
        else:
            pen.icon(sign, left + 12 * ui, middle - 3 * ui, size, ink)
        end = c - (32 if state or head else 14) * ui
        pen.text(left + (33 + 3 * lit) * ui, middle, pen.fit(title, (11 if child else 11.5) * ui, end - left - 36 * ui, 0, chosen or not child),
                 (11 if child else 11.5) * ui, (*_mix(SOFT, INK, 0.45 + 0.55 * k), 1), chosen or not child)
        if state:
            pen.circle(c - 18 * ui, middle + 4 * ui, 4 * ui, (*STATES[state][1], 1), 16)
        pen.fade = 1.0
        if much > 0.5:
            pen.spot(left, low, c, high, *(('FOLD', head) if head == 'look' else ('PAGE', key)))
        if head:                                    # the arrow turns as the list folds
            glow, turn, r = _lit(('FOLD', head)), math.radians(-90 * folds[head]), 4.5 * ui
            x, y = c - 18 * ui, middle + 4 * ui
            if glow > 0.02:
                pen.circle(x, y, 10 * ui, (*CYAN, 0.22 * glow), 20)
            pen.line([(x + r * (px * math.cos(turn) - py * math.sin(turn)), y + r * (px * math.sin(turn) + py * math.cos(turn))) for px, py in ((-0.5, 1), (0.6, 0), (-0.5, -1))],
                     (*_mix(CYAN, INK, 0.3 + 0.4 * glow), 1))
            pen.spot(c - 32 * ui, low, c, high, 'FOLD', head)
            stem = low
        high -= tall * much


def _note(pen, x, y, room, ui):
    text, bad, at = now['note']
    if text and now['clock'] - at < 8.0:
        pen.text(x, y, pen.fit(text, 11 * ui, room), 11 * ui, (*(WARM if bad else _mix(CYAN, INK, 0.45)), 1), True)
        return True
    return False


def _card(under, over, row, x0, y0, wide, tall, ui, fade):
    key, color, state = row['id'], color_of(row), extend.state(row)
    lit, turn = max(_lit(('PAGE', key)), _lit(('SWITCH', key))), round((x0 + y0) * 0.0007 % 1.0, 2)
    look = 'EXTENSION', key, row['name'], row['version'], row['line'], row['about'], color, state, wide, tall, ui, turn, _ease.get(('AT', 'SWITCH', key))
    stencil((under, over), None if lit > 0.01 else look, x0, y0, lambda low, high, x, y: _extension(low, high, row, x, y, wide, tall, ui, lit, turn), fade)
    held, under.fade = under.fade, fade      # light runs down the hexagon of one that is on
    on = state in {'ON', 'SEPARATE'}
    holo.cell(under, x0 + 50 * ui, y0 + tall - 54 * ui, 30 * ui, color, max(lit, 0.25 if on else 0.0), now['clock'], 0.3 if on else 0.1)
    under.fade = held


def _extension(under, over, row, x0, y0, wide, tall, ui, lit, turn):
    key, color, state = row['id'], color_of(row), extend.state(row)
    out = 3 * ui * lit
    x1, y1 = x0 + wide, y0 + tall
    holo.card(under, x0 - out, y0 - out, x1 + out, y1 + out, color, ui, lit, now['clock'], turn)
    cx, cy = x0 + 50 * ui, y1 - 54 * ui
    _sign(over, row, cx - 14 * ui, cy - 14 * ui, 28 * ui, (*_mix(INK, color, 0.55), 1))
    left, room = x0 + 98 * ui, wide - 98 * ui - 20 * ui
    version = over.wide(row['version'], 9 * ui) + 14 * ui
    end = over.text(left, y1 - 33 * ui, over.fit(row['name'], 14 * ui, room - version, 0, True), 14 * ui, (*INK, 1), True)
    over.text(end + 9 * ui, y1 - 32 * ui, row['version'], 9 * ui, (*color, 1), True)
    lines = over.wrap(row['line'] or row['about'], 11 * ui, room)
    for k, line in enumerate(lines[:3]):
        if k == 2 and len(lines) > 3:
            line = over.fit(line + " " + lines[3], 11 * ui, room)
        over.text(left, y1 - (54 + 16 * k) * ui, line, 11 * ui, (*_mix(SOFT, INK, 0.25), 1))
    over.spot(x0, y0, x1, y1, 'PAGE', key)
    under.line([(x0 + 18 * ui, y0 + 40 * ui), (x1 - 18 * ui, y0 + 40 * ui)], (*_mix(ICE, CYAN, 0.4), 0.7))
    text, tone = STATES[state]
    over.circle(x0 + 24 * ui, y0 + 21 * ui, 4 * ui, (*tone, 1), 16)
    over.text(x0 + 36 * ui, y0 + 17 * ui, text, 9.5 * ui, (*_mix(tone, INK, 0.35), 1), True, apart=0.6 * ui)
    if state in {'ON', 'OFF', 'FAULT'}:
        form.toggle(over, x1 - 60 * ui, y0 + 11 * ui, state == 'ON', 'SWITCH', key, ui)
    else:
        text = "Move Over" if state == 'SEPARATE' else "Look at It"
        size = over.wide(text, 11.5 * ui, 0, True) + 40 * ui
        _button(over, x1 - 18 * ui - size, y0 + 8.5 * ui, text, 'NEXT', 'PAGE', key, ui, WARM, True)


def _home(under, over, items, room, ui):
    x0, y0, x1, y1 = room
    edge, gap, bar = _inset(x0, x1, ui), 20 * ui, y1 - 62 * ui
    pad = min(edge, 40 * ui)
    rows = extend.rows()
    items.fan([(x0, bar), (x1, bar), (x1, y1), (x0, y1)], (1, 1, 1, 0.9), low=(1, 1, 1, 0.82))
    items.line([(x0 + edge, bar), (x1 - edge, bar)], (*CYAN, 0.4))
    text = "Install from a File"
    size = _across(items, [(text,)], ui)
    small = min((x1 - x0 - 2 * edge) * 0.6 / max(size, 1), 1.0) * ui
    size *= small / ui
    _button(items, x1 - edge - size, y1 - 31 * ui - 12 * small, text, 'PLUS', 'INSTALL', "", small, WARM, True)
    wide = x1 - x0 - 2 * edge - size - 56 * ui
    if wide > 60 * ui:
        left = x0 + edge + 34 * ui
        items.icon('PUZZLE', x0 + edge, y1 - 41 * ui, 22 * ui, (*_mix(CYAN, INK, 0.35), 1))
        items.text(left, y1 - 28 * ui, items.fit("All Extensions", 16 * ui, wide, 0, True), 16 * ui, (*INK, 1), True)
        if not _note(items, left, y1 - 46 * ui, wide, ui):
            on = sum(extend.state(r) in {'ON', 'SEPARATE'} for r in rows)
            items.text(left, y1 - 46 * ui, items.fit(f"{on} of {len(rows)} are on. Click one for its settings", 10.5 * ui, wide), 10.5 * ui, (*SOFT, 1))
    s = ui
    for more in (1.4, 1.25, 1.1, 1.0):
        s = min(ui * more, max((bar - y0 - 1.7 * pad) / 150, 0.45 * ui))        # a card with its switch always fits into a low editor
        count = min(max(int((x1 - x0 - 2 * edge + gap) / (350 * s)), 1), 4)
        tall = 150 * s
        high = math.ceil(len(rows) / count) * (tall + gap) - gap + 2 * pad
        if high <= bar - y0:
            break
    each = min((x1 - x0 - 2 * edge - gap * (count - 1)) / count, 520 * s)
    now['most'] = max(high - (bar - y0), 0.0)
    for k, row in enumerate(rows):
        x, y = x0 + edge + (k % count) * (each + gap), bar - pad + 6 * ui - tall - (k // count) * (tall + gap) + now['scroll']
        if y > bar or y + tall < y0:
            continue
        come = _smooth((now['clock'] - now['opened'] - 0.05 * k) / 0.35)
        _card(under, over, row, x, y - (1 - come) * 18 * ui, each, tall, s, come)
    if now['most'] == 0:
        _hub(under, over, rows, x0 + edge, y0 + 20 * ui, x1 - edge, bar - high + pad - 14 * ui, ui)
    scroll_bar(now, items, x1, y0, bar, ui)
    return x0, y0, x1, bar


def _hub(under, over, rows, x0, y0, x1, y1, ui):
    """The core and what is plugged into it. Light runs to what is on. Only where the cards leave room."""
    all_ = [*rows, updater.row()]
    size = min((y1 - y0) / 4.6, (x1 - x0) / (2.6 * len(all_) + 1), 74 * ui)
    if size < 44 * ui or len(all_) > 14:
        return
    cx, cy, beat, age = (x0 + x1) / 2, y0 + (y1 - y0) * 0.70, now['clock'], now['clock'] - now['opened']
    come = _smooth((age - 0.15) / 0.5)
    for k, row in enumerate(all_):
        key, state = row['id'], _state(row)
        color, on = color_of(row) if key != updater.KEY else CYAN, state in {'ON', 'SEPARATE'} or key == updater.KEY
        lit = max(_lit(('PAGE', key)), _lit(('SWITCH', key)))
        x, y = cx + (k - (len(all_) - 1) / 2) * 2.6 * size * come, y0 + (y1 - y0) * 0.70 - 2.35 * size * come
        under.fade = over.fade = come
        points = [(cx + (x - cx) * 0.12, cy - size * 0.9), (cx + (x - cx) * 0.12, cy - size * 1.12), (x, cy - size * 1.12), (x, y + size * 0.95)]
        holo.beam(under, points, color if on else SOFT, ui, 0.3 + 0.6 * lit if on else 0.0, beat if on else None, True, 1.0 if on else 0.45)
        holo.cell(under, x, y, size * 0.92, color, max(lit, 0.2 if on else 0.0), beat, 0.28 if on else 0.05, 1.0 if on else 0.75)
        _sign(over, row, x - size * 0.24, y + size * 0.05, size * 0.48, (*_mix(INK, color, 0.55), 1.0 if on else 0.6))
        holo.words(over, x, y - size * 0.24, row['name'], size * 0.17, size * 1.4, (*INK, 1.0 if on else 0.7), True)
        over.spot(x - size * 0.8, y - size * 0.8, x + size * 0.8, y + size * 0.8, 'PAGE', key)
    under.fade = over.fade = come
    holo.dial(under, cx, cy, size * 1.2, CYAN, beat, ui)
    holo.cell(under, cx, cy, size, CYAN, 0.4, beat, 0.35)
    over.text(cx - over.wide("SimBlend", size * 0.29, 0, True) / 2, cy - size * 0.02, "SimBlend", size * 0.29, (*INK, 1), True)
    holo.words(over, cx, cy - size * 0.28, "Energy, fluids, chemistry", size * 0.15, size * 1.3, (*_mix(SOFT, INK, 0.2), 1))
    under.fade = over.fade = 1.0


def _buttons(row, state):
    key, color = row['id'], color_of(row)
    if key in config_pages.PAGES:
        if key == config_pages.SIM:
            return [("Live Is On" if bpy.context.scene.flow_net.live else "Turn On Live", 'POWER', 'LIVE', "", GREEN)]
        return []
    out = [("All Extensions", 'BACK', 'PAGE', None, color)]
    if key == updater.KEY:
        return out
    if row['own']:
        if state == 'ON':
            out.append(("Load Again", 'STATE', 'RELOAD', key, color))
        out.append(("Really Remove?" if now['sure'] else "Remove", 'WARNING', 'REMOVE', key, WARM))
    if row.get('broken'):
        return out
    main = {'ON': ("Turn Off", 'POWER', 'SWITCH', color), 'OFF': ("Turn On", 'POWER', 'SWITCH', GREEN), 'FAULT': ("Try Again", 'POWER', 'SWITCH', GREEN),
            'ASK': ("Allow and Turn On", 'CHECK', 'ALLOW', WARM), 'SEPARATE': ("Move Over", 'NEXT', 'MOVE', WARM)}[state]
    out.append((main[0], main[1], main[2], key, main[3]))
    return out


def _detail(under, over, body, front, row, room, region, ui):
    x0, y0, x1, y1 = room
    ui *= min(max(min((y1 - y0) / (460 * ui), (x1 - x0) / (1100 * ui)), 1.0), 1.4)
    age, edge, color, state = now['clock'] - now['opened'], _inset(x0, x1, ui), color_of(row), _state(row)
    left, right, texts = x0 + edge, x1 - edge, _buttons(row, state)
    top, slide, total = y1 - 48 * ui, (1 - _smooth(age / 0.3)) * 30 * ui, _across(over, texts, ui)
    words = left + 62 * ui
    name = over.fit(row['name'], 22 * ui, right - words, 0, True)
    x, y, title, s = right - total, top - 2 * ui, top, ui
    if x < words + over.wide(name, 22 * ui, 0, True) + 24 * ui:
        s = min((right - left) / max(total, 1), 1.0) * ui
        x, y = left, top - 62 * ui
        top -= 38 * ui
    over.fade = under.fade = _smooth(age / 0.3)
    holo.cell(under, left + 22 * ui, title - 2 * ui, 25 * ui, color, 0.4, now['clock'], 0.3)
    _sign(over, row, left + 11 * ui, title - 13 * ui, 22 * ui, (*_mix(INK, color, 0.55), 1))
    end = over.text(words + slide, title, name, 22 * ui, (*INK, 1), True)
    text, tone = STATES[state] if state else ("", CYAN)
    if state and end + over.wide(text, 9 * ui) + 60 * ui < (x if top == title else right):
        over.circle(end + 18 * ui, title + 5 * ui, 4 * ui, (*tone, 1), 16)
        over.text(end + 28 * ui, title + 1.5 * ui, text, 9 * ui, (*_mix(tone, INK, 0.3), 1), True, apart=1 * ui)
    if not _note(over, words + slide, title - 20 * ui, right - words, ui):
        over.text(words + slide, title - 20 * ui, over.fit(row['line'], 12.5 * ui, right - words), 12.5 * ui, (*SOFT, 1))
    over.fade = under.fade = 1.0
    line, come = top - 36 * ui, _smooth(age / 0.45)
    under.line([(left, line), (left + (right - left) * come, line)], (*color, 0.8))
    under.fan([(left, line - 1 * ui), (left + 60 * ui * come, line - 1 * ui), (left + 56 * ui * come, line - 4 * ui), (left, line - 4 * ui)], (*color, 1))
    for k, (text, icon, action, what, tone) in enumerate(texts):
        x = _button(over, x, y, text, icon, action, what, s, tone, k == len(texts) - 1 and action != 'REMOVE') + 10 * s
    high = line - 16 * ui
    count, gap = max(min(int((right - left) / (330 * ui)), 3), 1), 18 * ui
    count = min(count, len(blocks := _blocks(front, row, state, color, lambda n: (right - left - gap * (n - 1)) / n, count, ui, region, (y0, high))))
    each = (right - left - gap * (count - 1)) / count
    head = _chain(body, front, row['id'], left, right, high + now['scroll'], (y0, high), color, ui, _smooth(age / 0.4))
    tall = head + guide.columns(body, front, blocks, left, each, gap, count, y0, high, age, now['scroll'] - head, ui)
    now['most'] = max(tall + 30 * ui - (high - y0), 0.0)
    box = left - 10 * ui, y0, x1, high + 6 * ui
    front.cut(box)
    scroll_bar(now, over, x1, y0, high, ui)
    return box


def _chain(under, over, key, x0, x1, y1, view, color, ui, come):
    """How a field works, from left to right, above the panels of its page. Returns how much height it takes."""
    steps = help_text.CHAINS.get(key)
    each = (x1 - x0) / len(steps) if steps else 0
    if each < 96 * ui:
        return 0.0
    size, room = 9.5 * ui, min(each - 24 * ui, 230 * ui)
    notes = [over.wrap(s[2], size, room) for s in steps]
    tall = (106 + 13 * max(map(len, notes))) * ui
    low, r = y1 - tall, 23 * ui
    if y1 < view[0] or low > view[1]:
        return tall + 18 * ui
    under.fade = over.fade = come
    holo.panel(under, x0, low, x1, y1, color, ui, 0.0, 12, fill=0.05)
    y = y1 - 38 * ui
    for k, (icon, name, _note_, *goes) in enumerate(steps):
        x = x0 + each * (k + 0.5)
        page = goes[0] if goes else None
        lit = _lit(('PAGE', page)) if page else 0.0
        if k + 1 < len(steps):
            a, b = x + r + 7 * ui, x + each - r - 7 * ui
            holo.beam(under, [(a, y), (b, y)], color, ui, 0.25)
            under.line([((a + b) / 2 - 4 * ui, y + 6 * ui), ((a + b) / 2 + 3 * ui, y), ((a + b) / 2 - 4 * ui, y - 6 * ui)], (*_mix(color, INK, 0.2), 0.9))
        holo.cell(under, x, y, r, color, max(lit, 0.12), 0.0, 0.26)
        over.icon(icon, x - 10 * ui, y - 10 * ui, 20 * ui, (*_mix(INK, color, 0.5), 1))
        name = over.fit(name, 11.5 * ui, each - 10 * ui, 0, True)
        over.text(x - over.wide(name, 11.5 * ui, 0, True) / 2, y - 44 * ui, name, 11.5 * ui, (*INK, 1), True)
        for n, line in enumerate(notes[k]):
            over.text(x - over.wide(line, size) / 2, y - (59 + 13 * n) * ui, line, size, (*_mix(SOFT, INK, 0.2), 1))
        if page:
            over.spot(x - each / 2 + 6 * ui, low + 4 * ui, x + each / 2 - 6 * ui, y1 - 4 * ui, 'PAGE', page)
    under.fade = over.fade = 1.0
    return tall + 18 * ui


def _blocks(front, row, state, color, width, count, ui, region, view):
    """The panels of a page. Their number decides how wide each is, so they are listed first."""
    if row['id'] in config_pages.PAGES:
        plans = config_pages.plans(row['id'])
        return form.panels(front, plans, row['id'], width(min(count, len(plans))), ui, region, view)
    plans, own = [], _own(row['id'])
    fault = extend.fault(row['id'])
    if state == 'SEPARATE':
        plans.append(("Runs as a separate add-on", "移行", 'NEXT', WARM, [
            ('TEXT', "You installed it before SimBlend had extensions, and it still works like that."),
            ('TEXT', "Move Over turns the separate add-on off and this one on. Its settings and files come along. You can then uninstall the old add-on in Blender's preferences.")]))
    if state == 'ASK':
        plans.append(("Before you turn it on", "確認", 'WARNING', WARM, [
            ('TEXT', "This extension does not come with SimBlend. Its code can do anything on this computer that you can, so allow it only if you trust where you got it."),
            ('TEXT', "If its files change later, it waits for your yes again."), ('BUTTON', "Look at Its Files", 'wm.path_open', {'filepath': row['path']}, "")]))
    if fault:
        rows = [('WARN', fault[0])]
        if fault[1]:
            rows += [('MONO', fault[1]), ('BUTTON', "Copy the Whole Error", 'flow_sim.extension_copy', {'key': row['id']}, "Copied")]
        plans.append(("What went wrong", "異常", 'WARNING', RED, rows))
    if own is not None:
        rows = own.page() if hasattr(own, 'page') else [('SET', p.identifier) for p in own.bl_rna.properties if not p.is_readonly and p.identifier not in {'name', 'rna_type'}]
        part = None
        for one in rows:
            if one[0] == 'TITLE' or part is None:
                part = []
                plans.append((one[1] if one[0] == 'TITLE' else "Settings", "設定", 'TUNE', color, part))
            if one[0] != 'TITLE':
                part.append(one)
    if row['about']:
        plans.append(("What it does", "機能", 'STATE', color, [('TEXT', t) for t in row['about'].split("\n") if t.strip()]))
    if row['id'] == updater.KEY:
        facts = None
    else:
        facts = [("Version", row['version'] or "Unknown"), ("Made by", row['author'] or "Unknown"), ("Where from", "Installed by you" if row['own'] else "Comes with SimBlend")]
    if facts:
        plans.append(("At a glance", "仕様", 'BOOK', color, [('FACT', *f) for f in facts] + ([('TEXT', "Turn it on to see its settings.")] if state == 'OFF' else [])))
    return form.panels(front, plans, row['id'], width(min(count, len(plans))), ui, region, view)


@timed("Extensions")
@views.here
def draw():
    context = bpy.context
    if context.space_data.tree_type != EDITOR:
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
    row = _find(now['page']) if now['page'] else None
    if row:
        box = _detail(under, over, body, front, row, room, region, ui)
    else:
        cards = _home(under, over, items, room, ui)
        over.cut(cards)
    back.draw(1.0)
    under.draw(1.2, clip=cards)
    if box:
        body.draw(1.2, clip=box)
        front.draw(1.4, clip=box)
    over.draw(1.4, clip=cards)
    items.draw(1.4)
    over.spots = front.spots + over.spots + items.spots
    _canvas[region.as_pointer()] = over


# ---- movement

def _switched(action, what):
    """Where a switch belongs."""
    if action == 'FOLD':
        return now[what]
    if action == 'SWITCH':
        return extend.is_on(what)
    own = _own(what[0])
    return bool(own and getattr(own, what[1], False))


def step(seconds):
    """Move everything on by that many seconds. Returns whether anything still moves."""
    now['clock'] += seconds
    busy, near = False, 1 - math.exp(-seconds * 11)
    if now['pick']:
        _ease.setdefault(now['pick'], 0.0)
    for what, value in list(_ease.items()):
        stays = what[0] == 'AT'
        goal = float(_switched(*what[1:])) if stays else 1.0 if what == now['pick'] else 0.0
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
    still = bpy.context.window_manager.flow_guide_still
    return busy or abs(move) >= 0.5 or now['clock'] - now['opened'] < 1.8 or now['clock'] - now['note'][2] < 9 and bool(now['note'][0]) \
        or not still and bool(now['page'] and now['page'] not in config_pages.PAGES or now['pick'] and now['pick'][0] == 'PAGE')


@timed("Extensions timer")
def _animate():
    found = places()
    if not found:
        return None
    return 1 / 40 if any(views.each(found, _step_on)) else 0.25


def _step_on(area):
    at = time.perf_counter()
    busy = step(min(at - now['tick'], 0.1))
    now['tick'] = at
    # What an extension tells on its page can change by itself, such as a download
    if now['page'] in config_pages.PAGES:
        told = config_pages.digest(config_pages.plans(now['page']))
    else:
        own = _own(now['page']) if now['page'] else None
        told = repr(own.page()) if own is not None and hasattr(own, 'page') else None
    mark = told, tuple((r['id'], extend.state(r)) for r in extend.rows())
    if busy or mark != now['mark']:
        now['mark'] = mark
        area.tag_redraw()
    return busy


# ---- what the buttons do

def go(page=None):
    form.leave()
    now.update(page=page, only=None, scroll=0.0, goal=0.0, pick=None, sure=False, note=("", False, 0.0), opened=now['clock'])
    redraw()


def click(context, action, what):
    sure, now['sure'] = now['sure'], False
    try:
        if form.click(action, what):
            pass
        elif action == 'PAGE':
            if what is None and now['page'] is None and now['clock'] - now['opened'] > 0.3:         # a click on the open one folds it too
                now['open'] = not now['open']
            else:
                now['open'] |= what is None
                go(what)
        elif action == 'NEWS':
            updater.fold(what)
        elif action == 'FOLD':
            if now['low']:
                now['only'] = "" if _open() == what else what
            else:
                now[what] = not now[what]
        elif action == 'SELECT':
            obj = context.scene.objects.get(what)
            if obj and context.mode == 'OBJECT' and obj.visible_get():
                for other in context.selected_objects:
                    other.select_set(False)
                obj.select_set(True)
                context.view_layer.objects.active = obj
                go(config_pages.PART)
            else:
                say(f"{what} can't be selected now. It is hidden, or Blender is not in Object Mode", True)
        elif action == 'LIVE':
            net = context.scene.flow_net
            net.live = not net.live
            _changed()
        elif action == 'STYLE':
            bpy.ops.flow_sim.style('EXEC_DEFAULT', True, domain=what[0], name=what[1])
        elif action == 'TAGS':
            bpy.ops.flow_sim.tag_style('EXEC_DEFAULT', True, name=what)
        elif action == 'SWITCH':
            on = not extend.is_on(what)
            extend.switch(what, on)
            say(f"{extend.find(what)['name']} is {'on' if on else 'off'}")
        elif action == 'ALLOW':
            extend.allow(what)
            extend.switch(what, True)
            say("Allowed and turned on")
        elif action == 'MOVE':
            extend.move_over(what)
            say("Moved over with its settings. You can uninstall the separate add-on now")
        elif action == 'RELOAD':
            extend.reload(what)
            say("Loaded again" if extend.is_on(what) else "Its files have changed, so look at them and allow them", not extend.is_on(what))
        elif action == 'REMOVE':
            if not sure:
                now['sure'] = True
            else:
                name = extend.find(what)['name']
                extend.remove(what)
                go()
                say(f"{name} is removed")
        elif action == 'INSTALL':
            bpy.ops.flow_sim.extension_install('INVOKE_DEFAULT')
        elif action == 'CHOOSE':
            own = _own(what[0])
            bpy.ops.flow_sim.extension_choose('INVOKE_DEFAULT', key=what[0], name=what[1], filepath=getattr(own, what[1]))
        elif action == 'DO':
            space, _dot, name = what[2].partition(".")
            if 'FINISHED' in getattr(getattr(bpy.ops, space), name)('INVOKE_DEFAULT', **dict(what[3])) and what[4]:
                say(what[4])
            if now['page'] not in config_pages.PAGES:
                extend.save()
    except (extend.ExtensionError, OSError, RuntimeError) as err:
        say(str(err).strip().split("\n")[0].removeprefix("Error: "), True)
    redraw()


def show(context, page=None, area=None):
    area = area or (context.area if context.area and context.area.type == 'NODE_EDITOR' else next(
        (a for a in context.screen.areas if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type in guide.own() | {guide.nodes.TREE}), None))
    if area is None:
        return False
    views.enter(area)
    if area.spaces.active.tree_type != EDITOR:
        extend.rows(True)
        guide.turn(area, EDITOR)
        now['opened'] = now['clock']
    if page:
        go(page)
    if now['page'] in config_pages.PAGES and _list(now['page']):
        now[_list(now['page'])] = True
    return True


class FlowExtensionTree(bpy.types.NodeTree):
    """What adds to SimBlend, with a switch and settings for each"""
    bl_idname = EDITOR
    bl_label = "Sim Config"
    bl_icon = 'PREFERENCES'


class FLOW_OT_extensions(bpy.types.Operator):
    bl_idname = "flow_sim.extensions"
    bl_label = "Sim Config"
    bl_description = "All settings: the simulation, the selected part, how it looks, extensions and updates"
    page: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        if show(context, self.page or None):
            return {'FINISHED'}
        # From Blender's preferences, or a workspace without a node editor: in a window of its own
        if bpy.app.background:
            return {'CANCELLED'}
        before = {w.as_pointer() for w in context.window_manager.windows}
        bpy.ops.wm.window_new()
        window = next((w for w in context.window_manager.windows if w.as_pointer() not in before), None)
        if window is None:
            return {'CANCELLED'}
        area = window.screen.areas[0]
        area.type = 'NODE_EDITOR'
        show(context, self.page or None, area)
        return {'FINISHED'}


class FLOW_OT_extension_install(bpy.types.Operator):
    bl_idname = "flow_sim.extension_install"
    bl_label = "Install Extension"
    bl_description = "Install an extension for SimBlend from a zip. It stays off until you allow it"
    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    filter_glob: bpy.props.StringProperty(default="*.zip", options={'HIDDEN'})

    def invoke(self, context, _event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, _context):
        try:
            key = extend.install(bpy.path.abspath(self.filepath))
        except (extend.ExtensionError, OSError) as err:
            say(str(err), True)
            self.report({'ERROR'}, str(err))
            return {'CANCELLED'}
        go(key)
        say("Installed. Allow it to turn it on")
        return {'FINISHED'}


class FLOW_OT_extension_choose(bpy.types.Operator):
    bl_idname = "flow_sim.extension_choose"
    bl_label = "Choose"
    bl_description = "Choose a file or folder"
    bl_options = {'INTERNAL'}
    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    key: bpy.props.StringProperty(options={'HIDDEN'})
    name: bpy.props.StringProperty(options={'HIDDEN'})

    def invoke(self, context, _event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, _context):
        own = _own(self.key)
        if own is None:
            return {'CANCELLED'}
        folder = own.bl_rna.properties[self.name].subtype == 'DIR_PATH'
        put(self.key, self.name, os.path.dirname(self.filepath) if folder and not os.path.isdir(self.filepath) else self.filepath)
        return {'FINISHED'}


class FLOW_OT_extension_copy(bpy.types.Operator):
    bl_idname = "flow_sim.extension_copy"
    bl_label = "Copy the Error"
    bl_description = "Copy what went wrong, for whoever made the extension"
    bl_options = {'INTERNAL'}
    key: bpy.props.StringProperty()

    def execute(self, context):
        fault = extend.fault(self.key)
        if fault:
            context.window_manager.clipboard = fault[1] or fault[0]
        return {'FINISHED'}


class FLOW_OT_extensions_watch(bpy.types.Operator):
    """Follows the mouse over the extensions, and ends when it leaves"""
    bl_idname = "flow_sim.extensions_watch"
    bl_label = "Sim Config"
    bl_options = {'INTERNAL'}
    seen = -1.0

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return space and space.type == 'NODE_EDITOR' and space.tree_type == EDITOR and context.region.type == 'WINDOW'

    def invoke(self, context, event):
        touch()
        cls = FLOW_OT_extensions_watch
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
        if not (0 <= x < self.region.width and 0 <= y < self.region.height):
            return None
        for other in area.regions:
            if other.type != 'WINDOW' and other.width > 1 and other.height > 1 \
                    and 0 <= event.mouse_x - other.x < other.width and 0 <= event.mouse_y - other.y < other.height:
                return None
        return x, y

    def cancel(self, _context):
        FLOW_OT_extensions_watch.seen = -1.0
        views.back(self.view)
        now['pick'] = now['hold'] = None

    def modal(self, context, event):
        views.back(self.view)
        spot = self._over(context, event)
        if spot is None:
            self.cancel(context)
            return {'FINISHED', 'PASS_THROUGH'}
        FLOW_OT_extensions_watch.seen = time.perf_counter()
        pen = _canvas.get(self.region.as_pointer())
        found = pen.hit(*spot) if pen else None
        pick = (found[4], found[5]) if found else None
        if pick != now['pick']:
            now['pick'] = pick
            self.area.tag_redraw()
        kind = event.type
        if now['hold']:                 # a slider is being dragged
            form.slide(now['hold'][1], now['hold'][0], spot[0], context.preferences.system.ui_scale)
            if kind == 'LEFTMOUSE' and event.value == 'RELEASE' or kind in {'ESC', 'RIGHTMOUSE'}:
                now['hold'] = None
                _changed()
            self.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if kind in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'TRACKPADPAN'}:
            move = 90 * context.preferences.system.ui_scale * (1 if kind == 'WHEELDOWNMOUSE' else -1)
            move = event.mouse_y - event.mouse_prev_y if kind == 'TRACKPADPAN' else move
            if added.roll(now, spot, move):
                self.area.tag_redraw()
            else:
                now['goal'] += move
            return {'RUNNING_MODAL'}
        if kind == 'LEFTMOUSE':
            if event.value in {'PRESS', 'DOUBLE_CLICK'} and pick and pick[0] == 'SLIDE':
                form.leave()
                now['hold'] = found[:4], pick[1]
                form.slide(pick[1], found[:4], spot[0], context.preferences.system.ui_scale)
                self.area.tag_redraw()
            elif event.value in {'PRESS', 'DOUBLE_CLICK'} and pick:
                with context.temp_override(area=self.area, region=self.region):
                    click(bpy.context, *pick)
                self.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if kind in {'ESC', 'BACK_SPACE', 'BUTTON4MOUSE'} and event.value == 'PRESS' and now['page'] and now['page'] not in config_pages.PAGES:
            go()
            return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}


def draw_header(layout, context):
    layout.prop(context.window_manager, "flow_guide_still", text="", icon='PAUSE')
    full = layout.operator("screen.screen_full_area", text="Normal Size" if context.screen.show_fullscreen else "Fill Window",
                           icon='FULLSCREEN_EXIT' if context.screen.show_fullscreen else 'FULLSCREEN_ENTER')
    full.use_hide_panels = False


CLASSES = (*config_pages.CLASSES, FlowExtensionTree, FLOW_OT_extensions, FLOW_OT_extension_install, FLOW_OT_extension_choose, FLOW_OT_extension_copy, FLOW_OT_extensions_watch)
_handles, _keys = [], []


def start():
    if not bpy.app.background:
        _handles.append(bpy.types.SpaceNodeEditor.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL'))
    keys = bpy.context.window_manager.keyconfigs.addon
    if keys:
        table = keys.keymaps.new(name="Node Editor", space_type='NODE_EDITOR')
        for kind, value in (('MOUSEMOVE', 'ANY'), ('LEFTMOUSE', 'PRESS'), ('WHEELUPMOUSE', 'PRESS'), ('WHEELDOWNMOUSE', 'PRESS')):
            _keys.append((table, table.keymap_items.new(FLOW_OT_extensions_watch.bl_idname, kind, value, head=True)))


def stop():
    FLOW_OT_extensions_watch.seen = -1.0
    if bpy.app.timers.is_registered(_animate):
        bpy.app.timers.unregister(_animate)
    for _window, area in places():
        guide.leave(area)
    for table, item in _keys:
        table.keymap_items.remove(item)
    _keys.clear()
    for handle in _handles:
        bpy.types.SpaceNodeEditor.draw_handler_remove(handle, 'WINDOW')
    _handles.clear()
    now.update(page=config_pages.SIM, pick=None, hold=None)
    _canvas.clear()
    _ease.clear()
