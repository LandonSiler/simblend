# SPDX-License-Identifier: GPL-3.0-or-later
"""Typical values and size limits of electric components. README.md lists the sources."""
import math
from collections import namedtuple

import numpy as np
from mathutils import Vector, geometry

from .batteries import short

Sensor = namedtuple('Sensor', "label low high amps key volts share text")


def _daylight(lux):
    """Share of the supply over the fixed resistor next to a GL5528 light-dependent resistor."""
    return 1e4 / (1e4 + 1.5e4 * (max(lux, 0.01) / 10) ** -0.7)


# label, joules that fit in a litre of outer volume
CAPACITORS = {'ELECTROLYTIC': ("Electrolytic", 1300.0), 'FILM': ("Film", 300.0),
              'SUPER': ("Supercapacitor", 30000.0)}
DIODES = {'SILICON': ("Silicon", 0.7), 'SCHOTTKY': ("Schottky", 0.4)}
LEDS = {'RED': ("Red", 2.0), 'YELLOW': ("Yellow", 2.1), 'GREEN': ("Green", 2.2),
        'BLUE': ("Blue", 3.2), 'WHITE': ("White", 3.2)}
RESISTOR_HEAT = 6.3 / 6.4516e-4     # W/m2 of surface at a 300 C rise, large wirewound types
SUN = 1000.0                        # W/m2 in full sun
PANEL = 0.22                        # share of the sunlight that a panel turns into power
OPEN = 1.2                          # open voltage of a panel, next to its best voltage
CONVERTER = 4300.0                  # W per litre, a bare converter module
MOTOR = 1000.0                      # W per litre, a servo motor
MELT = 1.69                         # heat at which a fuse opens, 1 at its rated current
FUSES = {'FAST': ("Fast", 2.0), 'SLOW': ("Slow", 20.0)}     # seconds to warm up
SIGNAL_OHMS = 100.0                 # behind the signal of a sensor
GAIN = 100.0                        # amps that a transistor passes for each amp into its base
WARMING = 2.0                       # seconds that a resistor takes to warm up
RISE = 300.0                        # degrees C that a resistor gets hotter than the room at its rated watts
SENSORS = {
    # label, volts that it works between, amps that it draws, setting, volts for a setting, and its share of the range
    'TEMPERATURE': Sensor("Temperature", 2.7, 5.5, 5e-5, "degrees", lambda x: 0.5 + 0.01 * (x - 32) / 1.8,
                          lambda x: (x + 40) / 297, "Like a TMP36: 0.5 V at 32 F and 0.01 V more for each degree C"),
    'LIGHT': Sensor("Light", 3.0, 5.5, 3e-4, "lux", lambda x: 3.0 * _daylight(x),
                    lambda x: _daylight(x), "A photoresistor (LDR) module. Brighter light gives a higher voltage"),
    'DISTANCE': Sensor("Distance", 4.5, 5.5, 0.03, "inches",
                       lambda x: (27.86 / min(max(x * 2.54, 10.0), 80.0)) ** (1 / 1.15),
                       lambda x: x / 31.5, "Like a Sharp GP2Y0A21: 4 to 31 inches, a closer object gives a higher voltage"),
    'MOTION': Sensor("Motion", 4.5, 20.0, 6.5e-5, "motion", lambda x: 3.3 if x else 0.0,
                     lambda x: float(x), "Like an HC-SR501: 3.3 V on motion, otherwise 0 V"),
    'MOISTURE': Sensor("Soil Moisture", 3.3, 5.5, 5e-3, "moisture", lambda x: 2.8 - 1.6 * x / 100,
                       lambda x: x / 100, "A capacitive probe. Wetter soil gives a lower voltage"),
    # These watch the fluid. Their setting is the share of the range, and at 5 V they give 0.5 to 4.5 V
    'LEVEL': Sensor("Water Level", 3.0, 5.5, 5e-3, "watch", lambda x: 0.5 + 4 * x, lambda x: x,
                    "Fluid level of a tank. 0.5 V when empty and 4.5 V when full"),
    'FLOW': Sensor("Water Flow", 3.0, 5.5, 0.01, "watch", lambda x: 0.5 + 4 * x, lambda x: x,
                   "Flow rate in a pipe. 0.5 V at zero flow"),
    'PRESSURE': Sensor("Water Pressure", 3.0, 5.5, 3e-3, "watch", lambda x: 0.5 + 4 * x, lambda x: x,
                       "Pressure in a pipe or tank. 0.5 V at zero pressure"),
    # These stand in a tank and look at its chemistry. Their volts do not follow the supply
    'PH': Sensor("pH", 3.3, 5.5, 5e-3, "watch", lambda x: min(max(1.5 + 0.1775 * (7 - 14 * x), 0.0), 3.0), lambda x: x,
                 "How acidic a tank is. 1.5 V at pH 7, and more in acids: 2.03 V at pH 4"),
    'PROBE': Sensor("Water Temperature", 4.0, 5.5, 6e-5, "watch", lambda x: x, lambda x: x,
                    "Temperature of the water in a tank. 0.01 V for each degree C"),
    'SALT': Sensor("Conductivity", 3.0, 5.5, 5e-3, "watch", lambda x: 3.4 * x, lambda x: x,
                   "How well the water in a tank conducts, which tells how much is dissolved. 0 to 3.4 V for 0 to 20 mS/cm"),
}
WATCHERS = {'LEVEL', 'FLOW', 'PRESSURE', 'PH', 'PROBE', 'SALT'}
CHEMICAL = {'PH': 14.0, 'PROBE': 100.0, 'SALT': 20.0}       # those that look at chemistry, and the top of their range
TRANSISTORS = {'NPN': ("NPN", 0.6), 'MOSFET': ("MOSFET", 30.0)}      # usual amps: 2N2222 and IRLZ44N
PULL, DROP = 0.7, 0.3               # share of a relay's coil volts that closes and releases it


def items(table, text):
    return tuple((key, row[0], text(row)) for key, row in table.items())


def widest(shape):
    """The largest shadow that a mesh casts, looking along one of its larger faces."""
    a, b, c = (shape.verts[shape.tris[:, k]] for k in range(3))
    cross = np.cross(b - a, c - a)
    most = 0.0
    for way in cross[np.argsort(-np.linalg.norm(cross, axis=1))[:12]]:
        turn = Vector(way).to_track_quat('Z', 'Y').to_matrix()
        flat = shape.verts @ np.array(turn)[:, :2]
        ring = flat[geometry.convex_hull_2d([Vector(p) for p in flat])]
        x, y = ring.T
        hull = abs(float(x @ np.roll(y, -1) - y @ np.roll(x, -1))) / 2
        # Parts may overlap, which counts twice, and hulls span any gaps.
        most = max(most, min(hull, float(np.abs(cross @ way).sum() / np.linalg.norm(way) / 4)))
    return most


def front(shape):
    """The way that most of the surface looks, the upper side of two equal ones."""
    a, b, c = (shape.verts[shape.tris[:, k]] for k in range(3))
    cross = np.cross(b - a, c - a)
    size = np.maximum(np.linalg.norm(cross, axis=1, keepdims=True), 1e-12)
    _, at, same = np.unique(np.round(cross / size, 2), axis=0, return_index=True, return_inverse=True)
    total = np.bincount(same.ravel(), size.ravel())
    normals = (cross / size)[at]
    best = max(range(len(at)), key=lambda k: (total[k] > 0.8 * total.max(), normals[k, 2]))
    return tuple(float(x) for x in normals[best])


class Rating:
    """What one component can take, from its settings and the size of its mesh."""

    def __init__(self, s, role, shape, unit):
        self.notes, self.s, self.name = [], s, s.id_data.name
        litres = shape.bulk() * unit ** 3 * 1000
        self.text = ""
        if role == 'CAPACITOR':
            density = CAPACITORS[s.capacitor_type][1]
            most = 2 * density * litres / s.rated_volts ** 2
            self.farads = self._pick(s.microfarads * 1e-6, most, 1e6, "uF")
            self.text = f"Room for {short(most * 1e6)} uF at {short(s.rated_volts)} V"
        elif role == 'RESISTOR':
            self.watts = s.max_watts or RESISTOR_HEAT * shape.area * unit ** 2
            self.text = f"Can dissipate about {short(self.watts)} W"
        elif role == 'SOLAR':
            size = widest(shape)
            self.most = SUN * PANEL * size * unit ** 2
            self.watts = self._pick(s.max_watts, self.most, 1, "W")
            self.text = f"Its size allows up to {short(self.most)} W in full sun"
        elif role in {'CONVERTER', 'INVERTER'}:
            self.watts = self._pick(s.max_watts, CONVERTER * litres, 1, "W")
            self.text = f"Up to {short(self.watts)} W"
        elif role == 'MOTOR':
            self.watts = self._pick(s.watts, MOTOR * litres, 1, "W")
            self.text = f"This size suits up to {short(MOTOR * litres)} W"

    def _pick(self, wanted, most, scale, unit):
        if not wanted or most <= 0 and not self.s.unrealistic:
            if most <= 0:
                raise ValueError(f"{self.name} has no volume, so it can't work. "
                                 "Turn on Unrealistic Amounts and set its size")
            return most
        if wanted > most * 1.001 and not self.s.unrealistic:
            self.notes.append(f"{self.name}: {short(wanted * scale)} {unit} is more than its size "
                              f"allows, so {short(most * scale)} {unit} is used. "
                              "Unrealistic Amounts lifts this")
            return most
        return wanted


def signal(s, seen=0.0, supply=5.0):
    """Volts that a sensor gives for what it reads now. seen: the share of its range that one in the fluid sees."""
    kind = SENSORS[s.sensor_type]
    if s.sensor_type in WATCHERS:       # these follow their supply, so a 3.3 V board can read them too
        return kind.volts(seen) * (1 if s.sensor_type in CHEMICAL else supply / 5)
    return kind.volts(getattr(s, kind.key))


def reading(s, seen=0.0):
    kind = SENSORS[s.sensor_type]
    return min(max(kind.share(seen if s.sensor_type in WATCHERS else getattr(s, kind.key)), 0.0), 1.0)


def channel_ohms(volts):
    """Resistance of a logic-level MOSFET at these volts on its gate."""
    if volts <= 1.8:
        return 1e8
    return 0.025 / min((volts - 1.8) / 2.2, 1.0) ** 3


def warmth(share):
    """How much hotter than the room a resistor gets, in degrees C. Hot ones shed heat faster."""
    return RISE * max(share, 0.0) ** 0.8


def diode_drop(s):
    return DIODES[s.diode_type][1]


def wave(shape, turn):
    """The voltage of a source at this point of its cycle (0 to 1), as a share of its RMS value."""
    turn %= 1.0
    if shape == 'SQUARE':
        return 1.0 if turn < 0.5 else -1.0
    if shape == 'MODIFIED':     # steps with a rest in between, the same RMS and peak as a sine
        return math.sqrt(2) * (1.0 if 0.125 <= turn < 0.375 else -1.0 if 0.625 <= turn < 0.875
                               else 0.0)
    return math.sqrt(2) * math.sin(2 * math.pi * turn)
