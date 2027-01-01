# SPDX-License-Identifier: GPL-3.0-or-later
"""Network solver. Pure numpy, SI units, no bpy.

One solver covers electricity (volts, amps) and fluids (pascals, m3/s). Nodes
hold a potential, branches carry a flow, and each branch has a rule
drop = h(flow). The method is the global gradient algorithm that water network
programs such as EPANET use: Newton steps on flows and potentials together, so
flow is conserved at every node.
"""
import math

import numpy as np

from . import core

GRAVITY = 9.80665
WALL = {'ELECTRIC': 1e9, 'FLUID': 1e13}     # resistance of a blocked branch
TINY = {'ELECTRIC': 2e-6, 'FLUID': 1e-12}     # flow that is as good as none, once settled
FLOOR = {'ELECTRIC': 1e-9, 'FLUID': 1e3}    # smallest slope used in a step
ROW = ('i', 'j', 'a', 'b', 'offset', 'most', 'least', 'gain')       # the numbers of a branch
WIDE = len(ROW)


def pipe_drop(q, length, dia, rough, density, viscosity):
    """Darcy-Weisbach pressure drop. Friction after Colebrook when turbulent."""
    area = math.pi * dia ** 2 / 4
    size = np.abs(q)
    re = np.maximum(density * size / area * dia / viscosity, 1e-12)
    laminar = 128 * viscosity * length / (math.pi * dia ** 4) * size
    ret = np.maximum(re, 4000.0)
    x = -2 * np.log10(rough / (3.7 * dia) + 5.74 / ret ** 0.9)      # 1 / sqrt(f) after Swamee and Jain, a close start
    for _ in range(3):
        x = -2 * np.log10(rough / (3.7 * dia) + 2.51 * x / ret)
    turbulent = x ** -2 * length / dia * density / 2 * (size / area) ** 2
    # Between Re 2000 and 4000 real flow is erratic, so blend smoothly.
    mix = np.clip((re - 2000) / 2000, 0, 1)
    return np.sign(q) * ((1 - mix) * laminar + mix * turbulent)


def _gather(places, values, count):
    """Sums of complex values that go to the same place."""
    return np.bincount(places, values.real, count) + 1j * np.bincount(places, values.imag, count)


_loose = {}


def _pinned(i, j, known):
    """The known nodes, plus one in each group that nothing holds, since such a group floats.

    The same wiring comes back at every step, so the answers are kept.
    """
    key = (i.tobytes(), j.tobytes(), known.tobytes())
    if key in _loose:
        return _loose[key]
    group = np.arange(len(known))
    while True:
        low = np.minimum(group[i], group[j])
        new = group.copy()
        np.minimum.at(new, i, low)
        np.minimum.at(new, j, low)
        if (new == group).all():
            break
        group = new
    known = known.copy()
    for g in np.unique(group):
        if not known[group == g].any():
            known[g] = True
    if len(_loose) > 100:
        _loose.clear()
    _loose[key] = known
    return known


def islands(i, j, known):
    """A number for every node, the same for nodes that are joined without going through one of known potential."""
    inside = ~known[i] & ~known[j]
    a, b, group = i[inside], j[inside], np.arange(len(known))
    while True:
        low = np.minimum(group[a], group[b])
        new = group.copy()
        np.minimum.at(new, a, low)
        np.minimum.at(new, b, low)
        new = new[new]
        if (new == group).all():
            break
        group = new
    return group


_split = {}


def _blocks(i, j, known):
    """(block, place in it) of every free node, how many blocks there are and how large they are.

    Circuits that meet only at nodes of known potential, such as ground, don't need each other. Each block holds one
    or more of them, so that many small circuits cost little more than one. Known nodes get block -1.
    """
    key = (i.tobytes(), j.tobytes(), known.tobytes())
    if key in _split:
        return _split[key]
    group = islands(i, j, known)
    free = np.nonzero(~known)[0]
    names, sizes = np.unique(group[free], return_counts=True)
    size = int(sizes.max()) if len(sizes) else 0
    block, place, room = np.full(len(known), -1), np.zeros(len(known), int), []
    for k in np.argsort(-sizes, kind='stable'):
        at = next((n for n, used in enumerate(room) if used + sizes[k] <= size), len(room))
        if at == len(room):
            room.append(0)
        nodes = free[group[free] == names[k]]
        block[nodes], place[nodes] = at, room[at] + np.arange(len(nodes))
        room[at] += len(nodes)
    if len(_split) > 100:
        _split.clear()
    _split[key] = block, place, len(room), size
    return _split[key]


class Network:
    def __init__(self, domain, density=998.0, viscosity=1e-3, within=None):
        """within: (first node, first branch, all nodes, all branches) for one circuit of a larger network. It keeps the numbers
        that its nodes and branches have there, and its solutions are as long as those of the whole, with 0 for the rest."""
        self.domain = domain
        self.within = within
        self.start, self.skipped = (within[0] - 1, within[1]) if within else (0, 0)     # the ground is in every circuit
        self.density, self.viscosity = density, viscosity
        self.fixed = []         # potential, or None where it is solved
        self.flat = []          # eight numbers of each branch, see ROW
        self.pipe = []          # (branch, length, diameter, roughness)
        self.turn = {}          # branch: complex impedance
        self.q = None
        self.ok = True
        self.alternating = set()    # nodes whose potential is a sine, solved as complex RMS

    def node(self, fixed=None):
        self.fixed.append(fixed)
        return len(self.fixed) - 1 + self.start if len(self.fixed) > 1 else 0

    def size(self):
        """The number that the next node gets."""
        return len(self.fixed) + self.start

    def branch(self, i, j, a=0.0, b=0.0, offset=0.0, pipe=None, most=np.inf, least=-np.inf,
               z=0j, gain=1.0):
        """drop = offset + a q + b q|q| + pipe friction, for flow from i to j.

        Flow outside least..most meets a very high resistance. z adds a complex impedance
        between alternating nodes. With a gain the branch acts like a transformer: it takes
        gain times the flow from i, and feels gain times the potential there.
        """
        k = len(self.flat) // WIDE + self.skipped
        self.flat += (i, j, a, b, offset, most, least, gain)
        if pipe:
            self.pipe.append((k, *pipe))
        if z:
            self.turn[k] = z
        return k

    @staticmethod
    def row(i, j, a=0.0):
        """The numbers of a plain resistance, for those who lay out many at once."""
        return i, j, a, 0.0, 0.0, np.inf, -np.inf, 1.0

    def count(self):
        """The number that the next branch gets."""
        return len(self.flat) // WIDE + self.skipped

    def since(self, branch):
        """The numbers of the branches from that one on."""
        return self.flat[(branch - self.skipped) * WIDE:]

    def change(self, branch, **values):
        """Set some of the numbers of a branch anew."""
        for key, value in values.items():
            self.flat[(branch - self.skipped) * WIDE + ROW.index(key)] = value

    def leads_to(self, node, since=0):
        """Whether a branch from that one on touches a node."""
        since = (since - self.skipped) * WIDE
        return node in self.flat[since::WIDE] or node in self.flat[since + 1::WIDE]

    def _compile(self):
        self._take(np.array(self.flat, float).reshape(-1, WIDE), np.array(self.pipe, float).reshape(-1, 4))

    def _take(self, table, pipes):
        self.table = table
        self.i, self.j = table[:, 0].astype(np.int64), table[:, 1].astype(np.int64)
        self.a, self.b, self.offset, self.most, self.least, self.gain = table[:, 2:].T
        self.pipes, self.each = pipes[:, 0].astype(np.int32), np.ascontiguousarray(pipes[:, 1:])
        self.pl, self.pd, self.pr = self.each.T

    def friction(self, q):
        """Drop from resistance only, without pumps, batteries or limits."""
        h = self.a * q + self.b * q * np.abs(q)
        if len(self.pipes):
            h[self.pipes] += pipe_drop(q[self.pipes], self.pl, self.pd, self.pr,
                                       self.density, self.viscosity)
        return h

    def facing(self, head, q, skip=()):
        """How much the potential of each node gives way for each unit of flow that is drawn there, around a solution.

        This is the Thevenin resistance. skip: branches that only hold back for a moment, such as capacitors.
        Nodes that alternate get nan, and nodes that nothing holds get inf."""
        n, out = len(self.fixed), np.zeros(len(self.fixed))
        if self.count():
            off = np.zeros(self.count(), np.uint8)
            off[list(skip)] = 1
            fast = core.facing(self.domain == 'FLUID', self.table, (self.pipes, self.each), self.density, self.viscosity,
                               np.array([f is not None for f in self.fixed], np.uint8), np.ascontiguousarray(head, float), np.ascontiguousarray(q, float), off)
            if fast is not None:
                fast[sorted(self.alternating)] = np.nan
                return fast
        d = np.abs(q) * 1e-4 + 1e-7
        h = self._drop(q)
        d = np.where(self.gain * head[self.i] - head[self.j] >= h, d, -d)
        w = 1 / np.maximum((self._drop(q + d) - h) / d, FLOOR[self.domain])
        w[list(skip)] = 0.0
        free = np.array([k for k, f in enumerate(self.fixed) if f is None], int)
        mat = np.zeros((n, n))
        for at, to, value in ((self.i, self.i, w * self.gain ** 2), (self.j, self.j, w), (self.i, self.j, -w * self.gain), (self.j, self.i, -w * self.gain)):
            np.add.at(mat, (at, to), value)
        if len(free):
            mat = mat[np.ix_(free, free)]
            mat[np.arange(len(free)), np.arange(len(free))] += 1e-9
            out[free] = np.diag(np.linalg.inv(mat))
        out[out > 1e7] = np.inf
        out[sorted(self.alternating)] = np.nan
        return out

    def _drop(self, q):
        wall = WALL[self.domain]
        return (self.friction(q) + self.offset
                + wall * (np.maximum(q - self.most, 0) + np.minimum(q - self.least, 0)))

    def solve(self):
        """Return potentials and flows. self.ok says whether it settled.

        Alternating nodes and branches come out as RMS values. A flow's sign is then the way
        that its power goes, and self.wave_head and self.wave_q hold the complex values.
        """
        self._compile()
        if self.within:
            return self._solve_within()
        if self.alternating:
            return self._solve_both()
        return self._newton()

    def _solve_within(self):
        """Solve with numbers of its own, then put what comes out where it belongs in the whole."""
        start, skipped, nodes, branches = self.start, self.skipped, *self.within[2:]
        if start:
            for ends in (0, 1):
                self.table[:, ends] -= start * (self.table[:, ends] > 0)
            self._take(self.table, np.zeros((0, 4)))
        own = Network(self.domain, self.density, self.viscosity)
        own.fixed, own.turn = self.fixed, {k - skipped: z for k, z in self.turn.items()}
        own.alternating = {n - start for n in self.alternating}
        own._take(self.table, np.zeros((0, 4)))
        many = len(self.table)
        if self.q is not None and len(self.q) == branches:
            own.q = self.q[skipped:skipped + many]
        found = own._solve_both() if own.alternating else own._newton()
        self.ok = own.ok
        waves = (own.wave_head, own.wave_q) if own.alternating else ()
        out = []
        for row, room in zip((*found, *waves), (nodes, branches) * 2):
            whole = np.zeros(room, row.dtype)
            if len(out) % 2 == 0:       # potentials, without the ground
                whole[start + 1:start + len(row)] = row[1:]
            else:
                whole[skipped:skipped + many] = row
            out.append(whole)
        if waves:
            self.wave_head, self.wave_q = out[2:]
        self.q = out[1]
        return out[0], out[1]

    def _solve_both(self):
        """Steady and alternating parts of the network never share a node, so solve each alone."""
        nodes = sorted(self.alternating)
        waves = np.zeros(len(self.fixed), bool)
        waves[nodes] = True
        swing = waves[self.i] | waves[self.j]
        steady = Network(self.domain, self.density, self.viscosity)
        steady.fixed = self.fixed
        steady._take(self.table[~swing], np.zeros((0, 4)))
        q = np.zeros(len(swing))
        if self.q is not None and len(self.q) == len(q):
            steady.q = np.asarray(self.q)[~swing]
        head, q[~swing] = steady._newton()
        volts, amps = self._phasors(np.nonzero(swing)[0])
        self.wave_head, self.wave_q = head.astype(complex), q.astype(complex)
        self.wave_head[nodes], self.wave_q[swing] = volts[nodes], amps
        head = head.copy()
        head[nodes] = np.abs(volts[nodes])
        i, j = self.i[swing], self.j[swing]
        way = ((volts[i] + volts[j]) * np.conj(amps)).real
        q[swing] = np.abs(amps) * np.where(way < -1e-9, -1, 1)
        self.ok = steady.ok and self.ok
        self.q = q
        return head, q

    def _phasors(self, rows):
        # Only the nodes in use, with the return path as the first
        nodes, places = np.unique(np.concatenate(([0], self.i[rows], self.j[rows])), return_inverse=True)
        n, i, j = len(nodes), places[1:len(rows) + 1], places[len(rows) + 1:]
        most, offset = self.most[rows], self.offset[rows]
        own = self.a[rows] + np.array([self.turn.get(k, 0) for k in rows.tolist()], complex)
        own = np.where(np.abs(own) < 1e-9, 1e-9, own)
        offset = np.where(most <= 0, 0.0, offset)   # a source that is off
        more = np.where(most <= 0, 1e9, 0.0)        # resistance that holds a source to its limit
        self.ok = False
        for _ in range(60):
            y = 1 / (own + more)
            mat = _gather(np.concatenate((i, j, i, j)) * n + np.concatenate((i, j, j, i)),
                          np.concatenate((y, y, -y, -y)), n * n).reshape(n, n)
            mat[np.arange(n), np.arange(n)] += 1e-9
            rhs = _gather(i, y * offset, n) - _gather(j, y * offset, n)
            mat[0], rhs[0] = 0, 0       # node 0 is the return path
            mat[0, 0] = 1
            volts = np.linalg.solve(mat, rhs)
            amps = y * (volts[i] - volts[j] - offset)
            held = np.isfinite(most) & (most > 0)
            size = np.abs(amps)
            over = held & ((size > most * (1 + 1e-6)) | (more > 0) & (size < most * (1 - 1e-6)))
            if not over.any():
                self.ok = True
                break
            # Reckon the resistance that would bring the flow to its limit.
            total = np.abs(offset[over]) / np.maximum(size[over], 1e-12)
            more[over] = np.maximum(more[over] + total * (size[over] / most[over] - 1), 0)
        out = np.zeros(len(self.fixed), complex)
        out[nodes] = volts
        return out, amps

    def _newton(self):
        n, m = len(self.fixed), len(self.table)
        head = np.array([0.0 if f is None else f for f in self.fixed])
        known = np.array([f is not None for f in self.fixed], bool)
        if m == 0:
            self.ok, self.seep = True, np.zeros(0)
            return head, np.zeros(0)
        scale = 1e-3 if self.domain == 'FLUID' else 1.0
        q = np.array(self.q, float) if self.q is not None and len(self.q) == m else np.full(m, scale)
        fast = core.newton(self.domain == 'FLUID', self.table, (self.pipes, self.each), self.density, self.viscosity, known.view(np.uint8), head, q)
        if fast is not None:
            self.ok, self.seep = fast
            self.q = q
            return head, q
        known = _pinned(self.i, self.j, known)
        free = np.nonzero(~known)[0]
        # Only the free rows are needed. Each branch adds to four places of its block, or of the last row and column, which are left out.
        block, place, count, size = _blocks(self.i, self.j, known)
        wide = size + 1
        a, b = np.where(known[self.i], size, place[self.i]), np.where(known[self.j], size, place[self.j])
        at = np.maximum(block[self.i], block[self.j])
        at = np.maximum(at, 0) * wide * wide
        spots = np.concatenate((at + a * wide + a, at + b * wide + b, at + a * wide + b, at + b * wide + a))
        rows, columns = block[free], place[free]
        filled = np.zeros((count, size))
        filled[rows, columns] = 1
        spare_block, spare = np.nonzero(filled == 0)       # places of a block that no node uses
        right = np.zeros((count, size, 1))
        fixed = np.where(known, head, 0.0)
        q = np.clip(q, self.least, self.most)
        floor = FLOOR[self.domain]
        best = np.inf
        self.ok = False
        for step in range(300):
            h = self._drop(q)
            d = np.abs(q) * 1e-4 + scale * 1e-7
            if self.domain == 'ELECTRIC':
                # Diodes and limits have sharp corners. Take the slope on the side that the
                # last potentials push toward, or a step can get stuck in the corner.
                d = np.where(self.gain * head[self.i] - head[self.j] >= h, d, -d)
                slope = np.maximum((self._drop(q + d) - h) / d, floor)
            else:
                slope = np.maximum((self._drop(q + d) - self._drop(q - d)) / (2 * d), floor)
            w = 1 / slope
            rest = q - w * h
            across = w * self.gain
            mat = np.bincount(spots, np.concatenate((across * self.gain, w, -across, -across)),
                              max(count, 1) * wide * wide).reshape(-1, wide, wide)[:, :-1, :-1]
            # Branches to nodes of known potential go to the right side of the equations.
            rhs = np.bincount(self.i, across * fixed[self.j] - rest * self.gain, n) \
                + np.bincount(self.j, across * fixed[self.i] + rest, n)
            if len(free):
                mat[spare_block, spare, spare] = 1
                right[rows, columns, 0] = rhs[free]
                head[free] = np.linalg.solve(mat, right)[rows, columns, 0]
            target = rest + w * (self.gain * head[self.i] - head[self.j])
            change = np.abs(target - q).sum()
            total = np.abs(target).sum()
            if change <= 1e-7 * total + scale * 1e-9 and (step > 1 or self.domain == 'FLUID') \
                    or step > 11 and change <= TINY[self.domain]:
                q = target
                self.ok = True
                break
            best = min(best, change)
            # Limits can make plain steps bounce; shorter steps settle that.
            damp = 1.0 if step < 15 else 0.6 if step < 60 else 0.3
            q = q + damp * (target - q)
        self.q = q
        self.seep = q - np.clip(q, self.least, self.most)     # through something closed, which is only there for the equations
        return head, q


def together(parts):
    """One network out of the circuits in it, given in order as (network, potentials, flows) of each. Returns the same for the whole."""
    nets = [net for net, _head, _q in parts]
    whole = Network(nets[0].domain, nets[0].density, nets[0].viscosity)
    whole.fixed = [0.0]
    for net in nets:
        whole.fixed += net.fixed[1:]
        whole.flat += net.flat
        whole.turn.update(net.turn)
        whole.alternating |= net.alternating
        whole.ok = whole.ok and net.ok
    head, q = sum(row[1] for row in parts), sum(row[2] for row in parts)
    if whole.alternating:
        whole.wave_head = sum(net.wave_head if net.alternating else at for net, at, _q in parts)
        whole.wave_q = sum(net.wave_q if net.alternating else now for net, _head, now in parts)
    whole.q = q
    whole._compile()
    return whole, head, q


def mix_step(volume_old, volume_new, conc, links, inflow, dt, keep=None):
    """One implicit step of dissolved chemicals through well-mixed cells.

    conc    (cells, chemicals)
    links   arrays (from, to, flow) with flow in m3/s of either sign
    inflow  (cells, chemicals), entering each cell from outside, conc times m3/s
    keep    (cells, chemicals), the share that stays behind when fluid leaves a cell
    """
    n = len(conc)
    src, dst, q = links
    back = q < 0
    src, dst, q = np.where(back, dst, src), np.where(back, src, dst), np.abs(q)
    out = np.bincount(src, q, n)
    came = np.bincount(dst, q, n)
    # Whatever is needed to balance the cell leaves to drains or spills.
    lost = np.maximum(came - (volume_new - volume_old) / dt - out, 0)
    rhs = (volume_old / dt)[:, None] * conc + inflow
    result = np.empty_like(conc)
    # Chemicals that are held back alike share one matrix.
    kinds, which = (np.zeros((n, 1)), np.zeros(conc.shape[1], int)) if keep is None else \
        np.unique(keep, axis=1, return_inverse=True)
    for k in range(kinds.shape[1]):
        go = 1 - kinds[:, k]
        mat = np.bincount(dst * n + src, -q * go[src], n * n).reshape(n, n).astype(float)
        mat[np.arange(n), np.arange(n)] += volume_new / dt + (out + lost) * go + 1e-15
        pick = which.ravel() == k
        result[:, pick] = np.linalg.solve(mat, rhs[:, pick])
    return np.maximum(result, 0)
