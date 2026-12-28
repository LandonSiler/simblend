# SPDX-License-Identifier: GPL-3.0-or-later
"""Typical values and size limits of electric components. README.md lists the sources."""
import math

import numpy as np
from mathutils import Vector, geometry

from .batteries import short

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
PULL, DROP = 0.7, 0.3               # share of a relay's coil volts that closes and releases it


def items(table, text):
    return tuple((key, row[0], text(row)) for key, row in table.items())


def _widest(shape):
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
            self.watts = RESISTOR_HEAT * shape.area * unit ** 2
            self.text = f"Can shed about {short(self.watts)} W of heat"
        elif role == 'SOLAR':
            size = _widest(shape)
            most = SUN * PANEL * size * unit ** 2
            self.watts = self._pick(s.max_watts, most, 1, "W")
            self.text = f"Up to {short(self.watts)} W in full sun"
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
