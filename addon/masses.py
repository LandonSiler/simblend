# SPDX-License-Identifier: GPL-3.0-or-later
"""Building materials, and what a cut through a mesh resists. SI units. No bpy.

The limits are the ones that designers in the US work with (allowable stress design), so there is a margin before anything really gives way:
steel AISC 360, stainless steel AISC 370, aluminium the Aluminum Design Manual, wood the NDS, concrete ACI 318, brick and block TMS 402.
"""
import math

import numpy as np

from .statics import Section

PSI, KSI, PSF, LB, FOOT, INCH = 6894.757, 6.894757e6, 47.88026, 4.448222, 0.3048, 0.0254
GROUPS = ("Metal", "Wood", "Mineral", "Plastic")


class Material:
    """pull, push, bend, slide: allowed stresses for tension, compression, bending and shear. spare: about how much more it takes until it
    gives way. bars: share of steel on the pulled side of reinforced concrete. loose: it is laid, not fixed, so its joints act as hinges."""

    def __init__(self, name, group, e, nu, density, pull, push, bend, slide, spare, color, note, gives=0.0, e_min=0.0, bars=0.0, crush=0.0):
        self.name, self.group, self.e, self.nu, self.density = name, group, e, nu, density
        self.pull, self.push, self.bend, self.slide, self.spare = pull, push, bend, slide, spare
        self.color, self.note, self.gives, self.e_min, self.bars, self.crush = color, note, gives, e_min, bars, crush
        self.theory, self.other = None, None            # a plastic of theory.py, and the other end of its range
        self.curve = None       # how a column of stainless steel buckles: (alpha, beta 1, beta 2)
        self.loose = group == "Mineral" and not bars
        self.g = e / (2 * (1 + nu)) if group != "Wood" else e / 16      # along the grain wood shears easily


def _metal(name, e, nu, density, gives, safe, color, note):
    return Material(name, "Metal", e, nu, density, gives / safe, gives / safe, gives / safe, 0.6 * gives / 1.5, safe, color, note, gives=gives)


def _wood(name, e, e_min, density, pull, push, bend, slide, color, note):
    return Material(name, "Wood", e * PSI, 0.3, density, pull * PSI, push * PSI, bend * PSI, slide * PSI, 2.1, color, note, e_min=e_min * PSI)


def _stainless(name, gives, color, note):
    """AISC 370. Of its three curves for columns the lowest one, and of its safety factors for pressing the larger one, that of round tubes."""
    m = _metal(name, 28000 * KSI, 0.3, 8000, gives, 1.67, color, note)
    m.curve = 0.56, 0.409, 0.690
    m.push = gives * 0.85 / 1.5
    return m


def _concrete(fc, bars, name="Reinforced Concrete", color=(0.62, 0.68, 0.74)):
    """ACI 318. A load factor of 1.6 turns its strengths into allowed values."""
    root = math.sqrt(fc / PSI) * PSI
    return Material(name, "Mineral", 57000 * root, 0.2, 2400, 0.0, 0.8 * 0.65 * 0.85 * fc / 1.6, 0.0, 0.75 * 5 * root / 1.6, 1.6 / 0.9,
                    color, f"{fc / PSI:.0f} psi concrete with {bars:.1%} of 60 ksi steel bars on the pulled side, and stirrups", gives=60 * KSI, bars=bars, crush=fc)


MATERIALS = {
    'STEEL': _metal("Structural Steel", 29000 * KSI, 0.3, 7850, 50 * KSI, 1.67, (0.30, 0.55, 0.80), "ASTM A992, yields at 50 ksi. Beams and columns"),
    'MILD': _metal("Mild Steel", 29000 * KSI, 0.3, 7850, 36 * KSI, 1.67, (0.38, 0.60, 0.78), "ASTM A36, yields at 36 ksi. Plates, angles, bars"),
    'ALUMINIUM': _metal("Aluminum", 10100 * KSI, 0.33, 2700, 35 * KSI, 1.65, (0.66, 0.76, 0.86), "6061-T6, yields at 35 ksi. Light frames"),
    'FIR': _wood("Lumber", 1.6e6, 0.58e6, 510, 575, 1350, 900, 180, (0.92, 0.68, 0.40), "Douglas fir No. 2. Studs, joists and posts"),
    'GLULAM': _wood("Glued Timber", 1.8e6, 0.95e6, 530, 1100, 1600, 2400, 265, (0.88, 0.60, 0.32), "Glulam 24F-V4. Long, deep beams"),
    'CONCRETE': _concrete(4000 * PSI, 0.01),
    'BRICK': Material("Brick", "Mineral", 700 * 2000 * PSI, 0.2, 1920, 33 * PSI, 0.25 * 2000 * PSI, 33 * PSI, 37 * PSI, 4.0, (0.82, 0.46, 0.38),
                      "Clay brick without steel, f'm 2,000 psi. Strong when pressed, weak when bent"),
    'HIGH': _metal("High-Strength Steel", 29000 * KSI, 0.3, 7850, 65 * KSI, 1.67, (0.24, 0.42, 0.76), "ASTM A913 grade 65, yields at 65 ksi. Columns of tall buildings"),
    'HSS': _metal("Steel Tube", 29000 * KSI, 0.3, 7850, 46 * KSI, 1.67, (0.36, 0.58, 0.84), "ASTM A500 grade C, yields at 46 ksi when round and 50 ksi when square. Counted with 46"),
    'PIPE': _metal("Steel Pipe", 29000 * KSI, 0.3, 7850, 35 * KSI, 1.67, (0.44, 0.62, 0.74), "ASTM A53 grade B, yields at 35 ksi. Common pipe used as posts and rails"),
    'STAINLESS': _stainless("Stainless Steel", 30 * KSI, (0.72, 0.80, 0.84), "Type 304, yields at 30 ksi. Does not rust in a greenhouse or beside a tank"),
    'PINE': _wood("Southern Pine", 1.4e6, 0.51e6, 550, 450, 1250, 750, 175, (0.94, 0.76, 0.46), "Southern pine No. 2, values of 12 in wide boards. Narrower ones take more"),
    'SPF': _wood("Spruce-Pine-Fir", 1.4e6, 0.51e6, 420, 450, 1150, 875, 135, (0.95, 0.83, 0.60), "Spruce-pine-fir No. 1/No. 2. The usual white studs"),
    'CONCRETE3': _concrete(3000 * PSI, 0.01, "Concrete, 3,000 psi", (0.68, 0.72, 0.76)),
    'CONCRETE6': _concrete(6000 * PSI, 0.01, "Concrete, 6,000 psi", (0.54, 0.62, 0.72)),
    'BLOCK': Material("Concrete Block", "Mineral", 900 * 2000 * PSI, 0.2, 2118, 65 * PSI, 0.25 * 2000 * PSI, 65 * PSI, 37 * PSI, 4.0, (0.70, 0.74, 0.72),
                      "Concrete block with all cores filled, no steel, f'm 2,000 psi. Strong when pressed, weak when bent"),
}
# The order in menus. New ones went to the end above, because files keep the number of a material
ORDER = ('STEEL', 'MILD', 'HIGH', 'HSS', 'PIPE', 'STAINLESS', 'ALUMINIUM', 'FIR', 'PINE', 'SPF', 'GLULAM', 'CONCRETE3', 'CONCRETE', 'CONCRETE6', 'BRICK', 'BLOCK')


def allowed_push(m, length, radius):
    """Allowed stress (Pa) of a column that can also buckle. length: between the places that hold it. radius: of gyration."""
    slim = max(length, 1e-6) / max(radius, 1e-9)
    if m.group == "Metal":                              # AISC 360 E3
        euler = math.pi ** 2 * m.e / slim ** 2
        if m.curve:                                     # AISC 370 E3
            power, one, two = m.curve
            x = m.gives / euler
            return m.push * min(1.2 * one ** (x ** power) if x <= 3.2 else two / x, 1.0)
        return (0.658 ** (m.gives / euler) * m.gives if m.gives / euler <= 2.25 else 0.877 * euler) / 1.67
    if m.group == "Wood":                               # NDS 3.7.1, with d of a rectangle that has this radius
        euler, c = 0.822 * m.e_min / (slim / math.sqrt(12)) ** 2, 0.8
        k = euler / m.push
        half = (1 + k) / (2 * c)
        return m.push * (half - math.sqrt(max(half * half - k / c, 0.0)))
    if m.group == "Plastic":                            # Johnson's formula for short columns and Euler's for slim ones, without a margin
        euler = math.pi ** 2 * m.e / slim ** 2
        return m.push * (1 - m.push / (4 * euler)) if euler > m.push / 2 else euler
    if m.bars:                                          # ACI 318: 0.35 of the gross stiffness for walls and slim columns
        euler = math.pi ** 2 * 0.35 * m.e / slim ** 2 * 0.75 / 1.6
        return min(m.push, euler)
    return m.push * (1 - (slim / 140) ** 2 if slim <= 99 else (70 / slim) ** 2)     # TMS 402 8.2.4


def bar_moment(m, wide, deep):
    """Allowed bending (N m) of reinforced concrete: ACI 318, bars at 0.9 of the depth on the pulled side."""
    d = 0.9 * deep
    return 0.9 * m.bars * wide * d * d * m.gives * (1 - 0.59 * m.bars * m.gives / m.crush) / 1.6


# ---- the shape of a cut

def cut(points, tris, x):
    """Where a plane across the first axis cuts a closed mesh: (n, 2, 2) pieces of its outline in the other two axes, the solid on their left."""
    side = points[:, 0] > x
    s = side[tris]
    mixed = s.any(1) & ~s.all(1)
    t, s = tris[mixed], s[mixed]
    if not len(t):
        return np.zeros((0, 2, 2))
    lone = np.where(s.sum(1) == 1, s.argmax(1), (~s).argmax(1))     # the corner that is alone on its side
    k = np.arange(len(t))
    a, b, c = t[k, lone], t[k, (lone + 1) % 3], t[k, (lone + 2) % 3]

    def on(p, q):
        low, high = np.minimum(p, q), np.maximum(p, q)              # the same order for both triangles at an edge gives the same point
        w = (x - points[low, 0]) / (points[high, 0] - points[low, 0])
        return points[low, 1:] + (points[high, 1:] - points[low, 1:]) * w[:, None]
    ab, ac = on(a, b), on(a, c)
    up = side[a][:, None]
    return np.stack((np.where(up, ab, ac), np.where(up, ac, ab)), 1)


def loops(pieces):
    """The closed outlines as lists of points."""
    key = {}
    for k, p in enumerate(np.round(pieces[:, 0] / 1e-7).astype(np.int64)):
        key.setdefault(tuple(p), []).append(k)
    ends, left, out = np.round(pieces[:, 1] / 1e-7).astype(np.int64), set(range(len(pieces))), []
    while left:
        k = left.pop()
        ring = [pieces[k, 0]]
        while True:
            e = ends[k]
            near = next((i for dy in (0, -1, 1) for dz in (0, -1, 1) for i in key.get((e[0] + dy, e[1] + dz), ()) if i in left), None)
            if near is None:
                break
            left.discard(near)
            ring.append(pieces[near, 0])
            k = near
        if len(ring) > 2:
            out.append(np.array(ring))
    return out


class Shape:
    """A cross-section. y and z are measured from its middle. top/bottom etc. follow from points."""

    def __init__(self, pieces):
        y0, z0, y1, z1 = pieces[:, 0, 0], pieces[:, 0, 1], pieces[:, 1, 0], pieces[:, 1, 1]
        w = y0 * z1 - y1 * z0
        area = w.sum() / 2
        if area < 0:                                    # normals look inward
            w, area = -w, -area
        self.area = area
        cy, cz = ((y0 + y1) * w).sum() / 6 / area, ((z0 + z1) * w).sum() / 6 / area
        iy = ((z0 * z0 + z0 * z1 + z1 * z1) * w).sum() / 12 - area * cz * cz
        iz = ((y0 * y0 + y0 * y1 + y1 * y1) * w).sum() / 12 - area * cy * cy
        iyz = ((y0 * z1 + 2 * y0 * z0 + 2 * y1 * z1 + y1 * z0) * w).sum() / 24 - area * cy * cz
        self.middle, self.turn = np.array([cy, cz]), 0.0
        if abs(iyz) > 1e-4 * max(iy, iz):               # its strong axis is tilted, as with an angle
            self.turn = 0.5 * math.atan2(-2 * iyz, iy - iz)
            if iy < iz:
                self.turn = self.turn + math.pi / 2 if self.turn < 0 else self.turn - math.pi / 2
            if abs(self.turn) > math.pi / 4:            # keep the names of the axes near the ones of the mesh
                self.turn -= math.copysign(math.pi / 2, self.turn)
        c, s = math.cos(self.turn), math.sin(self.turn)
        spin = np.array([[c, s], [-s, c]])
        local = (pieces - self.middle) @ spin.T
        self.pieces, self.points = local, np.unique(np.round(local.reshape(-1, 2), 7), axis=0)
        if self.turn:
            iy, iz = c * c * iy + s * s * iz - 2 * s * c * iyz, s * s * iy + c * c * iz + 2 * s * c * iyz
        self.iy, self.iz = iy, iz
        self.high = self.points[:, 1].min(), self.points[:, 1].max()
        self.wide = self.points[:, 0].min(), self.points[:, 0].max()
        self.shear_z, self.slide_z = self._shear(1, iy)     # area that counts for shear, and highest stress for each newton
        self.shear_y, self.slide_y = self._shear(0, iz)
        rings = loops(local)
        sizes = [abs(_ring_area(r)) for r in rings]
        around = [float(np.linalg.norm(r - np.roll(r, 1, 0), axis=1).sum()) for r in rings]
        self.rings = rings
        if len(rings) == 2 and min(sizes) > 0.05 * max(sizes) and abs(max(sizes) - min(sizes) - area) < 0.02 * area:
            mid, way = sum(sizes) / 2, sum(around) / 2      # a closed tube: Bredt
            wall = area / way
            self.j = 4 * mid * mid * wall / way
            self.twist = 1 / (2 * mid * wall)               # stress for each newton meter
        else:
            thin = 2 * area / max(sum(around), 1e-9)
            self.j = min(area ** 4 / (40 * (iy + iz)), area * thin * thin / 3 * 1.35 if sum(around) > 5.5 * math.sqrt(area) else math.inf)
            self.twist = min(thin * 2, 2 * math.sqrt(area / math.pi)) / self.j
        self.radius = math.sqrt(iy / area), math.sqrt(iz / area)

    def _shear(self, axis, inertia, count=160):
        """Jourawski: shear stress = V Q / (I b), and the area that gives the same energy."""
        p = self.pieces
        a, b = p[..., axis], p[..., 1 - axis]
        low, high = a.min(), a.max()
        at = low + (np.arange(count) + 0.5) / count * (high - low)
        first, second = a[:, 0][None], a[:, 1][None]
        hit = (first <= at[:, None]) != (second <= at[:, None])
        with np.errstate(divide='ignore', invalid='ignore'):
            w = np.where(hit, (at[:, None] - first) / (second - first), 0.0)
        far = b[:, 0][None] + (b[:, 1] - b[:, 0])[None] * w
        width = np.abs((far * hit * np.sign(second - first)).sum(1))
        step = (high - low) / count
        Q = np.cumsum(width * at) * step
        Q = np.abs(Q - width * at * step / 2)
        good = width > 1e-9
        energy = (Q[good] ** 2 / width[good]).sum() * step
        return inertia ** 2 / max(energy, 1e-30), float((Q[good] / width[good]).max() / inertia)

    def section(self, less=1.0, twist=1.0):
        return Section(self.area, self.iy * less, self.iz * less, self.j * twist, self.shear_y, self.shear_z)

    def modulus(self):
        """Section moduli (m3) for bending in z and in y."""
        return self.iy / max(abs(self.high[0]), abs(self.high[1])), self.iz / max(abs(self.wide[0]), abs(self.wide[1]))


def _ring_area(ring):
    n = np.roll(ring, -1, 0)
    return float((ring[:, 0] * n[:, 1] - n[:, 0] * ring[:, 1]).sum() / 2)


def rectangle(wide, high):
    a, b = wide / 2, high / 2
    ring = np.array([(-a, -b), (a, -b), (a, b), (-a, b)])
    return Shape(np.stack((ring, np.roll(ring, -1, 0)), 1))
