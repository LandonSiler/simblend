# SPDX-License-Identifier: GPL-3.0-or-later
"""The Joints page of the Structure tab: where pieces touch, what holds them there, and where that strains the wood or steel."""
import math

import numpy as np

from . import fasten, holo, joints, loads
from .guide import CYAN, INK, SOFT, WARM, WHITE, _mix
from .masses import INCH, LB

WOOD, METAL = (0.93, 0.80, 0.62), (0.74, 0.81, 0.88)
KIND_ORDER = 'NAIL', 'SCREW', 'LAG', 'BOLT'


def tone_of(j):
    return SOFT if not j.way or j.fault else tuple(float(v) for v in np.asarray(loads.shade(j.use)) * 0.82)


def share(j):
    """What the list says about a joint."""
    return "Fused" if not j.way else "?" if j.fault else f"{j.use:.0%}" if j.use < 10 else ">999%"


def order(b):
    """All joints, the one that works hardest first, and those without fasteners last."""
    return sorted(b.contacts(), key=lambda j: (not j.way, not j.fault, -j.use, j.names))


def chosen(b, now):
    """The joint on the page: that of the selected pieces, or the one picked last."""
    import bpy
    some = order(b)
    by = {j.names: j for j in some}
    picked = tuple(sorted(o.name for o in bpy.context.selected_objects if o.flow_load.use != 'NONE'))
    if picked != now['picked']:                         # the selection has changed in the 3D view
        now['picked'] = picked
        if picked in by:
            now['joint'] = picked
        elif len(picked) == 1 and (now['joint'] not in by or picked[0] not in now['joint']):
            now['joint'] = next((j.names for j in some if picked[0] in j.names), now['joint'])
    if now['joint'] not in by:
        now['joint'] = some[0].names if some else None
    return by.get(now['joint'])


def inches(v, metric):
    """A length in inches, in words."""
    return f"{v * 25.4:.0f} mm" if metric else f"{v:.2g} in" if v < 10 else f"{v:.0f} in"


def verdict(j):
    """(short, a sentence) on how a joint does."""
    if not j.way:
        return "Fused", "It counts as if both pieces were one, as when glued or welded. Add fasteners to see what they have to carry"
    if j.fault:
        return "Does not fit", j.fault
    short = "Strong" if j.use < 0.5 else "Good" if j.use <= 0.9 else "Full" if j.use <= 1 else "Too much" if j.use < 2 else "Fails"
    if j.use < 0.02:
        return "Strong", "It hardly has to carry anything" + (". The pieces press on each other, and that needs no fasteners" if j.total[1] < 0 else "")
    if j.use <= 1:
        short = {'Likely': "Holds, but splits", 'Possible': "Holds, but may split", 'Too close': "Holds, but too close"}.get(j.split()[0], short)
    return short, ("First to give way: " if j.use <= 1 else "") + (j.why()[0].lower() + j.why()[1:] if j.use <= 1 and not j.why().startswith((j.a.name, j.b.name)) else j.why())


def help_for(j):
    """One sentence on what would help most."""
    if not j.way or j.fault or j.use <= 0.9 and j.risk <= 1.3:
        return ""
    if j.use > 0.9:
        if j.forces[j.worst][2] * j.slide_most > math.hypot(*j.forces[j.worst][:2]) * max(j.pull_most, 1e-9):
            return "Screws or bolts hold much better against pulling out" if j.way.size.kind == 'NAIL' else "Take thicker ones, or more of them" if j.way.size.kind == 'BOLT' else "Take longer ones, or more of them"
        return "Take thicker ones or more of them. Fewest That Hold finds the number"
    if j.near and "edge" in j.near[0][1]:
        return "Use thinner ones, or move them away from the edge"
    return "Use fewer or thinner ones" + ("" if j.way.drilled or j.way.size.big else ", or drill the holes first")


# ---- settings

def plans(j, one, metric, tones, choices):
    """The panels of a joint, for forms.Form. one: its settings, or None while it has no fasteners."""
    if j is None:
        return []
    steel = fasten.group_of(j.a) == fasten.group_of(j.b) == 'STEEL'
    why = j.cannot()
    every = ("All Joints", "全体", 'BUILD', tones[3], [('TEXT', "Gives every joint that has none yet the fewest nails that hold it, and bolts between steel. Undo works as always."),
             ('ACT', [("Nail Every Joint", 'BOLT', 'JOINT_DO', ('ALL', 'NAIL')), ("Screw Every Joint", 'BOLT', 'JOINT_DO', ('ALL', 'SCREW')), ("Remove All", 'BACK', 'JOINT_DO', ('CLEAR', 'NAIL'))])])
    if why:
        return [("No Fasteners Here", "接合", 'WARNING', WARM, [('TEXT', why + ".")]), every]
    kinds = ['BOLT'] if steel else list(KIND_ORDER)
    find = [(f"Fewest {fasten.KINDS[k][0]}", 'BOLT', 'JOINT_DO', ('FIND', k)) for k in kinds]
    if one is None:
        return [("Add Fasteners", "接合", 'BOLT', tones[0], [('TEXT', "SimBlend looks for the smallest number that holds what this joint carries. You can change everything afterwards."), ('ACT', find)]), every]
    size = fasten.SIZES[one.size]
    groups = [(fasten.KINDS[k][0], [(s.title, s.note, s.key == size.key, 'JOINT_SIZE', s.key) for s in fasten.of(k)]) for k in kinds]
    rows = [('CHIPS', "Kind", [(fasten.KINDS[k][0], k == size.kind, 'JOINT_KIND', k) for k in kinds]), ('DROP', 'fastener', "Size", size.title, size.note, groups), ('SET', 'count'),
            ('ACT', [(f"Fewest That Hold", 'CHECK', 'JOINT_DO', ('FIND', size.kind)), ("Remove", 'BACK', 'JOINT_DO', ('REMOVE', size.kind))])]
    place = [('SET', 'edge_mm' if metric else 'edge_in'), ('SET', 'rows')]
    if size.kind in {'NAIL', 'SCREW'}:
        place += [choices(one, 'JOINT', 'way'), ('SET', 'drilled')]
    place.append(('SET', 'flip'))
    out = [("Fasteners", "接合", 'BOLT', tones[0], rows), ("Where They Sit", "配置", 'TARGET', tones[1], place)]
    if not j.fault and j.way:
        say = lambda v: loads.say('force', v, metric)
        told = [('FACT', "Slides", f"{say(j.slide)} on the busiest one, {say(j.slide_most)} allowed"), ('FACT', "Pulls", f"{say(j.pull)} on one, {say(j.pull_most)} allowed" if j.pull > 0.5 else "Nothing pulls it apart"),
                ('FACT', "Holes" if steel else "Splitting", ". ".join(j.split()) + ".")]
        for word, v in sorted(j.members, key=lambda r: -r[1])[:2]:
            told.append(('FACT', f"{v:.0%}", word))
        if j.row_share < 0.98 or j.closer < 0.98:
            told.append(('TEXT', f"Counted with {j.row_share * j.closer:.0%} of the full strength, as they sit in a row or close together."))
        out.append(("What It Carries", "荷重", 'WEIGHT', tones[2], told))
    out.append(("Good to Know", "知識", 'BOOK', tones[4], [('TEXT', fasten.KINDS[size.kind][1] + "."), ('TEXT', "Wood is counted by the US timber standard (NDS) and steel bolts by AISC 360. Both keep a margin. The glow shows where the material is strained, as a sketch. A crack itself is not simulated.")]))
    out.append(every)
    return out


# ---- pictures

def _corners(p, j, right, up, depth):
    """A piece as a rectangle seen along the fasteners: (left, low, right, high) in inches around the middle of the joint."""
    mid = p.middle - j.mid
    wide = float(np.abs(p.axes @ right) @ p.half), float(np.abs(p.axes @ up) @ p.half)
    x, y = float(mid @ right), float(mid @ up)
    return [v / INCH for v in (x - wide[0], y - wide[1], x + wide[0], y + wide[1])]


def _views(j):
    """(to the right, up) of the picture, in the world. What is up in the scene is up in it."""
    look = j.into
    up = j.v if abs(j.v[2]) >= abs(j.u[2]) else j.u
    if max(abs(j.u[2]), abs(j.v[2])) < 0.2:             # seen from above: along the longer side
        up = j.v if j.size[0] >= j.size[1] else j.u
    up = up if up[2] >= -1e-6 else -up
    return np.cross(look, up), up


def _window(j, right, up, room):
    """What part of the joint to show: (middle x, middle y, wide, tall) in inches."""
    at = np.array([[(p - j.mid) @ right, (p - j.mid) @ up] for p in j.spots]) / INCH
    half = np.array([abs(j.u @ right) * j.size[0] + abs(j.v @ right) * j.size[1], abs(j.u @ up) * j.size[0] + abs(j.v @ up) * j.size[1]]) / INCH / 2
    most = 13.0
    x, y = 0.0, 0.0
    if half[0] * 2 > most * 1.6:                        # a long one: around the fastener that works hardest
        x = float(np.clip(at[j.worst][0], -half[0] + most * 0.8, half[0] - most * 0.8))
        half[0] = most * 0.8
    if half[1] * 2 > most * 1.6:
        y = float(np.clip(at[j.worst][1], -half[1] + most * 0.8, half[1] - most * 0.8))
        half[1] = most * 0.8
    pad = max(1.2, 0.22 * max(half) * 2)
    wide, tall = 2 * half + 2 * pad
    k = room[0] / room[1]
    return x, y, max(wide, tall * k), max(tall, wide / k)


def _clip(box, view):
    return max(box[0], view[0]), max(box[1], view[1]), min(box[2], view[2]), min(box[3], view[3])


def strain(j, p, x, y, right, up):
    """How strained the material of a piece is at places in the picture (inches), as a share of what it may take: a sketch of the way the stress
    runs around a loaded hole. Along the fibers it reaches further, and it is the highest where the fastener presses."""
    g, D = j.grain(p), j.way.size.thick
    along = (float(g @ right), float(g @ up)) if g is not None else (1.0, 0.0)
    out = np.zeros_like(x)
    for at, row, use in zip(j.spots, j.forces, j.shares):
        dx, dy = x - float((at - j.mid) @ right) / INCH, y - float((at - j.mid) @ up) / INCH
        a, c = dx * along[0] + dy * along[1], dy * along[0] - dx * along[1]
        r = np.sqrt((a / (2.1 if g is not None else 1.0)) ** 2 + c ** 2) / (D / 2)
        push = j._push(p, row)
        px, py = float(push @ right), float(push @ up)
        long = math.hypot(px, py)
        side = (dx * px + dy * py) / np.maximum(np.hypot(dx, dy), 1e-6) / long if long > 1e-9 else 0.0
        out = np.maximum(out, use * (0.72 + 0.28 * side) * np.minimum(1.0, (3.0 / np.maximum(r, 0.1)) ** 1.1))
    return out


def face(pen, j, x0, y0, x1, y1, ui, metric):
    """The joint from the side of the heads, with a glow where it is strained."""
    tone = tone_of(j)
    holo.panel(pen, x0, y0, x1, y1, tone, ui, 0.1, 12)
    pen.text(x0 + 16 * ui, y1 - 18 * ui, "FROM THE HEADS" if x1 - x0 < 200 * ui else "FROM THE SIDE OF THE HEADS", 8 * ui, (*_mix(tone, INK, 0.35), 1), True, apart=0.8 * ui)
    a, low, c, high = x0 + 14 * ui, y0 + 24 * ui, x1 - 14 * ui, y1 - 28 * ui
    if c - a < 60 * ui or high - low < 40 * ui:
        return
    right, up = _views(j)
    mx, my, wide, tall = _window(j, right, up, (c - a, high - low))
    k = (c - a) / wide
    view = mx - wide / 2, my - tall / 2, mx + wide / 2, my + tall / 2
    X, Y = lambda v: a + (v - view[0]) * k, lambda v: low + (v - view[1]) * k
    for p, solid in ((j.main, 0.55), (j.side, 1.0)):
        box = _clip(_corners(p, j, right, up, 0), view)
        if box[2] <= box[0] or box[3] <= box[1]:
            continue
        wood = fasten.group_of(p) == 'WOOD'
        color = _mix(WOOD if wood else METAL, WHITE, 0.2 if p is j.side else 0.45)
        pen.box(X(box[0]), Y(box[1]), X(box[2]), Y(box[3]), (*color, solid))
        g = p.axes[0]
        if wood and abs(g @ j.n) < 0.5:                 # its fibers
            flat = abs(g @ right) > abs(g @ up)
            lo, hi = (box[1], box[3]) if flat else (box[0], box[2])
            for i in range(1, int((hi - lo) / 0.45)):
                v = lo + i * 0.45 + 0.08 * math.sin(i * 2.4)
                ends = [(X(box[0]), Y(v)), (X(box[2]), Y(v))] if flat else [(X(v), Y(box[1])), (X(v), Y(box[3]))]
                pen.line(ends, (*_mix(color, INK, 0.32), 0.22 * solid))
        elif wood:                                      # the end of the fibers: rings
            for i in range(1, 7):
                r = i * max(box[2] - box[0], box[3] - box[1]) / 8
                ring = [(box[0] + r * math.cos(t / 10 * math.pi / 2), box[1] + r * math.sin(t / 10 * math.pi / 2)) for t in range(11)]
                ring = [(X(u), Y(v)) for u, v in ring if u <= box[2] and v <= box[3]]
                pen.line(ring, (*_mix(color, INK, 0.32), 0.25 * solid))
    side = _clip(_corners(j.side, j, right, up, 0), view)
    n, m = 84, max(int(84 * (side[3] - side[1]) / max(side[2] - side[0], 1e-6)), 8)
    m = min(m, 84)
    us, vs = np.linspace(side[0], side[2], n + 1), np.linspace(side[1], side[3], m + 1)
    gx, gy = np.meshgrid(us, vs, indexing='ij')
    f = strain(j, j.side, gx, gy, right, up)
    colors, alpha = loads.shade(f), np.clip((f - 0.06) * 1.7, 0, 0.9)
    lit = np.argwhere(np.maximum.reduce([alpha[:-1, :-1], alpha[1:, :-1], alpha[1:, 1:], alpha[:-1, 1:]]) > 0.01)
    sx, sy = [X(float(v)) for v in us], [Y(float(v)) for v in vs]
    tones = np.concatenate((colors, alpha[..., None]), 2).tolist()
    for i, q in lit.tolist():
        s = (sx[i], sy[q]), (sx[i + 1], sy[q]), (sx[i + 1], sy[q + 1]), (sx[i], sy[q + 1])
        t = [tuple(tones[e][w]) for e, w in ((i, q), (i + 1, q), (i + 1, q + 1), (i, q + 1))]
        pen.tris += [s[0], s[1], s[2], s[0], s[2], s[3]]
        pen.tones += [t[0], t[1], t[2], t[0], t[2], t[3]]
    main = _clip(_corners(j.main, j, right, up, 0), view)
    for box, color in ((main, 0.35), (side, 0.8)):
        pen.line([(X(box[0]), Y(box[1])), (X(box[2]), Y(box[1])), (X(box[2]), Y(box[3])), (X(box[0]), Y(box[3]))], (*_mix(tone, INK, 0.5), color), True)
    s = j.way.size
    grains = {p.name: j.grain(p) for p in (j.a, j.b)}
    for i, (at, row) in enumerate(zip(j.spots, j.forces)):
        u, v = float((at - j.mid) @ right) / INCH, float((at - j.mid) @ up) / INCH
        if not (view[0] <= u <= view[2] and view[1] <= v <= view[3]):
            continue
        px, py = X(u), Y(v)
        for p in dict.fromkeys(r[5] for r in j.near) if j.risks[i] > 1.005 else ():       # where it would split, inside each piece
            g, box = grains.get(p.name), side if p is j.side else main
            if g is None:
                continue
            gx, gy = float(g @ right), float(g @ up)
            for sign in (1, -1):
                far = min(j.risks[i], 3.0) * 1.1
                for at0, way, lo, hi in ((u, sign * gx, box[0], box[2]), (v, sign * gy, box[1], box[3])):
                    if abs(way) > 1e-3:
                        far = min(far, max(((hi if way > 0 else lo) - at0) / way, 0.0))
                far *= k
                if far < 2 * ui:
                    continue
                pts = [(px + sign * far * t * gx + 1.6 * ui * math.sin(t * 9 + i) * gy, py + sign * far * t * gy + 1.6 * ui * math.sin(t * 9 + i) * gx) for t in (0, .25, .5, .75, 1)]
                holo.glow(pen, pts, WARM, 5 * ui, 0.35)
                pen.line(pts, (*_mix(WARM, INK, 0.25), min(0.45 + 0.3 * (j.risks[i] - 1), 1)))
        r = max((s.washer if s.kind == 'BOLT' else s.head) / 2 * k, 3 * ui)
        pen.circle(px, py, r, (*_mix(METAL, INK, 0.12), 1), 24)
        pen.circle(px - 0.12 * r, py + 0.12 * r, r * 0.82, (*_mix(METAL, WHITE, 0.45), 1), 24)
        if s.big:
            h = max(0.86 * s.thick * k, 2.4 * ui)
            pen.fan(holo.hexagon(px, py, h), (*_mix(METAL, INK, 0.25), 1))
            pen.line(holo.hexagon(px, py, h), (*INK, 0.7), True)
        elif s.kind == 'SCREW':
            for ex, ey in ((1, 0), (0, 1)):
                pen.line([(px - ex * r * 0.5, py - ey * r * 0.5), (px + ex * r * 0.5, py + ey * r * 0.5)], (*INK, 0.8))
        push = j._push(j.side, row)
        fx, fy = float(push @ right), float(push @ up)
        long = math.hypot(fx, fy)
        if long > 0.05 * max(j.slide, 1e-9) and j.slide > 0.5 * LB and len(j.spots) <= 24:      # the way the wood pushes on it
            size = (12 + 14 * long / j.slide) * ui + r
            tip = px - fx / long * size, py - fy / long * size
            pen.line([(px - fx / long * r, py - fy / long * r), tip], (*INK, 0.85))
            holo.chevron(pen, (px, py), tip, 4 * ui, (*INK, 0.85))
    near = j.near[0] if j.near else None
    text = f"{near[0]}: {inches(near[3], metric)} from {near[1]}, {inches(near[4], metric)} asked for" if near else f"{inches((side[2] - side[0]), metric)} across. The arrows show which way each one is pushed"
    pen.text(a, y0 + 10 * ui, pen.fit(text, 8.5 * ui, c - a), 8.5 * ui, (*(_mix(WARM, INK, 0.3) if near else SOFT), 1), bool(near))


def _bent(j, z, slip):
    """How far the fastener is to the side at a depth (inches from the joint, minus is under the head), as shares of the slip from -1 to 1."""
    mode, D = getattr(j, 'mode_now', 'IV'), j.way.size.thick
    s, m = -j.ts, j.lm
    if mode == 'CUT':
        return 1.0 if z < 0 else -1.0
    if mode == 'Im':
        return 1.0
    if mode == 'Is':
        return -1.0
    if mode == 'II':
        return 1.0 - 2.0 * (z - s) / (m - s) if z < m else -1.0
    if mode == 'IIIm':
        return 1.0 if z < -0.5 * D else 1.0 - 2.6 * min((z + 0.5 * D) / m, 1.0)
    if mode == 'IIIs':
        return -1.0 if z > 0.5 * D else -1.0 + 2.6 * min((0.5 * D - z) / j.ts, 1.0)
    t = min(max((z + 2.2 * D) / (4.4 * D), 0.0), 1.0)
    return 1.0 - 2.0 * t * t * (3 - 2 * t)


def cut(pen, j, x0, y0, x1, y1, ui, metric):
    """Through the middle of the fastener that works hardest: how it bends, and where it crushes the wood."""
    tone, s = tone_of(j), j.way.size
    holo.panel(pen, x0, y0, x1, y1, tone, ui, 0.1, 12)
    pen.text(x0 + 16 * ui, y1 - 18 * ui, "CUT THROUGH" if x1 - x0 < 200 * ui else "CUT THROUGH THE BUSIEST ONE", 8 * ui, (*_mix(tone, INK, 0.35), 1), True, apart=0.8 * ui)
    a, low, c, high = x0 + 18 * ui, y0 + 24 * ui, x1 - 18 * ui, y1 - 32 * ui
    if c - a < 70 * ui or high - low < 36 * ui:
        return
    j.mode_now = min(j.modes, key=j.modes.get) if j.modes else 'CUT'
    long = s.long or j.ts + j.tm + 1.2 * s.thick
    head = 0.7 * s.thick if s.big else 0.12
    deep = min(j.tm, max(long - j.ts + 0.6, 1.0)) if not j.toe else min(j.tm, j.deep + 0.6)
    total = j.ts + deep + head + (0.9 * s.thick if s.kind == 'BOLT' else 0.1)
    k = min((c - a) / total, (high - low) / max(7 * s.thick, 1.1))
    mid, left = (low + high) / 2, (a + c - total * k) / 2 + head * k
    X = lambda z: left + (z + j.ts) * k                 # z from the joint, in inches
    row = j.forces[j.worst]                             # as far to the side as it is pushed there, not pulled
    aside = math.hypot(row[0], row[1]) / max(j.slide_most * j.use, 1e-9) if j.slide_most else 1.0
    half, amount = min((high - low) / 2, 2.2 * k), min(j.use, 2.0) * min(aside, 1.0) * min(0.16 * s.thick * k + 2 * ui, 9 * ui)
    for p, z0, z1, way in ((j.side, -j.ts, 0.0, 1.0), (j.main, 0.0, deep, -1.0)):
        wood = fasten.group_of(p) == 'WOOD'
        color = _mix(WOOD if wood else METAL, WHITE, 0.2 if way > 0 else 0.4)
        y = mid + way * amount
        pen.box(X(z0), max(y - half + 9 * ui, low), X(z1), min(y + half - 9 * ui, high), (*color, 1))
        for i in range(1, 8) if wood else ():
            if p.axes[0] @ j.n > 0.7 or p.axes[0] @ j.n < -0.7:
                v = y + (i - 4) / 4 * (half - 9 * ui)
                if low < v < high:
                    pen.line([(X(z0), v), (X(z1), v)], (*_mix(color, INK, 0.3), 0.3))
            else:
                u = X(z0) + (X(z1) - X(z0)) * i / 8
                pen.line([(u, max(y - half + 9 * ui, low)), (u, min(y + half - 9 * ui, high))], (*_mix(color, INK, 0.3), 0.3))
        name = pen.fit(p.name, 8.5 * ui, X(z1) - X(z0) - 8 * ui)
        pen.text(X(z0) + 5 * ui, high + 1 * ui, name if len(name) > 3 else "", 8.5 * ui, (*SOFT, 1))
    end = long - j.ts if not j.toe else j.deep
    r = max(s.thick / 2 * k, 1.3 * ui)
    steps = 46
    zs = [-j.ts + (end + j.ts) * i / steps for i in range(steps + 1)]
    ys = [mid + _bent(j, z, 0) * amount for z in zs]
    hot = tuple(float(v) for v in loads.shade(min(j.use, 1.6)))
    for z, y, z2, y2 in zip(zs, ys, zs[1:], ys[1:]):     # crushed where it leaves the place it had in the wood
        if z >= deep:
            continue
        home = mid + (amount if z < 0 else -amount)
        press = min(abs(y - home) / max(2 * amount, 1e-6), 1.0) * min(j.use * 1.2, 1.0) if amount > 0.3 else 0
        if press > 0.04:
            way = 1 if y > home else -1
            far = (4 + 12 * press) * ui
            pen.tris += [(X(z), y + way * r), (X(z2), y2 + way * r), (X(z2), y2 + way * (r + far)), (X(z), y + way * r), (X(z2), y2 + way * (r + far)), (X(z), y + way * (r + far))]
            pen.tones += [(*hot, 0.85 * press), (*hot, 0.85 * press), (*hot, 0), (*hot, 0.85 * press), (*hot, 0), (*hot, 0)]
    for z, y, z2, y2 in zip(zs, ys, zs[1:], ys[1:]):
        thin = 1.0 if z < end - 1.5 * s.thick or s.kind == 'BOLT' else max((end - z) / (1.5 * s.thick), 0.12)
        q = r * thin
        pen.tris += [(X(z), y - q), (X(z2), y2 - q), (X(z2), y2 + q), (X(z), y - q), (X(z2), y2 + q), (X(z), y + q)]
        dark, pale = (*_mix(METAL, INK, 0.45), 1), (*_mix(METAL, WHITE, 0.5), 1)
        pen.tones += [dark, dark, pale, dark, pale, pale]
        if s.thread and z > end - s.thread or s.kind == 'BOLT' and z > deep:
            pen.line([(X(z), y - q), (X(z2), y2 + q)], (*INK, 0.35))
    h, wide = max(head * k, 2.5 * ui), (s.head / 2 if not s.big else 0.9 * s.thick) * k
    if not j.toe:
        pen.box(X(-j.ts) - h, ys[0] - wide, X(-j.ts), ys[0] + wide, (*_mix(METAL, INK, 0.3), 1), 1.5 * ui, (*INK, 0.6))
    if s.kind == 'BOLT':
        for at, sign in ((-j.ts, -1), (deep, 1)):
            y = ys[0] if sign < 0 else mid + _bent(j, deep, 0) * amount
            pen.box(*sorted((X(at), X(at) + sign * 2.5 * ui))[:1], y - s.washer / 2 * k, max(X(at), X(at) + sign * 2.5 * ui), y + s.washer / 2 * k, (*_mix(METAL, INK, 0.5), 1))
        y = mid + _bent(j, deep, 0) * amount
        pen.box(X(deep) + 2.5 * ui, y - wide, X(deep) + 2.5 * ui + max(0.8 * s.thick * k, 3 * ui), y + wide, (*_mix(METAL, INK, 0.3), 1), 1.5 * ui, (*INK, 0.6))
    pen.line([(X(0), low), (X(0), high)], (*INK, 0.55))
    text = ("At an angle of 30 degrees, drawn straight. " if j.toe else "") + (f"{inches(j.ts, metric)} under the head, " + (f"{inches(j.deep, metric)} into the second piece. " if s.kind != 'BOLT' else f"{inches(j.tm, metric)} behind it. ")) + "Movement enlarged"
    pen.text(a, y0 + 10 * ui, pen.fit(text, 8.5 * ui, c - a), 8.5 * ui, (*SOFT, 1))


def top(pen, j, x0, y0, x1, y1, ui):
    """The verdict beside the gauge."""
    tone = tone_of(j)
    holo.panel(pen, x0, y0, x1, y1, tone, ui, 0.2, 12)
    r = (y1 - y0) / 2 - 12 * ui
    cx, cy = x0 + 18 * ui + r, (y0 + y1) / 2
    holo.cell(pen, cx, cy, r, tone, 0.3, 0.0, 0.10)
    if j.way and not j.fault:
        level, ring = cy - r * 0.86 + 1.72 * r * min(j.use, 1.0), holo.hexagon(cx, cy, r * 0.86)
        inside = []
        for (ax, ay), (bx, by) in zip([ring[-1], *ring], ring):
            if (ay <= level) != (by <= level):
                inside.append((ax + (bx - ax) * (level - ay) / (by - ay), level))
            if by <= level:
                inside.append((bx, by))
        if len(inside) > 2:
            pen.fan(inside, (*tone, 0.6), low=(*tone, 0.22))
    text, size = share(j), r * 0.46
    size *= min(1, 1.35 * r / max(pen.wide(text, size, 0, True), 1))
    pen.text(cx - pen.wide(text, size, 0, True) / 2, cy - size * 0.3, text, size, (*INK, 1), True)
    a = cx + r + 18 * ui
    short, line = verdict(j)
    y = y1 - 28 * ui
    end = pen.text(a, y, short, 16 * ui, (*INK, 1), True)
    if j.way and not j.fault:
        kind, risk = f"{len(j.spots)} x {j.way.size.title}", j.split()[0]
        text = f"{kind}{', at an angle' if j.toe else ''}. " + ("Holes" if fasten.group_of(j.a) == fasten.group_of(j.b) == 'STEEL' else "Splitting") + f": {risk.lower()}"
        pen.text(end + 14 * ui, y + 1 * ui, pen.fit(text, 10 * ui, x1 - end - 28 * ui), 10 * ui, (*(_mix(WARM, INK, 0.25) if j.risk > 1.005 else SOFT), 1), j.risk > 1.005)
    y = pen.paragraph(a, y - 6 * ui, x1 - a - 16 * ui, line, 10 * ui, (*_mix(SOFT, INK, 0.35), 1))
    more = help_for(j)
    if more and y - 16 * ui > y0 + 6 * ui:
        pen.paragraph(a, y - 2 * ui, x1 - a - 16 * ui, more, 10 * ui, (*_mix(WARM, INK, 0.25), 1), True)


def plain(pen, j, x0, y0, x1, y1, ui):
    """A joint without fasteners: the two pieces, and the light between them that says that they are one."""
    tone = CYAN
    holo.panel(pen, x0, y0, x1, y1, tone, ui, 0.1, 12)
    cx, cy, r = (x0 + x1) / 2, (y0 + y1) / 2 + 6 * ui, min((y1 - y0) * 0.26, (x1 - x0) * 0.16)
    if r < 14 * ui:
        return
    for sign, p in ((-1, j.a), (1, j.b)):
        color = WOOD if fasten.group_of(p) == 'WOOD' else METAL
        a, c = sorted((cx, cx + sign * 2.1 * r))
        pen.box(a, cy - r * 0.8, c, cy + r * 0.8, (*_mix(color, WHITE, 0.25), 1), 3 * ui, (*_mix(color, INK, 0.45), 0.8))
        name = pen.fit(p.name, 9.5 * ui, 2 * r)
        pen.text(cx + sign * 1.05 * r - pen.wide(name, 9.5 * ui) / 2, cy - r * 0.8 - 16 * ui, name, 9.5 * ui, (*SOFT, 1))
    holo.glow(pen, [(cx, cy - r * 0.95), (cx, cy + r * 0.95)], tone, 9 * ui, 0.7)
    pen.line([(cx, cy - r * 0.95), (cx, cy + r * 0.95)], (*WHITE, 1))
