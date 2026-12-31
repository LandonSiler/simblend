# SPDX-License-Identifier: GPL-3.0-or-later
"""The keys of the Schematic: what each one does, the menu that adds parts at the mouse, and the card that lists all keys.

They stand in Blender's own keymap, so they can be changed there or in the Keys card. They only answer over a Schematic.
"""
import time

import bpy
from bpy.props import EnumProperty

from . import guide, guide_text, pin_menu, views
from .canvas import margins
from .guide import CYAN, ICE, INK, SOFT, WHITE

# section, then action, what it does, its keys: (type, modifiers)
KEYS = (
    ("Draw", (
        ('ADD', "Add a part at the mouse", (('A', 'shift'),)),
        ('PARTS', "List of parts", (('T', ''),)),
        ('WIRE', "Draw a wire", (('W', ''),)),
        ('SHAPE', "Brush that shapes wires", (('B', ''),)),
        ('LESS', "Smaller brush", (('LEFT_BRACKET', ''),)),
        ('MORE', "Larger brush", (('RIGHT_BRACKET', ''),)),
        ('DROP', "Back to Select", (('ESC', ''),)))),
    ("Page", (
        ('MODE', "Layout or diagram", (('D', ''),)),
        ('TOP', "From the top", (('NUMPAD_7', ''), ('SEVEN', ''))),
        ('FRONT', "From the front", (('NUMPAD_1', ''), ('ONE', ''))),
        ('SIDE', "From the side", (('NUMPAD_3', ''), ('THREE', ''))),
        ('FIT', "Show everything", (('HOME', ''),)),
        ('LOCK', "Grid or free", (('TAB', 'shift'),)),
        ('SNAP', "What snaps to the grid", (('S', ''),)),
        ('SET', "Grid size and units", (('U', ''),)),
        ('ARRANGE', "Arrange the diagram", (('O', ''),)),
        ('LIVE', "Live on or off", (('L', ''),)),
        ('KEYS', "This list", (('K', ''),)))),
    ("Selected Part or Wire", (
        ('GRAB', "Move with the mouse", (('G', ''),)),
        ('TURN', "Turn", (('R', ''),)),
        ('DELETE', "Delete", (('X', ''), ('DEL', ''))),
        ('SETTINGS', "Settings", (('E', ''),)),
        ('READ', "Open in the Parts Guide", (('I', ''),)),
        ('FIX', "Use the first suggested fix", (('F', ''),)),
        ('SMOOTH', "Smooth the wire", (('S', 'shift'),)),
        ('STRAIGHT', "Straighten the wire", (('T', 'shift'),)),
        ('SQUARE', "Lay the wire on the grid", (('G', 'shift'),)),
        ('ALL', "Select all", (('A', ''),)),
        ('NONE', "Select nothing", (('A', 'alt'),)))),
)
OPERATOR = "flow_sim.schematic_key"
TABLES = "Node Editor", "Node Generic"       # T for the toolbar stands in the second one, and Blender asks that one first
WORDS = {'LEFT_BRACKET': "[", 'RIGHT_BRACKET': "]", 'SEVEN': "7", 'ONE': "1", 'THREE': "3", 'ESC': "Esc", 'DEL': "Delete", 'TAB': "Tab", 'HOME': "Home"}
_known = {'at': -9.0, 'keys': {}}


def rows():
    """(kind of key, action, modifiers) for the keymap."""
    return [(kind, action, {with_: True} if with_ else {}) for _head, some in KEYS for action, _text, keys in some for kind, with_ in keys]


def items(context):
    """{action: its items in the keymap of the user}, so changed keys count."""
    config, out = context.window_manager.keyconfigs.user, {}
    for name in TABLES if config else ():
        table = config.keymaps.get(name)
        for item in table.keymap_items if table else ():
            if item.idname == OPERATOR and item.properties.action not in {'ZOOM', 'PAN', 'MENU'}:
                out.setdefault(item.properties.action, []).append(item)
    return out


def _word(kind, *with_):
    name = WORDS.get(kind) or (kind.replace('NUMPAD_', "Numpad ") if kind.startswith('NUMPAD') else kind.replace('_', " ").title())
    return " + ".join([w for w, on in zip(("Ctrl", "Shift", "Alt"), with_) if on] + [name])


def words(action):
    """The keys of an action as text, or an empty text where it has none."""
    if time.monotonic() - _known['at'] > 2:
        found = {action: [_word(i.type, i.ctrl, i.shift, i.alt) for i in some if i.active and i.type != 'NONE'] for action, some in items(bpy.context).items()}
        if not found:
            found = {action: [_word(kind, with_ == 'ctrl', with_ == 'shift', with_ == 'alt') for kind, with_ in keys] for _head, some in KEYS for action, _text, keys in some}
        _known.update(at=time.monotonic(), keys=found)
    return " or ".join(_known['keys'].get(action, ()))


def is_key(context, event, action):
    """Whether an event is a key of an action, while something else has the mouse."""
    return event.value == 'PRESS' and any(event.type == i.type for i in items(context).get(action, ()) if i.active)


# ---- the menus

def _adding(groups, text):
    """What the menu lists: all parts, or those whose name has the letters that were typed."""
    out, text = [], text.lower().strip()
    for key, title, _small, _tone, roles in groups:
        some = [(guide.names.get(r, r.title()), r, 'KIND', r) for r in roles]
        some = [s for s in some if text in s[0].lower() or text in title.lower()]
        if some:
            out.append((title, some))
    return out


def draw(pen, room, ui, menu):
    if menu['kind'] == 'ADD':
        hint = "Click a part, then click where it goes. Type to search" if not menu['text'] else "Enter takes the marked part. Esc closes the menu"
        pin_menu.draw(pen, room, ui, menu['pick'], menu, lambda _do, key: guide_text.PAGES[key][0], hint)
    else:
        _card(pen, room, ui, menu)


def _card(pen, room, ui, menu):
    """All keys on one card."""
    sections = [(head, [(text, words(action) or "no key") for action, text, _keys in some]) for head, some in KEYS]
    for scale in (1.0, 0.92, 0.84, 0.76, 0.68, 0.6, 0.5):
        s = ui * scale
        line, pad, size = 23 * s, 20 * s, 11 * s
        columns = pin_menu._flow(sections, max((room[3] - room[1] - 16 * ui - 92 * s) / line, 4))
        parts = [[r for r in c if r and r[1]] for c in columns]
        lefts = [max(pen.wide(text, size) for _t, (text, _k) in p) + 22 * s for p in parts]
        wides = [a + max(pen.wide(k, size, 0, True) for _t, (_x, k) in p) + 16 * s for a, p in zip(lefts, parts)]
        wide = sum(wides) + 26 * s * (len(columns) - 1) + 2 * pad
        if wide <= room[2] - room[0] - 16 * ui:
            break
    tall = max(sum(0.5 if r is None else 1 for r in c) for c in columns) * line + 92 * s
    x, y = (room[0] + room[2] - wide) / 2, (room[1] + room[3] - tall) / 2
    for k in range(3):
        off = (2 + 3 * k) * ui
        pen.box(x - off + 2 * ui, y - off - 3 * ui, x + wide + off + 2 * ui, y + tall + off - 3 * ui, (0.1, 0.25, 0.4, 0.06), 12 * s)
    pen.box(x, y, x + wide, y + tall, (*WHITE, 0.99), 10 * s, (*CYAN, 0.9), (*ICE, 0.99))
    pen.text(x + pad, y + tall - 28 * s, "Keys of the Schematic", 14 * s, (*INK, 1), True)
    pen.line([(x + pad, y + tall - 39 * s), (x + wide - pad, y + tall - 39 * s)], (*CYAN, 0.5))
    left = x + pad
    for column, shift, broad in zip(columns, lefts, wides):
        top = y + tall - 46 * s
        for row in column:
            if row is None:
                top -= line / 2
                continue
            top -= line
            if row[1] is None:
                pen.text(left, top + 7 * s, row[0], 10.5 * s, (*CYAN, 1), True)
                continue
            text, key = row[1]
            pen.text(left, top + 7 * s, text, size, (*INK, 1))
            size_x = pen.wide(key, size, 0, True) + 14 * s
            pen.box(left + shift, top + 2 * s, left + shift + size_x, top + line - 2 * s, (*WHITE, 1), 5 * s, (*CYAN, 0.7), (*ICE, 1))
            pen.text(left + shift + 7 * s, top + 7.5 * s, key, size, (*INK, 1), True)
        left += broad + 26 * s
    pen.line([(x + pad, y + 40 * s), (x + wide - pad, y + 40 * s)], (*SOFT, 0.25))
    lit = menu['pick'] and menu['pick'][0] == 'CHANGE'
    size_x = pen.wide("Change Keys", 10.5 * s, 0, True) + 26 * s
    x1, low = x + wide - pad, y + 10 * s
    pen.box(x1 - size_x, low, x1, low + 23 * s, (*CYAN, 0.35 if lit else 0.12), 11 * s, (*CYAN, 0.95))
    pen.text(x1 - size_x + 13 * s, low + 8 * s, "Change Keys", 10.5 * s, (*INK, 1), True)
    pen.spot(x1 - size_x, low, x1, low + 23 * s, 'CHANGE')
    pen.text(x + pad, y + 18 * s, pen.fit("They work while the mouse is over a Schematic", 10.5 * s, wide - 3 * pad - size_x), 10.5 * s, (*SOFT, 1))


class FLOW_OT_schematic_menu(bpy.types.Operator):
    """Choose a part to add, or see all keys"""
    bl_idname = "flow_sim.schematic_menu"
    bl_label = "Schematic Menu"
    bl_options = {'INTERNAL'}
    kind: EnumProperty(items=[('ADD', "Add", ""), ('KEYS', "Keys", "")])

    @classmethod
    def poll(cls, context):
        from . import schematic_view
        return schematic_view._here(context)

    def invoke(self, context, event):
        from . import schematic_view as view
        views.enter(context.area)
        self.region, self.k = context.region, 0
        at = event.mouse_region_x, event.mouse_region_y
        view.now.update(mouse=at, pick=None, note="", menu=dict(kind=self.kind, title="Add a Part", at=at, text="", pick=None, pen=None,
                                                                region=self.region.as_pointer(), rows=_adding(view.GROUPS, "")))
        context.window_manager.modal_handler_add(self)
        view.redraw()
        return {'RUNNING_MODAL'}

    def _close(self, chosen=None):
        from . import schematic_view as view
        view.now['menu'] = None
        if chosen:
            view.now.update(part=chosen, turn=0, tool='SELECT', note="Drag from one terminal to another" if chosen in view.model.TUBES else "")
        view.redraw()
        return {'FINISHED'}

    def modal(self, context, event):
        from . import schematic_view as view
        if context.area is None or context.area.type != 'NODE_EDITOR' or context.space_data.tree_type != view.EDITOR:
            view.now.all(menu=None)
            return {'CANCELLED'}
        views.enter(context.area)
        menu = view.now['menu']
        if menu is None:
            return {'CANCELLED'}
        x, y = event.mouse_x - self.region.x, event.mouse_y - self.region.y
        if event.type == 'MOUSEMOVE':
            view.now['mouse'] = x, y
            found = menu['pen'].hit(x, y) if menu['pen'] else None
            pick = (found[4], found[5], None) if found and found[4] != 'NOTHING' else None
            if pick != menu['pick'] and (pick or not menu['text']):
                menu['pick'] = pick
                view.redraw()
            return {'RUNNING_MODAL'}
        if event.value != 'PRESS' or event.type.startswith(('TIMER', 'WINDOW', 'INBETWEEN')) or event.type in {'LEFT_SHIFT', 'RIGHT_SHIFT', 'LEFT_CTRL', 'RIGHT_CTRL', 'LEFT_ALT', 'RIGHT_ALT', 'OSKEY'}:
            return {'PASS_THROUGH'} if event.type.startswith(('TIMER', 'WINDOW')) else {'RUNNING_MODAL'}
        if event.type == 'LEFTMOUSE':
            found = menu['pen'].hit(x, y) if menu['pen'] else None
            if found is None:
                return self._close()
            if found[4] == 'ADD':
                return self._close(found[5][1])
            if found[4] == 'CHANGE':
                self._close()
                bpy.ops.wm.call_panel(name="FLOW_PT_schematic_keys", keep_open=True)
                return {'FINISHED'}
            return {'RUNNING_MODAL'}
        if event.type in {'ESC', 'RIGHTMOUSE'} or menu['kind'] == 'KEYS':
            return self._close()
        some = [('ADD', (i[2], i[3]), None) for _head, row in menu['rows'] for i in row]
        if event.type in {'RET', 'NUMPAD_ENTER'}:
            return self._close(menu['pick'][1][1]) if menu['pick'] else {'RUNNING_MODAL'}
        if event.type in {'UP_ARROW', 'DOWN_ARROW'} and some:
            step = 1 if event.type == 'DOWN_ARROW' else -1
            menu['pick'] = some[(some.index(menu['pick']) + step) % len(some) if menu['pick'] in some else 0]
        elif event.type == 'BACK_SPACE' or event.unicode and event.unicode.isprintable():
            text = menu['text'][:-1] if event.type == 'BACK_SPACE' else (menu['text'] + event.unicode).lstrip()
            found = _adding(view.GROUPS, text)
            if found:       # letters that no part has are left out
                first = found[0][1][0]
                menu.update(text=text, rows=found, title=f"Add a Part: {text}" if text else "Add a Part", pick=('ADD', (first[2], first[3]), None) if text else None)
        view.redraw()
        return {'RUNNING_MODAL'}

    def cancel(self, _context):
        from . import schematic_view as view
        view.now.all(menu=None)


class FLOW_PT_schematic_keys(bpy.types.Panel):
    bl_label = "Keys of the Schematic"
    bl_description = "Change the keys of the Schematic"
    bl_space_type = 'NODE_EDITOR'
    bl_region_type = 'HEADER'
    bl_ui_units_x = 40

    def draw(self, context):
        found, row = items(context), self.layout.grid_flow(columns=3, even_columns=True, align=False)
        self.layout.label(text="Click a key and press the new one. Blender keeps it with its own keys", icon='INFO')
        for head, some in KEYS:
            col = row.column()
            col.label(text=head)
            for action, text, _keys in some:
                line = col.split(factor=0.55)
                line.label(text=text)
                line = line.row(align=True)
                for item in found.get(action, ()):
                    line.prop(item, "type", text="", full_event=True)


CLASSES = (FLOW_OT_schematic_menu, FLOW_PT_schematic_keys)
