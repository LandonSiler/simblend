# SPDX-License-Identifier: GPL-3.0-or-later
"""Works out how a structure of beams, columns, slabs and walls carries its loads. Newtons, meters and radians. No bpy.

The usual method of building software (linear finite elements): every piece is a spring with six movements at each of its corners, all
springs are added up, and one solution of that system gives the movement of every point. Beams bend, stretch, twist and shear (Timoshenko).
Slabs and walls are rectangles with four corners (MITC4 for bending, Q4 with Wilson's modes in their plane).
The matrix is worked through in halves of halves of the structure (nested dissection), so it needs only NumPy, also the slow one that
Blender has on Windows.
"""
import math

import numpy as np

LINK = 1e5          # how much stiffer a joint is than what it joins
WEAK = 1e-8         # a direction with less than this share of its own stiffness left gets a closer look
FREE = 5e-13        # and with less than this it is free to move. Tall frames on narrow feet come down to 4e-12, rounding goes up to 1e-13
LEAF = 20           # so many nodes at most are worked off at once
G = 9.80665


def axes(along, up=None):
    """Three directions as rows: along the piece, its second and its third axis. up: about where the third one looks."""
    x = np.asarray(along, float)
    x = x / np.linalg.norm(x)
    up = np.array([0.0, 0.0, 1.0]) if up is None else np.asarray(up, float)
    if np.linalg.norm(np.cross(up, x)) < 1e-3 * np.linalg.norm(up):
        up = np.array([1.0, 0.0, 0.0]) if abs(x[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
    y = np.cross(up, x)
    y /= np.linalg.norm(y)
    return np.array([x, y, np.cross(x, y)])


def cross(r):
    """The matrix that turns a rotation into the movement of a point r away: u = rotation x r."""
    x, y, z = r
    return np.array([[0.0, z, -y], [-z, 0.0, x], [y, -x, 0.0]])


class Section:
    """What counts of the shape of a beam. y and z are its second and third axis; bending 'in z' moves it along z."""

    def __init__(self, area, iy, iz, j, shear_y=None, shear_z=None):
        self.area, self.iy, self.iz, self.j = area, iy, iz, j       # iy resists bending in z
        self.shear_y, self.shear_z = shear_y or area * 5 / 6, shear_z or area * 5 / 6


def beam_stiffness(L, E, Gm, s):
    """12 x 12: movements x y z, rotations x y z at both ends, in the axes of the beam."""
    k = np.zeros((12, 12))
    k[np.ix_((0, 6), (0, 6))] = E * s.area / L * np.array([[1, -1], [-1, 1]])
    k[np.ix_((3, 9), (3, 9))] = Gm * s.j / L * np.array([[1, -1], [-1, 1]])
    for inertia, shear, dofs, sign in ((s.iz, s.shear_y, (1, 5, 7, 11), 1), (s.iy, s.shear_z, (2, 4, 8, 10), -1)):
        phi = 12 * E * inertia / (Gm * shear * L * L)
        c = E * inertia / (L ** 3 * (1 + phi))
        l = sign * L
        k[np.ix_(dofs, dofs)] = c * np.array([
            [12, 6 * l, -12, 6 * l], [6 * l, (4 + phi) * L * L, -6 * l, (2 - phi) * L * L],
            [-12, -6 * l, 12, -6 * l], [6 * l, (2 - phi) * L * L, -6 * l, (4 + phi) * L * L]])
    return k


def beam_push(L, q):
    """What an even load q (N/m, in the axes of the beam) does to its ends."""
    x, y, z = q
    return np.array([x * L / 2, y * L / 2, z * L / 2, 0, -z * L * L / 12, y * L * L / 12,
                     x * L / 2, y * L / 2, z * L / 2, 0, z * L * L / 12, -y * L * L / 12])


def beam_tension(L, N, s):
    """The extra stiffness of a beam that is pulled with N. Pushed, it is negative, and that is how a column buckles."""
    k = np.zeros((12, 12))
    for dofs, sign in (((1, 5, 7, 11), 1), ((2, 4, 8, 10), -1)):
        l = sign * L
        k[np.ix_(dofs, dofs)] = N / (30 * L) * np.array([
            [36, 3 * l, -36, 3 * l], [3 * l, 4 * L * L, -3 * l, -L * L], [-36, -3 * l, 36, -3 * l], [3 * l, -L * L, -3 * l, 4 * L * L]])
    turn = N * (s.iy + s.iz) / s.area / L
    k[np.ix_((3, 9), (3, 9))] += turn * np.array([[1, -1], [-1, 1]])
    return k


def released(k, f, free):
    """The same beam with some of its end movements let go, as with a hinge."""
    keep = [d for d in range(12) if d not in free]
    inner = np.linalg.pinv(k[np.ix_(free, free)], rcond=1e-12)
    a = k[np.ix_(keep, free)] @ inner
    out, g = np.zeros((12, 12)), np.zeros(12)
    out[np.ix_(keep, keep)] = k[np.ix_(keep, keep)] - a @ k[np.ix_(free, keep)]
    g[keep] = f[keep] - a @ f[free]
    return out, g


CORNERS = np.array([(-1, -1), (1, -1), (1, 1), (-1, 1)], float)
GAUSS = [(a / math.sqrt(3), b / math.sqrt(3)) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]


def shape(r, s):
    return (1 + CORNERS[:, 0] * r) * (1 + CORNERS[:, 1] * s) / 4


def _slopes(r, s, a, b):
    return CORNERS[:, 0] * (1 + CORNERS[:, 1] * s) / 4 * 2 / a, CORNERS[:, 1] * (1 + CORNERS[:, 0] * r) / 4 * 2 / b


def _bending(r, s, a, b):
    """Curvatures from the 24 corner movements of a rectangle. Its own axes: x along a, y along b, z out of it."""
    dx, dy = _slopes(r, s, a, b)
    B = np.zeros((3, 24))
    B[0, 4::6], B[1, 3::6] = dx, -dy                # rotation about y tilts along x
    B[2, 4::6], B[2, 3::6] = dy, -dx
    return B


def _stretch(r, s, a, b):
    dx, dy = _slopes(r, s, a, b)
    B = np.zeros((3, 24))
    B[0, 0::6], B[1, 1::6], B[2, 0::6], B[2, 1::6] = dx, dy, dy, dx
    return B


def plate_law(E, nu):
    return E / (1 - nu * nu) * np.array([[1, nu, 0], [nu, 1, 0], [0, 0, (1 - nu) / 2]])


def shell_stiffness(a, b, t, E, nu, bend=1.0):
    """24 x 24 for a rectangle a x b x t. bend: share of the bending stiffness that is left, as in cracked concrete."""
    D, k, spot = plate_law(E, nu), np.zeros((24, 24)), a * b / 4
    inner, across = np.zeros((4, 4)), np.zeros((4, 24))
    for r, s in GAUSS:
        B, M = _bending(r, s, a, b), _stretch(r, s, a, b)
        k += (B.T @ D @ B * t ** 3 / 12 * bend + M.T @ D @ M * t) * spot
        W = np.zeros((3, 4))        # Wilson's extra modes, so that a wall can bend in its plane
        W[0, 0], W[1, 1], W[2, 2], W[2, 3] = -2 * r * 2 / a, -2 * s * 2 / b, -2 * r * 2 / a, -2 * s * 2 / b
        full = np.zeros((3, 4))
        full[0, 0], full[2, 2] = W[0, 0], W[2, 2]                   # u = (1 - r2) a0 + (1 - s2) a3, v = (1 - r2) a2 + (1 - s2) a1
        full[1, 1], full[2, 3] = W[1, 1], W[2, 3]
        inner += full.T @ D @ full * t * spot
        across += full.T @ D @ M * t * spot
    k -= across.T @ np.linalg.solve(inner, across)
    # MITC4: shear is taken at the middles of the edges, so that thin slabs don't lock
    Gs = E / (2 * (1 + nu)) * t * 5 / 6 * bend
    edge = {}
    for name, r, s in (('A', 0, 1), ('C', 0, -1), ('B', -1, 0), ('D', 1, 0)):
        n, (dx, dy) = shape(r, s), _slopes(r, s, a, b)
        row = np.zeros(24)
        if name in 'AC':
            row[2::6], row[4::6] = dx, n            # w,x + rotation about y
        else:
            row[2::6], row[3::6] = dy, -n
        edge[name] = row
    for r, s in GAUSS:
        for row in ((1 + s) / 2 * edge['A'] + (1 - s) / 2 * edge['C'], (1 - r) / 2 * edge['B'] + (1 + r) / 2 * edge['D']):
            k += np.outer(row, row) * Gs * spot
    # Turning in the plane is tied to the turning of the plane itself (Hughes and Brezzi)
    n, (dx, dy) = shape(0, 0), _slopes(0, 0, a, b)
    for r, s in GAUSS:
        n, (dx, dy) = shape(r, s), _slopes(r, s, a, b)
        row = np.zeros(24)
        row[5::6], row[1::6], row[0::6] = n, -dx / 2, dy / 2
        k += np.outer(row, row) * E / (2 * (1 + nu)) * t * 0.05 * spot
    return (k + k.T) / 2


def _fast():
    try:
        return bool(np.show_config(mode='dicts')['Build Dependencies']['blas'].get('found'))
    except (KeyError, TypeError, AttributeError):
        return True


FAST = _fast()      # False where NumPy comes without a library for matrices, as in Blender for Windows


def _times(A, B):
    """A @ B.T, the quicker way."""
    return A @ B.T if FAST else np.einsum('ik,jk->ij', A, B)


def finish(steps):
    """Run something that works in short steps to its end, and give back what it returns."""
    while True:
        try:
            next(steps)
        except StopIteration as end:
            return end.value


class Frame:
    """A structure. Add nodes, beams, shells, joints, supports and loads, then solve()."""

    def __init__(self):
        self.nodes, self.beams, self.shells, self.joints, self.held, self.push = [], [], [], [], {}, {}
        self.beds, self.rests = {}, {}
        self.parts = None

    def node(self, at):
        self.nodes.append(np.asarray(at, float))
        return len(self.nodes) - 1

    def beam(self, a, b, E, Gm, section, up=None, load=(0, 0, 0), free=(), tag=None):
        """load: N/m in the axes of the world. free: which of the 12 end movements are let go."""
        along = self.nodes[b] - self.nodes[a]
        L, R = float(np.linalg.norm(along)), axes(along, up)
        self.beams.append(dict(a=a, b=b, E=E, G=Gm, s=section, L=L, R=R, q=np.asarray(load, float), free=list(free), tag=tag))
        return len(self.beams) - 1

    def shell(self, corners, t, E, nu, load=(0, 0, 0), bend=1.0, tag=None):
        """corners: four nodes around a rectangle. load: N/m2 in the axes of the world."""
        p = [self.nodes[n] for n in corners]
        x, y = p[1] - p[0], p[3] - p[0]
        a, b = float(np.linalg.norm(x)), float(np.linalg.norm(y))
        R = np.array([x / a, y / b, np.cross(x / a, y / b)])
        self.shells.append(dict(n=tuple(corners), t=t, E=E, nu=nu, a=a, b=b, R=R, q=np.asarray(load, float), bend=bend, tag=tag))
        return len(self.shells) - 1

    def joint(self, a, b, shares=None, stiff=None, dirs=None, turns=True, flat=None, tag=None, at=None):
        """Ties node a to node b, or to a point of a shell: b is then its four nodes and shares what each counts there.

        They may be apart: the space between is rigid. dirs: rows of directions (world) in which it holds, all three if None.
        turns: whether it holds rotations too, or rows of directions about which it does.
        flat: a direction in which the space between is left out, so that a floor on a beam does not make one deep beam of both.
        at: the place where they meet, for a joint that gives a little. Without it that is at b.
        """
        many = list(b) if shares is not None else [b]
        self.joints.append(dict(a=a, b=many, w=np.asarray(shares if shares is not None else [1.0], float), stiff=stiff,
                                dirs=np.eye(3) if dirs is None else np.asarray(dirs, float),
                                turns=np.eye(3) if turns is True else np.zeros((0, 3)) if turns is False else np.atleast_2d(turns), flat=flat, tag=tag, at=at))
        return len(self.joints) - 1

    def hold(self, node, dofs=(0, 1, 2, 3, 4, 5)):
        self.held.setdefault(node, set()).update(dofs)

    def bed(self, node, stiff, along=None, turn=0.0):
        """Ground under a node, as a spring that only pushes (Winkler's model). stiff: N/m, and it holds sideways as much while it pushes.
        turn: N m/rad about the direction along, for a piece that lies on it with some width."""
        K = np.zeros((6, 6))
        K[:3, :3] = np.eye(3) * stiff
        if along is not None:
            K[3:, 3:] = np.outer(along, along) * turn
        self.beds[node] = self.beds.get(node, 0) + K
        self.rests[node] = True

    def load(self, node, force=(0, 0, 0), moment=(0, 0, 0)):
        self.push[node] = self.push.get(node, np.zeros(6)) + np.concatenate((force, moment))

    # ---- solving

    def _pieces(self):
        """(nodes, matrix, load) of everything, in the axes of the world. In short steps."""
        cache, out = {}, []
        for e in self.beams:
            k, f = beam_stiffness(e['L'], e['E'], e['G'], e['s']), beam_push(e['L'], e['R'] @ e['q'])
            if e['free']:
                k, f = released(k, f, e['free'])
            e['k'], e['f'] = k, f
            T = np.kron(np.eye(4), e['R'])
            out.append(((e['a'], e['b']), T.T @ k @ T, T.T @ f))
            if len(out) % 60 == 0:
                yield
        for e in self.shells:
            if len(out) % 60 == 0:
                yield
            key = round(e['a'], 9), round(e['b'], 9), e['t'], e['E'], e['nu'], e['bend']
            if key not in cache:
                cache[key] = shell_stiffness(*key[:5], bend=e['bend'])
            f = np.zeros(24)
            for c in range(4):
                f[6 * c:6 * c + 3] = e['q'] * e['a'] * e['b'] / 4
            T = np.kron(np.eye(8), e['R'])
            out.append((e['n'], T.T @ cache[key] @ T, f))
        size = np.zeros((len(self.nodes), 2))       # how stiff the surroundings of each node are, to pick the stiffness of joints
        for nodes, k, _f in out:
            d = np.diag(k)
            for c, n in enumerate(nodes):
                size[n] = np.maximum(size[n], (d[6 * c:6 * c + 3].max(), d[6 * c + 3:6 * c + 6].max()))
        for j in self.joints:
            B = self._gap(j)
            near = size[[j['a'], *j['b']]].max(0)
            hard = np.array([near[0] * LINK] * len(j['dirs']) + [near[1] * LINK] * (len(B) - len(j['dirs'])))
            if j['stiff'] is not None:
                hard = np.broadcast_to(j['stiff'], len(B)).astype(float)
            j['hard'], j['gap'] = hard, B
            out.append(((j['a'], *j['b']), B.T @ (hard[:, None] * B), None))
            if len(out) % 60 == 0:
                yield
        return out + [((n,), K * self.rests[n], None) for n, K in self.beds.items()]

    def _gap(self, j):
        """Rows that give how far the two sides of a joint come apart."""
        many, turn = j['b'], np.eye(3)
        at = sum(w * self.nodes[n] for w, n in zip(j['w'], many))
        B = np.zeros((6, 6 * (1 + len(many))))
        B[:3, :3], B[3:, 3:6] = turn, turn
        meet = at if j['at'] is None else np.asarray(j['at'], float)
        r = meet - self.nodes[j['a']]
        if j['flat'] is not None:
            r = r - j['flat'] * (r @ j['flat'])
        B[:3, 3:6] = cross(r)                       # the end of the rigid arm of a
        for c, w in enumerate(j['w'], 1):
            B[:3, 6 * c:6 * c + 3], B[3:, 6 * c + 3:6 * c + 6] = -w * turn, -w * turn
            if j['at'] is not None:
                B[:3, 6 * c + 3:6 * c + 6] = -w * cross(meet - at)
        return np.vstack((j['dirs'] @ B[:3], j['turns'] @ B[3:]))

    def _order(self, a, b):
        """Groups of nodes in the order to work them off. a, b: arrays of the nodes that touch each other.

        The structure is cut in two halves again and again. Halves don't touch, so each is worked off alone, and only the nodes of the
        cuts are left to do at the end. That takes far less work than going through it from one end to the other.
        """
        at, half, out = np.array(self.nodes), np.full(len(self.nodes), -1), []

        def split(some, a, b):
            best = None
            if len(some) > LEAF:
                for way in np.argsort(-np.ptp(at[some], axis=0), kind='stable'):
                    line = at[some, way]
                    if best is not None and np.ptp(line) < 1e-9:
                        continue
                    first = np.argsort(line, kind='stable')[:len(some) // 2]
                    half[some] = 1
                    half[some[first]] = 0
                    over = half[a] != half[b]
                    one = np.unique(a[over & (half[a] == 0)])
                    two = np.unique(a[over & (half[a] == 1)])
                    cut = one if len(one) <= len(two) else two
                    if best is None or len(cut) < len(best[0]):
                        best = cut, some[first]
            if best is None or len(best[0]) > 0.4 * len(some):          # small, or everything touches everything
                cut = some
            else:
                cut, first = best
                half[some] = 1
                half[first] = 0
                half[cut] = 2
                parts = []
                for side in (0, 1):
                    mine = (half[a] == side) & (half[b] == side)
                    parts.append((some[half[some] == side], a[mine], b[mine]))
                for part in parts:
                    if len(part[0]):
                        split(*part)
            out.extend(cut[k:k + LEAF] for k in range(0, len(cut), LEAF))
        split(np.arange(len(self.nodes)), a, b)
        return out

    def factor(self):
        """Adds up all pieces and works through the matrix once. After that any load is quick."""
        finish(self.factoring())
        return self

    def factoring(self):
        """The same in short steps."""
        pieces = yield from self._pieces()
        n = len(self.nodes)
        self.pieces, self.even = self.batches(pieces), np.zeros((n, 6))
        for nodes, _K, f in pieces:
            if f is not None:
                for c, a in enumerate(nodes):
                    self.even[a] += f[6 * c:6 * c + 6]
        self.mask = np.ones((n, 6))
        for a, dofs in self.held.items():
            self.mask[a, list(dofs)] = 0.0
        keys, blocks = [], []                       # what each pair of nodes does to each other: 6 x 6
        for nodes, K in self.pieces:
            m, c = nodes.shape
            keys.append((nodes[:, :, None] * n + nodes[:, None, :]).ravel())
            blocks.append(K.reshape(m, c, 6, c, 6).transpose(0, 1, 3, 2, 4).reshape(-1, 36))
        keys.append(np.arange(n) * (n + 1))         # so that each node has a block of its own
        blocks.append(np.zeros((n, 36)))
        keys, blocks = np.concatenate(keys), np.concatenate(blocks)
        order = np.argsort(keys, kind='stable')
        keys = keys[order]
        starts = np.flatnonzero(np.r_[True, keys[1:] != keys[:-1]])
        blocks = np.add.reduceat(blocks[order], starts).reshape(-1, 6, 6)
        a, b = keys[starts] // n, keys[starts] % n
        same = np.flatnonzero(a == b)
        self.stiff = np.zeros((n, 6))
        self.stiff[a[same]] = np.einsum('kii->ki', blocks[same])
        scale = 1 / np.sqrt(np.where(self.stiff > 0, self.stiff, 1.0))
        kept = scale * self.mask
        blocks = blocks * kept[a][:, :, None] * kept[b][:, None, :]
        rows = np.arange(6)
        blocks[same[:, None], rows, rows] += (1 - self.mask)[a[same]]
        self.scale = scale

        yield
        groups = self._order(a[a != b], b[a != b])
        yield
        owner, rank, place = np.zeros(n, int), np.zeros(n, int), np.zeros(n, int)
        for k, group in enumerate(groups):
            owner[group] = k
        rank[np.concatenate(groups)] = np.arange(n)
        mine = np.minimum(owner[a], owner[b])       # the group that takes up each block
        order = np.argsort(mine, kind='stable')
        a, b, blocks = a[order], b[order], blocks[order]
        ends = np.searchsorted(mine[order], np.arange(len(groups) + 1))
        steps, self.loose, left = [], [], [[] for _ in groups]
        for k, group in enumerate(groups):
            some = slice(ends[k], ends[k + 1])
            ia, ib = a[some], b[some]
            rest = np.unique(np.concatenate([ib, *[nodes for nodes, _U in left[k]]]))
            rest = rest[owner[rest] > k]
            rest = rest[np.argsort(rank[rest])]
            front = np.concatenate((group, rest))
            m, s = len(front), 6 * len(group)
            place[front] = np.arange(m)
            come, left[k] = left[k], None
            if come and len(come[0][0]) == m:           # the usual case in a cut: the same nodes go on
                F = come.pop(0)[1]
            else:
                F = np.zeros((6 * m, 6 * m))
            F.reshape(m, 6, m, 6)[place[ia], :, place[ib], :] += blocks[some]
            while come:
                nodes, U = come.pop()
                at = (6 * place[nodes][:, None] + rows).ravel()
                for j in range(0, len(at), 600):        # only what is below the diagonal is right, and only that is used
                    F[at[j:j + 600, None], at[:j + 600]] += U[j:j + 600, :j + 600]
                    yield
            S = np.tril(F[:s, :s])
            S += np.tril(S, -1).T
            try:                                    # S = C C', and all goes through C: working with S inverted costs twice the digits
                C = np.linalg.cholesky(S)
                fine = np.diag(C).min() ** 2 > WEAK
            except np.linalg.LinAlgError:
                fine = False
            weak = ()
            if fine:
                inv = np.linalg.inv(C)
            else:                                   # something here can move by itself: hold it softly and remember what
                value, vector = np.linalg.eigh(S)
                weak = np.flatnonzero(value < FREE)
                inv = vector.T / np.sqrt(np.where(value < FREE, 1.0, value))[:, None]
            G = _times(F[s:, :s], inv)
            here, there = (6 * group[:, None] + rows).ravel(), (6 * rest[:, None] + rows).ravel()
            steps.append((here, there, inv, G))
            for i in weak:
                self.loose.append((np.arange(n), self._follow(steps, here, vector[:, i])))
            if len(rest):
                U = F[s:, s:].copy()
                for j in range(0, len(U), 300):
                    U[j:j + 300, :j + 300] -= _times(G[j:j + 300], G[:j + 300])
                    yield
                left[owner[rest[0]]].append((rest, U))
            yield
        self.steps = steps

    def _follow(self, steps, here, way):
        """How everything that was worked off before moves along when the last group moves this way."""
        u = np.zeros(6 * len(self.nodes))
        u[here] = way
        for mine, there, inv, G in reversed(steps[:-1]):
            u[mine] = -(u[there] @ G) @ inv
        return u * self.scale.ravel()

    def answer(self, load):
        """Movements for loads (nodes, 6) or (nodes, 6, several)."""
        load = np.asarray(load, float)
        several = load.ndim == 3
        f = (load if several else load[..., None]) * (self.mask * self.scale)[..., None]
        u = f.reshape(6 * len(self.nodes), -1).copy()
        for here, there, inv, G in self.steps:
            u[here] = inv @ u[here]
            if len(there):
                u[there] -= G @ u[here]
        for here, there, inv, G in reversed(self.steps):
            u[here] = inv.T @ (u[here] - G.T @ u[there] if len(there) else u[here])
        out = u.reshape(f.shape) * self.scale[..., None]
        return out if several else out[..., 0]

    @staticmethod
    def batches(pieces):
        """The same pieces, those with as many nodes put together, so that NumPy takes them at once."""
        by = {}
        for nodes, K, *_ in pieces:
            by.setdefault(len(nodes), []).append((nodes, K))
        return [(np.array([p[0] for p in rows]), np.array([p[1] for p in rows])) for rows in by.values()]

    @staticmethod
    def product(batches, u):
        """The matrix times movements (nodes, 6) or (nodes, 6, several)."""
        n, width = len(u), 1 if u.ndim == 2 else u.shape[2]
        flat, out = u.reshape(n, 6, width), np.zeros((n, 6 * width))
        for nodes, K in batches:
            m, c = nodes.shape
            f = K @ flat[nodes].reshape(m, 6 * c, width)
            np.add.at(out, nodes.ravel(), f.reshape(m * c, 6 * width))
        return out.reshape(u.shape)

    def loads(self):
        f = self.even.copy()
        for n, p in self.push.items():
            f[n] += p
        return f

    def solve(self):
        finish(self.solving())
        return self

    def solving(self):
        """The same in short steps."""
        if hasattr(self, 'steps') and self.loose and self.beds:
            self.rests = dict.fromkeys(self.rests, True)
            del self.steps
        f, seen, few = None, set(), False
        last = 90
        for turn in range(last + 1):
            if not hasattr(self, 'steps'):
                yield from self.factoring()
            f = self.loads()
            u = self.answer(f)
            for _ in range(2):                      # stiff joints cost digits, and this gets them back
                yield
                u = u + self.answer(f - self.product(self.pieces, u))
            yield
            if not self.loose and np.abs(u[:, :3]).max() > 10 * max(np.ptp(self.nodes, axis=0).max(), 0.1):
                self.loose.append((np.arange(len(u)), u.ravel().copy()))        # nothing real moves that far
            if not self.beds or self.loose:
                break
            # The ground only pushes: where a piece would pull on it, it lifts off, and what comes down again rests again
            nodes = list(self.beds)
            up = u[nodes, 2]
            least = 1e-7 * max(abs(up).max(), 1e-12)
            rests = {n: bool(z < -least) or (self.rests[n] and bool(z <= least)) for n, z in zip(nodes, up)}
            wrong = sorted(((abs(z), n) for n, z in zip(nodes, up) if rests[n] != self.rests[n]), reverse=True)
            state = tuple(self.rests[n] for n in nodes)
            again = state in seen                   # it goes back and forth
            if again and few and len(wrong) <= 2 or not wrong or turn == last:
                break                               # a point that touches by next to nothing. It must not go on without a solution
            if again and not few:
                few = True
                seen.clear()
            seen.add(state)
            if few:                                 # one at a time, the one that is furthest off
                rests = {**self.rests, wrong[0][1]: rests[wrong[0][1]]}
            self.rests = rests
            del self.steps
        self.u = u
        self.react = (self.product(self.pieces, self.u) - f) * (1 - self.mask)
        for n, K in self.beds.items():
            self.react[n] -= K @ self.u[n] * self.rests[n]
        for e in self.beams:
            u = np.concatenate((self.u[e['a']], self.u[e['b']]))
            local = np.kron(np.eye(4), e['R']) @ u
            ends = e['k'] @ local - e['f']
            e['u'], e['ends'] = local, ends
        for e in self.shells:
            e['u'] = np.kron(np.eye(8), e['R']) @ self.u[list(e['n'])].ravel()

    # ---- what comes out

    def inside(self, k, x):
        """Forces in a beam at x (m, array) from its start: N, Vy, Vz, T, My, Mz. N above 0 pulls. My bends in z, and My above 0 pulls
        the side that z points away from, as a floor load on a beam does."""
        e = self.beams[k]
        q, p = e['R'] @ e['q'], e['ends']
        x = np.asarray(x, float)
        one = np.ones_like(x)
        Vy, Vz = p[1] + q[1] * x, p[2] + q[2] * x
        return np.array([-p[0] - q[0] * x, Vy, Vz, -p[3] * one,
                         p[4] + p[2] * x + q[2] * x * x / 2, -p[5] + p[1] * x + q[1] * x * x / 2])

    def moment_shell(self, k, r=0.0, s=0.0):
        """In a shell: moments (N) Mx, My, Mxy above 0 pull its lower side, and forces (N/m) Nx, Ny, Nxy, in its own axes."""
        M, N = self.moments([k], r, s)
        return M[0], N[0]

    def moments(self, some, r, s):
        """The same for several shells at once."""
        rows = [self.shells[k] for k in some]
        u = np.array([e['u'] for e in rows]).reshape(-1, 4, 6)
        a, b, t = (np.array([e[key] for e in rows]) for key in ('a', 'b', 't'))
        dx, dy = _slopes(r, s, 1.0, 1.0)
        dx, dy = dx / a[:, None], dy / b[:, None]
        bend = np.stack(((dx * u[..., 4]).sum(1), -(dy * u[..., 3]).sum(1), (dy * u[..., 4] - dx * u[..., 3]).sum(1)), 1)
        pull = np.stack(((dx * u[..., 0]).sum(1), (dy * u[..., 1]).sum(1), (dy * u[..., 0] + dx * u[..., 1]).sum(1)), 1)
        D = np.array([plate_law(e['E'], e['nu']) for e in rows])
        full = t ** 3 / 12 * np.array([e['bend'] for e in rows])
        return -(D @ bend[..., None])[..., 0] * full[:, None], (D @ pull[..., None])[..., 0] * t[:, None]

    def buckling(self, count=1, rounds=40, close=1e-5):
        """How many times the present load would make it buckle, smallest first, with the shape of each. Beams only."""
        return finish(self.buckles(count, rounds, close))

    def buckles(self, count=1, rounds=40, close=1e-5):
        """The same in short steps."""
        pull = []
        for e in self.beams:
            N = -(e['ends'][0] - e['ends'][6]) / 2
            if abs(N) > 1e-9:
                k = beam_tension(e['L'], N, e['s'])
                if e['free']:
                    k = _tension_released(k, e)
                T = np.kron(np.eye(4), e['R'])
                pull.append(((e['a'], e['b']), -T.T @ k @ T))
        if not pull:
            return []
        pull = self.batches(pull)
        n, wide = len(self.nodes), min(count + 4, 6 * len(self.nodes))
        X = np.random.default_rng(1).normal(size=(n, 6, wide)) / np.sqrt(np.where(self.stiff > 0, self.stiff, 1.0))[..., None]
        X *= self.mask[..., None]
        old = None
        for _ in range(rounds):
            yield
            X = self.answer(self.product(pull, X))
            yield
            flat = X.reshape(6 * n, -1)
            K = flat.T @ self.product(self.pieces, X).reshape(6 * n, -1)
            P = flat.T @ self.product(pull, X).reshape(6 * n, -1)
            value, vector = np.linalg.eigh((K + K.T) / 2)
            good = value > value.max() * 1e-13
            if not good.any():
                return []
            root = vector[:, good] / np.sqrt(value[good])
            mu, turn = np.linalg.eigh(root.T @ (P + P.T) @ root / 2)
            order = np.argsort(-mu)
            mu, X = mu[order], (flat @ root @ turn[:, order]).reshape(n, 6, -1)
            if old is not None and len(old) == len(mu) and abs(mu[:count] - old[:count]).max() <= close * abs(mu[0]):
                break
            old = mu
        return [(1 / m, X[..., k]) for k, m in enumerate(mu[:count]) if m > 1e-9]


def _tension_released(k, e):
    """The tension matrix of a beam with hinges: what is let go follows the bending of the beam."""
    full, free = beam_stiffness(e['L'], e['E'], e['G'], e['s']), e['free']
    keep = [d for d in range(12) if d not in free]
    T = np.zeros((12, 12))
    T[keep, keep] = 1.0
    T[np.ix_(free, keep)] = -np.linalg.pinv(full[np.ix_(free, free)], rcond=1e-12) @ full[np.ix_(free, keep)]
    return T.T @ k @ T
