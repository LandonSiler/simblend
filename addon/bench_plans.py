# SPDX-License-Identifier: GPL-3.0-or-later
"""Ready-made circuits for the breadboard."""
from . import bench, bench_make, boards, brain


class Plan:
    """Puts things on the bench, with the lower left hole of the breadboard at x, y."""

    def __init__(self, scene, x, y):
        self.scene, self.x, self.y, self.made = scene, x, y, []
        self.add('BOARD', 0, 0)

    def add(self, kind, x, y, x2=None, y2=None, **more):
        if x2 is not None:
            x2, y2 = x2 + self.x, y2 + self.y
        self.made.append(bench_make.add(self.scene, kind, x + self.x, y + self.y, x2, y2, **more))
        return self.made[-1]

    def controller(self, board, x, y):
        self.board = self.add('CONTROLLER', x, y, board=board)
        self.pins = {p.label: (p.x + x, p.y + y) for p in boards.BOARDS[board].pins}
        return self.board

    def wire(self, a, b, tint='RED'):
        """a and b are places, or labels of pins."""
        a, b = (self.pins[p] if isinstance(p, str) else p for p in (a, b))
        return self.add('WIRE', *a, *b, tint=tint)

    def rule(self, pin, mode, **settings):
        row = bench_make.rule(self.board, pin, True)
        for key, value in {'mode': mode, **settings}.items():
            setattr(row, key, value)

    def light(self, pin, color='RED', ohms=220.0):
        """An LED with its resistor on a pin of an Uno."""
        self.wire(pin, (7, 14), 'GREEN')
        self.add('RESISTOR', 7, 12, 11, 12, resistance=ohms)
        self.add('LED', 11, 13, 13, 13, led_color=color)
        self.wire((13, 14), (13, 16), 'BLACK')
        self.wire('GND', (1, 16), 'BLACK')

    def power(self):
        """5 V and ground on the lower rails."""
        self.wire('5V', (2, 1), 'RED')
        self.wire('GND.2', (1, 0), 'BLACK')


def empty(scene, x, y):
    """A breadboard with an Uno to its left."""
    plan = Plan(scene, x, y)
    plan.controller('UNO', -31, -2)
    return plan


def blink(scene, x, y):
    plan = empty(scene, x, y)
    plan.light('13')
    plan.rule('13', 'BLINK', seconds=1.0)
    return plan


def button(scene, x, y):
    plan = empty(scene, x, y)
    plan.light('13', 'BLUE', 100.0)
    plan.add('BUTTON', 20, 7)
    plan.wire('2', (20, 14), 'YELLOW')
    plan.wire((22, 14), (22, 16), 'BLACK')
    plan.rule('2', 'PULLUP')
    plan.rule('13', 'RULE', source='2', when='BELOW', volts=2.5)
    return plan


def dimmer(scene, x, y):
    plan = empty(scene, x, y)
    plan.light('9', 'WHITE', 100.0)
    plan.power()
    plan.add('POT', 16, 6, position=50.0)
    plan.wire((16, 3), (16, 1), 'RED')
    plan.wire('A0', (18, 3), 'YELLOW')
    plan.wire((20, 3), (20, 0), 'BLACK')
    plan.rule('9', 'FOLLOW', source='A0')
    return plan


def night(scene, x, y):
    plan = empty(scene, x, y)
    plan.light('13', 'YELLOW', 150.0)
    plan.power()
    plan.add('LIGHT', 20, 4)
    plan.wire((20, 3), (20, 1), 'RED')
    plan.wire('A0', (21, 3), 'YELLOW')
    plan.wire((22, 3), (22, 0), 'BLACK')
    plan.rule('13', 'RULE', source='A0', when='BELOW', volts=1.0)
    return plan


def motor(scene, x, y):
    plan = empty(scene, x, y)
    plan.wire('GND.2', (1, 0), 'BLACK')
    plan.add('FOURAA', 84, -2)
    plan.wire((84, -2), (59, 1), 'RED')
    plan.wire((86, -2), (59, 0), 'BLACK')
    plan.add('MOTOR', 67, 5)
    plan.add('MOSFET', 8, 7)
    plan.wire('9', (8, 5), 'GREEN')
    plan.add('RESISTOR', 8, 4, 13, 4, resistance=10000.0)
    plan.wire((13, 3), (13, 0), 'BLACK')
    plan.wire((10, 3), (10, 0), 'BLACK')
    plan.add('DIODE', 9, 5, 15, 5)
    plan.wire((15, 3), (15, 1), 'RED')
    plan.wire((9, 6), (70, 5), 'BLUE')
    plan.wire((56, 1), (67, 5), 'RED')
    plan.rule('9', 'PWM', duty=60.0)
    return plan


def fade(scene, x, y):
    plan = Plan(scene, x, y)
    plan.controller('ESP32', 2, 4)
    plan.wire((plan.pins['D4'][0], 3), (30, 3), 'GREEN')
    plan.add('RESISTOR', 30, 6, 34, 6, resistance=100.0)
    plan.add('LED', 34, 7, 35, 7, led_color='GREEN')
    plan.wire((35, 3), (35, 0), 'BLACK')
    plan.wire((plan.pins['GND.2'][0], 3), (plan.pins['GND.2'][0], 0), 'BLACK')
    plan.rule('D4', 'FADE', seconds=2.0, duty=100.0)
    return plan


def keeper(scene, x, y):
    """The board fills a tank of the Network and stops by itself."""
    import bpy
    import math
    from . import examples
    plan = empty(scene, x, y)
    plan.power()
    base, cursor = bench_make.root(scene), scene.cursor.location.copy()
    c, step = bpy.context, bench.STEP
    scene.cursor.location = base.matrix_world.translation + base.matrix_world.to_3x3() @ cursor.__class__((x * step, (y + 18) * step + 1.9, 0))
    try:
        low = examples.box(c, "Low Tank", 'TANK', (0, 0, 0.4), (1, 1, 0.8), fill=90)
        suction = examples.tube(c, "Suction Pipe", 'PIPE', [(0.48, 0, 0.2), (1.085, 0, 0.2)], 0.035)
        pump = examples.model(c, "Pump", 'PUMP', (1.25, 0, 0.2), (0.36, 0.3, 0.32), psi=12, max_gpm=30, volts=12, powered=True)
        riser = examples.tube(c, "Riser Pipe", 'PIPE', [(1.415, 0, 0.2), (2.1, 0, 0.2), (2.1, 0, 1.68), (2.78, 0, 1.68)], 0.035)
        high = examples.box(c, "High Tank", 'TANK', (3, 0, 1.5), (0.5, 0.5, 0.5), fill=10)
        down = examples.tube(c, "Down Pipe", 'PIPE', [(3, 0, 1.27), (3, 0, 0.906)], 0.03)
        valve = examples.model(c, "Valve", 'VALVE', (3, 0, 0.8), (0.25, 0.15, 0.25), (0, math.pi / 2, 0), opened=0)
        outlet = examples.tube(c, "Outlet Pipe", 'PIPE', [(3, 0, 0.694), (3, 0, 0.396)], 0.03)
        drain = examples.model(c, "Drain", 'DRAIN', (3, 0, 0.32), (0.19, 0.18, 0.18), (0, math.pi / 2, 0), opening=40)
        battery = examples.model(c, "Pump Battery", 'BATTERY', (0.0, -1.0, 0.18), (0.36, 0.28, 0.28), volts=12, technology='LFP', fill=90)
        relay = examples.model(c, "Pump Relay", 'RELAY', (0.75, -1.0, 0.18), (0.26, 0.2, 0.2), coil_volts=5, coil_watts=0.1, rating=30)
        feed = examples.tube(c, "Battery Cable", 'CABLE', [(0.17, -1.0, 0.18), (0.63, -1.0, 0.18)], 0.022, diameter=4)
        out = examples.tube(c, "Pump Cable", 'CABLE', [(0.87, -1.0, 0.18), (1.25, -1.0, 0.18), (1.25, -0.14, 0.18)], 0.022, diameter=4)
    finally:
        scene.cursor.location = cursor
    plan.made += [low, suction, pump, riser, high, down, valve, outlet, drain, battery, relay, feed, out]
    for one, end, two, other in ((feed, 'AUTO', battery, 'AUTO'), (feed, 'AUTO', relay, 'IN'), (out, 'AUTO', relay, 'OUT'), (out, 'AUTO', pump, 'AUTO')):
        link = one.flow_part.links.add()
        link.target, link.end, link.target_end = two, end, other
    lead = plan.add('TERMINAL', 10, 14, tint='ORANGE', name="To Pump Relay")
    lead.flow_bench.out = relay
    plan.wire('7', (10, 13), 'ORANGE')
    plan.add('LEVEL', 20, 4, watch=high)
    plan.wire((20, 3), (20, 1), 'RED')
    plan.wire('A0', (21, 3), 'YELLOW')
    plan.wire((22, 3), (22, 0), 'BLACK')
    plan.rule('7', 'RULE', source='A0', when='BELOW', volts=2.9)
    if not scene.flow_net.is_property_set("time_scale"):
        scene.flow_net.time_scale = 5
    return plan


PLANS = {
    'BLINK': ("Blinking Light", "An Uno turns an LED on and off", blink),
    'BUTTON': ("Button and Light", "Press the button to light the LED", button),
    'DIMMER': ("LED Dimmer", "PWM follows a potentiometer", dimmer),
    'NIGHT': ("Night Light", "An LED that turns on in the dark", night),
    'MOTOR': ("Motor with a MOSFET", "Batteries power the motor, a pin controls it", motor),
    'KEEPER': ("Tank Keeper, with 3D Parts", "The Uno fills a tank with a pump and stops at 60%", keeper),
    'FADE': ("Fading Light, ESP32", "A small board on the breadboard itself", fade),
}


def build(scene, key):
    """Add a ready-made circuit below everything that is on the bench. Returns its objects."""
    low = min((o.flow_bench.y for o in bench.items(scene)), default=None)
    made = PLANS[key][2](scene, 0, 0 if low is None else low - 30).made
    brain.adopt(made)
    return made
