# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings on the pages that are drawn: switches, choices, numbers and buttons, made from the properties themselves."""
import math

from . import field, guide
from .guide import CYAN, INK, SOFT, WARM, WHITE, _mix

GREEN, GREY = (0.1, 0.68, 0.5), (0.6, 0.68, 0.76)


def _subtype(prop):
    """Blender warns about the subtype of a length, which has none."""
    return 'NONE' if getattr(prop, 'unit', 'NONE') == 'LENGTH' else prop.subtype


class Form:
    """The settings of one page. ease: how much each thing glows. own(key): what has the settings of a part of the page.
    after(): called when something has changed. say(text, bad): tells the user."""

    def __init__(self, name, ease, own, after, say, steps=None):
        """steps: {setting: how much its minus and plus change it}."""
        self.name, self.ease, self.own, self.after, self.say, self.steps = name, ease, own, after, say, steps or {}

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
        return self.setting(front, one[1], key, own, wide, tone, ui, size, step, region, view)

    def setting(self, front, name, page, own, wide, tone, ui, size, step, region, view):
        prop, what = own.bl_rna.properties[name], (page, name)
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
            hint = front.wrap(chosen.description or prop.description, 9.5 * ui, wide) if chosen and (chosen.description or prop.description) else []
            deep = small * len(hint)

            def paint(x, top, _right):
                front.text(x, top - step + 2 * ui, prop.name, size, (*INK, 1), True)
                for item, dx, k, long in chips:
                    low, on, lit = top - step - 8 * ui - 24 * ui - k * 30 * ui, item == chosen, self.lit(('PICK', (*what, item.identifier)))
                    front.box(x + dx, low, x + dx + long, low + 24 * ui, (*_mix(WHITE, tone, 0.9 if on else 0.3 * lit), 1), 12 * ui, (*tone, 0.9))
                    front.text(x + dx + 12 * ui, low + 8 * ui, front.fit(item.name, size, long - 20 * ui), size, (*(WHITE if on else INK), 1), on)
                    front.spot(x + dx, low, x + dx + long, low + 24 * ui, 'PICK', (*what, item.identifier))
                describe(x, top - step - 10 * ui - (y + 1) * 30 * ui)
            return step + 12 * ui + (y + 1) * 30 * ui + deep + 10 * ui, paint
        path, key = _subtype(prop) in {'FILE_PATH', 'DIR_PATH'}, (self.name, *what)
        room, nudge = wide - (104 * ui if path else 0), self.steps.get(name)
        if nudge:
            room = min(wide - 74 * ui, 170 * ui)

        def paint(x, y, _right):
            front.text(x, y - step + 2 * ui, prop.name, size, (*INK, 1), True)
            spot = x, y - step - 34 * ui, x + room, y - step - 6 * ui
            if field.now['key'] == key:
                field.now['box'] = region.x + spot[0], region.y + max(spot[1], view[0]), region.x + spot[2], region.y + min(spot[3], view[1])
            else:
                field.kept[key] = self.shown(own, prop)
            field.draw(front, spot, ui, key, "Empty" if prop.type == 'STRING' else "", 11, _subtype(prop) == 'PASSWORD')
            front.spot(*spot, 'WRITE', what)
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
        self.after()
        return True

    def click(self, action, what):
        """Does what a switch, a choice, a number or its plus and minus ask for. Returns whether it was one of them."""
        if action == 'FLIP':
            self.put(*what, not getattr(self.own(what[0]), what[1]))
        elif action == 'PICK':
            self.put(*what)
        elif action == 'NUDGE':
            key, name, sign = what
            own, step = self.own(key), self.steps[name]
            value = float(self.shown(own, own.bl_rna.properties[name]))
            self.put(key, name, round((math.floor if sign > 0 else math.ceil)(value / step + 1e-4 * sign) * step + sign * step, 6))
        elif action == 'WRITE':
            if field.now['key'] != (self.name, *what):
                self.write(what)
        else:
            return False
        return True

    def leave(self):
        """Keep what is being typed on this page."""
        if field.now['key'] and field.now['key'][0] == self.name:
            self.finish()

    def write(self, what):
        own = self.own(what[0])
        if own is None:
            return
        key = (self.name, *what)
        field.kept[key] = self.shown(own, own.bl_rna.properties[what[1]])

        def done(text):
            field.now['text'] = text
            self.finish()
        field.begin(key, done, closed=lambda: self.store(what), blank=True, secret=_subtype(own.bl_rna.properties[what[1]]) == 'PASSWORD')

    def store(self, what):
        text = field.kept.pop((self.name, *what), None)
        own = self.own(what[0])
        if text is not None and own is not None and text != self.shown(own, own.bl_rna.properties[what[1]]):
            self.put(*what, text)

    def finish(self):
        what = field.now['key'][1:]
        field.stop()
        self.store(what)
