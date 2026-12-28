# SPDX-License-Identifier: GPL-3.0-or-later
"""Joins things on the breadboard without a hand on the mouse: finds empty holes, adds jumper wires and leads.

A pin is (object, number of its leg). The node view and the API use this. Nothing here needs a window.
"""
import math

import bpy

from . import bench, bench_make, boards

SPARE = 'GREEN', 'YELLOW', 'BLUE', 'ORANGE', 'PURPLE', 'WHITE'
GROUND, PLUS = {'GND', 'G', '-'}, {'5V', '3V3', 'VIN', '+', '3V'}


class NoRoom(ValueError):
    pass


class Bench:
    """What is on the bench of a scene now. It is read again after every change."""

    def __init__(self, scene):
        self.scene = scene
        self.look()

    def look(self):
        from .bench_view import Room
        self.found = bench.items(self.scene)
        self.room = Room(self.found)
        self.layout, up = self.room.layout, {}

        def root(net):
            up.setdefault(net, net)
            while up[net] != net:
                up[net] = net = up[up[net]]
            return net

        self.root, self.pins = root, {}
        for obj in self.found:
            legs = [self.layout.net(x, y) for x, y, _side, _label in bench.legs(obj)]
            if obj.flow_bench.kind == 'WIRE':
                up[root(legs[0])] = root(legs[1])
            for one, two in inside(obj):
                up[root(legs[one])] = root(legs[two])
            for k, net in enumerate(legs):
                root(net)
                if obj.flow_part.role != 'NONE':
                    self.pins.setdefault(net, []).append((obj, k))

    def spot(self, pin):
        obj, k = pin
        return bench.legs(obj)[k][:2]

    def group(self, pin):
        """Everything that is joined with a pin, through strips and jumper wires."""
        return self.root(self.layout.net(*self.spot(pin)))

    def groups(self):
        """{group: [pins]}, without the jumper wires."""
        out = {}
        for net, pins in self.pins.items():
            for obj, k in pins:
                if obj.flow_bench.kind != 'WIRE':
                    out.setdefault(self.root(net), []).append((obj, k))
        return out

    def joined(self, a, b):
        return self.group(a) == self.group(b)

    def free(self, group, near, plug=True):
        """The empty hole of a group that is closest to a place. plug: sockets of boards and batteries count too."""
        holes = []
        for net in self.pins:
            if self.root(net) == group:
                holes += [h for h in self.layout.holes(net) if self.room.empty(*h) and (plug or self.layout.on_board(*h))]
        if not holes:
            return None
        return min(holes, key=lambda h: (self.hidden(*h), math.dist(h, near), h))

    def hidden(self, x, y):
        """Whether a part lies over a hole."""
        from .bench_view import rect
        for obj in self.found:
            b = obj.flow_bench
            if b.kind in {'BOARD', 'WIRE'} or bench.KINDS[b.kind].reach:
                continue
            x0, y0, x1, y1 = rect(b)
            if x0 - 0.2 < x < x1 + 0.2 and y0 - 0.2 < y < y1 + 0.2:
                return True
        return False

    def strip(self, near):
        """An empty strip close to a place: the hole of it that is closest."""
        best = None
        for name, bx, by in self.layout.boards:
            for x in range(bench.COLUMNS):
                for rows in (bench.LEFT_ROWS, bench.RIGHT_ROWS):
                    net = self.layout.net(bx + x, by + rows[0])
                    if net[0] != name or net in self.pins:
                        continue
                    holes = [(bx + x, by + y) for y in rows if not self.hidden(bx + x, by + y)]
                    if len(holes) < 2:
                        continue
                    hole = min(holes, key=lambda h: math.dist(h, near))
                    score = math.dist(hole, near)
                    if best is None or score < best[0]:
                        best = score, hole
        return best[1] if best else None

    # ---- changes

    def add(self, kind, x, y, x2=None, y2=None, **more):
        made = bench_make.add(self.scene, kind, x, y, x2, y2, **more)
        bpy.context.view_layer.update()
        self.look()
        return made

    def ensure_board(self):
        if not self.layout.boards:
            self.another()

    def another(self):
        """One more breadboard, where nothing else lies."""
        from .bench_view import ghost
        ys = [0] + [k * 24 * s for k in range(1, 9) for s in (1, -1)]
        for x in (0, 70, -70):
            for y in ys:
                if self.room.fits(ghost('BOARD', x, y)):
                    return self.add('BOARD', x, y)
        raise NoRoom("There is no place left for another breadboard")

    def usable_strip(self, near):
        self.ensure_board()
        hole = self.strip(near)
        if hole is None:
            self.another()
            hole = self.strip(near)
        return hole

    def tint(self, group):
        for obj, k in self.groups().get(group, ()):
            label = bench.legs(obj)[k][3].partition('.')[0]
            if obj.flow_part.role in {'MCU', 'GENERATOR', 'BATTERY'}:
                if label in GROUND:
                    return 'BLACK'
                if label in PLUS:
                    return 'RED'
        return SPARE[sum(o.flow_bench.kind == 'WIRE' for o in self.found) % 6]

    def hole_for(self, pin, near, plug=True):
        """An empty hole that leads to a pin. Makes one where all are taken."""
        hole = self.free(self.group(pin), near, plug)
        if hole:
            return hole
        group, here = self.group(pin), self.spot(pin)
        if self.free(group, here):      # only sockets off the breadboard are free, so go to a strip from there
            start = self.free(group, here)
            end, tint = self.usable_strip(start), self.tint(group)
            self.add('WIRE', *start, *end, tint=tint)
        else:       # let a wire end in a strip of its own, and lead from there to where it was
            wire, k = next(((o, k) for net, pins in self.pins.items() if self.root(net) == group
                            for o, k in pins if o.flow_bench.kind == 'WIRE'), (None, 0))
            if wire is None:
                raise NoRoom(f"All holes around {pin[0].name} are taken")
            old, end = self.spot((wire, k)), self.usable_strip(here)
            put(wire, k, *end)
            self.look()
            near_end = min((h for h in self.layout.holes(self.layout.net(*end)) if self.room.empty(*h)),
                           key=lambda h: math.dist(h, old))
            self.add('WIRE', *old, *near_end, tint=wire.flow_bench.tint)
        hole = self.free(self.group(pin), near, plug)
        if hole is None:
            raise NoRoom(f"No empty hole leads to {pin[0].name}")
        return hole

    def rail(self, pin):
        """Take ground and supply pins to a long line of the breadboard first, as many things need them."""
        obj, k = pin
        label, group = bench.legs(obj)[k][3].partition('.')[0], self.group(pin)
        if obj.flow_part.role not in {'MCU', 'GENERATOR', 'BATTERY'} or label not in GROUND | PLUS:
            return
        if any(net[1:2] == ('RAIL',) and self.root(net) == group for net in self.pins):
            return
        self.ensure_board()
        sign, here = '-' if label in GROUND else '+', self.spot(pin)
        rows = [(name, 'RAIL', y) for name, _x, _y in self.layout.boards for y, s in bench.RAILS.items() if s == sign]
        rows = [net for net in rows if net not in self.pins]
        if not rows:
            return
        holes = [h for net in rows for h in self.layout.holes(net)]
        start = self.hole_for(pin, here)
        self.add('WIRE', *start, *min(holes, key=lambda h: (math.dist(h, start), h)), tint='BLACK' if sign == '-' else 'RED')

    def join(self, a, b):
        """Lead current between two pins. Returns the new wire, or None where they are joined already."""
        if self.joined(a, b):
            return None
        for pin in (a, b):
            self.rail(pin)
        if self.joined(a, b):
            return None
        start = self.hole_for(a, self.spot(b))
        end = self.hole_for(b, start)
        start = self.free(self.group(a), end) or start
        tints = [self.tint(self.group(p)) for p in (a, b)]
        tint = next((t for t in tints if t in {'RED', 'BLACK'}), tints[0])
        return self.add('WIRE', *start, *end, tint=tint)

    def lead(self, pin, target, side='AUTO'):
        """A wire from a pin to a part in the Network."""
        from . import leads
        if not leads.fits(target):
            raise ValueError(f"{target.name} is no electric part of the Network")
        want = leads.end_of(target, side)
        for obj, _k in self.groups().get(self.group(pin), ()):
            if obj.flow_bench.kind == 'TERMINAL' and leads.goes_to(obj) == target \
                    and leads.end_of(target, obj.flow_bench.out_side) == want:
                return obj
        hole = self.hole_for(pin, self.spot(pin), False)
        made = self.add('TERMINAL', *hole, tint=self.tint(self.group(pin)), name=f"To {target.name}")
        made.flow_bench.out, made.flow_bench.out_side = target, side if side in {'IN', 'OUT', 'COIL'} else 'AUTO'
        if target.flow_part.role == 'PUMP':
            target.flow_part.powered = True
        return made

    def part(self, a, b):
        """Take away the jumper wire that joins two pins, the last one on the way to b. Returns whether there was one."""
        start, goal = (self.layout.net(*self.spot(p)) for p in (a, b))
        near = {}
        for obj in self.found:
            for legs in inside(obj):
                one, two = (self.layout.net(*self.spot((obj, k))) for k in legs)
                near.setdefault(one, []).append((two, None))
                near.setdefault(two, []).append((one, None))
            if obj.flow_bench.kind == 'WIRE':
                one, two = (self.layout.net(*leg[:2]) for leg in bench.legs(obj))
                near.setdefault(one, []).append((two, obj))
                near.setdefault(two, []).append((one, obj))
        came, todo = {start: (None, None)}, [start]
        for net in todo:
            for other, wire in near.get(net, ()):
                if other not in came:
                    came[other] = net, wire
                    todo.append(other)
        at, wire = goal, None
        while at in came and wire is None and at != start:
            at, wire = came[at]
        if wire is None:
            return False
        self.remove([wire])
        if self.joined(a, b):       # another way around
            return self.part(a, b)
        self.tidy([goal])
        return True

    def remove(self, objs):
        """Take things off the bench, with the wires that then lead nowhere."""
        nets = [self.layout.net(*leg[:2]) for o in objs for leg in bench.legs(o)]
        bench_make.remove(objs)
        self.look()
        self.tidy(nets)

    def tidy(self, nets):
        """Remove wires that end alone in one of these strips."""
        while nets:
            net = nets.pop()
            pins = self.pins.get(net, ())
            if len(pins) == 1 and pins[0][0].flow_bench.kind == 'WIRE':
                wire, k = pins[0]
                nets.append(self.layout.net(*self.spot((wire, 1 - k))))
                bench_make.remove([wire])
                self.look()

    # ---- putting parts down

    def place(self, kind, board='UNO', name=None, **settings):
        """Put something where each of its legs has a strip of its own."""
        from .bench_view import ghost, loose, rect
        if kind == 'BOARD':
            return self.another() if self.layout.boards or self.found else self.add('BOARD', 0, 0, name=name)
        if loose(kind, board):
            return self.add(kind, *self._beside(kind, board), board=board, name=name, **settings)
        if kind != 'CONTROLLER':
            self.ensure_board()
        elif not self.layout.boards:
            self.another()
        info = bench.KINDS[kind]
        for _again in range(2):
            bodies = []
            for obj in self.found:
                b = obj.flow_bench
                if b.kind not in {'BOARD', 'WIRE'}:
                    if bench.KINDS[b.kind].reach:
                        bodies.append((min(b.x, b.x2), min(b.y, b.y2) - 0.5, max(b.x, b.x2), max(b.y, b.y2) + 0.5))
                    else:
                        bodies.append(rect(b))
            probe = bench.legs_of(kind, ghost(kind, 0, 0, info.reach, 0, 0, board))
            rows = sorted({y for _x, y, _s, _l in probe})
            tall = kind == 'CONTROLLER' or len(rows) > 1
            for _name, bx, by in self.layout.boards:
                ys = [y for y in range(3, 8) if y + rows[-1] >= 10] if tall else (12, 5)
                ys = [7] if kind in {'BUTTON', 'RELAY'} else ys
                for x in range(1, bench.COLUMNS - 1):
                    for y in ys:
                        spot = ghost(kind, bx + x, by + y, bx + x + info.reach, by + y, 0, board)
                        legs = bench.legs_of(kind, spot)
                        nets = [self.layout.net(*leg[:2]) for leg in legs]
                        sides = {}
                        if any(n[0] == '' or n in self.pins for n in nets) or any(
                                sides.setdefault(n, leg[2]) != leg[2] for n, leg in zip(nets, legs)) or not self.room.fits(spot):
                            continue
                        x0, y0, x1, y1 = (spot.x, spot.y - 0.5, spot.x2, spot.y + 0.5) if info.reach else rect(spot)
                        if any(x0 < b[2] + 1.2 and b[0] < x1 + 1.2 and y0 < b[3] and b[1] < y1 for b in bodies):
                            continue
                        return self.add(kind, spot.x, spot.y, spot.x2, spot.y2, board=board, name=name, **settings)
            self.another()
        raise NoRoom(f"There is no room for {name or info.label}")

    def _beside(self, kind, board):
        """A place next to the breadboards for what does not go into one."""
        from .bench_view import bounds, ghost, rect
        x0, y0, x1, y1 = bounds(kind, board)
        plates = [rect(o.flow_bench) for o in self.found if o.flow_bench.kind == 'BOARD'] or [(-1.2, -1.3, 63.2, 18.3)]
        left, low, right, high = min(b[0] for b in plates), min(b[1] for b in plates), max(b[2] for b in plates), max(b[3] for b in plates)
        if kind == 'CONTROLLER':
            tries = [(left - 3 - x1, low - y0), (left - 3 - x1, high + 4 - y0), (left - 3 - x1, low - 4 - y1)]
        else:
            tries = []
        for k in range(12):     # above and below, one beside the other
            tries += [(left + 6 - x0 + 16 * k, high + 3 - y0), (left + 6 - x0 + 16 * k, low - 3 - y1)]
        for x, y in tries:
            spot = ghost(kind, math.floor(x), math.floor(y), board=board)
            if self.room.fits(spot):
                return spot.x, spot.y
        raise NoRoom("There is no room beside the breadboard")


def put(obj, end, x, y):
    b = obj.flow_bench
    if end == 0:
        b.x, b.y = x, y
    else:
        b.x2, b.y2 = x, y


def inside(obj):
    """Pairs of legs that a part joins by itself: the ground pins of a board, or both feet on a side of a button."""
    b = obj.flow_bench
    if b.kind == 'CONTROLLER':
        first, out = {}, []
        for k, p in enumerate(boards.BOARDS[b.board].pins):
            if p.rail and first.setdefault(p.rail, k) != k:
                out.append((first[p.rail], k))
        return out
    return ((0, 1), (2, 3)) if b.kind == 'BUTTON' else ()


def leg_names(kind, board='UNO'):
    """A name of its own for every leg, such as "+" or "13"."""
    labels = [p.label for p in boards.BOARDS[board].pins] if kind == 'CONTROLLER' else [leg.label for leg in bench.KINDS[kind].legs]
    if labels == ["Leg", "Leg"]:
        return ["1", "2"]
    out = []
    for label in labels:
        name, k = label, 2
        while name in out:
            name, k = f"{label}.{k}", k + 1
        out.append(name)
    return out


def leg(obj, name):
    """The number of a leg by its name. The print on a board counts in any case."""
    names = leg_names(obj.flow_bench.kind, obj.flow_bench.board)
    want = str(name).strip().upper()
    for k, own in enumerate(names):
        if own.upper() == want:
            return k
    found = boards.find(obj.flow_bench.board, want) if obj.flow_bench.kind == 'CONTROLLER' else None
    if found is not None:
        return found
    raise ValueError(f"{obj.name} has no leg {name}. It has {', '.join(names)}")
