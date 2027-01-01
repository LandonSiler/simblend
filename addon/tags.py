# SPDX-License-Identifier: GPL-3.0-or-later
"""The labels next to the parts in the 3D view: their values, looks and presets, and clicks on them."""
import json
import os
import re
import time
import zlib

import bpy
import numpy as np
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty, IntProperty, StringProperty)
from mathutils import Vector

from . import check, clock, core, display, live, look, model, nodes, styles
from .canvas import Canvas, margins, stencil
from .canvas import step as step_of
from .pace import timed

FLASH = 1.4         # seconds that a click keeps glowing
KINDS = ('VOLTS', 'AMPS', 'WATTS', 'HEAT', 'STORE', 'FLUID', 'OTHER')

# Settings of every look. The presets below only name what they change.
DEFAULTS = {
    'show': 'ALL', 'lines': 4, 'size': 12.0, 'title_size': 1.15, 'bold': True, 'mono': False, 'capitals': False,
    'icons': True, 'graph': False, 'pointer': True, 'gap': 14.0, 'padding': 7.0, 'corners': 6.0, 'edge': 1.2,
    'bar': 'STATE', 'shadow': 0.5, 'by_unit': True, 'opacity': 0.82, 'glow': 0.0, 'marks': False,
    'controls': True,
    'back': (0.055, 0.065, 0.085), 'back_low': (0.03, 0.036, 0.05), 'edge_color': (0.3, 0.35, 0.42), 'title_color': (1.0, 1.0, 1.0),
    'text_color': (0.72, 0.78, 0.85), 'chosen_color': (1.0, 0.62, 0.15),
    'volts': (1.0, 0.82, 0.25), 'amps': (0.35, 0.8, 1.0), 'watts': (1.0, 0.6, 0.85), 'heat': (1.0, 0.5, 0.3),
    'store': (0.5, 0.95, 0.55), 'fluid': (0.4, 0.75, 1.0), 'other': (0.88, 0.9, 0.93),
}
PRESETS = {
    'Cards': {},
    'Hologram': {       # goes with the Parts Guide
        'back': (1.0, 1.0, 1.0), 'back_low': (0.78, 0.9, 0.98), 'opacity': 0.88, 'edge': 1.2, 'edge_color': (0.35, 0.78, 0.95),
        'corners': 5.0, 'padding': 9.0, 'glow': 0.6, 'marks': True, 'bar': 'NONE', 'title_color': (0.1, 0.2, 0.32),
        'text_color': (0.42, 0.52, 0.62), 'volts': (0.85, 0.5, 0.0), 'amps': (0.0, 0.52, 0.8), 'watts': (0.8, 0.2, 0.55),
        'heat': (0.9, 0.3, 0.1), 'store': (0.05, 0.58, 0.36), 'fluid': (0.0, 0.48, 0.85), 'other': (0.2, 0.32, 0.45),
        'chosen_color': (1.0, 0.45, 0.2), 'shadow': 0.0, 'graph': True},
    'Plain': {
        'icons': False, 'pointer': False, 'corners': 0.0, 'edge': 0.0, 'bar': 'NONE', 'by_unit': False, 'opacity': 0.55,
        'title_size': 1.0, 'gap': 6.0, 'padding': 4.0, 'shadow': 0.9, 'other': (0.8, 0.9, 1.0), 'text_color': (0.8, 0.9, 1.0)},
    'Neon': {
        'back': (0.02, 0.01, 0.05), 'opacity': 0.75, 'edge': 2.0, 'edge_color': (0.9, 0.15, 0.95), 'corners': 10.0,
        'title_color': (0.3, 1.0, 0.95), 'text_color': (0.7, 0.6, 0.95), 'volts': (1.0, 0.95, 0.2), 'amps': (0.1, 0.95, 1.0),
        'watts': (1.0, 0.25, 0.75), 'heat': (1.0, 0.4, 0.15), 'store': (0.3, 1.0, 0.4), 'other': (0.95, 0.9, 1.0),
        'chosen_color': (1.0, 1.0, 1.0), 'graph': True, 'bar': 'NONE'},
    'Blueprint': {
        'back': (0.03, 0.14, 0.32), 'opacity': 0.92, 'edge': 1.0, 'edge_color': (0.75, 0.88, 1.0), 'corners': 0.0,
        'mono': True, 'capitals': True, 'bar': 'NONE', 'title_color': (1.0, 1.0, 1.0), 'text_color': (0.62, 0.78, 0.95),
        'by_unit': False, 'other': (0.88, 0.95, 1.0), 'chosen_color': (1.0, 0.9, 0.3), 'shadow': 0.0},
    'Terminal': {
        'back': (0.0, 0.04, 0.01), 'opacity': 0.9, 'edge': 1.0, 'edge_color': (0.1, 0.55, 0.2), 'corners': 0.0,
        'mono': True, 'icons': False, 'bar': 'NONE', 'title_color': (0.55, 1.0, 0.6), 'text_color': (0.15, 0.65, 0.25),
        'by_unit': False, 'other': (0.3, 1.0, 0.4), 'chosen_color': (0.85, 1.0, 0.85), 'shadow': 0.0, 'graph': True},
    'Paper': {
        'back': (0.97, 0.95, 0.9), 'opacity': 0.96, 'edge': 1.0, 'edge_color': (0.7, 0.65, 0.56), 'corners': 4.0,
        'title_color': (0.1, 0.1, 0.12), 'text_color': (0.38, 0.38, 0.4), 'volts': (0.68, 0.42, 0.0),
        'amps': (0.0, 0.38, 0.65), 'watts': (0.62, 0.1, 0.42), 'heat': (0.78, 0.22, 0.05), 'store': (0.1, 0.48, 0.16),
        'fluid': (0.0, 0.36, 0.72), 'other': (0.15, 0.15, 0.18), 'chosen_color': (0.95, 0.42, 0.05), 'shadow': 0.0},
    'Glass': {
        'back': (0.75, 0.85, 1.0), 'opacity': 0.14, 'edge': 1.0, 'edge_color': (0.85, 0.92, 1.0), 'corners': 12.0,
        'padding': 9.0, 'bar': 'NONE', 'shadow': 0.9, 'text_color': (0.86, 0.9, 0.96)},
    'Dashboard': {
        'size': 13.0, 'title_size': 1.0, 'lines': 3, 'graph': True, 'back': (0.09, 0.1, 0.13), 'opacity': 0.94,
        'corners': 8.0, 'padding': 10.0, 'edge': 0.0, 'bar': 'VALUE', 'title_color': (0.62, 0.68, 0.76)},
    'High Contrast': {
        'back': (0.0, 0.0, 0.0), 'opacity': 1.0, 'edge': 2.0, 'edge_color': (1.0, 1.0, 1.0), 'corners': 0.0, 'size': 14.0,
        'text_color': (1.0, 1.0, 1.0), 'other': (1.0, 1.0, 1.0), 'volts': (1.0, 0.95, 0.0), 'amps': (0.2, 0.95, 1.0),
        'watts': (1.0, 0.7, 1.0), 'heat': (1.0, 0.65, 0.3), 'store': (0.4, 1.0, 0.4), 'fluid': (0.5, 0.85, 1.0),
        'chosen_color': (1.0, 0.95, 0.0), 'shadow': 0.0},
    'Names Only': {'lines': 0, 'corners': 9.0, 'opacity': 0.7, 'padding': 6.0, 'edge': 0.0, 'bar': 'STATE', 'gap': 10.0},
}

for _look in PRESETS.values():
    if 'back' in _look:
        _look.setdefault('back_low', _look['back'])


# ---- what a line says

# (pattern, kind, icon). The first one that fits counts.
WORDS = [(re.compile(p), kind, icon) for p, kind, icon in (
    (r" lm$", 'OTHER', 'SUN'), (r"ripple", 'VOLTS', 'RIPPLE'), (r"^\S+ \w?W lost", 'HEAT', 'HEAT'), (r"\bF$", 'HEAT', 'TEMPERATURE'),
    (r"(Fills|Gives back|flows on)", 'AMPS', 'AMPS'), (r"^from [-\d.]+ to", 'VOLTS', 'RIPPLE'),
    (r"\bk?m?u?V\b", 'VOLTS', 'VOLTS'), (r"\d k?W$|\d m?u?k?M?W\b", 'WATTS', 'WATTS'), (r"\d m?u?k?A\b", 'AMPS', 'AMPS'),
    (r"(\bm?u?k?J\b|\bk?Wh\b)", 'STORE', 'ENERGY'), (r"%? speed", 'OTHER', 'SPEED'), (r"\bpsi\b", 'FLUID', 'PRESSURE'),
    (r"\bgpm\b", 'FLUID', 'FLOW'), (r"ft/s", 'FLUID', 'SPEED'), (r"\bgal\b", 'FLUID', 'VOLUME'),
    (r"(mg|g)/L", 'STORE', 'CHEMICAL'))]
NUMBER = re.compile(r"-?[\d,]*\.?\d+ ?(?:%|[A-Za-z]+/[A-Za-z]+|[kmuM]?[A-Za-z]{1,3}\b)?")


def kind_of(line):
    """(kind of value, icon) of a line."""
    for pattern, kind, icon in WORDS:
        if pattern.search(line):
            return kind, icon
    return 'OTHER', 'STATE'


def pieces(line):
    """[(text, whether it is the value)] of a line."""
    out, last = [], 0
    for found in NUMBER.finditer(line):
        out += [(line[last:found.start()], False), (found.group(), True)]
        last = found.end()
    return [(text, value) for text, value in (*out, (line[last:], not last)) if text]


# ---- switches and knobs on the labels

# {role: ((setting, text when off, text when on), ...)}
SWITCHES = {'SWITCH': ("closed", "Open", "Closed"), 'GENERATOR': ("running", "Off", "On"), 'LOAD': ("running", "Off", "On"),
            'PUMP': ("running", "Off", "On"), 'PWM': ("running", "Off", "On"), 'MOTOR': ("running", "Off", "On")}
# {role: (setting, least, most, whether each step multiplies, what to write behind it)}
KNOBS = {'POTENTIOMETER': ("position", 0.0, 100.0, False, "%"), 'VALVE': ("opened", 0.0, 100.0, False, "%"), 'PWM': ("duty", 0.0, 100.0, False, "%"),
         'MOTOR': ("motor_load", 0.0, 200.0, False, "% load"), 'SOLAR': ("sunlight", 0.0, 100.0, False, "% sun")}
SENSES = {'TEMPERATURE': ("degrees", -40.0, 257.0, False, " F"), 'LIGHT': ("lux", 1.0, 20000.0, True, " lux"), 'DISTANCE': ("inches", 0.0, 40.0, False, " in"),
          'MOISTURE': ("moisture", 0.0, 100.0, False, "%")}
SWEEP = 240         # pixels of the way of the mouse from one end of a knob to the other


def controls(obj):
    """What a click on the label of a part can set: ('FLIP', setting, on, text) and ('TURN', setting, share of its range, text)."""
    part, out = obj.flow_part, []
    role = part.role
    if role == 'SENSOR' and part.sensor_type == 'MOTION':
        out.append(('FLIP', "motion", part.motion, "Motion" if part.motion else "No motion"))
    elif role in SWITCHES:
        key, off, on = SWITCHES[role]
        now = getattr(part, key)
        if obj.flow_bench.kind == 'BUTTON':
            off, on = "Released", "Pressed"
        out.append(('FLIP', key, now, on if now else off))
    knob = knob_of(obj)
    if knob:
        value = getattr(part, knob[0])
        out.append(('TURN', knob[0], step_of(_share(knob, value), 200), f"{value:,.4g}{knob[4]}" if abs(value) < 1000 else f"{value:,.0f}{knob[4]}"))
    return tuple(out)


def knob_of(obj):
    part = obj.flow_part
    return SENSES.get(part.sensor_type) if part.role == 'SENSOR' else KNOBS.get(part.role)


def _share(knob, value):
    _key, low, high, times, _unit = knob
    share = np.log(max(value, low) / low) / np.log(high / low) if times else (value - low) / (high - low)
    return float(min(max(share, 0.0), 1.0))


def _value(knob, share):
    _key, low, high, times, _unit = knob
    share = min(max(share, 0.0), 1.0)
    value = low * (high / low) ** share if times else low + (high - low) * share
    return float(f"{value:.3g}") if times else round(value, 1)


# ---- settings

def _redraw(_self=None, _context=None):
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in {'VIEW_3D', 'NODE_EDITOR'}:
                area.tag_redraw()


def _tone(name, key):
    return FloatVectorProperty(name=name, subtype='COLOR_GAMMA', size=3, min=0, max=1, default=DEFAULTS[key], update=_redraw)


class FlowTags(bpy.types.PropertyGroup):
    style: StringProperty(name="Style", default="Cards")
    show: EnumProperty(name="Show", update=_redraw, default='ALL', items=(
        ('ALL', "All Parts", "Every part, as far as there is room"),
        ('CHOSEN', "Selected", "Only the selected parts, and those that the circuit check found something about"),
        ('NONE', "None", "No labels")))
    lines: IntProperty(name="Values", default=4, min=0, max=10, update=_redraw,
                       description="The most values under each name. 0 shows only names")
    size: FloatProperty(name="Text Size", default=12, min=6, max=40, update=_redraw)
    title_size: FloatProperty(name="Title Size", default=1.15, min=0.6, max=2.5, update=_redraw,
                              description="Next to the size of the other text")
    bold: BoolProperty(name="Bold Title", default=True, update=_redraw)
    mono: BoolProperty(name="Typewriter Font", default=False, update=_redraw)
    capitals: BoolProperty(name="Title in Capitals", default=False, update=_redraw)
    icons: BoolProperty(name="Icons", default=True, update=_redraw, description="A small picture for each unit")
    graph: BoolProperty(name="Graph", default=False, update=_redraw,
                        description="Draw the volts or the pressure over the whole run, with a dot at the current frame")
    pointer: BoolProperty(name="Line to the Part", default=True, update=_redraw)
    gap: FloatProperty(name="Distance", default=14, min=0, max=120, update=_redraw, description="From the part, in pixels")
    padding: FloatProperty(name="Padding", default=7, min=0, max=30, update=_redraw)
    corners: FloatProperty(name="Round Corners", default=6, min=0, max=30, update=_redraw)
    edge: FloatProperty(name="Edge", default=1.2, min=0, max=6, update=_redraw, description="Width of the outline")
    bar: EnumProperty(name="Side Bar", default='STATE', update=_redraw, items=(
        ('NONE', "None", "No bar"),
        ('STATE', "Health", "Green when all is well, yellow or red when the circuit check found something"),
        ('VALUE', "Kind", "In the color of the first value")))
    shadow: FloatProperty(name="Text Shadow", default=0.5, min=0, max=1, subtype='FACTOR', update=_redraw)
    opacity: FloatProperty(name="Opacity", default=0.82, min=0, max=1, subtype='FACTOR', update=_redraw,
                           description="Of the background")
    glow: FloatProperty(name="Glow", default=0, min=0, max=1, subtype='FACTOR', update=_redraw,
                        description="A soft light around the card, in the color of its edge")
    marks: BoolProperty(name="Corner Marks", default=False, update=_redraw,
                        description="Small brackets around the corners")
    controls: BoolProperty(name="Switches and Knobs", default=True, update=_redraw,
                           description="Flip a switch or turn a knob on the label itself: click a switch, drag a knob to the side")
    by_unit: BoolProperty(name="Color by Unit", default=True, update=_redraw,
                          description="Volts, amps, watts and so on each have their own color")
    back: _tone("Background", "back")
    back_low: _tone("Background, Bottom", "back_low")
    edge_color: _tone("Edge", "edge_color")
    title_color: _tone("Title", "title_color")
    text_color: _tone("Other Words", "text_color")
    chosen_color: _tone("Selected", "chosen_color")
    volts: _tone("Volts", "volts")
    amps: _tone("Amps", "amps")
    watts: _tone("Watts", "watts")
    heat: _tone("Heat", "heat")
    store: _tone("Stored", "store")
    fluid: _tone("Fluid", "fluid")
    other: _tone("Other Values", "other")


def values(tags):
    out = {}
    for key in DEFAULTS:
        value = getattr(tags, key)
        out[key] = [round(x, 4) for x in value] if hasattr(value, '__len__') and not isinstance(value, str) else \
            round(value, 4) if isinstance(value, float) else value
    return out


def differs(tags, settings):
    for key, usual in DEFAULTS.items():
        a, b = getattr(tags, key), settings.get(key, usual)
        if isinstance(usual, tuple):
            if any(abs(x - y) > 2e-3 for x, y in zip(a, b)):
                return True
        elif a != b if isinstance(usual, (str, bool)) else abs(a - b) > 1e-3:
            return True
    return False


def _path(create=False):
    return os.path.join(os.path.dirname(styles._path('FLUID', create)), "label_styles.json")


def saved():
    try:
        with open(_path(), encoding='utf-8') as file:
            data = json.load(file)
        return {str(k): v for k, v in data.items() if isinstance(v, dict)}
    except (OSError, ValueError, AttributeError):
        return {}


def every():
    return {**PRESETS, **{k: v for k, v in saved().items() if k not in PRESETS}}


def use(tags, name):
    settings = every().get(name)
    if settings is None:
        return
    for key, usual in DEFAULTS.items():
        if key != 'show':
            try:
                setattr(tags, key, settings.get(key, usual))
            except (TypeError, ValueError):     # a file that was changed by hand
                setattr(tags, key, usual)
    tags.style = name


# ---- drawing

_places = {}        # labels by region: {region pointer: Canvas with the places to click}
_sides = {}         # {(region, part): the side of the part that its label was on}
_flash = {'name': None, 'at': 0.0}
_runs = {}


def glow(name):
    """How strongly a clicked part still glows, from 1 to 0."""
    if _flash['name'] != name:
        return 0.0
    return max(1.0 - (time.perf_counter() - _flash['at']) / FLASH, 0.0)


@timed("Labels timer")
def _fade():
    _redraw()
    return 0.03 if time.perf_counter() - _flash['at'] < FLASH + 0.05 else None


def _curve(net, obj):
    """(share of the height at some frames, share of the playhead) for the graph."""
    for field in (net.electric_field, net.fluid_field):
        if field is None or obj.name not in field.get('flow_part_names', ()):
            continue
        now = display.live.get(field.name)
        if hasattr(now, 'swing'):
            rows = now.rec['table'][:, now.names.index(obj.name), 0]
            return _curve_of(rows, now.step() / max(len(rows) - 1, 1))
        table, (start, count) = display.table_of(field)[0], display.span(field)
        if count < 2:
            return None
        role = obj.flow_part.role
        column = model.COLUMNS.index('across' if role in display.IN_LINE else 'pot')
        key = field.name, obj.name
        stamp = count, id(table)
        if _runs.get(key, (None,))[0] != stamp:
            if len(_runs) > 200:
                _runs.clear()
            k = list(field['flow_part_names']).index(obj.name)
            _runs[key] = stamp, table[:, k, column]
        at = (clock.frame(bpy.context.scene) - start) / (count - 1)
        return _curve_of(_runs[key][1], min(max(at, 0.0), 1.0))
    return None


def _curve_of(rows, at):
    rows = np.asarray(rows, float)
    pick = np.linspace(0, len(rows) - 1, min(len(rows), 60)).astype(int)
    low, high = min(float(rows.min()), 0.0), float(rows.max())
    if np.ptp(rows) < 0.01 * max(high, -low, 1e-9):      # a straight line tells nothing
        return None
    share = (rows[pick] - low) / (high - low)
    return share, at, float((rows[min(int(at * (len(rows) - 1)), len(rows) - 1)] - low) / (high - low))


_sizes = {}         # {(style, name, lines, whether it has a curve, size of the interface): what _measured gives}


def _measure(pen, tags, name, lines, curve, ui, style, tools=()):
    key = style, name, tuple(lines), curve is not None, ui, tuple(t[0::3] for t in tools)
    if key not in _sizes:
        if len(_sizes) > 3000:
            _sizes.clear()
        _sizes[key] = _measured(pen, tags, name, lines, curve, ui, tools)
    return _sizes[key]


def _measured(pen, tags, name, lines, curve, ui, tools=()):
    """(width, height, rows) of a label. A row is (text pieces, kind, icon)."""
    size, font = tags.size * ui, 1 if tags.mono else 0
    title = tags.title_size * size
    rows, wide = [], pen.wide(name, title, font, tags.bold)
    for line in lines:
        kind, icon = kind_of(line)
        parts = tuple(pieces(line))
        rows.append((parts, kind, icon))
        wide = max(wide, sum(pen.wide(t, size, font) for t, _v in parts) + (size * 1.35 if tags.icons else 0))
    for tool in tools:
        wide = max(wide, size * 3.6 + pen.wide(tool[3] if tool[0] == 'FLIP' else "0" * max(len(tool[3]), 6), size, font))
    tall = title * 1.25 + len(rows) * size * 1.38 + (size * 0.25 if rows else 0) + (size * 2.2 if curve else 0) + _room(tools, size)
    return (max(wide, size * 9) if curve else wide), tall, tuple(rows)


def _room(tools, size):
    """Height that the switches and knobs take at the foot of a label."""
    return sum(size * (2.1 if tool[0] == 'FLIP' else 2.9) for tool in tools)


def _spots(tools, x, y, size):
    """[(tool, x, middle, height)] of the switches and knobs of a label, whose content begins at x and ends at y."""
    out = []
    for tool in reversed(tools):
        high = _room((tool,), size)
        out.append((tool, x, y + high / 2 - size * 0.12, high))
        y += high
    return out


def _tools(pen, tags, tools, x, y, size, font, edge, held):
    """The switches and knobs at the foot of a label."""
    lively, quiet = (*tags.amps, 1.0), (*(a + (b - a) * 0.45 for a, b in zip(tags.back, tags.text_color)), 1.0)
    for (how, _key, now, text), left, mid, _high in _spots(tools, x, y, size):
        if how == 'FLIP':
            wide, r = size * 2.5, size * 0.66
            tone = lively if now else quiet
            pen.box(left, mid - r, left + wide, mid + r, (*tone[:3], 0.9 if now else 0.35), r, tone)
            pen.circle(left + (wide - r if now else r), mid, r * 0.68, (1, 1, 1, 1), 20)
        else:
            r = size * 1.12
            cx, tone = left + r + size * 0.1, (*tags.chosen_color, 1.0) if held else lively
            for share, shade in ((1.0, (*quiet[:3], 0.7)), (now, tone)):
                if share > 0.004:
                    steps = max(int(28 * share), 2)
                    pen.line([(cx + r * np.cos(a), mid + r * np.sin(a)) for a in np.radians(225 - 270 * share * np.arange(steps + 1) / steps)], shade)
            pen.circle(cx, mid, r * 0.74, (*tags.back_low, 1.0), 24)
            pen.circle(cx, mid, r * 0.66, (*(c + (1 - c) * 0.22 for c in tags.back), 1.0), 24)
            a = np.radians(225 - 270 * now)
            pen.line([(cx + r * 0.2 * np.cos(a), mid + r * 0.2 * np.sin(a)), (cx + r * 0.62 * np.cos(a), mid + r * 0.62 * np.sin(a))], tone)
        pen.text(left + size * 3.0, mid - size * 0.36, text, size, (*tags.title_color, 1.0), False, font)


def _paint(pen, tags, name, x, y, wide, tall, rows, curve, state, chosen, lit, ui, tools=(), held=False):
    """One label with its lower left corner at x, y."""
    size, font, pad = tags.size * ui, 1 if tags.mono else 0, tags.padding * ui
    title, colors = tags.title_size * size, {k: (*getattr(tags, k.lower()), 1.0) for k in KINDS}
    pick = (*tags.chosen_color, 1.0)
    edge = pick if chosen else (*tags.edge_color, 1.0) if tags.edge else None
    if tags.glow and not lit:
        for k in range(5, 0, -1):
            out = k * 2.2 * ui
            pen.box(x - out, y - out, x + wide + 2 * pad + out, y + tall + 2 * pad + out,
                    (*(pick if chosen else tags.edge_color)[:3], 0.07 * tags.glow), tags.corners * ui + out)
    if tags.marks:
        out, arm = 4 * ui, 9 * ui
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            cx = x - out if sx < 0 else x + wide + 2 * pad + out
            cy = y - out if sy < 0 else y + tall + 2 * pad + out
            pen.line([(cx - sx * arm, cy), (cx, cy), (cx, cy - sy * arm)], pick if chosen else (*tags.edge_color, 1))
    if lit:
        for k in (3, 2, 1):
            out = k * 3.5 * ui * (0.5 + lit / 2)
            pen.box(x - out, y - out, x + wide + 2 * pad + out, y + tall + 2 * pad + out, (*pick[:3], 0.16 * lit),
                    tags.corners * ui + out)
    back, low = ([b + (p - b) * 0.3 * lit for b, p in zip(tone, pick)] for tone in (tags.back, tags.back_low))
    pen.box(x, y, x + wide + 2 * pad, y + tall + 2 * pad, (*back, tags.opacity), tags.corners * ui, edge,
            (*low, tags.opacity))
    if tags.bar != 'NONE':
        tone = {0: (0.3, 0.85, 0.4, 1), 1: (1.0, 0.8, 0.15, 1), 2: (1.0, 0.2, 0.15, 1)}[state] if tags.bar == 'STATE' \
            else colors[rows[0][1]] if rows else colors['OTHER']
        inset = min(tags.corners * ui * 0.6, tall / 3)
        pen.box(x + 1.5 * ui, y + inset + 1.5 * ui, x + 4.5 * ui, y + tall + 2 * pad - inset - 1.5 * ui, tone, 1.5 * ui)
    left, at = x + pad + (2.5 * ui if tags.bar != 'NONE' else 0), y + pad + tall - title * 0.95
    pen.text(left, at, name, title, (*(pick[:3] if chosen and tags.edge == 0 else tags.title_color), 1), tags.bold, font)
    at -= size * 0.25
    for parts, kind, icon in rows:
        at -= size * 1.38
        tone, along = colors[kind] if tags.by_unit else colors['OTHER'], left
        if tags.icons:
            pen.icon(icon, along, at - size * 0.08, size * 0.92, tone)
            along += size * 1.35
        for text, value in parts:
            along = pen.text(along, at, text, size, tone if value else (*tags.text_color, 1), False, font)
    if curve:
        share, now, height = curve
        tone, low = colors[rows[0][1]] if rows and tags.by_unit else colors['OTHER'], y + pad + _room(tools, size)
        high, right = low + size * 1.7, x + pad + wide
        spots = [(left + (right - left) * k / (len(share) - 1), low + (high - low) * s) for k, s in enumerate(share)]
        for (a, b), (c, d) in zip(spots, spots[1:]):
            pen.tris += [(a, low), (c, low), (c, d), (a, low), (c, d), (a, b)]
            pen.tones += [(*tone[:3], 0.18)] * 6
        pen.line(spots, tone)
        pen.circle(left + (right - left) * now, low + (high - low) * height, 3 * ui, tone)
    _tools(pen, tags, tools, left, y + pad, size, font, edge, held)


BAR = 24            # room for the charge bar next to a label


def _charge(net, obj):
    if not net.charge_bar or obj.flow_part.role not in look.CHARGED or not net.electric_field:
        return None
    return display.charge_of(net.electric_field, obj.name, clock.frame(net.id_data))


def _battery(pen, x, y, tall, charge, tell, ui):
    """A bar that shows a charge, with an arrow while it changes."""
    fill, way = charge
    red, yellow, green = (1.0, 0.2, 0.15), (1.0, 0.78, 0.15), (0.3, 0.9, 0.4)
    low, high, share = (red, yellow, 2 * fill) if fill < 0.5 else (yellow, green, 2 * fill - 1)
    tone = (*(a + (b - a) * share for a, b in zip(low, high)), 1.0)
    x0, x1, top = x + 3 * ui, x + 17 * ui, y + tall - 3 * ui
    pen.box(x0 + 4 * ui, top - ui, x1 - 4 * ui, top + 3 * ui, (0.85, 0.9, 0.95, 0.95), ui)
    pen.box(x0, y, x1, top, (0.04, 0.05, 0.07, 0.9), 3 * ui, (0.85, 0.9, 0.95, 0.95))
    room = top - y - 5 * ui
    if fill > 0.003:
        pen.box(x0 + 2.5 * ui, y + 2.5 * ui, x1 - 2.5 * ui, y + 2.5 * ui + max(room * fill, 1.5 * ui), tone, 1.5 * ui,
                low=tuple(c * 0.75 for c in tone[:3]) + (1.0,))
    if way:
        middle, mid = (x0 + x1) / 2, (y + top) / 2
        size = 4.5 * ui
        spots = [(middle - size, mid - way * size * 0.6), (middle + size, mid - way * size * 0.6), (middle, mid + way * size)]
        pen.fan([(a, b - way * ui) for a, b in spots], (0, 0, 0, 0.6))
        pen.fan(spots, (1, 1, 1, 1))
    if tell:
        text = f"{fill * 100:.0f}%"
        pen.text((x0 + x1) / 2 - pen.wide(text, 11 * ui) / 2, top + 6 * ui, text, 11 * ui, (1, 1, 1, 1))


SPOTS = ((1, 1), (-1, 1), (1, -1), (-1, -1), (1, 2.2), (-1, 2.2), (0, 3.2))     # where a label may go, the best one first


def _arranged(labels, sizes, room, gap):
    """Places for the labels one after the other, so that none covers another: [(try and side that fit, or -1, x, y)].

    labels: (x, y, side where it was, or -1, or -2 for a fixed place, number of tries). sizes: (width, height, number of sides) of every try.
    """
    found = core.arrange(labels, sizes, room, gap) if labels else []
    if found is not None:
        return found
    out, taken, first = [], [], 0
    for px, py, last, tries in labels:
        out.append(_free(px, py, last, sizes[first:first + tries], room, gap, taken))
        first += tries
    return out


def _free(px, py, last, sizes, room, gap, taken):
    for t, (w, h, count) in enumerate(sizes):
        if last == -2:
            taken.append((px, py, w, h))
            return 0, 0, px, py
        for k in (last, *range(count)) if 0 <= last < count else range(count):
            sx, sy = SPOTS[k]
            x = px + (gap * sx if sx > 0 else -w - gap if sx < 0 else -w / 2)
            y = py + (gap * min(sy, 1) + (sy - 1) * h * 0.6 if sy > 0 else -h - gap * 2)
            if room[0] < px < room[2] and room[1] < py < room[3]:      # keep it readable at the borders
                x = min(max(x, room[0] + 4), max(room[2] - w - 4, room[0] + 4))
                y = max(min(y, room[3] - h - 4), room[1] + 4)
            if not any(x < a + c + 3 and a < x + w + 3 and y < b + d + 3 and b < y + h + 3 for a, b, c, d in taken):
                taken.append((x, y, w, h))
                return t, k, x, y
    return -1, 0, 0.0, 0.0


_said = {}          # {part: (when, what its label says)}


def _moment(scene):
    """What the values in all labels hang on: the same again means the same values, as far as Blender tells."""
    net, out = scene.flow_net, [clock.frame(scene)]
    for field in (net.electric_field, net.fluid_field):
        now = field and display.live.get(field.name)
        out.append((getattr(now, 'version', None), getattr(now, 'turned', None), id(getattr(now, 'sim', None))) if now
                   else field and (field.name, field.get('flow_stamp', 0), field.get('flow_frames', 0)))
    return out


def _lines(readout, context, obj, calm, moment=None, many=False):
    """The values of a part. While a knob is turned or the view moves, they are read a few times a second. Where there are many labels,
    those of a running simulation are too, each at a moment of its own."""
    now = time.perf_counter()
    held = _said.get(obj.name)
    if held and (calm and now - held[0] < 0.1 or moment and now - held[0] < (0.4 if held[2] == moment else 0.1 if many else 0)):
        return held[1]
    if len(_said) > 2000:
        _said.clear()
    late = (zlib.crc32(obj.name.encode()) % 100) * 0.001 if held is None else 0.0
    _said[obj.name] = now - late, readout(context, obj), moment
    return _said[obj.name][1]


def draw(readout, gauge):
    """Draw the labels of all parts over a 3D view."""
    import gpu
    from bpy_extras.view3d_utils import location_3d_to_region_2d
    context = bpy.context
    net, tags, region = context.scene.flow_net, context.scene.flow_net.tags, context.region
    ui, now = context.preferences.system.ui_scale, live.slow_now() if net.slow else None
    now = now if now and now.ready else None
    pen, rows, room = Canvas(ui), check.rows(net), margins(context)
    if len(_sides) > 2000:
        _sides.clear()
    found, marks, hands = [], [], []
    for obj in model.parts_in(context.scene):
        if not obj.visible_get():
            continue
        corners = [obj.matrix_world @ Vector(v) for v in obj.bound_box]
        middle = sum(corners, Vector()) / 8
        middle.z = max(c.z for c in corners)
        spot = location_3d_to_region_2d(region, context.region_data, middle)
        if spot is None:
            continue
        state, chosen = check.level(rows, obj.name), obj.select_get()
        if state:
            marks.append((state, spot))
        bare = tags.show == 'NONE' or not net.show_labels or tags.show == 'CHOSEN' and not (chosen or state)
        if obj.flow_bench.kind == 'WIRE' and not (chosen or state or glow(obj.name)):
            continue        # there are many of them, and what they join says the same
        charge = _charge(net, obj)
        if bare and not charge:
            continue
        depth = (context.region_data.view_matrix @ middle).z
        found.append((not (now and now.swing(obj.name) or chosen or glow(obj.name)), not (tags.controls and (knob_of(obj) or obj.flow_part.role in SWITCHES)), -state,
                      obj.flow_part.role in model.TUBES, -depth, obj.name, obj, spot, state, chosen, bare, charge))
    pad, style, busy, where = tags.padding * ui, live._group(tags), live.turning() or live.shaping(), region.as_pointer()
    moment, playing, bar = None if now else _moment(context.scene), live._playing(), 2.5 * ui if tags.bar != 'NONE' else 0
    labels, sizes, drawn = [], [], []
    for *_order, name, obj, spot, state, chosen, bare, charge in sorted(found, key=lambda f: f[:6]):
        if bare:
            labels.append((spot.x + 12 * ui, spot.y, -2, 1))
            sizes.append((BAR * ui, 62 * ui, 1))
            drawn.append((name, obj, spot, state, chosen, charge, 0, ()))
            continue
        lines, side = _lines(readout, context, obj, busy and not chosen and name != _grip['name'],
                             None if name == _grip['name'] else moment, len(found) > 20 and not chosen and playing), 0
        tools = controls(obj) if tags.controls else ()
        if obj.flow_part.role in look.CHARGED:
            lines = display.charge_first(lines, net.charge_text)
        if charge and not (now and now.swing(name)):
            side = BAR * ui
        curve = _curve(net, obj) if tags.graph and lines else None
        head = name.upper() if tags.capitals else name
        most = max(tags.lines, 3 if now and now.swing(name) else 0)
        tries = [(lines[:most], curve, tools)]
        if lines[:most]:
            tries += [(lines[:min(1, most)], None, tools), ([], None, tools)]
        if tools:
            tries.append(([], None, ()))
        shapes = [_measure(pen, tags, head, some, graph, ui, style, tools) for some, graph, tools in tries]
        sizes += [(shape[0] + bar + 2 * pad + side, shape[1] + 2 * pad, len(SPOTS) if chosen or some == tries[0][0] else 2)
                  for shape, (some, *_rest) in zip(shapes, tries)]
        labels.append((spot.x, spot.y, _sides.get((where, name), -1), len(tries)))      # where it was comes first, so that it doesn't jump away from the mouse
        drawn.append((name, obj, spot, state, chosen, charge, side, [(head, *more, *shape) for more, shape in zip(tries, shapes)]))
    first = 0
    for (*_spot, tried), (which, k, x, y), (name, obj, spot, state, chosen, charge, side, tries) in zip(labels, _arranged(labels, sizes, room, tags.gap * ui), drawn):
        at, first = first + int(which), first + tried
        if not tries:
            _battery(pen, x, y, 46 * ui, charge, True, ui)
            continue
        if which < 0:
            continue
        _sides[where, name] = int(k)
        w, h, _count = sizes[at]
        head, some, graph, tools, wide, tall, shown = tries[int(which)]
        if tags.pointer and tags.gap > 3:
            end = min(max(spot.x, x + side), x + w), min(max(spot.y, y), y + h)
            tone = tags.chosen_color if chosen else tags.edge_color
            pen.line([tuple(spot), end], (*tone, 0.9))
            pen.circle(*spot, 2.2 * ui, (*tone, 1))
        if side:
            _battery(pen, x, y, h, charge, not net.charge_text or not some, ui)
        x, w = x + side, w - side
        look_ = head, wide, tall, shown, state, chosen, step_of(glow(name))
        held = _grip['name'] == name
        stencil((pen,), None if graph else ('LABEL', style, *look_, tools, held), x, y,
                lambda pen, x, y: _paint(pen, tags, head, x, y, *look_[1:4], graph, *look_[4:], ui, tools, held))
        pen.spot(x, y, x + w, y + h, 'SELECT', name)
        for tool, left, mid, high in _spots(tools, x + pad + bar, y + pad, tags.size * ui):
            pen.spot(left - pad / 2, mid - high / 2, x + w, mid + high / 2, tool[0], (name, tool[1]))
        if now and now.swing(name) and obj.flow_part.role == 'CAPACITOR':
            hands.append((x - 16 * ui, y, max(h, 60 * ui), now.swing(name)))
    pen.draw(max(tags.edge, 1.0), tags.shadow)
    _places[region.as_pointer()] = pen
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    gpu.state.blend_set('ALPHA')
    for x, y, tall, swing in hands:
        gauge(shader, x, y, tall, swing, ui)
    gpu.state.blend_set('NONE')
    return marks


# ---- clicks

_grip = {'name': None}      # the part whose knob is in the hand

def flash(name):
    _flash.update(name=name, at=time.perf_counter())
    if not bpy.app.background and not bpy.app.timers.is_registered(_fade):
        bpy.app.timers.register(_fade)


def bring(context, name):
    """Scroll the open node editors so that the node of a part is in view."""
    tree = context.scene.flow_net.tree
    node = tree and nodes.part_nodes(tree).get(bpy.data.objects.get(name))
    if not node:
        return
    for other in tree.nodes:
        other.select = other == node
    tree.nodes.active = node
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type != 'NODE_EDITOR' or area.spaces.active.tree_type != nodes.TREE:
                continue
            region = next(r for r in area.regions if r.type == 'WINDOW')
            left, right, low, high = nodes._rect(node, context.preferences.system.ui_scale)
            x0, y0 = region.view2d.view_to_region(left, low, clip=False)
            x1, y1 = region.view2d.view_to_region(right, high, clip=False)
            side = sum(r.width for r in area.regions if r.type == 'UI' and r.width > 1)
            if x0 < 0 or y0 < 0 or x1 > region.width - side or y1 > region.height:
                with context.temp_override(window=window, area=area, region=region):
                    bpy.ops.node.view_selected()


def canvas_of(region):
    """The labels in a 3D view, with the places to click."""
    return _places.get(region.as_pointer())


def choose(context, obj, extend=False):
    """Select a part, show its node and let its label glow for a moment."""
    if obj is None:
        return
    if not (extend and obj.select_get()):
        for other in () if extend else context.selected_objects:
            other.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
    else:
        obj.select_set(False)
    bring(context, obj.name)
    flash(obj.name)


class FLOW_OT_tag_click(bpy.types.Operator):
    bl_idname = "flow_sim.tag_click"
    bl_label = "Use Label"
    bl_description = "Select the part of the label under the mouse, here and in the nodes, flip its switch or turn its knob"
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and context.region and context.region.type == 'WINDOW' \
            and context.region.as_pointer() in _places and context.space_data.overlay.show_overlays

    def invoke(self, context, event):
        found = _places[context.region.as_pointer()].hit(event.mouse_region_x, event.mouse_region_y)
        what = found and found[4]
        obj = found and context.view_layer.objects.get(found[5] if what == 'SELECT' else found[5][0])
        if obj is None:
            return {'PASS_THROUGH'}
        if what == 'SELECT':
            choose(context, obj, event.shift)
            return {'FINISHED'}
        if what == 'FLIP':
            live.press(context, obj, found[5][1])
            flash(obj.name)
            return {'FINISHED'}
        self.part, self.knob, self.first = obj.name, knob_of(obj), True
        self.was = getattr(obj.flow_part, self.knob[0])
        self.share, self.x, self.y = _share(self.knob, self.was), event.mouse_x, event.mouse_y
        _grip['name'] = obj.name
        live.hold()
        context.window.cursor_modal_set('SCROLL_X')
        context.window_manager.modal_handler_add(self)
        context.region.tag_redraw()
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        obj = context.view_layer.objects.get(self.part)
        if obj is None or event.type in {'ESC', 'RIGHTMOUSE'}:
            if obj and not self.first:
                live.turn(context, obj, self.knob[0], self.was)
            return self._let_go(context, {'CANCELLED'})
        live.hold()
        if event.type == 'MOUSEMOVE':
            way = event.mouse_x - self.x + event.mouse_y - self.y
            self.x, self.y = event.mouse_x, event.mouse_y
            if way:
                self.share = min(max(self.share + way / SWEEP / context.preferences.system.ui_scale * (0.1 if event.shift else 1.0), 0.0), 1.0)
                value = _value(self.knob, self.share)
                if value != getattr(obj.flow_part, self.knob[0]):
                    live.turn(context, obj, self.knob[0], value, self.first)
                    self.first = False
                    _redraw()
        elif event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            if self.first:          # only a click
                choose(context, obj)
            return self._let_go(context, {'FINISHED'})
        return {'RUNNING_MODAL'}

    def _let_go(self, context, how):
        _grip['name'] = None
        context.window.cursor_modal_restore()
        _redraw()
        return how


# ---- styles

class FLOW_OT_tag_style(bpy.types.Operator):
    bl_idname = "flow_sim.tag_style"
    bl_label = "Label Style"
    bl_description = "Give the labels in the 3D view this look"
    bl_options = {'REGISTER', 'UNDO'}
    name: StringProperty(options={'SKIP_SAVE'})
    step: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        tags, names = context.scene.flow_net.tags, list(every())
        name = self.name
        if self.step:
            at = names.index(tags.style) if tags.style in names else 0
            name = names[(at + self.step) % len(names)]
        use(tags, name or tags.style)
        return {'FINISHED'}


class FLOW_OT_tag_save(bpy.types.Operator):
    bl_idname = "flow_sim.tag_save"
    bl_label = "Save Label Style"
    bl_description = "Keep these settings under a name, for all your files"
    name: StringProperty(name="Name", default="My Labels")

    def invoke(self, context, _event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        name = self.name.strip()
        if not name or name in PRESETS:
            self.report({'ERROR'}, "Give it a name of its own")
            return {'CANCELLED'}
        with open(_path(True), 'w', encoding='utf-8') as file:
            json.dump({**saved(), name: values(context.scene.flow_net.tags)}, file, indent=2)
        context.scene.flow_net.tags.style = name
        return {'FINISHED'}


class FLOW_OT_tag_remove(bpy.types.Operator):
    bl_idname = "flow_sim.tag_remove"
    bl_label = "Delete Label Style"
    bl_description = "Forget this saved style"

    def execute(self, context):
        tags, data = context.scene.flow_net.tags, saved()
        if data.pop(tags.style, None) is None:
            return {'CANCELLED'}
        with open(_path(True), 'w', encoding='utf-8') as file:
            json.dump(data, file, indent=2)
        use(tags, "Cards")
        return {'FINISHED'}


CLASSES = (FlowTags, FLOW_OT_tag_click, FLOW_OT_tag_style, FLOW_OT_tag_save, FLOW_OT_tag_remove)
_keys = []


def start():
    keys = bpy.context.window_manager.keyconfigs.addon
    if keys:
        table = keys.keymaps.new(name="3D View", space_type='VIEW_3D')
        for shift in (False, True):
            _keys.append((table, table.keymap_items.new(FLOW_OT_tag_click.bl_idname, 'LEFTMOUSE', 'PRESS', shift=shift,
                                                        head=True)))


def stop():
    for table, item in _keys:
        table.keymap_items.remove(item)
    _keys.clear()
    _places.clear()
    _sides.clear()
    if bpy.app.timers.is_registered(_fade):
        bpy.app.timers.unregister(_fade)
