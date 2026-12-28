# SPDX-License-Identifier: GPL-3.0-or-later
"""The chat: a small bubble in the lower right corner that opens to a panel of about a quarter of the window."""
import math
import time

import bpy

from . import tools
from .chat import talk

WHITE, ICE = (1.0, 1.0, 1.0), (0.84, 0.925, 0.98)
CYAN, INK, SOFT, WARM, RED = (0.16, 0.68, 0.92), (0.1, 0.19, 0.3), (0.4, 0.5, 0.61), (1.0, 0.42, 0.18), (0.86, 0.2, 0.22)
MONO = 1
KEY = 'flow_ai'
IDEAS = ("Check my circuit and explain what you find", "Build a traffic light with an Arduino Uno", "What does each part in my scene do?")
now = {'open': False, 'scroll': 0.0, 'most': 0.0, 'seen': 0, 'pick': None, 'unfold': set(), 'beat': 0.0}
_spots = {}         # {region pointer: (Canvas with the places to click, box of the panel or the bubble)}
_rows = {}          # {(text, width): lines}
_ways, _keys = [], []


def _core():
    return tools.api()


def _prefs():
    entry = bpy.context.preferences.addons.get(__package__)
    return entry.preferences if entry else None


def place(window):
    """The area that shows the bubble: the largest 3D view, or else the largest node editor of Flow Network."""
    own = _prefs()
    if own is None or not own.bubble or own.where == 'SIM' and not window.workspace.name.startswith("Sim"):
        return None
    areas = window.screen.areas
    views = [a for a in areas if a.type == 'VIEW_3D'] or \
        [a for a in areas if a.type == 'NODE_EDITOR' and (a.spaces.active.tree_type or "").startswith("Flow")]
    return max(views, key=lambda a: a.width * a.height, default=None)


def redraw():
    if bpy.app.background:
        return
    for window in bpy.context.window_manager.windows:
        area = place(window)
        if area:
            area.tag_redraw()


def news():
    """How many things the user has not seen, and whether something waits for them."""
    asks = any(c['state'] == 'OPEN' for c in tools.cards)
    return (0 if now['open'] else sum(e['kind'] in {'AI', 'BAD'} for e in talk.entries[now['seen']:])), asks


# ---- drawing

def draw():
    context = bpy.context
    core, area, region = _core(), context.area, context.region
    here = region.as_pointer()
    if core is None or area != place(context.window):
        _spots.pop(here, None)
        return
    ui = context.preferences.system.ui_scale
    pen = core.canvas.Canvas(ui)
    left, low, right, high = core.canvas.margins(context)
    if right - left < 130 * ui or high - low < 90 * ui:
        _spots.pop(here, None)
        return
    aside, deep = _gizmos(context, ui)
    if not now['open']:
        _spots[here] = pen, _bubble(pen, right - 18 * ui - (aside if low + 70 * ui > high - deep else 0), low + 18 * ui, ui)
        pen.draw(1.4)
        return
    room = (left + 12 * ui, low + 12 * ui, right - 12 * ui, high - 12 * ui)
    window = context.window
    wide = min(max(min(window.width * 0.4, 640 * ui), 330 * ui), room[2] - room[0])
    tall = min(max(window.height * 0.5, 300 * ui), room[3] - room[1])
    if room[1] + tall > high - deep and room[2] - room[0] - aside > 300 * ui:
        room = (*room[:2], room[2] - aside, room[3])
        wide = min(wide, room[2] - room[0])
    box = (room[2] - wide, room[1], room[2], room[1] + tall)
    _panel(core, pen, box, ui, region, here)


def _gizmos(context, ui):
    """(width, height) of the corner with Blender's own view buttons, which get every click there before anything else."""
    space, view = context.space_data, context.preferences.view
    if space.type != 'VIEW_3D' or not space.show_gizmo or not space.show_gizmo_navigate or view.mini_axis_type == 'NONE' and not view.show_navigate_ui:
        return 0, 0
    ball = view.gizmo_size_navigate_v3d if view.mini_axis_type == 'GIZMO' else 40
    return (ball + 22) * ui, (ball + 20 + (150 if view.show_navigate_ui else 0)) * ui


def _bubble(pen, x1, y0, ui):
    size = 46 * ui
    x0, y1 = x1 - size, y0 + size
    cx, cy, count, asks = (x0 + x1) / 2, (y0 + y1) / 2, *news()
    for k in range(3):
        pen.circle(cx, cy - 2 * ui, size / 2 + (2 + 2.5 * k) * ui, (0.1, 0.25, 0.4, 0.08), 32)
    ring = [(cx + size / 2 * math.cos(2 * math.pi * k / 40), cy + size / 2 * math.sin(2 * math.pi * k / 40)) for k in range(40)]
    pen.fan(ring, (*WHITE, 0.97), low=(*ICE, 0.97))
    pen.line(ring, (*CYAN, 0.95), True)
    if talk.busy:           # an arc that goes round
        a = time.monotonic() * 200 % 360
        for r in (3.5, 5):
            pen.line([(cx + (size / 2 + r * ui) * math.cos(math.radians(a + 6 * k)), cy + (size / 2 + r * ui) * math.sin(math.radians(a + 6 * k)))
                      for k in range(16)], (*CYAN, 0.9))
    _speech(pen, cx, cy, 22 * ui, CYAN)
    if count or asks:
        pen.circle(x1 - 6 * ui, y1 - 6 * ui, 7.5 * ui, (*(WARM if asks else CYAN), 1), 20)
        text = "?" if asks else str(min(count, 9))
        pen.text(x1 - 6 * ui - pen.wide(text, 9.5 * ui, 0, True) / 2, y1 - 9.5 * ui, text, 9.5 * ui, (*WHITE, 1), True)
    pen.spot(x0, y0, x1, y1, 'OPEN')
    return x0, y0, x1, y1


def _speech(pen, cx, cy, size, color):
    """A speech bubble with three dots."""
    w, h = size / 2, size * 0.36
    pen.fan([(cx - w * 0.55, cy - h * 0.6), (cx - w * 0.1, cy - h * 0.6), (cx - w * 0.6, cy - h * 1.6)], (*color, 1))
    pen.box(cx - w, cy - h * 0.8, cx + w, cy + h * 1.1, (*color, 1), size * 0.2)
    for k in (-1, 0, 1):
        pen.circle(cx + k * size * 0.24, cy + h * 0.15, size * 0.075, (*WHITE, 1), 10)


def _button(pen, x, y, wide, text, action, what, ui, color=CYAN, full=False, tall=26):
    mix = lambda a, b, k: tuple(p + (q - p) * k for p, q in zip(a, b))
    strong = 0.85 if full else 0.12
    pen.box(x, y, x + wide, y + tall * ui, (*mix(WHITE, color, strong), 1), tall / 2 * ui, (*color, 0.95), (*mix(ICE, color, strong + 0.1), 1))
    size = 11 * ui
    text = pen.fit(text, size, wide - 14 * ui, 0, True)
    pen.text(x + (wide - pen.wide(text, size, 0, True)) / 2, y + (tall / 2 - 4) * ui, text, size, (*(WHITE if full else INK), 1), True)
    pen.spot(x, y, x + wide, y + tall * ui, action, what)


def _sign(pen, x, y, size, action, points, ui):
    """A small round button with a drawn sign."""
    pen.circle(x, y, size, (*WHITE, 1), 24)
    pen.line([(x + size * math.cos(2 * math.pi * k / 24), y + size * math.sin(2 * math.pi * k / 24)) for k in range(24)], (*CYAN, 0.8), True)
    for row in points:
        pen.line([(x + a * size * 0.45, y + b * size * 0.45) for a, b in row], (*INK, 1))
    pen.spot(x - size - 2 * ui, y - size - 2 * ui, x + size + 2 * ui, y + size + 2 * ui, action)


def _panel(core, pen, box, ui, region, here):
    x0, y0, x1, y1 = box
    talk_on, field = bool(talk.entries), core.field
    now['seen'] = len(talk.entries)
    for k in range(4):
        off = (2 + 3 * k) * ui
        pen.box(x0 - off, y0 - off - 2 * ui, x1 + off, y1 + off - 2 * ui, (0.1, 0.25, 0.4, 0.055), 18 * ui)
    pen.box(x0, y0, x1, y1, (*WHITE, 0.975), 14 * ui, (*CYAN, 0.9), (*ICE, 0.975))
    top = y1 - 40 * ui
    _speech(pen, x0 + 25 * ui, y1 - 20 * ui, 17 * ui, CYAN)
    x = pen.text(x0 + 42 * ui, y1 - 25 * ui, "ASSISTANT", 13 * ui, (*INK, 1), True, apart=1.2 * ui)
    if x1 - x > 190 * ui:
        pen.text(x + 6 * ui, y1 - 24.5 * ui, "\u30a2\u30b7\u30b9\u30bf\u30f3\u30c8", 9.5 * ui, (*SOFT, 0.9))
    _sign(pen, x1 - 23 * ui, y1 - 20 * ui, 10.5 * ui, 'CLOSE', [((-1, 0.3), (0, -0.6), (1, 0.3))], ui)
    if talk_on:
        _button(pen, x1 - 92 * ui, y1 - 31 * ui, 50 * ui, "New", 'NEW', None, ui, tall=22)
    pen.line([(x0 + 14 * ui, top), (x1 - 14 * ui, top)], (*CYAN, 0.45))
    # where to write
    pad, size = 14 * ui, 12 * ui
    own, text = _prefs(), field.text_of(KEY)
    room = x1 - x0 - 2 * pad - 74 * ui
    if own.usable():
        many = min(len(field.lines(pen, text, len(text), size, room - 26 * ui, True)[0]), 5) if text else 1
        spot = (x0 + pad, y0 + pad, x0 + pad + room, y0 + pad + (17.4 * many + 15) * ui)
        field.draw(pen, spot, ui, KEY, "Ask, or say what to build", 12)
        pen.spot(*spot, 'WRITE')
        if field.now['key'] == KEY:
            field.now['box'] = (region.x + spot[0], region.y + spot[1], region.x + x1 - pad, region.y + spot[3])
        if talk.busy:
            _button(pen, x1 - pad - 64 * ui, y0 + pad + 2 * ui, 64 * ui, "Stop", 'STOP', None, ui, WARM, tall=28)
        else:
            _button(pen, x1 - pad - 64 * ui, y0 + pad + 2 * ui, 64 * ui, "Send", 'SEND', None, ui, full=bool(text.strip()), tall=28)
        floor = spot[3] + 8 * ui
    else:
        floor = y0 + pad
    if talk.busy:
        dots = int(time.monotonic() * 2.5) % 3
        for k in range(3):
            pen.circle(x0 + pad + (6 + 9 * k) * ui, floor + 7 * ui, (2.8 if k == dots else 2) * ui, (*CYAN, 1 if k == dots else 0.5), 12)
        pen.text(x0 + pad + 36 * ui, floor + 3 * ui, pen.fit(talk.note or "Thinking", 10.5 * ui, x1 - x0 - 2 * pad - 40 * ui), 10.5 * ui, (*SOFT, 1))
        floor += 22 * ui
    view = (x0 + 3 * ui, floor, x1 - 3 * ui, top - 1 * ui)
    inner = core.canvas.Canvas(ui)
    _talk(core, inner, view, ui, own)
    pen.draw(1.3)
    inner.cut(view)
    inner.draw(1.3, clip=view)
    pen.spots += inner.spots
    _spots[here] = pen, box


def _lines(pen, text, size, room):
    """Lines of a text that may have several paragraphs and lists: [(indent, text)]."""
    key = text, round(room), round(size, 2)
    if key not in _rows:
        if len(_rows) > 400:
            _rows.clear()
        out = []
        for part in text.replace("**", "").replace("`", "").split("\n"):
            bare = part.strip().lstrip("#").strip()
            if not bare:
                if out and out[-1][1]:
                    out.append((0, ""))
                continue
            item = bare[:2] in {"- ", "* "}
            indent = size if item else 0
            for k, line in enumerate(pen.wrap(bare[2:] if item else bare, size, room - indent)):
                while pen.wide(line, size) > room - indent and len(line) > 1:       # a word without a gap
                    cut = max(int(len(line) * (room - indent) / pen.wide(line, size)) - 1, 1)
                    out.append((indent, line[:cut]))
                    line = line[cut:]
                out.append((-indent if item and k == 0 else indent, line))
        while out and not out[-1][1]:
            out.pop()
        _rows[key] = out
    return _rows[key]


def _write(pen, x, top, rows, size, color):
    for indent, line in rows:
        top -= size * (1.5 if line else 0.7)
        if indent < 0:
            pen.circle(x + size * 0.35, top + size * 0.68, size * 0.16, (*CYAN, 1), 8)
        pen.text(x + abs(indent), top + size * 0.34, line, size, (*color, 1))
    return top


def _high(rows, size):
    return sum(size * (1.5 if line else 0.7) for _indent, line in rows)


def _talk(core, pen, view, ui, own):
    """All that was said, the latest at the bottom."""
    x0, y0, x1, y1 = view
    pad, size = 13 * ui, 12 * ui
    if not own.usable():
        return _no_key(pen, view, ui, own)
    if not talk.entries:
        return _hello(pen, view, ui)
    blocks = []         # [(height, function that draws it below a height)]
    wide = x1 - x0 - 2 * pad
    with talk.lock:
        entries = [dict(e) for e in talk.entries]
    for e in entries:
        if e['kind'] == 'CARD':
            blocks.append(_card(pen, x0 + pad, wide, e['card'], ui))
        elif e['kind'] == 'ME':
            rows = _lines(pen, e['text'], size, wide * 0.82 - 24 * ui)
            most = max((pen.wide(t, size) for _i, t in rows), default=0) + 24 * ui
            high = _high(rows, size) + 14 * ui

            def mine(top, rows=rows, most=most, high=high):
                pen.box(x1 - pad - most, top - high, x1 - pad, top, (0.78, 0.92, 1.0, 1), 11 * ui, (*CYAN, 0.5), (0.68, 0.87, 0.98, 1))
                _write(pen, x1 - pad - most + 12 * ui, top - 6 * ui, rows, size, INK)
            blocks.append((high + 12 * ui, mine))
        elif e['kind'] == 'DO':
            def did(top, e=e):
                tone = RED if e.get('bad') else (0.13, 0.62, 0.42)
                if e.get('bad'):
                    pen.icon('WARNING', x0 + pad + 2 * ui, top - 14 * ui, 10 * ui, (*tone, 1))
                else:
                    pen.icon('CHECK', x0 + pad + 2 * ui, top - 14 * ui, 10 * ui, (*tone, 1))
                pen.text(x0 + pad + 19 * ui, top - 13 * ui, pen.fit(e['text'], 10.5 * ui, wide - 24 * ui), 10.5 * ui, (*SOFT, 1))
            blocks.append((19 * ui, did))
        else:
            bad = e['kind'] == 'BAD'
            inset = 12 * ui if bad else 2 * ui
            rows = _lines(pen, e['text'], size, wide - 2 * inset - (0 if bad else 14 * ui))
            last = e is entries[-1]
            again = bad and last and talk.again and not talk.busy
            keyed = bad and e.get('reason') == 'KEY'
            high = _high(rows, size) + (14 * ui if bad else 0) + (34 * ui if again or keyed else 0)

            def said(top, rows=rows, high=high, bad=bad, inset=inset, again=again, keyed=keyed):
                if bad:
                    pen.box(x0 + pad, top - high, x1 - pad, top, (1.0, 0.94, 0.92, 1), 9 * ui, (*WARM, 0.8))
                end = _write(pen, x0 + pad + inset, top - (6 * ui if bad else 0), rows, size, INK)
                if keyed:
                    _button(pen, x0 + pad + inset, end - 32 * ui, 130 * ui, "Open Preferences", 'PREFS', None, ui, WARM, tall=24)
                elif again:
                    _button(pen, x0 + pad + inset, end - 32 * ui, 92 * ui, "Try Again", 'AGAIN', None, ui, WARM, tall=24)
            blocks.append((high + 13 * ui, said))
    whole, seen = sum(h for h, _f in blocks) + 14 * ui, y1 - y0
    now['most'] = max(whole - seen, 0.0)
    now['scroll'] = min(max(now['scroll'], 0.0), now['most'])       # counted from the end
    top = y1 - 10 * ui + now['most'] - now['scroll']
    for high, put in blocks:
        if top - high < y1 and top > y0:
            put(top)
        top -= high
    if now['most']:
        size = max(seen * seen / whole, 18 * ui)
        low = y0 + (seen - size) * now['scroll'] / now['most']
        pen.box(x1 - 6 * ui, low, x1 - 3 * ui, low + size, (*CYAN, 0.6), 1.5 * ui)


def _card(pen, x, wide, card, ui):
    """The question whether a program may run, with its code."""
    code = card['code'].replace("\t", "    ").rstrip().split("\n")
    key = id(card)
    whole = key in now['unfold']
    rows = code if whole else code[:6]
    state, size = card['state'], 10 * ui
    why = pen.wrap(card['why'], 11.5 * ui, wide - 28 * ui)
    title = {'OPEN': f"May {card['board']} run this program?", 'YES': f"{card['board']} runs this program", 'NO': f"{card['board']} does not run this program",
             'OLD': f"An older program of {card['board']}"}[state]
    if state != 'OPEN':
        rows, why = [], []
    more = len(code) > 6 and state == 'OPEN'
    high = 28 * ui + len(why) * 17 * ui + (len(rows) * 15 * ui + 14 * ui if rows else 0) + (20 * ui if more else 0) + (42 * ui if state == 'OPEN' else 4 * ui)

    def put(top):
        tone = WARM if state == 'OPEN' else CYAN if state == 'YES' else SOFT
        pen.box(x, top - high, x + wide, top, (*WHITE, 1), 10 * ui, (*tone, 0.9), (*ICE, 1))
        y = top - 20 * ui
        pen.text(x + 14 * ui, y, pen.fit(title, 12 * ui, wide - 28 * ui, 0, True), 12 * ui, (*INK, 1), True)
        for line in why:
            y -= 17 * ui
            pen.text(x + 14 * ui, y, line, 11.5 * ui, (*SOFT, 1))
        if rows:
            y -= 8 * ui
            tall = len(rows) * 15 * ui + 8 * ui
            pen.box(x + 12 * ui, y - tall, x + wide - 12 * ui, y, (*WHITE, 1), 5 * ui, (*CYAN, 0.45))
            each = max(int((wide - 44 * ui) / pen.wide("0", size, MONO)), 4)
            for k, line in enumerate(rows):
                pen.text(x + 21 * ui, y - (k + 1) * 15 * ui, line if len(line) <= each else line[:each - 3] + "...", size, (*INK, 1), font=MONO)
            y -= tall
        if more:
            text = "Show less" if whole else f"Show all {len(code)} lines"
            pen.text(x + 14 * ui, y - 15 * ui, text, 10.5 * ui, (0.05, 0.5, 0.75, 1))
            pen.spot(x + 10 * ui, y - 20 * ui, x + 24 * ui + pen.wide(text, 10.5 * ui), y - 1 * ui, 'UNFOLD', key)
            y -= 20 * ui
        if state == 'OPEN':
            _button(pen, x + 14 * ui, y - 34 * ui, 96 * ui, "Allow", 'YES', key, ui, full=True)
            _button(pen, x + 118 * ui, y - 34 * ui, 80 * ui, "Refuse", 'NO', key, ui, SOFT)
    return high + 12 * ui, put


def _hello(pen, view, ui):
    x0, _y0, x1, y1 = view
    room = x1 - x0 - 36 * ui
    top = pen.paragraph(x0 + 18 * ui, y1 - 14 * ui, room, "I can build circuits and pipe networks, change them, test them and explain what happens.", 12.5 * ui, (*INK, 1))
    top -= 12 * ui
    for k, idea in enumerate(IDEAS):
        wide = min(pen.wide(idea, 11 * ui, 0, True) + 28 * ui, room)
        _button(pen, x0 + 18 * ui, top - 27 * ui, wide, idea, 'IDEA', k, ui)
        top -= 35 * ui


def _no_key(pen, view, ui, own):
    x0, _y0, x1, y1 = view
    room = x1 - x0 - 36 * ui
    if not bpy.app.online_access:
        title, text = "Blender may not go online", "Turn on Allow Online Access in the System tab of Blender's preferences to use the assistant."
    else:
        title, text = "One thing is needed first", ("The assistant runs on Claude, through your own Anthropic account. Create an API key at "
                                                    "platform.claude.com and paste it into the preferences. It is kept there and never in your .blend file.")
    top = y1 - 30 * ui
    pen.text(x0 + 18 * ui, top, title, 13.5 * ui, (*INK, 1), True)
    top = pen.paragraph(x0 + 18 * ui, top - 4 * ui, room, text, 12 * ui, (*SOFT, 1)) - 12 * ui
    _button(pen, x0 + 18 * ui, top - 27 * ui, 140 * ui, "Open Preferences", 'PREFS', None, ui, full=True)
    if bpy.app.online_access and room > 290 * ui:
        _button(pen, x0 + 168 * ui, top - 27 * ui, 122 * ui, "Get an API Key", 'SITE', None, ui)


# ---- clicks

def write():
    core = _core()

    def done(text):
        if talk.busy:           # what is typed while it works stays there
            core.field.now.update(text=text, at=len(text))
        else:
            send(bpy.context, text)
    core.field.begin(KEY, done, many=True)


def send(context, text):
    import json
    core, own = _core(), _prefs()
    if core is None or talk.busy or not text.strip():
        return
    now['scroll'] = 0.0
    talk.send(text, own.secret(), own.model, own.effort, json.dumps(core.describe('index'), ensure_ascii=False, separators=(",", ":")))
    redraw()


def act(context, action, what):
    core, own = _core(), _prefs()
    if action == 'OPEN':
        now.update(open=True, scroll=0.0)
        if own.usable():
            write()      # so that what is typed does not reach Blender's own shortcuts
    elif action == 'CLOSE':
        core.field.stop()
        now.update(open=False, seen=len(talk.entries))
    elif action == 'NEW':
        core.field.stop()
        talk.reset()
        tools.cards[:] = [c for c in tools.cards if c['state'] == 'OPEN' and c['source'] != 'CHAT']
        for card in tools.cards:
            talk.add('CARD', "", card=card)
        now.update(scroll=0.0, seen=0)
    elif action == 'WRITE':
        write()
    elif action == 'SEND':
        text = core.field.text_of(KEY)
        if text.strip():
            core.field.stop()
            core.field.kept.pop(KEY, None)
            send(context, text)
        else:
            write()
    elif action == 'STOP':
        talk.stop()
    elif action == 'AGAIN':
        talk.go(own.secret(), own.model, own.effort)
    elif action == 'IDEA':
        send(context, IDEAS[what])
    elif action in {'YES', 'NO'}:
        card = next((c for c in tools.cards if id(c) == what), None)
        if card:
            tools.decide(card, action == 'YES')
    elif action == 'UNFOLD':
        now['unfold'] ^= {what}
    elif action == 'PREFS':
        bpy.ops.preferences.addon_show('INVOKE_DEFAULT', module=__package__)
    elif action == 'SITE':
        bpy.ops.wm.url_open(url="https://platform.claude.com/settings/keys")


class FLOWA_OT_bubble(bpy.types.Operator):
    bl_idname = "flow_ai.bubble"
    bl_label = "Flow Assistant"
    bl_options = {'INTERNAL'}
    move: bpy.props.IntProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.region and context.region.type == 'WINDOW' and context.region.as_pointer() in _spots and context.area == place(context.window)

    def invoke(self, context, event):
        pen, box = _spots[context.region.as_pointer()]
        x, y = event.mouse_region_x, event.mouse_region_y
        if not (box[0] <= x <= box[2] and box[1] <= y <= box[3]):
            return {'PASS_THROUGH'}
        if self.move:
            if not now['open']:
                return {'PASS_THROUGH'}
            now['scroll'] = min(max(now['scroll'] - self.move * 48 * context.preferences.system.ui_scale, 0.0), now['most'])
        else:
            spot = pen.hit(x, y)
            if spot:
                act(context, spot[4], spot[5])
        redraw()
        return {'FINISHED'}


CLASSES = (FLOWA_OT_bubble,)


def attach():
    """Lie on top of what Flow Network draws, and get the clicks before it does. So this comes after its own start."""
    detach()
    if bpy.app.background:
        return
    for space in (bpy.types.SpaceView3D, bpy.types.SpaceNodeEditor):
        _ways.append((space, space.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL')))
    keys = bpy.context.window_manager.keyconfigs.addon
    if not keys:
        return
    for name, space in (("3D View", 'VIEW_3D'), ("Node Editor", 'NODE_EDITOR'), ("View2D", 'EMPTY')):
        table = keys.keymaps.new(name=name, space_type=space)
        rows = [('LEFTMOUSE', 0)] if name == "Node Editor" else [('WHEELUPMOUSE', -1), ('WHEELDOWNMOUSE', 1)]
        rows += [('LEFTMOUSE', 0)] if name == "3D View" else []
        for kind, move in rows:
            item = table.keymap_items.new(FLOWA_OT_bubble.bl_idname, kind, 'PRESS', head=True)
            item.properties.move = move
            _keys.append((table, item))


def detach():
    for space, way in _ways:
        space.draw_handler_remove(way, 'WINDOW')
    _ways.clear()
    for table, item in _keys:
        table.keymap_items.remove(item)
    _keys.clear()
    _spots.clear()
