# SPDX-License-Identifier: GPL-3.0-or-later
"""Makes the parts on the breadboard: their settings, and the models in 3D that follow from the flat view."""
import math
from types import SimpleNamespace

import bpy
import numpy as np
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from mathutils import Matrix

from . import bench, boards, brain, build, guide, leads, models

TOP = 3.4                   # height of the breadboard in steps
WIRES = {'RED': ("Red", 'Wire Red', (0.86, 0.13, 0.13)), 'BLACK': ("Black", 'Wire Black', (0.16, 0.18, 0.22)),
         'BLUE': ("Blue", 'Wire Blue', (0.13, 0.42, 0.9)), 'GREEN': ("Green", 'Wire Green', (0.1, 0.62, 0.32)),
         'YELLOW': ("Yellow", 'Wire Yellow', (0.95, 0.7, 0.08)), 'ORANGE': ("Orange", 'Wire Orange', (0.95, 0.45, 0.1)),
         'WHITE': ("White", 'Wire White', (0.86, 0.88, 0.9)), 'PURPLE': ("Purple", 'Wire Purple', (0.55, 0.3, 0.85))}
models.MATERIALS.update({row[1]: (tuple(c ** 2.2 for c in row[2]), 0.4, 0.0, 0.0, False) for row in WIRES.values()})
models.MATERIALS.update({
    'Board White': ((0.82, 0.84, 0.86), 0.5, 0.0, 0.0, True), 'Board Hole': ((0.05, 0.06, 0.08), 0.8, 0.0, 0.0, True),
    'Board Blue': ((0.0, 0.16, 0.27), 0.45, 0.0, 0.0, True), 'Board Black': ((0.02, 0.022, 0.028), 0.45, 0.0, 0.0, True),
    'Gold': ((0.85, 0.6, 0.2), 0.35, 0.8, 0.0, True), 'Lens Red': ((0.75, 0.04, 0.03), 0.2, 0.0, 0.5, True),
    'Lens Yellow': ((0.85, 0.6, 0.03), 0.2, 0.0, 0.5, True), 'Lens Green': ((0.04, 0.6, 0.1), 0.2, 0.0, 0.5, True),
    'Lens Blue': ((0.04, 0.16, 0.85), 0.2, 0.0, 0.5, True), 'Lens White': ((0.85, 0.87, 0.9), 0.2, 0.0, 0.5, True)})
_busy = [False]


# ---- settings

def _moved(self, _context):
    if not _busy[0] and self.kind:
        place(self.id_data)


def _tell(_self, _context):
    from . import bench_view
    bench_view.redraw()


def _sources(self, _context):
    """The pins that a rule can listen to."""
    board = self.id_data.flow_bench.board
    if board not in _pins:
        _pins[board] = [('NONE', "Choose a Pin", "")] + [
            (p.label, p.label, "Analog input" if 'A' in p.caps else "Digital input")
            for p in boards.BOARDS[board].pins if p.gpio is not None and 'F' not in p.caps]
    return _pins[board]


def _get_source(self):
    return next((k for k, row in enumerate(_sources(self, None)) if row[0] == self.source), 0)


def _set_source(self, value):
    self.source = _sources(self, None)[value][0] if value else ""


_pins = {}


class FlowPin(bpy.types.PropertyGroup):
    """What one pin of a board does. The name is the print beside the pin."""
    name: StringProperty(name="Pin")
    mode: EnumProperty(name="Does", items=brain.MODES, default='INPUT', update=_tell)
    duty: FloatProperty(name="Duty Cycle", default=50.0, min=0.0, max=100.0, subtype='PERCENTAGE', update=_tell,
                        description="Share of the time that it is on. Can be animated")
    seconds: FloatProperty(name="Seconds", default=1.0, min=0.01, soft_max=10.0, update=_tell,
                           description="Period, the length of one cycle")
    source: StringProperty(description="The pin that it reads", update=_tell)
    listen: EnumProperty(name="Input Pin", items=_sources, get=_get_source, set=_set_source, description="The pin that it reads")
    when: EnumProperty(name="On When", default='ABOVE', items=(('ABOVE', "Above", "On while the voltage is higher"),
                                                               ('BELOW', "Below", "On while the voltage is lower")), update=_tell)
    volts: FloatProperty(name="Threshold (V)", default=2.5, min=0.0, soft_max=5.0, precision=2, update=_tell)
    flipped: BoolProperty(name="Inverted", default=False, update=_tell, description="On becomes off, and more becomes less")


def _runs(self, _context):
    # Blender needs the texts of a changing list to be kept
    _runs.held = [('RULES', "Pin Rules", "One simple rule for each pin", 'SETTINGS', 0)] + [
        (key, maker.label, maker.text, 'TEXT', 1 + k) for k, (key, maker) in enumerate(brain.makers().items())]
    if self.brain and self.brain not in brain.makers():
        _runs.held.append((self.brain, "Program (extension is off)", "The extension that runs this program is not on", 'ERROR', 99))
    return _runs.held


def _get_runs(self):
    return next((row[4] for row in _runs(self, None) if row[0] == self.brain), 0)


def _set_runs(self, value):
    row = next((row for row in _runs(self, None) if row[4] == value), None)
    if row:
        self.brain = '' if row[0] == 'RULES' else row[0]


class FlowBench(bpy.types.PropertyGroup):
    """Where something sits on the bench, in steps of 2.54 mm."""
    kind: StringProperty()      # a key of bench.KINDS, or empty for everything else
    x: IntProperty(update=_moved)
    y: IntProperty(update=_moved)
    x2: IntProperty(update=_moved)
    y2: IntProperty(update=_moved)
    turn: IntProperty(update=_moved, description="Quarter turns")
    board: EnumProperty(name="Board", items=boards.ITEMS, default='UNO', update=_moved)
    usb: BoolProperty(name="USB Plugged In", default=True, update=_tell,
                      description="Feeds the board with 5 V, up to 0.5 A")
    tint: EnumProperty(name="Color", default='RED', update=_moved,
                       items=[(key, row[0], "") for key, row in WIRES.items()])
    pins: CollectionProperty(type=FlowPin)
    brain: StringProperty(name="Program", update=_tell, description="Which add-on runs the code of this board. Empty: a rule for each pin")
    runs: EnumProperty(name="Runs", items=_runs, get=_get_runs, set=_set_runs, options=set(), description="What tells the pins what to do")
    out: PointerProperty(name="Leads To", type=bpy.types.Object, update=_moved, poll=lambda _self, obj: leads.fits(obj),
                         description="The part in the Network that this wire goes to")
    out_side: EnumProperty(name="Joins Its", items=leads.SIDES, default='AUTO', update=_moved)


def rule(obj, label, make=False):
    """The settings of a pin, or None for one that nobody has given a job."""
    found = next((p for p in obj.flow_bench.pins if p.name == label), None)
    if found is None and make:
        found = obj.flow_bench.pins.add()
        found.name = label
    return found


# ---- models, in steps, around the first leg

def _leg(m, x, y, high=1.0, paint='Steel'):
    m.box((x - 0.12, y - 0.12, TOP - 1.2), (x + 0.12, y + 0.12, TOP + high), paint)


def _between(b, length, body, up):
    """Two bent leads with a body in the middle. body(model, low, high) draws it along X."""
    half = min(body[1], max(length - 0.8, 0.8)) / 2
    middle = length / 2
    for x, side in ((0.0, 1), (length, -1)):
        b.box((x - 0.12, -0.12, TOP - 1.2), (x + 0.12, 0.12, TOP + up + 0.12), 'Steel')
        a, c = sorted((x, middle - side * half * 0.95))
        if c - a > 0.05:
            b.rod(a, c, 0.12, 'Steel', at=(0, 0, TOP + up), sides=6)
    body[0](b, middle - half, middle + half, TOP + up)


def _bands(ohms):
    """The three colors that tell the ohms of a resistor."""
    if ohms <= 0:
        return 'Dark', 'Dark', 'Dark'
    power = math.floor(math.log10(ohms)) - 1
    two = round(ohms / 10 ** power)
    if two == 100:
        two, power = 10, power + 1
    code = ('Wire Black', 'Tan', 'Wire Red', 'Wire Orange', 'Wire Yellow', 'Wire Green', 'Wire Blue', 'Wire Purple', 'Steel', 'Wire White')
    return code[two // 10], code[two % 10], code[min(max(power, 0), 9)]


def _resistor(obj):
    def body(m, a, b, z):
        k, one = (b - a), _bands(obj.flow_part.resistance)
        rows = [(0.0, 0.34, 'Tan'), (0.05, 0.5, 'Tan'), (0.2, 0.5, one[0]), (0.28, 0.42, 'Tan'), (0.38, 0.42, one[1]), (0.46, 0.42, 'Tan'),
                (0.54, 0.42, one[2]), (0.62, 0.42, 'Tan'), (0.76, 0.5, 'Gold'), (0.84, 0.5, 'Tan'), (0.95, 0.5, 'Tan'), (1.0, 0.34, 'Tan')]
        m.loft(models._ngon(10), [(a + s * k, r, p) for s, r, p in rows], (0, 0, z), 'X')
    return body, 2.6


def _diode(_obj):
    def body(m, a, b, z):
        m.loft(models._ngon(10), [(a, 0.42, 'Dark'), (b - 0.55, 0.42, 'Steel'), (b - 0.25, 0.42, 'Dark'), (b, 0.42, 'Dark')], (0, 0, z), 'X')
    return body, 2.0


def _coil(_obj):
    def body(m, a, b, z):
        m.rod(a, b, 0.4, 'Dark', at=(0, 0, z))
        for k in range(6):
            x = a + (k + 0.5) * (b - a) / 6
            m.loft(models._ngon(10), [(x - 0.14, 0.45), (x - 0.05, 0.62), (x + 0.05, 0.62), (x + 0.14, 0.45)], (0, 0, z), 'X', 'Copper')
    return body, 2.8


def _fuse(_obj):
    def body(m, a, b, z):
        m.rod(a + 0.3, b - 0.3, 0.5, 'Glass', at=(0, 0, z))
        m.rod(a + 0.1, b - 0.1, 0.07, 'Copper', at=(0, 0, z), sides=6)
        m.rod(a, a + 0.7, 0.6, 'Steel', at=(0, 0, z))
        m.rod(b - 0.7, b, 0.6, 'Steel', at=(0, 0, z))
    return body, 4.0


LEADED = {'RESISTOR': (_resistor, 0.65), 'DIODE': (_diode, 0.6), 'INDUCTOR': (_coil, 0.8), 'FUSE': (_fuse, 0.8)}


def _upright(m, kind, obj, length):
    """Parts that stand over the middle between their two legs."""
    x = length / 2
    for leg in (0.0, length):
        a, c = sorted((leg, x))
        m.box((leg - 0.12, -0.12, TOP - 1.2), (leg + 0.12, 0.12, TOP + 0.62), 'Steel')
        if c - a > 0.1:
            m.box((a, -0.1, TOP + 0.42), (c, 0.1, TOP + 0.62), 'Steel')
    if kind == 'LED':
        lens = 'Lens ' + obj.flow_part.led_color.title()
        m.loft(models._ngon(12), [(TOP + 0.5, 1.15), (TOP + 0.95, 1.15), (TOP + 1.0, 1.0), (TOP + 2.6, 1.0), (TOP + 3.1, 0.8), (TOP + 3.4, 0.4)],
               (x, 0, 0), paint=lens)
    elif kind == 'CAPACITOR':
        m.loft(models._ngon(14), [(TOP + 0.5, 1.15, 'Dark'), (TOP + 0.75, 1.25, 'Blue'), (TOP + 4.6, 1.25, 'Steel'), (TOP + 4.8, 1.05, 'Steel')], (x, 0, 0))
        m.box((x + 0.4, -1.32, TOP + 0.9), (x + 0.9, -1.0, TOP + 4.5), 'White')
    elif kind == 'LAMP':
        m.loft(models._ngon(10), [(TOP + 0.5, 1.0), (TOP + 1.7, 1.0)], (x, 0, 0), paint='Copper')
        m.loft(models._ngon(10), [(TOP + 1.6, 0.8), (TOP + 2.3, 1.25), (TOP + 3.1, 1.3), (TOP + 3.9, 0.9), (TOP + 4.2, 0.3)], (x, 0, 0), paint='Bulb')
    else:
        m.loft(models._ngon(16), [(TOP + 0.5, 2.0), (TOP + 3.6, 2.0), (TOP + 3.9, 1.8)], (x, 0, 0))
        m.rod(TOP + 3.8, TOP + 4.0, 0.5, 'Steel', 'Z', (x, 0, 0))


def _button(m, obj):
    for x in (0, 2):
        for y in (0, 3):
            _leg(m, x, y, 0.4)
    m.box((-0.35, 0.2, TOP + 0.1), (2.35, 2.8, TOP + 1.5), 'Dark', 0.1)
    m.box((-0.15, 0.4, TOP + 1.45), (2.15, 2.6, TOP + 1.65), 'Steel')
    m.rod(TOP + 1.6, TOP + (1.9 if obj.flow_part.closed else 2.5), 0.75, 'Red', 'Z', (1, 1.5, 0), 14)


def _knob(m, obj):
    for x in (0, 2, 4):
        _leg(m, x, 0, 0.5)
    m.box((-0.4, -1.6, TOP + 0.3), (4.4, 1.6, TOP + 2.2), 'Blue', 0.12)
    m.rod(TOP + 2.1, TOP + 2.8, 1.0, 'Steel', 'Z', (2, 0, 0), 14)
    m.rod(TOP + 2.7, TOP + 4.6, 1.45, 'Dark', 'Z', (2, 0, 0), 16, 1.3)
    a = math.radians(225 - 270 * obj.flow_part.position / 100)
    tip = np.array((2 + 1.05 * math.cos(a), 1.05 * math.sin(a)))
    m.box((*(tip - 0.22), TOP + 4.5), (*(tip + 0.22), TOP + 4.75), 'White')


def _three(m, kind, _obj):
    for x in range(3):
        _leg(m, x, 0, 1.3)
    if kind == 'NPN':
        ring = [(math.cos(a), math.sin(a)) for a in np.linspace(math.radians(-35), math.radians(215), 12)]
        m.loft(np.array(ring) * 1.0, [(TOP + 1.2, 1.25), (TOP + 3.4, 1.25)], (1, 0, 0), paint='Dark')
    elif kind == 'MOSFET':
        m.box((-0.95, -0.9, TOP + 1.2), (2.95, 0.6, TOP + 4.4), 'Dark', 0.12)
        m.box((-1.0, 0.4, TOP + 1.3), (3.0, 0.85, TOP + 6.6), 'Steel')
        m.rod(0.35, 0.95, 0.6, 'Dark', 'Y', (1, 0, TOP + 5.6), 10)
    elif kind == 'TEMPERATURE':
        ring = [(math.cos(a), math.sin(a)) for a in np.linspace(math.radians(-35), math.radians(215), 12)]
        m.loft(np.array(ring), [(TOP + 1.2, 1.2), (TOP + 3.3, 1.2)], (1, 0, 0), paint='Dark')
        m.box((0.4, -0.85, TOP + 2.0), (1.6, -0.6, TOP + 2.8), 'White')
    elif kind in {'LEVEL', 'FLOW', 'PRESSURE', 'PH', 'PROBE', 'SALT'}:     # a small board, with what sits in the water next to it
        m.box((-1.4, -0.25, TOP + 1.2), (3.4, 0.35, TOP + 6.0), 'Green')
        m.box((-0.6, -0.8, TOP + 4.2), (2.6, -0.2, TOP + 5.6), 'White')
        if kind == 'LEVEL':
            m.rod(TOP + 6.4, TOP + 9.6, 0.8, 'Steel', 'Z', (1, 0, 0), 12)
            m.rod(TOP + 5.9, TOP + 6.4, 0.5, 'Dark', 'Z', (1, 0, 0), 12)
        elif kind in {'PH', 'PROBE', 'SALT'}:       # a probe that stands up here, and hangs in the tank for real
            m.rod(TOP + 5.9, TOP + 7.2, 0.75, 'Dark', 'Z', (1, 0, 0), 12)
            m.rod(TOP + 7.2, TOP + 12.0, 0.55, {'PH': 'Glass', 'PROBE': 'Steel', 'SALT': 'Dark'}[kind], 'Z', (1, 0, 0), 12)
            m.rod(TOP + 12.0, TOP + 13.0, 0.7 if kind == 'PH' else 0.5, {'PH': 'White', 'PROBE': 'Steel', 'SALT': 'Copper'}[kind], 'Z', (1, 0, 0), 12)
        elif kind == 'FLOW':
            m.rod(-2.2, 4.2, 0.75, 'Dark', 'X', (0, 0, TOP + 7.6), 12)
            m.rod(-0.8, 0.8, 1.7, 'Dark', 'Y', (1, 0, TOP + 7.6), 14)
        else:
            m.rod(TOP + 5.9, TOP + 7.6, 1.2, 'Steel', 'Z', (1, 0, 0), 6)
            m.rod(TOP + 7.6, TOP + 8.8, 0.7, 'Copper', 'Z', (1, 0, 0), 12)
    else:
        m.box((-2.0, -0.25, TOP + 1.2), (4.0, 0.35, TOP + 7.0), 'Green')
        if kind == 'LIGHT':
            m.rod(-0.7, -0.2, 1.1, 'Lens Yellow', 'Y', (1, 0, TOP + 4.8), 14)
        elif kind == 'DISTANCE':
            m.box((-1.9, -1.7, TOP + 3.4), (3.9, -0.2, TOP + 6.2), 'Dark', 0.15)
            for x in (-0.4, 2.4):
                m.rod(-2.0, -1.6, 0.95, 'Glass', 'Y', (x, 0, TOP + 4.8), 14)
        elif kind == 'MOTION':
            m.loft(models._ngon(14), [(-2.6, 0.9), (-2.2, 1.6), (-1.4, 2.0), (-0.2, 2.1)], (1, 0, TOP + 4.6), 'Y', 'White')
        else:
            m.box((-0.9, -0.2, TOP + 6.9), (-0.1, 0.3, TOP + 13), 'Green')
            m.box((2.1, -0.2, TOP + 6.9), (2.9, 0.3, TOP + 13), 'Green')
            m.box((-0.8, -0.28, TOP + 7.4), (-0.2, 0.38, TOP + 12.6), 'Gold')
            m.box((2.2, -0.28, TOP + 7.4), (2.8, 0.38, TOP + 12.6), 'Gold')


def _relay(m, _obj):
    for x, y in ((0, 0), (0, 3), (5, 0), (5, 3)):
        _leg(m, x, y, 0.4)
    m.box((-0.8, -0.9, TOP + 0.2), (6.2, 3.9, TOP + 5.6), 'Blue', 0.15)
    m.box((1.0, 0.6, TOP + 5.5), (4.4, 2.4, TOP + 5.7), 'White')


def _terminals(m, *spots):
    """Two sockets that wires go into, as high as the holes of the breadboard."""
    for (x, y), paint in zip(spots, ('Red', 'Dark')):
        m.box((x - 0.5, y - 0.6, 0), (x + 0.5, y + 0.6, TOP), paint, 0.1)
        m.box((x - 0.2, y - 0.2, TOP - 0.05), (x + 0.2, y + 0.2, TOP + 0.03), 'Board Hole')


def _motor(m, _obj):
    _terminals(m, (0, 0), (3, 0))
    m.box((-1.5, 0.5, 0), (4.5, 7.2, 0.8), 'Dark')
    m.rod(1.0, 6.4, 2.4, 'Steel', 'Y', (1.5, 0, 3.0), 16)
    m.rod(6.2, 6.9, 1.6, 'White', 'Y', (1.5, 0, 3.0), 14)
    m.rod(6.8, 9.4, 0.25, 'Steel', 'Y', (1.5, 0, 3.0), 8)
    for a in (0, 1):    # a small propeller
        size = (3.4, 0.55) if a == 0 else (0.55, 3.4)
        m.box((1.5 - size[0], 8.6, 3.0 - size[1]), (1.5 + size[0], 8.9, 3.0 + size[1]), 'Yellow')


def _terminal(m, obj):
    """A small green screw terminal, and the thick wire that leaves it."""
    _leg(m, 0, 0, 0.4)
    m.box((-0.46, -0.6, TOP + 0.1), (0.46, 1.3, TOP + 3.0), 'Green', 0.08)
    m.rod(TOP + 2.9, TOP + 3.1, 0.34, 'Steel', 'Z', (0, 0.6, 0), 10)
    m.box((-0.3, -0.62, TOP + 0.5), (0.3, -0.5, TOP + 1.5), 'Board Hole')
    path = leads.path(obj)
    if path is not None:
        m._add(*guide._tube(path, WIRE_RADIUS * 1.5, WIRES[obj.flow_bench.tint][1], 8))


def _power(m, kind, _obj):
    _terminals(m, (0, 0), (2, 0))
    if kind == 'BLOCK9V':
        m.box((-4.0, 0.5, 0), (6.0, 18.5, 6.0), 'Dark', 0.3)
        m.box((-4.05, 4.0, -0.0), (6.05, 14.0, 6.05), 'Yellow')
        m.rod(18.4, 19.2, 0.9, 'Steel', 'Y', (-1.2, 0, 3.0), 10)
        m.rod(18.4, 19.2, 1.2, 'Steel', 'Y', (3.2, 0, 3.0), 6)
    elif kind == 'FOURAA':
        m.box((-11.5, 0.5, 0), (13.5, 25, 1.2), 'Board Black')
        for k in range(4):
            y = 3.6 + k * 5.9
            m.rod(-10.0, 11.0, 2.7, 'Dark' if k % 2 else 'Blue', at=(0, y, 3.4), sides=12)
            end = (11.0, 11.7) if k % 2 else (-10.7, -10.0)
            m.rod(*end, 1.0, 'Steel', at=(0, y, 3.4), sides=10)
        for x in (-11.5, 12.7):
            m.box((x, 0.5, 0), (x + 0.8, 25, 5.4), 'Board Black')
    elif kind == 'LIPO':
        m.box((-6.0, 0.5, 0), (8.0, 20, 2.2), 'Steel', 0.3)
        m.box((-6.05, 18.2, 0.1), (8.05, 20.1, 2.3), 'Yellow')
    else:
        m.box((-8.0, 0.5, 0), (10.0, 18.0, 14.0), 'Steel', 0.4)
        m.box((-7.2, 0.2, 1.0), (9.2, 0.7, 13.0), 'Board Black')
        m.box((-6.0, 0.05, 7.5), (4.0, 0.4, 12.0), 'Lens Green')
        for z in (5.2, 9.0):
            m.rod(-0.5, 0.4, 1.2, 'Dark', 'Y', (7.0, 0, z), 12)


def _controller(m, obj):
    board = boards.BOARDS[obj.flow_bench.board]
    skin = 'Board Blue' if board.logic == 5 else 'Board Black'
    low = TOP + 0.9 if board.plugs else 1.0
    high = max(p.y for p in board.pins)
    left, bottom = 0.3, -0.7
    right, top = (board.wide - 0.7, high + 0.7) if board.plugs else (board.wide - 0.3, high + 0.9)
    m.box((left, bottom, low), (right, top, low + 0.6), skin)
    if board.plugs:
        for y in sorted({p.y for p in board.pins}):
            row = [p.x for p in board.pins if p.y == y]
            m.box((min(row) - 0.45, y - 0.45, TOP + 0.02), (max(row) + 0.45, y + 0.45, low + 0.05), 'Dark')
            for x in row:
                m.box((x - 0.12, y - 0.12, TOP - 1.2), (x + 0.12, y + 0.12, TOP + 0.1), 'Gold')
                m.box((x - 0.2, y - 0.2, low + 0.55), (x + 0.2, y + 0.2, low + 0.85), 'Gold')
    else:
        rows = {}
        for p in board.pins:
            rows.setdefault(p.y if p.x < 37 else 'SIDE', []).append(p)
        for found in rows.values():     # sockets as high as the holes of the breadboard
            groups, xs = [], sorted({p.x for p in found})
            for x in xs:
                if groups and x - groups[-1][-1] == 1:
                    groups[-1].append(x)
                else:
                    groups.append([x])
            y0, y1 = min(p.y for p in found), max(p.y for p in found)
            for group in groups:
                m.box((group[0] - 0.48, y0 - 0.48, low + 0.5), (group[-1] + 0.48, y1 + 0.48, TOP), 'Dark')
        for p in board.pins:
            m.box((p.x - 0.2, p.y - 0.2, TOP - 0.05), (p.x + 0.2, p.y + 0.2, TOP + 0.03), 'Board Hole')
        m.box((-0.6, 2.2, low + 0.5), (4.6, 5.8, low + 4.4), 'Dark', 0.1)      # the round power plug
    deck, middle = low + 0.55, (bottom + top) / 2
    usb = 4.4 if not board.plugs else 2.6
    reach = 13.5 if not board.plugs else middle + usb / 2
    m.box((left - 1.0, reach - usb, deck), (left + (4.6 if not board.plugs else 2.0), reach, deck + (4.0 if not board.plugs else 1.1)), 'Steel')
    if board.chip.startswith("ESP") and board.chip != "ESP32-C3":
        m.box((right - 8.4, middle - 3.2, deck), (right - 0.6, middle + 3.2, deck + 0.35), 'Dark')
        m.box((right - 8.0, middle - 2.9, deck + 0.3), (right - 2.8, middle + 2.9, deck + 1.2), 'Steel')
        m.box((right - 2.2, middle - 2.6, deck + 0.3), (right - 1.0, middle + 2.6, deck + 0.42), 'Gold')
    elif board.wide > 25:
        m.box((right - 13.5 if board.wide < 35 else 20, 5.0, deck), (right - 0.9 if board.wide < 35 else 26, 8.0 if board.wide < 35 else 11, deck + 1.5), 'Dark')
    else:
        size = min(2.6, (top - bottom) * 0.35)
        at = (left + right) / 2 + 0.8
        m.box((at - size / 2, middle - size / 2, deck), (at + size / 2, middle + size / 2, deck + 0.5), 'Dark')


def _board(m, _obj):
    """The white block with its holes, ditch and rails."""
    m.box((-1.2, -1.3, 0), (63.2, 1.95, TOP), 'Board White')
    m.box((-1.2, 2.05, 0), (63.2, 7.6, TOP), 'Board White')
    m.box((-1.2, 7.5, 0), (63.2, 9.5, TOP - 0.8), 'Board White')
    m.box((-1.2, 9.4, 0), (63.2, 14.95, TOP), 'Board White')
    m.box((-1.2, 15.05, 0), (63.2, 18.3, TOP), 'Board White')
    for y, sign in bench.RAILS.items():
        at = y - 0.65 if sign == '-' else y + 0.65
        m.box((0.4, at - 0.06, TOP - 0.05), (60.6, at + 0.06, TOP + 0.015), 'Wire Blue' if sign == '-' else 'Wire Red')
    verts, faces = [], []
    for x in range(bench.COLUMNS):
        for y in range(bench.TALL):
            if bench.hole_of(x, y):
                k = len(verts)
                verts += [(x + a * 0.2, y + b * 0.2, TOP + 0.02) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                faces.append((k, k + 1, k + 2, k + 3))
    m._add(verts, faces, ['Board Hole'] * len(faces))


def wire_path(place):
    """Points along a jumper wire, in steps on the bench."""
    a, b = np.array((place.x, place.y, 0.0)), np.array((place.x2, place.y2, 0.0))
    far = float(np.linalg.norm(b - a))
    rise = 1.2 + 0.16 * far
    lean = 0.35 * min(1.5, far * 0.1)       # so that two wires side by side are not the same
    t = np.linspace(0, math.pi, 13)
    side = np.cross((0, 0, 1.0), (b - a) / max(far, 1e-9))
    out = [a + (0, 0, TOP - 1.0), a + (0, 0, TOP + 0.3)]
    for k in t:
        s = 0.5 - 0.5 * math.cos(k)
        out.append(a + (b - a) * s + side * lean * math.sin(k) + (0, 0, TOP + 0.5 + rise * math.sin(k)))
    return np.array(out + [b + (0, 0, TOP + 0.3), b + (0, 0, TOP - 1.0)])


WIRE_RADIUS = 0.3


def body(obj):
    """The model of something on the bench, in steps around its first leg and turned as it lies."""
    b, m = obj.flow_bench, models.Model()
    kind = b.kind
    if kind == 'WIRE':
        path = wire_path(b) - (b.x, b.y, 0)
        m._add(*guide._tube(path, WIRE_RADIUS, WIRES[b.tint][1], 8))
        return m
    if bench.KINDS[kind].reach:
        dx, dy = b.x2 - b.x, b.y2 - b.y
        length = math.hypot(dx, dy) or 0.5
        if kind in LEADED:
            make, up = LEADED[kind]
            _between(m, length, make(obj), up)
        else:
            _upright(m, kind, obj, length)
        spin = np.array(((dx, -dy), (dy, dx))) / length
    else:
        if kind == 'BOARD':
            _board(m, obj)
        elif kind == 'CONTROLLER':
            _controller(m, obj)
        elif kind == 'BUTTON':
            _button(m, obj)
        elif kind == 'POT':
            _knob(m, obj)
        elif kind == 'RELAY':
            _relay(m, obj)
        elif kind == 'MOTOR':
            _motor(m, obj)
        elif kind == 'TERMINAL':
            _terminal(m, obj)
            return m        # its wire goes where it goes, however the terminal is turned
        elif bench.KINDS[kind].group == 'POWER':
            _power(m, kind, obj)
        else:
            _three(m, kind, obj)
        c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[b.turn % 4]
        spin = np.array(((c, -s), (s, c)))
    verts = np.array(m.verts, float)
    verts[:, :2] = verts[:, :2] @ spin.T
    m.verts = verts
    return m


def usual(kind, board='UNO'):
    """The model of a kind of thing with its usual settings, for pictures and for how large it is."""
    info, usual_ = bench.KINDS[kind], bpy.types.Object.bl_rna.properties['flow_part'].fixed_type.properties
    s = {k: usual_[k].default for k in ('resistance', 'led_color', 'closed', 'position')}
    place = SimpleNamespace(kind=kind, x=0, y=0, x2=info.reach, y2=0, turn=0, board=board, tint='RED')
    return body(SimpleNamespace(flow_bench=place, flow_part=SimpleNamespace(**{**s, **info.settings})))


def sample(board):
    """The model of a development board on its own."""
    m = models.Model()
    _controller(m, SimpleNamespace(flow_bench=SimpleNamespace(board=board)))
    return m


def _key(obj):
    """What the shape of a model depends on."""
    b, s = obj.flow_bench, obj.flow_part
    more = {'RESISTOR': s.resistance, 'LED': s.led_color, 'BUTTON': s.closed, 'POT': round(s.position), 'WIRE': b.tint,
            'CONTROLLER': b.board}.get(b.kind, '')
    if b.kind == 'TERMINAL':
        path = leads.path(obj)
        end = '' if path is None else ' '.join(f"{x:.2f}" for p in (path[8], path[-1]) for x in p)
        return f"TERMINAL {b.tint} {end}"
    reach = (b.x2 - b.x, b.y2 - b.y) if bench.KINDS[b.kind].reach else b.turn % 4
    return f"{b.kind} {reach} {more}"


def place(obj):
    """Bring the model of something on the bench in line with its place there."""
    b = obj.flow_bench
    key = _key(obj)
    if obj.data.get('flow_body') != key:
        made, mesh, shell = body(obj), obj.data, 'flow_shell' in obj
        if shell:
            build.show_shell(obj, False)
        mesh.clear_geometry()
        mesh.materials.clear()
        mesh.from_pydata((np.asarray(made.verts, float) * bench.STEP).tolist(), [], made.faces)
        models.paint(mesh, made.paint)
        mesh['flow_body'] = key
        mesh.update()
        if shell:
            build.show_shell(obj, True)
    where = Matrix.Translation((b.x * bench.STEP, b.y * bench.STEP, 0))
    obj.matrix_basis = where
    from . import bench_view
    bench_view.redraw()


def refresh(obj):
    """After a setting that changes the looks, such as the ohms of a resistor."""
    if bench.is_bench(obj) and obj.data.get('flow_body') != _key(obj):
        place(obj)


# ---- making and removing

def root(scene, make=True):
    """The empty that carries the bench. Moving it moves everything on it."""
    found = next((o for o in scene.objects if o.get('flow_bench_root')), None)
    if found is None and make:
        found = bpy.data.objects.new("Breadboard Bench", None)
        found['flow_bench_root'] = True
        found.empty_display_type, found.empty_display_size = 'PLAIN_AXES', 0.3
        scene.collection.objects.link(found)
        bpy.context.view_layer.update()
    return found


def add(scene, kind, x, y, x2=None, y2=None, turn=0, board='UNO', tint=None, name=None, **settings):
    """Put something on the bench and return its object."""
    info = bench.KINDS[kind]
    title = name or (boards.BOARDS[board].label if kind == 'CONTROLLER' else info.label)
    mesh = bpy.data.meshes.new(title)
    obj = bpy.data.objects.new(title, mesh)
    b = obj.flow_bench
    _busy[0] = True
    try:
        b.kind, b.x, b.y, b.turn, b.board = kind, x, y, turn, board
        b.x2, b.y2 = (x + info.reach if x2 is None else x2), (y if y2 is None else y2)
        if tint:
            b.tint = tint
        for key, value in {**info.settings, **settings}.items():
            setattr(obj.flow_part, key, value)
        obj.flow_part.connect = 'LINKS'
        if info.role != 'NONE':
            obj.flow_part.role = info.role
            for key, value in {**info.settings, **settings}.items():    # a new role brings its own usual values
                setattr(obj.flow_part, key, value)
    finally:
        _busy[0] = False
    base = root(scene)
    (base.users_collection[0] if base.users_collection else scene.collection).objects.link(obj)
    obj.parent = base
    obj.lock_location = obj.lock_rotation = obj.lock_scale = (True,) * 3
    place(obj)
    return obj


def remove(objs):
    for obj in list(objs):
        mesh = obj.data
        bpy.data.objects.remove(obj)
        if mesh and mesh.users == 0:
            bpy.data.meshes.remove(mesh)


CLASSES = (FlowPin, FlowBench)
