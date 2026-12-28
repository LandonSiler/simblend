# SPDX-License-Identifier: GPL-3.0-or-later
"""One color for every signal in a circuit, the same in the cables and on the oscilloscope.

Cables that touch carry the same signal, so they share a color. A component that changes the
electricity ends one signal and begins the next, so what leaves it has another color.
"""
import numpy as np

from .model import TWO_SIDED

PASSING = {'SWITCH', 'FUSE', 'RELAY'}       # what leaves these is what came in
SOURCES = {'GENERATOR', 'BATTERY', 'SOLAR'}
# Chosen to stay apart on white, on dark and for people who confuse red and green, in this order.
TONES = tuple(tuple(int(code[k:k + 2], 16) / 255 for k in (0, 2, 4)) for code in (
    "257de0", "f47230", "00b894", "f2a600", "ee7fac", "008a17", "6a4ce2", "ec4647"))
LIGHTS = np.array(TONES) ** 2.7     # as light, a little richer because the view makes colors paler


def sort_out(parts, joints):
    """{name: (signal at the In side, signal at the Out side)}, numbered in the order of the way.

    parts: {name: role}, joints: [(name, side, name, side)]. A side that leads to nothing has
    the signal of the other one.
    """
    up = {}

    def root(key):
        up.setdefault(key, key)
        while up[key] != key:
            up[key] = key = up[up[key]]
        return key

    def join(a, b):
        up[root(b)] = root(a)

    used = set()
    for a, i, b, j in joints:
        ends = [(n, side if parts[n] in TWO_SIDED or side > 2 else 0) for n, side in ((a, i), (b, j))]
        used.update(ends)
        join(*ends)
    for name, role in parts.items():
        if role in PASSING:
            join((name, 0), (name, 1))
    sides = {}
    for name, role in parts.items():
        ends = [(name, side) for side in (0, 1) if (name, side) in used] if role in TWO_SIDED else []
        ends = ends or [(name, 0)]
        sides[name] = root(ends[0]), root(ends[-1])
    near, order = {}, {}
    for one, two in sides.values():
        near.setdefault(one, []).append(two)
        near.setdefault(two, []).append(one)
    starts = [sides[n][1] for n, role in parts.items() if role in SOURCES]
    for start in starts + [s for pair in sides.values() for s in pair]:
        todo = [start]
        while todo:
            key = todo.pop(0)
            if key not in order:
                order[key] = len(order)
                todo += near[key]
    return {name: (order[a], order[b]) for name, (a, b) in sides.items()}


def of(sim):
    """The signals of the electric parts of a simulation."""
    return sort_out({n: p.role for n, p in sim.parts['ELECTRIC'].items()},
                    [(a.obj.name, a.spots[i].get('side', 0), b.obj.name, b.spots[j].get('side', 0))
                     for a, i, b, j in sim.joints['ELECTRIC']])


def tone(signal):
    return TONES[signal % len(TONES)]


def halves(part, points, pair):
    """The signal at each point of a component: what comes in up to its middle, then what goes out."""
    if pair[0] == pair[1]:
        return np.full(len(points), pair[0])
    ends = [np.mean([s['point'] for s in part.spots if s.get('side', 0) == side], axis=0) for side in (0, 1)]
    way = ends[1] - ends[0]
    late = (points - (ends[0] + ends[1]) / 2) @ way > 0
    return np.where(late, pair[1], pair[0])


def of_field(field):
    """{name: (In, Out)} as stored with a network object."""
    flat = field.get('flow_signals')
    if flat is None:        # calculated by a version before 0.15.0
        return {}
    flat = list(flat)
    return dict(zip(field['flow_part_names'], zip(flat[::2], flat[1::2])))
