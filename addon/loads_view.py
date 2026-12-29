# SPDX-License-Identifier: GPL-3.0-or-later
"""The Structure tab: every beam, column, slab and wall by how hard it works, and what goes on inside of the chosen one."""
import math
import time

import bpy
import numpy as np

from . import guide, holo, loads, masses
from .canvas import Canvas, margins
from .extend_view import _scroll
from .guide import CYAN, ICE, INK, SOFT, WARM, WHITE, _mix, _smooth
from .pace import timed, touch

EDITOR = 'FlowStructureTree'
RAIL = 238
now = {'pick': None, 'scroll': 0.0, 'goal': 0.0, 'most': 0.0, 'clock': 0.0, 'tick': 0.0, 'opened': 0.0, 'piece': None, 'spot': None, 'note': ("", False, -99.0)}
_ease, _canvas = {}, {}
_laid = {}              # {part of the page: (what its look depends on, the drawing)}, only the last of each


def places():
    return [(w, a) for w in bpy.context.window_manager.windows for a in w.screen.areas
            if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type == EDITOR]


def redraw():
    for _window, area in places():
        area.tag_redraw()


def say(text, bad=False):
    now['note'] = text, bad, now['clock']
    redraw()


def _keep(pen, part, key, paint):
    """Draw a part of the page that stays the same between two results only once. paint(pen) draws it."""
    key = loads.now['stamp'], now['piece'], pen.ui, *key
    old = _laid.get(part)
    if old is None or old[0] != key:
        draft = Canvas(pen.ui)
        paint(draft)
        old = _laid[part] = key, draft.frozen()
    pen.lay(old[1])


def _lit(what):
    return _ease.get(what, 0.0)


def _tone(use):
    return tuple(float(v) for v in _deep(loads.shade(use)))


def _deep(color):
    """The palest colors of the scale would vanish on white."""
    return np.asarray(color) * (1 - 0.35 * max(float(np.min(color)) - 0.35, 0))


def _button(pen, x, y, text, icon, action, what, ui, color=CYAN, strong=False):
    return guide._button(pen, x, y, text, icon, action, what, ui, color, strong, _lit((action, what)))


def _chosen(b):
    """The piece on the page: the selected one of the scene, or else the one that works hardest."""
    obj = bpy.context.view_layer.objects.active
    names = {p.name: p for p in b.solid}
    if obj and obj.select_get() and obj.name in names:
        now['piece'] = obj.name
    if now['piece'] not in names:
        now['piece'] = max(b.solid, key=lambda p: (p.name in b.loose, p.use)).name
    return names[now['piece']]


def _percent(p, b):
    return "Not held" if p.name in b.loose else f"{p.use:.0%}" if p.use < 10 else "Over 1000%"


def _rail(pen, b, x0, y0, x1, y1, ui, metric):
    """All pieces, the one that works hardest first."""
    pen.fan([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (1, 1, 1, 0.75), low=(1, 1, 1, 0.35))
    pen.line([(x1, y0), (x1, y1)], (*CYAN, 0.35))
    top = guide.heading(pen, x0 + 22 * ui, x1 - 22 * ui, y0, y1, "STRUCTURE", "構造解析", ui)
    if b is None:
        return
    rows = sorted(b.solid, key=lambda p: (p.name not in b.loose, -p.use))
    tall, a, c = 44 * ui, x0 + 14 * ui, x1 - 14 * ui
    room = top - y0 - 10 * ui
    now['most'] = max(len(rows) * tall - room, 0.0)
    for k, p in enumerate(rows):
        high = top - k * tall + now['scroll']
        low = high - tall + 6 * ui
        if high > top + 1 or low < y0:
            continue
        on, lit = p.name == now['piece'], _lit(('PIECE', p.name))
        tone = _tone(p.use) if p.name not in b.loose else SOFT
        g = max(0.6 * lit, 1.0 if on else 0.0)
        if g > 0.01:
            pen.fan([(a, low), (c - 9 * ui, low), (c, (low + high) / 2), (c - 9 * ui, high), (a, high)], (*tone, 0.24 * g), low=(*tone, 0.08 * g))
        pen.box(a, low, a + (3 + 2 * g) * ui, high, (*tone, 0.6 + 0.4 * g))
        text = _percent(p, b)
        wide = pen.wide(text, 10.5 * ui, 0, True)
        pen.text(a + 14 * ui, high - 15 * ui, pen.fit(p.name, 11 * ui, c - a - wide - 46 * ui, 0, on), 11 * ui, (*INK, 1), on)
        pen.text(c - 14 * ui - wide, high - 15 * ui, text, 10.5 * ui, (*_mix(tone, INK, 0.35), 1), True)
        bar0, bar1, y = a + 14 * ui, c - 16 * ui, low + 7 * ui
        pen.box(bar0, y, bar1, y + 5 * ui, (*SOFT, 0.16), 2 * ui)
        share = min(p.use, 1.25) / 1.25 * _smooth((now['clock'] - now['opened'] - 0.02 * k) / 0.5)
        if share > 0.01:
            pen.box(bar0, y, bar0 + (bar1 - bar0) * share, y + 5 * ui, (*tone, 0.95), 2 * ui)
        x = bar0 + (bar1 - bar0) / 1.25
        pen.line([(x, y - 2 * ui), (x, y + 7 * ui)], (*INK, 0.45))
        pen.spot(a, low, c, high, 'PIECE', p.name)
    _scroll(pen, x1, y0, top, ui)


def _top(pen, room, ui, title, line, buttons):
    x0, y0, x1, y1 = room
    edge, bar = 28 * ui, y1 - 58 * ui
    pen.fan([(x0, bar), (x1, bar), (x1, y1), (x0, y1)], (1, 1, 1, 0.9), low=(1, 1, 1, 0.82))
    pen.line([(x0 + edge, bar), (x1 - edge, bar)], (*CYAN, 0.5))
    total = sum(pen.wide(t[0], 11.5 * ui, 0, True) + 50 * ui for t in buttons)
    small = min((x1 - x0 - 2 * edge) * 0.72 / max(total, 1), 1.0) * ui
    x = x1 - edge - total * small / ui + 10 * small
    space = x - x0 - edge - 20 * ui
    text, bad, at = now['note']
    if text and now['clock'] - at < 7:
        line = text
    if space > 60 * ui:
        pen.text(x0 + edge, y1 - 27 * ui, pen.fit(title, 16 * ui, space, 0, True), 16 * ui, (*INK, 1), True)
        pen.text(x0 + edge, y1 - 46 * ui, pen.fit(line, 10.5 * ui, space), 10.5 * ui, (*((WARM if bad else _mix(CYAN, INK, 0.4)) if line == text else SOFT), 1), line == text)
    for text, icon, action, what, strong in buttons:
        x = _button(pen, x, y1 - 29 * ui - 12 * small, text, icon, action, what, small, CYAN, strong) + 10 * small
    return bar


def _gauge(pen, x, y, r, p, b, ui):
    """A hexagon that fills up with the share of the strength in use."""
    loose = p.name in b.loose
    tone = SOFT if loose else _tone(p.use)
    holo.cell(pen, x, y, r, tone, 0.25 + (0.35 * (1 + math.sin(now['clock'] * 5)) if p.use > 1 or loose else 0), now['clock'], 0.10)
    k = min(p.use, 1.0) * _smooth((now['clock'] - now['opened']) / 0.7)
    ring = holo.hexagon(x, y, r * 0.86)
    if k > 0.01 and not loose:
        level = y - r * 0.86 + 2 * r * 0.86 * k
        low = []
        for m in range(6):
            (ax, ay), (bx, by) = ring[m - 1], ring[m]
            if (ay <= level) != (by <= level):
                w = (level - ay) / (by - ay)
                low.append((ax + (bx - ax) * w, level))
            if by <= level:
                low.append((bx, by))
        if len(low) > 2:
            pen.fan(low, (*tone, 0.62), low=(*tone, 0.24))
    text = "?" if loose else f"{p.use:.0%}" if p.use < 10 else ">999%"
    size = r * 0.42 * min(1, 4 / max(len(text), 4) * 1.15)
    pen.text(x - pen.wide(text, size, 0, True) / 2, y - size * 0.25, text, size, (*INK, 1), True)
    small = "OF THE ALLOWED"
    pen.text(x - (pen.wide(small, 6.5 * ui) + 13 * 0.6 * ui) / 2, y - r * 0.42, small, 6.5 * ui, (*_mix(tone, INK, 0.5), 1), True, apart=0.6 * ui)


def _facts(p, b, metric):
    say_ = loads.say
    rows = [("Material", p.stuff.name), ("Own weight", say_('mass', p.weight, metric))]
    if p.kind == 'BEAM':
        s = p.shape
        rows += [("Length", say_('length', p.long, metric)), ("Longest free part", say_('length', p.free, metric)),
                 ("Cross-section", say_('area', s.area, metric)), ("Bending stiffness I", say_('inertia', s.iy, metric))]
        k = int(p.uses.argmax())
        N, _Vy, _Vz, _T, My, Mz = p.force
        rows += [("Bending", say_('moment', float(np.hypot(My, Mz).max()), metric)), ("Shear", say_('force', float(np.hypot(p.force[1], p.force[2]).max()), metric)),
                 ("Pressed with" if N[np.abs(N).argmax()] < 0 else "Pulled with", say_('force', float(np.abs(N).max()), metric)),
                 ("Stress", say_('stress', float(max(p.stress_high.max(), -p.stress_low.min())), metric))]
        if N.min() < 0 and p.stands:
            rows.append(("Allowed when pressed", say_('stress', p.reach, metric)))
    else:
        rows += [("Size", f"{say_('length', p.size[0], metric)} x {say_('length', p.size[1], metric)}"), ("Thickness", say_('length', p.thick, metric)),
                 ("Bending in each " + ("meter" if metric else "foot"), say_('moment', float(np.abs(p.bent[..., :2]).max()) * (1 if metric else masses.FOOT), metric)),
                 ("Stress", say_('stress', float(p.stress.max()), metric))]
        if p.area_load:
            rows.append(("Load on top", say_('spread', p.area_load, metric)))
    rows.append(("Bends by", say_('length', p.sag, metric)))
    if p.sag > 1e-9 and not (p.kind == 'BEAM' and p.stands):
        ratio = (p.long if p.kind == 'BEAM' else p.size[0]) / p.sag
        rows.append(("Of its length", f"1/{ratio:,.0f}" + ("" if ratio >= 360 else ", more than 1/360")))
    return rows


def _panel_facts(pen, p, b, x0, y0, x1, y1, ui, metric):
    """What there is to know about the chosen piece. Only the gauge moves."""
    _keep(pen, 'FACTS', (x0, y0, x1, y1, metric), lambda pen: _facts_still(pen, p, b, x0, y0, x1, y1, ui, metric))
    if y1 - y0 < 300 * ui:
        r, pad = min(46 * ui, (y1 - y0) * 0.27), 16 * ui
    else:
        r, pad = min(56 * ui, (x1 - x0) * 0.19, (y1 - y0) * 0.24), 20 * ui
    _gauge(pen, x0 + pad + r, y1 - pad - r, r, p, b, ui)


def _facts_still(pen, p, b, x0, y0, x1, y1, ui, metric):
    tone = SOFT if p.name in b.loose else _tone(p.use)
    holo.panel(pen, x0, y0, x1, y1, tone, ui, 0.2, 14)
    pad = 20 * ui
    if y1 - y0 < 300 * ui:
        _facts_low(pen, p, b, x0, y0, x1, y1, ui, metric)
        return
    r = min(56 * ui, (x1 - x0) * 0.19, (y1 - y0) * 0.24)
    gx, gy = x0 + pad + r, y1 - pad - r
    short, line = loads.verdict(p, b)
    a = gx + r + 18 * ui
    pen.text(a, y1 - pad - 9 * ui, p.word.upper(), 8 * ui, (*_mix(tone, INK, 0.3), 1), True, apart=1.2 * ui)
    pen.text(a, y1 - pad - 30 * ui, short, 17 * ui, (*INK, 1), True)
    y = pen.paragraph(a, y1 - pad - 36 * ui, x1 - a - pad, line, 10 * ui, (*_mix(SOFT, INK, 0.35), 1))
    help_ = loads.advice(p, b)
    if help_:
        y = pen.paragraph(a, y - 5 * ui, x1 - a - pad, help_, 10 * ui, (*_mix(WARM, INK, 0.25), 1), True)
    top = min(gy - r, y) - 16 * ui
    pen.line([(x0 + pad, top), (x1 - pad, top)], (*tone, 0.35))
    rows = _facts(p, b, metric)
    count = 2 if x1 - x0 > 250 * ui else 1
    each, tall = (x1 - x0 - 2 * pad) / count, 35 * ui
    for k, (label, value) in enumerate(rows):
        x, y = x0 + pad + (k % count) * each, top - 32 * ui - (k // count) * tall
        if y < y0 + 8 * ui:
            break
        holo.readout(pen, x, y, label, value, tone, ui, 11, each - 10 * ui)


def _facts_low(pen, p, b, x0, y0, x1, y1, ui, metric):
    """The same in a low editor: the gauge at the left, the numbers beside it."""
    tone, pad = SOFT if p.name in b.loose else _tone(p.use), 16 * ui
    r = min(46 * ui, (y1 - y0) * 0.27)
    short, line = loads.verdict(p, b)
    pen.text(x0 + pad, y1 - 2 * pad - 2 * r - 6 * ui, short, 13 * ui, (*INK, 1), True)
    pen.paragraph(x0 + pad, y1 - 2 * pad - 2 * r - 9 * ui, 2 * r + 14 * ui, p.word, 9.5 * ui, (*SOFT, 1))
    a, top = x0 + pad + 2 * r + 24 * ui, y1 - pad
    if p.use > 0.9 or p.name in b.loose:
        top = pen.paragraph(a, top + 5 * ui, x1 - a - pad, f"{line}. {loads.advice(p, b)}".rstrip(". ") , 9.5 * ui, (*_mix(WARM, INK, 0.35), 1), True) - 6 * ui
    rows = _facts(p, b, metric)[1:]
    count = 2
    each, tall = (x1 - a - pad) / count, 31 * ui
    for k, (label, value) in enumerate(rows):
        x, y = a + (k % count) * each, top - 24 * ui - (k // count) * tall
        if y < y0 + 8 * ui:
            break
        holo.readout(pen, x, y, label, value, tone, ui, 10.5, each - 8 * ui)


def _curve(pen, p, x0, y0, x1, y1, title, x, v, tone, unit, metric, ui, note=""):
    """One diagram along a beam. The upper side of the picture is where v is above 0."""
    come = round(_smooth((now['clock'] - now['opened']) / 0.6), 2)
    _keep(pen, title, (x0, y0, x1, y1, metric, come), lambda pen: _curve_still(pen, p, x0, y0, x1, y1, title, x, v, tone, unit, metric, ui, note, come))
    low, high = y0 + 14 * ui, y1 - 27 * ui
    if not _still() and np.abs(v).max() > 0 and high - low >= 12 * ui:
        top, bottom = max(float(v.max()), 0.0), min(float(v.min()), 0.0)
        k = (high - low) / max(top - bottom, 1e-30)
        s = (now['clock'] * 0.22) % 1.0            # a point of light that runs along it
        holo.glow_dot(pen, x0 + 18 * ui + (x1 - x0 - 36 * ui) * s, low - bottom * k + float(np.interp(s * p.long, x, v)) * k * come, 7 * ui, tone, 0.45)


def _curve_still(pen, p, x0, y0, x1, y1, title, x, v, tone, unit, metric, ui, note, come):
    holo.panel(pen, x0, y0, x1, y1, tone, ui, 0.05, 8, deep=False, fill=0.04)
    a, c, low, high = x0 + 18 * ui, x1 - 18 * ui, y0 + 14 * ui, y1 - 27 * ui
    pen.text(x0 + 16 * ui, y1 - 17 * ui, title.upper(), 8 * ui, (*_mix(tone, INK, 0.35), 1), True, apart=1 * ui)
    top, bottom = max(float(v.max()), 0.0), min(float(v.min()), 0.0)
    span = max(top - bottom, 1e-30)
    if note:
        end = x0 + 26 * ui + pen.wide(title.upper(), 8 * ui, 0, True) + len(title) * ui
        pen.text(end, y1 - 17 * ui, pen.fit(note, 8.5 * ui, c - end - 90 * ui), 8.5 * ui, (*SOFT, 1))
    if high - low < 12 * ui:
        return
    zero = low + (high - low) * (-bottom) / span
    at = [(a + (c - a) * float(s), zero + (high - low) * float(w) / span * come) for s, w in zip(x / p.long, v)]
    for (ax, ay), (bx, by) in zip(at, at[1:]):
        if bx - ax < 0.01:
            continue
        pen.tris += [(ax, zero), (bx, zero), (bx, by), (ax, zero), (bx, by), (ax, ay)]
        pen.tones += [(*tone, 0.05), (*tone, 0.05), (*tone, 0.42), (*tone, 0.05), (*tone, 0.42), (*tone, 0.42)]
    pen.line([(a, zero), (c, zero)], (*INK, 0.35))
    pen.line(at, (*tone, 1))
    k = int(np.abs(v).argmax())
    if abs(v[k]) > 0:
        px, py = at[k]
        text = loads.say(unit, abs(float(v[k])), metric)
        holo.glow_dot(pen, px, py, 9 * ui, tone, 0.5)
        pen.circle(px, py, 3 * ui, (*WHITE, 1))
        pen.circle(px, py, 2 * ui, (*tone, 1))
        wide = pen.wide(text, 10.5 * ui, 0, True)
        pen.text(c - wide, y1 - 18 * ui, text, 10.5 * ui, (*INK, 1), True)


def _beam(pen, p, b, x0, y0, x1, y1, ui, metric):
    """The chosen beam with its cross-section, and what it feels along its length."""
    N, Vy, Vz, _T, My, Mz = p.force
    weak = np.abs(Mz).max() > np.abs(My).max()
    M, V = (Mz, Vy) if weak else (My, Vz)
    tone, gap = _tone(p.use), 12 * ui
    low = y1 - y0 < 380 * ui        # then the diagrams stand side by side
    first = min(max((y1 - y0) * (0.42 if low else 0.27), 78 * ui), 128 * ui)
    _keep(pen, 'STRIP', (x0, y1 - first, x1, y1, metric), lambda pen: _strip(pen, p, b, x0, y1 - first, x1, y1, ui, metric))
    rows = [("Bending", p.x, M, (0.42, 0.44, 0.96), 'moment', "above the line it pulls the lower side" if not p.stands else ""),
            ("Shear", p.x, V, (0.10, 0.66, 0.86), 'force', "how much one part slides past the next")]
    at = np.linspace(0, p.long, 61)
    moves = b.moved(p, p.center + np.outer(at, p.axes[0]))[0]
    chord = moves[0] + (moves[-1] - moves[0]) * (at / p.long)[:, None]
    side = p.main[1] if weak else p.main[2]
    bow = (moves - chord) @ side
    rows.append(("Bends by", at, bow, (0.86, 0.40, 0.80), 'length', "away from a straight line"))
    if np.abs(N).max() * 0.3 > np.abs(V).max():
        rows.insert(0, ("Pressed" if N[np.abs(N).argmax()] < 0 else "Pulled", p.x, np.abs(N), tone, 'force', "along its length"))
        rows.pop(2)
    if low:
        each = (x1 - x0 - gap * (len(rows) - 1)) / len(rows)
        for k, (title, x, v, color, unit, _note) in enumerate(rows):
            _curve(pen, p, x0 + k * (each + gap), y0, x0 + k * (each + gap) + each, y1 - first - gap, title, x, v, color, unit, metric, ui)
        return
    tall = (y1 - y0 - first - gap * len(rows)) / len(rows)
    y = y1 - first - gap
    for title, x, v, color, unit, note in rows:
        _curve(pen, p, x0, y - tall, x1, y, title, x, v, color, unit, metric, ui, note)
        y -= tall + gap


def _strip(pen, p, b, x0, y0, x1, y1, ui, metric):
    """The beam from the side in the colors of the 3D view, what holds it, and its cross-section."""
    tone = _tone(p.use)
    holo.panel(pen, x0, y0, x1, y1, tone, ui, 0.1, 12, deep=False)
    size = min((y1 - y0) - 50 * ui, 74 * ui)
    s = p.shape
    wide, high = s.wide[1] - s.wide[0], s.high[1] - s.high[0]
    k = size / max(wide, high)
    cx, cy = x1 - 26 * ui - max(size / 2, wide * k / 2), (y0 + y1) / 2 - 4 * ui
    mid = (s.wide[0] + s.wide[1]) / 2, (s.high[0] + s.high[1]) / 2
    cut = [(cx + (float(a) - mid[0]) * k, cy + (float(c) - mid[1]) * k) for q in s.pieces for a, c in q]
    _hatch(pen, s, cx, cy, k, mid, tone, ui)
    for a, c in zip(cut[::2], cut[1::2]):
        pen.line([a, c], (*_mix(tone, INK, 0.4), 1))
    text = f"{loads.say('length', wide, metric)} x {loads.say('length', high, metric)}"
    pen.text(min(cx - pen.wide(text, 8 * ui) / 2, x1 - 14 * ui - pen.wide(text, 8 * ui)), y0 + 9 * ui, text, 8 * ui, (*SOFT, 1))
    pen.text(x0 + 16 * ui, y1 - 18 * ui, "FROM THE SIDE", 8 * ui, (*_mix(tone, INK, 0.35), 1), True, apart=1 * ui)
    a, c = x0 + 30 * ui, cx - size / 2 - 44 * ui
    if c - a < 60 * ui:
        return
    thick = min(max((c - a) * high / p.long, 10 * ui), 30 * ui)
    y = (y0 + y1) / 2
    n = 48
    use = np.interp(np.linspace(0, p.long, n + 1), p.x, p.uses)
    tones = loads.shade(use)
    for j in range(n):
        xa, xb = a + (c - a) * j / n, a + (c - a) * (j + 1) / n
        ca, cb = (*map(float, tones[j]), 0.95), (*map(float, tones[j + 1]), 0.95)
        pale = lambda q: (*_mix(q[:3], WHITE, 0.55), 0.95)
        pen.tris += [(xa, y - thick / 2), (xb, y - thick / 2), (xb, y + thick / 2), (xa, y - thick / 2), (xb, y + thick / 2), (xa, y + thick / 2)]
        pen.tones += [ca, cb, pale(cb), ca, pale(cb), pale(ca)]
    pen.line([(a, y - thick / 2), (c, y - thick / 2), (c, y + thick / 2), (a, y + thick / 2)], (*_mix(tone, INK, 0.25), 0.9), True)
    marks = {}
    for one, other, _j in b.joints:
        if p in (one, other):
            q = other if one is p else one
            if not p.stands and q.middle[2] > p.middle[2]:
                continue            # it lies on top, and doesn't hold this one
            marks.setdefault(q.name, []).append(float((b.frame.nodes[b.frame.joints[_j]['a']] - p.center) @ p.axes[0]))
    for name, spots in marks.items():
        for v in {round(v / p.long * 60) for v in spots} if len(spots) < 12 else ():
            px = a + (c - a) * min(max(v / 60, 0), 1)
            pen.fan([(px, y - thick / 2 - 2 * ui), (px - 6 * ui, y - thick / 2 - 12 * ui), (px + 6 * ui, y - thick / 2 - 12 * ui)], (*CYAN, 0.85))
    if getattr(p, 'held', False):
        for n_, x in zip(p.nodes, p.at):
            if n_ in b.frame.held:
                px = a + (c - a) * x / p.long
                pen.box(px - 7 * ui, y - thick / 2 - 7 * ui, px + 7 * ui, y - thick / 2 - 3 * ui, (*INK, 0.7))
    ends = ("Foot", "Top") if p.stands else ("0", loads.say('length', p.long, metric))
    pen.text(a, y0 + 8 * ui, ends[0], 8 * ui, (*SOFT, 1))
    pen.text(c - pen.wide(ends[1], 8 * ui), y0 + 9 * ui, ends[1], 8 * ui, (*SOFT, 1))


def _hatch(pen, s, cx, cy, k, mid, tone, ui):
    """The solid of a cross-section as fine bands."""
    q = s.pieces
    low, high = s.high
    n = 34
    for j in range(n):
        z = low + (j + 0.5) / n * (high - low)
        hit = (q[:, 0, 1] <= z) != (q[:, 1, 1] <= z)
        some = q[hit]
        xs = np.sort(some[:, 0, 0] + (z - some[:, 0, 1]) / (some[:, 1, 1] - some[:, 0, 1]) * (some[:, 1, 0] - some[:, 0, 0]))
        y0, y1 = cy + (low + j / n * (high - low) - mid[1]) * k, cy + (low + (j + 1) / n * (high - low) - mid[1]) * k
        for a, c in zip(xs[::2], xs[1::2]):
            pen.box(cx + (float(a) - mid[0]) * k, y0, cx + (float(c) - mid[0]) * k, y1 + 0.4, (*_mix(tone, WHITE, 0.25 + 0.4 * j / n), 0.9))


def _plate(pen, p, b, x0, y0, x1, y1, ui, metric):
    """A slab or wall from the front as a map of how hard each spot works."""
    spot = []
    _keep(pen, 'PLATE', (x0, y0, x1, y1, metric), lambda pen: spot.append(_plate_still(pen, p, b, x0, y0, x1, y1, ui, metric)))
    if spot:
        now['spot'] = spot[0]
    if now['spot']:
        beat = 0.5 + 0.5 * math.sin(now['clock'] * 3)
        pen.line(holo.hexagon(*now['spot'], (9 + 3 * beat) * ui), (*INK, 0.8), True)


def _plate_still(pen, p, b, x0, y0, x1, y1, ui, metric):
    """Gives back where it works hardest."""
    tone = _tone(p.use)
    holo.panel(pen, x0, y0, x1, y1, tone, ui, 0.1, 14)
    pen.text(x0 + 20 * ui, y1 - 23 * ui, ("FROM ABOVE" if not p.stands else "FROM THE FRONT"), 8 * ui, (*_mix(tone, INK, 0.35), 1), True, apart=1 * ui)
    nx, ny = p.count
    a, c, low, high = x0 + 26 * ui, x1 - 26 * ui, y0 + 40 * ui, y1 - 38 * ui
    if c - a < 60 or high - low < 40:
        return None
    upright = p.stands and abs(p.axes[0][2]) > 0.7
    w, h = (p.size[1], p.size[0]) if upright else (p.size[0], p.size[1])
    k = min((c - a) / w, (high - low) / h)
    ox, oy = (a + c - w * k) / 2, (low + high - h * k) / 2
    flip = p.stands and not upright and p.axes[1][2] < 0

    def at(i, j):
        u, v = float(p.us[i]), float(p.vs[j])
        if flip:
            v = p.size[1] - v
        return (ox + v * k, oy + u * k) if upright else (ox + u * k, oy + v * k)
    tones = loads.shade(p.uses)
    for i, j in p.cells:
        q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
        s = [at(*e) for e in q]
        t = [(*map(float, tones[e]), 0.96) for e in q]
        pen.tris += [s[0], s[1], s[2], s[0], s[2], s[3]]
        pen.tones += [t[0], t[1], t[2], t[0], t[2], t[3]]
        pen.line([s[0], s[1]], (1, 1, 1, 0.22))
        pen.line([s[0], s[3]], (1, 1, 1, 0.22))
    if p.outline is None or len(p.cells) == nx * ny:
        pen.line([at(0, 0), at(nx, 0), at(nx, ny), at(0, ny)], (*_mix(tone, INK, 0.3), 1), True)
    top = np.unravel_index(int(np.argmax(p.uses)), p.uses.shape)
    px, py = at(*map(int, top))
    text = f"Hardest here: {p.use:.0%}"
    pen.text(min(max(px - pen.wide(text, 9.5 * ui) / 2, a), c - pen.wide(text, 9.5 * ui)), py + 17 * ui if py < oy + h * k * 0.75 else py - 26 * ui, text, 9.5 * ui, (*INK, 1), True)
    text = f"{loads.say('length', w, metric)} x {loads.say('length', h, metric)}, {loads.say('length', p.thick, metric)} thick"
    pen.text((x0 + x1 - pen.wide(text, 9 * ui)) / 2, y0 + 17 * ui, text, 9 * ui, (*SOFT, 1))
    return px, py


def _foot(pen, b, x0, y0, x1, ui, metric):
    """The whole structure in one line of numbers."""
    tall = 48 * ui
    _keep(pen, 'FOOT', (x0, y0, x1, metric), lambda pen: _foot_still(pen, b, x0, y0, x1, tall, ui, metric))
    return tall


def _foot_still(pen, b, x0, y0, x1, tall, ui, metric):
    bad = bool(b.loose) or b.use > 1 or bool(b.notes) or b.factor is not None and b.factor < 1.67
    tone = WARM if bad else CYAN
    holo.panel(pen, x0, y0, x1, y0 + tall, tone, ui, 0.15, 10, deep=False)
    rows = [("Weighs with its loads", loads.say('mass', max(-b.carried, 0) / loads.G, metric)), ("The ground pushes back", loads.say('force', b.stood, metric)),
            ("Moves by at most", loads.say('length', b.sway, metric))]
    if b.loose:
        rows = [("Not held", ", ".join(b.loose[:4]))]
    elif b.factor is not None:
        rows.append(("Buckles at", f"{b.factor:,.1f} times this load" if b.factor < 1000 else "Over 1,000 times this load"))
    if b.notes:
        rows.append(("Hangs in the air", ", ".join(n for _k, n in b.notes[:3])))
    each = (x1 - x0 - 36 * ui) / len(rows)
    for k, (label, value) in enumerate(rows):
        holo.readout(pen, x0 + 18 * ui + k * each, y0 + 12 * ui, label, value, tone, ui, 12, each - 12 * ui)


def _empty(pen, room, ui):
    """What there is to do before anything carries a load."""
    x0, y0, x1, y1 = room
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    wide, gap = min((x1 - x0 - 90 * ui) / 3, 250 * ui), 18 * ui
    tall = min(150 * ui, y1 - y0 - 100 * ui)
    if tall < 70 * ui:
        return
    title = "How much can it carry?"
    pen.text(cx - pen.wide(title, 20 * ui, 0, True) / 2, cy + tall / 2 + 34 * ui, title, 20 * ui, (*INK, 1), True)
    line = "Meshes that touch become one structure. The ground holds what stands on it"
    line = pen.fit(line, 11 * ui, x1 - x0 - 40 * ui)
    pen.text(cx - pen.wide(line, 11 * ui) / 2, cy + tall / 2 + 14 * ui, line, 11 * ui, (*SOFT, 1))
    rows = (("Steel Frame", "Four columns, beams and a concrete floor with a machine on it", 'EXAMPLE', 'FRAME', CYAN),
            ("Stand with a Fish Tank", "A wooden stand that feels the water of the fluid simulation", 'EXAMPLE', 'STAND', (0.55, 0.42, 0.95)),
            ("Your Own Meshes", "Select them in the 3D view, then click here. Long ones turn into beams, flat ones into slabs", 'USE', "", (0.92, 0.42, 0.68)))
    left = cx - (3 * wide + 2 * gap) / 2
    for k, (name, text, action, what, tone) in enumerate(rows):
        a, low, lit = left + k * (wide + gap), cy - tall / 2, _lit((action, what))
        come = _smooth((now['clock'] - now['opened'] - 0.08 * k) / 0.4)
        pen.fade = come
        holo.card(pen, a, low, a + wide, low + tall, tone, ui, lit, now['clock'])
        pen.text(a + 20 * ui, low + tall - 34 * ui, pen.fit(name, 13 * ui, wide - 40 * ui, 0, True), 13 * ui, (*INK, 1), True)
        pen.paragraph(a + 20 * ui, low + tall - 46 * ui, wide - 40 * ui, text, 10 * ui, (*_mix(SOFT, INK, 0.25), 1))
        pen.spot(a, low, a + wide, low + tall, action, what)
    pen.fade = 1.0


@timed("Structure")
def draw():
    context = bpy.context
    if context.space_data.tree_type != EDITOR:
        return
    if not bpy.app.timers.is_registered(_animate):
        now['tick'] = time.perf_counter()
        bpy.app.timers.register(_animate, first_interval=0.02)
    ui, region, scene = context.preferences.system.ui_scale, context.region, context.scene
    x0, y0, x1, y1 = margins(context)
    back, pen = Canvas(ui), Canvas(ui)
    guide.backdrop(back, 0, 0, region.width, region.height, now['clock'])
    state = loads.now
    b = state['building'] if state['scene'] == scene.name else None
    b = b if b is not None and b.ok else None
    metric = scene.flow_loads.metric
    p = _chosen(b) if b else None
    rail = RAIL * ui if x1 - x0 > 720 * ui else 0
    if rail:
        _rail(pen, b, x0, y0, x0 + rail, y1, ui, metric)
    room = x0 + rail, y0, x1, y1
    buttons = [("Add", 'PLUS', 'ADD', "", False)]
    if b:
        buttons = [("Metric" if not metric else "US Units", 'TUNE', 'UNITS', "", False), ("Hide in 3D" if scene.flow_loads.show else "Show in 3D", 'TARGET', 'SHOW', "", False), *buttons,
                   ("Use Selected", 'LINKS', 'USE', "", True)]
    title = p.name if p else "Loads"
    line = state['fault'] or ("A model to learn from and to try ideas with. Real buildings need an engineer" if b else "Beams, columns, slabs and walls, and what they can take")
    if loads.slow():
        line = f"Working out this large structure, {time.perf_counter() - state['start']:.0f} s so far. You can go on meanwhile"
    bar = _top(pen, room, ui, title, line, buttons)
    edge, gap = 24 * ui, 16 * ui
    if b is None:
        _empty(pen, (room[0], y0, x1, bar), ui)
    else:
        a, c, low, high = room[0] + edge, x1 - edge, y0 + 14 * ui, bar - 14 * ui
        if high - low > 260 * ui:
            low += _foot(pen, b, a, low, c, ui, metric) + gap
        side = min(max((c - a) * 0.36, 300 * ui), 420 * ui)
        if c - a - side > 260 * ui:
            _panel_facts(pen, p, b, c - side, low, c, high, ui, metric)
            c -= side + gap
        (_beam if p.kind == 'BEAM' else _plate)(pen, p, b, a, low, c, high, ui, metric)
    back.draw(1.0)
    pen.draw(1.4)
    _canvas[region.as_pointer()] = pen


# ---- movement and the mouse

def _still():
    return bpy.context.window_manager.flow_guide_still


def step(seconds):
    """Move everything on. Returns how many pictures a second that takes."""
    now['clock'] += seconds
    busy, near = False, 1 - math.exp(-seconds * 11)
    if now['pick']:
        _ease.setdefault(now['pick'], 0.0)
    for what, value in list(_ease.items()):
        goal = 1.0 if what == now['pick'] else 0.0
        value += (goal - value) * near
        if abs(goal - value) < 0.004:
            value = goal
        else:
            busy = True
        _ease[what] = value
        if not value and not goal:
            del _ease[what]
    now['goal'] = min(max(now['goal'], 0.0), now['most'])
    move = now['goal'] - now['scroll']
    now['scroll'] = now['goal'] if abs(move) < 0.5 else now['scroll'] + move * (1 - math.exp(-seconds * 16))
    if busy or abs(move) >= 0.5 or now['clock'] - now['opened'] < 1.2:
        return 30
    noted = now['clock'] - now['note'][2] < 8 and bool(now['note'][0])
    if loads.slow():
        return 4                # its strength goes into the result
    return 12 if noted or not _still() and loads.now['building'] is not None else 0


@timed("Structure timer")
def _animate():
    if not places():
        return None
    at = time.perf_counter()
    busy = step(min(at - now['tick'], 0.1))
    now['tick'] = at
    if busy:
        redraw()
    return 1 / busy if busy else 0.25


def click(context, action, what):
    s = context.scene.flow_loads
    try:
        if action == 'PIECE':
            now.update(piece=what, opened=now['clock'])
            obj = context.scene.objects.get(what)
            if obj and context.mode == 'OBJECT':
                loads._select(context, [obj])
        elif action == 'EXAMPLE':
            bpy.ops.flow_sim.load_example(kind=what)
            loads.work(context.scene)
            now.update(opened=now['clock'], piece=None)
        elif action == 'USE':
            bpy.ops.flow_sim.load_use(kind='AUTO')
            loads.work(context.scene)
            now['opened'] = now['clock']
        elif action == 'ADD':
            bpy.ops.wm.call_menu('INVOKE_DEFAULT', name="FLOW_MT_load_add")
        elif action == 'UNITS':
            s.metric = not s.metric
        elif action == 'SHOW':
            s.show = not s.show
    except (ValueError, RuntimeError) as err:
        say(str(err).strip().split("\n")[0].removeprefix("Error: "), True)
    redraw()


def show(context):
    area = context.area if context.area and context.area.type == 'NODE_EDITOR' else next(
        (a for a in context.screen.areas if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type in guide.own() | {guide.nodes.TREE}), None)
    if area is None:
        return False
    if area.spaces.active.tree_type != EDITOR:
        guide.turn(area, EDITOR)
        now['opened'] = now['clock']
    return True


class FlowStructureTree(bpy.types.NodeTree):
    """What beams, columns, slabs and walls carry"""
    bl_idname = EDITOR
    bl_label = "Structure"
    bl_icon = 'MOD_BUILD'


class FLOW_OT_structure(bpy.types.Operator):
    bl_idname = "flow_sim.structure"
    bl_label = "Structure"
    bl_description = "See how much of their strength beams, columns, slabs and walls use, and how they bend"

    def execute(self, context):
        return {'FINISHED'} if show(context) else {'CANCELLED'}


class FLOW_OT_structure_watch(bpy.types.Operator):
    """Follows the mouse over the structure page, and ends when it leaves"""
    bl_idname = "flow_sim.structure_watch"
    bl_label = "Structure"
    bl_options = {'INTERNAL'}
    seen, adds = -1.0, False

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return space and space.type == 'NODE_EDITOR' and space.tree_type == EDITOR and context.region.type == 'WINDOW'

    def invoke(self, context, event):
        touch()
        cls = FLOW_OT_structure_watch
        if time.perf_counter() - cls.seen < 0.5:
            return {'PASS_THROUGH'}
        self.area, self.region = context.area, context.region
        done = self.modal(context, event)
        if 'FINISHED' in done:
            return done
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL', *(done & {'PASS_THROUGH'})}

    def _over(self, context, event):
        area = next((a for a in context.screen.areas if a == self.area), None)
        if area is None or area.type != 'NODE_EDITOR' or area.spaces.active.tree_type != EDITOR:
            return None
        x, y = event.mouse_x - self.region.x, event.mouse_y - self.region.y
        if not (0 <= x < self.region.width and 0 <= y < self.region.height):
            return None
        for other in area.regions:
            if other.type != 'WINDOW' and other.width > 1 and other.height > 1 \
                    and 0 <= event.mouse_x - other.x < other.width and 0 <= event.mouse_y - other.y < other.height:
                return None
        return x, y

    def cancel(self, _context):
        FLOW_OT_structure_watch.seen = -1.0
        now['pick'] = None

    def modal(self, context, event):
        spot = self._over(context, event)
        if spot is None:
            self.cancel(context)
            return {'FINISHED', 'PASS_THROUGH'}
        FLOW_OT_structure_watch.seen = time.perf_counter()
        pen = _canvas.get(self.region.as_pointer())
        found = pen.hit(*spot) if pen else None
        pick = (found[4], found[5]) if found else None
        if pick != now['pick']:
            now['pick'] = pick
            self.area.tag_redraw()
        kind = event.type
        if kind in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'TRACKPADPAN'}:
            move = 90 * context.preferences.system.ui_scale * (1 if kind == 'WHEELDOWNMOUSE' else -1)
            now['goal'] += event.mouse_y - event.mouse_prev_y if kind == 'TRACKPADPAN' else move
            return {'RUNNING_MODAL'}
        if kind == 'LEFTMOUSE':
            if event.value in {'PRESS', 'DOUBLE_CLICK'} and pick:
                if pick[0] == 'ADD':                    # its menu opens on letting go, or that would already choose from it
                    self.adds = True
                    return {'RUNNING_MODAL'}
                with context.temp_override(area=self.area, region=self.region):
                    click(bpy.context, *pick)
                self.area.tag_redraw()
            if event.value == 'RELEASE' and self.adds:
                self.adds = False
                if pick and pick[0] == 'ADD':
                    self.cancel(context)
                    click(context, *pick)
                    return {'FINISHED'}
            return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}


def draw_header(layout, context):
    window = context.window_manager
    layout.popover("FLOW_PT_structure", text="Settings", icon='PREFERENCES')
    layout.prop(window, "flow_guide_still", text="", icon='PAUSE')
    full = layout.operator("screen.screen_full_area", text="Normal Size" if context.screen.show_fullscreen else "Fill Window",
                           icon='FULLSCREEN_EXIT' if context.screen.show_fullscreen else 'FULLSCREEN_ENTER')
    full.use_hide_panels = False


CLASSES = (FlowStructureTree, FLOW_OT_structure, FLOW_OT_structure_watch)
_handles, _keys = [], []


def start():
    if not bpy.app.background:
        _handles.append(bpy.types.SpaceNodeEditor.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL'))
    keys = bpy.context.window_manager.keyconfigs.addon
    if keys:
        table = keys.keymaps.new(name="Node Editor", space_type='NODE_EDITOR')
        for kind, value in (('MOUSEMOVE', 'ANY'), ('LEFTMOUSE', 'PRESS'), ('WHEELUPMOUSE', 'PRESS'), ('WHEELDOWNMOUSE', 'PRESS')):
            _keys.append((table, table.keymap_items.new(FLOW_OT_structure_watch.bl_idname, kind, value, head=True)))


def stop():
    FLOW_OT_structure_watch.seen = -1.0
    if bpy.app.timers.is_registered(_animate):
        bpy.app.timers.unregister(_animate)
    for _window, area in places():
        guide.leave(area)
    for table, item in _keys:
        table.keymap_items.remove(item)
    _keys.clear()
    for handle in _handles:
        bpy.types.SpaceNodeEditor.draw_handler_remove(handle, 'WINDOW')
    _handles.clear()
    _laid.clear()
    now.update(pick=None, piece=None)
    _canvas.clear()
    _ease.clear()
