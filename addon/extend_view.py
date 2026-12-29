# SPDX-License-Identifier: GPL-3.0-or-later
"""The Extensions tab: what adds to SimBlend, with a switch, a page and the settings of each."""
import math
import os
import time

import bpy

from . import extend, field, guide, guide_text, holo, updater
from .canvas import ICONS, Canvas, margins, stencil
from .canvas import step as step_of
from .guide import CYAN, ICE, INK, SOFT, WARM, WHITE, _mix, _smooth
from .pace import timed, touch

EDITOR = 'FlowExtensionTree'
RED, GREEN, GREY = (0.88, 0.22, 0.24), (0.1, 0.68, 0.5), (0.6, 0.68, 0.76)
STATES = {'ON': ("ON", GREEN), 'OFF': ("OFF", GREY), 'FAULT': ("STOPPED BY AN ERROR", RED), 'ASK': ("WAITS FOR YOUR YES", WARM), 'SEPARATE': ("SEPARATE ADD-ON", WARM),
          'READY': ("UPDATE READY", WARM), 'NEWEST': ("NO NEWER ONE FOUND", GREEN)}
TONES = {'flow_controller': (0.5, 0.42, 0.95), 'flow_ai': (0.95, 0.5, 0.2), 'flow_aquaponics': (0.1, 0.65, 0.55)}
RAIL = 196

now = {'page': None, 'pick': None, 'scroll': 0.0, 'goal': 0.0, 'most': 0.0, 'opened': 0.0, 'clock': 0.0, 'tick': 0.0, 'sure': False, 'note': ("", False, 0.0), 'mark': None}
_ease, _canvas = {}, {}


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
    return updater.row() if key == updater.KEY else extend.find(key)


def _state(row):
    return row.get('state') or extend.state(row)


def _own(key):
    """The settings of a page."""
    return updater.settings() if key == updater.KEY else extend.settings(key)


def color_of(row):
    return TONES.get(row['id'], CYAN)


# ---- drawing

def _button(pen, x, y, text, icon, action, what, ui, color=CYAN, strong=False):
    return guide._button(pen, x, y, text, icon, action, what, ui, color, strong, _lit((action, what)))


def _across(pen, texts, ui):
    return sum(pen.wide(t[0], 11.5 * ui, 0, True) + 50 * ui for t in texts) - 10 * ui


def _toggle(pen, x, y, on, action, what, ui, color=GREEN):
    """A switch, 40 wide and 20 high."""
    lit, k = _lit((action, what)), _ease.setdefault(('AT', action, what), 1.0 if on else 0.0)
    if lit > 0.02:
        pen.box(x - 3 * ui, y - 3 * ui, x + 43 * ui, y + 23 * ui, (*color, 0.16 * lit), 13 * ui)
    pen.box(x, y, x + 40 * ui, y + 20 * ui, (*_mix((0.9, 0.94, 0.97), color, k), 1), 10 * ui, (*_mix(GREY, color, k), 1))
    at = x + (10 + 20 * k) * ui
    pen.circle(at, y + 10 * ui, 7.5 * ui, (*WHITE, 1), 20)
    pen.line([(at + 7.5 * ui * math.cos(j * math.pi / 10), y + 10 * ui + 7.5 * ui * math.sin(j * math.pi / 10)) for j in range(20)], (*_mix(GREY, color, k), 1), True)
    pen.spot(x - 4 * ui, y - 4 * ui, x + 44 * ui, y + 24 * ui, action, what)


def _sign(pen, row, x, y, size, color):
    """The symbol of an extension, in a square of that size."""
    key = row['icon']
    if key in guide_text.SYMBOLS:
        pen.shape(guide_text.SYMBOLS[key], x, y, size, color)
    else:
        pen.icon(key if key in ICONS else 'LINKS', x, y, size, color)


def _rail(pen, x0, y0, x1, y1, ui):
    pen.fan([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (1, 1, 1, 0.75), low=(1, 1, 1, 0.35))
    pen.line([(x1, y0), (x1, y1)], (*CYAN, 0.35))
    top = guide.heading(pen, x0 + 22 * ui, x1 - 22 * ui, y0, y1, "EXTENSIONS", "拡張機能", ui)
    rows = [(None, "All Extensions", CYAN, None)] + [(r['id'], r['name'], color_of(r), extend.state(r)) for r in extend.rows()]
    rows.append((updater.KEY, "Updates", CYAN, _state(updater.row())))
    tall = min(max((top - y0 - 14 * ui) / len(rows), 20 * ui), 40 * ui)
    a, c = x0 + 14 * ui, x1 - 14 * ui
    for n, (key, title, color, state) in enumerate(rows):
        high = top - n * tall
        low, chosen, lit = high - tall + 5 * ui, now['page'] == key, _lit(('PAGE', key))
        if low < y0:
            break
        k = max(lit * 0.6, 1.0 if chosen else 0.0)
        if k > 0.01:
            pen.fan([(a, low), (c - 8 * ui, low), (c, (low + high) / 2), (c - 8 * ui, high), (a, high)], (*color, 0.26 * k), low=(*color, 0.1 * k))
        pen.box(a, low, a + (3 + 2 * k) * ui, high, (*color, 0.55 + 0.45 * k))
        middle = (low + high) / 2 - 4 * ui
        pen.text(a + (14 + 4 * lit) * ui, middle, pen.fit(title, 11.5 * ui, c - a - 44 * ui, 0, chosen), 11.5 * ui, (*_mix(SOFT, INK, 0.45 + 0.55 * k), 1), chosen)
        if state:
            pen.circle(c - 18 * ui, middle + 4 * ui, 4 * ui, (*STATES[state][1], 1), 16)
        pen.spot(a, low, c, high, 'PAGE', key)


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
        _toggle(over, x1 - 60 * ui, y0 + 11 * ui, state == 'ON', 'SWITCH', key, ui)
    else:
        text = "Move Over" if state == 'SEPARATE' else "Look at It"
        size = over.wide(text, 11.5 * ui, 0, True) + 40 * ui
        _button(over, x1 - 18 * ui - size, y0 + 8.5 * ui, text, 'NEXT', 'PAGE', key, ui, WARM, True)


def _home(under, over, items, room, ui):
    x0, y0, x1, y1 = room
    edge, gap, bar = 28 * ui, 20 * ui, y1 - 54 * ui
    items.fan([(x0, bar), (x1, bar), (x1, y1), (x0, y1)], (1, 1, 1, 0.9), low=(1, 1, 1, 0.82))
    items.line([(x0 + edge, bar), (x1 - edge, bar)], (*CYAN, 0.4))
    texts = [("Install from a File", 'PLUS', 'INSTALL', "", WARM)]
    small = min((x1 - x0 - 2 * edge) / max(_across(items, texts, ui), 1), 1.0) * ui
    x = x0 + edge
    for text, icon, action, what, color in texts:
        x = _button(items, x, y1 - 27 * ui - 12 * small, text, icon, action, what, small, color, True) + 10 * small
    wide = x1 - edge - x - 10 * ui
    if wide > 120 * ui and not _note(items, x + 10 * ui, y1 - 31 * ui, wide, ui):
        items.text(x + 10 * ui, y1 - 31 * ui, items.fit("Click an extension for its settings", 10.5 * ui, wide), 10.5 * ui, (*SOFT, 1))
    rows = extend.rows()
    s = ui
    for more in (1.4, 1.25, 1.1, 1.0):
        s = min(ui * more, max((bar - y0 - 1.7 * edge) / 150, 0.45 * ui))        # a card with its switch always fits into a low editor
        count = min(max(int((x1 - x0 - 2 * edge + gap) / (350 * s)), 1), 4)
        tall = 150 * s
        high = math.ceil(len(rows) / count) * (tall + gap) - gap + 2 * edge
        if high <= bar - y0:
            break
    each = min((x1 - x0 - 2 * edge - gap * (count - 1)) / count, 520 * s)
    now['most'] = max(high - (bar - y0), 0.0)
    for k, row in enumerate(rows):
        x, y = x0 + edge + (k % count) * (each + gap), bar - edge + 6 * ui - tall - (k // count) * (tall + gap) + now['scroll']
        if y > bar or y + tall < y0:
            continue
        come = _smooth((now['clock'] - now['opened'] - 0.05 * k) / 0.35)
        _card(under, over, row, x, y - (1 - come) * 18 * ui, each, tall, s, come)
    if now['most'] == 0:
        _hub(under, over, rows, x0 + edge, y0 + 20 * ui, x1 - edge, bar - high + edge - 14 * ui, ui)
    _scroll(items, x1, y0, bar, ui)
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


def _scroll(pen, x1, y0, y1, ui):
    if now['most'] > 1:
        tall = y1 - y0 - 12 * ui
        size = tall * tall / (tall + now['most'])
        high = y1 - 6 * ui - (tall - size) * now['scroll'] / now['most']
        pen.box(x1 - 9 * ui, high - size, x1 - 6 * ui, high, (*CYAN, 0.7), 1.5 * ui)


def _buttons(row, state):
    key, color = row['id'], color_of(row)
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
    age, edge, color, state = now['clock'] - now['opened'], 28 * ui, color_of(row), _state(row)
    left, right, texts = x0 + edge, x1 - edge, _buttons(row, state)
    top, slide, total = y1 - edge - 18 * ui, (1 - _smooth(age / 0.3)) * 30 * ui, _across(over, texts, ui)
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
    text, tone = STATES[state]
    if end + over.wide(text, 9 * ui) + 60 * ui < (x if top == title else right):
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
    tall = guide.columns(body, front, blocks, left, each, gap, count, y0, high, age, now['scroll'], ui)
    now['most'] = max(tall + edge - (high - y0), 0.0)
    box = left - 10 * ui, y0, x1, high + 6 * ui
    front.cut(box)
    _scroll(over, x1, y0, high, ui)
    return box


def _blocks(front, row, state, color, width, count, ui, region, view):
    """The panels of a page. Their number decides how wide each is, so they are listed first."""
    size, step = 11 * ui, 16 * ui
    ink, plans, own = (*_mix(INK, SOFT, 0.35), 1), [], _own(row['id'])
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
    wide = width(min(count, len(plans))) - 32 * ui
    out = []
    for title, jp, icon, tone, rows in plans:
        made = [_line(front, one, row, own, wide, tone, ui, size, step, ink, region, view) for one in rows]

        def fill(x, y, right, made=made):
            for tall, paint in made:
                paint(x, y, right)
                y -= tall
        out.append((title, jp, icon, tone, 35 * ui + sum(m[0] for m in made) + 12 * ui, fill))
    return out


def _line(front, one, row, own, wide, tone, ui, size, step, ink, region, view):
    """(height, what draws it from its upper left corner) of one line of a panel."""
    kind = one[0]
    if kind in {'TEXT', 'WARN', 'GOOD', 'MONO'}:
        indent = 0 if kind in {'TEXT', 'MONO'} else 20 * ui
        text = one[1]
        if kind == 'MONO':
            lines = [part for line in [t for t in text.rstrip().split("\n") if t.strip(" ~^")][-7:] for part in (front.wrap(line.strip(), size * 0.9, wide) or [""])]
        else:
            lines = front.wrap(text, size, wide - indent)

        def paint(x, y, _right):
            if indent:
                front.icon('WARNING' if kind == 'WARN' else 'CHECK', x, y - 12.5 * ui, 11 * ui, (*(WARM if kind == 'WARN' else GREEN), 1))
            for k, line in enumerate(lines):
                front.text(x + indent, y - (k + 1) * step + 4 * ui, line, size * (0.9 if kind == 'MONO' else 1), (*_mix(WARM, INK, 0.55), 1) if kind == 'WARN' else ink)
        return len(lines) * step + 9 * ui, paint
    if kind == 'FACT':
        values = front.wrap(one[2], size, wide * 0.6)

        def paint(x, y, _right):
            front.text(x, y - step + 4 * ui, one[1], size, (*SOFT, 1))
            for k, line in enumerate(values):
                front.text(x + wide * 0.38, y - (k + 1) * step + 4 * ui, line, size, (*INK, 1))
        return len(values) * step + 6 * ui, paint
    if kind == 'BUTTON':
        what = row['id'], one[1], one[2], tuple(sorted(one[3].items())), one[4] if len(one) > 4 else ""
        s = min(wide / max(front.wide(one[1], 11.5 * ui, 0, True) + 40 * ui, 1), 1.0) * ui

        def paint(x, y, _right):
            _button(front, x, y - 28 * ui, one[1], 'NEXT', 'DO', what, s, tone)
        return 38 * ui, paint
    return _setting(front, one[1], row, own, wide, tone, ui, size, step, region, view)


def _setting(front, name, row, own, wide, tone, ui, size, step, region, view):
    prop, what = own.bl_rna.properties[name], (row['id'], name)
    hint = front.wrap(prop.description, 9.5 * ui, wide) if prop.description else []
    small, deep = 13 * ui, 13 * ui * len(hint)

    def describe(x, y):
        for k, line in enumerate(hint):
            front.text(x, y - (k + 1) * small + 3 * ui, line, 9.5 * ui, (*SOFT, 1))
    if prop.type == 'BOOLEAN':
        title = front.wrap(prop.name, size, wide - 60 * ui) or [name]

        def paint(x, y, _right):
            for k, line in enumerate(title):
                front.text(x, y - (k + 1) * step + 2 * ui, line, size, (*INK, 1), True)
            _toggle(front, x + wide - 42 * ui, y - 19 * ui, getattr(own, name), 'FLIP', what, ui, tone)
            describe(x, y - max(len(title) * step, 20 * ui) - 2 * ui)
        return max(len(title) * step, 20 * ui) + deep + 14 * ui, paint
    if prop.type == 'ENUM':
        chips, x, y = [], 0.0, 0
        for item in prop.enum_items:
            long = min(front.wide(item.name, size) + 24 * ui, wide)
            if x and x + long > wide:
                x, y = 0.0, y + 1
            chips.append((item, x, y, long))
            x += long + 7 * ui
        chosen = next((i for i in prop.enum_items if i.identifier == getattr(own, name)), None)
        hint = front.wrap(chosen.description or prop.description, 9.5 * ui, wide) if chosen and (chosen.description or prop.description) else []
        deep = small * len(hint)

        def paint(x, top, _right):
            front.text(x, top - step + 2 * ui, prop.name, size, (*INK, 1), True)
            for item, dx, k, long in chips:
                low, on, lit = top - step - 8 * ui - 24 * ui - k * 30 * ui, item == chosen, _lit(('PICK', (*what, item.identifier)))
                front.box(x + dx, low, x + dx + long, low + 24 * ui, (*_mix(WHITE, tone, 0.9 if on else 0.3 * lit), 1), 12 * ui, (*tone, 0.9))
                front.text(x + dx + 12 * ui, low + 8 * ui, front.fit(item.name, size, long - 20 * ui), size, (*(WHITE if on else INK), 1), on)
                front.spot(x + dx, low, x + dx + long, low + 24 * ui, 'PICK', (*what, item.identifier))
            describe(x, top - step - 10 * ui - (y + 1) * 30 * ui)
        return step + 12 * ui + (y + 1) * 30 * ui + deep + 10 * ui, paint
    path, key = prop.subtype in {'FILE_PATH', 'DIR_PATH'}, ('EXTENSION', *what)
    room = wide - (104 * ui if path else 0)

    def paint(x, y, _right):
        front.text(x, y - step + 2 * ui, prop.name, size, (*INK, 1), True)
        spot = x, y - step - 34 * ui, x + room, y - step - 6 * ui
        if field.now['key'] == key:
            field.now['box'] = region.x + spot[0], region.y + max(spot[1], view[0]), region.x + spot[2], region.y + min(spot[3], view[1])
        else:
            field.kept[key] = _shown(own, prop)
        field.draw(front, spot, ui, key, "Empty" if prop.type == 'STRING' else "", 11, prop.subtype == 'PASSWORD')
        front.spot(*spot, 'WRITE', what)
        if path:
            _button(front, x + room + 10 * ui, y - step - 32 * ui, "Choose", 'BOOK', 'CHOOSE', what, ui, tone)
        describe(x, y - step - 37 * ui)
    return step + 40 * ui + deep + 10 * ui, paint


def _shown(own, prop):
    value = getattr(own, prop.identifier)
    if prop.type == 'FLOAT':
        return f"{value:.6g}"
    return str(value) if prop.type in {'STRING', 'INT'} else ", ".join(f"{v:g}" for v in value) if getattr(prop, 'is_array', False) else str(value)


@timed("Extensions")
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
        or not still and bool(now['page'] or now['pick'] and now['pick'][0] == 'PAGE')


@timed("Extensions timer")
def _animate():
    if not places():
        return None
    at = time.perf_counter()
    busy = step(min(at - now['tick'], 0.1))
    now['tick'] = at
    # What an extension tells on its page can change by itself, such as a download
    own = _own(now['page']) if now['page'] else None
    mark = repr(own.page()) if own is not None and hasattr(own, 'page') else None, tuple((r['id'], extend.state(r)) for r in extend.rows())
    if busy or mark != now['mark']:
        now['mark'] = mark
        redraw()
    return 1 / 40 if busy else 0.25


# ---- what the buttons do

def go(page=None):
    if field.now['key'] and field.now['key'][0] == 'EXTENSION':
        _finish()
    now.update(page=page, scroll=0.0, goal=0.0, pick=None, sure=False, note=("", False, 0.0), opened=now['clock'])
    redraw()


def put(key, name, value):
    """Change a setting. Returns whether that was possible."""
    own = _own(key)
    if own is None:
        return False
    prop = own.bl_rna.properties[name]
    try:
        if prop.type in {'INT', 'FLOAT'}:
            many = getattr(prop, 'is_array', False)
            found = [float(t) for t in str(value).replace(",", " ").split()] if many else float(str(value).strip().replace(",", "."))
            if not all(map(math.isfinite, found if many else [found])):
                raise ValueError
            value = ([round(v) for v in found] if many else round(found)) if prop.type == 'INT' else found
        if prop.subtype == 'PASSWORD':
            value = value.strip()
        setattr(own, name, value)
    except (TypeError, ValueError, OverflowError):
        say(f"{prop.name} can't be that", True)
        return False
    extend.save()
    redraw()
    return True


def write(what):
    own = _own(what[0])
    if own is None:
        return
    key = ('EXTENSION', *what)
    field.kept[key] = _shown(own, own.bl_rna.properties[what[1]])

    def done(text):
        field.now['text'] = text
        _finish()
    field.begin(key, done, closed=lambda: _store(what), blank=True, secret=own.bl_rna.properties[what[1]].subtype == 'PASSWORD')


def _store(what):
    text = field.kept.pop(('EXTENSION', *what), None)
    own = _own(what[0])
    if text is not None and own is not None and text != _shown(own, own.bl_rna.properties[what[1]]):
        put(*what, text)


def _finish():
    what = field.now['key'][1:]
    field.stop()
    _store(what)


def click(context, action, what):
    sure, now['sure'] = now['sure'], False
    try:
        if action == 'PAGE':
            go(what)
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
        elif action == 'FLIP':
            put(*what, not getattr(_own(what[0]), what[1]))
        elif action == 'PICK':
            put(*what)
        elif action == 'WRITE':
            if field.now['key'] != ('EXTENSION', *what):
                write(what)
        elif action == 'CHOOSE':
            own = _own(what[0])
            bpy.ops.flow_sim.extension_choose('INVOKE_DEFAULT', key=what[0], name=what[1], filepath=getattr(own, what[1]))
        elif action == 'DO':
            space, _dot, name = what[2].partition(".")
            if 'FINISHED' in getattr(getattr(bpy.ops, space), name)('INVOKE_DEFAULT', **dict(what[3])) and what[4]:
                say(what[4])
            extend.save()
    except (extend.ExtensionError, OSError, RuntimeError) as err:
        say(str(err).strip().split("\n")[0].removeprefix("Error: "), True)
    redraw()


def show(context, page=None, area=None):
    area = area or (context.area if context.area and context.area.type == 'NODE_EDITOR' else next(
        (a for a in context.screen.areas if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type in guide.own() | {guide.nodes.TREE}), None))
    if area is None:
        return False
    if area.spaces.active.tree_type != EDITOR:
        extend.rows(True)
        guide.turn(area, EDITOR)
        now['opened'] = now['clock']
    if page:
        go(page)
    return True


class FlowExtensionTree(bpy.types.NodeTree):
    """What adds to SimBlend, with a switch and settings for each"""
    bl_idname = EDITOR
    bl_label = "Extensions"
    bl_icon = 'PLUGIN'


class FLOW_OT_extensions(bpy.types.Operator):
    bl_idname = "flow_sim.extensions"
    bl_label = "Extensions"
    bl_description = "Turn extensions of SimBlend on or off, change their settings, and install more"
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
    bl_label = "Extensions"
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
        now['pick'] = None

    def modal(self, context, event):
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
        if kind in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'TRACKPADPAN'}:
            move = 90 * context.preferences.system.ui_scale * (1 if kind == 'WHEELDOWNMOUSE' else -1)
            now['goal'] += event.mouse_y - event.mouse_prev_y if kind == 'TRACKPADPAN' else move
            return {'RUNNING_MODAL'}
        if kind == 'LEFTMOUSE':
            if event.value in {'PRESS', 'DOUBLE_CLICK'} and pick:
                with context.temp_override(area=self.area, region=self.region):
                    click(bpy.context, *pick)
                self.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if kind in {'ESC', 'BACK_SPACE', 'BUTTON4MOUSE'} and event.value == 'PRESS' and now['page']:
            go()
            return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}


def draw_header(layout, context):
    layout.prop(context.window_manager, "flow_guide_still", text="", icon='PAUSE')
    full = layout.operator("screen.screen_full_area", text="Normal Size" if context.screen.show_fullscreen else "Fill Window",
                           icon='FULLSCREEN_EXIT' if context.screen.show_fullscreen else 'FULLSCREEN_ENTER')
    full.use_hide_panels = False


CLASSES = (FlowExtensionTree, FLOW_OT_extensions, FLOW_OT_extension_install, FLOW_OT_extension_choose, FLOW_OT_extension_copy, FLOW_OT_extensions_watch)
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
    now.update(page=None, pick=None)
    _canvas.clear()
    _ease.clear()
