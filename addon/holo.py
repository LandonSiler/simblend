# SPDX-License-Identifier: GPL-3.0-or-later
"""The holographic look: see-through hexagons and panels with lit rims, beams of light, scales and scans. Drawn on a Canvas. No bpy."""
import math

import numpy as np

WHITE, ICE = (1.0, 1.0, 1.0), (0.84, 0.925, 0.98)          # the same as in guide.py
CYAN, INK, SOFT = (0.16, 0.68, 0.92), (0.1, 0.19, 0.3), (0.4, 0.5, 0.61)
ROOT3 = math.sqrt(3)
FOIL = (0.10, 0.72, 0.95), (0.36, 0.56, 1.0), (0.72, 0.48, 1.0), (1.0, 0.52, 0.80), (0.30, 0.86, 0.80)      # what a hologram shimmers in
STEP = [(math.cos(math.radians(30 + 60 * k)), math.sin(math.radians(30 + 60 * k))) for k in range(6)]


def mix(a, b, k):
    if len(a) == len(b) == 3:       # most of them, and this is asked for very often
        return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k
    return tuple(x + (y - x) * k for x, y in zip(a, b))


def smooth(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def foil(turn):
    """A color of the shimmer. turn goes from 0 to 1 and starts over."""
    at = (turn % 1.0) * len(FOIL)
    k = int(at)
    return mix(FOIL[k % len(FOIL)], FOIL[(k + 1) % len(FOIL)], at - k)


def _base(tone):
    """What the glass of a pane is made of. Ice blue below a warm light would look like dull grey."""
    return mix(WHITE, ICE, 0.55) if tone[2] >= tone[0] else WHITE


def hexagon(x, y, r):
    """The corners of a hexagon that stands on one of them."""
    return [(x + r * a, y + r * b) for a, b in STEP]


def _middle(ring):
    return sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)


def _tri(pen, points, tones):
    pen.tris += points
    pen.tones += [pen._dim(t) for t in tones]


def rim(pen, ring, tone, deep, alpha, turn=None, shine=0.0):
    """Light that lies along the edge of a shape and fades. deep: how far, in pixels, inward where it is below 0. With turn it shimmers."""
    cx, cy = _middle(ring)
    far = []
    for x, y in ring:
        long = math.hypot(x - cx, y - cy) or 1.0
        far.append((x + (x - cx) / long * deep, y + (y - cy) / long * deep))
    tones = [mix(tone, foil(turn + k / len(ring)), shine) if turn is not None else tone for k in range(len(ring))]
    n = len(ring)
    for k in range(n):
        j = (k + 1) % n
        a, b = (*tones[k], alpha), (*tones[j], alpha)
        a0, b0 = (*tones[k], 0.0), (*tones[j], 0.0)
        _tri(pen, [ring[k], ring[j], far[j], ring[k], far[j], far[k]], [a, b, b0, a, b0, a0])


def glow(pen, points, tone, wide, alpha):
    """A soft band of light along a line."""
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        long = math.hypot(x1 - x0, y1 - y0)
        if long < 1e-3:
            continue
        nx, ny = -(y1 - y0) / long * wide, (x1 - x0) / long * wide
        full, none = (*tone, alpha), (*tone, 0.0)
        for s in (-1, 1):
            a, b = (x0 + s * nx, y0 + s * ny), (x1 + s * nx, y1 + s * ny)
            _tri(pen, [(x0, y0), (x1, y1), b, (x0, y0), b, a], [full, full, none, full, none, none])


def _between(ring, low, high):
    """The part of a convex shape between two heights."""
    for edge, sign in ((low, 1), (high, -1)):
        out = []
        for (x0, y0), (x1, y1) in zip(ring, [*ring[1:], ring[0]]):
            in0, in1 = sign * (y0 - edge) >= 0, sign * (y1 - edge) >= 0
            if in0:
                out.append((x0, y0))
            if in0 != in1:
                k = (edge - y0) / (y1 - y0)
                out.append((x0 + (x1 - x0) * k, edge))
        ring = out
        if len(ring) < 3:
            return []
    return ring


def scan(pen, ring, k, tone, alpha):
    """A band of light at the height k of a shape, from 0 to 1, with a bright front edge."""
    y0, y1 = min(p[1] for p in ring), max(p[1] for p in ring)
    at = y0 + (y1 - y0) * k
    part = _between(ring, at, min(at + (y1 - y0) * 0.35, y1))
    if part:
        pen.fan(part, (*tone, 0.0), low=(*tone, alpha))
        edge = sorted(p for p in part if abs(p[1] - at) < 0.01)
        if len(edge) > 1:
            pen.line([edge[0], edge[-1]], (*WHITE, min(alpha * 2.5, 1.0)))


def cell(under, x, y, r, tone, lit=0.0, beat=0.0, fill=0.12, solid=1.0, deep=True, turn=None):
    """One hexagon of light: a plate behind it for depth, a body that the light shines through, a lit rim, and bright corners.
    lit: how much it glows. fill: how much of its own color it has. solid: less for something in the background."""
    turn = (x + y) * 0.0011 if turn is None else turn
    ring = hexagon(x, y, r)
    if deep:
        o = r * (0.07 + 0.05 * lit)
        back = hexagon(x + o * 0.8, y - o, r)
        under.fan(back, (*mix(tone, foil(turn + 0.3), 0.4), 0.10 * solid), (x + o * 0.8, y - o))
        under.line(back, (*mix(tone, foil(turn + 0.3), 0.5), 0.28 * solid), True)
    if lit > 0.01:
        rim(under, ring, tone, r * 0.42, 0.42 * lit, turn, 0.5)
    under.fan(ring, (1, 1, 1, 0.93 * solid), (x, y), low=(*mix(_base(tone), tone, fill + 0.10 * lit), 0.88 * solid))
    rim(under, ring, tone, -r * 0.34, (0.36 + 0.30 * lit) * solid, turn, 0.6)
    if solid > 0.6:
        rim(under, ring, tone, r * 0.13, (0.20 + 0.1 * lit) * solid, turn, 0.6)
    under.line(ring, (*mix(tone, foil(turn), 0.25), (0.6 + 0.4 * lit) * solid), True)
    if r > 26:
        inner = hexagon(x, y, r * 0.9)
        for k in (0, 1, 2, 3, 4, 5):       # the inner line only shows near two corners, as on a gauge
            if k % 3 == 1:
                a, b, c = inner[k - 1], inner[k], inner[(k + 1) % 6]
                under.line([mix(b, a, 0.45), b, mix(b, c, 0.45)], (*tone, (0.45 + 0.55 * lit) * solid))
    if lit > 0.05:
        scan(under, ring, (beat * 0.55) % 1.25 - 0.1, tone, 0.22 * lit)
        far = hexagon(x, y, r * (1.05 + 0.07 * lit))
        for k in (0, 2, 4):
            a, b, c = far[k - 1], far[k], far[(k + 1) % 6]
            under.line([mix(b, a, 0.22), b, mix(b, c, 0.22)], (*tone, lit))


def beam(pen, points, tone, ui, hot=0.0, beat=None, forward=True, alpha=1.0):
    """A line of light. It grows brighter with hot, and with a beat pulses run along it in the direction of the flow."""
    glow(pen, points, tone, (5 + 6 * hot) * ui, (0.30 + 0.34 * hot) * alpha)
    pen.line(points, (*mix(tone, WHITE, 0.15 - 0.15 * hot), (0.72 + 0.28 * hot) * alpha))
    if beat is None:
        return
    longs = [math.dist(a, b) for a, b in zip(points, points[1:])]
    total = sum(longs)
    if total < 4:
        return
    count = max(int(total / (150 * ui)), 1)
    for k in range(count):
        at = ((beat * 70 * ui / total + k / count) % 1.0) * total
        at = at if forward else total - at
        back = -1 if forward else 1
        spots = [_along(points, longs, min(max(at + back * d * ui, 0), total)) for d in (0, 7, 16)]
        glow(pen, spots, tone, 4.5 * ui, (0.35 + 0.5 * hot) * alpha)
        pen.circle(*spots[0], (1.7 + 0.9 * hot) * ui, (*tone, (0.8 + 0.2 * hot) * alpha), 8)


def _along(points, longs, at):
    for (a, b), long in zip(zip(points, points[1:]), longs):
        if at <= long or long is longs[-1]:
            return mix(a, b, min(at / max(long, 1e-6), 1.0))
        at -= long
    return points[-1]


def bent(a, b, r=0.0):
    """A line between two hexagons with one bend, along the directions of the honeycomb. r: how far the ends stay from the middles."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    lean = abs(dy) / ROOT3            # what a slanted part of 60 degrees takes sideways
    if abs(dx) > lean + 1:
        way = math.copysign(1, dx)
        points = [a, (a[0] + way * lean, b[1]), b] if abs(dy) > 1 else [a, b]
    else:
        points = [a, b]
    if r:
        for k, j in ((0, 1), (-1, -2)):
            long = math.dist(points[k], points[j])
            points[k] = mix(points[k], points[j], min(r / max(long, 1e-6), 0.9))
    return points


def bow(a, b, r):
    """A line that rises over what lies between two hexagons."""
    long = math.dist(a, b) or 1.0
    lift = min(long * 0.15, 5 * r)
    ux, uy = (b[0] - a[0]) / long, (b[1] - a[1]) / long
    nx, ny = (-uy, ux) if ux > 0 else (uy, -ux)
    top = (a[0] + b[0]) / 2 + 2 * nx * lift, (a[1] + b[1]) / 2 + 2 * ny * lift
    count = min(max(int(long / (0.5 * r)), 6), 26)
    points = [tuple((1 - t) ** 2 * p + 2 * t * (1 - t) * q + t * t * s for p, q, s in zip(a, top, b)) for t in (k / count for k in range(count + 1))]
    points = [p for p in points if math.dist(p, a) > r and math.dist(p, b) > r]
    return points if len(points) > 1 else [mix(a, b, 0.4), mix(a, b, 0.6)]


def chevron(pen, a, b, size, color):
    """A small arrow in the middle between two points, towards the second."""
    x, y = mix(a, b, 0.5)
    long = math.dist(a, b) or 1.0
    ux, uy = (b[0] - a[0]) / long * size, (b[1] - a[1]) / long * size
    pen.fan([(x + ux, y + uy), (x - ux * 0.7 - uy, y - uy * 0.7 + ux), (x - ux * 0.25, y - uy * 0.25), (x - ux * 0.7 + uy, y - uy * 0.7 - ux)], color, (x - ux * 0.1, y - uy * 0.1))


def arc(pen, x, y, r, start, long, color, count=None):
    count = count or max(int(abs(long) / 9), 3)
    pen.line([(x + r * math.cos(math.radians(start + long * k / count)), y + r * math.sin(math.radians(start + long * k / count))) for k in range(count + 1)], color)


def dial(pen, x, y, r, tone, beat, ui, alpha=1.0):
    """The rings of an instrument around something."""
    for q, start, long, speed, strong in ((1.0, 0, 96, 22, 0.9), (1.0, 180, 96, 22, 0.9), (1.09, 40, 58, -16, 0.6), (1.09, 220, 58, -16, 0.6), (0.93, 0, 360, 0, 0.28)):
        arc(pen, x, y, r * q, start + beat * speed, long, (*tone, strong * alpha))
    for k in range(48):
        a = math.radians(k * 7.5 - beat * 4)
        far = 0.965 if k % 4 else 0.945
        pen.line([(x + r * q * math.cos(a), y + r * q * math.sin(a)) for q in (0.985, far)], (*tone, 0.45 * alpha))


def scale(pen, x0, y, x1, tone, ui, alpha=0.5, down=True):
    """A row of small ticks, a long one after every fifth."""
    step, way = 6 * ui, -1 if down else 1
    for k in range(int((x1 - x0) / step) + 1):
        pen.line([(x0 + k * step, y), (x0 + k * step, y + way * (5 if k % 5 == 0 else 2.5) * ui)], (*tone, alpha))


def plate(x0, y0, x1, y1, cut):
    return [(x0, y0), (x1 - cut, y0), (x1, y0 + cut), (x1, y1), (x0 + cut, y1), (x0, y1 - cut)]


def panel(pen, x0, y0, x1, y1, tone, ui, lit=0.0, cut=12, beat=0.0, solid=1.0, deep=True, sweep=None, fill=0.08, turn=None):
    """A pane of glass with light in its edge: a second one behind it, a rim that shimmers, a tab and a scale at the top.
    sweep: from 0 to 1, where a band of light crosses it."""
    cut = min(cut * ui, (y1 - y0) * 0.4)
    ring = plate(x0, y0, x1, y1, cut)
    turn = (x0 + y0) * 0.0007 if turn is None else turn
    if deep:
        o = (3.5 + 2.5 * lit) * ui
        back = plate(x0 + o, y0 - o, x1 + o, y1 - o, cut)
        pen.fan(back, (*mix(tone, foil(turn + 0.4), 0.5), 0.09 * solid))
        pen.line(back, (*mix(tone, foil(turn + 0.4), 0.5), 0.30 * solid), True)
    if lit > 0.01:
        rim(pen, ring, tone, 13 * ui, 0.32 * lit, turn, 0.5)
    pen.fan(ring, (1, 1, 1, 0.92 * solid), low=(*mix(_base(tone), tone, fill + 0.12 * lit), 0.86 * solid))
    _inner(pen, ring, x0, y0, x1, y1, min(16 * ui, (y1 - y0) * 0.35), tone, (0.16 + 0.22 * lit) * solid, turn)
    pen.line(ring, (*mix(tone, foil(turn), 0.3), (0.55 + 0.45 * lit) * solid), True)
    wide = min(46 * ui, (x1 - x0) * 0.3)
    pen.fan([(x1 - wide, y1), (x1, y1), (x1, y1 - 3 * ui), (x1 - wide + 3 * ui, y1 - 3 * ui)], (*tone, 0.95 * solid))
    pen.line([(x0, y0 + 12 * ui), (x0, y0), (x0 + 12 * ui, y0)], (*tone, solid))
    if sweep is not None and 0 <= sweep <= 1:
        scan(pen, ring, 1 - sweep, tone, 0.20)


def card(pen, x0, y0, x1, y1, tone, ui, lit, beat, turn=None):
    """A pane to click on. Below the mouse it glows, and light runs down it."""
    panel(pen, x0, y0, x1, y1, tone, ui, lit, 14, sweep=(beat * 0.7) % 1.7 if lit > 0.3 else None, fill=0.10, turn=turn)
    scale(pen, x0 + 20 * ui, y1 - 4 * ui, x0 + (x1 - x0) * 0.42, tone, ui, 0.22 + 0.4 * lit)


def stand(pen, x, y, r, tone, lit, beat):
    """The hexagon on the floor below a model, seen from the side, with light that rises from it."""
    flat = lambda q, turn=0.0: [(x + q * math.cos(math.radians(60 * k + turn)), y + 0.3 * q * math.sin(math.radians(60 * k + turn))) for k in range(6)]
    big = r * (1 + 0.08 * lit)
    ring = flat(big)
    pen.fan(ring, (*tone, 0.05 + 0.10 * lit), (x, y))
    rim(pen, ring, tone, -big * 0.35, 0.25 + 0.3 * lit, 0.1, 0.5)
    pen.line(ring, (*mix(tone, foil(0.1), 0.25), 0.45 + 0.5 * lit), True)
    pen.line(flat(big * 0.8), (*tone, 0.25 + 0.4 * lit), True)
    if lit > 0.02:
        pen.line(flat(big * 1.12, 8 * math.sin(beat)), (*tone, 0.5 * lit), True)
        front = [ring[3], ring[4], ring[5], ring[0]]
        for a, b in zip(front, front[1:]):
            up = r * 0.45 * lit
            full, none = (*tone, 0.20 * lit), (*tone, 0.0)
            _tri(pen, [a, b, (b[0], b[1] + up), a, (b[0], b[1] + up), (a[0], a[1] + up)], [full, full, none, full, none, none])


def _inner(pen, ring, x0, y0, x1, y1, deep, tone, alpha, turn):
    """A lit rim inside of a wide panel, as deep on all sides."""
    near = [(min(max(x, x0 + deep), x1 - deep), min(max(y, y0 + deep), y1 - deep)) for x, y in ring]
    n = len(ring)
    for k in range(n):
        j = (k + 1) % n
        a, b = mix(tone, foil(turn + k / n), 0.5), mix(tone, foil(turn + j / n), 0.5)
        _tri(pen, [ring[k], ring[j], near[j], ring[k], near[j], near[k]], [(*a, alpha), (*b, alpha), (*b, 0), (*a, alpha), (*b, 0), (*a, 0)])


def readout(pen, x, y, label, value, tone, ui, size=11.5, room=None):
    """A small label above a value. Returns where it ends."""
    name, apart = label.upper(), 1 * ui
    if room and pen.wide(name, 7.5 * ui, 0, True) + len(name) * apart > room:      # little room: closer letters, then small ones
        apart = 0.0
        if pen.wide(name, 7.5 * ui, 0, True) > room:
            name = pen.fit(label, 8 * ui, room, 0, True)
    end = pen.text(x, y + 14 * ui, name, 7.5 * ui, (*mix(tone, INK, 0.25), 1), True, apart=apart)
    value = pen.fit(value, size * ui, room, 0, True) if room else value
    return max(end, pen.text(x, y, value, size * ui, (*INK, 1), True))


_combs = {}


def comb(pen, x0, y0, x1, y1, ui, beat):
    """Patches of a honeycomb deep in the background, with a slow wave of light in them."""
    key = round(x1 - x0), round(y1 - y0), round(ui, 2)
    if key not in _combs:
        if len(_combs) > 12:
            _combs.clear()
        r, rows = 34 * ui, []
        wide, tall = ROOT3 * r, 1.5 * r
        for j in range(int((y1 - y0) / tall) + 2):
            for k in range(int((x1 - x0) / wide) + 2):
                x, y = (k + 0.5 * (j % 2)) * wide, j * tall
                u, v = x / max(x1 - x0, 1), y / max(y1 - y0, 1)
                here = math.sin(3.1 * u + 1.3) * math.sin(4.3 * v + 2.1 * u) + 0.5 * math.sin(9 * u - 5 * v) + 0.5 * abs(u - 0.5)
                if here > 0.35:
                    rows.append((x, y, min((here - 0.35) * 0.9, 0.5), u + v))
        ends = np.array([p for x, y, _strong, _far in rows for p in _three(hexagon(x, y, r))], np.float32).reshape(-1, 2)
        tones = np.array([(*mix(CYAN, foil(far), 0.4), 0.0) for *_at, far in rows], np.float32).reshape(-1, 4)
        _combs[key] = r, rows, ends, tones, np.array([row[2] for row in rows]), np.array([row[3] for row in rows])
    r, rows, ends, tones, strong, far = _combs[key]
    if not rows:
        return
    wave = np.maximum(1 - np.abs((beat * 0.10 - far) % 1.4 - 0.2) * 7, 0.0)
    tones = tones.copy()
    tones[:, 3] = 0.16 * strong + 0.30 * strong * wave
    pen.lay_lines(ends + np.array((x0, y0), np.float32), np.repeat(tones, 6, 0))
    for k in np.nonzero(wave > 0.05)[0]:
        x, y, much, away = rows[k]
        pen.fan(hexagon(x0 + x, y0 + y, r * 0.93), (*foil(away + 0.2), 0.10 * float(wave[k]) * much), (x0 + x, y0 + y))


def _three(ring):
    """Three sides of a hexagon, as pairs of points."""
    return ring[0], ring[1], ring[1], ring[2], ring[2], ring[3]


def orb(pen, x, y, r, color, kind='LIQUID', tone=CYAN):
    """What a chemical looks like: a drop of it as a ball, a crystal, a bubble, or a living cell."""
    dark = mix(color, INK, 0.32)
    if kind == 'SOLID':
        top, low, left, right = (x, y + r * 1.05), (x, y - r * 1.05), (x - r * 0.9, y + r * 0.25), (x + r * 0.9, y + r * 0.25)
        core = (x + r * 0.12, y + r * 0.05)
        for a, b, k in ((top, left, 0.0), (top, right, 0.16), (left, low, 0.28), (right, low, 0.5)):
            shade = mix(mix(color, WHITE, 0.22), dark, k * 1.5)
            _tri(pen, [core, a, b], [(*mix(shade, WHITE, 0.25), 1), (*shade, 1), (*shade, 1)])
        pen.line([top, left, low, right], (*mix(dark, INK, 0.25), 0.8), True)
        pen.line([left, core, right], (1, 1, 1, 0.6))
        pen.line([top, core, low], (1, 1, 1, 0.45))
        return
    n, clear = 20, 0.35 if kind == 'GAS' else 1.0
    ring = [(x + r * math.cos(2 * math.pi * k / n), y + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
    shine = (x - r * 0.28, y + r * 0.32)
    for a, b in zip(ring, [*ring[1:], ring[0]]):
        ka, kb = (min(max(0.5 - (p[1] - y) / r * 0.5 + (p[0] - x) / r * 0.2, 0), 1) for p in (a, b))
        _tri(pen, [shine, a, b], [(*mix(color, WHITE, 0.55), clear * 0.8), (*mix(color, dark, ka), clear), (*mix(color, dark, kb), clear)])
    pen.line(ring, (*mix(mix(color, INK, 0.35), tone, 0.3), 0.85), True)
    pen.circle(x - r * 0.33, y + r * 0.4, r * 0.17, (1, 1, 1, 0.9), 10)
    if kind == 'LIFE':
        pen.circle(x + r * 0.15, y - r * 0.12, r * 0.33, (*mix(color, INK, 0.45), 0.7), 12)
        for k in range(9):
            a = 2 * math.pi * k / 9
            pen.line([(x + r * math.cos(a), y + r * math.sin(a)), (x + r * 1.28 * math.cos(a + 0.18), y + r * 1.28 * math.sin(a + 0.18))], (*mix(color, INK, 0.3), 0.8))
    if kind == 'GAS':
        pen.circle(x + r * 0.95, y + r * 0.75, r * 0.26, (*color, 0.5), 10)
        arc(pen, x + r * 0.95, y + r * 0.75, r * 0.26, 0, 360, (*mix(color, INK, 0.35), 0.8), 10)


def _round(cx, cy, r, count=14, start=0, stop=360):
    return [(cx + r * math.cos(math.radians(start + (stop - start) * k / count)), cy + r * math.sin(math.radians(start + (stop - start) * k / count))) for k in range(count + (stop - start < 360))]


# What happens in a reaction, as a sign in a square from 0 to 1
SIGNS = {
    'NEUTRAL': [('LOOP', _round(0.34, 0.5, 0.3)), ('LOOP', _round(0.66, 0.5, 0.3)), ('FILL', [(0.5, 0.75), (0.4, 0.6), (0.37, 0.5), (0.4, 0.4), (0.5, 0.25), (0.6, 0.4), (0.63, 0.5), (0.6, 0.6)])],
    'GAS': [('LOOP', _round(0.32, 0.28, 0.2)), ('LOOP', _round(0.68, 0.5, 0.15)), ('FILL', _round(0.4, 0.74, 0.1)), ('FILL', _round(0.68, 0.9, 0.07, 8))],
    'SOLID': [('FILL', [(0.5, 0.95), (0.18, 0.58), (0.5, 0.45)]), ('LOOP', [(0.5, 0.95), (0.18, 0.58), (0.5, 0.12), (0.82, 0.58)]), ('LINE', [(0.18, 0.58), (0.5, 0.45), (0.82, 0.58)]), ('LINE', [(0.1, 0.04), (0.9, 0.04)])],
    'DISSOLVE': [('LOOP', [(0.5, 0.98), (0.26, 0.6), (0.2, 0.38), (0.32, 0.18), (0.5, 0.1), (0.68, 0.18), (0.8, 0.38), (0.74, 0.6)]), ('FILL', _round(0.42, 0.4, 0.07, 8)), ('FILL', _round(0.58, 0.52, 0.06, 8)), ('FILL', _round(0.57, 0.28, 0.06, 8))],
    'REDOX': [('LINE', [(0.08, 0.68), (0.8, 0.68)]), ('FILL', [(0.74, 0.86), (0.98, 0.68), (0.74, 0.5)]), ('LINE', [(0.2, 0.3), (0.92, 0.3)]), ('FILL', [(0.26, 0.48), (0.02, 0.3), (0.26, 0.12)])],
    'METAL': [('LOOP', [(0.06, 0.2), (0.94, 0.2), (0.78, 0.55), (0.22, 0.55)]), ('LINE', [(0.22, 0.55), (0.36, 0.78), (0.92, 0.78), (0.78, 0.55)]), ('LINE', [(0.92, 0.78), (0.94, 0.2)]), ('FILL', [(0.14, 0.24), (0.86, 0.24), (0.78, 0.4), (0.22, 0.4)])],
    'DECAY': [('FILL', _round(0.26, 0.5, 0.2)), ('LINE', [(0.52, 0.56), (0.7, 0.72)]), ('LINE', [(0.52, 0.44), (0.7, 0.28)]), ('LOOP', _round(0.82, 0.82, 0.13)), ('LOOP', _round(0.82, 0.18, 0.13))],
    'LIFE': [('FILL', [(0.12, 0.12), (0.14, 0.55), (0.4, 0.85), (0.92, 0.92), (0.85, 0.42), (0.55, 0.15)]), ('LINE', [(0.02, 0.02), (0.14, 0.14)])],
    'CELL': [('FILL', [(0.62, 1.0), (0.2, 0.42), (0.47, 0.42)]), ('FILL', [(0.38, 0.0), (0.8, 0.58), (0.53, 0.58)]), ('FILL', [(0.47, 0.42), (0.53, 0.42), (0.53, 0.58), (0.47, 0.58)])],
}


def words(pen, x, y, text, size, room, color, bold=False, lines=2, gap=1.18):
    """Centered text in up to so many lines, from y downward. Returns the height below."""
    rows = []
    for line in pen.wrap(text, size, room):
        rows.append(line)
    if len(rows) > lines:
        rows = rows[:lines - 1] + [" ".join(rows[lines - 1:])]
    for line in rows:
        line = pen.fit(line, size, room, 0, bold)
        pen.text(x - pen.wide(line, size, 0, bold) / 2, y, line, size, color, bold)
        y -= size * gap
    return y


def shells(under, over, x, y, r, counts, tone, beat, ui, come=1.0):
    """An atom with its electrons in shells, as schoolbooks draw it."""
    n = len(counts)
    for k in range(6, 0, -1):
        under.circle(x, y, r * 0.05 * k * come, (*mix(tone, WHITE, 0.35), 0.16), 20)
    for s, count in enumerate(counts):
        q = r * (0.36 + 0.64 * (s + 1) / n) * smooth(come * 1.6 - s * 0.6 / n)
        outer = s == n - 1
        arc(under, x, y, q, 0, 360, (*tone, 0.55 if outer else 0.3), 48)
        turn = beat * (26 - 3 * s) * (1 if s % 2 else -1)
        for k in range(count):
            a = math.radians(turn + 360 * k / count)
            px, py = x + q * math.cos(a), y + q * math.sin(a)
            size = (2.6 if outer else 1.9) * ui
            if outer:
                glow_dot(under, px, py, size * 2.6, tone, 0.35)
            over.circle(px, py, size, (*(mix(tone, INK, 0.1) if outer else mix(tone, WHITE, 0.25)), come), 8)


def glow_dot(pen, x, y, r, tone, alpha, count=10):
    ring = [(x + r * math.cos(2 * math.pi * k / count), y + r * math.sin(2 * math.pi * k / count)) for k in range(count)]
    for a, b in zip(ring, [*ring[1:], ring[0]]):
        _tri(pen, [(x, y), a, b], [(*tone, alpha), (*tone, 0), (*tone, 0)])
