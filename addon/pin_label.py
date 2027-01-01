# SPDX-License-Identifier: GPL-3.0-or-later
"""The label beside the mouse over a pin, a lead or a hole of the breadboard, and the settings for what it shows."""
import math

import bpy
from bpy.props import EnumProperty

from . import bench, bench_make, boards, brain, clock, display

# key, name, text, icon of the menu, icon of the label, color
FIELDS = (
    ('VOLTS', "Voltage", "Voltage to ground, the reference point of the circuit", 'VOLTS', (0.80, 0.45, 0.0)),
    ('AMPS', "Current", "Current through this pin or lead, or through the whole strip at a hole. Pulses also show their peak", 'AMPS', (0.0, 0.50, 0.78)),
    ('WATTS', "Power", "Voltage x current: the power that passes this point", 'WATTS', (0.82, 0.22, 0.48)),
    ('SOURCE', "Source Resistance", "How much the voltage here drops under load (Thevenin resistance). A low value is a strong source, "
                                    "a high value suits only signals", 'STATE', (0.44, 0.34, 0.86)),
    ('SIGNAL', "Signal", "Duty cycle and frequency of a PWM signal, or the frequency of AC", 'RIPPLE', (0.06, 0.55, 0.45)),
    ('LIMIT', "Load", "Current as a share of the limit of the pin, the wire or the strip", 'SPEED', (0.35, 0.50, 0.12)),
    ('MODE', "Function", "What a pin of a board does now, and what it supports", 'TUNE', (0.30, 0.38, 0.50)),
    ('LINKS', "Connected Parts", "What else is on the same strip", 'LINKS', (0.30, 0.38, 0.50)),
)
PRESETS = (
    ('SIMPLE', "Simple", "Voltage, function and connected parts", {'VOLTS', 'MODE', 'LINKS'}),
    ('STANDARD', "Standard", "Voltage, current, power, signal, function and connected parts",
     {'VOLTS', 'AMPS', 'WATTS', 'SIGNAL', 'MODE', 'LINKS'}),
    ('MEASURE', "Measurements", "Everything that is measured, without the rest", {'VOLTS', 'AMPS', 'WATTS', 'SOURCE', 'SIGNAL', 'LIMIT'}),
    ('ALL', "Everything", "All details", {row[0] for row in FIELDS}),
)
LEADS = {'LED': ("anode (+)", "cathode (-)"), 'DIODE': ("anode", "cathode"), 'NPN': ("collector", "base", "emitter"),
         'MOSFET': ("gate", "drain", "source"), 'RELAY': ("coil", "coil", "common (COM)", "normally open (NO)"),
         'POT': ("end, supply side", "wiper", "end, ground side"), 'BUTTON': ("contact 1", "contact 1", "contact 2", "contact 2"),
         'TERMINAL': ("screw terminal",)}
LIMIT = 2.0         # amps that a strip of a breadboard carries


def rail_name(name):
    """The print of a rail in words."""
    return {'+ rail': "Positive rail (+)", '- rail': "Ground rail (-)"}.get(name, name)


def items():
    return [(key, name, text, 'NONE', 1 << k) for k, (key, name, text, _icon, _tone) in enumerate(FIELDS)]


def lead_name(obj, k):
    """What the lead of a part is called."""
    b = obj.flow_bench
    if b.kind == 'CONTROLLER':
        return f"pin {boards.BOARDS[b.board].pins[k].label.partition('.')[0]}"
    if b.kind in LEADS:
        return LEADS[b.kind][k]
    label = bench.legs(obj)[k][3]
    if bench.KINDS[b.kind].role == 'SENSOR':
        return {'+': "supply (VCC)", 'Out': "output", '-': "ground (GND)"}.get(label, label)
    return {'+': "positive (+)", '-': "negative (-)", 'Leg': f"lead {k + 1}", 'Start': "end 1", 'End': "end 2"}.get(label, label)


def _amps(x):
    return display._scaled(x, "A")


def _signal(nets, net):
    """What the pins of boards put out as pulses on a strip, also through jumper wires."""
    from .bench_view import doing
    ends = {}
    for at, rows in nets.items():
        for obj, *_rest in rows:
            if obj.flow_bench.kind == 'WIRE':
                ends.setdefault(obj.name, []).append(at)
    todo = [net]
    for at in todo:
        todo += [far for obj, *_rest in nets.get(at, ()) for far in ends.get(obj.name, ()) if far not in todo]
    for obj, k, *_rest in (row for at in todo for row in nets.get(at, ())):
        b = obj.flow_bench
        if b.kind == 'CONTROLLER':
            board = boards.BOARDS[b.board]
            does = doing(obj).get(board.pins[k].label, "")
            rule = None if not brain.by_rules(obj) else bench_make.rule(obj, board.pins[k].label)
            if does.startswith("PWM"):
                return f"PWM, {does[4:]} duty cycle at {board.pwm:g} Hz"
            if rule and rule.mode in {'FADE', 'FOLLOW'}:
                return f"PWM, varying duty cycle at {board.pwm:g} Hz"
            if rule and rule.mode == 'BLINK':
                return f"Square wave, {1 / max(rule.seconds, 1e-6):.3g} Hz"
    return ""


def function(obj, k):
    """(what a pin of a board does, what it supports, a caution)."""
    from .bench_view import CAPS, doing, rule_text
    board = boards.BOARDS[obj.flow_bench.board]
    pin, rule = board.pins[k], bench_make.rule(obj, board.pins[k].label)
    if pin.rail:
        return {'V5': "5 V supply output", 'V3': "3.3 V supply output", 'GND': "Ground, the return path",
                'VIN': "Supply input for a battery or adapter"}[pin.rail], "", ""
    if pin.gpio is None:
        return ("Wired to the flash memory, leave it unconnected" if 'F' in pin.caps else "Not used by the simulation"), "", ""
    if brain.maker_of(obj):
        does = f"Program: {doing(obj).get(pin.label, 'input')}"
    else:
        does = f"Rule: {rule_text(rule, board)}" if rule and rule.mode != 'INPUT' else "Input"
    caps = "Input only" + (", analog input" if 'A' in pin.caps else "") if 'I' in pin.caps else \
        "Supports " + ", ".join(text for key, text in CAPS if key in pin.caps)
    return does, caps, "Strapping pin, read while the board boots" if 'S' in pin.caps else ""


def describe(scene, found, layout, spot, obj=None, k=None):
    """(title, line below it, [(key, name, value, share of a limit or None)]) of a place. obj, k: the lead that is meant."""
    prefs = _prefs()
    show, digits = (prefs.pin_shows, prefs.pin_digits) if prefs else (PRESETS[1][3], 3)
    net, field, now = layout.net(*spot), scene.flow_net.electric_field, clock.frame(scene)
    nets = bench.nets(found)
    here, name = nets.get(net, []), rail_name(layout.name(*spot))
    pins = display.pins_of(field, now) if field else {}
    ohms = display.pins_of(field, now, True) if field and 'SOURCE' in show else {}
    keys = [(o.name, leg) for o, leg, *_rest in here]
    board = boards.BOARDS[obj.flow_bench.board] if obj and obj.flow_bench.kind == 'CONTROLLER' else None
    pin = board.pins[k] if board else None
    if obj:
        title = f"{obj.name}, {lead_name(obj, k)}"
    else:
        title = f"Hole {name}" if name and name[0].isdigit() else name or "Hole"
    where = f"Hole {name}" if obj and name and name[0].isdigit() else name if obj else ""
    rows = []

    def put(key, value, share=None):
        if key in show and value:
            label = "Strip Current" if key == 'AMPS' and not obj else next(r[1] for r in FIELDS if r[0] == key)
            rows.append((key, label, value, share))
    known = next((pins[key] for key in ([(obj.name, k)] if obj else []) + keys if key in pins), None)
    if known is None:
        rows.append(('VOLTS', "Voltage", "Not connected" if not [o for o, *_rest in here if o != obj] or pins else "Turn on Live to measure", None))
    else:
        volts, amps, most = known
        put('VOLTS', f"{volts:.{digits}g} V" if abs(volts) >= 0.1 else display._scaled(volts, "V") if abs(volts) >= 5e-5 else "0 V")
        limit = None
        if obj:
            size = 0.0 if abs(amps) < 1e-6 else abs(amps)
            way = "" if not size or obj.flow_bench.kind in {'WIRE', 'RESISTOR'} else " out" if amps < 0 else " in"
            text = _amps(size) + way + (f", peak {_amps(most)}" if most > 1.02 * size and most > 1e-6 else "")
            most = max(most, size)
        else:
            size = sum(max(pins[key][1], 0.0) for key in keys if key in pins)
            text, most, limit = _amps(size), size, LIMIT
        put('AMPS', text if obj or len(keys) > 1 else "")
        put('WATTS', display._scaled(abs(volts * size), "W") if obj or len(keys) > 1 else "")
        worth = next((ohms[key] for key in keys if key in ohms), None)
        if worth is not None and not math.isnan(worth):
            put('SOURCE', "Open, no path to a supply" if math.isinf(worth) else f"{_ohms(worth)}, {_sag(worth)}")
        put('SIGNAL', _signal(nets, net))
        if pin:
            limit = board.usual if pin.gpio is not None else board.regulator3 if pin.rail == 'V3' else \
                board.usb_amps if pin.rail == 'V5' and obj.flow_bench.usb else None
        elif obj and obj.flow_bench.kind in {'WIRE', 'TERMINAL'}:
            limit = LIMIT
        if limit and (obj or len(keys) > 1):
            put('LIMIT', f"{100 * most / limit:.0f}% of {_amps(limit)}", most / limit)
    if pin and 'MODE' in show:
        does, caps, care = function(obj, k)
        rows.append(('MODE', "Function", does, None))
        rows += [('', "", text, None) for text in (caps, care) if text]
    others = sorted({o.name for o, *_rest in here if o != obj})
    put('LINKS', ", ".join(others) if others else "" if obj else "Nothing")
    return title, where, rows


def _ohms(x):
    return "Below 0.01 ohm" if x < 0.01 else f"{x:.3g} ohm" if x < 1000 else f"{x / 1000:.3g}k ohm" if x < 1e6 else f"{x / 1e6:.3g}M ohm"


def _sag(ohms):
    """The same in words: how far a small load pulls the voltage down."""
    amps = next((a for a in (0.1, 0.01, 0.001, 1e-4, 1e-5) if ohms * a <= 1.0), 1e-6)
    drop = ohms * amps
    return f"drops {display._scaled(drop, 'V')} at {_amps(amps)}" if drop >= 1e-3 else "a stiff source"


def draw(pen, x, y, told, room, ui, hint=""):
    """The card beside the mouse. It gets smaller where the editor is too low for it."""
    from .bench_view import CYAN, ICE, INK, SOFT, WHITE
    title, where, rows = told
    prefs = _prefs()
    s, lines = ui * (prefs.pin_size if prefs else 1.0), sum(1.4 if row[3] is not None else 1 for row in rows)
    s = min(s, max((room[3] - room[1] - 16 * ui) / (68 + 19 * lines + (17 if where else 0)), 0.55 * ui))
    big, size, pad, line = 13 * s, 11.5 * s, 14 * s, 19 * s
    names = max((pen.wide(row[1], size) for row in rows), default=0)
    start = pad + 20 * s + names + 14 * s
    most = max(min(room[2] - room[0] - 24 * ui, 460 * s) - start - pad, 60 * s)
    rows = [(key, label, pen.fit(value, size, most, 0, bool(label)), share) for key, label, value, share in rows]
    wide = max([pen.wide(title, big, 0, True) + 2 * pad, pen.wide(where, size) + 2 * pad, pen.wide(hint, 10.5 * s) + 2 * pad]
               + [start + pen.wide(value, size, 0, bool(label)) + pad for _key, label, value, _share in rows])
    bars = sum(share is not None for *_row, share in rows)
    tall = 14 * s + 20 * s + (17 * s if where else 0) + 6 * s + len(rows) * line + bars * 7 * s + (22 * s if hint else 4 * s) + 6 * s
    x, y = min(x + 18 * ui, room[2] - wide - 8 * ui), min(max(y + 14 * ui, room[1] + 8 * ui), room[3] - tall - 8 * ui)
    x = max(x, room[0] + 8 * ui)
    pen.box(x + 2 * ui, y - 2 * ui, x + wide + 2 * ui, y + tall - 2 * ui, (*INK, 0.12), 8 * s)
    pen.box(x, y, x + wide, y + tall, (*WHITE, 0.98), 8 * s, (*CYAN, 0.9), (*ICE, 0.98))
    pen.box(x, y + 8 * s, x + 3 * s, y + tall - 8 * s, (*CYAN, 1))
    at = y + tall - 14 * s - 11 * s
    pen.text(x + pad, at, title, big, (*INK, 1), True)
    if where:
        at -= 17 * s
        pen.text(x + pad, at, where, size, (*SOFT, 1))
    at -= 6 * s
    marks = {row[0]: row[3:] for row in FIELDS}
    for key, label, value, share in rows:
        at -= line
        if key:
            icon, tone = marks[key]
            pen.icon(icon, x + pad, at - 1.5 * s, 11 * s, (*tone, 1))
            pen.text(x + pad + 20 * s, at, label, size, (*SOFT, 1))
            pen.text(x + start, at, value, size, (*((0.85, 0.12, 0.1) if share is not None and share > 1.05 else tone), 1), True)
        else:
            pen.text(x + start, at, value, size, (*SOFT, 1))
        if share is not None:
            at -= 7 * s
            tone = (0.85, 0.12, 0.1) if share > 1.05 else (0.95, 0.62, 0.05) if share > 0.8 else (0.2, 0.7, 0.45)
            pen.box(x + start, at, x + wide - pad, at + 3.5 * s, (*SOFT, 0.18), 1.7 * s)
            pen.box(x + start, at, x + start + max((wide - pad - start) * min(share, 1), 3.5 * s), at + 3.5 * s, (*tone, 1), 1.7 * s)
    if hint:
        pen.text(x + pad, y + 10 * s, hint, 10.5 * s, (*SOFT, 0.9))


def _prefs():
    from .bench_view import _prefs as prefs
    return prefs()


class FLOW_OT_pin_label(bpy.types.Operator):
    bl_idname = "flow_sim.pin_label"
    bl_label = "Pin Label Preset"
    bl_description = "Choose what the label of a pin shows"
    bl_options = {'INTERNAL'}
    preset: EnumProperty(items=[row[:3] for row in PRESETS])

    @classmethod
    def description(cls, _context, props):
        return next(row[2] for row in PRESETS if row[0] == props.preset)

    def execute(self, _context):
        prefs = _prefs()
        if prefs is None:
            return {'CANCELLED'}
        prefs.pin_shows = next(row[3] for row in PRESETS if row[0] == self.preset)
        return {'FINISHED'}


class FLOW_PT_pin_label(bpy.types.Panel):
    bl_label = "Pin Label"
    bl_description = "Choose what the label shows when you point at a pin, a lead or a hole"
    bl_space_type = 'NODE_EDITOR'
    bl_region_type = 'HEADER'
    bl_ui_units_x = 12

    def draw(self, _context):
        draw_settings(self.layout)


def draw_settings(layout):
    prefs = _prefs()
    if prefs is None:
        return
    layout.label(text="Pin Label")
    grid = layout.grid_flow(columns=2, align=True)
    for key, name, _text, shows in PRESETS:
        grid.operator("flow_sim.pin_label", text=name, depress=prefs.pin_shows == shows).preset = key
    col = layout.column(align=True)
    for key, *_row in FIELDS:
        col.prop_enum(prefs, "pin_shows", key)
    col = layout.column(align=True)
    col.prop(prefs, "pin_size", slider=True)
    col.prop(prefs, "pin_digits")


CLASSES = (FLOW_OT_pin_label, FLOW_PT_pin_label)
