# SPDX-License-Identifier: GPL-3.0-or-later
"""Ready-made circuits for the breadboard."""
from . import bench, bench_make, boards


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


PLANS = {
    'BLINK': ("Blinking Light", "An Uno turns an LED on and off", blink),
    'BUTTON': ("Button and Light", "Press the button to light the LED", button),
    'DIMMER': ("Knob Dims a Light", "PWM follows the knob", dimmer),
    'NIGHT': ("Night Light", "An LED that turns on in the dark", night),
    'MOTOR': ("Motor with a MOSFET", "Batteries feed the motor, a pin only steers it", motor),
    'FADE': ("Fading Light, ESP32", "A small board on the breadboard itself", fade),
}


def build(scene, key):
    """Add a ready-made circuit below everything that is on the bench. Returns its objects."""
    low = min((o.flow_bench.y for o in bench.items(scene)), default=None)
    return PLANS[key][2](scene, 0, 0 if low is None else low - 30).made
