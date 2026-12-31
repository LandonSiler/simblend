# SPDX-License-Identifier: GPL-3.0-or-later
"""Turns boxes and beams that touch each other into a structure, and finds how much of its strength each piece uses. SI units. No bpy.

A long mesh becomes a beam or a column along its middle, a flat one a slab or a wall made of small rectangles. What touches is joined.
"""
import math

import numpy as np

from . import fasten, masses
from .statics import Frame, G, finish, shape

KINDS = 'BEAM', 'PLATE', 'WEIGHT', 'SUPPORT'
FINE = 'coarse', 'normal', 'fine'


class Piece:
    """One mesh. points: corners in the world, tris: its triangles, turn: rows with its own three axes."""

    def __init__(self, name, points, tris, turn, kind='AUTO', material='STEEL', pinned=False, area_load=0.0, line_load=0.0, mass=None):
        self.name, self.tris, self.material, self.pinned = name, np.asarray(tris), material, pinned
        self.area_load, self.line_load, self.mass = area_load, line_load, mass
        points, turn = np.asarray(points, float), np.asarray(turn, float)
        local = points @ turn.T
        low, high = local.min(0), local.max(0)
        size = high - low
        order = np.argsort(-size)
        long, mid, thin = size[order]
        if kind == 'AUTO':
            kind = 'PLATE' if mid >= 5 * thin and long < 8 * mid else 'BEAM'
        self.kind, self.size = kind, size[order]
        if kind == 'PLATE':
            axes = turn[order]                          # the third one looks out of the plate, up if it lies
            if axes[2] @ (0.0, 0.0, 1.0) < -1e-6:
                axes = axes * [[1], [1], [-1]]
            axes = np.array([axes[0], np.cross(axes[2], axes[0]), axes[2]])
        else:
            x = turn[order[0]]
            x = x * (-1 if x[2] < -0.3 or abs(x[2]) <= 0.3 and x[np.abs(x).argmax()] < 0 else 1)
            up = max(turn[order[1]], turn[order[2]], key=lambda a: abs(a[2])) if abs(x[2]) < 0.9 else turn[order[1]]
            up = up * (-1 if up[2] < 0 else 1)
            axes = np.array([x, np.cross(up, x), up])
        self.axes = axes
        self.local = points @ axes.T
        self.low, self.high = self.local.min(0), self.local.max(0)
        self.points = points
        self.middle = ((self.low + self.high) / 2) @ axes
        self.half = (self.high - self.low) / 2
        self.long = 2 * self.half[0]
        self.stands = abs(axes[0][2]) > 0.7 if kind != 'PLATE' else abs(axes[2][2]) < 0.7
        self.links = []         # places along a beam where something holds on
        a, b, c = (points[self.tris[:, k]] for k in range(3))
        self.volume = abs(float(np.einsum('ij,ij->i', a - points.mean(0), np.cross(b - points.mean(0), c - points.mean(0))).sum()) / 6) \
            if len(self.tris) else 0.0

    @property
    def word(self):
        return {'BEAM': "Column" if self.stands else "Beam", 'PLATE': "Wall" if self.stands else "Slab", 'WEIGHT': "Weight", 'SUPPORT': "Support"}[self.kind]

    def box(self, more=0.0):
        """Its six sides as planes (direction, distance): inside is direction . p <= distance."""
        out = []
        for k in range(3):
            c = self.axes[k] @ self.middle
            out += [(self.axes[k], c + self.half[k] + more), (-self.axes[k], -c + self.half[k] + more)]
        return out

    def corners(self):
        s = np.array([(a, b, c) for a in (-1, 1) for b in (-1, 1) for c in (-1, 1)], float)
        return self.middle + (s * self.half) @ self.axes

    def sides(self):
        c = self.corners()
        return [c[list(f)] for f in ((0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5))]


PCI = 6894.757 / 0.0254             # lb/in2 per inch, in N/m3
# How hard the ground pushes back for each meter that it sinks (N/m3), the modulus of subgrade reaction.
# Soils: UFC 3-320-06A of the US Department of Defense, table 2-2. The hard floor is an estimate: boards give about that much themselves.
GROUNDS = {'HARD': ("Hard Floor", 1e10, "Concrete or rock. Gives way by less than a hair"),
           'GRAVEL': ("Gravel", 300 * PCI, "Well packed gravel, 300 lb/in3"),
           'SAND': ("Silty Sand", 200 * PCI, "Damp sand with silt or clay, 200 lb/in3"),
           'CLAY': ("Clay", 100 * PCI, "Moist clay or silt, 100 lb/in3"),
           'SOFT': ("Soft Clay", 50 * PCI, "Wet clay, 50 lb/in3")}


def ground(level, reach=1e4):
    p = Piece.__new__(Piece)
    p.name, p.kind, p.axes, p.middle, p.half = "Ground", 'SUPPORT', np.eye(3), np.array([0, 0, level - 50.0]), np.array([reach, reach, 50.0])
    p.pinned, p.stands, p.mass, p.volume, p.material = False, False, None, 0.0, None
    return p


def overlap(a, b, gap):
    """Corners of what two boxes have in common when each is a little larger, or None."""
    away = b.middle - a.middle
    for d in (*a.axes, *b.axes):                        # quick: a direction in which they are apart
        if abs(d @ away) > np.abs(a.axes @ d) @ a.half + np.abs(b.axes @ d) @ b.half + gap:
            return None
    found = []
    for one, other in ((a, b), (b, a)):
        planes = other.box(gap)
        for ring in one.sides():
            for d, far in planes:
                over = ring @ d - far
                if (over <= 1e-9).all():
                    continue
                keep = []
                for k in range(len(ring)):
                    i, j = over[k - 1], over[k]
                    if (i > 0) != (j > 0):
                        keep.append(ring[k - 1] + (ring[k] - ring[k - 1]) * (i / (i - j)))
                    if j <= 0:
                        keep.append(ring[k])
                ring = np.array(keep)
                if not len(ring):
                    break
            if len(ring):
                found.append(ring)
    return np.concatenate(found) if found else None


def _even(marks, long, most):
    """Places along a length: the given ones, both ends, and more between so that none are further apart than most."""
    marks = sorted([0.0, long, *(min(max(m, 0.0), long) for m in marks)])
    near, out = long * 2e-3, [marks[0]]
    for m in marks[1:]:
        if m - out[-1] > near:
            out.append(m)
    out[-1] = long if long - out[-1] < near else out[-1]
    full = [out[0]]
    for m in out[1:]:
        n = max(math.ceil((m - full[-1]) / most - 1e-6), 1)
        full += list(np.linspace(full[-1], m, n + 1)[1:])
    return np.array(full)


class Building:
    """pieces: list of Piece. After solve(), each beam and plate has .use, the share of its allowed strength, and more."""

    def __init__(self, pieces, level=0.0, on_ground=True, gap=None, detail=1, own_weight=True, side=(0.0, 0.0), wait=True, soil='HARD', fasteners=None):
        self.fasteners, self.fixed = fasteners or {}, []       # {(name, name) in order: fasten.Way}, and the joints that they hold
        self.soil = GROUNDS[soil][1] if isinstance(soil, str) else soil
        self.pieces, self.own, self.side = pieces, own_weight, side
        self.notes, self.level = [], level
        solid = [p for p in pieces if p.kind in {'BEAM', 'PLATE'}]
        self.gap = gap if gap is not None else max(0.002, 0.04 * float(np.median([p.size[2] for p in solid]))) if solid else 0.01
        self.solid, self.weights = solid, [p for p in pieces if p.kind == 'WEIGHT']
        self.supports = [p for p in pieces if p.kind == 'SUPPORT'] + ([ground(level)] if on_ground else [])
        self.cells = (6, 10, 18)[detail]
        self.frame = Frame()
        if wait:
            finish(self.making())

    def making(self):
        """Everything up to the answer, in short steps. Without wait it is left to whoever made the building."""
        self._shapes()
        yield
        self._touch()
        self._share_places()
        yield from self._nodes()
        yield from self._join()
        yield
        self._rest()

    # ---- the pieces themselves

    def _shapes(self):
        for p in self.solid:
            p.edge = set()
            p.bed, p.more, p.rows = [], [], {}          # from where to where a beam lies on the ground, and points for that
            m = p.stuff = masses.MATERIALS[p.material] if isinstance(p.material, str) else p.material
            if p.kind == 'BEAM':
                p.shapes = {}
                p.shape = self._shape_at(p, p.long / 2)
                p.center = p.axes[0] * p.low[0] + p.axes[1] * p.shape.middle[0] + p.axes[2] * p.shape.middle[1]     # start of its middle line
                c, s = math.cos(p.shape.turn), math.sin(p.shape.turn)
                p.main = np.array([p.axes[0], c * p.axes[1] + s * p.axes[2], c * p.axes[2] - s * p.axes[1]])        # with its strong axis
                p.weight = p.shape.area * p.long * m.density
            else:
                p.thick = p.volume / max(self._outline(p), 1e-12)
                if not 0.3 * p.size[2] < p.thick <= 1.001 * p.size[2]:
                    p.thick = p.size[2]
                p.weight = p.thick * p.outline_area * m.density

    def _shape_at(self, p, x):
        key = round(x / p.long * 200)
        if key not in p.shapes:
            pieces = masses.cut(p.local, p.tris, p.low[0] + x) if len(p.tris) else np.zeros((0, 2, 2))
            made = None
            if len(pieces) > 2:
                try:
                    made = masses.Shape(pieces)
                except (ZeroDivisionError, ValueError, FloatingPointError):
                    pass
            if made is None or not 1e-3 * 4 * p.half[1] * p.half[2] < made.area < 1.01 * 4 * p.half[1] * p.half[2]:
                made = masses.rectangle(2 * p.half[1], 2 * p.half[2])
                made.middle = (p.low[1:] + p.high[1:]) / 2
            p.shapes[key] = made
        return p.shapes[key]

    def _outline(self, p):
        """Area of a plate seen from the front. Keeps the outline halfway through it, to know where it has holes."""
        turned = p.local[:, [2, 0, 1]]
        p.outline = masses.cut(turned, p.tris, (p.low[2] + p.high[2]) / 2 + p.half[2] * 1e-3) if len(p.tris) else np.zeros((0, 2, 2))
        w = p.outline
        area = abs(float((w[:, 0, 0] * w[:, 1, 1] - w[:, 1, 0] * w[:, 0, 1]).sum() / 2)) if len(w) else 0.0
        if area < 0.02 * p.size[0] * p.size[1]:
            p.outline, area = None, p.size[0] * p.size[1]
        p.outline_area = area
        return area

    # ---- what touches

    def _touch(self):
        self.touches = []
        held = [*self.solid, *self.supports]
        for i, a in enumerate(self.solid):
            for b in held[i + 1:]:
                common = overlap(a, b, self.gap)
                if common is None:
                    continue
                self.touches.append((a, b, common))
        for a, b, common in self.touches:
            way = self.fasteners.get(tuple(sorted((a.name, b.name))))
            if way is not None and b.kind != 'SUPPORT':
                self.fixed.append(fasten.Joint(a, b, common, self.gap).plan(way))
        for p in self.solid:
            p.pads = []                                 # (from, to, which way out of its middle line) of all that presses on a beam
        for a, b, common in self.touches:
            for p, other in ((a, b), (b, a)):
                if p.kind == 'BEAM':
                    self._pad(p, common)
                    p.links += self._places(p, other, common)
            if b.kind == 'SUPPORT' and a.kind == 'BEAM' and len(self._places(a, b, common)) > 1:
                x0, x1 = self._reach(a, common)         # fine enough for the waves that Hetenyi's solutions have
                up = (a.main @ np.array([0, 0, 1.0]))[1:] ** 2
                stiff = a.stuff.e * float(a.shape.iy * up[1] + a.shape.iz * up[0])
                wave = (self._push_back(b) * self._width(a, common) / (4 * max(stiff, 1e-9))) ** 0.25
                a.more += list(np.linspace(x0, x1, min(max(math.ceil((x1 - x0) * wave / 0.15), 1), 120) + 1))
        for w in self.weights:                          # so that a load has a point of the beam under it
            for p in self.solid:
                if p.kind == 'BEAM':
                    common = overlap(p, w, self.gap)
                    if common is not None:
                        self._pad(p, common)
                        p.links += self._places(p, w, common)

    def _pad(self, p, common):
        x, out = self._reach(p, common), common.mean(0) - p.center
        out = out - p.axes[0] * (out @ p.axes[0])
        far = float(np.linalg.norm(out))
        if far > 0.3 * min(p.half[1], p.half[2]):
            p.pads.append((*x, out / far))

    @staticmethod
    def _straight_through(p, x):
        """Where along a beam something presses from one side right across from what holds it on the other. The load goes straight through
        there and slices nothing. NDS 3.4.3.1 counts such a load with x/d, where x is how far it is from the face of the support: 0 here."""
        out = np.zeros(len(x), bool)
        for i, (a, b, way) in enumerate(p.pads):
            for c, d, other in p.pads[:i]:
                if way @ other < -0.7:
                    out |= (x >= max(a, c) - 1e-6) & (x <= min(b, d) + 1e-6)
        return out

    def _push_back(self, s):
        return self.soil if s.name == "Ground" and s.half[2] == 50.0 else GROUNDS['HARD'][1]

    def _width(self, p, common):
        """How wide a beam lies on something."""
        way = np.cross((0, 0, 1.0), p.axes[0])
        way /= max(np.linalg.norm(way), 1e-9)
        return max(float(np.ptp(common @ way)) - 2 * self.gap, 0.05 * 2 * min(p.half[1], p.half[2]))

    def _along(self, p, common):
        x = (common - p.center) @ p.axes[0]
        return max(float(x.min()), 0.0), min(float(x.max()), p.long)

    def _reach(self, p, common):
        """From where to where along a beam a contact goes."""
        a, b = self._along(p, common)
        if a <= 1e-3 * p.long:                          # the contact was found a little larger than it is
            b = max(b - self.gap, 0.0)
        if b >= p.long * 0.999:
            a = min(a + self.gap, p.long)
        if a > b:
            a, b = (0.0, 0.0) if a + b < p.long else (p.long, p.long)
        return a, b

    def _places(self, p, other, common):
        a, b = self._reach(p, common)
        if b - a <= max(3 * max(p.half[1], p.half[2]), 0.08 * p.long) and not (other.kind == 'PLATE' and b - a > 0.3 * p.long):
            return [(a + b) / 2]
        return list(np.linspace(a, b, max(round((b - a) / p.long * self.cells), 2) + 1))

    def _share_places(self):
        """Beams that lie along each other get their points at the same places, or one would sag between those of the other."""
        pairs = [(a, b, common) for a, b, common in self.touches if a.kind == b.kind == 'BEAM' and len(self._places(a, b, common)) > 1]
        for _ in range(2 if len(pairs) > 1 else 1):
            for one, two, common in pairs:
                for a, b in ((one, two), (two, one)):
                    low, high = self._reach(b, common)
                    for x in list(a.links):
                        y = float((a.center + a.axes[0] * x - b.center) @ b.axes[0])
                        if low < y < high and all(abs(y - z) > 2e-3 * b.long for z in b.links):
                            b.links.append(y)

    # ---- nodes, beams and shells

    def _nodes(self):
        f = self.frame
        down = np.array([self.side[0], self.side[1], -1.0]) * G if self.own else np.zeros(3)
        for p in self.solid:
            yield
            m = p.stuff
            if p.kind == 'BEAM':
                p.at = _even(p.links + p.more, p.long, p.long / self.cells)
                p.nodes = [f.node(p.center + p.axes[0] * x) for x in p.at]
                p.beams = []
                less = 1.0 if not m.bars else 0.7 if p.stands else 0.35     # ACI 318 6.6.3.1.1: cracked concrete bends more
                for k in range(len(p.at) - 1):
                    s = self._shape_at(p, (p.at[k] + p.at[k + 1]) / 2)
                    load = down * m.density * s.area + np.array([0, 0, -p.line_load])
                    p.beams.append(f.beam(p.nodes[k], p.nodes[k + 1], m.e, m.g, s.section(less, 0.1 if m.bars else 1.0), up=p.main[2], load=load, tag=p))
            else:
                self._grid(p, down)

    def _marks(self, p, size):
        """Where lines of its grid have to be: at the edges of the columns and along the beams and walls that touch it."""
        out = [], []
        for a, b, common in self.touches:
            if p is not a and p is not b:
                continue
            q = b if p is a else a
            uv = (common - p.corner) @ p.axes[:2].T
            low, high = uv.min(0) + self.gap, uv.max(0) - self.gap
            for k in (0, 1):
                mid, wide = (low[k] + high[k]) / 2, high[k] - low[k]
                if q.kind == 'BEAM' and abs(q.axes[0] @ p.axes[2]) > 0.5:
                    if wide > 0.12 * size:         # finer around it, where a slab bends the most
                        out[k].extend((low[k], high[k], low[k] - 0.6 * wide, high[k] + 0.6 * wide, low[k] - 2 * wide, high[k] + 2 * wide))
                    else:
                        out[k].append(mid)
                elif wide < 1.5 * size and q.kind != 'SUPPORT':
                    out[k].append(mid)
        return out

    @staticmethod
    def _lines(marks, long, size):
        out = [0.0]
        for m in sorted(m for m in marks if 0.04 * size < m < long - 0.04 * size):
            if m - out[-1] > 0.04 * size:
                out.append(float(m))
        full = [0.0]
        for m in [*out[1:], long]:
            n = max(math.ceil((m - full[-1]) / size - 1e-6), 1)
            full += [float(v) for v in np.linspace(full[-1], m, n + 1)[1:]]
        return np.array(full)

    def _grid(self, p, down):
        f, m = self.frame, p.stuff
        a, b = 2 * p.half[0], 2 * p.half[1]
        p.span = size = max(b / self.cells, a / (2.5 * self.cells)) / 1.4
        p.corner = p.axes.T @ np.array([p.low[0], p.low[1], (p.low[2] + p.high[2]) / 2])
        marks = self._marks(p, size)
        p.us, p.vs = self._lines(marks[0], a, size), self._lines(marks[1], b, size)
        if len(p.us) < 3:
            p.us = np.linspace(0, a, 3)
        if len(p.vs) < 3:
            p.vs = np.linspace(0, b, 3)
        p.count = nx, ny = len(p.us) - 1, len(p.vs) - 1
        p.net = np.full((nx + 1, ny + 1), -1)
        p.cell = np.full((nx, ny), -1)
        inside = np.ones((nx, ny), bool)
        if p.outline is not None:
            u, v = p.low[0] + (p.us[1:] + p.us[:-1]) / 2, p.low[1] + (p.vs[1:] + p.vs[:-1]) / 2
            q = p.outline
            for j, y in enumerate(v):
                hit = (q[:, 0, 1] <= y) != (q[:, 1, 1] <= y)
                x = np.sort(q[hit, 0, 0] + (y - q[hit, 0, 1]) / (q[hit, 1, 1] - q[hit, 0, 1]) * (q[hit, 1, 0] - q[hit, 0, 0]))
                inside[:, j] = np.searchsorted(x, u) % 2 == 1
            if not inside.any():
                inside[:] = True
        share = p.outline_area / float((inside * np.outer(np.diff(p.us), np.diff(p.vs))).sum())     # so that the weight is right with a round edge too
        flat = abs(p.axes[2][2]) if not p.stands else 0.0
        load = (down * m.density * p.thick + np.array([0, 0, -p.area_load * flat])) * share
        for i, j in np.argwhere(inside):
            for x, y in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)):
                if p.net[x, y] < 0:
                    p.net[x, y] = f.node(p.corner + p.axes[0] * p.us[x] + p.axes[1] * p.vs[y])
            p.cell[i, j] = f.shell((p.net[i, j], p.net[i + 1, j], p.net[i + 1, j + 1], p.net[i, j + 1]), p.thick, m.e, m.nu if m.group != "Wood" else 0.05,
                                   load=load, bend=0.25 if m.bars and not p.stands else 0.35 if m.bars else 1.0, tag=p)
        p.cells = np.argwhere(inside)

    @staticmethod
    def _where(lines, x):
        """(which gap between the lines, how far through it from 0 to 1)."""
        k = np.clip(np.searchsorted(lines, x) - 1, 0, len(lines) - 2)
        return k, np.clip((x - lines[k]) / (lines[k + 1] - lines[k]), 0, 1)

    def _spot(self, p, at):
        """The rectangle of a plate that is nearest to a place, and what each of its corners counts there."""
        u, v = (at - p.corner) @ p.axes[0], (at - p.corner) @ p.axes[1]
        (i, r), (j, s) = self._where(p.us, u), self._where(p.vs, v)
        if p.cell[i, j] < 0:
            c = p.cells
            i, j = c[(((p.us[c[:, 0]] + p.us[c[:, 0] + 1]) / 2 - u) ** 2 + ((p.vs[c[:, 1]] + p.vs[c[:, 1] + 1]) / 2 - v) ** 2).argmin()]
            r, s = min(max((u - p.us[i]) / (p.us[i + 1] - p.us[i]), 0), 1), min(max((v - p.vs[j]) / (p.vs[j + 1] - p.vs[j]), 0), 1)
        return (p.net[i, j], p.net[i + 1, j], p.net[i + 1, j + 1], p.net[i, j + 1]), shape(2 * r - 1, 2 * s - 1)

    def _nearest(self, p, x):
        return int(np.abs(p.at - x).argmin())

    def _rows(self, p, common):
        """Nodes of a plate that lie in a contact."""
        nodes = p.net[p.net >= 0]
        at = np.array([self.frame.nodes[n] for n in nodes])
        uv, box = (at - p.corner) @ p.axes[:2].T, (common - p.corner) @ p.axes[:2].T
        more = 0.02 * p.span
        return [int(n) for n in nodes[((uv >= box.min(0) - more) & (uv <= box.max(0) + more)).all(1)]]

    # ---- joints

    def _join(self):
        self.joints = []
        held = {j.names: j for j in self.fixed if not j.fault}
        for a, b, common in self.touches:
            yield
            fixed = held.get(tuple(sorted((a.name, b.name)))) if b.kind != 'SUPPORT' else None
            if fixed and self._fasten(fixed, common):
                continue
            if b.kind == 'SUPPORT':
                self._stand(a, b, common)
                continue
            if a.kind == 'PLATE' and b.kind == 'BEAM':
                a, b = b, a
            hinge = a.pinned or b.pinned or a.stuff.loose or b.stuff.loose
            if a.kind == 'BEAM' and b.kind == 'BEAM':
                pairs = [(k, None) for k in self._under(a, b, common)]
                if len(pairs) > 1:                      # they lie along each other
                    some = {self._nearest(a, x) for x in self._places(a, b, common)}
                    pairs = [(k, float((self.frame.nodes[a.nodes[k]] - b.center) @ b.axes[0])) for k, _ in pairs]
                    pairs = [(k, self._nearest(b, y)) for k, y in pairs if k in some or np.abs(b.at - y).min() < 3e-3 * b.long]
                else:
                    x = self._places(b, a, common)
                    pairs = [(pairs[0][0], self._nearest(b, x[len(x) // 2]))]
                for k, j in dict.fromkeys(pairs):
                    turns = np.array([a.axes[0], b.axes[0]]) if hinge and len(pairs) == 1 else True
                    if hinge and len(pairs) == 1 and abs(a.axes[0] @ b.axes[0]) > 0.95:
                        turns = a.axes[:1]
                    more = {}
                    if fixed and len(pairs) > 1:        # boards on top of each other, which can slide a little
                        slide = fixed.slip() * len(fixed.spots) / len(pairs)
                        more = dict(dirs=np.array([fixed.u, fixed.v, fixed.n]), stiff=np.array([slide, slide, 1e9, 1e6]),
                                    at=fixed.mid + fixed.u * ((self.frame.nodes[a.nodes[k]] - fixed.mid) @ fixed.u) + fixed.v * ((self.frame.nodes[a.nodes[k]] - fixed.mid) @ fixed.v))
                        turns = a.axes[:1]
                    self.joints.append((a, b, self.frame.joint(a.nodes[k], b.nodes[j], turns=turns, **more)))
            elif a.kind == 'BEAM':
                flat = None if abs(a.axes[0] @ b.axes[2]) > 0.5 else b.axes[2]
                rows = self._rows(b, common) if flat is None else []
                if rows:                                # a column: the plate is stiff where it stands
                    n = a.nodes[self._nearest(a, self._places(a, b, common)[0])]
                    hub = self.frame.node(sum(self.frame.nodes[k] for k in rows) / len(rows))
                    for k in rows:
                        self.frame.joint(k, hub)
                    self.joints.append((a, b, self.frame.joint(n, hub, turns=a.axes[:1] if hinge else True)))
                    continue
                for k in self._under(a, b, common):
                    n = a.nodes[k]
                    spot, w = self._spot(b, self.frame.nodes[n])
                    self.joints.append((a, b, self.frame.joint(n, spot, w, turns=a.axes[:1] if hinge else True, flat=flat)))
            else:
                one, two = (a, b) if self._finer(a, common) >= self._finer(b, common) else (b, a)
                rows = self._rows(one, common)
                same = abs(one.axes[2] @ two.axes[2]) > 0.9
                for n in rows:
                    spot, w = self._spot(two, self.frame.nodes[n])
                    self.joints.append((one, two, self.frame.joint(n, spot, w, turns=not hinge, flat=two.axes[2] if same else None)))
                if not rows:                            # they cross at an angle to the grids of both
                    mid = common.mean(0)
                    way = np.linalg.svd(common - mid, full_matrices=False)[2][0]
                    far = (common - mid) @ way
                    for x in np.linspace(far.min(), far.max(), max(round(np.ptp(far) / one.span), 1) + 1) if np.ptp(far) > one.span else (0.0,):
                        n = self.frame.node(mid + way * x)
                        for p in (one, two):
                            self.joints.append((p, two if p is one else one, self.frame.joint(n, *self._spot(p, mid + way * x), turns=not hinge)))

    def _fasten(self, j, common):
        """A joint with fasteners gives a little. Returns False where a piece lies along the other: its many points hold as without them."""
        ends, mid, crossed = [], j.middle(), j.a.kind == j.b.kind == 'BEAM' and abs(j.a.axes[0] @ j.b.axes[0]) < 0.9
        for p, other in ((j.a, j.b), (j.b, j.a)):
            if p.kind == 'BEAM':
                if not crossed and len(self._places(p, other, common)) > 1:
                    return False
                ends.append((p.nodes[self._nearest(p, (mid - p.center) @ p.axes[0])], None))
            else:
                spot, w = self._spot(p, mid)
                ends.append((spot, w))
        f, axes, one, two = self.frame, np.array([j.u, j.v, j.n]), j.a, j.b
        if ends[0][1] is not None:                      # the first side of a joint is always a single point
            if ends[1][1] is not None:
                return False
            ends, one, two = ends[::-1], two, one
        (n, _), (m, w) = ends
        self.joints.append((one, two, f.joint(n, m, w, stiff=np.concatenate(j.stiffness()), dirs=axes, turns=axes, at=mid)))
        return True

    def _under(self, p, other, common):
        """Points of a beam at a contact: one where it is short, and all along it where the two lie on each other."""
        places = self._places(p, other, common)
        some = {self._nearest(p, x) for x in places}
        if len(places) > 1:
            a, b = self._reach(p, common)
            some |= {k for k, x in enumerate(p.at) if a - 1e-6 <= x <= b + 1e-6}
        return sorted(some)

    @staticmethod
    def _shares(p, some, a, b):
        """[(point of a beam, the length around it)] for what goes on from a to b."""
        return [(k, max((b if k == some[-1] else (p.at[k] + p.at[k + 1]) / 2) - (a if k == some[0] else (p.at[k - 1] + p.at[k]) / 2), 0.0)) for k in some]

    def _finer(self, p, common):
        return len(self._rows(p, common))

    def _stand(self, p, s, common):
        """On the ground, or on something that never gives way."""
        dofs = (0, 1, 2) if p.pinned else (0, 1, 2, 3, 4, 5)
        if p.kind == 'BEAM':
            some = self._under(p, s, common)
            if len(some) > 1:                           # it lies on it, and can't sag or turn there
                wide, stiff = self._width(p, common), self._push_back(s)
                a, b = self._reach(p, common)
                p.bed.append((float(p.at[some[0]]), float(p.at[some[-1]])))
                for (k, share) in self._shares(p, some, a, b):
                    self.frame.bed(p.nodes[k], stiff * wide * share, p.axes[0], stiff * wide ** 3 / 12 * share)
                p.held = True
                return
            for k in some:
                n = p.nodes[k]
                if p.pinned and not p.stands:           # it can bend freely over the edge, but not roll over
                    rock = self.frame.node(self.frame.nodes[n])
                    self.frame.hold(rock, (0, 1, 2, 3, 4, 5))
                    self.frame.joint(n, rock, turns=p.axes[:1])
                    p.edge.add(n)
                    continue
                self.frame.hold(n, dofs)
                if p.pinned and p.stands:
                    self.frame.hold(n, (5,))
        else:
            rows = self._rows(p, common)
            if not rows:
                spot, _w = self._spot(p, common.mean(0))
                rows = [spot[int(np.argmax(_w))]]
            if not p.stands and abs(p.axes[2][2]) > 0.9 and len(rows) > 3:      # a slab that lies on it
                share = dict.fromkeys(rows, 0.0)
                for i, j in p.cells:
                    for n in (p.net[i, j], p.net[i + 1, j], p.net[i, j + 1], p.net[i + 1, j + 1]):
                        if int(n) in share:
                            share[int(n)] += (p.us[i + 1] - p.us[i]) * (p.vs[j + 1] - p.vs[j]) / 4
                for n, area in share.items():
                    if area > 0:
                        self.frame.bed(n, self._push_back(s) * area)
                p.held = True
                return
            for n in rows:
                self.frame.hold(n, dofs)
        p.held = True

    # ---- weights

    def _rest(self):
        """Puts every weight on what is under it, the highest first, so that a stack adds up."""
        self.resting = []                               # (weight, [(node or None, share, plate nodes, shares)])
        order = sorted(self.weights, key=lambda w: -(w.middle[2]))
        carried = {id(w): [(w, 1.0)] for w in order}    # whose mass a weight passes on
        for w in order:
            low = min(w.corners()[:, 2])
            below, above = [], []
            for p in [*self.solid, *order, *self.supports]:
                if p is w:
                    continue
                common = overlap(w, p, self.gap)
                if common is None:
                    continue
                spread = common[:, :2].max(0) - common[:, :2].min(0)
                area = float(max(spread[0], 1e-3) * max(spread[1], 1e-3))
                (below if common[:, 2].mean() <= w.middle[2] else above).append((p, common, area))
                if p.kind == 'WEIGHT' and common[:, 2].mean() > w.middle[2]:
                    above.pop()
            under = below or above
            if not under:
                self.notes.append(('AIR', w.name))
                continue
            total = sum(area for _p, _c, area in under)
            w.on = [p.name for p, _c, _a in under]
            for p, common, area in under:
                share = area / total
                if p.kind == 'WEIGHT':
                    if p in order[order.index(w) + 1:] or p.middle[2] < w.middle[2]:
                        carried[id(p)] += [(o, k * share) for o, k in carried[id(w)]]
                    continue
                if p.kind == 'SUPPORT':
                    continue
                spots = self._spots(p, common)
                for o, k in carried[id(w)]:
                    self.resting.append((o, k * share, spots))

    def _spots(self, p, common):
        """[(node, share)] of a load that lies on a contact."""
        out = {}
        if p.kind == 'BEAM':
            a, b = self._along(p, common)
            some = [k for k, x in enumerate(p.at) if a - 1e-6 <= x <= b + 1e-6] or [self._nearest(p, (a + b) / 2)]
            if len(some) == 1:
                return [(p.nodes[some[0]], 1.0)]
            for k, share in self._shares(p, some, a, b):
                out[p.nodes[k]] = share
            total = sum(out.values())
            return [(n, v / total) for n, v in out.items()] if total > 0 else [(n, 1 / len(out)) for n in out]
        box = (common - p.corner) @ p.axes[:2].T
        low, high = box.min(0), box.max(0)
        n = [max(math.ceil((high[k] - low[k]) / p.span * 2), 1) for k in (0, 1)]
        for i in range(n[0]):
            for j in range(n[1]):
                at = p.corner + p.axes[0] * (low[0] + (i + 0.5) / n[0] * (high[0] - low[0])) + p.axes[1] * (low[1] + (j + 0.5) / n[1] * (high[1] - low[1]))
                nodes, w = self._spot(p, at)
                for a, s in zip(nodes, w):
                    out[a] = out.get(a, 0.0) + s / (n[0] * n[1])
        return list(out.items())

    def push_at(self, at, force):
        """A force at a place, on the nearest beam or plate. For arrows."""
        best = None
        for p in self.solid:
            away = np.abs((at - p.middle) @ p.axes.T) - p.half
            far = float(np.linalg.norm(np.maximum(away, 0)))
            if best is None or far < best[0]:
                best = far, p
        if best is None:
            return None
        p = best[1]
        if p.kind == 'BEAM':
            x = min(max(float((at - p.center) @ p.axes[0]), 0), p.long)
            k = min(max(int(np.searchsorted(p.at, x)) - 1, 0), len(p.at) - 2)
            w = (x - p.at[k]) / (p.at[k + 1] - p.at[k])
            spots = [(p.nodes[k], 1 - w), (p.nodes[k + 1], w)]
        else:
            nodes, w = self._spot(p, at)
            spots = list(zip(nodes, w))
        self.pushes.append((np.asarray(force, float), spots))
        return p.name

    # ---- the answer

    def solve(self, masses_now=None, pushes=(), buckling=True):
        """masses_now: {name of a weight: kg}. Only the first time takes long."""
        finish(self.solving(masses_now, pushes, buckling))
        return self

    def solving(self, masses_now=None, pushes=(), buckling=True):
        """The same in short steps."""
        f = self.frame
        f.push, self.pushes = {}, []
        now = masses_now or {}
        side = np.array([self.side[0], self.side[1], -1.0]) * G
        for w, share, spots in self.resting:
            force = side * (now.get(w.name, w.mass or 0.0)) * share
            for n, k in spots:
                f.load(n, force * k)
        for at, force in pushes:
            self.push_at(np.asarray(at, float), force)
        for force, spots in self.pushes:
            for n, k in spots:
                f.load(n, force * k)
        self.ok = bool(self.solid)
        if not self.ok:
            return
        yield from f.solving()
        self.loose, factor = self._moving(), None
        if buckling and not self.loose:
            found = yield from f.buckles()
            if found:
                factor, self.wave = found[0]
        self.factor = factor
        self.carried = float(f.loads()[:, 2].sum())
        self.stood = float(f.react[:, 2].sum())
        for p in self.solid:
            yield
            if p.kind == 'BEAM' and p.bed:              # where it really rests, now that it could lift off
                on = [n in f.rests and (f.rests[n] or f.u[n, 2] < 1e-4) for n in p.nodes]
                p.rests = [(float(p.at[k]), float(p.at[k + 1])) for k in range(len(on) - 1) if on[k] and on[k + 1]]
                p.lifts = max([f.u[n, 2] for n in p.nodes if n in f.rests and not f.rests[n]] or [0.0]) > 1e-4
            else:
                p.rests, p.lifts = [], False
            (self._judge_beam if p.kind == 'BEAM' else self._judge_plate)(p)
        for j in self.fixed:
            yield
            j.links = self._links(j)
            if not j.fault:
                j.judge(self._pushes(j))
        for p in self.solid:
            self._judge_holes(p)
        self.use = max(p.use for p in self.solid)
        self.joint_use = max([j.use for j in self.fixed if not j.fault] or [0.0])
        self.sway = float(np.linalg.norm(f.u[:, :3], axis=1).max())

    def _moving(self):
        """Names of the pieces that nothing holds, or that a push would tip over."""
        out = []
        for layer, way in self.frame.loose:
            share = np.linalg.norm(way.reshape(-1, 6), axis=1)
            nodes = {layer[k] for k in np.flatnonzero(share > 0.3 * share.max())}
            out += [p.name for p in self.solid if nodes & set(p.nodes if p.kind == 'BEAM' else p.net[p.net >= 0].tolist())]
        return list(dict.fromkeys(out))

    def _judge_beam(self, p):
        """Stress at points along it and the share of what is allowed."""
        f, m = self.frame, p.stuff
        x, rows, shapes = [], [], []
        for k, e in enumerate(p.beams):
            t = np.linspace(0, p.at[k + 1] - p.at[k], 5)
            rows.append(f.inside(e, t))
            x.append(p.at[k] + t)
            shapes += [self._shape_at(p, (p.at[k] + p.at[k + 1]) / 2)] * 5
        p.x, p.force = np.concatenate(x), np.concatenate(rows, 1)
        N, Vy, Vz, T, My, Mz = p.force
        area = np.array([s.area for s in shapes])
        high = np.array([s.high for s in shapes])
        wide = np.array([s.wide for s in shapes])
        iy, iz = np.array([s.iy for s in shapes]), np.array([s.iz for s in shapes])
        axial = N / area
        cut = ~self._straight_through(p, p.x)
        slide = np.hypot(np.abs(Vz) * [s.slide_z for s in shapes], np.abs(Vy) * [s.slide_y for s in shapes]) * cut + np.abs(T) * [s.twist for s in shapes]
        if m.bars:                                      # ACI 318: an even share over the depth, and stirrups carry the twist
            slide = np.hypot(Vy, Vz) / (0.9 * area) * cut
        edges = np.stack([-My * h / iy - Mz * w / iz for h in high.T for w in wide.T]) if not getattr(p.shape, 'round', False) else None
        p.stress_high, p.stress_low = axial + edges.max(0), axial + edges.min(0)
        p.slide = slide
        marks = sorted({0.0, p.long, *(round(v, 6) for v in p.links)})
        spans = [y - x for x, y in zip(marks, marks[1:]) if not any(a - 1e-3 <= x and y <= b + 1e-3 for a, b in self._joined(p.rests))]
        p.free = float(max(spans)) if spans else 0.0
        radius = min(p.shape.radius)
        p.slim = p.free / radius
        use, reach = self._beam_shares(p, m, axial, edges, area, shapes, My, Mz)
        p.uses = np.maximum(use, slide / m.slide)
        p.slide_use, p.reach = float((slide / m.slide).max()), reach
        p.use = float(p.uses.max())
        if m.other:
            p.use_other = float(np.maximum(self._beam_shares(p, m.other, axial, edges, area, shapes, My, Mz)[0], slide / m.other.slide).max())
        p.moves = f.u[p.nodes]
        chord = p.moves[0, :3] + (p.moves[-1, :3] - p.moves[0, :3]) * (p.at / p.long)[:, None]
        bow = p.moves[:, :3] - chord
        p.sag = float(np.linalg.norm(bow - np.outer(bow @ p.axes[0], p.axes[0]), axis=1).max())
        p.shift = float(np.linalg.norm(p.moves[:, :3], axis=1).max())

    @staticmethod
    def _beam_shares(p, m, axial, edges, area, shapes, My, Mz):
        """The share of the strength that pulling, pressing and bending use at each point, and what it takes when pressed."""
        reach = masses.allowed_push(m, p.free, min(p.shape.radius))
        if m.bars:                                      # reinforced concrete: moments against the bars
            box = [(s.wide[1] - s.wide[0], s.high[1] - s.high[0]) for s in shapes]
            strong = np.array([masses.bar_moment(m, a, b) for a, b in box])
            weak = np.array([masses.bar_moment(m, b, a) for a, b in box])
            pull = np.maximum(axial, 0) * area / (0.9 * 2 * m.bars * area * m.gives / 1.6)
            use = np.maximum(-axial, 0) / reach + pull + np.abs(My) / strong + np.abs(Mz) / weak
        else:
            bent = edges.max(0)
            use = np.where(axial > 0, axial / m.pull, -axial / reach) + bent / m.bend
            if m.group == "Mineral":                    # brick: what pressing leaves of the pull, and the pressed side
                use = np.maximum((axial + bent) / m.pull, -axial / reach + bent / (m.push * 4 / 3))
        return use, reach

    def wrench(self, index, at):
        """(force, moment) on the first piece of a joint of the frame, about a place."""
        f, j = self.frame, self.frame.joints[index]
        gap = j['gap'] @ np.concatenate([f.u[n] for n in (j['a'], *j['b'])])
        hold = -j['hard'] * gap
        n = len(j['dirs'])
        force = hold[:n] @ j['dirs']
        here = j['at'] if j['at'] is not None else sum(w * f.nodes[k] for w, k in zip(j['w'], j['b']))
        return force, hold[n:] @ j['turns'] + np.cross(here - at, force), here

    def _links(self, j):
        return [k for a, b, k in self.joints if {a.name, b.name} == set(j.names)]

    def suggest(self, joint, kind):
        """The fewest fasteners of a kind for a contact, as a fasten.Way, or None."""
        c = joint.copy()
        c.links = self._links(c)
        return fasten.suggest(c, kind, self._pushes, self.least(c))

    @staticmethod
    def least(joint):
        """Along a board there is at least one fastener each foot, as floors have."""
        long = float(max(joint.size)) / masses.FOOT
        return math.ceil(long) + 1 if long > 2 else 1

    def _pushes(self, j):
        """What each fastener of a joint takes: rows (along u, along v, pull)."""
        crossed = j.a.kind == j.b.kind == 'BEAM' and abs(j.a.axes[0] @ j.b.axes[0]) < 0.9
        if crossed or len(j.links) < 2 or max(j.size) < 2 * min(j.size):
            return j.share(*self.carried_by(j, j.middle()))
        rows, axes = np.zeros((len(j.spots), 3)), np.array([j.u, j.v, j.n])
        places = np.array(j.spots)
        for index in j.links:                           # one piece lies along the other: every part of the load goes to the fasteners nearest to it
            one = next(a for a, _b, k in self.joints if k == index)
            force, _moment, here = self.wrench(index, j.mid)
            far = np.abs((places - here) @ axes[int(j.size[1] > j.size[0])])
            near = far < far.min() + 1e-3
            rows[near] += axes @ force * (1 if one is j.a else -1) / near.sum()
        rows[:, 2] = np.maximum(rows[:, 2], 0)
        return rows

    def carried_by(self, j, at):
        """(force, moment) on piece a of a joint, about a place."""
        total = np.zeros((2, 3))
        for a, _b, index in self.joints:
            if index in j.links:
                force, moment, _here = self.wrench(index, at)
                total += np.array([force, moment]) * (1 if a.name == j.a.name else -1)
        return total[0], total[1]

    def contacts(self):
        """Every place where two pieces touch, as a fasten.Joint, those with fasteners as they are."""
        have = {j.names: j for j in self.fixed}
        out = []
        for a, b, common in self.touches:
            if b.kind != 'SUPPORT':
                out.append(have.get(tuple(sorted((a.name, b.name)))) or fasten.Joint(a, b, common, self.gap))
        return out

    def _judge_holes(self, p):
        """Where bolts go through a piece, less of it is left to carry (NDS 3.1.2, AISC 360 D2 and F13)."""
        p.weak = []                                     # (place along it, share of its strength used there, share of the cut that is left)
        holes = [h for j in self.fixed if p in (j.a, j.b) for h in j.holes(p)]
        if p.kind != 'BEAM' or not holes:
            return
        s, m = p.shape, p.stuff
        at = np.array([[(h[0] - p.center) @ d for d in p.main] for h in holes])
        for x in sorted({round(float(v), 4) for v in at[:, 0]}):
            area, iy, iz = s.area, s.iy, s.iz
            for (_, wide, deep, into), (hx, y, z) in zip(holes, at):
                if abs(hx - x) < wide:                  # holes side by side count together
                    dy, dz = abs(into @ p.main[1]) * deep + abs(np.cross(into, p.main[0]) @ p.main[1]) * wide, abs(into @ p.main[2]) * deep + abs(np.cross(into, p.main[0]) @ p.main[2]) * wide
                    if abs(into @ p.main[0]) > 0.7:
                        dy = dz = wide
                    area, iy, iz = area - dy * dz, iy - dy * dz * (z * z + dz * dz / 12), iz - dy * dz * (y * y + dy * dy / 12)
            left = max(area / s.area, 0.05), max(iy / s.iy, 0.05), max(iz / s.iz, 0.05)
            N, _Vy, _Vz, _T, My, Mz = (float(np.interp(x, p.x, v)) for v in p.force)
            far = float(np.abs(s.high).max()), float(np.abs(s.wide).max())
            bend = abs(My) * far[0] / (s.iy * left[1]) + abs(Mz) * far[1] / (s.iz * left[2])
            pull, limit = abs(N) / (s.area * left[0]), (m.pull if N > 0 else m.push, m.bend)
            if m.group == 'Metal':                      # at a hole steel may come close to tearing, as the rest of the piece still doesn't stretch
                strong = fasten.STEEL.get(p.material if isinstance(p.material, str) else None, (0,))[0] * masses.KSI / 2 or m.pull
                limit = strong, strong
            use = float(pull / limit[0] + bend / limit[1])
            p.weak.append((x, use, min(left)))
            near = np.abs(p.x - x) <= max(np.abs(p.x - x).min() + 1e-6, 1.5 * holes[0][1])
            p.uses[near] = np.maximum(p.uses[near], use)
        p.use = float(p.uses.max())

    @staticmethod
    def _joined(parts):
        out = []
        for a, b in parts:
            if out and a - out[-1][1] < 1e-9:
                out[-1] = out[-1][0], b
            else:
                out.append((a, b))
        return out

    def _judge_plate(self, p):
        f, m = self.frame, p.stuff
        t = p.thick
        some = p.cell[p.cells[:, 0], p.cells[:, 1]]
        at = np.zeros((p.count[0] + 1, p.count[1] + 1, 7))
        for a, b, r, s in ((0, 0, -1, -1), (1, 0, 1, -1), (1, 1, 1, 1), (0, 1, -1, 1)):
            M, N = f.moments(some, r * 0.577, s * 0.577)            # best inside, then carried to the corners
            at[p.cells[:, 0] + a, p.cells[:, 1] + b] += np.concatenate((M, N, np.ones((len(M), 1))), 1)
        count = np.maximum(at[..., 6:], 1)
        M, N = at[..., :3] / count, at[..., 3:6] / count
        p.bent, p.flow = M, N
        most, use = 0.0, 0.0
        for sign in (1, -1):
            s = N / t + sign * 6 * M / t ** 2
            mid, r = (s[..., 0] + s[..., 1]) / 2, np.hypot((s[..., 0] - s[..., 1]) / 2, s[..., 2])
            a, b = mid + r, mid - r
            most = np.maximum(most, np.maximum(abs(a), abs(b)))
            if m.group in {"Metal", "Plastic"}:
                use = np.maximum(use, np.sqrt(a * a - a * b + b * b) / m.bend)
            elif m.group == "Wood":
                use = np.maximum(use, np.maximum(abs(a), abs(b)) / m.bend)
            elif not m.bars:
                use = np.maximum(use, np.maximum(np.maximum(a, 0) / m.pull, np.maximum(-b, 0) / m.push))
        if m.bars:                                      # Wood and Armer: the bars also take the twist
            reach = masses.bar_moment(m, 1.0, t)
            press = np.maximum(-(N[..., 0] + N[..., 1]) / 2 + np.hypot((N[..., 0] - N[..., 1]) / 2, N[..., 2]), 0) / t
            use = np.maximum(abs(M[..., 0]), abs(M[..., 1])) + abs(M[..., 2])
            use = use / reach + press / masses.allowed_push(m, min(p.size[:2]), t / math.sqrt(12))
        p.uses, p.stress, p.use = use, most, float(use.max())
        if m.other:
            p.use_other = p.use * m.bend / m.other.bend
        nodes = p.net[p.net >= 0]
        p.moves = np.zeros((*p.net.shape, 6))
        p.moves[p.net >= 0] = f.u[nodes]
        p.shift = float(np.linalg.norm(f.u[nodes, :3], axis=1).max())
        out = f.u[nodes, :3] @ p.axes[2]
        p.sag = float(out.max() - out.min())
        p.reach = m.bend

    # ---- for drawing

    def moved(self, p, points):
        """Where points of a piece go, and the share of strength used there: (movements, shares)."""
        points = np.asarray(points, float)
        if p.kind == 'BEAM':
            x = np.clip((points - p.center) @ p.axes[0], 0, p.long)
            k = np.clip(np.searchsorted(p.at, x) - 1, 0, len(p.at) - 2)
            L = p.at[k + 1] - p.at[k]
            w = ((x - p.at[k]) / L)[:, None]
            a, b = p.moves[k], p.moves[k + 1]
            u = a[:, :3] * (1 - w) + b[:, :3] * w
            turn = a[:, 3:] * (1 - w) + b[:, 3:] * w
            # A bent line between two nodes: their turning adds a cubic
            d = p.axes[0]
            slope0 = np.cross(a[:, 3:], d) - (b[:, :3] - a[:, :3]) / L[:, None]
            slope1 = np.cross(b[:, 3:], d) - (b[:, :3] - a[:, :3]) / L[:, None]
            u = u + L[:, None] * (w * (1 - w) ** 2 * slope0 - w * w * (1 - w) * slope1)
            arm = points - (p.center + np.outer(x, d))
            share = np.interp(x, p.x, p.uses)
            return u + np.cross(turn, arm), share
        q = points - p.corner
        (i, r), (j, s) = self._where(p.us, q @ p.axes[0]), self._where(p.vs, q @ p.axes[1])
        r, s = r[:, None], s[:, None]
        field = np.concatenate((p.moves, p.uses[..., None]), 2)
        got = (field[i, j] * (1 - r) * (1 - s) + field[i + 1, j] * r * (1 - s) + field[i + 1, j + 1] * r * s + field[i, j + 1] * (1 - r) * s)
        arm = p.axes[2] * (q @ p.axes[2])[:, None]
        return got[:, :3] + np.cross(got[:, 3:6], arm), got[:, 6]
