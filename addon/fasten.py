# SPDX-License-Identifier: GPL-3.0-or-later
"""Nails, screws, lag screws and bolts: how much a joint holds, where it is stressed, and whether the wood is likely to split. SI units. No bpy.

Wood follows the National Design Specification (NDS 2018, allowable stress design): the yield modes of 12.3, pull-out of 12.2, the distances of
12.5 and of the commentary's table for nails, tear-out of appendix E and the shear beside a joint of 3.4.3. Bolts between two pieces of steel
follow AISC 360 J3. Joints give a little, with the slip of Eurocode 5, table 7.1. Friction is left out, as both standards do.
Inside of the formulas are inches, pounds and psi, as the NDS writes them.
"""
import math

import numpy as np

from .masses import INCH, LB, PSI

KINDS = {'NAIL': ("Nails", "Quick, and best when the load slides one board past the other. Weak when pulled straight out"),
         'SCREW': ("Wood Screws", "Hold well against pulling out, but are more brittle than nails"),
         'LAG': ("Lag Screws", "Thick screws with a hexagon head. The hole is always drilled first"),
         'BOLT': ("Bolts", "Go all the way through, with a nut and washers. The strongest, also for steel")}
# Specific gravity (NDS table 12.3.3A) and what the wood takes when pressed across its grain (psi, NDS supplement)
WOOD = {'FIR': (0.50, 625), 'PINE': (0.55, 565), 'SPF': (0.42, 425), 'GLULAM': (0.50, 650)}
# Tensile strength of steel (ksi), and how hard a dowel can press on it when it is fixed to wood, as a share of that (NDS appendix I)
STEEL = {'STEEL': (65, 1.5), 'MILD': (58, 1.5), 'HIGH': (80, 1.5), 'HSS': (62, 1.375), 'PIPE': (60, 1.5)}
MODES = {'Im': "The wood that holds the tip gets crushed", 'Is': "The wood under the head gets crushed", 'II': "The fastener tilts and crushes the wood on both sides",
         'IIIm': "The fastener bends once, and the wood at the tip gets crushed", 'IIIs': "The fastener bends once, and the wood under the head gets crushed",
         'IV': "The fastener bends twice, like an S"}
WASHER = {0.25: 0.734, 0.3125: 0.875, 0.375: 1.0, 0.5: 1.375, 0.625: 1.75, 0.75: 2.0, 0.875: 2.25, 1.0: 2.5}     # standard cut washers
LEAN = math.radians(30)     # how far a nail that goes in at an angle leans, NDS 12.1.6


def _part(v, most=16):
    """Inches as on a package."""
    whole, rest = divmod(round(v * most), most)
    cut = math.gcd(rest, most) if rest else 1
    return (f"{whole}-" if whole and rest else str(whole) if whole else "") + (f"{rest // cut}/{most // cut}" if rest else "")


class Size:
    """One fastener that is sold. Inches. root: thickness at the thread, yields: psi at which it bends for good, tip: length of its point."""

    def __init__(self, key, kind, name, thick, long, head, root=None, tip=0.0, thread=0.0):
        self.key, self.kind, self.name, self.thick, self.long, self.head = key, kind, name, thick, long, head
        self.root, self.tip, self.thread, self.big = root or thick, tip, thread, thick >= 0.25
        self.washer = WASHER[thick] if self.big else head
        if self.big:
            self.yields = {0.25: 70000, 0.3125: 60000}.get(thick, 45000) if kind == 'LAG' else 45000
        else:
            self.yields = 100000 if thick <= 0.142 else 90000 if thick <= 0.177 else 80000 if thick <= 0.236 else 70000

    @property
    def title(self):
        return f"{self.name} " + {'NAIL': "nail", 'SCREW': "wood screw", 'LAG': "lag screw", 'BOLT': "bolt"}[self.kind]

    @property
    def note(self):
        return f"{self.thick:.3g} in thick, " + (f"{_part(self.long)} in long" if self.long else "as long as it has to be")


def _library():
    out = [Size(f'NAIL:{key}', 'NAIL', name, d, long, head) for key, name, d, long, head in (         # NDS table L4, and nails of nail guns
        ('6d', "6d common", 0.113, 2, 0.266), ('8d', "8d common", 0.131, 2.5, 0.281), ('GUN', "Framing gun", 0.131, 3.25, 0.281),
        ('10d', "10d common", 0.148, 3, 0.312), ('16dS', "16d sinker", 0.148, 3.25, 0.344), ('16d', "16d common", 0.162, 3.5, 0.344), ('20d', "20d common", 0.192, 4, 0.406))]
    for gauge, d, root, head, longs in ((8, 0.164, 0.131, 0.332, (1.25, 1.625, 2, 2.5, 3)), (10, 0.190, 0.152, 0.385, (2, 2.5, 3, 3.5)), (12, 0.216, 0.171, 0.438, (2.5, 3, 4))):  # table L3
        out += [Size(f'SCREW:{gauge}x{v:g}', 'SCREW', f"#{gauge} x {_part(v)}", d, v, head, root, thread=2 / 3 * v) for v in longs]
    for d, root, tip, longs in ((0.25, 0.173, 5 / 32, (2, 3, 4)), (0.3125, 0.227, 3 / 16, (3, 4)), (0.375, 0.265, 7 / 32, (3, 4, 5, 6)), (0.5, 0.371, 5 / 16, (3, 4, 5, 6, 8)),
                                (0.625, 0.471, 13 / 32, (4, 5, 6, 8)), (0.75, 0.579, 0.5, (5, 6, 8))):      # table L2
        out += [Size(f'LAG:{d:g}x{v:g}', 'LAG', f"{_part(d)} x {_part(v)}", d, v, 1.5 * d, root, tip, min(v / 2 + 0.5, 6)) for v in longs]
    out += [Size(f'BOLT:{d:g}', 'BOLT', f"{_part(d)} in", d, None, 1.5 * d) for d in (0.375, 0.5, 0.625, 0.75, 0.875, 1.0)]
    return {s.key: s for s in out}


SIZES = _library()


def of(kind):
    return [s for s in SIZES.values() if s.kind == kind]


# ---- one fastener (inches, pounds, psi)

def bearing(material, thick, turn=0.0):
    """How hard a dowel can press on a material (psi). turn: angle between the push and the grain."""
    if material in STEEL:
        strong, share = STEEL[material]
        return 1000 * strong * share
    g = WOOD[material][0]
    if thick < 0.25:
        return 16600 * g ** 1.84
    along, across = 11200 * g, 6100 * g ** 1.45 / math.sqrt(thick)
    s, c = math.sin(turn) ** 2, math.cos(turn) ** 2
    return along * across / (along * s + across * c)


def modes(D, lm, ls, fm, fs, fyb, turn=0.0, thick=None):
    """{yield mode: pounds} of one fastener in single shear, NDS 12.3. D: its thickness at the thread, thick: beside it, turn: the largest
    angle to the grain. Table 12.3.1B asks for the higher safety of thick ones from 1/4 in on."""
    root, re, rt = math.sqrt, fm / fs, lm / ls
    k1 = (root(re + 2 * re ** 2 * (1 + rt + rt ** 2) + rt ** 2 * re ** 3) - re * (1 + rt)) / (1 + re)
    k2 = -1 + root(2 * (1 + re) + 2 * fyb * (1 + 2 * re) * D ** 2 / (3 * fm * lm ** 2))
    k3 = -1 + root(2 * (1 + re) / re + 2 * fyb * (2 + re) * D ** 2 / (3 * fm * ls ** 2))
    if (thick or D) < 0.25:
        r1 = r2 = r3 = 2.2 if D <= 0.17 else 10 * D + 0.5
    else:
        k = 1 + 0.25 * math.degrees(turn) / 90
        r1, r2, r3 = 4 * k, 3.6 * k, 3.2 * k
    return {'Im': D * lm * fm / r1, 'Is': D * ls * fs / r1, 'II': k1 * D * ls * fs / r2, 'IIIm': k2 * D * lm * fm / ((1 + 2 * re) * r3),
            'IIIs': k3 * D * ls * fm / ((2 + re) * r3), 'IV': D ** 2 / r3 * root(2 * fm * fyb / (3 * (1 + re)))}


def pull_out(size, material, deep, end=False):
    """Pounds that one fastener takes when it is pulled straight out of the wood, NDS 12.2. deep: how far it sits in it, end: in end grain."""
    g = WOOD[material][0]
    if size.kind == 'NAIL':
        return 0.0 if end else 1380 * g ** 2.5 * size.thick * deep
    if size.kind == 'SCREW':
        return 0.0 if end else 2850 * g ** 2 * size.thick * min(size.thread, deep)
    held = max(min(size.thread, deep) - size.tip, 0.0)
    return min((0.75 if end else 1.0) * 1800 * g ** 1.5 * size.thick ** 0.75 * held, 22500 * math.pi / 4 * size.root ** 2)


def pull_through(size, material, thick):
    """Pounds until its head sinks through the piece under it. NDS 12.2.5, and with a washer what the wood takes across its grain (3.10)."""
    if material in STEEL:
        return math.inf
    g, press = WOOD[material]
    if not size.big:
        h = size.head
        return 690 * math.pi * h * g ** 2 * thick if thick <= 2.5 * h else 1725 * math.pi * h ** 2 * g ** 2
    w = size.washer
    return press * (w + 0.375) / w * math.pi / 4 * (w ** 2 - (size.thick + 1 / 16) ** 2)


def together(n, D, apart, area_m, area_s, e_m, e_s, steel=False):
    """The share that is left of n fasteners in a row along the load, since those at its ends work harder. NDS 11.3.6. in2 and psi."""
    if n < 2 or D < 0.25:
        return 1.0
    gamma = (270000 if steel else 180000) * D ** 1.5
    u = 1 + gamma * apart / 2 * (1 / (e_m * area_m) + 1 / (e_s * area_s))
    m = u - math.sqrt(u * u - 1)
    r = min(e_s * area_s / (e_m * area_m), e_m * area_m / (e_s * area_s))
    return min(m * (1 - m ** (2 * n)) / (n * ((1 + r * m ** n) * (1 + m) - 1 + m ** (2 * n))) * (1 + r) / (1 - m), 1.0)


def steel_hole(D, t, strong, clear):
    """Pounds that a bolt can press on steel of this thickness, AISC 360 J3.10. clear: from its hole to the edge or to the next hole."""
    return min(1.2 * clear * t * strong, 2.4 * D * t * strong) * 1000 / 2


# ---- a joint

class Way:
    """What the user chose for a joint. way: AUTO, FACE (straight through) or TOE (at an angle). edge: meters, 0 for as the standards ask."""

    def __init__(self, key='NAIL:16d', count=4, rows=0, way='AUTO', drilled=False, edge=0.0, flip=False):
        self.size, self.count, self.rows, self.way = SIZES[key], max(int(count), 1), int(rows), way
        self.drilled, self.edge, self.flip = bool(drilled), float(edge), bool(flip)

    @property
    def sort(self):
        return self.size.key, self.count, self.rows, self.way, self.drilled, round(self.edge, 6), self.flip


def material_of(p):
    return p.material if isinstance(p.material, str) else None


def group_of(p):
    m = material_of(p)
    return 'WOOD' if m in WOOD else 'STEEL' if m in STEEL else None


def ply(p, at, way):
    """[(from, to)] in meters: where a line from a place runs through the solid of a piece."""
    t = p.points[p.tris]
    o = at + 1.3e-5 * p.axes[0] + 0.71e-5 * p.axes[1] + 0.37e-5 * p.axes[2]         # never along the diagonal of a face
    a, e1, e2 = t[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    h = np.cross(way, e2)
    det = (e1 * h).sum(1)
    good = np.abs(det) > 1e-14
    inv = 1 / np.where(good, det, 1)
    s = o - a
    u, q = (s * h).sum(1) * inv, np.cross(s, e1)
    v, far = q @ way * inv, (e2 * q).sum(1) * inv
    hit = np.unique(np.round(far[good & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)], 7))
    return [(float(x), float(y)) for x, y in zip(hit[::2], hit[1::2])]


class Joint:
    """Where two pieces touch, and the fasteners there. After judge() it knows how hard each one works."""

    def __init__(self, a, b, common, gap):
        self.a, self.b, self.way, self.fault, self.spots, self.links, self.use = a, b, None, "", [], [], 0.0
        flats = [d for p in (a, b) for d in p.axes]
        k = int(np.argmin([float(np.ptp(common @ d)) for d in flats]))
        n, other = flats[k], b if k < 3 else a
        self.n = n = n if n @ (b.middle - a.middle) >= 0 else -n        # from a to b
        self.square = max(abs(other.axes @ n)) > 0.999                  # both have a flat face there
        thin = a if self._deep(a) <= self._deep(b) else b
        u = next(d for d in thin.axes if abs(d @ n) < 0.8)              # its fibers, or its longer side
        u = u - n * (u @ n)
        self.u = u / np.linalg.norm(u)
        self.v = np.cross(n, self.u)
        mid = common.mean(0)
        flat, out = (common - mid) @ np.array([self.u, self.v]).T, (common - mid) @ n
        self.low, self.high = flat.min(0) + gap, flat.max(0) - gap      # the contact was found a little larger than it is
        for i in (0, 1):
            if self.high[i] <= self.low[i]:
                self.low[i] = self.high[i] = (self.low[i] + self.high[i]) / 2
        self.mid = mid + n * (out.max() + out.min()) / 2
        self.size = self.high - self.low

    @property
    def names(self):
        return tuple(sorted((self.a.name, self.b.name)))

    def copy(self):
        twin = Joint.__new__(Joint)
        twin.__dict__.update(self.__dict__)
        return twin

    def _deep(self, p):
        return 2 * float(np.abs(p.axes @ self.n) @ p.half)

    def cannot(self):
        """Why no fasteners fit here, or nothing."""
        if not self.square:
            return "The two pieces meet at an angle. Fasteners work here only between flat faces"
        if min(self.size) < 0.012:
            return "They only touch along an edge. Let their faces lie on each other"
        for p in (self.a, self.b):
            if group_of(p) is None:
                return f"SimBlend has no published rules for fasteners in {p.stuff.name} yet"
        for p, d in ((self.a, -self.n), (self.b, self.n)):
            if group_of(p) == 'STEEL' and abs(float(p.axes[0] @ self.n)) > 0.7 and self._ply(p, d) > 6:
                return f"The end of {p.name} has nothing to bolt through. A real one has a plate welded on there, so it counts as welded"
        return ""

    def at(self, u, v):
        return self.mid + self.u * u + self.v * v

    # ---- which way they go in

    def _ply(self, p, d):
        """How thick a piece is at the joint, in inches. Of a steel profile only the flange or wall there."""
        deep = self._deep(p)
        if len(p.tris) == 12 or group_of(p) == 'WOOD':                  # a box
            return deep / INCH
        mid = (self.low + self.high) / 2
        for shift in ((0.0, 0.0), (0.3, 0.0), (0.0, 0.3), (-0.3, 0.0), (0.0, -0.3)):        # beside the web of a beam
            solid = [(x, y) for x, y in ply(p, self.at(*(mid + self.size * shift)) - d * 0.05, d) if y > 0.051]
            if solid:
                deep = min(deep, max(solid[0][1] - solid[0][0], 5e-4))
        return deep / INCH

    def plan(self, way):
        """Take this choice, find out how the fasteners go in, and put each in its place. fault says why it can't be."""
        self.way, self.fault, self.spots, self.toe, s = way, self.cannot(), [], False, way.size
        if self.fault:
            return self
        t = {self.a.name: self._ply(self.a, -self.n), self.b.name: self._ply(self.b, self.n)}
        a, b = (self.a, self.b) if t[self.a.name] <= 1.02 * t[self.b.name] else (self.b, self.a)        # the head goes to the thinner one
        kinds = group_of(a), group_of(b)
        if s.kind == 'BOLT':
            a, b = (b, a) if way.flip else (a, b)
            if way.way == 'TOE':
                self.fault = "Bolts go straight through. Only nails and screws can go in at an angle"
            elif t[a.name] + t[b.name] > 24:
                self.fault = "A bolt would have to go through more than 24 in here. Use nails or screws at an angle"
            self._set(a, b, t, math.inf)
        elif kinds == ('STEEL', 'STEEL'):
            self.fault = "Only bolts hold steel to steel"
        else:
            if kinds == ('WOOD', 'STEEL') or way.flip and kinds == ('WOOD', 'WOOD'):
                a, b = b, a
            least = (4 if s.kind == 'LAG' else 6) * s.thick             # NDS 12.1.4 to 12.1.6
            straight = [(x, y) for x, y in ((a, b), (b, a)) if s.long - t[x.name] >= least - 1e-6 and group_of(y) == 'WOOD']
            if way.way != 'TOE' and straight and (straight[0][0] is a or not way.flip):
                a, b = straight[0]
                self._set(a, b, t, s.long - t[a.name])
            elif way.way != 'FACE' and s.kind != 'LAG' and group_of(a) == group_of(b) == 'WOOD':
                if not way.flip and self.grain(b) is None and self.grain(a) is not None:
                    a, b = b, a                                         # at the end of the fibers there is little for its tip to hold
                self.toe = True
                self._set(a, b, {**t, a.name: s.long / 3}, s.long * math.cos(LEAN) - s.long / 3)
            else:
                need = t[a.name] + least
                more = [x for x in of(s.kind) if x.long >= t[a.name] + (4 if s.kind == 'LAG' else 6) * x.thick]
                self.fault = f"Too short. It has to be at least {_part(math.ceil(need * 8) / 8)} in long to hold in the second piece" \
                    + (f". A {more[0].title} would do" if more else ". Take a bolt instead")
        if not self.fault:
            self._lay()
        return self

    def _set(self, side, main, t, reach):
        """side: the piece under the head. t: thicknesses in inches. reach: how far the tip gets into the other one."""
        s = self.way.size
        self.side, self.main, self.ts, self.tm = side, main, t[side.name], t[main.name]
        self.into = self.n if side is self.a else -self.n
        self.out = reach > self.tm + 1e-6 and s.kind != 'BOLT'          # the tip comes out at the back
        self.deep = self.lm = min(reach, self.tm)
        if not self.out and s.kind == 'LAG':
            self.lm -= s.tip
        if not self.out and not s.big:
            self.lm -= s.thick                                          # half of its point, as in the examples of the American Wood Council
        self.drilled = self.way.drilled or s.big

    def grain(self, p):
        """The direction of its fibers in the plane of the joint, or None at the end of the fibers and in steel."""
        if group_of(p) != 'WOOD':
            return None
        g = p.axes[0] - self.n * (p.axes[0] @ self.n)
        return g / np.linalg.norm(g) if np.linalg.norm(g) > 0.7 else None

    # ---- where they sit

    @staticmethod
    def _across(push, g):
        long = float(np.linalg.norm(push))
        return math.sqrt(max(1 - (push @ g / long) ** 2, 0)) if long > 1e-9 else 0.0

    def _needs(self, p, push=None):
        """What the standards ask for in this piece, in inches: (to an end that it is pushed to, to another end, to an edge, to an edge that it
        is pushed to, apart along the fibers, apart across them). push: force on it in the plane."""
        s, D = self.way.size, self.way.size.thick
        if group_of(p) == 'STEEL':                                      # AISC J3.3 and table J3.4
            e = {0.375: 0.625, 0.5: 0.75, 0.625: 0.875, 0.75: 1.0, 0.875: 1.125, 1.0: 1.25}.get(D, 1.5 * D)
            return e, e, e, e, 3 * D, 3 * D
        g = self.grain(p)
        crosswise = g is not None and push is not None and self._across(push, g) > 0.7
        if s.big:                                                       # NDS 12.5.1
            return 7 * D, 4 * D, 1.5 * D, 4 * D, 4 * D, 4 * D if crosswise else 1.5 * D if g is not None else 4 * D
        if 'STEEL' in (group_of(self.a), group_of(self.b)):             # commentary, tables C12.1.5.7 and C12.1.6.6
            row = (5, 3, 2.5, 2.5, 5, 2.5) if self.drilled else (10, 5, 2.5, 2.5, 10, 5 if crosswise else 3)
        else:
            row = (10, 5, 2.5, 2.5, 10, 5 if crosswise else 3) if self.drilled else (15, 10, 2.5, 2.5, 15, 10 if crosswise else 5)
        return tuple(k * D for k in row)

    def _faces(self, p, at):
        """[(direction, inches from a place to that side of the piece, whether it is an end of the fibers)]"""
        out, g = [], self.grain(p)
        for k, d in enumerate(p.axes):
            if abs(d @ self.n) < 0.5:
                x = float((at - p.middle) @ d)
                out += [(d * sign, (p.half[k] - sign * x) / INCH, g is not None and abs(d @ g) > 0.7) for sign in (1, -1)]
        return out

    def _lay(self):
        s, w, size = self.way.size, self.way, self.size / INCH
        need, less, apart = [[0.0, 0.0], [0.0, 0.0]], [[0.0, 0.0], [0.0, 0.0]], [0.0, 0.0]
        for p in (self.a, self.b):
            to_end, end, edge, _pushed, along, across = self._needs(p)
            g = self.grain(p)
            for i, d in enumerate((self.u, self.v)):
                fibers = g is not None and abs(d @ g) > 0.7
                apart[i] = max(apart[i], along if fibers else across)
                for j, sign in enumerate((-1, 1)):
                    uv = (self.low + self.high) / 2
                    uv[i] = (self.low, self.high)[j][i]
                    slack = [far for e, far, _end in self._faces(p, self.at(*uv)) if e @ d * sign > 0.7]
                    slack = slack[0] if slack else 0.0
                    need[i][j], less[i][j] = max(need[i][j], (to_end if fibers else edge) - slack), max(less[i][j], (end if fibers else edge) - slack)
        need = [a if sum(a) < size[i] else b for i, (a, b) in enumerate(zip(need, less))]       # room for a pull towards the end only where there is some
        if self.toe:
            self._lay_toe([[max(v, 2.5 * s.thick) for v in row] for row in need])
            return
        if w.edge > 0:
            need = [[w.edge / INCH] * 2 for _ in need]
        best = None
        for pair in [(math.ceil(w.count / w.rows), w.rows)] if w.rows else [(w.count // k, k) for k in range(1, w.count + 1) if w.count % k == 0]:
            spots, worst = [], 0.0                                      # pair: how many along u, how many along v
            for i, n in enumerate(pair):
                (low, high), want = need[i], (n - 1) * apart[i]
                room = size[i] - low - high
                keep = min(want, 0.6 * size[i])
                if room < (0 if w.edge > 0 else keep):                  # there is not enough room, so everything gives in a little
                    rest = max(size[i] - keep, 1e-6)
                    worst = max(worst, want / keep if keep else 0.0, (low + high) / rest)
                    low, room = rest * low / (low + high), keep
                elif n > 1:
                    worst = max(worst, want / max(room, 1e-6))
                spots.append([low + room * k / (n - 1) for k in range(n)] if n > 1 else [low + room / 2])
            row = max(worst, 1.0), abs(math.log(pair[0] / pair[1] * size[1] / size[0]))
            if best is None or row < best[0]:
                best = row, spots, pair
        _row, (us, vs), self.pair = best
        self.spots = [self.at(self.low[0] + u * INCH, self.low[1] + v * INCH) for v in vs for u in us][:w.count]

    def _lay_toe(self, need):
        """In at an angle from two opposite sides, in turns."""
        s, w, size = self.way.size, self.way, self.size / INCH
        i = int(size[0] > size[1])                                      # they lean along the shorter way across
        cross = min(s.long / 3 * math.tan(LEAN), 0.45 * size[i])        # where they come out of the first piece
        per, self.lean = (math.ceil(w.count / 2), w.count // 2), []
        low, high = need[1 - i]
        room = size[1 - i] - low - high
        if room < 0:
            low, room = size[1 - i] * low / (low + high), 0.0
        for side, n in enumerate(per):
            for k in range(n):
                other = low + room * ((k + (0.35 if side else 0.65)) / n if per[1] else 0.5)
                one = size[i] - cross if side else cross
                uv = (one, other) if i == 0 else (other, one)
                self.spots.append(self.at(self.low[0] + uv[0] * INCH, self.low[1] + uv[1] * INCH))
                self.lean.append(math.cos(LEAN) * self.into + math.sin(LEAN) * (self.u, self.v)[i] * (-1 if side else 1))
        self.pair = (2, per[0]) if i == 0 else (per[0], 2)

    def lines(self):
        """[(place of the head, place of the tip)] of the fasteners in the world."""
        s = self.way.size
        if self.toe:
            back = s.long / 3 / math.cos(LEAN) * INCH
            return [(at - d * back, at + d * (s.long * INCH - back)) for at, d in zip(self.spots, self.lean)]
        long = s.long or self.ts + self.tm
        return [(at - self.into * self.ts * INCH, at + self.into * (long - self.ts) * INCH) for at in self.spots]

    # ---- how much they give

    def slip(self):
        """N/m that one fastener takes for each meter that the pieces slide, Eurocode 5 table 7.1."""
        s, wood = self.way.size, [p.stuff.density for p in (self.a, self.b) if group_of(p) == 'WOOD']
        if not wood:
            return 2e8
        d, heavy = s.thick * 25.4, math.sqrt(wood[0] * wood[-1]) ** 1.5
        return (heavy * d ** 0.8 / 30 if s.kind == 'NAIL' and not self.drilled else heavy * d / 23) * 1000 * (1 if len(wood) == 2 else 2)

    def middle(self):
        return np.mean(self.spots, 0)

    def _flat(self):
        """(places of the fasteners, corners of the contact) in the plane, seen from the middle of the fasteners."""
        c = self.middle()
        axes, shift = np.array([self.u, self.v]).T, np.array([(c - self.mid) @ self.u, (c - self.mid) @ self.v])
        return (np.array(self.spots) - c) @ axes, self.low - shift, self.high - shift

    def stiffness(self):
        """(N/m along u, v and n, N m/rad about them) of the whole joint. Along n the pieces press on each other."""
        k, (uv, low, high) = self.slip(), self._flat()
        n = len(uv)
        rock = [k * float(((uv[:, i] - low[i]) ** 2).sum() + ((uv[:, i] - high[i]) ** 2).sum()) / 2 for i in (1, 0)]
        return np.array([n * k, n * k, max(50 * n * k, 1e9)]), np.array([*rock, k * (float((uv ** 2).sum()) + n * 1e-4)])

    # ---- how hard they work

    def share(self, force, moment):
        """Forces on piece a at each fastener, from one force and moment on it at their middle: rows (along u, along v, pull)."""
        uv, low, high = self._flat()
        n, turn = len(uv), float((uv ** 2).sum())
        fu, fv, fn = (float(force @ d) for d in (self.u, self.v, self.n))       # fn > 0: a is pulled to b, so the fasteners hold it
        mu, mv, mn = (float(moment @ d) for d in (self.u, self.v, self.n))
        slide = np.tile([fu / n, fv / n], (n, 1))
        if turn > 1e-9:
            slide = slide + mn / turn * np.column_stack((-uv[:, 1], uv[:, 0]))
        pull = np.full(n, max(fn, 0.0) / n)
        inside = 0.0 if self.toe else math.hypot(fu, fv) * (self.ts + self.deep) / 2 * INCH      # from the middle of one piece to that of the other: in the yield modes
        part = max(1 - inside / math.hypot(mu, mv), 0.0) if math.hypot(mu, mv) > 1e-9 else 0.0
        for m, i in ((mu * part, 1), (-mv * part, 0)):                  # a moment presses at one edge and pulls at the other
            left = max(abs(m) - max(-fn, 0.0) * 0.45 * (high[i] - low[i]), 0.0)         # what lies on it holds it down
            if left > 1e-9:
                arm = np.maximum(uv[:, i] - low[i] if m > 0 else high[i] - uv[:, i], 1e-4)
                pull = pull + left * arm / float((arm ** 2).sum())
        return np.column_stack((slide, pull))

    def judge(self, forces):
        """forces: N on piece a at each fastener, rows (along u, along v, pull)."""
        self.forces = f = np.asarray(forces, float)
        slide = np.hypot(f[:, 0], f[:, 1])
        total = f[:, 0].sum() * self.u + f[:, 1].sum() * self.v
        self.slide, self.pull, self.total = float(slide.max()), float(f[:, 2].max()), (float(np.linalg.norm(total)), float(f[:, 2].sum()))
        self.risks, self.near = self._distances(f)
        self.risk = float(self.risks.max())
        self.row_share = self.closer = 1.0
        self.shares, self.slide_mosts, self.members, self.modes = [], [], [], None
        if group_of(self.a) == group_of(self.b) == 'STEEL':
            self._judge_steel(f, slide)
        else:
            self._judge_wood(f, slide, total)
        self.use = float(max([*self.shares, *(v for _word, v in self.members)]))
        return self

    def _push(self, p, row):
        """The force on a piece at a fastener, in the plane."""
        return (row[0] * self.u + row[1] * self.v) * (1 if p is self.a else -1)

    def _turn(self, p, push):
        """Angle between the force and the fibers. At the end of the fibers it always is across them."""
        g = self.grain(p)
        if g is None:
            return math.pi / 2 if group_of(p) == 'WOOD' else 0.0
        long = float(np.linalg.norm(push))
        return math.acos(min(abs(float(push @ g)) / long, 1.0)) if long > 1e-9 else 0.0

    def _distances(self, f):
        """For each fastener the largest share, asked for over there, of the distances in the standards, and a list of what is too close."""
        out, near = np.zeros(len(self.spots)), {}
        lead = float(np.hypot(f[:, 0], f[:, 1]).max())
        places = np.array(self.spots)
        for p in (self.a, self.b):
            g = self.grain(p)
            for k, at in enumerate(self.spots):
                push = self._push(p, f[k])
                long = float(np.linalg.norm(push))
                still = long < 0.05 * lead or lead < 1.0
                needs, rows = self._needs(p, None if still else push), []
                for d, far, end in self._faces(p, at):
                    if self.toe:                                        # it slants through, so its place in the joint tells little
                        continue
                    to = 0.0 if still else max(float(push @ d) / long, 0.0)
                    rows.append((needs[0] * to ** 2 + needs[1] * (1 - to ** 2) if end else needs[3] if to > 0.7 else needs[2], far, "the end" if end else "the edge"))
                ways = places - at
                for way, far in zip(ways, np.linalg.norm(ways, axis=1)):
                    if far > 1e-9:
                        c = abs(float(way @ g)) / far if g is not None else 0.0
                        if not 0.2 < c < 0.98:                          # in line with each other
                            rows.append((needs[4] if c > 0.7 and not self.toe else needs[5], float(far) / INCH, "each other"))
                for want, far, what in rows:
                    share = want / max(far, 0.02)
                    out[k] = max(out[k], share)
                    old = near.get((p.name, what))
                    if share > 1.005 and (old is None or share > old[0]):
                        near[p.name, what] = share, far, want, p
        return out, sorted(((name, what, *row) for (name, what), row in near.items()), key=lambda r: -r[2])

    def _judge_wood(self, f, slide, total):
        s, D, a, b = self.way.size, self.way.size.thick, self.a, self.b
        end = group_of(self.main) == 'WOOD' and self.grain(self.main) is None
        ends = end or s.kind == 'BOLT' and group_of(self.side) == 'WOOD' and self.grain(self.side) is None
        cut = (0.67 if ends else 1.0) * (0.83 if self.toe else 1.0)     # NDS 12.5.2 into the end of the fibers, 12.5.4 at an angle
        if s.kind == 'BOLT':
            ways = [("its washer sinks into the wood", min(pull_through(s, material_of(p), self.ts) for p in (a, b))), ("the bolt tears", 22500 * math.pi / 4 * D * D)]
        elif self.toe:
            deep = min(s.long - s.long / 3 / math.cos(LEAN), self.tm / math.cos(LEAN))
            ways = [("it comes out", 0.67 * pull_out(s, material_of(self.main), deep, end))]
        else:
            ways = [("it comes out", pull_out(s, material_of(self.main), self.deep, end)), ("its head sinks through", pull_through(s, material_of(self.side), self.ts))]
        self.pull_word, most = min(ways, key=lambda r: r[1])
        self.pull_most = most * LB
        if s.big:                                                       # NDS 12.5.1: too close makes all of them weaker by the same share
            self.closer = min([1.0] + [1 / row[2] for row in self.near if row[1] != "the edge"])
            self.row_share = self._row_share(total)
        less = cut * self.closer * self.row_share * LB
        for k, row in enumerate(f):
            turns = {p.name: self._turn(p, self._push(p, row)) for p in (a, b)}
            fm, fs = (bearing(material_of(p), D, turns[p.name]) for p in (self.main, self.side))
            every = modes(s.root, self.lm, self.ts, fm, fs, s.yields, max(turns.values()), D)
            word = min(every, key=every.get)
            most = every[word] * less
            self.slide_mosts.append(most)
            pull = row[2] / self.pull_most if self.pull_most > 0 else 9.99 if row[2] > 1 else 0.0
            both = math.hypot(slide[k], row[2])
            self.shares.append((slide[k] ** 2 / most + row[2] * pull) / both if s.kind == 'LAG' and both > 0 else slide[k] / most + pull)     # NDS 12.4.1, 12.4.2
            if self.shares[-1] >= max(self.shares):
                self.worst, self.slide_most, self.word = k, most, MODES[word]
                self.modes = {m: v * less for m, v in every.items()}
        if s.big:
            self.members = self._members(total)

    def _row_share(self, total):
        long = float(np.linalg.norm(total))
        if long < 1:
            return 1.0
        d = total / long
        way = self.v if abs(d @ self.v) > abs(d @ self.u) else self.u
        places = sorted({round(float((p - self.mid) @ way), 5) for p in self.spots})
        if len(places) < 2:
            return 1.0
        rows = []
        for p in (self.main, self.side):
            wide = 2 * float(min(p.half[k] for k in range(3) if abs(p.axes[k] @ self.n) < 0.5)) / INCH
            g = self.grain(p)
            along = group_of(p) == 'STEEL' or g is not None and abs(g @ d) > 0.7
            rows.append(((self.tm if p is self.main else self.ts) * wide, p.stuff.e / PSI * (1 if along else 0.05)))        # across its fibers wood is 20 times softer
        return together(len(places), self.way.size.thick, (places[-1] - places[0]) / (len(places) - 1) / INCH, rows[0][0], rows[1][0], rows[0][1], rows[1][1],
                        group_of(self.a) != group_of(self.b))

    def _members(self, total):
        """[(what happens to the wood, share)] for thick fasteners: whole blocks that tear out, and a split along the fibers."""
        out, D = [], self.way.size.thick
        for p in (self.a, self.b):
            g, m = self.grain(p), p.stuff
            if g is None:
                continue
            push, t, h = total * (1 if p is self.a else -1), self.ts if p is self.side else self.deep, np.cross(self.n, g)
            along, across = float(push @ g) / LB, float(push @ h) / LB
            at = np.array([[(q - p.middle) @ g, (q - p.middle) @ h] for q in self.spots]) / INCH
            long, wide = (float(max(p.half[k] for k in range(3) if abs(p.axes[k] @ d) > 0.7)) / INCH for d in (g, h))
            fv, ft = m.slide / PSI, m.pull / PSI
            if abs(along) > 0.2:                                        # NDS appendix E, towards the end that it is pushed to
                x, rows = at[:, 0] * math.copysign(1, along), sorted({round(float(v), 3) for v in at[:, 1]})
                places = sorted({round(float(v), 3) for v in x})
                least = max(min([long - places[-1]] + [q - r for r, q in zip(places, places[1:])]), 0.01)
                if long - places[-1] < 40 * D:
                    each = len(places) * fv * t * least
                    rip = each * len(rows)
                    if len(rows) > 1:
                        rip = min(rip, each + ft * t * max(rows[-1] - rows[0] - (len(rows) - 1) * (D + 1 / 16), 0))
                    out.append((f"A block of {p.name} tears out at its end", abs(along) / rip))
            if abs(across) > 0.2:                                       # NDS 3.4.3.3: what lies beyond the fasteners hangs on the fibers only
                d = 2 * wide                                            # de: from the edge that it is pushed to, to the fastener furthest from it
                de = min(max(wide - float((at[:, 1] * math.copysign(1, across)).min()), 0.05 * d), d)
                near = long - float(np.abs(at[:, 0]).max()) < 5 * d
                stress = 1.5 * abs(across) * (1 if near else 0.5) / (t * de)
                out.append((f"{p.name} splits along its fibers from the holes", stress * (d / de) ** 2 / fv if near else stress / (1.5 * fv)))
        return out

    def _judge_steel(self, f, slide):
        D = self.way.size.thick
        area, hole = math.pi / 4 * D * D, D + (1 / 16 if D < 1 else 1 / 8)
        self.pull_word = "the bolt tears"
        for k, at in enumerate(self.spots):                             # A325 bolts with their thread in the joint: 54 ksi, safety 2
            most, word = 27000 * area, "The bolt is cut through"
            for p in (self.a, self.b):
                push, clear = self._push(p, f[k]), 99.0
                long = float(np.linalg.norm(push))
                if long > 1e-6:
                    d = push / long
                    clear = min([far / float(e @ d) - hole / 2 for e, far, _end in self._faces(p, at) if e @ d > 0.3] or [99.0])
                    for other in self.spots:
                        way = (other - at) / INCH
                        far = float(np.linalg.norm(way))
                        if far > 1e-6 and way @ d > 0.9 * far:
                            clear = min(clear, far - hole)
                rip = steel_hole(D, self.ts if p is self.side else self.tm, STEEL[material_of(p)][0], max(clear, 0.01))
                if rip < most:
                    most, word = rip, f"The hole in {p.name} tears open"
            self.slide_mosts.append(most * LB)
            pull = max(min(1.3 * 90 - 2 * 90 / 54 * slide[k] / LB / area / 1000, 90), 1.0) * area * 1000 / 2     # J3.7: what shear leaves of 90 ksi
            self.shares.append(max(slide[k] / LB / most, f[k, 2] / LB / pull))
            if self.shares[-1] >= max(self.shares):
                self.worst, self.slide_most, self.pull_most, self.word = k, most * LB, pull * LB, word

    # ---- in words

    def why(self):
        """What would give way first."""
        if self.members and max(v for _word, v in self.members) >= max(self.shares) - 1e-9:
            return max(self.members, key=lambda r: r[1])[0]
        row = self.forces[self.worst]
        if row[2] > 0 and row[2] * self.slide_most > math.hypot(row[0], row[1]) * self.pull_most:
            return self.pull_word[0].upper() + self.pull_word[1:]
        return self.word

    def split(self):
        """(short, a sentence) on the risk of splitting."""
        wood = any(group_of(p) == 'WOOD' for p in (self.a, self.b))
        if self.risk <= 1.005:
            return ("Not likely", "Every fastener has the distances that the wood standard asks for") if wood else ("Well placed", "The holes have enough steel around them")
        name, what, _share, far, want, _p = self.near[0]
        text = f"In {name} they sit {far:.2g} in from {what}. The standard asks for {want:.2g} in"
        return ("Possible" if self.risk < 2 else "Likely") if wood else "Too close", text

    def holes(self, p):
        """[(place, how wide, how deep, in meters)] that make a piece weaker. Nails and screws only push the fibers aside."""
        if self.fault or not self.way.size.big:
            return []
        t = self.ts if p is self.side else self.deep
        into = -self.into if p is self.side else self.into
        return [(at + into * t * INCH / 2, (self.way.size.thick + 1 / 16) * INCH, t * INCH, into) for at in self.spots]


COUNTS = 1, 2, 3, 4, 5, 6, 8, 9, 10, 12, 14, 16, 18, 20, 24, 30, 36, 48, 60, 72, 96


def begin(joint, kind, least=1):
    """A few fasteners of a kind that fit in there, to see how much the joint carries with them. None if none fit."""
    for way in ('FACE', 'AUTO'):
        fit = [s for s in of(kind) if not joint.copy().plan(Way(s.key, 4, way=way)).fault]
        if fit:
            return Way(fit[len(fit) // 2].key, max(least, 2 if fit[0].big else 4))
    return None


def suggest(joint, kind, pushes, least=1, most=0.9):
    """The fewest fasteners of a kind that hold what the joint carries now, with enough room around them if that is possible.
    pushes(joint): the forces at each fastener of a joint with a plan. Returns a Way, or None if none does."""
    best, room, sizes = None, float(np.prod(joint.size / INCH)), of(kind)
    straight = [s for s in sizes if not joint.copy().plan(Way(s.key, 2, way='FACE')).fault]     # at an angle only where none goes straight through
    for size in straight or sizes:
        for count in COUNTS:
            if count < max(least, 1 if size.big else 2):
                continue
            if size.big and count > max(16, 2 * least) or count * 6 * size.thick ** 2 > room:
                break
            way = Way(size.key, count)
            j = joint.copy().plan(way)
            if j.fault:
                break
            j.judge(pushes(j))
            if j.use <= most:
                risk = max(j.risk, 1.0)
                row = risk > 1.05, round(risk, 1) if risk > 1.05 else 0, count * size.thick ** (1 if size.big else 0.5), size.long or 0
                if best is None or row < best[0]:
                    best = row, way
                break
    return best[1] if best else None
