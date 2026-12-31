# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings on the pages that are drawn: switches, choices, numbers and buttons, made from the properties themselves."""
import math

import bpy

from . import field, guide, help_text, holo, views
from .guide import CYAN, INK, SOFT, WARM, WHITE, _mix

TINTS = {'COLOR', 'COLOR_GAMMA'}
GREEN, GREY = (0.1, 0.68, 0.5), (0.6, 0.68, 0.76)
# The one list that is open in a view: its id, how far it is scrolled, what was typed, and where its line was drawn last
drops = views.Own({'open': None, 'at': 0.0, 'text': "", 'spot': None}, ())


def _subtype(prop):
    """Blender warns about the subtype of a length, which has none."""
    return 'NONE' if getattr(prop, 'unit', 'NONE') == 'LENGTH' else prop.subtype


def scroll_bar(now, pen, x1, y0, y1, ui):
    if now['most'] > 1:
        tall = y1 - y0 - 12 * ui
        size = tall * tall / (tall + now['most'])
        high = y1 - 6 * ui - (tall - size) * now['scroll'] / now['most']
        pen.box(x1 - 9 * ui, high - size, x1 - 6 * ui, high, (*CYAN, 0.7), 1.5 * ui)


def _is_added(key):
    """Whether these settings belong to an extension, on a page of a tab."""
    return isinstance(key, str) and key.startswith("EXT:")


def _added(_key):
    from . import added
    return added


def close_list():
    drops.update(open=None, spot=None, at=0.0, text="")
    if field.now['key'] and field.now['key'][:2] == ('DROP', views.key()):
        field.now['closed'] = None
        field.stop()


def matches(groups, text):
    """The choices of a list that have all the words in their name, note or group: [(group, [choice])]."""
    words = text.lower().replace(",", " ").split()
    out = [(title, [c for c in some if all(w in f"{title} {c[0]} {c[1]}".lower() for w in words)]) for title, some in groups]
    return [row for row in out if row[1]]


def choices(own, key, name, title=None):
    """The line DROP for a setting that is a choice."""
    items = own.bl_rna.properties[name].enum_items
    now_ = next((i for i in items if i.identifier == getattr(own, name)), items[0])
    return 'DROP', (key, name), title or own.bl_rna.properties[name].name, now_.name, now_.description, \
        [("", [(i.name, i.description, i == now_, 'PICK', (key, name, i.identifier)) for i in items])]


def meaning(key, own, prop):
    """(symbol, what a setting does, when to change it, a plainer name) of a setting of the simulation."""
    kind = {'FlowPart': 'PART', 'FlowLoads': 'LOADS', 'FlowLoad': 'PIECE', 'FlowTags': 'TAGS', 'FlowJoint': 'JOINT'}.get(own.bl_rna.identifier, "")
    name, role = prop.identifier, getattr(own, 'role', "") if kind == 'PART' else ""
    found = help_text.SETTINGS.get((role, name)) or help_text.SETTINGS.get((kind, name))
    if found is None and (own.bl_rna.identifier not in {'FlowLook', 'FlowTags'} or name in {'speed', 'tint', 'tint_color', 'lines'}):       # their other names mean something else
        found = help_text.SETTINGS.get(name)
    if found is None:
        color = prop.type != 'POINTER' and prop.subtype in TINTS
        found = help_text.SYMBOLS.get(name, 'STATE' if color else 'TUNE'), prop.description, ""
    return (*found, "")[:4]


class Form:
    """The settings of one page. ease: how much each thing glows. own(key): what has the settings of a part of the page.
    after(): called when something has changed. say(text, bad): tells the user."""

    def __init__(self, name, ease, own, after, say, steps=None, explain=None):
        """steps: {setting: how much its minus and plus change it}. explain(key): whether its settings get a symbol and are explained."""
        self.explain = explain or (lambda key: False)
        self.name, self.ease, self.after, self.say, self.steps = name, ease, after, say, steps or {}
        self.own = lambda key: _added(key).own(key) if _is_added(key) else own(key)

    def lit(self, what):
        return self.ease.get(what, 0.0)

    def button(self, pen, x, y, text, icon, action, what, ui, color=CYAN, strong=False):
        return guide._button(pen, x, y, text, icon, action, what, ui, color, strong, self.lit((action, what)))

    def toggle(self, pen, x, y, on, action, what, ui, color=GREEN):
        """A switch, 40 wide and 20 high."""
        lit, k = self.lit((action, what)), self.ease.setdefault(('AT', action, what), 1.0 if on else 0.0)
        if lit > 0.02:
            pen.box(x - 3 * ui, y - 3 * ui, x + 43 * ui, y + 23 * ui, (*color, 0.16 * lit), 13 * ui)
        pen.box(x, y, x + 40 * ui, y + 20 * ui, (*_mix((0.9, 0.94, 0.97), color, k), 1), 10 * ui, (*_mix(GREY, color, k), 1))
        at = x + (10 + 20 * k) * ui
        pen.circle(at, y + 10 * ui, 7.5 * ui, (*WHITE, 1), 20)
        pen.line([(at + 7.5 * ui * math.cos(j * math.pi / 10), y + 10 * ui + 7.5 * ui * math.sin(j * math.pi / 10)) for j in range(20)], (*_mix(GREY, color, k), 1), True)
        pen.spot(x - 4 * ui, y - 4 * ui, x + 44 * ui, y + 24 * ui, action, what)

    def panels(self, front, plans, key, wide, ui, region, view):
        """What guide.columns() draws, from [(title, small title, icon, color, lines)] and the width of a column."""
        size, step, own = 11 * ui, 16 * ui, self.own(key)
        drops['spot'] = None
        ink, out = (*_mix(INK, SOFT, 0.35), 1), []
        for title, jp, icon, tone, rows in plans:
            made = [self.line(front, one, key, own, wide - 32 * ui, tone, ui, size, step, ink, region, view) for one in rows]

            def fill(x, y, right, made=made):
                for tall, paint in made:
                    paint(x, y, right)
                    y -= tall
            out.append((title, jp, icon, tone, 35 * ui + sum(m[0] for m in made) + 12 * ui, fill))
        return out

    def line(self, front, one, key, own, wide, tone, ui, size, step, ink, region, view):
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
        if kind == 'VALUE':                 # a number with its symbol and its name: (symbol, name, value)
            values = front.wrap(one[3], size, wide * 0.54)

            def paint(x, y, _right):
                front.icon(one[1], x + 1 * ui, y - step + 2.5 * ui, 12 * ui, (*_mix(tone, INK, 0.3), 1))
                front.text(x + 22 * ui, y - step + 4 * ui, front.fit(one[2], size, wide * 0.44 - 26 * ui), size, (*SOFT, 1))
                for k, line in enumerate(values):
                    front.text(x + wide * 0.44, y - (k + 1) * step + 4 * ui, line, size, (*INK, 1), True)
                front.box(x + 22 * ui, y - len(values) * step - 3 * ui, x + wide, y - len(values) * step - 2.2 * ui, (*tone, 0.14))
            return len(values) * step + 8 * ui, paint
        if kind == 'GO':
            return self.leads(front, one, wide, tone, ui, size, step)
        if kind == 'FACT':
            values = front.wrap(one[2], size, wide * 0.6)

            def paint(x, y, _right):
                front.text(x, y - step + 4 * ui, one[1], size, (*SOFT, 1))
                for k, line in enumerate(values):
                    front.text(x + wide * 0.38, y - (k + 1) * step + 4 * ui, line, size, (*INK, 1))
            return len(values) * step + 6 * ui, paint
        if kind == 'BUTTON':
            what = key, one[1], one[2], tuple(sorted(one[3].items())), one[4] if len(one) > 4 else ""
            s = min(wide / max(front.wide(one[1], 11.5 * ui, 0, True) + 40 * ui, 1), 1.0) * ui

            def paint(x, y, _right):
                self.button(front, x, y - 28 * ui, one[1], 'NEXT', 'DO', what, s, tone)
            return 38 * ui, paint
        if kind == 'ACT':                   # buttons of the page itself: (text, icon, action, what), as many beside each other as fit
            rows, x, y = [], 0.0, 0
            for text, icon, action, what in one[1]:
                long = front.wide(text, 11.5 * ui, 0, True) + 40 * ui
                if x and x + long > wide:
                    x, y = 0.0, y + 1
                rows.append((x, y, text, icon, action, what))
                x += long + 8 * ui

            def paint(x, y, _right):
                for dx, k, text, icon, action, what in rows:
                    self.button(front, x + dx, y - (28 + 32 * k) * ui, text, icon, action, what, ui, tone)
            return (38 + 32 * y) * ui, paint
        if kind == 'RANGE':                 # from a lowest to a highest value: (title, low, high, end of the scale, single values, text, note, whether they are the user's)
            _k, title, low, high, top, dots, text, note, own_ = one
            glow = GREEN if own_ else tone

            def paint(x, y, _right):
                front.text(x, y - step + 2 * ui, title, size, (*INK, 1), True)
                front.text(x + wide - front.wide(text, size, 0, True), y - step + 2 * ui, text, size, (*_mix(glow, INK, 0.45), 1), True)
                line, a, b = y - step - 11 * ui, x + wide * low / top, x + wide * high / top
                front.box(x, line - 3.5 * ui, x + wide, line + 3.5 * ui, (*_mix(WHITE, GREY, 0.28), 1), 3.5 * ui)
                a, b = min(a, b - 5 * ui), max(b, a + 5 * ui)
                front.box(a - 3 * ui, line - 6.5 * ui, b + 3 * ui, line + 6.5 * ui, (*glow, 0.18), 6.5 * ui)
                front.fan([(a, line - 3.5 * ui), (b, line - 3.5 * ui), (b, line + 3.5 * ui), (a, line + 3.5 * ui)], (*glow, 1), low=(*_mix(glow, WHITE, 0.45), 1))
                for end in (a, b):
                    front.box(end - 1 * ui, line - 7 * ui, end + 1 * ui, line + 7 * ui, (*_mix(glow, INK, 0.35), 1))
                for value in dots:
                    at = x + wide * min(value / top, 1)
                    front.circle(at, line, 4.5 * ui, (*WHITE, 1), 16)
                    front.circle(at, line, 3 * ui, (*WARM, 1), 14)
                front.text(x, line - 21 * ui, note, 9 * ui, (*SOFT, 1))
            return step + 41 * ui, paint
        if kind == 'TESTED':                # a result of the user, and a button that removes it: (number, title, what it tells)
            lines = front.wrap(one[3], 10 * ui, wide - 40 * ui)

            def paint(x, y, _right):
                front.text(x, y - step + 3 * ui, one[2], size, (*INK, 1), True)
                for k, line in enumerate(lines):
                    front.text(x, y - step - (12 + 14 * k) * ui, line, 10 * ui, ink)
                a, low, lit = x + wide - 26 * ui, y - 28 * ui, self.lit(('TEST_DROP', one[1]))
                front.box(a, low, a + 24 * ui, low + 24 * ui, (*_mix(WHITE, WARM, 0.35 * lit), 1), 12 * ui, (*WARM, 0.9))
                front.icon('MINUS', a + 7.5 * ui, low + 7.5 * ui, 9 * ui, (*INK, 1))
                front.spot(a, low, a + 24 * ui, low + 24 * ui, 'TEST_DROP', one[1])
            return step + (12 + 14 * len(lines)) * ui, paint
        if kind == 'DROP':                  # one of many: (id, title, what is chosen, a note about it, [(group, [(text, note, whether it is on, action, what)])])
            return self.dropdown(front, one, wide, tone, ui, size, step, region, view)
        if kind == 'FEW':                   # numbers that belong together, side by side with their names above: (title, [(setting, name)])
            each = wide / max(len(one[2]), 2)

            def paint(x, y, _right):
                front.text(x, y - step + 2 * ui, one[1], size, (*INK, 1), True)
                for k, (name, short) in enumerate(one[2]):
                    a = x + k * each
                    front.text(a + 2 * ui, y - step - 13 * ui, front.fit(short, 9.5 * ui, each - 10 * ui), 9.5 * ui, (*SOFT, 1))
                    self.small(front, a, y - step - 47 * ui, each - 8 * ui, own, name, (key, name), tone, ui, size, region, view)
            return step + 58 * ui, paint
        if kind == 'CHIPS':                 # ready-made choices: (title, [(text, whether it is on, action, what)])
            rows, x, y = [], 0.0, 0
            for text, on, action, what in one[2]:
                long = min(front.wide(text, size) + 24 * ui, wide)
                if x and x + long > wide:
                    x, y = 0.0, y + 1
                rows.append((x, y, long, text, on, action, what))
                x += long + 7 * ui

            def paint(x, top, _right):
                front.text(x, top - step + 2 * ui, one[1], size, (*INK, 1), True)
                for dx, k, long, text, on, action, what in rows:
                    self.chip(front, x + dx, top - step - 32 * ui - k * 30 * ui, long, text, on, action, what, tone, ui, size)
            return step + 12 * ui + (y + 1) * 30 * ui + 10 * ui, paint
        if kind == 'ITEM':                  # a line of a list: (title, note, value, what a click does or None)
            _k, title, note, value, what = one
            long = front.wide(value, size, 0, True) if value else 0.0
            title, small = front.wrap(title, size, wide - long - 22 * ui) or [""], front.wrap(note, 9.5 * ui, wide - 14 * ui) if note else []
            tall = len(title) * step + 13 * ui * len(small) + 9 * ui

            def paint(x, y, _right):
                lit = self.lit(('ADDED_DO', what)) if what else 0.0
                if lit > 0.01:
                    front.box(x - 6 * ui, y - tall + 4 * ui, x + wide + 6 * ui, y + 3 * ui, (*tone, 0.14 * lit), 7 * ui)
                for k, line in enumerate(title):
                    front.text(x, y - (k + 1) * step + 3 * ui, line, size, (*INK, 1), True)
                for k, line in enumerate(small):
                    front.text(x, y - len(title) * step - (k + 1) * 13 * ui + 2 * ui, line, 9.5 * ui, (*SOFT, 1))
                if value:
                    front.text(x + wide - long, y - step + 3 * ui, value, size, (*_mix(tone, INK, 0.55), 1), True)
                front.box(x, y - tall + 2 * ui, x + wide, y - tall + 2.8 * ui, (*tone, 0.16))
                if what:
                    front.spot(x - 6 * ui, y - tall + 4 * ui, x + wide + 6 * ui, y + 3 * ui, 'ADDED_DO', what)
            return tall, paint
        if kind == 'STAGE':                 # a step on a line through time: (title, date, headline, lines when open or None, a mark, what a click does, whether it is the last)
            _k, title, date, head, lines, mark, (action, what), last = one
            left, room = 24 * ui, wide - 24 * ui
            small, heads = 9.5 * ui, front.wrap(head, 10.5 * ui, room - 14 * ui) if head else []
            told = [front.wrap(t, small, room - 12 * ui) for t in lines] if lines is not None else []
            tall = 21 * ui + 14 * ui * len(heads) + sum(13 * ui * len(t) + 5 * ui for t in told) + (6 * ui if told else 0) + 8 * ui

            def paint(x, y, _right):
                lit, cx, cy = self.lit((action, what)), x + 8 * ui, y - 11 * ui
                if lit > 0.01:
                    front.box(x + left - 7 * ui, y - tall + 6 * ui, x + wide + 6 * ui, y + 2 * ui, (*tone, 0.12 * lit), 7 * ui)
                front.line([(cx, cy), (cx, y - tall + (6 * ui if last else -8 * ui))], (*tone, 0.35))
                holo.cell(front, cx, cy, 7.5 * ui, tone, max(lit, 0.75 if mark else 0.3 if told else 0.0), 0.0, 0.5 if mark or told else 0.12)
                end = front.text(x + left, y - 15 * ui, title, 12.5 * ui, (*INK, 1), True)
                if mark:
                    front.text(end + 9 * ui, y - 14.5 * ui, mark, 8.5 * ui, (*_mix(tone, INK, 0.3), 1), True)
                front.text(x + wide - front.wide(date, small) - 16 * ui, y - 14.5 * ui, date, small, (*SOFT, 1))
                a, b, s = x + wide - 6 * ui, y - 11 * ui, 3 * ui * (-1 if told else 1)
                front.line([(a - 3.5 * ui, b + s / 2), (a, b - s / 2), (a + 3.5 * ui, b + s / 2)], (*_mix(tone, INK, 0.3), 1))
                low = y - 21 * ui
                for line in heads:
                    low -= 14 * ui
                    front.text(x + left, low + 3 * ui, line, 10.5 * ui, (*_mix(SOFT, INK, 0.45), 1))
                low -= 6 * ui if told else 0
                for some in told:
                    front.circle(x + left + 3 * ui, low - 6.5 * ui, 1.6 * ui, (*tone, 1), 8)
                    for line in some:
                        low -= 13 * ui
                        front.text(x + left + 12 * ui, low + 3 * ui, line, small, (*_mix(SOFT, INK, 0.2), 1))
                    low -= 5 * ui
                front.spot(x + left - 7 * ui, y - 24 * ui - 14 * ui * len(heads), x + wide + 6 * ui, y + 2 * ui, action, what)
            return tall, paint
        if kind == 'BIG':                   # one large value: (value, what it is, note)
            _k, value, title, note = (*one, "")[:4]
            big, small = min(26 * ui, 26 * ui * wide / max(front.wide(value, 26 * ui, 0, True), 1)), front.wrap(note, 9.5 * ui, wide) if note else []

            def paint(x, y, _right):
                front.text(x, y - 11 * ui, title.upper(), 8 * ui, (*_mix(tone, INK, 0.35), 1), True, apart=1 * ui)
                front.text(x, y - 40 * ui, value, big, (*INK, 1), True)
                for k, line in enumerate(small):
                    front.text(x, y - 46 * ui - (k + 1) * 13 * ui + 3 * ui, line, 9.5 * ui, (*SOFT, 1))
            return (54 + 13 * len(small)) * ui, paint
        if kind == 'SHARE':                 # a part of a whole as a bar: (title, 0 to 1, value)
            _k, title, share, value = one
            share = min(max(float(share), 0.0), 1.0)

            def paint(x, y, _right):
                long = front.wide(value, size, 0, True)
                front.text(x, y - step + 3 * ui, front.fit(title, size, wide - long - 12 * ui), size, (*INK, 1))
                front.text(x + wide - long, y - step + 3 * ui, value, size, (*_mix(tone, INK, 0.55), 1), True)
                front.box(x, y - step - 7 * ui, x + wide, y - step - 2 * ui, (*SOFT, 0.16), 2 * ui)
                if share > 0.004:
                    front.box(x, y - step - 7 * ui, x + wide * share, y - step - 2 * ui, (*tone, 0.9), 2 * ui)
            return step + 15 * ui, paint
        if kind == 'FIELD':                 # a small field at the right of its name: (setting, key, name, note, what it shows while it is 0)
            own = self.own(one[2])
            if own is None:
                return 0.0, lambda x, y, right: None
            prop, what, long = own.bl_rna.properties[one[1]], (one[2], one[1]), 92 * ui
            title = front.wrap(one[3] if len(one) > 3 and one[3] else prop.name, size, wide - long - 12 * ui) or [""]
            small = front.wrap(one[4], 9.5 * ui, wide - long - 12 * ui) if len(one) > 4 and one[4] else []
            tall = max(len(title) * step + 13 * ui * len(small), 28 * ui) + 9 * ui

            def paint(x, y, _right):
                for k, line in enumerate(title):
                    front.text(x, y - (k + 1) * step + 3 * ui, line, size, (*INK, 1), True)
                for k, line in enumerate(small):
                    front.text(x, y - len(title) * step - (k + 1) * 13 * ui + 2 * ui, line, 9.5 * ui, (*SOFT, 1))
                self.small(front, x + wide - (42 * ui if prop.type == 'BOOLEAN' else long), y - 28 * ui, long, own, one[1], what, tone, ui, size, region, view, one[5] if len(one) > 5 else "")
                front.box(x, y - tall + 2 * ui, x + wide, y - tall + 2.8 * ui, (*tone, 0.16))
            return tall, paint
        if kind == 'ROW':                   # several small settings beside each other, and a button that removes the row: (key, [(setting, share of the width)], (operator, its settings))
            own = self.own(one[1])
            if own is None:
                return 0.0, lambda x, y, right: None
            room, total = wide - (34 * ui if one[3] else 0), sum(share for _n, share in one[2])

            def paint(x, y, _right):
                at = x
                for name, share in one[2]:
                    long = room * share / total - 7 * ui
                    self.small(front, at, y - 28 * ui, long, own, name, (one[1], name), tone, ui, size, region, view)
                    at += long + 7 * ui
                if one[3]:
                    what, a, low = ("", "", one[3][0], tuple(sorted(one[3][1].items())), ""), x + wide - 28 * ui, y - 28 * ui
                    lit = self.lit(('DO', what))
                    front.box(a, low, a + 28 * ui, low + 28 * ui, (*_mix(WHITE, WARM, 0.35 * lit), 1), 14 * ui, (*WARM, 0.9))
                    front.icon('MINUS', a + 9 * ui, low + 9 * ui, 10 * ui, (*INK, 1))
                    front.spot(a, low, a + 28 * ui, low + 28 * ui, 'DO', what)
            return 36 * ui, paint
        if len(one) > 2:                    # a setting of something else than the rest of the page, or by another name
            key, own = one[2], self.own(one[2])
            if own is None:
                return 0.0, lambda x, y, right: None
        label = one[3] if len(one) > 3 else None
        if self.explain(key):
            return self.explained(front, kind, one[1], key, own, wide, tone, ui, size, step, region, view, label)
        if kind == 'SLIDE':
            return self.slider(front, one[1], key, own, wide, tone, ui, size, step, region, view)
        return self.setting(front, one[1], key, own, wide, tone, ui, size, step, region, view, label)

    def explained(self, front, kind, name, key, own, wide, tone, ui, size, step, region, view, label):
        """A setting with its symbol, what it does, and when to change it."""
        prop, pad = own.bl_rna.properties[name], 32 * ui
        icon, what, when, title = meaning(key, own, prop)
        room = wide - pad
        if kind == 'SLIDE':
            tall, inner = self.slider(front, name, key, own, room, tone, ui, size, step, region, view)
        else:
            tall, inner = self.setting(front, name, key, own, room, tone, ui, size, step, region, view, label or title or None, what)
        more = front.wrap(when, 9.5 * ui, room - 14 * ui) if when else []
        whole = tall + (13 * len(more) + (4 if more else 0)) * ui + 6 * ui

        def paint(x, y, right):
            holo.cell(front, x + 10 * ui, y - 11 * ui, 12.5 * ui, tone, 0.0, 0.0, 0.22, 1.0, False)
            front.icon(icon, x + 4.5 * ui, y - 16.5 * ui, 11 * ui, (*_mix(tone, INK, 0.5), 1))
            inner(x + pad, y, right)
            low = y - tall + 8 * ui
            if more:
                front.icon('NEXT', x + pad, low - 10 * ui, 7 * ui, (*tone, 1))
            for k, line in enumerate(more):
                front.text(x + pad + 14 * ui, low - (k + 1) * 13 * ui + 3 * ui, line, 9.5 * ui, (*_mix(tone, INK, 0.62), 1))
            front.box(x + pad, y - whole + 7 * ui, x + wide, y - whole + 7.8 * ui, (*tone, 0.16))
        return whole, paint

    def dropdown(self, front, one, wide, tone, ui, size, step, region, view):
        """A line that opens a list to search in."""
        _k, name, title, value, note, groups = one
        small = front.wrap(note, 9.5 * ui, wide) if note else []
        head = step + 6 * ui if title else 2 * ui

        def paint(x, y, _right):
            if title:
                front.text(x, y - step + 2 * ui, title, size, (*INK, 1), True)
            top = y - head
            low, on, lit = top - 28 * ui, drops['open'] == name, self.lit(('DROP', name))
            if on:
                drops['spot'] = x, low, x + wide, top, view, tone, groups, ui
                spot = x, low, x + wide - 34 * ui, top
                field.now['box'] = region.x + spot[0], region.y + max(low, view[0]), region.x + spot[2], region.y + min(top, view[1])
                field.draw(front, spot, ui, ('DROP', views.key(), name), "", 11)
                if not field.text_of(('DROP', views.key(), name)):
                    front.text(x + 18 * ui, low + 10 * ui, "Type to search", size, (*SOFT, 0.8))
            else:
                front.box(x, low, x + wide, top, (*_mix(WHITE, tone, 0.18 * lit), 1), 13 * ui, (*tone, 0.6 + 0.4 * lit))
                front.box(x + 11 * ui, low + 10 * ui, x + 14 * ui, low + 18 * ui, (*tone, 1), 1.5 * ui)
                front.text(x + 22 * ui, low + 10 * ui, front.fit(value, size, wide - 54 * ui, 0, True), size, (*INK, 1), True)
                front.spot(x, low, x + wide, top, 'DROP', name)
            front.icon('DOWN', x + wide - 22 * ui, low + 10 * ui, 9 * ui, (*_mix(tone, INK, 0.35), 1))
            for k, line in enumerate(small):
                front.text(x, low - (k + 1) * 13 * ui - 2 * ui, line, 9.5 * ui, (*SOFT, 1))
        return head + 28 * ui + 13 * ui * len(small) + 11 * ui, paint

    def overlay(self, pen):
        """The open list, over everything else on the page."""
        if drops['open'] is None:
            return
        if drops['spot'] is None:               # its line is gone
            close_list()
            return
        x0, low, x1, top, view, tone, groups, ui = drops['spot']
        text = field.text_of(('DROP', views.key(), drops['open']))
        if text != drops['text']:
            drops.update(text=text, at=0.0)
        rows = []
        for title, some in matches(groups, text):
            rows += ([(title, None)] if title else []) + [(None, c) for c in some]
        each, pad = 25 * ui, 7 * ui
        under, over = low - view[0] - 10 * ui, view[1] - top - 10 * ui
        down = under >= min(over, 8 * each)
        count = min(max(int(((under if down else over) - 2 * pad) / each), 2), 12, max(len(rows), 1))
        tall = count * each + 2 * pad
        y1 = low - 5 * ui if down else top + 5 * ui + tall
        y0 = y1 - tall
        if drops['at'] is None:                 # it opens at what is chosen
            drops['at'] = float(next((k for k, (_t, c) in enumerate(rows) if c and c[2]), 0) - count // 2)
        drops['at'] = min(max(drops['at'], 0.0), float(max(len(rows) - count, 0)))
        first = int(drops['at'] + 0.5)
        pen.box(x0 - 4 * ui, y0 - 5 * ui, x1 + 4 * ui, y1 + 2 * ui, (*tone, 0.12), 14 * ui)
        pen.box(x0, y0, x1, y1, (*WHITE, 1), 11 * ui, (*tone, 0.9))
        pen.fan([(x0 + 5 * ui, y0 + 3 * ui), (x1 - 5 * ui, y0 + 3 * ui), (x1 - 5 * ui, y1 - 3 * ui), (x0 + 5 * ui, y1 - 3 * ui)], (*tone, 0.02), low=(*tone, 0.12))
        pen.spot(x0, y0, x1, y1, 'LIST', drops['open'])
        if not rows:
            pen.text(x0 + 14 * ui, y1 - pad - 17 * ui, "Nothing with these words", 11 * ui, (*SOFT, 1))
        right = x1 - (18 if len(rows) > count else 10) * ui
        for k, (title, one) in enumerate(rows[first:first + count]):
            high = y1 - pad - k * each
            if title:
                end = pen.text(x0 + 14 * ui, high - 17 * ui, title.upper(), 8 * ui, (*_mix(tone, INK, 0.35), 1), True, apart=1.1 * ui)
                pen.box(end + 10 * ui, high - 14.5 * ui, right, high - 13.7 * ui, (*tone, 0.3))
                continue
            name, note, on, action, what = one
            lit = max(self.lit((action, what)), 0.0)
            if on or lit > 0.01:
                pen.box(x0 + 6 * ui, high - each + 1 * ui, right, high - 1 * ui, (*tone, 0.85 if on else 0.2 * lit), 9 * ui)
            shown = pen.fit(name, 11 * ui, right - x0 - 26 * ui, 0, on)
            pen.text(x0 + 16 * ui, high - 16.5 * ui, shown, 11 * ui, (*(WHITE if on else INK), 1), on)
            a = x0 + 28 * ui + pen.wide(shown, 11 * ui, 0, on)
            if note and right - a > 70 * ui:
                pen.text(a, high - 16 * ui, pen.fit(note, 9 * ui, right - a - 8 * ui), 9 * ui, (*(WHITE if on else SOFT), 1))
            pen.spot(x0 + 6 * ui, high - each, right, high, action, what)
        if len(rows) > count:
            long = (tall - 2 * pad) * count / len(rows)
            at = y1 - pad - (tall - 2 * pad - long) * first / (len(rows) - count)
            pen.box(x1 - 10 * ui, at - long, x1 - 7 * ui, at, (*tone, 0.7), 1.5 * ui)

    def wheel(self, pen, spot, rows):
        """Scroll the open list. Returns whether the mouse is over it."""
        if drops['open'] is None or pen is None or not any(s[4] == 'LIST' and s[0] <= spot[0] <= s[2] and s[1] <= spot[1] <= s[3] for s in pen.spots):
            return False
        drops['at'] = (drops['at'] or 0.0) + rows
        return True

    def leads(self, front, one, wide, tone, ui, size, step):
        """A line that leads to another page, or to a part: (symbol, title, note, action, what)."""
        _k, icon, title, note, action, what = one
        room = wide - 62 * ui
        small = front.wrap(note, 9.5 * ui, room) if note else []
        tall = max(step + 13 * ui * len(small) + 12 * ui, 38 * ui)

        def paint(x, y, _right):
            lit, low = self.lit((action, what)), y - tall + 5 * ui
            front.box(x - 4 * ui, low, x + wide + 4 * ui, y + 2 * ui, (*_mix(WHITE, tone, 0.06 + 0.16 * lit), 0.9), 8 * ui, (*tone, 0.3 + 0.5 * lit))
            middle = (low + y + 2 * ui) / 2
            holo.cell(front, x + 17 * ui, middle, 14 * ui, tone, lit, 0.0, 0.2, 1.0, False)
            front.icon(icon, x + 11 * ui, middle - 6 * ui, 12 * ui, (*_mix(tone, INK, 0.5), 1))
            top = middle + (step + 13 * ui * len(small)) / 2
            front.text(x + 40 * ui, top - step + 4 * ui, front.fit(title, size, room, 0, True), size, (*INK, 1), True)
            for k, line in enumerate(small):
                front.text(x + 40 * ui, top - step - (k + 1) * 13 * ui + 4 * ui, line, 9.5 * ui, (*_mix(SOFT, INK, 0.2), 1))
            front.icon('NEXT', x + wide - (13 - 2 * lit) * ui, middle - 4.5 * ui, 9 * ui, (*_mix(tone, INK, 0.35), 1))
            front.spot(x - 4 * ui, low, x + wide + 4 * ui, y + 2 * ui, action, what)
        return tall, paint

    def chip(self, front, x, low, long, text, on, action, what, tone, ui, size):
        lit = self.lit((action, what))
        front.box(x, low, x + long, low + 24 * ui, (*_mix(WHITE, tone, 0.9 if on else 0.3 * lit), 1), 12 * ui, (*tone, 0.9))
        front.text(x + 12 * ui, low + 8 * ui, front.fit(text, size, long - 20 * ui), size, (*(WHITE if on else INK), 1), on)
        front.spot(x, low, x + long, low + 24 * ui, action, what)

    def box(self, front, spot, own, prop, what, ui, region, view, size=11, hint=""):
        """The field that a number or a text is typed into. hint: what it shows in place of 0."""
        key = (self.name, views.key(), *what)
        if field.now['key'] == key:
            field.now['box'] = region.x + spot[0], region.y + max(spot[1], view[0]), region.x + spot[2], region.y + min(spot[3], view[1])
        else:
            field.kept[key] = "" if hint and not getattr(own, prop.identifier) else self.shown(own, prop)
        field.draw(front, spot, ui, key, "Empty" if prop.type == 'STRING' else hint, size, _subtype(prop) == 'PASSWORD')
        front.spot(*spot, 'WRITE', what)

    def small(self, front, x, low, long, own, name, what, tone, ui, size, region, view, hint=""):
        """One setting without its name, 28 high."""
        prop = own.bl_rna.properties[name]
        if prop.type == 'BOOLEAN':
            self.toggle(front, x, low + 4 * ui, getattr(own, name), 'FLIP', what, ui, tone)
        elif prop.type == 'ENUM':           # a click goes on to the next choice
            items = [i for i in prop.enum_items]
            at = next((k for k, i in enumerate(items) if i.identifier == getattr(own, name)), 0)
            self.chip(front, x, low + 2 * ui, long, items[at].name, False, 'PICK', (*what, items[(at + 1) % len(items)].identifier), tone, ui, size)
        elif prop.type == 'POINTER' or _subtype(prop) in TINTS:
            self.native(front, x, low, long, own, prop, what, tone, ui, size)
        else:
            self.box(front, (x, low, x + long, low + 28 * ui), own, prop, what, ui, region, view, hint=hint)

    def native(self, front, x, low, long, own, prop, what, tone, ui, size):
        """An object or a color. A click opens Blender's own field for it."""
        value, lit = getattr(own, prop.identifier), self.lit(('NATIVE', what))
        if prop.type == 'POINTER':
            front.box(x, low, x + long, low + 28 * ui, (*_mix(WHITE, tone, 0.25 * lit), 1), 13 * ui, (*tone, 0.6 + 0.4 * lit))
            front.text(x + 13 * ui, low + 10 * ui, front.fit(value.name if value else "Choose", size, long - 40 * ui), size, (*(INK if value else SOFT), 1))
            front.icon('DOWN', x + long - 20 * ui, low + 10 * ui, 8 * ui, (*_mix(tone, INK, 0.4), 1))
        else:
            shade = tuple(value[:3]) if _subtype(prop) == 'COLOR_GAMMA' else tuple(1.055 * min(max(v, 0.0), 1.0) ** (1 / 2.4) - 0.055 if v > 0.0031308 else 12.92 * v for v in value[:3])
            front.box(x, low + 3 * ui, x + long, low + 25 * ui, (*shade, 1), 11 * ui, (*_mix(GREY, tone, lit), 1))
        front.spot(x, low, x + long, low + 28 * ui, 'NATIVE', what)

    def slider(self, front, name, page, own, wide, tone, ui, size, step, region, view):
        """A number to drag, with a field for the exact value."""
        prop, what = own.bl_rna.properties[name], (page, name)

        def paint(x, y, _right):
            low, high = prop.soft_min, prop.soft_max
            part, lit = min(max((getattr(own, name) - low) / max(high - low, 1e-9), 0.0), 1.0), self.lit(('SLIDE', what))
            front.text(x, y - step + 1 * ui, front.fit(prop.name, size, wide - 78 * ui, 0, True), size, (*INK, 1), True)
            self.box(front, (x + wide - 70 * ui, y - 22 * ui, x + wide, y - 1 * ui), own, prop, what, ui, region, view, 10)
            a, b, line = x + 7 * ui, x + wide - 7 * ui, y - 33 * ui
            at = a + (b - a) * part
            front.box(a, line - 2 * ui, b, line + 2 * ui, (*_mix(WHITE, GREY, 0.45), 1), 2 * ui)
            front.box(a, line - 2 * ui, max(at, a + 4 * ui), line + 2 * ui, (*tone, 0.95), 2 * ui)
            if lit > 0.02:
                front.circle(at, line, 11 * ui, (*tone, 0.2 * lit), 24)
            front.circle(at, line, 7 * ui, (*tone, 1), 20)
            front.circle(at, line, 4.5 * ui, (*WHITE, 1), 18)
            front.spot(x, line - 9 * ui, x + wide, line + 9 * ui, 'SLIDE', what)
        return 48 * ui, paint

    def slide(self, what, spot, x, ui):
        """Put the slider with that place on the page to where the mouse is."""
        own = self.own(what[0])
        if own is None:
            return
        prop = own.bl_rna.properties[what[1]]
        part = min(max((x - spot[0] - 7 * ui) / max(spot[2] - spot[0] - 14 * ui, 1), 0.0), 1.0)
        value = prop.soft_min + part * (prop.soft_max - prop.soft_min)
        setattr(own, what[1], round(value) if prop.type == 'INT' else round(value, 3))

    def setting(self, front, name, page, own, wide, tone, ui, size, step, region, view, label=None, told=None):
        """told: what it does, in place of the description that Blender shows."""
        prop, what = own.bl_rna.properties[name], (page, name)
        label = label or prop.name
        hint = front.wrap(told or prop.description, 9.5 * ui, wide) if told or prop.description else []
        small, deep = 13 * ui, 13 * ui * len(hint)

        def describe(x, y):
            for k, line in enumerate(hint):
                front.text(x, y - (k + 1) * small + 3 * ui, line, 9.5 * ui, (*SOFT, 1))
        if prop.type == 'BOOLEAN':
            title = front.wrap(label, size, wide - 60 * ui) or [name]

            def paint(x, y, _right):
                for k, line in enumerate(title):
                    front.text(x, y - (k + 1) * step + 2 * ui, line, size, (*INK, 1), True)
                self.toggle(front, x + wide - 42 * ui, y - 19 * ui, getattr(own, name), 'FLIP', what, ui, tone)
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
            if told:
                hint = front.wrap(told, 9.5 * ui, wide) + (front.wrap(f"{chosen.name}: {chosen.description}", 9.5 * ui, wide) if chosen and chosen.description else [])
            else:
                hint = front.wrap(chosen.description or prop.description, 9.5 * ui, wide) if chosen and (chosen.description or prop.description) else []
            deep = small * len(hint)

            def paint(x, top, _right):
                front.text(x, top - step + 2 * ui, label, size, (*INK, 1), True)
                for item, dx, k, long in chips:
                    low, on, lit = top - step - 8 * ui - 24 * ui - k * 30 * ui, item == chosen, self.lit(('PICK', (*what, item.identifier)))
                    front.box(x + dx, low, x + dx + long, low + 24 * ui, (*_mix(WHITE, tone, 0.9 if on else 0.3 * lit), 1), 12 * ui, (*tone, 0.9))
                    front.text(x + dx + 12 * ui, low + 8 * ui, front.fit(item.name, size, long - 20 * ui), size, (*(WHITE if on else INK), 1), on)
                    front.spot(x + dx, low, x + dx + long, low + 24 * ui, 'PICK', (*what, item.identifier))
                describe(x, top - step - 10 * ui - (y + 1) * 30 * ui)
            return step + 12 * ui + (y + 1) * 30 * ui + deep + 10 * ui, paint
        if prop.type == 'POINTER' or _subtype(prop) in TINTS:
            color = prop.type != 'POINTER'

            def paint(x, y, _right):
                if color:
                    front.text(x, y - 18 * ui, front.fit(label, size, wide - 80 * ui, 0, True), size, (*INK, 1), True)
                    self.native(front, x + wide - 70 * ui, y - 28 * ui, 70 * ui, own, prop, what, tone, ui, size)
                else:
                    front.text(x, y - step + 2 * ui, label, size, (*INK, 1), True)
                    self.native(front, x, y - step - 34 * ui, min(wide, 260 * ui), own, prop, what, tone, ui, size)
                    describe(x, y - step - 37 * ui)
            return 34 * ui if color else step + 40 * ui + deep + 10 * ui, paint
        path = _subtype(prop) in {'FILE_PATH', 'DIR_PATH'}
        room, nudge = wide - (104 * ui if path else 0), self.steps.get(name)
        if nudge:
            room = min(wide - 74 * ui, 170 * ui)

        def paint(x, y, _right):
            front.text(x, y - step + 2 * ui, label, size, (*INK, 1), True)
            spot = x, y - step - 34 * ui, x + room, y - step - 6 * ui
            self.box(front, spot, own, prop, what, ui, region, view)
            for k, sign in enumerate((-1, 1) if nudge else ()):
                a, low, lit = spot[2] + (10 + 33 * k) * ui, spot[1], self.lit(('NUDGE', (*what, sign)))
                front.box(a, low, a + 28 * ui, low + 28 * ui, (*_mix(WHITE, tone, 0.35 * lit), 1), 14 * ui, (*tone, 0.9))
                front.icon('PLUS' if sign > 0 else 'MINUS', a + 9 * ui, low + 9 * ui, 10 * ui, (*INK, 1))
                front.spot(a, low, a + 28 * ui, low + 28 * ui, 'NUDGE', (*what, sign))
            if path:
                self.button(front, x + room + 10 * ui, y - step - 32 * ui, "Choose", 'BOOK', 'CHOOSE', what, ui, tone)
            describe(x, y - step - 37 * ui)
        return step + 40 * ui + deep + 10 * ui, paint

    def shown(self, own, prop):
        value = getattr(own, prop.identifier)
        if _subtype(prop) == 'ANGLE':
            return f"{math.degrees(value):.4g}"
        if prop.type == 'FLOAT':
            return f"{value:.6g}"
        return str(value) if prop.type in {'STRING', 'INT'} else ", ".join(f"{v:g}" for v in value) if getattr(prop, 'is_array', False) else str(value)

    def put(self, key, name, value):
        """Change a setting. Returns whether that was possible."""
        own = self.own(key)
        if own is None:
            return False
        prop = own.bl_rna.properties[name]
        try:
            if prop.type in {'INT', 'FLOAT'} and _is_added(key) and not str(value).strip():
                value = prop.default        # an emptied field goes back
            if prop.type in {'INT', 'FLOAT'}:
                many = getattr(prop, 'is_array', False)
                found = [float(t) for t in str(value).replace(",", " ").split()] if many else float(str(value).strip().replace(",", "."))
                if not all(map(math.isfinite, found if many else [found])):
                    raise ValueError
                value = ([round(v) for v in found] if many else round(found)) if prop.type == 'INT' else found
            if _subtype(prop) == 'PASSWORD':
                value = value.strip()
            if _subtype(prop) == 'ANGLE':
                value = math.radians(value)
            setattr(own, name, value)
        except (TypeError, ValueError, OverflowError):
            self.say(f"{prop.name} can't be that", True)
            return False
        if _is_added(key):
            _added(key).changed(key)
        else:
            self.after()
        return True

    def click(self, action, what):
        """Does what a switch, a choice, a number or its plus and minus ask for. Returns whether it was one of them."""
        if action == 'LIST':                # beside the choices of an open list
            return True
        was = drops['open']
        if was is not None:                 # any click ends it. What was clicked still counts
            close_list()
        if action == 'DROP':
            if was != what:
                self.leave()
                self.open_list(what)
        elif action == 'FLIP':
            self.put(*what, not getattr(self.own(what[0]), what[1]))
        elif action == 'PICK':
            self.put(*what)
        elif action == 'NUDGE':
            key, name, sign = what
            own, step = self.own(key), self.steps[name]
            value = float(self.shown(own, own.bl_rna.properties[name]))
            self.put(key, name, round((math.floor if sign > 0 else math.ceil)(value / step + 1e-4 * sign) * step + sign * step, 6))
        elif action == 'NATIVE':
            bpy.ops.flow_sim.native('INVOKE_DEFAULT', key=what[0], name=what[1])
        elif action == 'WRITE':
            if field.now['key'] != (self.name, views.key(), *what):
                self.write(what)
        else:
            return False
        return True

    def goal(self, what):
        """Where a switch stands: 1 when it is on. what is its place in ease."""
        own = self.own(what[2][0])
        return float(bool(own and getattr(own, what[2][1], False)))

    def open_list(self, name):
        key, view = ('DROP', views.key(), name), views.key()
        field.kept.pop(key, None)
        drops.update(open=name, at=None, text="", spot=None)

        def done(text):                     # Enter takes the first one
            found = matches(drops['spot'][6], text) if drops['spot'] else []
            if found:
                _name, _note, _on, action, what = found[0][1][0]
                close_list()
                self.act(action, what)

        def closed():
            views.back(view)
            field.kept.pop(key, None)
            if drops['open'] == name:
                drops.update(open=None, spot=None)
        field.begin(key, done, closed=closed)

    def act(self, action, what):
        """What a click on that would do. A page with actions of its own puts its click here."""
        self.click(action, what)

    def leave(self):
        """Keep what is being typed on this page."""
        if drops['open'] is not None:
            close_list()
        if field.now['key'] and field.now['key'][:2] == (self.name, views.key()):
            self.finish()

    def write(self, what):
        own = self.own(what[0])
        if own is None:
            return
        key = (self.name, views.key(), *what)
        prop = own.bl_rna.properties[what[1]]
        field.kept[key] = "" if _is_added(what[0]) and prop.type in {'INT', 'FLOAT'} and not getattr(prop, 'is_array', False) and not getattr(own, what[1]) else self.shown(own, prop)

        def done(text):
            field.now['text'] = text
            self.finish()
        field.begin(key, done, closed=lambda: self.store(what, key[1]), blank=True, secret=_subtype(own.bl_rna.properties[what[1]]) == 'PASSWORD')

    def store(self, what, view=None):
        text = field.kept.pop((self.name, view or views.key(), *what), None)
        own = self.own(what[0])
        if text is not None and own is not None and text != self.shown(own, own.bl_rna.properties[what[1]]):
            self.put(*what, text)

    def finish(self):
        _name, view, *what = field.now['key']
        field.stop()
        self.store(tuple(what), view)
