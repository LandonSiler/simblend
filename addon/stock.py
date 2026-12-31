# SPDX-License-Identifier: GPL-3.0-or-later
"""Sizes that are sold: lumber, glued beams, rolled steel, tubes, pipes, plates. No Blender in here.

Every size is the real one in inches, not the name: a 2x4 is 1.5 x 3.5 in. Sources: lumber PS 20 (dry), glued beams ANSI 117 (western),
W shapes and square tubes AISC Manual, pipe ASME B36.10 schedule 40."""
import math
from collections import namedtuple

INCH = 0.0254

Size = namedtuple('Size', "key family name title kind dims note plf")       # plf: pounds per foot that the maker states, or None
# kind: BAR (wide, deep), WIDE (deep, wide, flange, web), TUBE (wide, deep, wall), PIPE (outside, wall), ROUND (across)
Family = namedtuple('Family', "key name one group material long stands lengths words")

FAMILIES = {f.key: f for f in (
    Family('LUMBER', "Lumber", "Lumber", "Wood", 'FIR', 8, False, (8, 10, 12, 14, 16, 20), "wood stud joist post board framing"),
    Family('GLULAM', "Glued Beams", "Glued Beam", "Wood", 'GLULAM', 20, False, (12, 16, 20, 24, 30, 40), "wood glulam timber"),
    Family('W', "Steel Beams", "Steel Beam", "Metal", 'STEEL', 20, False, (10, 16, 20, 30, 40), "steel wide flange i-beam h-beam column"),
    Family('HSS', "Steel Tubes", "Steel Tube", "Metal", 'HSS', 10, True, (4, 8, 10, 12, 20), "steel hss square hollow post"),
    Family('PIPE', "Steel Pipes", "Steel Pipe", "Metal", 'PIPE', 10, True, (4, 8, 10, 21), "steel round post rail schedule 40"),
    Family('ALU', "Aluminum Tubes", "Aluminum Tube", "Metal", 'ALUMINIUM', 8, False, (4, 6, 8, 12, 20), "aluminium square hollow light frame"),
    Family('CONCRETE', "Concrete Columns", "Concrete Column", "Mineral", 'CONCRETE', 10, True, (8, 10, 12, 16), "pillar post"),
)}


def _part(v):
    """0.375 as 3/8, 1.5 as 1-1/2."""
    whole, rest = int(v), v - int(v)
    if rest < 1e-6:
        return str(whole)
    for n in (2, 4, 8, 16):
        if abs(rest * n - round(rest * n)) < 1e-6:
            return (f"{whole}-" if whole else "") + f"{round(rest * n)}/{n}"
    return f"{v:g}"


def _all():
    out = []

    def add(family, name, kind, dims, note, plf=None):
        out.append(Size(f"{family}:{name}", family, name, f"{FAMILIES[family].one} {name}", kind, tuple(dims), note, plf))
    deep = {4: 3.5, 6: 5.5, 8: 7.25, 10: 9.25, 12: 11.25}
    for two, wide, some in ((2, 1.5, (4, 6, 8, 10, 12)), (4, 3.5, (4, 6, 8, 10, 12))):
        for k in some:
            add('LUMBER', f"{two}x{k}", 'BAR', (wide, deep[k]), f"{wide:g} x {deep[k]:g} in")
    for name, wide, high in (("3x9", 3.125, 9), ("3x12", 3.125, 12), ("5x12", 5.125, 12), ("5x15", 5.125, 15), ("5x18", 5.125, 18), ("7x18", 6.75, 18), ("7x24", 6.75, 24)):
        add('GLULAM', name, 'BAR', (wide, high), f"{wide:g} x {high:g} in")
    for name, d, b, tf, tw in (("W4x13", 4.16, 4.06, .345, .280), ("W6x9", 5.90, 3.94, .215, .170), ("W6x15", 5.99, 5.99, .260, .230), ("W6x25", 6.38, 6.08, .455, .320),
                               ("W8x10", 7.89, 3.94, .205, .170), ("W8x18", 8.14, 5.25, .330, .230), ("W8x31", 8.00, 8.00, .435, .285),
                               ("W10x12", 9.87, 3.96, .210, .190), ("W10x22", 10.2, 5.75, .360, .240), ("W10x33", 9.73, 7.96, .435, .290), ("W10x49", 10.0, 10.0, .560, .340),
                               ("W12x14", 11.9, 3.97, .225, .200), ("W12x26", 12.2, 6.49, .380, .230), ("W12x53", 12.1, 10.0, .575, .345),
                               ("W14x22", 13.7, 5.00, .335, .230), ("W14x30", 13.8, 6.73, .385, .270), ("W16x26", 15.7, 5.50, .345, .250), ("W16x31", 15.9, 5.53, .440, .275),
                               ("W18x35", 17.7, 6.00, .425, .300), ("W18x50", 18.0, 7.50, .570, .355), ("W21x44", 20.7, 6.50, .450, .350), ("W24x55", 23.6, 7.01, .505, .395)):
        add('W', name, 'WIDE', (d, b, tf, tw), f"{d:g} in deep, {b:g} in wide, {name.split('x')[1]} lb/ft", float(name.split('x')[1]))
    for a, wall in ((2, .125), (2, .25), (3, .25), (4, .25), (4, .375), (5, .25), (6, .25), (6, .375), (8, .25), (8, .375)):
        add('HSS', f"{a}x{a}x{_part(wall)}", 'TUBE', (a, a, wall), f"{a} in square, {_part(wall)} in wall")
    for nominal, across, wall, plf in ((1, 1.315, .133, 1.68), (1.25, 1.660, .140, 2.27), (1.5, 1.900, .145, 2.72), (2, 2.375, .154, 3.66), (2.5, 2.875, .203, 5.80),
                                       (3, 3.5, .216, 7.58), (4, 4.5, .237, 10.8), (6, 6.625, .280, 19.0)):
        add('PIPE', f"{_part(nominal)} in", 'PIPE', (across, wall), f"{across:g} in outside, {wall:g} in wall, schedule 40", plf)
    for a, wall in ((1, .125), (1.5, .125), (2, .125), (2, .25), (3, .125), (3, .25), (4, .25)):
        add('ALU', f"{_part(a)}x{_part(a)}x{_part(wall)}", 'TUBE', (a, a, wall), f"{_part(a)} in square, {_part(wall)} in wall")
    for a in (10, 12, 16, 20, 24):
        add('CONCRETE', f"{a}x{a}", 'BAR', (a, a), f"{a} in square")
    for a in (12, 16, 24):
        add('CONCRETE', f"{a} in Round", 'ROUND', (a,), f"{a} in across")
    return {s.key: s for s in out}


SIZES = _all()
# How thick plates, slabs and walls are sold or cast, in inches, by the group of the material and then by the material itself
THICK = {'Wood': (1.5, 2.5, 3.5, 5.5), 'Metal': (.125, .1875, .25, .375, .5, .75, 1), 'CONCRETE': (4, 5, 6, 8, 10, 12), 'BLOCK': (5.625, 7.625, 9.625, 11.625), 'BRICK': (3.625, 7.625, 11.625)}


def of(family):
    return [s for s in SIZES.values() if s.family == family]


def next_to(key, way):
    """The next larger or smaller size of the same family, or None at the end."""
    row = [s.key for s in of(SIZES[key].family)]
    k = row.index(key) + way
    return row[k] if 0 <= k < len(row) else None


def thick(material, group):
    return THICK.get('CONCRETE' if material.startswith('CONCRETE') else material) or THICK.get(group, ())


def _box(w, h):
    return [(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)]


def _round(across, n=32):
    """A polygon with the same area as the circle."""
    turn = 2 * math.pi / n
    r = across / 2 / math.sqrt(math.sin(turn) / turn)
    return [(r * math.cos((k + 0.5) * turn), r * math.sin((k + 0.5) * turn)) for k in range(n)]


def outline(size):
    """(outline, hole or None) in meters: across, then up."""
    d, hole = size.dims, None
    if size.kind == 'BAR':
        ring = _box(*d)
    elif size.kind == 'TUBE':
        ring, hole = _box(d[0], d[1]), _box(d[0] - 2 * d[2], d[1] - 2 * d[2])
    elif size.kind == 'PIPE':
        ring, hole = _round(d[0]), _round(d[0] - 2 * d[1])
    elif size.kind == 'ROUND':
        ring = _round(d[0])
    else:
        a, h, w, tf = d[1] / 2, d[0] / 2, d[3] / 2, d[2]
        ring = [(-a, -h), (a, -h), (a, -h + tf), (w, -h + tf), (w, h - tf), (a, h - tf), (a, h), (-a, h), (-a, h - tf), (-w, h - tf), (-w, -h + tf), (-a, -h + tf)]
    meters = lambda some: [(y * INCH, z * INCH) for y, z in some] if some else None
    return meters(ring), meters(hole)


def span(size):
    """(wide, deep) in meters."""
    ring = outline(size)[0]
    return tuple(max(p[k] for p in ring) - min(p[k] for p in ring) for k in (0, 1))


def area(size):
    """in2 of the cross-section."""
    return sum(abs(sum(a * d - c * b for (a, b), (c, d) in zip(ring, (*ring[1:], ring[0])))) / 2 * sign for ring, sign in zip(outline(size), (1, -1)) if ring) / INCH ** 2
