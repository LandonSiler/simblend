# SPDX-License-Identifier: GPL-3.0-or-later
"""A line to type in, for interfaces that are drawn. Only one is in use at a time."""
import time

import bpy

INK, SOFT, WHITE, CYAN = (0.13, 0.2, 0.3), (0.42, 0.52, 0.62), (1.0, 1.0, 1.0), (0.2, 0.67, 0.93)
now = {'key': None, 'text': "", 'at': 0, 'done': None, 'many': False, 'run': 0, 'closed': None, 'beat': 0.0, 'box': None, 'blank': False, 'secret': False}
kept = {}               # {key: text} that was typed and not sent
MOST = 20000


def begin(key, done, many=False, closed=None, blank=False, secret=False):
    """Start typing. done(text) gets what was typed when Enter is pressed, closed() is called when the user stops.
    many: Shift and Enter make a new line. blank: Enter counts without a text too. secret: the text can't be copied."""
    text = kept.get(key, "")
    now.update(key=key, text=text, at=len(text), done=done, many=many, closed=closed, run=now['run'] + 1, beat=time.monotonic(), box=None, blank=blank, secret=secret)
    if not bpy.app.background:
        bpy.ops.flow_sim.field('INVOKE_DEFAULT')


def stop():
    if now['key'] is not None:
        kept[now['key']] = now['text']
        now.update(key=None, done=None, run=now['run'] + 1)


def text_of(key):
    return now['text'] if now['key'] == key else kept.get(key, "")


def draw(pen, box, ui, key, hint, size=11, secret=False):
    """The box with its text. Returns nothing. The caller adds the spot that calls begin()."""
    x0, y0, x1, y1 = box
    on, text = now['key'] == key, text_of(key)
    text = "\u2022" * len(text) if secret else text
    pen.box(x0, y0, x1, y1, (1, 1, 1, 1), min(13 * ui, (y1 - y0) / 2), (*CYAN, 1.0 if on else 0.6))
    size, room = size * ui, x1 - x0 - 26 * ui
    step, most = size * 1.45, max(int((y1 - y0 - 8 * ui) / (size * 1.45)), 1)
    base = y1 - (y1 - y0 - (step if most == 1 else 0)) / 2 - size * 1.05 if most == 1 else y1 - 7 * ui - size
    if not text and not on:
        pen.text(x0 + 13 * ui, base, pen.fit(hint, size, room), size, (*SOFT, 1))
        return
    rows, caret = lines(pen, text, now['at'] if on else len(text), size, room, most > 1)
    first = max(caret[0] - most + 1, 0) if on else 0
    for k, row in enumerate(rows[first:first + most]):
        x = x0 + 13 * ui
        if most == 1 and on:        # a long line moves along with the caret
            while caret[1] and pen.wide(row[:caret[1]], size) > room:
                row, caret = row[1:], (caret[0], caret[1] - 1)
        while row and pen.wide(row, size) > room:
            row = row[:-1]
        pen.text(x, base - k * step, row, size, (*INK, 1))
        if on and k == caret[0] - first and (time.monotonic() - now['beat']) % 1.0 < 0.55:
            a = x + pen.wide(row[:caret[1]], size) + 0.5 * ui
            pen.box(a, base - k * step - 3 * ui, a + 1.5 * ui, base - k * step + size, (*CYAN, 1))


def lines(pen, text, at, size, room, many):
    """([line], (line, place) of the caret), folded where it gets too long."""
    if not many:
        return [text.replace("\n", " ")], (0, at)
    rows, caret, done = [], None, 0
    for part in text.split("\n"):
        while True:
            cut = len(part)
            while cut > 1 and pen.wide(part[:cut], size) > room:
                space = part.rfind(" ", 0, cut - 1)
                cut = space + 1 if space > 0 else cut - 1
            if caret is None and (at < done + cut or at == done + cut and cut == len(part)):
                caret = len(rows), at - done
            rows.append(part[:cut])
            done += cut
            part = part[cut:]
            if not part:
                break
        done += 1
    return rows, caret or (len(rows) - 1, len(rows[-1]))


def _redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in {'NODE_EDITOR', 'VIEW_3D'}:
                area.tag_redraw()


class FLOW_OT_field(bpy.types.Operator):
    bl_idname = "flow_sim.field"
    bl_label = "Type"
    bl_options = {'INTERNAL'}

    def invoke(self, context, _event):
        if now['key'] is None:
            return {'CANCELLED'}
        self.run = now['run']
        self.timer = context.window_manager.event_timer_add(0.5, window=context.window)
        context.window_manager.modal_handler_add(self)
        _redraw()
        return {'RUNNING_MODAL'}

    def _end(self, context):
        context.window_manager.event_timer_remove(self.timer)
        if self.run == now['run']:
            closed = now['closed']
            stop()
            if closed:
                closed()
        _redraw()
        return {'FINISHED'}

    def modal(self, context, event):
        if self.run != now['run']:
            return self._end(context)
        if event.type == 'TIMER':
            _redraw()
            return {'PASS_THROUGH'}
        if event.type in {'LEFTMOUSE', 'RIGHTMOUSE'} and event.value in {'PRESS', 'DOUBLE_CLICK'}:
            box = now['box']        # where a click keeps on typing, in pixels of the window
            if not box or not (box[0] <= event.mouse_x <= box[2] and box[1] <= event.mouse_y <= box[3]):
                self._end(context)
            return {'PASS_THROUGH'}
        if event.value != 'PRESS' or event.type.startswith(('MOUSE', 'WHEEL', 'TRACKPAD', 'NDOF')) or 'MOUSE' in event.type:
            return {'PASS_THROUGH'}
        text, at, command = now['text'], now['at'], event.ctrl or event.oskey
        now['beat'] = time.monotonic()
        if event.type == 'ESC':
            return self._end(context)
        if event.type in {'RET', 'NUMPAD_ENTER'}:
            if event.shift and now['many']:
                text, at = text[:at] + "\n" + text[at:], at + 1
            else:
                now.update(text="", at=0)
                kept.pop(now['key'], None)
                done, run = now['done'], now['run']
                if done and (text.strip() or now['blank']):
                    done(text)
                if run != now['run']:       # it has ended, or another field has begun
                    return self._end(context)
                _redraw()
                return {'RUNNING_MODAL'}
        elif event.type == 'BACK_SPACE':
            cut = max(text.rfind(" ", 0, max(at - 1, 0)) + 1, 0) if command else max(at - 1, 0)
            text, at = text[:cut] + text[at:], cut
        elif event.type == 'DEL':
            text = text[:at] + text[at + 1:]
        elif event.type == 'LEFT_ARROW':
            at = max(at - 1, 0)
        elif event.type == 'RIGHT_ARROW':
            at = min(at + 1, len(text))
        elif event.type == 'HOME':
            at = 0
        elif event.type == 'END':
            at = len(text)
        elif command and event.type == 'V':
            more = context.window_manager.clipboard.replace("\r\n", "\n")
            more = more if now['many'] else more.replace("\n", " ")
            text, at = text[:at] + more + text[at:], at + len(more)
        elif command and event.type in {'C', 'X'} and now['secret']:
            pass
        elif command and event.type == 'C':
            context.window_manager.clipboard = text
        elif command and event.type == 'X':
            context.window_manager.clipboard, text, at = text, "", 0
        elif event.unicode and event.unicode.isprintable() and (not command or event.alt):      # Alt Gr counts as both
            text, at = text[:at] + event.unicode + text[at:], at + len(event.unicode)
        now.update(text=text[:MOST], at=min(at, MOST))
        _redraw()
        return {'RUNNING_MODAL'}


CLASSES = (FLOW_OT_field,)
