# SPDX-License-Identifier: GPL-3.0-or-later
"""Where the hexagons of the chemistry web lie: a honeycomb that grows outward from one chemical or element. No bpy, no drawing.

A place is (q, r) as usual for honeycombs: q counts along a row, r counts the rows. Lengths count in radii of a hexagon.
"""
import math

ROOT3 = math.sqrt(3)
AROUND = (1, 0), (0, 1), (-1, 1), (-1, 0), (0, -1), (1, -1)
FULL = 190          # more hexagons than that, and an opened one starts a new web


def spot(at):
    """The middle of a place."""
    return ROOT3 * (at[0] + at[1] / 2), 1.5 * at[1]


def beside(at):
    return [(at[0] + q, at[1] + r) for q, r in AROUND]


def _ring(at, n):
    if n == 0:
        return [at]
    out, (q, r) = [], (at[0] - n, at[1] + n)
    for dq, dr in ((1, 0), (1, -1), (0, -1), (-1, 0), (-1, 1), (0, 1)):
        for _k in range(n):
            out.append((q, r))
            q, r = q + dq, r + dr
    return out


class Cell:
    __slots__ = ('kind', 'what', 'at', 'source', 'owner', 'way', 'number', 'born', 'order', 'more')

    def __init__(self, kind, what, at, source=None, owner=None, way=0, number=None, born=0.0, order=0, more=0):
        self.kind, self.what, self.at = kind, what, at      # 'CHEM', 'REACTION' or 'ELEMENT', and which one
        self.source, self.owner = source, owner             # the place that it hangs on, and the place that was opened to show it
        self.way, self.number = way, number                 # 1 if things flow from the source to it, -1 if to the source; its reaction
        self.born, self.order, self.more = born, order, more


class Web:
    """around: a function that gives the reactions of a chemical, as in chem_view."""

    def __init__(self, kind, what, around, clock=0.0):
        self.cells, self.opened, self.around = {(0, 0): Cell(kind, what, (0, 0), born=clock)}, [], around
        self.root = kind, what
        self.version = 0

    def open(self, at, clock, rows=None):
        """Let the reactions of a chemical grow out of its place. Returns how many came. rows: chemicals to put around an element instead."""
        self.version += 1
        self.opened.append(at)
        here, mid = self.cells[at], spot(at)
        lean = math.atan2(mid[1], mid[0]) if at != (0, 0) else None
        if rows is not None:
            return self._plain(at, rows, clock)
        made, used = self.around(here.what)
        there = {c.number for c in self.cells.values() if c.kind == 'REACTION'}
        todo = [(row, -1) for row in made if row[0] not in there], [(row, 1) for row in used if row[0] not in there]
        both = all(todo)
        mixed = [t for pair in zip(*todo) for t in pair] + todo[0][len(todo[1]):] + todo[1][len(todo[0]):]
        for order, (row, way) in enumerate(mixed):
            aim = lean if lean is not None else (0.0 if way > 0 else math.pi) if both else None
            number, _one, left, right = row
            # What goes in beside it, and what comes out beside it
            others = [(n, -1) for n in left] + [(n, 1) for n in right]
            self._put(at, number, way, others, aim, clock, order)
        return len(mixed)

    def _free(self, places, near):
        """Whether places are empty, with an empty one all around them, except for those in near."""
        return all(p not in self.cells and all(b not in self.cells or b in near for b in beside(p)) for p in places)

    def _put(self, at, number, way, others, aim, clock, order):
        mid, best = spot(at), None
        near = ()
        others = others[:5]
        for n in range(2, 26):
            if best and (n * 1.5 > best[0]):       # nothing further out can be better
                break
            for place in _ring(at, n):
                x, y = spot(place)
                dx, dy = x - mid[0], y - mid[1]
                cost = math.hypot(dx, dy * 1.45)            # screens are wider than high
                if aim is not None:
                    cost *= 1 + 0.8 * (1 - math.cos(math.atan2(dy, dx) - aim))
                cost += 0.05 * abs(dy)
                if best and cost >= best[0]:
                    continue
                long = math.hypot(dx, dy)
                sides = sorted(beside(place), key=lambda b: -((spot(b)[0] - x) * dx + (spot(b)[1] - y) * dy) / long)
                group = [place, *sides[:len(others)]]
                if self._free(group, near):
                    best = cost, group
        if best is None:
            return
        first, *rest = best[1]
        self.cells[first] = Cell('REACTION', number, first, at, at, way, number, clock, order)
        rest.sort(key=lambda b: (-spot(b)[1], spot(b)[0]))
        for k, (place, (name, flow)) in enumerate(zip(rest, others)):
            made, used = self.around(name)
            self.cells[place] = Cell('CHEM', name, place, first, at, flow, number, clock, order + k * 0.5, len(made) + len(used) - 1)

    def _plain(self, at, rows, clock):
        """Chemicals around an element, with room between them while there are few."""
        apart, todo, n = len(rows) <= 40, list(rows), 2
        mid = spot(at)
        while todo:
            ring = sorted((p for m in range(n, n + 8) for p in _ring(at, m)), key=lambda p: math.hypot(spot(p)[0] - mid[0], (spot(p)[1] - mid[1]) * 1.6))
            for place in ring:
                if not todo:
                    break
                if apart and ((place[0] - place[1]) % 3 or not self._free([place], ())) or place in self.cells:
                    continue
                name = todo.pop(0)
                made, used = self.around(name)
                self.cells[place] = Cell('CHEM', name, place, at, at, 1, None, clock, len(self.cells) * 0.5, len(made) + len(used))
            n += 8
        return len(rows)

    def close(self):
        """Take away what came last. Returns the place that is open now."""
        at = self.opened.pop()
        for place in [p for p, c in self.cells.items() if c.owner == at and p != at]:
            del self.cells[place]
        self.version += 1
        return self.opened[-1]

    def box(self, only=None):
        """(x0, y0, x1, y1) around all, or around one opened place and what hangs on it."""
        spots = [spot(p) for p, c in self.cells.items() if only is None or p == only or c.owner == only]
        return min(x for x, _y in spots) - 1, min(y for _x, y in spots) - 1.15, max(x for x, _y in spots) + 1, max(y for _x, y in spots) + 1.15

    def chain(self, at):
        """The places that light up with one: what hangs on its reaction, and the way back to what was opened."""
        out, here = {at}, self.cells.get(at)
        if here is None:
            return out
        if at in self.opened:       # all that grew out of it
            out |= {p for p, c in self.cells.items() if c.owner == at}
        hub = here if here.kind == 'REACTION' else self.cells.get(here.source) if here.source else None
        if hub is None or hub.kind != 'REACTION':
            return out | ({here.source} if here.source else set())
        out |= {hub.at, hub.source, *(p for p, c in self.cells.items() if c.source == hub.at)}
        return out
