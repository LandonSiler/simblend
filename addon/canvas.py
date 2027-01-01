# SPDX-License-Identifier: GPL-3.0-or-later
"""Flat drawing for the labels and for the pages that the add-on draws itself.

Shapes are collected with their colors and drawn in one go, texts after them. What looks the same as before is not
worked out again: see stencil().
"""
import math
from contextlib import contextmanager
from itertools import chain, islice

import numpy as np

from . import theme

ROUND = 5       # points in each rounded corner
_widths = {}
_stencils = {}          # {what: [what it put on each canvas]}, the ones used last at the end
STENCILS = 5000         # so many are kept
_circles = {}           # {number of corners: the points of a circle}


def around(count):
    """[(cosine, sine)] of the corners of a circle."""
    if count not in _circles:
        _circles[count] = [(math.cos(2 * math.pi * k / count), math.sin(2 * math.pi * k / count)) for k in range(count)]
    return _circles[count]


def stencil(pens, key, x, y, paint, fade=1.0):
    """Put something onto one or more canvases that often looks the same. paint(*pens, x, y) draws it.

    key must name everything that its look depends on, except for its place. What was drawn for the same key before is only
    moved to its place. With None it is drawn anew.
    """
    held = [pen.fade for pen in pens]
    for pen in pens:
        pen.fade *= fade
    _put(pens, key, x, y, paint)
    for pen, old in zip(pens, held):
        pen.fade = old


def _put(pens, key, x, y, paint):
    if key is None:
        paint(*pens, x, y)
        return
    key = key, *[(pen.ui, pen.fade) for pen in pens]
    kept = _stencils.pop(key, None)
    if kept is None:
        drafts = {id(pen): Canvas(pen.ui, pen.fade) for pen in pens}
        paint(*[drafts[id(pen)] for pen in pens], 0.0, 0.0)
        kept = [draft.frozen() for draft in drafts.values()]
        if len(_stencils) >= STENCILS:
            for old in list(islice(_stencils, STENCILS // 4)):
                del _stencils[old]
    _stencils[key] = kept
    for pen, piece in zip({id(pen): pen for pen in pens}.values(), kept):
        pen.lay(piece, x, y)


def step(lit, count=40):
    """How much something glows, in steps too small to see, so that the same looks come back."""
    return round(lit * count) / count


def forget():
    _stencils.clear()


menu = None             # how wide the menu of a sim window is over a view, see desk.py


def margins(context):
    """(left, low, right, high) of the part of a region that no toolbar, sidebar or header covers."""
    region = context.region
    left, low, right, high = 0, 0, region.width, region.height
    for other in context.area.regions:
        if other.type == 'WINDOW' or other.width < 2 or other.height < 2:
            continue
        x, y = other.x - region.x, other.y - region.y
        if x >= region.width or y >= region.height or x + other.width <= 0 or y + other.height <= 0:
            continue
        if other.alignment == 'TOP':
            high = min(high, y)
        elif other.alignment == 'BOTTOM':
            low = max(low, y + other.height)
        elif other.alignment == 'LEFT':
            left = max(left, x + other.width)
        elif other.alignment == 'RIGHT':
            right = min(right, x)
    return max(left, menu(context) if menu else 0), low, right, high


def painted():
    """What changes the colors of this editor to those of the theme, or None. The labels in the 3D view have colors of their own."""
    import bpy
    paint, space = theme.now['paint'], bpy.context.space_data
    return None if paint.plain or space is None or space.type != 'NODE_EDITOR' else paint


class Canvas:
    def __init__(self, ui=1.0, fade=1.0, real=False):
        """real: its colors are those of real things, so they stay the same in every theme."""
        self.ui, self.fade, self.real = ui, fade, real
        self.clear()

    def clear(self):
        self.tris, self.tones, self.ends, self.end_tones, self.texts = [], [], [], [], []
        self.laid_tris, self.laid_ends = [], []     # (its place in the list above, points, colors, x, y) of what came as whole arrays
        self.spots = []     # (left, low, right, high, action, what), the last one lies on top

    # ---- whole pieces

    def frozen(self):
        """All that is on it, to lay it onto another canvas."""
        return (*_merged(self.tris, self.tones, self.laid_tris), *_merged(self.ends, self.end_tones, self.laid_ends), self.texts, self.spots)

    def lay(self, piece, x=0.0, y=0.0):
        """Add a frozen canvas, moved by x and y."""
        tris, tones, ends, end_tones, texts, spots = piece
        if len(tris):
            self.laid_tris.append((len(self.tris), tris, tones, x, y))
        if len(ends):
            self.laid_ends.append((len(self.ends), ends, end_tones, x, y))
        if texts:
            self.texts += [(a + x, b + y, *rest) for a, b, *rest in texts]
        if spots:
            self.spots += [(a + x, b + y, c + x, d + y, *rest) for a, b, c, d, *rest in spots]

    def lay_lines(self, ends, tones):
        """Many lines at once: arrays of (points, 2) and (points, 4)."""
        tones = np.array(tones, np.float32)
        tones[:, 3] *= self.fade
        self.laid_ends.append((len(self.ends), np.asarray(ends, np.float32), tones, 0.0, 0.0))

    # ---- shapes

    def _dim(self, color):
        return (color[0], color[1], color[2], color[3] * self.fade)

    def fan(self, ring, color, middle=None, low=None):
        """A filled shape that its middle can see all of. With low, the color at the bottom, it blends down to that."""
        middle = middle or (sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring))
        color = self._dim(color)
        if low is not None:
            r0, g0, b0, a0 = self._dim(low)
            r1, g1, b1, a1 = color[0] - r0, color[1] - g0, color[2] - b0, color[3] - a0
            highs = [p[1] for p in ring]
            y0 = min(highs)
            tall = max(max(highs) - y0, 1e-6)
            blend = []
            for y in (*highs, middle[1]):
                k = (y - y0) / tall
                blend.append((r0 + r1 * k, g0 + g1 * k, b0 + b1 * k, a0 + a1 * k))
            core, last = blend.pop(), len(ring) - 1
            for k, a in enumerate(ring):
                j = k + 1 if k < last else 0
                self.tris += (middle, a, ring[j])
                self.tones += (core, blend[k], blend[j])
            return
        for a, b in zip(ring, [*ring[1:], ring[0]]):
            self.tris += [middle, a, b]
        self.tones += [color] * (3 * len(ring))

    def line(self, points, color, closed=False):
        points, color = list(points), self._dim(color)
        for a, b in zip(points, points[1:] + (points[:1] if closed else [])):
            self.ends += [a, b]
            self.end_tones += [color] * 2

    @staticmethod
    def ring(x0, y0, x1, y1, r):
        r = min(max(r, 0), (x1 - x0) / 2, (y1 - y0) / 2)
        if r < 0.5:
            return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        out = []
        for cx, cy, start in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
            for k in range(ROUND + 1):
                a = math.radians(start + 90 * k / ROUND)
                out.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        return out

    def box(self, x0, y0, x1, y1, color, r=0.0, edge=None, low=None):
        ring = self.ring(x0, y0, x1, y1, r)
        if color and color[3] > 0:
            self.fan(ring, color, low=low)
        if edge and edge[3] > 0:
            self.line(ring, edge, True)
        elif color and color[3] > 0 and r > 0:
            self.line(ring, (*color[:3], color[3] * 0.5), True)     # hides the steps of the corners

    def circle(self, x, y, r, color, count=16):
        self.fan([(x + r * a, y + r * b) for a, b in around(count)], color, (x, y))

    def icon(self, key, x, y, size, color):
        """One of ICONS in a square with its lower left corner at x, y."""
        self.shape(ICONS.get(key, ()), x, y, size, color)

    def shape(self, rows, x, y, size, color):
        for kind, points in rows:
            spots = [(x + a * size, y + b * size) for a, b in points]
            if kind == 'FILL':
                self.fan(spots, color)
            else:
                self.line(spots, color, kind == 'LOOP')

    # ---- text

    @staticmethod
    def wide(text, size, font=0, bold=False):
        key = text, round(size, 2), font
        if key not in _widths:
            import blf
            if len(_widths) > 6000:
                _widths.clear()
            blf.size(font, size)
            _widths[key] = blf.dimensions(font, text)[0]
        return _widths[key] + (size * 0.06 if bold else 0)

    def text(self, x, y, text, size, color, bold=False, font=0, apart=0.0):
        """Returns where it ends. apart: extra room between the letters."""
        color = self._dim(color)
        if apart:
            for k, letter in enumerate(text):
                if letter != " ":
                    self.texts.append((x + self.wide(text[:k], size, font) + k * apart, y, letter, size, color, bold, font))
            return x + self.wide(text, size, font, bold) + len(text) * apart
        self.texts.append((x, y, text, size, color, bold, font))
        return x + self.wide(text, size, font, bold)

    def wrap(self, text, size, room, font=0):
        """Break a text into lines that fit."""
        out, line = [], ""
        for word in text.split():
            if line and self.wide(f"{line} {word}", size, font) > room:
                out.append(line)
                line = word
            else:
                line = f"{line} {word}".strip()
        return out + [line] if line else out

    def paragraph(self, x, top, room, text, size, color, bold=False, gap=1.45):
        """A text over several lines. Returns the height below it."""
        for line in self.wrap(text, size, room):
            top -= size * gap
            self.text(x, top + size * 0.3, line, size, color, bold)
        return top

    def fit(self, text, size, room, font=0, bold=False):
        if self.wide(text, size, font, bold) <= room:
            return text
        while text and self.wide(text + "...", size, font, bold) > room:
            text = text[:-1]
        return text.rstrip() + "..."

    # ---- places to click

    def spot(self, x0, y0, x1, y1, action, what=None):
        self.spots.append((x0, y0, x1, y1, action, what))

    def hit(self, x, y):
        return next((s for s in reversed(self.spots) if s[0] <= x <= s[2] and s[1] <= y <= s[3]), None)

    # ---- drawing

    def cut(self, box):
        """Forget the places to click outside of a box."""
        x0, y0, x1, y1 = box
        self.spots = [(max(a, x0), max(b, y0), min(c, x1), min(d, y1), *rest) for a, b, c, d, *rest in self.spots
                      if a < x1 and c > x0 and b < y1 and d > y0]

    def draw(self, wide=1.5, shadow=0.0, clip=None):
        """clip: (x0, y0, x1, y1) that nothing is drawn outside of."""
        with clipped(clip):
            self._draw(wide, shadow)

    def _draw(self, wide, shadow):
        import blf
        import gpu
        paint = None if self.real else painted()

        def ready(points, tones, laid):
            spots, color = _merged(points, tones, laid)
            return spots, paint.many(color) if paint else color
        gpu.state.blend_set('ALPHA')
        if self.tris or self.laid_tris:
            shader = gpu.shader.from_builtin('SMOOTH_COLOR')
            shader.bind()
            _batch('TRIS', *ready(self.tris, self.tones, self.laid_tris)).draw(shader)
        if self.ends or self.laid_ends:
            shader = gpu.shader.from_builtin('POLYLINE_FLAT_COLOR')
            shader.bind()
            shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
            shader.uniform_float("lineWidth", wide * self.ui)
            _batch('LINES', *ready(self.ends, self.end_tones, self.laid_ends)).draw(shader)
        for font in {t[6] for t in self.texts}:
            if shadow:
                blf.enable(font, blf.SHADOW)
                blf.shadow(font, 5, 0, 0, 0, shadow)
            for x, y, text, size, color, bold, own in self.texts:
                if own != font:
                    continue
                blf.size(font, size)
                blf.color(font, *(paint.one(color) if paint else color))
                for step in (0,) if not bold else (0, 0.05) if size < 14 * self.ui else (0, 0.03, 0.06):      # the built-in font has no bold kind
                    blf.position(font, x + step * size, y, 0)
                    blf.draw(font, text)
            if shadow:
                blf.disable(font, blf.SHADOW)
        gpu.state.blend_set('NONE')


def _merged(points, tones, laid):
    """Points and colors as arrays, with the pieces that were laid between them in their places."""
    n = len(points)
    pos = np.fromiter(chain.from_iterable(points), np.float32, 2 * n).reshape(n, 2)
    color = np.fromiter(chain.from_iterable(tones), np.float32, 4 * n).reshape(n, 4)
    if not laid:
        return pos, color
    spots, colors, moves, sizes, last = [], [], [], [], 0
    for at, some, some_tones, x, y in laid:
        if at > last:
            spots.append(pos[last:at])
            colors.append(color[last:at])
            moves.append((0.0, 0.0))
            sizes.append(at - last)
            last = at
        spots.append(some)
        colors.append(some_tones)
        moves.append((x, y))
        sizes.append(len(some))
    if last < n:
        spots.append(pos[last:])
        colors.append(color[last:])
        moves.append((0.0, 0.0))
        sizes.append(n - last)
    return np.concatenate(spots) + np.repeat(np.array(moves, np.float32), sizes, 0), np.concatenate(colors)


def _batch(kind, spots, color):
    """The same as batch_for_shader, but several times as fast, because the numbers go over as whole arrays."""
    import gpu
    n = len(spots)
    pos = np.zeros((n, 3), np.float32)
    pos[:, :2] = spots
    look = gpu.types.GPUVertFormat()
    look.attr_add(id="pos", comp_type='F32', len=3, fetch_mode='FLOAT')
    look.attr_add(id="color", comp_type='F32', len=4, fetch_mode='FLOAT')
    held = gpu.types.GPUVertBuf(format=look, len=n)
    held.attr_fill("pos", pos)
    held.attr_fill("color", color)
    return gpu.types.GPUBatch(type=kind, buf=held)


@contextmanager
def clipped(box):
    """Keep all drawing inside a box of the region."""
    if box is None:
        yield
        return
    import gpu
    old = gpu.state.scissor_get()
    x0, y0 = max(int(box[0]), old[0]), max(int(box[1]), old[1])
    x1, y1 = min(int(box[2]), old[0] + old[2]), min(int(box[3]), old[1] + old[3])
    gpu.state.scissor_test_set(True)
    gpu.state.scissor_set(x0, y0, max(x1 - x0, 1), max(y1 - y0, 1))
    try:
        yield
    finally:
        gpu.state.scissor_set(*old)


def _arc(cx, cy, r, start, stop, count=10):
    return [(cx + r * math.cos(math.radians(start + (stop - start) * k / (count - 1))),
             cy + r * math.sin(math.radians(start + (stop - start) * k / (count - 1)))) for k in range(count)]


# Small pictures in a square from 0 to 1. LINE, LOOP and FILL say how the points are used.
ICONS = {
    'HOME': [('LINE', [(0.0, 0.48), (0.5, 0.95), (1.0, 0.48)]), ('LINE', [(0.16, 0.6), (0.16, 0.04), (0.84, 0.04), (0.84, 0.6)]), ('LINE', [(0.4, 0.04), (0.4, 0.36), (0.6, 0.36), (0.6, 0.04)])],
    'WINDOW': [('LINE', [(0.5, 0.86), (0.06, 0.86), (0.06, 0.04), (0.88, 0.04), (0.88, 0.46)]), ('LINE', [(0.42, 0.5), (0.97, 0.97)]), ('LINE', [(0.66, 0.97), (0.97, 0.97), (0.97, 0.66)])],
    'PALETTE': [('LOOP', _arc(0.5, 0.5, 0.46, 0, 337, 16)), *[('FILL', _arc(x, y, 0.1, 0, 315, 8)) for x, y in ((0.3, 0.38), (0.34, 0.66), (0.6, 0.74))], ('LINE', _arc(0.72, 0.34, 0.14, 60, 260, 7))],
    'SHEET': [('LINE', [(0.0, 0.5), (0.18, 0.5), (0.25, 0.72), (0.38, 0.28), (0.5, 0.72), (0.62, 0.28), (0.75, 0.72), (0.82, 0.5), (1.0, 0.5)]), ('LINE', [(0.0, 0.5), (0.0, 0.05), (1.0, 0.05), (1.0, 0.5)])],
    'BOARD': [('LOOP', [(0.02, 0.1), (0.98, 0.1), (0.98, 0.9), (0.02, 0.9)]), ('LINE', [(0.02, 0.5), (0.98, 0.5)]), *[('FILL', _arc(x, y, 0.055, 0, 300, 6)) for x in (0.2, 0.4, 0.6, 0.8) for y in (0.3, 0.7)]],
    'RULER': [('LOOP', [(0.02, 0.3), (0.98, 0.3), (0.98, 0.7), (0.02, 0.7)]), *[('LINE', [(x, 0.7), (x, y)]) for x, y in ((0.2, 0.5), (0.35, 0.56), (0.5, 0.45), (0.65, 0.56), (0.8, 0.5))]],
    'CLOCK': [('LOOP', _arc(0.5, 0.5, 0.46, 0, 340, 18)), ('LINE', [(0.5, 0.8), (0.5, 0.5), (0.72, 0.38)])],
    'WEIGHT': [('LOOP', [(0.24, 0.62), (0.76, 0.62), (0.94, 0.04), (0.06, 0.04)]), ('LOOP', _arc(0.5, 0.78, 0.16, 0, 330, 12)), ('LINE', [(0.5, 0.48), (0.5, 0.2)]), ('LINE', [(0.36, 0.32), (0.5, 0.18), (0.64, 0.32)])],
    'EYE': [('LOOP', [(0.0, 0.5), (0.2, 0.74), (0.5, 0.84), (0.8, 0.74), (1.0, 0.5), (0.8, 0.26), (0.5, 0.16), (0.2, 0.26)]), ('FILL', _arc(0.5, 0.5, 0.17, 0, 324, 12))],
    'CHIP': [('LOOP', [(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)]), ('LOOP', [(0.38, 0.38), (0.62, 0.38), (0.62, 0.62), (0.38, 0.62)]),
             *[('LINE', p) for k in (0.35, 0.65) for p in ([(k, 0.8), (k, 1.0)], [(k, 0.2), (k, 0.0)], [(0.8, k), (1.0, k)], [(0.2, k), (0.0, k)])]],
    'ARROWS': [('LINE', [(0.0, 0.5), (1.0, 0.5)]), ('LINE', [(0.72, 0.78), (1.0, 0.5), (0.72, 0.22)]), ('LINE', [(0.0, 0.25), (0.0, 0.75)])],
    'SUN': [('FILL', _arc(0.5, 0.5, 0.2, 0, 330, 12)), *[('LINE', [(0.5 + 0.31 * math.cos(k * math.pi / 4), 0.5 + 0.31 * math.sin(k * math.pi / 4)), (0.5 + 0.49 * math.cos(k * math.pi / 4), 0.5 + 0.49 * math.sin(k * math.pi / 4))]) for k in range(8)]],
    'SHIELD': [('LOOP', [(0.5, 1.0), (0.9, 0.84), (0.88, 0.45), (0.72, 0.2), (0.5, 0.02), (0.28, 0.2), (0.12, 0.45), (0.1, 0.84)]), ('LINE', [(0.3, 0.55), (0.46, 0.38), (0.72, 0.7)])],
    'COIL': [('LINE', [(0.0, 0.3), (0.08, 0.3), *[p for k in range(4) for p in _arc(0.185 + 0.21 * k, 0.42, 0.105, 180, 0, 7)], (0.92, 0.3), (1.0, 0.3)])],
    'VOLTS': [('FILL', [(0.62, 1.0), (0.2, 0.42), (0.47, 0.42)]), ('FILL', [(0.38, 0.0), (0.8, 0.58), (0.53, 0.58)]),
              ('FILL', [(0.47, 0.42), (0.53, 0.42), (0.53, 0.58), (0.47, 0.58)])],
    'AMPS': [('LINE', [(0.02, 0.5), (0.6, 0.5)]), ('FILL', [(0.55, 0.2), (1.0, 0.5), (0.55, 0.8)]),
             ('LINE', [(0.1, 0.78), (0.4, 0.78)]), ('LINE', [(0.1, 0.22), (0.4, 0.22)])],
    'WATTS': [('LOOP', _arc(0.5, 0.62, 0.32, -50, 230, 14)), ('LINE', [(0.36, 0.22), (0.64, 0.22)]),
              ('LINE', [(0.4, 0.07), (0.6, 0.07)])],
    'HEAT': [('FILL', [(0.5, 1.0), (0.24, 0.6), (0.14, 0.32), (0.26, 0.08), (0.5, 0.0), (0.74, 0.08), (0.86, 0.32),
                       (0.78, 0.55), (0.66, 0.48), (0.62, 0.72)])],
    'TEMPERATURE': [('LOOP', [*_arc(0.5, 0.85, 0.12, 0, 180, 6), *_arc(0.5, 0.2, 0.2, 128, 412, 12)]),
                    ('FILL', _arc(0.5, 0.2, 0.11, 0, 324, 10)), ('LINE', [(0.5, 0.2), (0.5, 0.62)])],
    'ENERGY': [('LOOP', [(0.04, 0.25), (0.86, 0.25), (0.86, 0.75), (0.04, 0.75)]),
               ('FILL', [(0.88, 0.4), (1.0, 0.4), (1.0, 0.6), (0.88, 0.6)]),
               ('FILL', [(0.14, 0.35), (0.5, 0.35), (0.5, 0.65), (0.14, 0.65)])],
    'RIPPLE': [('LINE', [(k / 14, 0.5 + 0.32 * math.sin(k / 14 * 4 * math.pi)) for k in range(15)])],
    'SPEED': [('LINE', _arc(0.5, 0.35, 0.45, 200, -20, 12)), ('LINE', [(0.5, 0.35), (0.78, 0.66)])],
    'PRESSURE': [('LOOP', _arc(0.5, 0.5, 0.46, 0, 337, 16)), ('LINE', [(0.5, 0.5), (0.74, 0.74)]),
                 ('LINE', [(0.3, 0.26), (0.7, 0.26)])],
    'FLOW': [('FILL', [(0.5, 1.0), (0.26, 0.6), (0.16, 0.36), (0.26, 0.12), (0.5, 0.02), (0.74, 0.12), (0.84, 0.36),
                       (0.74, 0.6)])],
    'VOLUME': [('LINE', [(0.08, 0.95), (0.08, 0.06), (0.92, 0.06), (0.92, 0.95)]),
               ('FILL', [(0.16, 0.13), (0.84, 0.13), (0.84, 0.55), (0.16, 0.55)])],
    'CHEMICAL': [('LOOP', [(0.38, 0.95), (0.62, 0.95), (0.62, 0.6), (0.92, 0.05), (0.08, 0.05), (0.38, 0.6)]),
                 ('FILL', [(0.18, 0.1), (0.82, 0.1), (0.68, 0.35), (0.32, 0.35)])],
    'STATE': [('LOOP', _arc(0.5, 0.5, 0.42, 0, 330, 12)), ('FILL', _arc(0.5, 0.5, 0.2, 0, 324, 10))],
    'GROUND': [('LINE', [(0.5, 1.0), (0.5, 0.55)]), ('LINE', [(0.05, 0.55), (0.95, 0.55)]),
               ('LINE', [(0.22, 0.33), (0.78, 0.33)]), ('LINE', [(0.4, 0.11), (0.6, 0.11)])],
    'WARNING': [('LOOP', [(0.5, 0.95), (0.03, 0.08), (0.97, 0.08)]), ('LINE', [(0.5, 0.65), (0.5, 0.36)]),
                ('LINE', [(0.5, 0.24), (0.5, 0.19)])],
    'PLAY': [('FILL', [(0.15, 0.0), (0.95, 0.5), (0.15, 1.0)])],
    'PAUSE': [('FILL', [(0.1, 0.0), (0.38, 0.0), (0.38, 1.0), (0.1, 1.0)]), ('FILL', [(0.62, 0.0), (0.9, 0.0), (0.9, 1.0), (0.62, 1.0)])],
    'BACK': [('LINE', [(0.65, 0.95), (0.2, 0.5), (0.65, 0.05)])],
    'NEXT': [('LINE', [(0.35, 0.95), (0.8, 0.5), (0.35, 0.05)])],
    'CHAT': [('LOOP', [(0.12, 0.92), (0.88, 0.92), (0.98, 0.82), (0.98, 0.4), (0.88, 0.3), (0.45, 0.3), (0.2, 0.06), (0.22, 0.3), (0.12, 0.3), (0.02, 0.4), (0.02, 0.82)]),
             ('FILL', _arc(0.28, 0.61, 0.06, 0, 324, 10)), ('FILL', _arc(0.5, 0.61, 0.06, 0, 324, 10)), ('FILL', _arc(0.72, 0.61, 0.06, 0, 324, 10))],
    'POWER': [('LINE', _arc(0.5, 0.46, 0.42, 125, 415, 14)), ('LINE', [(0.5, 0.98), (0.5, 0.5)])],
    'UPDATE': [('LINE', [(0.5, 0.98), (0.5, 0.32)]), ('LINE', [(0.24, 0.56), (0.5, 0.3), (0.76, 0.56)]), ('LINE', [(0.06, 0.3), (0.06, 0.05), (0.94, 0.05), (0.94, 0.3)])],
    'PLUS': [('LINE', [(0.5, 0.1), (0.5, 0.9)]), ('LINE', [(0.1, 0.5), (0.9, 0.5)])],
    'MINUS': [('LINE', [(0.1, 0.5), (0.9, 0.5)])],
    'DOWN': [('LINE', [(0.08, 0.7), (0.5, 0.28), (0.92, 0.7)])],
    'PUZZLE': [('LOOP', [(0.06, 0.06), (0.74, 0.06), (0.74, 0.3), *_arc(0.82, 0.42, 0.13, -110, 110, 8), (0.74, 0.54), (0.74, 0.78), (0.52, 0.78), *_arc(0.4, 0.86, 0.13, -20, 200, 8), (0.28, 0.78), (0.06, 0.78)])],
    'BUILD': [('LINE', [(0.02, 0.06), (0.98, 0.06)]), ('LOOP', [(0.04, 0.74), (0.96, 0.74), (0.96, 0.92), (0.04, 0.92)]), ('LOOP', [(0.14, 0.06), (0.3, 0.06), (0.3, 0.74), (0.14, 0.74)]),
              ('LOOP', [(0.7, 0.06), (0.86, 0.06), (0.86, 0.74), (0.7, 0.74)])],
    'COPY': [('LOOP', [(0.3, 0.3), (0.95, 0.3), (0.95, 0.95), (0.3, 0.95)]), ('LINE', [(0.7, 0.3), (0.7, 0.05), (0.05, 0.05), (0.05, 0.7), (0.3, 0.7)])],
    'CHECK': [('LINE', [(0.08, 0.5), (0.38, 0.16), (0.94, 0.86)])],
    'TABLE': [('LINE', [(0.05, 0.1), (0.05, 0.92), (0.28, 0.92), (0.28, 0.1)]), ('LINE', [(0.72, 0.1), (0.72, 0.92), (0.95, 0.92), (0.95, 0.1)]), ('LINE', [(0.05, 0.1), (0.95, 0.1)]),
              ('LINE', [(0.05, 0.38), (0.95, 0.38)]), ('LINE', [(0.05, 0.65), (0.28, 0.65)]), ('LINE', [(0.72, 0.65), (0.95, 0.65)]), ('LINE', [(0.5, 0.1), (0.5, 0.38)])],
    'ATOM': [('LOOP', [(0.5 + 0.48 * math.cos(a * math.pi / 9) * math.cos(t) - 0.19 * math.sin(a * math.pi / 9) * math.sin(t),
                        0.5 + 0.48 * math.cos(a * math.pi / 9) * math.sin(t) + 0.19 * math.sin(a * math.pi / 9) * math.cos(t)) for a in range(18)]) for t in (0.0, math.pi / 3, -math.pi / 3)]
            + [('FILL', _arc(0.5, 0.5, 0.09, 0, 315, 8))],
    'CYCLE': [('LINE', _arc(0.5, 0.5, 0.42, 20, 150, 9)), ('LINE', _arc(0.5, 0.5, 0.42, 200, 330, 9)), ('LINE', [(0.93, 0.84), (0.9, 0.62), (0.68, 0.64)]), ('LINE', [(0.07, 0.16), (0.1, 0.38), (0.32, 0.36)])],
    'TARGET': [('LOOP', _arc(0.5, 0.5, 0.3, 0, 330, 12)), ('LINE', [(0.5, 1), (0.5, 0.7)]), ('LINE', [(0.5, 0), (0.5, 0.3)]),
               ('LINE', [(0, 0.5), (0.3, 0.5)]), ('LINE', [(1, 0.5), (0.7, 0.5)])],
    'TUNE': [('LINE', [(0, 0.75), (1, 0.75)]), ('LINE', [(0, 0.25), (1, 0.25)]), ('FILL', _arc(0.3, 0.75, 0.14, 0, 330, 10)),
             ('FILL', _arc(0.7, 0.25, 0.14, 0, 330, 10))],
    'LINKS': [('LOOP', _arc(0.2, 0.5, 0.17, 0, 330, 10)), ('LOOP', _arc(0.82, 0.82, 0.15, 0, 330, 10)),
              ('LOOP', _arc(0.82, 0.18, 0.15, 0, 330, 10)), ('LINE', [(0.36, 0.58), (0.68, 0.75)]), ('LINE', [(0.36, 0.42), (0.68, 0.25)])],
    'BOLT': [('LOOP', [(0.18, 0.98), (0.82, 0.98), (0.82, 0.74), (0.18, 0.74)]), ('LINE', [(0.36, 0.74), (0.36, 0.1), (0.5, 0.0), (0.64, 0.1), (0.64, 0.74)]),
             ('LINE', [(0.36, 0.5), (0.64, 0.6)]), ('LINE', [(0.36, 0.34), (0.64, 0.44)]), ('LINE', [(0.36, 0.18), (0.64, 0.28)])],
    'BOOK': [('LOOP', [(0.5, 0.82), (0.05, 0.92), (0.05, 0.14), (0.5, 0.05), (0.95, 0.14), (0.95, 0.92)]),
             ('LINE', [(0.5, 0.82), (0.5, 0.05)])],
}
