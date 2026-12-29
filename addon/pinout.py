# SPDX-License-Identifier: GPL-3.0-or-later
"""Pinout diagrams: which leg is which, and which way around a part goes. Used by the Parts Guide and the breadboard.

The legs are in the order that bench.KINDS has them, from left to right, unless a diagram says otherwise.
"""
import math

from . import bench, boards, guide_text

RED, DARK, BLUE, GREEN, GRAY = (0.9, 0.2, 0.18), (0.16, 0.22, 0.32), (0.1, 0.5, 0.95), (0.05, 0.62, 0.42), (0.5, 0.58, 0.67)
AMBER, VIOLET = (0.95, 0.55, 0.05), (0.56, 0.36, 0.9)
WHITE, INK, SOFT = (1.0, 1.0, 1.0), (0.1, 0.19, 0.3), (0.4, 0.5, 0.61)

# {page: (shape, which way you look at it, ((mark, what it is, color), ...), what to watch)}
PINS = {
    'RESISTOR': ('AXIAL', "No polarity, either orientation works", (("1", "Either lead", GRAY), ("2", "Either lead", GRAY)), "The color bands give the resistance, not a polarity"),
    'INDUCTOR': ('COIL', "No polarity, either orientation works", (("1", "Either lead", GRAY), ("2", "Either lead", GRAY)), ""),
    'FUSE': ('FUSE', "No polarity, either orientation works", (("1", "Either lead", GRAY), ("2", "Either lead", GRAY)), ""),
    'DIODE': ('DIODE', "The band marks the cathode", (("A", "Anode, positive side", RED), ("K", "Cathode, at the band", DARK)),
              "Current flows from anode to cathode only"),
    'LED': ('LED', "Side view", (("+", "Anode (positive), the long lead", RED), ("-", "Cathode (negative), the short lead", DARK)),
            "Leads trimmed? The flat edge of the rim marks the cathode"),
    'CAPACITOR': ('CAN', "Side view", (("+", "Positive, the long lead", RED), ("-", "Negative, at the stripe", DARK)),
                  "Reversed polarity can make it burst. Ceramic capacitors are not polarized"),
    'BUZZER': ('BUZZER', "Side view", (("+", "Positive, the long lead", RED), ("-", "Negative, to ground", DARK)), "The top is usually marked with a + sign"),
    'BULB': ('BULB', "No polarity, either orientation works", (("1", "Either contact", GRAY), ("2", "Either contact", GRAY)), ""),
    'MOTOR': ('MOTOR', "Reversible", (("+", "Positive terminal", RED), ("-", "Negative. Reverse the polarity to reverse the rotation", DARK)), ""),
    'POTENTIOMETER': ('KNOB', "Front view", (("+", "End terminal, to the supply", RED), ("Out", "Wiper, the output", BLUE), ("-", "End terminal, to ground", DARK)),
                      "Swap the end terminals to reverse the direction"),
    'NPN': ('TO92', "Flat side facing you", (("C", "Collector, from the load", RED), ("B", "Base, through a resistor", BLUE), ("E", "Emitter, to ground", DARK)),
            "This is a BC547. A 2N3904 has E on the left and C on the right"),
    'MOSFET': ('TO220', "Marking facing you, tab at the back", (("G", "Gate, the control input", BLUE), ("D", "Drain, from the load", RED), ("S", "Source, to ground", DARK)),
               "This is an IRLZ44N. Its metal tab is connected to the drain"),
    'PUSHBUTTON': ('BUTTON', "Top view", (("1", "Contact 1, both leads connected", BLUE), ("2", "Contact 2, both leads connected", AMBER)),
                   "Pressing it connects 1 to 2. Place it across the center channel"),
    'RELAY': ('RELAY', "On this breadboard, top view", (("Coil", "Coil, 5 V and ground, no polarity", BLUE), ("COM", "Common, connects to NO when energized", RED),
                                                        ("NO", "Normally open contact", GREEN)),
              "The real SRD-05VDC-SL-C has COM between both coil legs, and NO and NC at the other end. Its case shows which is which"),
    'TMP36': ('TO92', "Flat side facing you", (("+", "VCC, 2.7 to 5.5 V", RED), ("Out", "Analog output", BLUE), ("-", "Ground", DARK)),
              "Reversed polarity overheats it"),
    'LDR': ('MODULE', "On this breadboard", (("+", "VCC, 3.3 or 5 V", RED), ("Out", "Analog output", BLUE), ("-", "Ground", DARK)),
            "A bare GL5528 photoresistor has two leads and no polarity"),
    'SHARP': ('EYES', "On this breadboard", (("+", "VCC, 5 V", RED), ("Out", "Analog output", BLUE), ("-", "Ground", DARK)),
              "The connector of the real one has another order: 1 output, 2 ground, 3 VCC"),
    'PIR': ('DOME', "Pins down, lens facing you", (("+", "VCC, 5 to 20 V", RED), ("Out", "Digital output, 3.3 V on motion", BLUE), ("-", "GND", DARK)),
            "Pinouts differ between manufacturers. Follow the silkscreen"),
    'SOIL': ('PROBE', "On this breadboard", (("+", "VCC, 3.3 to 5.5 V", RED), ("Out", "AOUT, analog output", BLUE), ("-", "GND", DARK)),
             "The connector of a real one can be ordered differently. Follow the silkscreen"),
    'LEVEL': ('MODULE', "On this breadboard", (("+", "VCC, 3.3 to 5.5 V", RED), ("Out", "Signal, analog output", BLUE), ("-", "GND", DARK)),
              "The connector of the real one starts with GND. Follow the silkscreen"),
    'FLOW': ('MODULE', "On this breadboard", (("+", "VCC, the red wire", RED), ("Out", "Signal, the green wire", BLUE), ("-", "Ground, the black wire", DARK)),
             "The connector of the real one has the signal first"),
    'PRESSURE': ('MODULE', "On this breadboard", (("+", "VCC, 5 V, the red wire", RED), ("Out", "Signal, the yellow wire", BLUE), ("-", "Ground, the black wire", DARK)),
                 "The connector of the real one has the signal first"),
    'PH': ('MODULE', "On this breadboard", (("+", "VCC, 3.3 to 5.5 V", RED), ("Out", "Marked A, analog output", BLUE), ("-", "GND", DARK)),
           "The connector of the real one starts with GND. The probe goes on the BNC socket"),
    'PROBE': ('MODULE', "On this breadboard", (("+", "VCC, 4 to 30 V", RED), ("Out", "Analog output, 10 mV per °C", BLUE), ("-", "GND", DARK)),
           "The bare LM35 has the same order, seen from its flat side"),
    'SALT': ('MODULE', "On this breadboard", (("+", "VCC, 3.0 to 5.0 V", RED), ("Out", "Marked A, analog output", BLUE), ("-", "GND", DARK)),
           "The connector of the real one starts with GND. The probe goes on the BNC socket"),
    'TERMINAL': ('SCREW', "Side view", (("1", "Connected to the screw terminal", GREEN),), "Loosen the screw, insert 5 mm of stripped wire, tighten"),
    'BENCHSUPPLY': ('POSTS', "Binding posts", (("+", "Positive terminal, red", RED), ("-", "Negative terminal, black, to common ground", DARK)), ""),
    'BLOCK9V': ('SNAPS', "Top view", (("+", "Positive, the small round snap", RED), ("-", "Negative, the larger hexagonal snap", DARK)), ""),
    'FOURAA': ('CELLS', "Four cells in series", (("+", "Positive lead, red", RED), ("-", "Negative lead, black", DARK)), "The flat negative end of each cell faces the spring"),
    'LIPO': ('POUCH', "Two leads", (("+", "Positive lead, red", RED), ("-", "Negative lead, black", DARK)), "Connector polarity is not standardized. Verify it before you connect"),
    'BREADBOARD': ('BOARD', "Internal connections", (("+", "Positive power rail", RED), ("-", "Ground rail", BLUE),
                                                                 ("a-e", "Terminal strip, one per column", GREEN), ("f-j", "Terminal strip, separate from a-e", GREEN)), ""),
}
SHOWS = {'TRANSISTOR': ('NPN', 'MOSFET')}        # pages that show the diagrams of others


def rows(page):
    """The diagrams that a page shows."""
    if page in boards.BOARDS or page in PINS:
        return (page,)
    return SHOWS.get(page, ())


def of(kind, board=''):
    """The diagram of something on the breadboard, or None."""
    page = guide_text.page_of(kind, board)
    return page if rows(page) else None


def marks(kind):
    """[(mark, color)] of the legs of something on the breadboard, in the order of bench.KINDS."""
    page = guide_text.page_of(kind)
    if page not in PINS:
        return []
    found = {row[0]: row[2] for row in PINS[page][2]}
    if kind == 'RELAY':
        return [("Coil", BLUE), ("Coil", BLUE), ("COM", RED), ("NO", GREEN)]
    if kind == 'BUTTON':
        return [(leg.label, found[leg.label]) for leg in bench.KINDS[kind].legs]
    return [(row[0], row[2]) for row in PINS[page][2]]


# ---- drawing

class _Box:
    """Draws in a box that is 160 wide and 100 high."""

    def __init__(self, pen, x0, y0, x1, y1, ui):
        self.pen, self.ui = pen, ui
        self.k = min((x1 - x0) / 160, (y1 - y0) / 100)
        self.x, self.y = (x0 + x1) / 2 - 80 * self.k, (y0 + y1) / 2 - 50 * self.k
        self.tags = []

    def at(self, x, y):
        return self.x + x * self.k, self.y + y * self.k

    def box(self, x0, y0, x1, y1, color, r=0.0, edge=None):
        self.pen.box(*self.at(x0, y0), *self.at(x1, y1), (*color, 1), r * self.k, (*edge, 1) if edge else None)

    def circle(self, x, y, r, color, count=28):
        self.pen.circle(*self.at(x, y), r * self.k, (*color, 1), count)

    def fan(self, points, color):
        self.pen.fan([self.at(*p) for p in points], (*color, 1))

    def line(self, points, color, thick=0.0):
        if thick:
            for a, b in zip(points, points[1:]):
                (ax, ay), (bx, by) = self.at(*a), self.at(*b)
                far = math.hypot(bx - ax, by - ay) or 1.0
                dx, dy = (by - ay) / far * thick * self.k / 2, -(bx - ax) / far * thick * self.k / 2
                self.pen.fan([(ax + dx, ay + dy), (bx + dx, by + dy), (bx - dx, by - dy), (ax - dx, ay - dy)], (*color, 1))
        else:
            self.pen.line([self.at(*p) for p in points], (*color, 1))

    def leg(self, x, y0, y1, thick=3.0):
        self.line([(x, y0), (x, y1)], (0.62, 0.67, 0.73), thick)

    def print(self, x, y, text, color=WHITE, size=8.0):
        size *= self.k
        px, py = self.at(x, y)
        self.pen.text(px - self.pen.wide(text, size, 0, True) / 2, py - size * 0.36, text, size, (*color, 1), True)

    def tag(self, x, y, k):
        """The mark of leg k sits here."""
        self.tags.append((x, y, k))


METAL, CASE, SHINE, EDGE = (0.62, 0.67, 0.73), (0.2, 0.24, 0.31), (0.36, 0.41, 0.5), (0.45, 0.6, 0.72)


def _three(d, y0, y1=22, gap=26):
    for k in range(3):
        x = 80 + (k - 1) * gap
        d.leg(x, y1, y0)
        d.tag(x, 12, k)


def _axial(d):
    d.line([(24, 60), (136, 60)], METAL, 3)
    for x, k in ((24, 0), (136, 1)):
        d.line([(x, 60), (x, 26)], METAL, 3)
        d.tag(x, 14, k)


def _shape(d, shape):
    if shape == 'AXIAL':
        _axial(d)
        d.box(50, 48, 110, 72, (0.88, 0.78, 0.6), 6)
        for x, color in ((58, (0.85, 0.15, 0.12)), (69, (0.85, 0.15, 0.12)), (80, (0.45, 0.27, 0.12)), (98, (0.8, 0.62, 0.15))):
            d.box(x, 48, x + 5, 72, color)
    elif shape == 'COIL':
        _axial(d)
        d.box(48, 50, 112, 70, (0.3, 0.33, 0.38), 4)
        for x in range(52, 110, 7):
            d.box(x, 46, x + 4, 74, (0.85, 0.5, 0.25), 2)
    elif shape == 'FUSE':
        _axial(d)
        d.box(46, 49, 114, 71, (0.86, 0.93, 0.97), 4, EDGE)
        d.line([(58, 60), (102, 60)], (0.5, 0.55, 0.6), 1.5)
        d.box(44, 47, 58, 73, METAL, 2)
        d.box(102, 47, 116, 73, METAL, 2)
    elif shape == 'DIODE':
        _axial(d)
        d.box(52, 48, 108, 72, CASE, 3)
        d.box(94, 48, 101, 72, (0.88, 0.9, 0.93))
        d.fan([(62, 53), (62, 67), (76, 60)], SHINE)
        d.line([(76, 53), (76, 67)], SHINE, 2)
    elif shape == 'LED':
        d.leg(70, 52, 22)
        d.leg(92, 52, 32)
        d.box(60, 58, 100, 84, (1.0, 0.42, 0.38), 0)
        d.circle(80, 80, 20, (1.0, 0.42, 0.38))
        d.circle(73, 84, 5, (1.0, 0.75, 0.72))
        d.box(54, 51, 101, 59, (0.93, 0.32, 0.29), 1)
        d.line([(101, 48), (101, 66)], INK, 1.5)
        d.print(124, 57, "flat side", SOFT, 8.5)
        d.tag(70, 12, 0)
        d.tag(92, 22, 1)
    elif shape == 'CAN':
        d.leg(70, 40, 22)
        d.leg(90, 40, 31)
        d.box(56, 38, 104, 94, (0.2, 0.3, 0.55), 4)
        d.box(88, 38, 100, 94, (0.8, 0.86, 0.93))
        for y in (50, 66, 82):
            d.box(91, y - 1.2, 97, y + 1.2, DARK)
        d.tag(70, 12, 0)
        d.tag(94, 21, 1)
    elif shape == 'BUZZER':
        d.leg(66, 46, 22)
        d.leg(94, 46, 30)
        d.box(46, 44, 114, 84, CASE, 5)
        d.box(46, 78, 114, 90, SHINE, 5)
        d.print(60, 64, "+", WHITE, 14)
        d.circle(80, 84, 3.5, (0.1, 0.12, 0.16))
        d.tag(66, 12, 0)
        d.tag(94, 20, 1)
    elif shape == 'BULB':
        d.leg(70, 40, 22)
        d.leg(90, 40, 22)
        d.circle(80, 72, 22, (1.0, 0.93, 0.68))
        d.box(68, 38, 92, 56, METAL, 2)
        d.line([(74, 56), (74, 74), (78, 80), (82, 74), (86, 80), (86, 56)], AMBER, 1.5)
        d.tag(70, 12, 0)
        d.tag(90, 12, 1)
    elif shape == 'MOTOR':
        d.leg(62, 44, 22)
        d.leg(98, 44, 22)
        d.box(48, 42, 112, 82, METAL, 14)
        d.box(56, 48, 104, 54, (0.78, 0.82, 0.87), 3)
        d.box(74, 82, 86, 88, SHINE)
        d.line([(80, 88), (80, 98)], METAL, 4)
        d.tag(62, 12, 0)
        d.tag(98, 12, 1)
    elif shape == 'KNOB':
        _three(d, 44)
        d.box(42, 42, 118, 92, (0.2, 0.42, 0.75), 5)
        d.circle(80, 68, 20, CASE)
        d.line([(80, 68), (80, 86)], WHITE, 3)
    elif shape == 'TO92':
        _three(d, 48, gap=24)
        d.box(48, 46, 112, 90, CASE, 3)
        d.box(48, 84, 112, 92, SHINE, 3)
        d.print(80, 65, "flat side", WHITE, 9)
    elif shape == 'TO220':
        _three(d, 42, gap=24)
        d.box(50, 66, 110, 98, METAL, 2)
        d.circle(80, 87, 5.5, (0.93, 0.96, 0.98))
        d.box(50, 38, 110, 76, CASE, 2)
        d.print(80, 57, "print", WHITE, 9)
    elif shape == 'BUTTON':
        for x, k, color in ((60, 0, BLUE), (100, 1, AMBER)):
            d.line([(x, 14), (x, 86)], color, 4)
            for y in (14, 86):
                d.tag(x, y, k)
        d.box(48, 26, 112, 74, CASE, 5)
        for x, color in ((60, BLUE), (100, AMBER)):
            d.line([(x, 28), (x, 72)], color, 2)
        d.circle(80, 50, 13, (0.86, 0.24, 0.2))
    elif shape == 'RELAY':
        d.box(30, 20, 130, 80, (0.16, 0.42, 0.78), 5)
        for x, y, k in ((44, 30, 0), (44, 70, 0), (116, 30, 1), (116, 70, 2)):
            d.tag(x, y, k)
        d.line([(44, 40), (44, 60)], WHITE, 1.5)
        d.box(38, 45, 50, 55, (0.8, 0.88, 0.97), 1)
        d.line([(116, 38), (116, 45), (104, 60)], WHITE, 1.5)
        d.line([(116, 62), (116, 56)], WHITE, 1.5)
        d.print(78, 50, "RELAY", (0.75, 0.86, 1.0), 9)
    elif shape in {'MODULE', 'EYES', 'DOME'}:
        _three(d, 40)
        d.box(40, 36, 120, 96, (0.1, 0.5, 0.36), 4)
        if shape == 'MODULE':
            d.circle(80, 68, 17, (0.93, 0.83, 0.62))
            d.line([(68, 60), (92, 60), (92, 66), (68, 66), (68, 72), (92, 72), (92, 78), (70, 78)], (0.82, 0.25, 0.15), 2)
        elif shape == 'EYES':
            d.box(34, 50, 126, 88, CASE, 5)
            for x in (56, 104):
                d.circle(x, 69, 13, (0.45, 0.16, 0.25))
                d.circle(x - 4, 73, 3.5, (0.8, 0.5, 0.6))
        else:
            d.circle(80, 68, 25, (0.93, 0.95, 0.98))
            for r in (18, 11):
                d.line([(80 + r * math.cos(a / 12 * math.pi), 68 + r * math.sin(a / 12 * math.pi)) for a in range(25)], (0.7, 0.78, 0.85))
    elif shape == 'PROBE':
        _three(d, 42, gap=22)
        d.box(52, 38, 108, 64, (0.12, 0.15, 0.2), 3)
        d.fan([(58, 64), (102, 64), (102, 90), (80, 99), (58, 90)], (0.12, 0.15, 0.2))
        d.box(66, 66, 94, 88, (0.24, 0.3, 0.38), 2)
        d.print(80, 77, "in soil", WHITE, 7)
    elif shape == 'SCREW':
        d.leg(80, 22, 40)
        d.box(58, 38, 102, 88, (0.12, 0.55, 0.32), 4)
        d.circle(80, 88, 11, METAL)
        d.line([(73, 88), (87, 88)], CASE, 2.5)
        d.box(92, 50, 104, 66, CASE, 2)
        d.line([(100, 58), (146, 58)], RED, 6)
        d.tag(80, 12, 0)
    elif shape == 'POSTS':
        d.box(34, 26, 126, 96, (0.82, 0.86, 0.91), 5)
        d.box(46, 62, 114, 88, (0.12, 0.3, 0.26), 3)
        d.print(80, 75, "5.0 V", (0.4, 1.0, 0.7), 14)
        for x, color, k in ((62, RED, 0), (98, DARK, 1)):
            d.circle(x, 44, 9, color)
            d.tag(x, 14, k)
            d.line([(x, 36), (x, 22)], color, 2.5)
    elif shape == 'SNAPS':
        d.box(24, 30, 136, 90, CASE, 8)
        d.circle(54, 60, 12, METAL)
        d.circle(54, 60, 7, (0.85, 0.88, 0.92))
        d.circle(106, 60, 17, METAL, 6)
        d.circle(106, 60, 9, CASE)
        d.tag(54, 14, 0)
        d.tag(106, 14, 1)
    elif shape == 'CELLS':
        d.box(26, 28, 134, 98, (0.2, 0.24, 0.31), 4)
        for k in range(4):
            y = 32 + k * 16
            d.box(34, y, 122, y + 13, (0.9, 0.72, 0.3) if k % 2 else (0.3, 0.45, 0.7), 3)
            x = 34 if k % 2 else 122
            d.box(x - 3, y + 4, x + 3, y + 9, METAL)
            d.print(44 if k % 2 else 112, y + 6.5, "+", WHITE, 10)
        for x, color, k in ((62, RED, 0), (98, DARK, 1)):
            d.line([(x, 28), (x, 20)], color, 2.5)
            d.tag(x, 12, k)
    elif shape == 'POUCH':
        d.box(36, 36, 124, 98, (0.8, 0.84, 0.89), 5, EDGE)
        d.box(36, 36, 124, 46, (0.95, 0.75, 0.3), 2)
        d.print(80, 70, "3.7 V", INK, 13)
        for x, color, k in ((66, RED, 0), (94, DARK, 1)):
            d.line([(x, 36), (x, 20)], color, 2.5)
            d.tag(x, 12, k)
    elif shape == 'BOARD':
        d.box(6, 4, 154, 98, (0.97, 0.98, 1.0), 4, EDGE)
        for y, color, k in ((90, RED, 0), (82, BLUE, 1)):
            d.box(26, y - 2.8, 148, y + 2.8, tuple(c + (1 - c) * 0.6 for c in color), 2.8)
            d.tag(15, y, k)
        for base, k in ((52, 3), (18, 2)):
            for x in range(30, 148, 10):
                d.box(x - 3, base - 11, x + 3, base + 17, (0.62, 0.9, 0.78), 3)
            d.tag(15, base + 3, k)
        for x in range(30, 148, 10):
            for y in (90, 82, 66, 60, 54, 48, 42, 32, 26, 20, 14, 8):
                d.circle(x, y, 1.3, DARK, 6)
        d.box(26, 35, 148, 38, (0.85, 0.89, 0.93))


def _tag(pen, x, y, text, color, size):
    """A small round mark."""
    wide = max(pen.wide(text, size, 0, True) + size * 0.9, size * 1.6)
    pen.box(x - wide / 2, y - size * 0.8, x + wide / 2, y + size * 0.8, (*color, 1), size * 0.8, (*WHITE, 0.9))
    pen.text(x - pen.wide(text, size, 0, True) / 2, y - size * 0.36, text, size, (*WHITE, 1), True)


def _tone(pin):
    """(color, group) of a pin of a development board."""
    if pin.rail == 'GND':
        return DARK
    if pin.rail:
        return RED
    if pin.gpio is None:
        return GRAY
    if 'S' in pin.caps:
        return AMBER
    if 'A' in pin.caps:
        return GREEN
    return VIOLET if 'P' in pin.caps else BLUE


KEYS = ((RED, "power"), (DARK, "ground"), (GREEN, "measures volts"), (VIOLET, "PWM"), (BLUE, "on and off"), (AMBER, "used at the start"),
        (GRAY, "leave alone"))


def _edges(board):
    """The pins in columns: [[pin, ...], ...], from top to bottom with the USB plug at the top."""
    out = {}
    for pin in board.pins:
        out.setdefault(('y', pin.y) if pin.x < 37 else ('x', pin.x), []).append(pin)
    ends = sorted((key, sorted(pins, key=lambda p: p.x)) for key, pins in out.items() if key[0] == 'y')
    side = [sorted(pins, key=lambda p: -p.y) for key, pins in sorted(out.items()) if key[0] == 'x']
    return [ends[0][1], ends[-1][1]], side


def _board_tall(page, ui):
    ends, side = _edges(boards.BOARDS[page])
    rows = max(len(e) for e in ends)
    return ((rows + 2.2) * 15 + (len(side[0]) * 15 + 26 if side else 0)) * ui


def _board(pen, page, x0, y1, x1, ui):
    """A development board stood on end, with the USB plug at the top. Returns how far down it goes."""
    board = boards.BOARDS[page]
    ends, side = _edges(board)
    step, size = 15 * ui, 10 * ui
    middle, half, top = (x0 + x1) / 2, min((x1 - x0) * 0.17, 46 * ui), y1 - 1.6 * step
    rows = max(len(e) for e in ends)
    pen.box(middle - half, top - rows * step - 4 * ui, middle + half, top + 6 * ui, (*((0.05, 0.42, 0.55) if board.logic == 5 else CASE), 1), 5 * ui)
    pen.box(middle - 11 * ui, top - 4 * ui, middle + 11 * ui, top + 14 * ui, (*METAL, 1), 2 * ui)
    pen.text(middle - pen.wide("USB", 8 * ui, 0, True) / 2, top + 2 * ui, "USB", 8 * ui, (*INK, 1), True)
    chip = pen.fit(board.chip, 9 * ui, 2 * half - 26 * ui, 0, True)
    pen.text(middle - pen.wide(chip, 9 * ui, 0, True) / 2, top - rows * step / 2, chip, 9 * ui, (*WHITE, 1), True)

    def row(pin, x, y, right):
        name = pin.label.partition('.')[0]
        tone = _tone(pin)
        pen.circle(x, y, 3.4 * ui, (0.95, 0.85, 0.45, 1), 10)
        wide = max(pen.wide(name, size * 0.92, 0, True) + 10 * ui, 24 * ui)
        a = x + 9 * ui if right else x - 9 * ui - wide
        pen.box(a, y - 6 * ui, a + wide, y + 6 * ui, (*tone, 1), 6 * ui)
        pen.text(a + (wide - pen.wide(name, size * 0.92, 0, True)) / 2, y - 3.3 * ui, name, size * 0.92, (*WHITE, 1), True)
        return a, a + wide

    for pins, right in ((ends[0], False), (ends[1], True)):
        for k, pin in enumerate(pins):
            row(pin, middle + (half - 6 * ui if right else 6 * ui - half), top - (k + 0.5) * step, right)
    y = top - rows * step - 6 * ui
    if side:
        pen.text(middle - pen.wide("Double row at the far end, USB to the left", 9 * ui) / 2, y - 12 * ui, "Double row at the far end, USB to the left", 9 * ui, (*SOFT, 1))
        y -= 18 * ui
        for pins, right in zip(side, (False, True)):
            for k, pin in enumerate(pins):
                row(pin, middle + (6 * ui if right else -6 * ui), y - (k + 0.5) * step, right)
        y -= len(side[0]) * step
    return y


def broad(pen, page, ui):
    """How wide the short diagram of a page has to be for its longest line."""
    return max(pen.wide(text, 10 * ui) for _mark, text, _tone in PINS[page][2]) + 42 * ui


def tall(pen, page, wide, ui, brief=False):
    """How high the diagram of a page is at this width."""
    if page in boards.BOARDS:
        return _board_tall(page, ui) + _keys(pen, 0, 0, wide, ui, False)
    _name, _view, legs, note = PINS[page]
    if brief:
        return 96 * ui + 14 * ui * len(legs)
    lines = sum(len(pen.wrap(text, 11 * ui, wide - 44 * ui)) for _mark, text, _tone in legs)
    return 134 * ui + 15 * ui * lines + 4 * ui * len(legs) + (6 * ui + 15 * ui * len(pen.wrap(note, 11 * ui, wide)) if note else 0)


def _keys(pen, x0, y1, wide, ui, show=True):
    """What the colors of the pins mean."""
    x, y = x0, y1 - 18 * ui
    for tone, text in KEYS:
        need = pen.wide(text, 9.5 * ui) + 24 * ui
        if x + need > x0 + wide and x > x0:
            x, y = x0, y - 14 * ui
        if show:
            pen.circle(x + 5 * ui, y + 3.5 * ui, 4 * ui, (*tone, 1), 12)
            pen.text(x + 13 * ui, y, text, 9.5 * ui, (*SOFT, 1))
        x += need
    return y1 - y + 4 * ui


def draw(pen, page, x0, y1, x1, ui, brief=False):
    """The diagram, from the top down. brief leaves out the notes."""
    if page in boards.BOARDS:
        y = _board(pen, page, x0, y1, x1, ui)
        _keys(pen, x0, y, x1 - x0, ui)
        return
    shape, view, legs, note = PINS[page]
    high = 88 * ui if brief else 108 * ui
    d = _Box(pen, x0, y1 - high, x1, y1, ui)
    _shape(d, shape)
    size = 8.5 * d.k if shape != 'BOARD' else 6.5 * d.k
    for x, y, k in d.tags:
        _tag(pen, *d.at(x, y), legs[k][0], legs[k][2], size)
    y = y1 - high - 14 * ui
    if not brief:
        text = pen.fit(view, 9.5 * ui, x1 - x0)
        pen.text((x0 + x1 - pen.wide(text, 9.5 * ui)) / 2, y, text, 9.5 * ui, (*SOFT, 1))
        y -= 19 * ui
    for mark, text, tone in legs:
        lines = [pen.fit(text, 10 * ui, x1 - x0 - 38 * ui)] if brief else pen.wrap(text, 11 * ui, x1 - x0 - 44 * ui)
        s = 7.5 * ui if brief else 8.5 * ui
        _tag(pen, x0 + 16 * ui, y + 3.5 * ui, mark, tone, s)
        for line in lines:
            pen.text(x0 + (36 if brief else 40) * ui, y, line, (10 if brief else 11) * ui, (*INK, 1))
            y -= (14 if brief else 15) * ui
        y -= 0 if brief else 4 * ui
    if note and not brief:
        y -= 2 * ui
        for line in pen.wrap(note, 11 * ui, x1 - x0):
            pen.text(x0, y, line, 11 * ui, (*SOFT, 1))
            y -= 15 * ui
