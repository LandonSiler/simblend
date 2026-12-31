# SPDX-License-Identifier: GPL-3.0-or-later
"""The network as a classic diagram: spaced for reading, with wires that find their own way. The parts in 3D stay where they are.

Lengths are in lines of its grid. A wire of the diagram is the same cable or pipe as in 3D, only drawn differently.
Where a part is comes from flow_part.sheet_at once someone moved it, and from arrange() before that.
"""
import math

import bpy
import numpy as np

from . import model, nodes
from . import schematic as sheet

HALF, REACH = 1.5, 2.0          # half a symbol, and how far its terminals are from its middle
ACROSS, DOWN = 8, 3             # from one symbol to the next, and between two rows
SOURCES = nodes.SOURCES | {'BATTERY'}
_now = {'key': None, 'spots': {}, 'ways': {}, 'stubs': [], 'pairs': [], 'dots': []}
FIRST = {'GENERATOR': 0, 'SOLAR': 0, 'SUPPLY': 0, 'BATTERY': 1}


def hangs(obj):
    """Whether a part hangs between a wire and ground: it has one terminal, and the other side leads back."""
    role = obj.flow_part.role
    return role in model.ELECTRIC and role not in model.TWO_SIDED and role not in model.TUBES


def pairs(scene):
    """[(part, its side, other part, its side)] of everything that is connected."""
    tree = scene.flow_net.tree
    if tree is None:
        return []
    have = nodes.part_nodes(tree)
    seen = {o.name for o in sheet.parts(scene)}
    out = []
    for pair, ends in nodes.wanted(scene.flow_net, tree, have).items():
        a, b = (tree.nodes[n] for n in sorted(pair))
        if a.part.name in seen and b.part.name in seen:
            out.append((a.part.name, _side(a.part, b.part, ends[a.name]), b.part.name, _side(b.part, a.part, ends[b.name])))
    return sorted(out)


def _side(obj, other, side):
    if obj.flow_part.role == 'PUMP' and other.flow_part.role in model.ELECTRIC:
        return 'POWER'
    return side if obj.flow_part.role in model.TWO_SIDED else 'AUTO'


# ---- where the parts go

def _nets(objs, links):
    """[{(part, side)}] of what is one and the same wire. Parts with one electric terminal are part of the wire."""
    up_ = {}

    def root(k):
        while up_.setdefault(k, k) != k:
            k = up_[k]
        return k
    key = lambda name, side: name if sheet.is_tube(objs[name]) or hangs(objs[name]) else (name, side)
    for k, (a, i, b, j) in enumerate(links):
        one, two = key(a, i), key(b, j)
        one, two = ((one, k) if _basin(objs[a]) else one), ((two, k) if _basin(objs[b]) else two)
        up_[root(one)] = root(two)
    out = {}
    for k in list(up_):
        end = k
        while isinstance(end, tuple) and isinstance(end[0], tuple):     # one pipe of a tank
            end = end[0]
        name, side = end if isinstance(end, tuple) else (end, 'AUTO')
        if not sheet.is_tube(objs[name]):
            out.setdefault(root(k), set()).add((name, side))
    return [out[k] for k in sorted(out, key=lambda k: sorted(out[k]))]


def _basin(obj):
    """A part of a fluid with one terminal: every pipe on it is a wire of its own."""
    return obj.flow_part.role in model.FLUID and obj.flow_part.role not in model.TWO_SIDED | model.TUBES


def arrange(objs, links):
    """{name: (x, y, quarter turns)}: what is in a wire stands along it from left to right, what leads to ground hangs below."""
    nets, at, low = _nets(objs, links), {}, 0.0
    on = {}
    for k, net in enumerate(nets):
        for name, side in net:
            on.setdefault(name, []).append((k, side))
    done = set()

    def spread(k, x, y):
        """Put down what is on a wire that begins at x, y. Returns how low it got."""
        if k in done:
            return y
        done.add(k)
        new = sorted({n for n, _s in nets[k]} - set(at), key=lambda n: (FIRST.get(objs[n].flow_part.role, 2), n))
        deep = y
        for name in (n for n in new if hangs(objs[n])):
            at[name] = x, y - 3, 0
            x, deep = x + ACROSS, y - 7
        first = True
        for name in (n for n in new if not hangs(objs[n])):
            if name in at:
                continue
            row = y if first else deep - DOWN
            first = False
            sides = [s for n, s in nets[k] if n == name]
            steered = sides[0] in {'COIL', 'POWER'} and len(sides) == 1
            at[name] = (x + ACROSS if steered else x), row + (7 if steered else 0), 2 if sides[0] == 'OUT' else 0
            deep = min(deep, onward(name, at[name][0], at[name][1]))
        return deep

    def onward(name, x, y):
        """What follows after a part in a wire."""
        deep = y - 3
        rest = sorted((r for r in on.get(name, ()) if r[0] not in done), key=lambda r: (r[1] in {'COIL', 'POWER'}, r))
        for k, (net, side) in enumerate(rest):
            if side in {'COIL', 'POWER'}:
                deep = min(deep, spread(net, x, deep - 2))
            else:
                deep = min(deep, spread(net, x + ACROSS, y if k == 0 else deep - DOWN))
        return deep

    def rank(name):
        role = objs[name].flow_part.role
        only = len(on.get(name, ())) == 0
        feeds = role == 'TANK' and any(objs[n].flow_part.role == 'PUMP' and s == 'IN' for k, _s in on.get(name, ()) for n, s in nets[k])
        return only, role not in SOURCES, not feeds, role not in {'GENERATOR', 'SUPPLY'}, role != 'TANK', role in model.TWO_SIDED, name
    fluid = lambda n: objs[n].flow_part.role in model.FLUID
    solid = [n for n in objs if not sheet.is_tube(objs[n])]
    spare = 0
    for name in sorted(solid, key=lambda n: (not fluid(n) and any(fluid(m) for m in solid), rank(n))):
        if name in at:
            continue
        if name not in on:          # connected to nothing yet
            at[name] = spare * ACROSS, None, 0
            spare += 1
        elif hangs(objs[name]):
            low = spread(on[name][0][0], 0, low) - DOWN - 2
        else:
            at[name] = 0, low, 0
            low = onward(name, 0, low) - DOWN - 2
    return {n: (x, low if y is None else y, q) for n, (x, y, q) in at.items()}


def _place(objs, links):
    """Where every part is: where it was put, or in its place in the order."""
    solid = [n for n in objs if not sheet.is_tube(objs[n])]
    mine, used = {}, set()
    for name in solid:
        at = tuple(objs[name].flow_part.sheet_at)
        if objs[name].flow_part.sheet_set and at[:2] not in used:       # a copy of a part has the place of the other one
            mine[name] = at
            used.add(at[:2])
    if len(mine) == len(solid):
        return mine
    auto = arrange(objs, links)
    if not mine:
        return auto
    for name in solid:          # new ones go beside what they are connected to
        if name in mine:
            continue
        near = next((mine[m] for a, _i, b, _j in links for m, o in ((a, b), (b, a)) if o == name and m in mine), None)
        x, y = (near[0] + ACROSS, near[1]) if near else (min(m[0] for m in mine.values()), min(m[1] for m in mine.values()) - 7)
        while any(abs(x - m[0]) < 5 and abs(y - m[1]) < 5 for m in mine.values()):
            x += ACROSS
        mine[name] = x, y, auto[name][2]
    return mine


# ---- the way of the wires

def _turned(x, y, quarter):
    for _ in range(int(quarter) % 4):
        x, y = -y, x
    return x, y


def _ends(obj, spot):
    """[(side, place, way out)] of the terminals of a part, in the diagram."""
    role = obj.flow_part.role
    if role in model.TWO_SIDED:
        rows = [('IN', (-1, 0)), ('OUT', (1, 0))]
        if role in model.COILED or role == 'PUMP':
            rows.append(('COIL' if role in model.COILED else 'POWER', (0, -1)))
    elif hangs(obj):
        rows = [('AUTO', (0, 1))]
    else:
        rows = [('AUTO', way) for way in sheet.LEVEL if role != 'TANK' or way != (0, 1)]
    out = []
    for side, way in rows:
        way = _turned(*way, spot[2])
        out.append((side, np.array((spot[0] + REACH * way[0], spot[1] + REACH * way[1], 0.0)), np.array((*way, 0.0))))
    return out


def _runs_along(line, others):
    """More cost where a line runs on top of another wire, or crosses one."""
    out = 0.0
    for a, b in zip(line, line[1:]):
        flat = int(abs(a[1] - b[1]) < 1e-9)       # 1: from left to right
        k = 1 - flat
        lo, hi = sorted((a[k], b[k]))
        for c, d in others:
            level = int(abs(c[1] - d[1]) < 1e-9)
            if level == flat:
                if abs(a[1 - k] - c[1 - k]) < 0.4:
                    p, q = sorted((c[k], d[k]))
                    out += 25.0 * (min(hi, q) - max(lo, p) > 0.05)
            else:
                p, q = sorted((c[1 - k], d[1 - k]))
                out += 1.5 * (lo < c[k] < hi and p < a[1 - k] < q)
    return out


def _wires(objs, links, spots):
    """({tube: its points}, [(part, points)] of direct contacts, [places with a dot])"""
    ends = {n: _ends(objs[n], spots[n]) for n in spots}
    boxes = [(x - HALF, y - HALF, x + HALF, y + HALF) for x, y, _q in spots.values()]
    for name, (x, y, quarter) in spots.items():     # and not over the names below them
        role = objs[name].flow_part.role
        if role in model.TWO_SIDED and role != 'PUMP' and role not in model.COILED and quarter % 2 == 0:
            boxes.append((x - 1.2, y - 2.8, x + 1.2, y - HALF))
    near, stubs, ways, drawn = {}, [], {}, []
    same = _groups(objs, links)
    where = lambda name, side='AUTO': same(_joint(objs, name, side))
    for a, i, b, j in links:
        near.setdefault(a, {})[b] = i, j
        near.setdefault(b, {})[a] = j, i

    def leads(name, side):
        found = [(p, w) for s, p, w in ends[name] if s == side]
        return found or [(p, w) for s, p, w in ends[name] if s in {'IN', 'OUT', 'AUTO'}]

    def on_wire(host, goals):
        """Places on a wire that is there already, the closest first."""
        line, out = ways[host], []
        for a, b in zip(line, line[1:]):
            n = max(int(round(np.linalg.norm(b - a))), 1)
            out += [a + (b - a) * k / n for k in range(n + 1)]
        if len(out) > 4:
            out = out[1:-1]
        out.sort(key=lambda p: min(float(np.abs(p - g).sum()) for g, _w in goals))
        return [(p, None) for p in out[:7]]

    def best(starts, stops, net):
        found, others = None, [seg for other, seg in drawn if other != net]      # on its own net a wire may lie on another
        for a, wa in starts:
            for b, wb in stops:
                cost, line = sheet.ways_between(a[:2], None if wa is None else wa[:2], b[:2], None if wb is None else wb[:2], 1.0, boxes, lambda l: _runs_along(l, others))
                if found is None or cost < found[0]:
                    found = cost, line
        return np.column_stack((found[1], np.zeros(len(found[1]))))

    def keep(net, line):
        drawn.extend((net, (a[:2], b[:2])) for a, b in zip(line, line[1:]))
    tubes = [n for n in objs if sheet.is_tube(objs[n])]
    on = {}
    for name in tubes:
        rows = near.get(name, {})
        two = [h.name if h is not None and h.name in rows else None for h in sheet.hosts(objs[name])]
        spare = sorted((n for n in rows if n not in two), key=lambda n: (sheet.is_tube(objs[n]), n))
        for k in (0, 1):
            if two[k] is None:      # a wire that only touches where both are plugged in is no end of this one
                goes = [n for n in spare if not (sheet.is_tube(objs[n]) and two[1 - k] is not None and two[1 - k] in near[n])]
                if goes:
                    two[k] = goes[0]
                    spare.remove(goes[0])
        on[name] = two, spare
    todo, loose = sorted(tubes, key=lambda n: (sum(h is None or h not in spots for h in on[n][0]), n)), 0
    done, stuck = [], False
    for _round in range(2 * len(tubes) + 1):
        before = len(todo)
        for name in list(todo):
            if any(h is not None and h not in spots and h not in ways for h in on[name][0]):
                if not stuck:
                    continue
                stuck = False       # wires that wait for each other: the first one ends in the open, and the others join it there
                on[name] = [h if h in spots or h in ways else None for h in on[name][0]], on[name][1]
            places = [None if h is None else leads(h, near[name][h][1]) if h in spots else h for h in on[name][0]]
            solid = [p for p in places if isinstance(p, list)]
            for k, p in enumerate(places):
                if isinstance(p, str):
                    goals = solid[0] if solid else [(ways[p][len(ways[p]) // 2], None)]
                    places[k] = on_wire(p, goals)
            if places[0] is None and places[1] is None:
                low = min((s[1] for s in spots.values()), default=0.0) - 7 - 2 * loose
                places = [[(np.array((0.0, low, 0.0)), None)], [(np.array((4.0, low, 0.0)), None)]]
                loose += 1
            elif None in places:
                k = places.index(None)
                p, w = places[1 - k][0]
                places[k] = [(p + (w if w is not None else np.array((0.0, -1.0, 0.0))) * 3, None)]
            ways[name] = best(places[0], places[1], where(name))
            keep(where(name), ways[name])
            done.append((name, *(h for h in on[name][0] if h is not None)))
            todo.remove(name)
        if not todo:
            break
        stuck = len(todo) == before
    met = _Sets()               # what is joined in the drawing already
    for name, *hosts in done:
        for h in hosts:
            met.join(name, _joint(objs, h, near[name][h][1]))
    for a, i, b, j in links:
        one, two = _joint(objs, a, i), _joint(objs, b, j)
        if met.of(one) == met.of(two):
            continue
        met.join(one, two)
        ends_ = []
        for (name, side), other in (((a, i), b), ((b, j), a)):
            goals = leads(other, near[name][other][1]) if other in spots else [(p, None) for p in ways[other][:1]]
            ends_.append(leads(name, side) if name in spots else on_wire(name, goals))
        line = best(*ends_, where(a, i))
        keep(where(a, i), line)
        stubs.append((a, line))
    return ways, stubs, _dots(drawn)


class _Sets:
    """Which things belong together."""

    def __init__(self):
        self.up = {}

    def of(self, k):
        while self.up.setdefault(k, k) != k:
            k = self.up[k]
        return k

    def join(self, a, b):
        self.up[self.of(a)] = self.of(b)


def _joint(objs, name, side):
    """What a wire is on: another wire, the one terminal of a part, or a side of it."""
    return name if sheet.is_tube(objs[name]) or hangs(objs[name]) else (name, side)


def _groups(objs, links):
    sets = _Sets()
    for a, i, b, j in links:
        sets.join(_joint(objs, a, i), _joint(objs, b, j))
    return sets.of


def _dots(drawn):
    """Where three or more stretches of one net meet."""
    nets = {}
    for net, (a, b) in drawn:
        nets.setdefault(net, []).append((tuple(np.round(a, 3).tolist()), tuple(np.round(b, 3).tolist())))
    out = []
    for segs in nets.values():
        for p in {p for seg in segs for p in seg}:
            ways = set()
            for a, b in segs:
                for k in (0, 1):
                    if abs(a[k] - p[k]) < 0.01 and abs(b[k] - p[k]) < 0.01:
                        lo, hi = sorted((a[1 - k], b[1 - k]))
                        ways |= {(k, 1)} if lo - 0.01 < p[1 - k] < hi - 0.01 else set()
                        ways |= {(k, -1)} if lo + 0.01 < p[1 - k] < hi + 0.01 else set()
            if len(ways) > 2:
                out.append(p)
    return out


# ---- the same questions as schematic.py answers for the layout

def refresh(scene):
    """Work out the diagram again if something changed. Called before every drawing."""
    objs = {o.name: o for o in sheet.parts(scene)}
    links = [row for row in pairs(scene) if row[0] in objs and row[2] in objs]
    key = tuple(links), tuple((n, o.flow_part.role, tuple(o.flow_part.sheet_at) if o.flow_part.sheet_set else None,
                               tuple(h.name if h else "" for h in sheet.hosts(o)) if sheet.is_tube(o) else ()) for n, o in sorted(objs.items()))
    if key != _now['key']:
        spots = _place(objs, links)
        ways, stubs, dots = _wires(objs, links, spots)
        _now.update(key=key, spots=spots, ways=ways, stubs=stubs, dots=dots, pairs=links)
    return _now


def spot(obj):
    if obj.name not in _now['spots']:
        refresh(bpy.context.scene)
    return _now['spots'].get(obj.name, (0.0, 0.0, 0))


def terminals(obj, _plane=None):
    return _ends(obj, spot(obj))


def box(obj, _plane=None):
    if sheet.is_tube(obj):
        line = route(obj)[0]
        return (*line[:, :2].min(0).tolist(), *line[:, :2].max(0).tolist())
    x, y, _quarter = spot(obj)
    return x - HALF, y - HALF, x + HALF, y + HALF


def route(obj):
    if obj.name not in _now['ways']:
        refresh(bpy.context.scene)
    line = _now['ways'].get(obj.name)
    line = np.zeros((2, 3)) if line is None else line
    return line, sheet.routes.rounded(line, 0.1, False) if len(line) > 2 else line, 0.07


# ---- changes

def pin(scene):
    """Keep every part where it is now, so that only what is moved moves."""
    for name, (x, y, quarter) in refresh(scene)['spots'].items():
        part = scene.objects[name].flow_part
        part.sheet_at, part.sheet_set = (x, y, quarter), True


def put(obj, x, y, quarter):
    obj.flow_part.sheet_at, obj.flow_part.sheet_set = (round(x), round(y), int(quarter) % 4), True


def tidy(scene):
    """Back to the order that SimBlend finds."""
    for obj in sheet.parts(scene):
        obj.flow_part.sheet_set = False


def room_for(scene, role):
    """A free place in 3D for a part that is added here: right of everything."""
    boxes = [sheet.box(o, 'TOP') for o in sheet.parts(scene)]
    if not boxes:
        return float(scene.cursor.location.x), float(scene.cursor.location.y)
    wide = sheet.footprint(scene, role, 'TOP')[0]
    return max(b[2] for b in boxes) + 3 * wide, (min(b[1] for b in boxes) + max(b[3] for b in boxes)) / 2


def _inside(tube):
    """Places along a cable or pipe in 3D, away from its ends, where other parts are."""
    line = sheet.route(tube)[1]
    along = sheet.routes.lengths(line)
    return np.column_stack([np.interp(np.linspace(0.25, 0.75, 21) * along[-1], along, line[:, k]) for k in range(3)])


def cable(context, kind, one, two):
    """A new cable or pipe in 3D between two parts that were joined in the diagram. one, two: (part, side)"""
    scene = context.scene
    wide = sheet.thick(scene, kind, [one[0], two[0]])

    def spots(part, side, other):
        if sheet.is_tube(part):
            line = _inside(part)
            goal = np.array(sheet.box(other, 'TOP')).reshape(2, 2).mean(0)
            return [(line[int(np.linalg.norm(line[:, :2] - goal, axis=1).argmin())], None)]
        return sheet.spots(part, side, 'TOP', wide)
    boxes = []
    for obj in sheet.parts(scene):
        if not sheet.is_tube(obj):
            x0, y0, x1, y1 = sheet.box(obj, 'TOP')
            dx, dy = 0.02 * (x1 - x0), 0.02 * (y1 - y0)
            boxes.append((x0 + dx, y0 + dy, x1 - dx, y1 - dy))
    points = sheet.lay('TOP', spots(*one, two[0]), spots(*two, one[0]), scene.flow_net.sheet_grid, boxes)
    return sheet.wire(context, kind, points, one, two)


def led(scene, obj, end, to):
    """The points in 3D of a cable whose end goes elsewhere. to: (part or None, side, ...)"""
    points = sheet.route(obj)[0]
    if to[0] is None:           # it comes off a little way before its part
        long_ = sheet.routes.lengths(points)[-1]
        back = points[::-1] if end == 0 else points
        way = back[-2] - back[-1]
        goal = back[-1] + way / max(np.linalg.norm(way), 1e-9) * min(0.15 * long_, 0.5 * np.linalg.norm(way))
    elif sheet.is_tube(to[0]):
        line = _inside(to[0])
        goal = line[len(line) // 2]
    else:
        rows = sheet.spots(to[0], to[1], 'TOP', sheet.route(obj)[2])
        goal = min((p for p, _w in rows), key=lambda p: float(np.linalg.norm(p - points[-end])))
    return sheet.routes.carry_end(points, end, goal, [0, 1], scene.flow_net.sheet_grid if scene.flow_net.sheet_lock else 0.0)


def forget():
    _now.update(key=None, spots={}, ways={}, stubs=[], dots=[], pairs=[])
