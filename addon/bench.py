# SPDX-License-Identifier: GPL-3.0-or-later
"""The breadboard: which holes belong together, what the parts are, and how they join the simulation.

Places are whole steps of 2.54 mm on a flat bench, x to the right and y away from you. Every part is an object
with its place in obj.flow_bench, and those places are the truth: the flat view draws them, and the
models in 3D are put there. Two things connect when their legs are in holes that a strip of metal joins.
"""
import math
from collections import namedtuple

import numpy as np

from . import boards, brain

STEP = 0.05                 # Blender units between two holes, 20 times real size
COLUMNS = 63
LEFT_ROWS, RIGHT_ROWS = range(3, 8), range(10, 15)          # a to e, and f to j on the other side of the ditch
RAILS = {0: '-', 1: '+', 16: '-', 17: '+'}
TALL = 18
LETTERS = {**{y: "abcde"[k] for k, y in enumerate(LEFT_ROWS)}, **{y: "fghij"[k] for k, y in enumerate(RIGHT_ROWS)}}
IN, OUT, COIL, BACK, PIN = 0, 1, 2, 3, 10        # sides of a part. PIN and up are the pins of a board
PIN_OHMS, PULL_OHMS, LISTEN_OHMS = 25.0, 35e3, 1e8
WIRE_AMPS = 2.0             # that a thin jumper wire stands

Kind = namedtuple('Kind', "label role group legs reach settings text")
Leg = namedtuple('Leg', "x y side label")


def _two(a="In", b="Out", back=False):
    return (Leg(0, 0, IN, a), Leg(0, 0, BACK if back else OUT, b))


# legs of parts with a reach go wherever their two ends are put, the others keep their places
KINDS = {
    'WIRE': Kind("Jumper Wire", 'CABLE', 'WIRES', _two("Start", "End"), 5, dict(ohms=0.02, unrealistic=True, rating=WIRE_AMPS),
                 "Connects two points of the breadboard"),
    'TERMINAL': Kind("Wire to 3D Part", 'CABLE', 'WIRES', (Leg(0, 0, IN, "1"),), 0, dict(ohms=0.02, unrealistic=True, rating=WIRE_AMPS),
                     "Connects a strip of the breadboard to a part in the Network, such as a pump or a relay"),
    'RESISTOR': Kind("Resistor", 'RESISTOR', 'BASIC', _two("Leg", "Leg"), 4, dict(resistance=220.0, max_watts=0.25),
                     "Limits the current. 220 ohm suits an LED at 5 V"),
    'CAPACITOR': Kind("Capacitor", 'CAPACITOR', 'BASIC', _two("+", "-"), 2,
                      dict(microfarads=100.0, rated_volts=25.0, unrealistic=True), "Stores charge and smooths the voltage"),
    'INDUCTOR': Kind("Inductor", 'INDUCTOR', 'BASIC', _two("Leg", "Leg"), 4, dict(millihenries=1.0, coil_ohms=1.0, rating=0.5),
                     "Opposes changes in current"),
    'DIODE': Kind("Diode", 'DIODE', 'BASIC', _two("Anode", "Cathode"), 4, dict(rating=1.0), "Conducts current in one direction"),
    'FUSE': Kind("Fuse", 'FUSE', 'BASIC', _two("Leg", "Leg"), 5, dict(fuse_amps=0.5), "Opens the circuit on overcurrent"),
    'POT': Kind("Potentiometer (10k)", 'POTENTIOMETER', 'BASIC', (Leg(0, 0, IN, "+"), Leg(2, 0, OUT, "Out"), Leg(4, 0, BACK, "-")), 0,
                dict(resistance=10000.0), "An adjustable voltage divider. Its middle pin, the wiper, is the output"),
    'NPN': Kind("NPN Transistor", 'TRANSISTOR', 'BASIC', (Leg(0, 0, IN, "C"), Leg(1, 0, COIL, "B"), Leg(2, 0, OUT, "E")), 0,
                dict(transistor_type='NPN'), "A small current into the base (B) switches a larger one from collector (C) to emitter (E)"),
    'MOSFET': Kind("MOSFET", 'TRANSISTOR', 'BASIC', (Leg(0, 0, COIL, "G"), Leg(1, 0, IN, "D"), Leg(2, 0, OUT, "S")), 0,
                   dict(transistor_type='MOSFET'), "A voltage on the gate (G) switches the current from drain (D) to source (S), for motors and lamps"),
    'LED': Kind("LED", 'LED', 'OUTPUT', _two("+", "-"), 1, dict(led_color='RED', led_amps=0.02), "Needs a series resistor to limit its current"),
    'LAMP': Kind("Small Bulb", 'LOAD', 'OUTPUT', _two("+", "-", True), 2, dict(volts=6.0, watts=1.2), "A 6 V bulb that draws 0.2 A"),
    'BUZZER': Kind("Buzzer", 'BUZZER', 'OUTPUT', _two("+", "-", True), 3, dict(volts=5.0, watts=0.15), "Sounds while it is powered"),
    'MOTOR': Kind("Small Motor", 'MOTOR', 'OUTPUT', (Leg(0, 0, IN, "+"), Leg(3, 0, BACK, "-")), 0,
                  dict(volts=5.0, watts=0.6, efficiency=60.0, motor_load=40.0, spin_up=0.4, unrealistic=True),
                  "Draws more current than a pin can supply, so drive it with a MOSFET"),
    'RELAY': Kind("Relay (5 V)", 'RELAY', 'OUTPUT', (Leg(0, 0, COIL, "Coil"), Leg(0, 3, BACK, "Coil"), Leg(5, 0, IN, "COM"),
                                                    Leg(5, 3, OUT, "NO")), 0, dict(coil_volts=5.0, coil_watts=0.36, rating=10.0),
                  "An electromagnetic switch. Straddles the center channel"),
    'BUTTON': Kind("Push Button", 'SWITCH', 'INPUT', (Leg(0, 0, IN, "1"), Leg(0, 3, IN, "1"), Leg(2, 0, OUT, "2"),
                                                     Leg(2, 3, OUT, "2")), 0, dict(closed=False),
                   "Click it to press it, and again to release it. Straddles the center channel"),
    'TEMPERATURE': Kind("Temperature Sensor", 'SENSOR', 'INPUT', (Leg(0, 0, IN, "+"), Leg(1, 0, OUT, "Out"), Leg(2, 0, BACK, "-")), 0,
                        dict(sensor_type='TEMPERATURE'), "Analog output, like a TMP36"),
    'LIGHT': Kind("Light Sensor", 'SENSOR', 'INPUT', (Leg(0, 0, IN, "+"), Leg(1, 0, OUT, "Out"), Leg(2, 0, BACK, "-")), 0,
                  dict(sensor_type='LIGHT'), "Higher voltage in brighter light"),
    'DISTANCE': Kind("Distance Sensor", 'SENSOR', 'INPUT', (Leg(0, 0, IN, "+"), Leg(1, 0, OUT, "Out"), Leg(2, 0, BACK, "-")), 0,
                     dict(sensor_type='DISTANCE'), "Higher voltage for closer objects"),
    'MOTION': Kind("Motion Sensor", 'SENSOR', 'INPUT', (Leg(0, 0, IN, "+"), Leg(1, 0, OUT, "Out"), Leg(2, 0, BACK, "-")), 0,
                   dict(sensor_type='MOTION'), "Output is 3.3 V while it detects motion"),
    'MOISTURE': Kind("Soil Sensor", 'SENSOR', 'INPUT', (Leg(0, 0, IN, "+"), Leg(1, 0, OUT, "Out"), Leg(2, 0, BACK, "-")), 0,
                     dict(sensor_type='MOISTURE'), "Lower voltage in wetter soil"),
    'LEVEL': Kind("Water Level Sensor", 'SENSOR', 'INPUT', (Leg(0, 0, IN, "+"), Leg(1, 0, OUT, "Out"), Leg(2, 0, BACK, "-")), 0,
                  dict(sensor_type='LEVEL'), "Measures the level of a tank in the Network"),
    'FLOW': Kind("Water Flow Sensor", 'SENSOR', 'INPUT', (Leg(0, 0, IN, "+"), Leg(1, 0, OUT, "Out"), Leg(2, 0, BACK, "-")), 0,
                 dict(sensor_type='FLOW'), "Measures the flow rate in a pipe of the Network"),
    'PRESSURE': Kind("Water Pressure Sensor", 'SENSOR', 'INPUT', (Leg(0, 0, IN, "+"), Leg(1, 0, OUT, "Out"), Leg(2, 0, BACK, "-")), 0,
                     dict(sensor_type='PRESSURE'), "Measures the pressure in a pipe or tank of the Network"),
    'PH': Kind("pH Sensor", 'SENSOR', 'INPUT', (Leg(0, 0, IN, "+"), Leg(1, 0, OUT, "Out"), Leg(2, 0, BACK, "-")), 0,
               dict(sensor_type='PH'), "Measures how acidic the water in a tank of the Network is"),
    'PROBE': Kind("Water Temperature Probe", 'SENSOR', 'INPUT', (Leg(0, 0, IN, "+"), Leg(1, 0, OUT, "Out"), Leg(2, 0, BACK, "-")), 0,
                  dict(sensor_type='PROBE'), "Measures how warm the water in a tank of the Network is"),
    'SALT': Kind("Conductivity Sensor", 'SENSOR', 'INPUT', (Leg(0, 0, IN, "+"), Leg(1, 0, OUT, "Out"), Leg(2, 0, BACK, "-")), 0,
                 dict(sensor_type='SALT'), "Measures how well the water in a tank of the Network conducts"),
    'SUPPLY': Kind("Bench Supply", 'GENERATOR', 'POWER', (Leg(0, 0, IN, "+"), Leg(2, 0, BACK, "-")), 0,
                   dict(volts=5.0, max_amps=1.0, inner_ohms=0.02, power_type='DC'), "Adjustable output voltage, with a 1 A current limit"),
    'BLOCK9V': Kind("9 V Battery", 'BATTERY', 'POWER', (Leg(0, 0, IN, "+"), Leg(2, 0, BACK, "-")), 0,
                    dict(volts=9.0, technology='ALKALINE', battery_wh=4.5, battery_ohms=1.7, discharge_amps=0.5, fill=100.0,
                         unrealistic=True), "High internal resistance: suits a board, not motors"),
    'FOURAA': Kind("4 AA Batteries", 'BATTERY', 'POWER', (Leg(0, 0, IN, "+"), Leg(2, 0, BACK, "-")), 0,
                   dict(volts=6.0, technology='ALKALINE', battery_wh=15.0, battery_ohms=0.6, discharge_amps=2.0, fill=100.0,
                        unrealistic=True), "6 V, with enough current for a motor"),
    'LIPO': Kind("LiPo Cell", 'BATTERY', 'POWER', (Leg(0, 0, IN, "+"), Leg(2, 0, BACK, "-")), 0,
                 dict(volts=3.7, technology='NMC', battery_wh=7.4, battery_ohms=0.05, discharge_amps=2.0, fill=80.0,
                      unrealistic=True), "3.7 V nominal, rechargeable"),
    'CONTROLLER': Kind("Development Board", 'MCU', 'BOARDS', (), 0, {}, "An Arduino or ESP board"),
    'BOARD': Kind("Breadboard", 'NONE', 'BOARDS', (), 0, {}, "830 tie points"),
}
GROUPS = (('BOARDS', "Boards", "基板"), ('POWER', "Power", "電源"), ('WIRES', "Wires", "配線"), ('BASIC', "Basic Parts", "部品"),
          ('INPUT', "Buttons and Sensors", "入力"), ('OUTPUT', "Lights and Motion", "出力"))
PLUGS = {'RESISTOR': 'RESISTOR', 'DIODE': 'DIODE'}         # suggested fixes that fit in line
# What a click on a part turns on or off
TOGGLES = {'BUTTON': "closed", 'MOTION': "motion", 'SUPPLY': "running"}


# ---- places

def is_bench(obj):
    return obj.type == 'MESH' and bool(obj.flow_bench.kind)


def items(scene):
    """All objects on the bench: breadboards, boards, parts and wires."""
    return [o for o in scene.objects if is_bench(o)]


def parts(scene):
    return [o for o in items(scene) if o.flow_part.role != 'NONE']


def _turned(x, y, turn):
    for _ in range(turn % 4):
        x, y = -y, x
    return x, y


def legs_of(kind, place):
    """[(x, y, side, label)] of the legs of something. place: anything with x, y, x2, y2, turn and board."""
    if kind == 'BOARD':
        return []
    if kind == 'CONTROLLER':
        rows = [(p.x, p.y, PIN + k, p.label) for k, p in enumerate(boards.BOARDS[place.board].pins)]
    else:
        rows = KINDS[kind].legs
        if KINDS[kind].reach:
            return [(place.x, place.y, rows[0].side, rows[0].label), (place.x2, place.y2, rows[1].side, rows[1].label)]
    out = []
    for x, y, side, label in rows:
        dx, dy = _turned(x, y, place.turn)
        out.append((place.x + dx, place.y + dy, side, label))
    return out


def legs(obj):
    return legs_of(obj.flow_bench.kind, obj.flow_bench)


def hole_of(x, y):
    """What strip a place on a breadboard belongs to, counted from its lower left corner, or None."""
    if y in RAILS:
        return ('RAIL', y) if 1 <= x <= 61 and (x - 1) % 6 != 5 and x < 60 else None
    if 0 <= x < COLUMNS and y in LETTERS:
        return x, 'LEFT' if y in LEFT_ROWS else 'RIGHT'
    return None


class Layout:
    """The metal of all breadboards on the bench."""

    def __init__(self, found):
        self.boards = [(o.name, o.flow_bench.x, o.flow_bench.y) for o in found if o.flow_bench.kind == 'BOARD']

    def net(self, x, y):
        """A key that all places with the same metal share. Off the board a place only joins itself."""
        for name, bx, by in reversed(self.boards):
            hole = hole_of(x - bx, y - by)
            if hole:
                return (name, *hole)
        return '', x, y

    def on_board(self, x, y):
        return self.net(x, y)[0] != ''

    def holes(self, net):
        """All places of a net on a breadboard."""
        name, bx, by = next((b for b in self.boards if b[0] == net[0]), (None, 0, 0))
        if name is None:
            return [net[1:]]
        if net[1] == 'RAIL':
            return [(bx + x, by + net[2]) for x in range(COLUMNS) if hole_of(x, net[2])]
        return [(bx + net[1], by + y) for y in (LEFT_ROWS if net[2] == 'LEFT' else RIGHT_ROWS)]

    def name(self, x, y):
        """What the print on the breadboard says, such as 12c."""
        for _name, bx, by in reversed(self.boards):
            hole = hole_of(x - bx, y - by)
            if hole:
                return f"{RAILS[y - by]} rail" if hole[0] == 'RAIL' else f"{x - bx + 1}{LETTERS[y - by]}"
        return ""


def nets(scene_items):
    """{net: [(object, index of the leg, x, y, side)]}, of everything that is plugged in."""
    layout, out = Layout(scene_items), {}
    for obj in scene_items:
        if obj.flow_part.role == 'NONE':
            continue
        for k, (x, y, side, _label) in enumerate(legs(obj)):
            out.setdefault(layout.net(x, y), []).append((obj, k, x, y, side))
    return out


def taken(found, but=()):
    """{(x, y): (object, leg)} of every place that has a leg in it."""
    return {(x, y): (obj, k) for obj in found if obj not in but and obj.flow_part.role != 'NONE'
            for k, (x, y, _side, _label) in enumerate(legs(obj))}


def free_near(layout, used, x, y):
    """The closest empty hole with the same metal as a place, or None."""
    holes = [h for h in layout.holes(layout.net(x, y)) if h not in used] if layout.on_board(x, y) else []
    return min(holes, key=lambda h: (abs(h[0] - x) + abs(h[1] - y), h), default=None)


def middle(obj):
    legs = legs_of(obj.flow_bench.kind, obj.flow_bench)
    return sum(leg[0] for leg in legs) / len(legs), sum(leg[1] for leg in legs) / len(legs)


def free_strip(layout, used, x, y, reach=4, bodies=(), far_end=None):
    """Two empty holes for a part in line: one with the metal of a place, and one in an empty strip near it.

    bodies: the middles of the other parts, which it should not cover. far_end: where the leg that moves
    to the empty strip comes from."""
    busy, best = {layout.net(*place) for place in used}, None
    for here in layout.holes(layout.net(x, y)) if layout.on_board(x, y) else ():
        if here in used:
            continue
        for dx in range(-14, 15):
            for dy in range(-9, 10):
                there, far = (here[0] + dx, here[1] + dy), math.hypot(dx, dy)
                net = layout.net(*there)
                if far < 3 or net in busy or net[0] == '' or net[1] == 'RAIL' or net == layout.net(*here):
                    continue
                score = abs(far - reach) + 0.4 * abs(dy) * (dx != 0) + 0.3 * abs(here[0] - x) + 0.05 * abs(here[1] - y)
                mid = here[0] + dx / 2, here[1] + dy / 2
                near = [*bodies, ((far_end[0] + there[0]) / 2, (far_end[1] + there[1]) / 2)] if far_end else bodies
                score += sum(4 for a, b in near if abs(a - mid[0]) < 3 and abs(b - mid[1]) < 1.5)
                if best is None or score < best[0]:
                    best = score, here, there
    return best[1:] if best else None


# ---- joining the simulation

def height(kind):
    """How far above the bench the metal of a part meets the board, in Blender units."""
    return 0.17


def spot_at(root, x, y, z=None):
    """The place in the world of a hole."""
    from mathutils import Vector
    return np.array(root @ Vector((x * STEP, y * STEP, height(None) if z is None else z)))


def root_of(obj):
    return obj.parent.matrix_world if obj.parent else obj.matrix_world.__class__.Identity(4)


def wire_up(sim, found):
    """Join the parts on the bench as their strips do."""
    electric, layout = sim.parts['ELECTRIC'], Layout(found)
    owners = [o for o in found if o.name in electric]
    for obj in owners:
        part = electric[obj.name]
        part.bench, part.returns = True, part.role == 'MCU' or any(leg[2] == BACK for leg in legs(obj))
        if part.role == 'MCU':
            _begin(part)
    for rows in nets(found).values():
        hub = rows[0]
        for row in rows[1:]:        # a star around the first leg
            ends = []
            for obj, leg, x, y, side in (hub, row):
                part = electric[obj.name]
                k = part.spot(spot_at(root_of(obj), x, y), side)
                part.spots[k]['leg'] = leg
                ends += [part, k]
            sim.joints['ELECTRIC'].append(tuple(ends))
    from . import leads
    sim.ties = _grounds(electric, owners, layout, leads.join(sim, owners))


def measure_wire(part, unit):
    """A jumper wire is known without looking at its mesh."""
    from . import bench_make
    from . import leads
    s, base, b = part.obj.flow_part, root_of(part.obj), part.obj.flow_bench
    if b.kind == 'TERMINAL':
        path = leads.path(getattr(part.obj, 'like', part.obj))
        path = np.array([(0, 0, bench_make.TOP - 1), (0, 0, bench_make.TOP + 2.2)] if path is None else [(0, 0, bench_make.TOP - 1), *path])
        path = path + (b.x, b.y, 0)
    else:
        path = bench_make.wire_path(b)
    part.path = np.array([spot_at(base, x, y, z * STEP) for x, y, z in path])
    thick = STEP * bench_make.WIRE_RADIUS * base.median_scale
    part.mesh_radius, part.length = thick, float(np.linalg.norm(np.diff(part.path, axis=0), axis=1).sum()) * unit
    part.dia, part.ohms, part.safe_amps = 0.0006, s.ohms, WIRE_AMPS
    part.section = part.hold = math.pi * part.dia ** 2 / 4
    ends = sorted({spot['end'] for spot in part.spots})
    part.stops = [float(end != IN) for end in ends]
    for spot in part.spots:
        spot['side'], spot['stop'] = 0, ends.index(spot['end'])


def _grounds(electric, owners, layout, out=()):
    """[(part, whether its coil)]: the one place in every circuit that counts as 0 volts, the minus of what feeds it.

    out: the names of the wires to parts outside. A circuit that only they feed has its 0 volts out there."""
    up = {}

    def root(key):
        up.setdefault(key, key)
        while up[key] != key:
            up[key] = key = up[up[key]]
        return key

    ranks = {'MCU': 0, 'BATTERY': 1, 'GENERATOR': 1}
    best = {}
    for obj in owners:
        for x, y, side, _label in legs(obj):
            # A relay keeps the circuit of its coil apart from the one that it switches
            coil = obj.flow_part.role == 'RELAY' and side in {COIL, BACK}
            up[root((obj.name, coil))] = root(layout.net(x, y))
    for obj in owners:
        role = obj.flow_part.role
        for coil in (False, True) if role == 'RELAY' else (False,):
            group, score = root((obj.name, coil)), ranks.get(role, 2)
            if group not in best or score < best[group][0]:
                best[group] = score, electric[obj.name], coil
    fed = {root((name, False)) for name in out}
    return [row[1:] for group, row in best.items() if row[0] < 2 or group not in fed]


def tie(network, ground, ties):
    """Hold the chosen places at 0 volts. What the breadboard gives to parts outside comes back here."""
    for part, coil in ties:
        node = part.back if part.returns and (coil or part.role != 'RELAY') else part.nodes[0]
        network.branch(node, ground, a=1e-3)


# ---- a development board

def _begin(part):
    part.board = boards.BOARDS[part.obj.flow_bench.board]
    part.brain = brain.make(part.obj, part.board)
    part.wrong = {}         # {pin label: what the program wanted and the pin can't do}
    part.alive, part.seen, part.aim, part.find = 1.0, {}, {}, {}
    part.now = {}           # {pin label: (how, share)} for this step
    part.high = None        # {pin label: whether it is high} at one moment of the pulses
    part.supply, part.want = 9.0, 5.0       # volts at VIN and on the 5 V rail


def decide(part, clock):
    """Ask the brain what the pins do from now on."""
    part.now, part.find = {}, {}
    if part.alive < 0.5:
        if hasattr(part.brain, 'off'):
            part.brain.off(clock)       # without power a program starts over
        return
    if hasattr(part.brain, 'linked'):
        part.brain.linked = set(part.seen)      # the pins with something plugged in
    timed = getattr(part.brain, 'timed', False)     # code can make pulses by itself on any pin
    try:
        does = part.brain.think(clock, lambda pin: part.seen.get(pin, 0.0))
    except Exception as err:       # code of another add-on must not stop the simulation
        part.brain, does = brain.Broken(f"its program stopped: {err}"), {}
    for label, (how, share) in does.items():
        pin = boards.pin_of(part.obj.flow_bench.board, label)
        if how == 'UP':
            if boards.can(pin, 'U'):
                part.now[label] = how, 0.0
            else:
                part.wrong[label] = 'UP'
        elif how == 'OUT':
            if boards.can(pin, 'D'):
                part.now[label] = how, share if timed or boards.can(pin, 'P') else float(share >= 0.5)
            else:
                part.wrong[label] = 'OUT'


def pulses(part):
    """{pin label: share of the time} of the pins that give pulses."""
    return {label: share for label, (how, share) in part.now.items() if how == 'OUT' and 0 < share < 1}


def _level(part, label, share, phase):
    """Where a pulsing pin is now, from 0 to 1."""
    if part.high is not None:
        return float(part.high[label])
    if phase is not None:
        return float((phase * part.board.pwm + share / 2) % 1.0 < share)
    return part.aim.get(label, share)


def stand(part, phase=None):
    """All that build() depends on, apart from settings."""
    return part.supply, part.want, *((label, how, _level(part, label, share, phase) if how == 'OUT' and 0 < share < 1 else share)
                                     for label, (how, share) in part.now.items())


def build(network, part, phase=None):
    """The power and the pins of a board as branches. V5, V3 and GND are its rails."""
    board, s = part.board, part.obj.flow_bench
    used = sorted({spot['side'] for spot in part.spots})
    pins = {side: board.pins[side - PIN] for side in used}
    v5, v3, gnd = network.node(), network.node(), part.back
    vin = network.node() if any(p.rail == 'VIN' for p in pins.values()) else None
    rails = {'V5': v5, 'V3': v3, 'GND': gnd, 'VIN': vin}
    part.nodes = [v5, v3]
    part.usb = network.branch(gnd, v5, a=0.2, offset=-5.0, most=board.usb_amps if s.usb else 0.0, least=0)
    part.main = part.usb
    part.regulator = None
    if vin is not None:
        part.regulator = network.branch(vin, v5, a=0.1, offset=max(part.supply - 5.05, 1.0), least=0, most=1.0)
        network.branch(vin, gnd, a=1e6)
    part.third = network.branch(v5, v3, a=0.1, offset=max(part.want - 3.3, 0.25), least=0,
                                most=board.regulator3 + (board.draw if board.rail == 'V3' else 0.0))
    logic = rails[board.rail]
    network.branch(logic, gnd, a=board.logic / board.draw)
    network.branch(v3 if logic == v5 else v5, gnd, a=1e6)
    part.pin_rows, where = {}, {}
    for side, pin in pins.items():
        if pin.rail:
            where[side] = rails[pin.rail]
            continue
        node = where[side] = network.node()
        network.branch(node, gnd, a=LISTEN_OHMS)
        how, share = part.now.get(pin.label, ('IN', 0.0))
        up = down = None
        if how == 'UP':
            up = network.branch(logic, node, a=PULL_OHMS)
        elif how == 'OUT':
            if 0 < share < 1:
                share = _level(part, pin.label, share, phase)
            level = share
            # Between its two states it is a voltage that carries the same current on average as the pulses do
            if level >= 1:
                up = network.branch(logic, node, a=PIN_OHMS)
            elif level <= 0:
                down = network.branch(node, gnd, a=PIN_OHMS)
            else:
                down = network.branch(node, gnd, a=PIN_OHMS, offset=level * board.logic)
        else:       # as many branches in every state, because a program can change it at any time
            network.branch(node, gnd, a=1e9)
        part.pin_rows[pin.label] = node, up, down
    for spot in part.spots:
        spot['node'] = where[spot['side']]
    part.vin_node, part.rails = vin, rails


def given(rows, q, label):
    """Amps that a pin gives. Below 0 it takes them in. rows: part.pin_rows of the network that q belongs to."""
    _node, up, down = rows.get(label, (0, None, None))
    return float(q[up]) if up is not None else -float(q[down]) if down is not None else 0.0


def relink(part, head, q):
    """Bring what the regulators drop in line with what they get. Returns the relative change."""
    change = 0.0
    for key, node in (('supply', part.vin_node), ('want', part.rails['V5'])):
        if node is None:
            continue
        now, old = max(float(head[node] - head[part.back]), 0.0), getattr(part, key)
        setattr(part, key, now)
        change = max(change, abs(now - old) / max(now, old, 1.0))
    return change


def seek(part, head, q, moments):
    """Move the average of each pulsing pin to where it carries what its pulses carry. Returns the change.

    moments: [(share of the time, network, potentials, flows)].
    """
    worst = 0.0
    for label, share in pulses(part).items():
        if label not in part.pin_rows:
            continue
        want = sum(k * given(net.pin_rows[part], flows, label) for k, net, _head, flows in moments)
        now, level = given(part.pin_rows, q, label), part.aim.get(label, share)
        find = part.find.setdefault(label, dict(low=0.0, high=1.0, last=None))
        off = now - want
        if abs(off) < 1e-3 * max(abs(want), abs(now), 1e-4):
            continue
        worst = max(worst, abs(off) / max(abs(want), abs(now), 1e-4))
        find['high' if off > 0 else 'low'] = level
        better = (find['low'] + find['high']) / 2
        if find['last']:
            before, gone = find['last']
            if abs(off - gone) > 1e-12:
                guess = level - off * (level - before) / (off - gone)
                if find['low'] < guess < find['high']:
                    better = guess
        find['last'] = level, off
        if find['high'] - find['low'] < 1e-7:       # what it is after moved on, so look around again
            part.find[label] = dict(low=max(level - 0.05, 0.0), high=min(level + 0.05, 1.0), last=None)
        part.aim = {**part.aim, label: min(max(better, 1e-6), 1 - 1e-6)}
    return worst


def beat(part):
    """(pulses a second, [shares of the time]) of a part that makes pulses, or None."""
    if part.role == 'MCU' and pulses(part):
        return part.board.pwm, sorted(set(pulses(part).values()))
    if part.role == 'PWM' and not part.off and 0 < part.share < 1:
        return part.obj.flow_part.khz * 1000, [part.obj.flow_part.duty / 100]
    return None


def mind(part):
    """What a board knows and does at a moment, to keep it with a result."""
    return {key: getattr(part, key) for key in ('alive', 'seen', 'aim', 'now')}


def remember(part, head):
    """Keep what the pins read, for the next decision, and whether the board has enough power to run."""
    back, board = head[part.back], part.board
    part.seen = {label: float(head[row[0]] - back) for label, row in part.pin_rows.items()}
    volts = float(head[part.rails[board.rail]] - back)
    part.alive = float(volts > (0.8 if part.alive >= 0.5 else 0.9) * board.logic)
