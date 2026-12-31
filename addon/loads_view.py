# SPDX-License-Identifier: GPL-3.0-or-later
"""The Structure tab: every beam, column, slab and wall by how hard it works, and what goes on inside of the chosen one."""
import math
import time

import bpy
import numpy as np

from . import added, fasten, guide, holo, joints, joints_page, loads, masses, stock, theory, theory_page, views
from .canvas import Canvas, margins, stencil
from .forms import Form, choices
from .guide import CYAN, INK, SOFT, WARM, WHITE, _mix, _smooth
from .pace import timed, touch

EDITOR = 'FlowStructureTree'
RAIL = 238
VIEWS = (('RESULT', "Results", 'SPEED'), ('NEW', "Add a Piece", 'PLUS'), ('EDIT', "Selected Piece", 'TARGET'), ('FAST', "Joints", 'BOLT'), ('THEORY', "Theory Materials", 'STATE'), ('SETUP', "Settings", 'TUNE'))
now = views.Own({'joint': None, 'picked': (), 'pick': None, 'scroll': 0.0, 'goal': 0.0, 'most': 0.0, 'clock': 0.0, 'tick': 0.0, 'opened': 0.0, 'piece': None, 'spot': None, 'view': 'RESULT', 'cards': 0.0, 'aim': 0.0, 'far': 0.0, 'side': 0.0, 'note': ("", False, -99.0)}, fresh={'pick', 'note'})
_ease, _canvas = views.Own({}, None), {}
_laid = views.Own({}, None)              # {part of the page: (what its look depends on, the drawing)}, only the last of each


def places():
    return [(w, a) for w in bpy.context.window_manager.windows for a in w.screen.areas
            if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type == EDITOR]


def redraw():
    for _window, area in places():
        area.tag_redraw()


def say(text, bad=False):
    now['note'] = text, bad, now['clock']
    redraw()


def _own(key):
    """What has the settings of a page: the whole structure, or the selected object."""
    if key == 'ALL':
        return bpy.context.scene.flow_loads
    if key == 'DRAFT':
        return bpy.context.scene.flow_loads.draft
    if key == 'JOINT':
        return joints.find(bpy.context.scene, now['joint'])
    obj = _object()
    return obj.flow_load if obj else None


def _object():
    obj = bpy.context.view_layer.objects.active
    return obj if obj and obj.select_get() and obj.type in {'MESH', 'EMPTY'} else None


def _changed():
    bpy.ops.ed.undo_push(message="Change the Structure")
    redraw()


STEPS = {'thick_in': 0.05, 'thick_mm': 0.5, 'broke_lb': 1, 'broke_kg': 0.5, 'load_lb': 1, 'load_kg': 0.5, 'sag_in': 0.01, 'sag_mm': 0.5, 'long_in': 0.5, 'long_mm': 10, 'wide_in': 0.125, 'wide_mm': 1, 'long_ft': 1, 'long_m': 0.25, 'wide_ft': 1, 'wide_m': 0.25, 'deep_in': 0.5, 'deep_mm': 10, 'area_psf': 10, 'area_kpa': 0.5, 'line_plf': 50, 'line_knm': 1,
         'mass_lb': 100, 'mass_kg': 50, 'force_lb': 100, 'force_kn': 0.5, 'side': 5, 'side_angle': 15, 'level': 0.1, 'bend': 10, 'stock_ft': 1, 'stock_m': 0.25, 'reach_in': 1, 'reach_cm': 2, 'count': 1, 'rows': 1, 'edge_in': 0.25, 'edge_mm': 5}
form = Form('LOADS', _ease, _own, _changed, say, STEPS, lambda key: key in {'ALL', 'ONE', 'JOINT'})
form.act = lambda action, what: click(bpy.context, action, what)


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
    """What to do, and below it all pieces, the one that works hardest first."""
    pen.fan([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (1, 1, 1, 0.75), low=(1, 1, 1, 0.35))
    pen.line([(x1, y0), (x1, y1)], (*CYAN, 0.35))
    top = guide.heading(pen, x0 + 22 * ui, x1 - 22 * ui, y0, y1, "STRUCTURE", "構造解析", ui)
    a, c, each, y0 = x0 + 14 * ui, x1 - 14 * ui, (31 if y1 - y0 > 440 * ui else 27) * ui, added.strip(pen, x0, y0, x1, ui, 'STRUCTURE', _lit)
    covered = added.page(EDITOR) is not None
    ceiling, whole = top, each * len(VIEWS) + 10 * ui
    joined = ceiling - whole - y0 < (120 * ui if b else 0)      # too low for a list of its own: the whole menu scrolls
    if joined:
        top += now['scroll']
    for k, (key, title, icon) in enumerate(VIEWS):
        if joined and (top - k * each > ceiling + 1 or top - (k + 1) * each + 4 * ui < y0):
            continue
        high, on, lit = top - k * each, now['view'] == key and not covered, _lit(('VIEW', key))
        low, g = high - each + 4 * ui, max(0.6 * lit, 1.0 if on else 0.0)
        if g > 0.01:
            pen.fan([(a, low), (c - 9 * ui, low), (c, (low + high) / 2), (c - 9 * ui, high), (a, high)], (*CYAN, 0.26 * g), low=(*CYAN, 0.1 * g))
        pen.box(a, low, a + (3 + 2 * g) * ui, high, (*CYAN, 0.55 + 0.45 * g))
        middle = (low + high) / 2 - 4 * ui
        pen.icon(icon, a + 13 * ui, middle - 2 * ui, 12 * ui, (*_mix(CYAN, INK, 0.4), 1))
        pen.text(a + (34 + 3 * lit) * ui, middle, title, 11.5 * ui, (*_mix(SOFT, INK, 0.5 + 0.5 * g), 1), True)
        pen.spot(a, low, c, high, 'VIEW', key)
    top -= each * len(VIEWS) + 10 * ui
    if b is None:
        now['most'] = max(whole - 10 * ui - (ceiling - y0), 0.0)
        _slide(pen, x1, y0, ceiling, now['scroll'], now['most'], ui)
        added.more(pen, x1, y0, now['scroll'] < now['most'] - 1, ui)
        return
    if not joined or y0 + 8 * ui < top < ceiling + 1:
        pen.text(a, top - 8 * ui, "JOINTS" if now['view'] == 'FAST' else "PIECES", 8 * ui, (*_mix(CYAN, INK, 0.3), 1), True, apart=1.2 * ui)
        text = "used strength"
        pen.text(c - 14 * ui - pen.wide(text, 8.5 * ui), top - 8 * ui, text, 8.5 * ui, (*SOFT, 1))
    top -= 18 * ui
    if now['view'] == 'FAST':                           # (what a click picks, name, share, text, color, whether it is on the page)
        rows = [(('JOINT', j.names), joints.title(j.names), 0.0 if not j.way or j.fault else j.use, joints_page.share(j), joints_page.tone_of(j), j.names == now['joint']) for j in joints_page.order(b)]
    else:
        rows = [(('PIECE', p.name), p.name, p.use, _percent(p, b), _tone(p.use) if p.name not in b.loose else SOFT, p.name == now['piece'])
                for p in sorted(b.solid, key=lambda p: (p.name not in b.loose, -p.use))]
    tall = 44 * ui
    room = top - y0 - 10 * ui
    now['most'] = max(whole + 18 * ui + len(rows) * tall - (ceiling - y0) if joined else len(rows) * tall - room, 0.0)
    if not joined:
        ceiling = top
        top += now['scroll']
    for k, (what, name, use, text, tone, on) in enumerate(rows):
        high = top - k * tall
        low = high - tall + 6 * ui
        if high > ceiling + 1 or low < y0:
            continue
        lit = _lit(what)
        g = max(0.6 * lit, 1.0 if on else 0.0)
        if g > 0.01:
            pen.fan([(a, low), (c - 9 * ui, low), (c, (low + high) / 2), (c - 9 * ui, high), (a, high)], (*tone, 0.24 * g), low=(*tone, 0.08 * g))
        pen.box(a, low, a + (3 + 2 * g) * ui, high, (*tone, 0.6 + 0.4 * g))
        wide = pen.wide(text, 10.5 * ui, 0, True)
        pen.text(a + 14 * ui, high - 15 * ui, pen.fit(name, 11 * ui, c - a - wide - 46 * ui, 0, on), 11 * ui, (*INK, 1), on)
        pen.text(c - 14 * ui - wide, high - 15 * ui, text, 10.5 * ui, (*_mix(tone, INK, 0.35), 1), True)
        bar0, bar1, y = a + 14 * ui, c - 16 * ui, low + 7 * ui
        pen.box(bar0, y, bar1, y + 5 * ui, (*SOFT, 0.16), 2 * ui)
        share = min(use, 1.25) / 1.25 * _smooth((now['clock'] - now['opened'] - 0.02 * k) / 0.5)
        if share > 0.01:
            pen.box(bar0, y, bar0 + (bar1 - bar0) * share, y + 5 * ui, (*tone, 0.95), 2 * ui)
        x = bar0 + (bar1 - bar0) / 1.25
        pen.line([(x, y - 2 * ui), (x, y + 7 * ui)], (*INK, 0.45))
        pen.spot(a, low, c, high, *what)
    _slide(pen, x1, y0, ceiling, now['scroll'], now['most'], ui)
    added.more(pen, x1, y0, now['scroll'] < now['most'] - 1, ui)


def _slide(pen, x1, y0, y1, at, most, ui):
    if most > 1:
        tall = y1 - y0 - 12 * ui
        size = tall * tall / (tall + most)
        high = y1 - 6 * ui - (tall - size) * at / most
        pen.box(x1 - 8 * ui, high - size, x1 - 5 * ui, high, (*CYAN, 0.6), 1.5 * ui)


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
    small = "OF BREAKING" if p.stuff.theory else "OF THE ALLOWED"
    pen.text(x - (pen.wide(small, 6.5 * ui) + 13 * 0.6 * ui) / 2, y - r * 0.42, small, 6.5 * ui, (*_mix(tone, INK, 0.5), 1), True, apart=0.6 * ui)


def _facts(p, b, metric):
    say_ = loads.say
    rows = [("Material", p.stuff.name), ("Own weight", say_('mass', p.weight, metric))]
    if p.kind == 'BEAM':
        s = p.shape
        rows += [("Length", say_('length', p.long, metric)), ("Longest free part", say_('length', p.free, metric) if p.free else "None"),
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
    if p.stuff.theory:
        weak, strong = loads.ends(p)
        rows[1:1] = [("Weak print uses", f"{weak:.0%}"), ("Strong print uses", f"{strong:.0%}")]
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


def _head(x0, x1, ui):
    """How much of a diagram its title takes. A narrow one has the largest value below it."""
    return (27 if x1 - x0 >= 170 * ui else 42) * ui


def _curve(pen, p, x0, y0, x1, y1, title, x, v, tone, unit, metric, ui, note=""):
    """One diagram along a beam. The upper side of the picture is where v is above 0."""
    come = round(_smooth((now['clock'] - now['opened']) / 0.6), 2)
    _keep(pen, title, (x0, y0, x1, y1, metric, come), lambda pen: _curve_still(pen, p, x0, y0, x1, y1, title, x, v, tone, unit, metric, ui, note, come))
    low, high = y0 + 14 * ui, y1 - _head(x0, x1, ui)
    if not _still() and np.abs(v).max() > 0 and high - low >= 12 * ui:
        top, bottom = max(float(v.max()), 0.0), min(float(v.min()), 0.0)
        k = (high - low) / max(top - bottom, 1e-30)
        s = (now['clock'] * 0.22) % 1.0            # a point of light that runs along it
        holo.glow_dot(pen, x0 + 18 * ui + (x1 - x0 - 36 * ui) * s, low - bottom * k + float(np.interp(s * p.long, x, v)) * k * come, 7 * ui, tone, 0.45)


def _curve_still(pen, p, x0, y0, x1, y1, title, x, v, tone, unit, metric, ui, note, come):
    holo.panel(pen, x0, y0, x1, y1, tone, ui, 0.05, 8, deep=False, fill=0.04)
    a, c, low, high = x0 + 18 * ui, x1 - 18 * ui, y0 + 14 * ui, y1 - _head(x0, x1, ui)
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
        pen.text(*((c - wide, y1 - 18 * ui) if x1 - x0 >= 170 * ui else (x0 + 16 * ui, y1 - 32 * ui)), text, 10.5 * ui, (*INK, 1), True)


def _beam(pen, p, b, x0, y0, x1, y1, ui, metric):
    """The chosen beam with its cross-section, and what it feels along its length."""
    N, Vy, Vz, _T, My, Mz = p.force
    weak = np.abs(Mz).max() > np.abs(My).max()
    M, V = (Mz, Vy) if weak else (My, Vz)
    tone, gap = _tone(p.use), 12 * ui
    low = y1 - y0 < 380 * ui        # then the diagrams stand side by side
    first = min(max((y1 - y0) * (0.42 if low else 0.27), 78 * ui), 128 * ui)
    if np.abs(M).max() < 1e-6 * p.long * max(np.abs(N).max(), np.abs(V).max()):         # only rounding, no real bending
        M = M * 0
    _keep(pen, 'STRIP', (x0, y1 - first, x1, y1, metric), lambda pen: _strip(pen, p, b, x0, y1 - first, x1, y1, ui, metric))
    rows = [("Bending", p.x, M, (0.42, 0.44, 0.96), 'moment', "above the line it pulls the lower side" if not p.stands else ""),
            ("Shear", p.x, V, (0.10, 0.66, 0.86), 'force', "how much one part slides past the next")]
    at = np.linspace(0, p.long, 61)
    moves = b.moved(p, p.center + np.outer(at, p.axes[0]))[0]
    chord = moves[0] + (moves[-1] - moves[0]) * (at / p.long)[:, None]
    side = p.main[1] if weak else p.main[2]
    bow = (moves - chord) @ side
    if np.abs(bow).max() < 2e-6 * p.long:
        bow = bow * 0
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
        for low, high in p.rests:
            pen.box(a + (c - a) * low / p.long, y - thick / 2 - 7 * ui, a + (c - a) * high / p.long, y - thick / 2 - 3 * ui, (*INK, 0.7))
        for n_, x in zip(p.nodes, p.at):
            if (n_ in b.frame.held or n_ in p.edge) and not any(low <= x <= high for low, high in p.rests):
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


def _hint(pen, room, ui, title, line, rows):
    """A page without anything on it yet: what to do, and cards that do it."""
    x0, y0, x1, y1 = room
    cx, cy, n = (x0 + x1) / 2, (y0 + y1) / 2, len(rows)
    wide, gap = min((x1 - x0 - 90 * ui) / n, 250 * ui), 18 * ui
    tall = min(140 * ui, y1 - y0 - 100 * ui)
    if tall < 70 * ui:
        return
    pen.text(cx - pen.wide(title, 20 * ui, 0, True) / 2, cy + tall / 2 + 34 * ui, title, 20 * ui, (*INK, 1), True)
    line = pen.fit(line, 11 * ui, x1 - x0 - 40 * ui)
    pen.text(cx - pen.wide(line, 11 * ui) / 2, cy + tall / 2 + 14 * ui, line, 11 * ui, (*SOFT, 1))
    left = cx - (n * wide + (n - 1) * gap) / 2
    for k, (name, text, icon, action, what, tone) in enumerate(rows):
        a, low, lit = left + k * (wide + gap), cy - tall / 2, _lit((action, what))
        pen.fade = _smooth((now['clock'] - now['opened'] - 0.08 * k) / 0.4)
        holo.card(pen, a, low, a + wide, low + tall, tone, ui, lit, now['clock'])
        pen.icon(icon, a + 20 * ui, low + tall - 38 * ui, 16 * ui, (*_mix(tone, INK, 0.35), 1))
        pen.text(a + 46 * ui, low + tall - 35 * ui, pen.fit(name, 13 * ui, wide - 62 * ui, 0, True), 13 * ui, (*INK, 1), True)
        pen.paragraph(a + 20 * ui, low + tall - 48 * ui, wide - 40 * ui, text, 10 * ui, (*_mix(SOFT, INK, 0.25), 1))
        pen.spot(a, low, a + wide, low + tall, action, what)
    pen.fade = 1.0


def _empty(pen, room, ui):
    """What there is to do before anything carries a load."""
    _hint(pen, room, ui, "How much can it carry?", "Meshes that touch become one structure. The ground holds what stands on it", (
        ("Build Your Own", "Pick columns, beams, slabs and loads. They fit themselves together", 'PLUS', 'VIEW', 'NEW', CYAN),
        ("Try an Example", "A steel frame with a concrete floor and a machine on it", 'BUILD', 'EXAMPLE', 'FRAME', (0.55, 0.42, 0.95)),
        ("Use My Meshes", "Select them in the 3D view, then click here. Long ones turn into beams, flat ones into slabs", 'CHECK', 'USE', "", (0.92, 0.42, 0.68))))


TONES = ((0.10, 0.62, 0.90), (0.42, 0.44, 0.96), (0.62, 0.42, 0.92), (0.92, 0.42, 0.68), (0.95, 0.55, 0.25), (0.10, 0.68, 0.60))


def _glyph(pen, key, x, y, size, tone):
    """What a piece looks like: the cross-section of a bar to scale, a slab at an angle, or a sign."""
    ink = _mix(tone, INK, 0.45)
    if key in loads.PROFILES:
        _name, ring, hole = loads.PROFILES[key][:3]
        half = max(max(abs(a), abs(c)) for a, c in ring) * 2
        for part in filter(None, (ring, hole)):
            pen.line([(x + a / half * size, y + c / half * size) for a, c in part], (*ink, 1), True)
        rows = 13                                       # fine bands, as in the drawing of the results
        for k in range(1, rows):
            c = -half / 2 + half * k / rows
            cuts = sorted(p + (c - q) / (s - q) * (r - p) for part in filter(None, (ring, hole)) for (p, q), (r, s) in zip(part, (*part[1:], part[0])) if (q <= c) != (s <= c))
            for a, e in zip(cuts[::2], cuts[1::2]):
                pen.line([(x + a / half * size, y + c / half * size), (x + e / half * size, y + c / half * size)], (*tone, 0.55))
        return
    s = size / 2
    if key in loads.FLATS:
        if key == 'WALL':
            pen.fan([(x - s, y - s * 0.8), (x + s, y - s * 0.8), (x + s, y + s * 0.8), (x - s, y + s * 0.8)], (*tone, 0.35), low=(*tone, 0.12))
            for k in range(5):
                h = y - s * 0.8 + s * 0.4 * k
                pen.line([(x - s, h), (x + s, h)], (*ink, 0.9))
                for j in range(3 if k < 4 else 0):
                    at = x - s + s * (0.5 * (k % 2) + 0.33 + 0.67 * j) if k % 2 == 0 else x - s + s * 0.67 * (j + 0.0)
                    if x - s < at < x + s:
                        pen.line([(at, h), (at, h + s * 0.4)], (*ink, 0.6))
            pen.line([(x - s, y - s * 0.8), (x - s, y + s * 0.8)], (*ink, 0.9))
            pen.line([(x + s, y - s * 0.8), (x + s, y + s * 0.8)], (*ink, 0.9))
            return
        thick = {'SLAB': 0.34, 'DECK': 0.2, 'PLATE': 0.1, 'TILE': 0.14}[key] * s
        top = [(x - s, y), (x, y - s * 0.5), (x + s, y), (x, y + s * 0.5)]
        pen.fan(top, (*tone, 0.4), low=(*tone, 0.16))
        pen.line(top, (*ink, 1), True)
        pen.line([(x - s, y), (x - s, y - thick), (x, y - s * 0.5 - thick), (x + s, y - thick), (x + s, y)], (*ink, 1))
        pen.line([(x, y - s * 0.5), (x, y - s * 0.5 - thick)], (*ink, 1))
        for k in (1, 2, 3) if key == 'DECK' else ():
            f = k / 4
            pen.line([(x - s + s * f, y - s * 0.5 * f), (x + s * f, y + s * 0.5 - s * 0.5 * f)], (*ink, 0.7))
        return
    pen.icon({'WEIGHT': 'UPDATE', 'PUSH': 'AMPS', 'FRAME': 'BUILD', 'STAND': 'VOLUME'}.get(key, 'CHECK'), x - s * 0.8, y - s * 0.8, size * 0.8, (*ink, 1))


def _shelf(back, pen, room, ui, region):
    """All there is to add: sizes that are sold at any length, and below them cards. A click builds a card onto the selected piece."""
    x0, y0, x1, y1 = room
    s = bpy.context.scene.flow_loads
    above = _forms(back, pen, room, ui, region, 'ALL', _stock_plans(s, s.metric)) + 20 * ui
    ui *= _grow(room, ui)
    edge, gap = guide_edge(x0, x1, ui), 12 * ui
    groups = [(title, [(key, name, line, 'MAKE', key) for key, name, line in rows]) for title, _icon, rows in loads.SHELF]
    groups.append(("Ready-Made", [('FRAME', "Steel Frame", "With a floor and a machine", 'EXAMPLE', 'FRAME'), ('STAND', "Fish Tank Stand", "Feels the water in the tank", 'EXAMPLE', 'STAND'),
                                  ('OWN', "My Own Meshes", "The ones that you selected", 'USE', "")]))
    count = max(int((x1 - x0 - 2 * edge + gap) / (225 * ui)), 1)
    each, tall = min((x1 - x0 - 2 * edge - gap * (count - 1)) / count, 300 * ui), 64 * ui
    y, order = y1 - 14 * ui + now['cards'] - above, 0
    for (title, rows), tone in zip(groups, TONES):
        y -= 14 * ui
        if y0 - 20 * ui < y < y1 + 20 * ui:
            end = pen.text(x0 + edge, y, title.upper(), 9 * ui, (*_mix(tone, INK, 0.3), 1), True, apart=1.2 * ui)
            back.line([(end + 12 * ui, y + 3.5 * ui), (x1 - edge, y + 3.5 * ui)], (*tone, 0.3))
        y -= 10 * ui
        for k, (key, name, line, action, what) in enumerate(rows):
            a, high = x0 + edge + (k % count) * (each + gap), y - (k // count) * (tall + gap)
            low, lit = high - tall, _lit((action, what))
            order += 1
            if low > y1 or high < y0:
                continue
            come = _smooth((now['clock'] - now['opened'] - 0.015 * order) / 0.3)

            def paint(under, over, x, y, key=key, name=name, line=line, tone=tone, lit=lit):
                holo.panel(under, x, y, x + each, y + tall, tone, ui, lit, 10, deep=False, fill=0.10, turn=0.2)
                _glyph(under, key, x + 36 * ui, y + tall / 2, 36 * ui, tone)
                over.text(x + 68 * ui, y + 35 * ui, over.fit(name, 12.5 * ui, each - 104 * ui, 0, True), 12.5 * ui, (*INK, 1), True)
                over.text(x + 68 * ui, y + 18 * ui, over.fit(line, 10 * ui, each - 78 * ui), 10 * ui, (*_mix(SOFT, INK, 0.2), 1))
                over.icon('PLUS', x + each - 26 * ui, y + 36 * ui, 10 * ui, (*_mix(tone, INK, 0.2), 0.5 + 0.5 * lit))
            stencil((back, pen), ('SHELF', key, each, ui) if lit < 0.01 else None, a, low, paint, come)
            pen.spot(a, max(low, y0), a + each, min(high, y1), action, what)
        y -= math.ceil(len(rows) / count) * (tall + gap) + 6 * ui
    now['far'] = max(y1 + now['cards'] - y - (y1 - y0) + 8 * ui, 0.0)
    added.more(pen, x1, y0, now['cards'] < 1 and now['far'] > 1, ui)
    _slide(pen, x1, y0, y1, now['cards'], now['far'], ui)


def _grow(room, ui):
    """Pages with room to spare are drawn larger."""
    return min(max(min((room[3] - room[1]) / (560 * ui), (room[2] - room[0]) / (1150 * ui)), 1.0), 1.4)


def guide_edge(x0, x1, ui):
    return min(max((x1 - x0) * 0.04, 24 * ui), 90 * ui)


def _material(l):
    """The list of all materials: those with allowed values from building codes, the user's own plastics, and Theory."""
    scene = bpy.context.scene
    groups = {}
    for k in masses.ORDER:
        m = masses.MATERIALS[k]
        groups.setdefault({'Mineral': "Concrete and masonry"}.get(m.group, m.group), []).append((m.name, m.note, l.material == k, 'MATERIAL', k))
    tested = []
    for one in scene.flow_loads.proved.split():
        key, _colon, way = one.partition(":")
        if key in theory.PLASTICS:
            plastic = theory.PLASTICS[key]
            tested.append((f"{plastic.name}, tested, {plastic.ways[int(way)][0].lower()}", "Proved by your own tests", l.material == key and l.way == int(way), 'MADE_OF', (key, int(way))))
    if tested:
        groups["Tested by you"] = tested
    groups["Theory, 3D printed plastic"] = [(p.name, "Measured, but without rules from a building code", l.material == k, 'MATERIAL', k) for k, p in theory.PLASTICS.items()]
    printed = l.material in theory.PLASTICS
    name = theory.PLASTICS[l.material].name if printed else masses.MATERIALS[l.material].name
    note = "Measured, but without rules from a building code. Results are a range from a weak to a strong print." if printed else masses.MATERIALS[l.material].note + "."
    return 'DROP', 'material', "Material", name, note, list(groups.items())


def _dims(size, metric):
    """The real size in words."""
    if not metric:
        return size.note
    a, b = (round(v * 1000) for v in stock.span(size))
    return f"{a} mm across" if size.kind in {'PIPE', 'ROUND'} else f"{a} x {b} mm"


def _sizes(chosen, action, metric):
    """The groups of the list of sizes that are sold."""
    return [(f.name, [(s.name, _dims(s, metric), chosen == s.key, action, s.key) for s in stock.of(f.key)]) for f in stock.FAMILIES.values()]


def _next_sizes(size, action):
    """Buttons for the next smaller and larger size."""
    some = [(way, stock.next_to(size.key, way)) for way in (-1, 1)]
    return [(stock.SIZES[k].name, 'MINUS' if way < 0 else 'PLUS', action, k) for way, k in some if k]


def _stock_plans(s, metric):
    """Above the cards of new pieces: a size that is sold, at any length, and how new pieces are placed."""
    size = stock.SIZES.get(s.stock) or stock.SIZES['LUMBER:2x4']
    family = stock.FAMILIES[size.family]
    lengths = [(f"{n} ft" if not metric else f"{n * masses.FOOT:.2f} m", abs(s.stock_long - n * masses.FOOT) < 1e-4, 'STOCK_LONG', n) for n in family.lengths]
    return [("Stock Sizes", "規格材", 'RULER', TONES[1], [
                ('DROP', 'stock_new', "Size", size.title, _dims(size, metric), _sizes(size.key, 'STOCK_NEW', metric)),
                ('CHIPS', f"Other {family.name.lower()}", [(o.name, o.key == size.key, 'STOCK_NEW', o.key) for o in stock.of(size.family)])]),
            ("Length", "長さ", 'TARGET', TONES[2], [('SET', 'stock_m' if metric else 'stock_ft'), ('CHIPS', "Common lengths", lengths), ('SET', 'stock_stands'),
                ('ACT', [(f"Add {size.title}", 'PLUS', 'STOCK_ADD', "")])]),
            ("Placing", "配置", 'LINKS', TONES[3], [('SET', 'snap')] + ([('SET', 'reach_cm' if metric else 'reach_in')] if s.snap else []) + [('SET', 'place')])]


def _edit_plans(obj, b, metric):
    """The panels of the selected object. What belongs together is in one panel."""
    l, u = obj.flow_load, lambda us, si: ('SET', si if metric else us)
    p = next((p for p in b.solid if p.name == obj.name), None) if b else None
    tank = l.use == 'NONE' and obj.type == 'MESH' and obj.flow_part.role == 'TANK'
    if l.use == 'NONE' and not tank:
        return [("Not part of the structure yet", "追加", 'PLUS', CYAN, [('TEXT', f"{obj.name} carries nothing and weighs on nothing."), ('ACT', [("Use It", 'CHECK', 'USE', "")])])]
    solid = l.use in {'AUTO', 'BEAM', 'PLATE'}
    acts = [("Duplicate", 'COPY', 'COPY', ""), ("Leave It Out", 'BACK', 'OUT', ""), ("Delete", 'WARNING', 'DELETE', "")] \
        + ([("Same for All Selected", 'CHECK', 'SAME', "")] if len(bpy.context.selected_objects) > 1 else [])
    plans = []
    if solid:
        plate = p.kind == 'PLATE' if p else l.use == 'PLATE' or l.use == 'AUTO' and not loads.is_bar(obj)
        small = max(obj.dimensions) * (bpy.context.scene.unit_settings.scale_length or 1.0) < 0.9
        rows = [_material(l)]
        if plate:
            names = (('long_mm', 'wide_mm') if small else ('long_m', 'wide_m')) + ('deep_mm',) if metric else (('long_in', 'wide_in') if small else ('long_ft', 'wide_ft')) + ('deep_in',)
            unit = lambda name: name.split("_")[1]
            rows.append(('FEW', "Size", [(name, f"{word}, {unit(name)}") for name, word in zip(names, ("Length", "Width", "Thickness"))]))
            sold = stock.thick(l.material, masses.MATERIALS[l.material].group if l.material in masses.MATERIALS else "")
            if sold:
                deep = loads._sizes(obj)[2][1] / masses.INCH
                rows.append(('CHIPS', "Common thickness", [(f"{stock._part(v)} in" if not metric else f"{v * 25.4:.0f} mm", abs(deep - v) < 0.01 * v, 'THICK', v) for v in sold]))
        else:
            if loads.is_bar(obj):
                size = loads.stock_of(obj)
                sides = [v / masses.INCH for _k, v in loads._sizes(obj)[1:]]
                own = f"{sides[1] * 25.4:.0f} x {sides[0] * 25.4:.0f} mm" if metric else f"{sides[1]:.3g} x {sides[0]:.3g} in"
                rows.append(('DROP', 'stock', "Size", size.title if size else "A size of its own", _dims(size, metric) if size else own, _sizes(size.key if size else None, 'STOCK', metric)))
                if size:
                    rows.append(('ACT', _next_sizes(size, 'STOCK')))
            rows.append(u('long_in', 'long_mm') if small else u('long_ft', 'long_m'))
        plans.append(("Material and Size", "材料", 'STATE', TONES[0], rows))
        if l.material in theory.PLASTICS:
            plans.append(theory_page.piece(bpy.context.scene, l, metric, TONES[5]))
        plans.append(("What It Carries", "荷重", 'WEIGHT', TONES[2], [choices(l, 'ONE', 'floor'), u('area_psf', 'area_kpa')] if plate else [u('line_plf', 'line_knm')]))
    elif l.use == 'PUSH':
        plans.append(("Push", "荷重", 'AMPS', TONES[2], [u('force_lb', 'force_kn'), ('TEXT', "It pushes the way its arrow points. Turn it in the 3D view.")]))
    else:
        plans.append(("Empty Tank" if tank else "Weight", "荷重", 'WEIGHT', TONES[2], [u('mass_lb', 'mass_kg')] + ([('TEXT', "The fluid in it is added by itself.")] if tank else [])))
    if not tank:
        plans.append(("In the Structure", "接合", 'LINKS', TONES[3], ([choices(l, 'ONE', 'use', "Carries As"), ('SET', 'pinned')] if solid else []) + [('ACT', acts)]))
    return plans + added.panels('STRUCTURE', 'EDIT')


def _joint(body, front, pen, page, b, j, ui, region, metric):
    """The Joints page: pictures of the joint at the left, its fasteners at the right."""
    x0, y0, x1, y1 = page
    pad, gap, done = 22 * ui, 14 * ui, bool(j.way) and not j.fault
    one = joints.find(bpy.context.scene, j.names)
    wide = x1 - x0 > 620 * ui
    split = x0 + min((x1 - x0) * 0.54, x1 - x0 - 310 * ui) if wide else x0
    if wide:
        a, c, low, high = x0 + pad, split, y0 + 14 * ui, y1 - 14 * ui
        first = min(94 * ui, (high - low) * 0.45)
        _keep(pen, 'JOINT', (j.names, a, c, low, high, metric, done), lambda pen: _joint_still(pen, j, a, low, c, high, first, gap, done, ui, metric))
    elif y1 - y0 > 330 * ui:                            # narrow: the verdict above the settings
        high = y1 - 14 * ui
        _keep(pen, 'JOINT', (j.names, x0, x1, high, metric, done), lambda pen: joints_page.top(pen, j, x0 + pad, high - 94 * ui, x1 - pad, high, ui))
        y1 = high - 100 * ui
    _forms(body, front, (split, y0, x1, y1), ui, region, 'JOINT', joints_page.plans(j, one, metric, TONES, choices))
    front.cut((split, y0, x1, y1))


def _joint_still(pen, j, a, low, c, high, first, gap, done, ui, metric):
    joints_page.top(pen, j, a, high - first, c, high, ui)
    high -= first + gap
    if not done:
        joints_page.plain(pen, j, a, low, c, high, ui)
    elif high - low > 330 * ui:
        half = low + (high - low) * 0.40
        joints_page.face(pen, j, a, half + gap / 2, c, high, ui, metric)
        joints_page.cut(pen, j, a, low, c, half - gap / 2, ui, metric)
    else:
        half = a + (c - a) * 0.5
        joints_page.face(pen, j, a, low, half - gap / 2, high, ui, metric)
        joints_page.cut(pen, j, half + gap / 2, low, c, high, ui, metric)


def _snap_button(s):
    return "Snap Builder Is On" if s.snap else "Snap Builder", 'LINKS', 'SNAP', "", s.snap


def _forms(body, front, room, ui, region, key, plans):
    """Settings in columns. Returns how much room they take."""
    x0, y0, x1, y1 = room
    ui *= _grow(room, ui)
    edge, gap = guide_edge(x0, x1, ui), 16 * ui
    y0, y1 = y0 + 4 * ui, y1 - 14 * ui
    count = min(max(int((x1 - x0 - 2 * edge) / (300 * ui)), 1), 3, len(plans))
    wide = min((x1 - x0 - 2 * edge - gap * (count - 1)) / count, 460 * ui)
    rows = form.panels(front, plans, key, wide, ui, region, (y0, y1))
    tall = guide.columns(body, front, rows, x0 + edge, wide, gap, count, y0, y1, now['clock'] - now['opened'], now['cards'], ui)
    now['far'] = max(tall + 24 * ui - (y1 - y0), 0.0)
    _slide(front, x1, y0, y1, now['cards'], now['far'], ui)
    return tall


@timed("Structure")
@views.here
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
    now['side'] = x0 + rail
    if rail:
        _rail(pen, b, x0, y0, x0 + rail, y1, ui, metric)
    room = x0 + rail, y0, x1, y1
    if added.page(EDITOR):
        added.paint(back, room, ui, region, bool(rail))
        pen.draw(1.4)
        _canvas[region.as_pointer()] = pen
        return
    view, obj = now['view'], _object()
    loose = [o for o in context.selected_objects if o.type == 'MESH' and o.flow_load.use == 'NONE' and o.flow_part.role == 'NONE'] if context.mode == 'OBJECT' else []
    body, front, box = Canvas(ui), Canvas(ui), None
    if view == 'NEW':
        title, line = "Add a Piece", loads.whereto(context)
        buttons = [_snap_button(scene.flow_loads), ("Goes Where It Fits" if scene.flow_loads.place == 'FIT' else "Goes to the 3D Cursor", 'TARGET', 'PLACE', "", False)]
    elif view == 'EDIT':
        title, line = obj.name if obj else "Selected Piece", "Changes count at once. Undo works as always" if obj else "Click a piece in the list or in the 3D view"
        buttons = [_snap_button(scene.flow_loads), ("Add a Piece", 'PLUS', 'VIEW', 'NEW', False)]
        if p and obj and p.name == obj.name:
            line = f"{p.word}. {loads.verdict(p, b)[0]}{'' if p.name in b.loose else f', uses {p.use:.0%} of its {loads.limit(p)}'}"
            buttons.append(("See Its Results", 'SPEED', 'VIEW', 'RESULT', True))
    elif view == 'FAST':
        j = joints_page.chosen(b, now) if b else None
        title, line, buttons = joints.title(j.names) if j else "Joints", "Nails, screws and bolts, and what they do to the wood or steel around them", []
    elif view == 'THEORY':
        title, line, buttons = "Theory Materials", "Printed plastics: what was measured, where it comes from, and your own tests", []
    elif view == 'SETUP':
        title, line, buttons = "Settings", "For the whole structure in this scene", []
    else:
        title = p.name if p else "Loads"
        line = state['fault'] or ("A model to learn from and to try ideas with. Real buildings need an engineer" if b else "Beams, columns, slabs and walls, and what they can take")
        buttons = [("Metric" if not metric else "US Units", 'TUNE', 'UNITS', "", False), ("Hide in 3D" if scene.flow_loads.show else "Show in 3D", 'TARGET', 'SHOW', "", False),
                   ("Change It", 'TUNE', 'VIEW', 'EDIT', False)] if b else []
        buttons.append(("Use Selected", 'CHECK', 'USE', "", True) if loose and b else ("Add a Piece", 'PLUS', 'VIEW', 'NEW', True))
    if not rail:                                        # no list in a narrow editor, so its menu goes here
        buttons = [(text, icon, 'VIEW', key, key == view) for key, text, icon in VIEWS]
    if loads.slow():
        line = f"Working out this large structure, {time.perf_counter() - state['start']:.0f} s so far. You can go on meanwhile"
    bar = _top(pen, room, ui, title, line, buttons)
    edge, gap = 24 * ui, 16 * ui
    page = room[0], y0, x1, bar
    if view == 'NEW':
        box = page
        _shelf(body, front, page, ui, region)
    elif view == 'SETUP':
        s, box = scene.flow_loads, page
        _forms(body, front, page, ui, region, 'ALL', [
            ("In the 3D view", "表示", 'STATE', TONES[0], [('SET', 'show'), ('SET', 'metric'), ('SET', 'wires'), ('SET', 'auto_bend')] + ([] if s.auto_bend else [('SET', 'bend')])),
            ("What counts", "荷重", 'WEIGHT', TONES[2], [('SET', 'own_weight'), ('SET', 'fluids'), ('SET', 'side')] + ([('SET', 'side_angle')] if s.side else [])),
            ("Ground", "地面", 'GROUND', TONES[1], [('SET', 'ground')] + ([('SET', 'soil'), ('SET', 'level')] if s.ground else [])),
            ("Building", "精度", 'BUILD', TONES[3], [('SET', 'snap'), ('SET', 'reach_cm' if metric else 'reach_in'), ('SET', 'place'), ('SET', 'detail')]), *added.panels('STRUCTURE', 'SETUP')])
    elif view == 'THEORY':
        box = page
        _forms(body, front, page, ui, region, 'DRAFT', theory_page.plans(scene, metric))
    elif view == 'FAST' and b and j:
        box = page
        _joint(body, front, pen, page, b, j, ui, region, metric)
    elif view == 'FAST' and b:
        _hint(pen, page, ui, "No two pieces touch yet", "Fasteners go where the faces of two pieces lie on each other",
              (("Add a Piece", "Columns, beams, slabs and loads", 'PLUS', 'VIEW', 'NEW', CYAN),))
    elif view == 'EDIT' and obj:
        box = page
        _forms(body, front, page, ui, region, 'ONE', _edit_plans(obj, b, metric))
    elif view == 'EDIT':
        _hint(pen, page, ui, "Nothing is selected", "Click a piece in the 3D view or in the list, and change its material, size and loads here",
              (("Add a Piece", "Columns, beams, slabs and loads", 'PLUS', 'VIEW', 'NEW', CYAN),))
    elif b is None:
        _empty(pen, page, ui)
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
    if box:
        front.cut(box)
        body.draw(1.2, clip=box)
        front.draw(1.4, clip=box)
    pen.draw(1.4)
    over = Canvas(ui)
    form.overlay(over)
    over.draw(1.3)
    pen.spots = front.spots + pen.spots + over.spots
    _canvas[region.as_pointer()] = pen


# ---- movement and the mouse

def _switched(what):
    own = _own(what[0])
    return bool(own and getattr(own, what[1], False))


def go(view):
    form.leave()
    added.close()
    now.update(view=view, cards=0.0, aim=0.0, opened=now['clock'], pick=None, note=("", False, -99.0))
    redraw()


def _still():
    return bpy.context.window_manager.flow_guide_still


def step(seconds):
    """Move everything on. Returns how many pictures a second that takes."""
    now['clock'] += seconds
    busy, near = False, 1 - math.exp(-seconds * 11)
    if now['pick']:
        _ease.setdefault(now['pick'], 0.0)
    for what, value in list(_ease.items()):
        stays = what[0] == 'AT'
        goal = float(_switched(what[2])) if stays else 1.0 if what == now['pick'] else 0.0
        value += (goal - value) * near
        if abs(goal - value) < 0.004:
            value = goal
        else:
            busy = True
        _ease[what] = value
        if not value and not goal and not stays:
            del _ease[what]
    now['goal'] = min(max(now['goal'], 0.0), now['most'])
    move = now['goal'] - now['scroll']
    now['scroll'] = now['goal'] if abs(move) < 0.5 else now['scroll'] + move * (1 - math.exp(-seconds * 16))
    now['aim'] = min(max(now['aim'], 0.0), now['far'])
    slide = now['aim'] - now['cards']
    now['cards'] = now['aim'] if abs(slide) < 0.5 else now['cards'] + slide * (1 - math.exp(-seconds * 16))
    if busy or abs(move) >= 0.5 or abs(slide) >= 0.5 or now['clock'] - now['opened'] < 1.2:
        return 30
    noted = now['clock'] - now['note'][2] < 8 and bool(now['note'][0])
    if loads.slow():
        return 4                # its strength goes into the result
    return 12 if noted or now['view'] == 'RESULT' and not _still() and loads.now['building'] is not None else 0


@timed("Structure timer")
def _animate():
    found = places()
    if not found:
        return None
    busy = max(views.each(found, _step_on))
    return 1 / busy if busy else 0.25


def _step_on(area):
    at = time.perf_counter()
    busy = step(min(at - now['tick'], 0.1))
    now['tick'] = at
    if busy:
        area.tag_redraw()
    return busy


def click(context, action, what):
    s = context.scene.flow_loads
    try:
        if form.click(action, what):
            pass
        elif action in {'ADDED', 'ADDED_DO', 'DO'}:
            added.click(context, action, what, say)
        elif theory_page.click(context, action, what, say):
            form.leave()
        elif action == 'VIEW':
            obj = _object()
            if what == 'THEORY' and obj and obj.flow_load.material in theory.PLASTICS:
                s.draft.plastic, s.draft.way = obj.flow_load.material, obj.flow_load.way
            go(what)
        elif action == 'PIECE':
            obj = context.scene.objects.get(what)
            if obj and context.mode == 'OBJECT':
                form.leave()
                loads._select(context, [obj])
            if now['view'] in {'NEW', 'SETUP', 'THEORY', 'FAST'} and not added.page(EDITOR):
                go('RESULT')
            now.update(piece=what, opened=now['clock'])
        elif action == 'JOINT':
            now.update(joint=tuple(what), cards=0.0, aim=0.0)
            some = [o for o in (context.scene.objects.get(n) for n in what) if o]
            if context.mode == 'OBJECT' and len(some) == 2:
                form.leave()
                loads._select(context, some)
                now['picked'] = tuple(sorted(o.name for o in some))
            if now['view'] != 'FAST' or added.page(EDITOR):
                go('FAST')
        elif action == 'JOINT_DO':
            form.leave()
            pair = now['joint'] or ("", "")
            bpy.ops.flow_sim.joint('INVOKE_DEFAULT', True, what=what[0], kind=what[1], a=pair[0], b=pair[1])
            one = joints.find(context.scene, now['joint'])
            say({'FIND': f"{one.count} x {fasten.SIZES[one.size].title}" if one else "", 'ALL': "Every joint that had none has fasteners now", 'REMOVE': "The joint counts as one piece again", 'CLEAR': "All joints count as one piece again"}[what[0]])
        elif action in {'JOINT_KIND', 'JOINT_SIZE'}:
            one = joints.find(context.scene, now['joint'])
            if one and action == 'JOINT_SIZE':
                one.size = what
            elif one and fasten.SIZES[one.size].kind != what:
                b = loads.now['building']
                c = joints.contact(b, now['joint']) if b else None
                way = fasten.begin(c, what) if c and not c.cannot() else None
                if way is None:
                    raise ValueError(f"{fasten.KINDS[what][0]} can't join these two pieces")
                one.size, one.count, one.way = way.size.key, way.count, 'AUTO'
            _changed()
        elif action == 'MAKE':
            before = loads.anchor(context)
            bpy.ops.flow_sim.load_add('INVOKE_DEFAULT', True, kind=what)
            name = next(name for _t, _i, rows in loads.SHELF for key, name, _l in rows if key == what)
            say(f"{name} added. {before.name} is still selected, so the next one goes to its other end" if before and loads.anchor(context) == before else f"{name} added and selected")
        elif action == 'EXAMPLE':
            bpy.ops.flow_sim.load_example('INVOKE_DEFAULT', True, kind=what)
            now['piece'] = None
            go('RESULT')
        elif action == 'USE':
            bpy.ops.flow_sim.load_use('INVOKE_DEFAULT', True, kind='AUTO')
            go('RESULT')
        elif action == 'MATERIAL':
            obj = _object()
            if obj:
                loads.dye(obj, what)
                _changed()
        elif action == 'STOCK':
            bpy.ops.flow_sim.load_swap('INVOKE_DEFAULT', True, kind=what)
            say(f"{stock.SIZES[what].title} now, with the same length")
        elif action == 'THICK':
            bpy.ops.flow_sim.load_swap('INVOKE_DEFAULT', True, thick=what * masses.INCH)
        elif action == 'STOCK_NEW':
            old, new = stock.SIZES.get(s.stock), stock.SIZES[what]
            s.stock = what
            if not old or old.family != new.family:
                family = stock.FAMILIES[new.family]
                s.stock_long, s.stock_stands = family.long * masses.FOOT, family.stands
        elif action == 'STOCK_LONG':
            s.stock_long = what * masses.FOOT
        elif action == 'STOCK_ADD':
            form.leave()
            before = loads.anchor(context)
            bpy.ops.flow_sim.load_add('INVOKE_DEFAULT', True, kind=s.stock, long=s.stock_long, up='STANDS' if s.stock_stands else 'LIES')
            say(f"{stock.SIZES[s.stock].title} added" + (f". {before.name} is still selected" if before and loads.anchor(context) == before else " and selected"))
        elif action == 'SNAP':
            s.snap = not s.snap
            say("Move a piece close to another one, and it lines up when you let go" if s.snap else "Pieces stay where you put them")
        elif action == 'PLACE':
            s.place = 'CURSOR' if s.place == 'FIT' else 'FIT'
        elif action in {'COPY', 'OUT', 'DELETE'}:
            form.leave()
            bpy.ops.flow_sim.load_do('INVOKE_DEFAULT', True, what=action)
        elif action == 'SAME':
            bpy.ops.flow_sim.load_copy('INVOKE_DEFAULT', True)
            say("The other selected objects have the same use, material and loads now")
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
    views.enter(area)
    if area.spaces.active.tree_type != EDITOR:
        guide.turn(area, EDITOR)
        now['opened'] = now['clock']
    else:
        added.close()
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
    seen = -1.0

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
        views.enter(self.area)
        self.view = views.key()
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
        views.back(self.view)
        now['pick'] = None

    def modal(self, context, event):
        views.back(self.view)
        spot = self._over(context, event)
        if spot is None:
            self.cancel(context)
            return {'FINISHED', 'PASS_THROUGH'}
        FLOW_OT_structure_watch.seen = time.perf_counter()
        done = added.mouse(self, context, event, spot)
        if done:
            now['pick'] = None
            return done
        pen = _canvas.get(self.region.as_pointer())
        found = pen.hit(*spot) if pen else None
        pick = (found[4], found[5]) if found else None
        if pick != now['pick']:
            now['pick'] = pick
            self.area.tag_redraw()
        kind = event.type
        if kind in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'TRACKPADPAN'}:
            move = 90 * context.preferences.system.ui_scale * (1 if kind == 'WHEELDOWNMOUSE' else -1)
            if form.wheel(pen, spot, (event.mouse_y - event.mouse_prev_y) / 25 if kind == 'TRACKPADPAN' else 3 * (1 if kind == 'WHEELDOWNMOUSE' else -1)) or added.roll(now, spot, move):
                self.area.tag_redraw()
                return {'RUNNING_MODAL'}
            which = 'goal' if spot[0] < now['side'] else 'aim'
            now[which] += event.mouse_y - event.mouse_prev_y if kind == 'TRACKPADPAN' else move
            return {'RUNNING_MODAL'}
        if kind == 'LEFTMOUSE':
            if event.value in {'PRESS', 'DOUBLE_CLICK'} and pick:
                with context.temp_override(area=self.area, region=self.region):
                    click(bpy.context, *pick)
                self.area.tag_redraw()
            return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}


def draw_header(layout, context):
    window = context.window_manager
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
