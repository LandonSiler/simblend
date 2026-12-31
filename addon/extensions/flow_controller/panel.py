# SPDX-License-Identifier: GPL-3.0-or-later
"""The program of a board beside the breadboard: its code with marks at mistakes, its buttons, and what it prints."""
import re

import bpy

from . import _state, api, command, compiler, draft, may_run, maker, mistakes, ours, sketch

INK, SOFT, WHITE, ICE = (0.13, 0.2, 0.3), (0.42, 0.52, 0.62), (1.0, 1.0, 1.0), (0.86, 0.94, 0.985)
CYAN, WARM, RED, GOLD, GREEN = (0.2, 0.67, 0.93), (0.98, 0.5, 0.2), (0.88, 0.2, 0.18), (0.95, 0.62, 0.05), (0.16, 0.7, 0.45)
TONES = {'WORD': (0.1, 0.42, 0.78), 'TEXT': (0.78, 0.36, 0.1), 'NOTE': (0.5, 0.6, 0.66), 'NUMBER': (0.55, 0.25, 0.7), 'CALL': (0.0, 0.5, 0.52), 'MARK': (0.6, 0.35, 0.6)}
WORDS = {
    'ARDUINO': "void int long unsigned float double bool boolean byte char const static struct class enum if else for while do switch case break continue "
               "return true false HIGH LOW INPUT OUTPUT INPUT_PULLUP uint8_t int16_t uint16_t int32_t uint32_t String volatile auto new delete".split(),
    'MICROPYTHON': "def class if elif else for while in not and or is return import from as try except finally with lambda pass break continue global "
                   "nonlocal True False None async await yield raise del assert".split()}
PARTS = {
    'ARDUINO': re.compile(r'(?P<NOTE>//.*|/\*.*?(?:\*/|$))|(?P<TEXT>"(?:\\.|[^"\\])*"?|\'(?:\\.|[^\'\\])*\'?)|(?P<MARK>^\s*#\s*\w+)|(?P<NUMBER>\b(?:0x[\da-fA-F]+|\d[\d.]*)\w*)|(?P<NAME>[A-Za-z_]\w*)'),
    'MICROPYTHON': re.compile(r'(?P<NOTE>#.*)|(?P<TEXT>[rbf]?"""(?:.*?"""|.*)|[rbf]?"(?:\\.|[^"\\])*"?|[rbf]?\'(?:\\.|[^\'\\])*\'?)|(?P<MARK>^\s*@\w+)|(?P<NUMBER>\b(?:0x[\da-fA-F]+|\d[\d.]*)\w*)|(?P<NAME>[A-Za-z_]\w*)')}
MONO = 1


def pieces(line, language):
    """[(text, color)] of a line of code."""
    out, at = [], 0
    for m in PARTS[language].finditer(line):
        kind = m.lastgroup
        if kind == 'NAME':
            kind = 'WORD' if m.group() in WORDS[language] else 'CALL' if line[m.end():m.end() + 1] == "(" else None
        if kind is None:
            continue
        if m.start() > at:
            out.append((line[at:m.start()], INK))
        out.append((m.group(), TONES[kind]))
        at = m.end()
    return out + ([(line[at:], INK)] if at < len(line) else [])


def _mix(a, b, k):
    return tuple(x + (y - x) * k for x, y in zip(a, b))


def _button(pen, x, y, wide, text, what, ui, pick, color=CYAN, full=False):
    lit = pick == what
    strong = 0.85 if full else 0.12
    pen.box(x, y, x + wide, y + 26 * ui, (*_mix(WHITE, color, strong + (0.15 if full else 0.35) * lit), 1), 13 * ui, (*color, 0.95),
            (*_mix(ICE, color, strong + 0.1 + (0.05 if full else 0.35) * lit), 1))
    size = 11 * ui
    text = pen.fit(text, size, wide - 14 * ui, 0, True)
    pen.text(x + (wide - pen.wide(text, size, 0, True)) / 2, y + 9 * ui, text, size, (*(WHITE if full else INK), 1), True)
    pen.spot(x, y, x + wide, y + 26 * ui, 'BRAIN', what)


def state_of(obj, said):
    """(words, color) for what the board does with its program."""
    p = obj.flow_program
    if p.code and not may_run(obj):
        return "Waits for you. Look at the code, then press Allow and Run", WARM
    same = draft(obj) == p.code and p.language == p.runs
    if p.runs == 'ARDUINO' and command() is None and ours(obj) and same:
        return "Runs its pin rules, which do the same as this code. To run your own changes, get a compiler", GREEN
    if p.runs == 'ARDUINO' and command() is None:
        return "Needs a C++ compiler", WARM
    built = maker._built(obj)
    if built and not built.ready and ours(obj) and same:
        return "Compiling. Until then its pin rules do the same as this code", CYAN
    if built and not built.ready:
        return "Compiling. The first time can take half a minute", CYAN
    if not same:
        return "Changed. Press Run to put it on the board", WARM
    net = obj.users_scene[0].flow_net if obj.users_scene else None
    if net and not net.live:
        return "Turn on Live at the top to see it run", SOFT
    if said is None:
        return "Not running", SOFT
    bad = next((text for serious, text in said if serious), None)
    if bad:
        return bad[0].upper() + bad[1:], RED
    if not _playing():
        return "Ready. Press Play to run it", GREEN
    core, scene = api(), obj.users_scene[0]
    return f"Running for {core.live.clock(core.live.seconds(scene))}", GREEN


def _playing():
    return any(w.screen.is_animation_playing for w in bpy.context.window_manager.windows)


def draw(pen, box, ui, scene, obj, pick):
    x0, y0, x1, y1 = box
    ui *= min(max((y1 - y0) / (230 * ui), 0.6), 1.0)        # smaller in a low editor, so that the code still shows
    core, p, wide = api(), obj.flow_program, x1 - x0
    _does, brain, clock = core.live.board(scene, obj.name)
    findings = brain.findings() if hasattr(brain, 'findings') else None
    # Two languages
    half, y = (wide - 6 * ui) / 2, y1 - 30 * ui
    pen.box(x0, y, x1, y + 28 * ui, (*_mix(ICE, CYAN, 0.12), 1), 14 * ui, (*CYAN, 0.6))
    for k, (key, title) in enumerate((('ARDUINO', "Arduino C++"), ('MICROPYTHON', "MicroPython"))):
        a, on = x0 + 3 * ui + k * half, p.language == key
        if on or pick == ('LANGUAGE', key):
            pen.box(a, y + 3 * ui, a + half, y + 25 * ui, (*(WHITE if on else _mix(ICE, CYAN, 0.35)), 1), 11 * ui, (*CYAN, 0.8))
        pen.text(a + (half - pen.wide(title, 11 * ui, 0, on)) / 2, y + 10 * ui, title, 11 * ui, (*INK, 1), on)
        pen.spot(a, y, a + half, y + 28 * ui, 'BRAIN', ('LANGUAGE', key))
    # Buttons
    waits = bool(p.code) and not may_run(obj)
    y, gap = y - 38 * ui, 8 * ui
    each = (wide - 2 * gap) / 3
    _button(pen, x0, y, each, "Allow and Run" if waits else "Run", ('RUN', None), ui, pick, WARM if waits else CYAN, True)
    _button(pen, x0 + each + gap, y, each, "Edit Here", ('EDIT', None), ui, pick)
    _button(pen, x0 + 2 * (each + gap), y, each, "Open in Editor", ('FILE', None), ui, pick)
    if p.language == 'ARDUINO' and (command() is None or compiler.now['busy']):
        y -= 34 * ui
        text = f"{compiler.now['text']} {100 * compiler.now['share']:.0f}%" if compiler.now['busy'] else "Get a Compiler (free, 100 MB)"
        _button(pen, x0, y, wide, text, ('GET', None), ui, pick, WARM)
        if compiler.now['text'] and not compiler.now['busy']:
            y -= 18 * ui
            pen.text(x0, y, pen.fit(compiler.now['text'], 10 * ui, wide), 10 * ui, (*RED, 1))
    # What it does
    text, tone = state_of(obj, findings)
    y -= 22 * ui
    pen.circle(x0 + 6 * ui, y + 3.5 * ui, 4 * ui, (*tone, 1))
    rows = pen.wrap(text, 11 * ui, wide - 18 * ui)[:3]
    for k, row in enumerate(rows):
        pen.text(x0 + 17 * ui, y - 15 * k * ui, row, 11 * ui, (*INK, 1), k == 0 and tone in (GREEN, WARM))
    y -= 15 * (len(rows) - 1) * ui + 14 * ui
    # What it printed
    room = y - y0
    tall = min(max(0.34 * room, 110 * ui), 210 * ui) if room > 320 * ui else 0
    top, out = y, []
    if tall:
        out.append(_printed(pen, (x0, y0, x1, y0 + tall), ui, obj, brain, clock, core))
        _state['said'][obj.name] = y0 + tall + 24 * ui
        bottom = y0 + tall + 34 * ui
    else:
        # Too low for both, so they take turns
        at, y, bottom = x0, y - 14 * ui, y0
        for key, title in (('CODE', "Code"), ('SAID', "Serial Monitor")):
            on, size = _state['tab'] == key, pen.wide(title, 11 * ui, 0, True)
            pen.text(at, y, title, 11 * ui, (*(INK if on or pick == ('TAB', key) else SOFT), 1), True)
            if on:
                pen.box(at, y - 7 * ui, at + size, y - 4.5 * ui, (*CYAN, 1), 1 * ui)
            pen.spot(at - 8 * ui, y - 8 * ui, at + size + 8 * ui, y + 16 * ui, 'BRAIN', ('TAB', key))
            at += size + 24 * ui
        top = y - 14 * ui
        _state['said'][obj.name] = 1e9 if _state['tab'] == 'SAID' else 0
        if _state['tab'] == 'SAID':
            return [_printed(pen, (x0, y0, x1, top), ui, obj, brain, clock, core, False)]
    if top - bottom > 30 * ui:
        out.append(_code(pen, (x0, bottom, x1, top), ui, obj, pick, core, brain))
    return out


def _frame(pen, box, ui):
    x0, y0, x1, y1 = box
    pen.box(x0, y0, x1, y1, (1, 1, 1, 1), 9 * ui, (*CYAN, 0.55), (0.965, 0.985, 1.0, 1))


def _bar(pen, box, ui, share, at):
    """A quiet scroll bar. share: how much is seen, at: how far down it is."""
    x0, y0, x1, y1 = box
    size = max((y1 - y0) * share, 14 * ui)
    top = y1 - (y1 - y0 - size) * at
    pen.box(x1 - 7 * ui, top - size, x1 - 4 * ui, top, (*CYAN, 0.65), 1.5 * ui)


def _code(pen, box, ui, obj, pick, core, brain):
    language, rows = obj.flow_program.language, draft(obj).replace("\t", "    ").split("\n")
    x0, y0, x1, y1 = box
    _frame(pen, box, ui)
    marks = {}
    for line, kind, text in mistakes(obj):
        if line not in marks or kind == "error" and marks[line][0] != "error":
            marks[line] = kind, text
    error = brain.error() if hasattr(brain, 'error') and draft(obj) == obj.flow_program.code else None
    if error and error[0]:
        marks[error[0]] = "error", error[1]
    size, step = 11 * ui, 16.5 * ui
    inner, side = (x0 + 1 * ui, y0 + 5 * ui, x1 - 1 * ui, y1 - 5 * ui), 40 * ui
    under = core.canvas.Canvas(ui)
    lines = []          # [(line of the code or 0, text or message, kind)]
    for k, row in enumerate(rows, 1):
        lines.append((k, row, None))
        if k in marks:
            lines += [(0 if n else -k, part, marks[k][0]) for n, part in enumerate(under.wrap(marks[k][1], 10 * ui, x1 - x0 - side - 26 * ui)[:3])]
    whole, seen = len(lines) * step + 10 * ui, inner[3] - inner[1]
    key = 'CODE', obj.name
    _state['most'][key] = max(whole - seen, 0.0)
    off = _state['scroll'][key] = min(max(_state['scroll'].get(key, 0.0), 0.0), _state['most'][key])
    under.fan([(x0 + 1 * ui, y0), (x0 + side - 8 * ui, y0), (x0 + side - 8 * ui, y1), (x0 + 1 * ui, y1)], (*ICE, 0.7))
    last = 0
    for n, (k, row, kind) in enumerate(lines):
        y = inner[3] - 4 * ui + off - (n + 1) * step
        if k > 0:
            last = k
        if y > inner[3] or y + step < inner[1]:
            continue
        if kind:
            tone = RED if kind == "error" else GOLD
            under.fan([(x0 + 1 * ui, y), (x1 - 1 * ui, y), (x1 - 1 * ui, y + step), (x0 + 1 * ui, y + step)], (*tone, 0.13))
            if k:
                under.icon('WARNING', x0 + 11 * ui, y + 3 * ui, 11 * ui, (*tone, 1))
            under.text(x0 + side, y + 4.5 * ui, row, 10 * ui, (*_mix(tone, INK, 0.35), 1))
        else:
            if k in marks:
                tone = RED if marks[k][0] == "error" else GOLD
                under.fan([(x0 + 1 * ui, y), (x1 - 1 * ui, y), (x1 - 1 * ui, y + step), (x0 + 1 * ui, y + step)], (*tone, 0.13))
            elif pick == ('EDIT', k):
                under.fan([(x0 + 1 * ui, y), (x1 - 1 * ui, y), (x1 - 1 * ui, y + step), (x0 + 1 * ui, y + step)], (*CYAN, 0.12))
            text = str(k)
            under.text(x0 + side - 13 * ui - under.wide(text, 9.5 * ui, MONO), y + 4.5 * ui, text, 9.5 * ui, (*SOFT, 0.9), font=MONO)
            x, one = x0 + side, under.wide("0", size, MONO)
            for part, tone in pieces(row[:240], language):
                if part.strip():
                    skip = len(part) - len(part.lstrip())
                    under.text(x + skip * one, y + 4.5 * ui, part.strip(), size, (*tone, 1), font=MONO)
                x += len(part) * one
                if x > x1:
                    break
        under.spot(x0, y, x1, y + step, 'BRAIN', ('EDIT', last))
    if _state['most'][key]:
        _bar(under, inner, ui, seen / whole, off / _state['most'][key])
    return under, inner


def _printed(pen, box, ui, obj, brain, clock, core, title=True):
    x0, y0, x1, y1 = box
    if title:
        at = pen.text(x0, y1 + 9 * ui, "SERIAL", 10.5 * ui, (*INK, 1), True, apart=1 * ui)
        pen.text(at + 8 * ui, y1 + 9.5 * ui, "通信", 8.5 * ui, (*CYAN, 1), apart=2 * ui)
    text = brain.said(clock) if hasattr(brain, 'said') else ""
    lines = text.replace("\t", "    ").split("\n")
    if lines and not lines[-1]:
        lines.pop()
    # A line to answer the program
    field, high = core.field, 24 * ui
    waits = getattr(brain, 'hungry', False)
    field.draw(pen, (x0, y0, x1, y0 + high), ui, ('SERIAL', obj.name), "The program waits for text. Type here" if waits else "Send text to the program", 10.5)
    if waits:
        pen.circle(x1 - 14 * ui, y0 + high / 2, 4 * ui, (*WARM, 1))
    pen.spot(x0, y0, x1, y0 + high, 'BRAIN', ('TYPE', None))
    y0 += high + 8 * ui
    _frame(pen, (x0, y0, x1, y1), ui)
    under, step = core.canvas.Canvas(ui), 15 * ui
    inner = x0 + 1 * ui, y0 + 6 * ui, x1 - 1 * ui, y1 - 6 * ui
    if not lines:
        under.text(x0 + 13 * ui, y1 - 22 * ui, "What the program prints shows up here", 10.5 * ui, (*SOFT, 1))
        return under, inner
    whole, seen = len(lines) * step, inner[3] - inner[1]
    key = 'SAID', obj.name
    _state['most'][key] = max(whole - seen, 0.0)
    off = _state['scroll'][key] = min(max(_state['scroll'].get(key, 0.0), 0.0), _state['most'][key])
    base = inner[1] if whole > seen else inner[3] - whole       # the newest line stays in view
    for n, row in enumerate(reversed(lines)):
        y = base - off + n * step
        if y > inner[3]:
            break
        if y + step > inner[1]:
            under.text(x0 + 13 * ui, y + 4 * ui, row[:200], 10.5 * ui, (*INK, 1), font=MONO)
    if _state['most'][key]:
        _bar(under, inner, ui, seen / whole, 1 - off / _state['most'][key])
    return under, inner
