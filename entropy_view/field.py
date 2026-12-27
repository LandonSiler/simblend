# SPDX-License-Identifier: GPL-3.0-or-later
"""Entropy maths and the built-in sample field. Plain numpy, no Blender."""

import numpy as np


# --- entropy ---------------------------------------------------------------

def mixing_entropy(c):
    """Two-part mixing entropy of a fraction c, in bits: 0 = pure, 1 = 50/50."""
    c = np.clip(c, 0.0, 1.0)
    d = 1.0 - c
    out = np.zeros_like(c)
    ok = (c > 1e-7) & (d > 1e-7)
    out[ok] = -(c[ok] * np.log2(c[ok]) + d[ok] * np.log2(d[ok]))
    return out


def gradient_squared(c, mask, h):
    """|grad c|^2 per cell, using only neighbours that are inside the object."""
    total = np.zeros_like(c)
    for axis in range(3):
        a, b = _pair(axis)
        both = mask[a] & mask[b]
        diff2 = np.where(both, (c[b] - c[a]) / h, 0.0) ** 2
        summed = np.zeros_like(c)
        count = np.zeros_like(c)
        summed[a] += diff2
        summed[b] += diff2
        count[a] += both
        count[b] += both
        total += summed / np.maximum(count, 1.0)
    return total


def entropy_production(c, mask, h):
    """Rate at which diffusion makes mixing entropy: |grad c|^2 / (c (1-c)).

    Unscaled (no diffusion constant). `h` is the cell size as a fraction of
    the object, so the result does not depend on the size of the object.
    """
    c = np.clip(c, 0.0, 1.0)
    return gradient_squared(c, mask, h) / (c * (1.0 - c) + 0.02) * mask


def mixed_fraction(c, mask):
    """How far mixing has gone: 0 = fully separated, 1 = perfectly even."""
    if not mask.any():
        return 0.0
    inside = np.clip(c[mask], 0.0, 1.0)
    limit = float(mixing_entropy(np.array([inside.mean()], dtype=np.float64))[0])
    if limit < 1e-6:
        return 1.0
    return float(mixing_entropy(inside).mean() / limit)


# --- grid helpers ----------------------------------------------------------

def _pair(axis):
    a = [slice(None)] * 3
    b = [slice(None)] * 3
    a[axis] = slice(None, -1)
    b[axis] = slice(1, None)
    return tuple(a), tuple(b)


def extend_outside(values, mask, rounds=2):
    """Copy values a few cells past the surface so sampling there is smooth."""
    v = np.where(mask, values, 0.0)
    known = mask.copy()
    for _ in range(rounds):
        summed = np.zeros_like(v)
        count = np.zeros_like(v)
        for axis in range(3):
            a, b = _pair(axis)
            summed[a] += v[b] * known[b]
            count[a] += known[b]
            summed[b] += v[a] * known[a]
            count[b] += known[a]
        new = ~known & (count > 0)
        v[new] = summed[new] / count[new]
        known |= new
    return v


def sample_trilinear(values, coords):
    """Sample a 3D array at (n, 3) coordinates given in cell-centre units."""
    top = np.array(values.shape) - 1
    p = np.clip(coords, 0.0, top)
    i0 = np.minimum(p.astype(np.int64), np.maximum(top - 1, 0))
    f = p - i0
    i1 = np.minimum(i0 + 1, top)
    out = np.zeros(len(p))
    for corner in range(8):
        pick = [(corner >> a) & 1 for a in range(3)]
        idx = tuple((i1 if pick[a] else i0)[:, a] for a in range(3))
        w = np.ones(len(p))
        for a in range(3):
            w = w * (f[:, a] if pick[a] else 1.0 - f[:, a])
        out += w * values[idx]
    return out


# --- sample field ----------------------------------------------------------

class SampleField:
    """Two substances being stirred and diffusing inside a masked grid.

    The flow comes from a stream function that is zero at the surface, so it
    never leaves the object and never compresses. The total amount of each
    substance is therefore constant and the mixing entropy can only rise.
    The speeds are chosen to look good, they are not measured values.
    """

    def __init__(self, mask, h, start='HALVES', diffusion=1.0, stirring=1.0):
        self.mask = mask
        self.h = h
        self.k = 2.0e-4 * diffusion
        self.speed = 0.012 * stirring
        n = np.array(mask.shape)
        axes = [(np.arange(m) + 0.5) * h - m * h / 2.0 for m in n]
        x, y, z = np.meshgrid(*axes, indexing='ij')
        if start == 'DROP':
            r = np.sqrt((x - 0.02) ** 2 + (y + 0.03) ** 2 + (z - 0.2) ** 2)
            c = 0.5 - 0.5 * np.tanh((r - 0.2) / h)
        else:
            c = 0.5 - 0.5 * np.tanh(x / (0.5 * h))
        self.frames = [np.where(mask, c, 0.0).astype(np.float32)]
        self.open = []
        for axis in range(3):
            a, b = _pair(axis)
            self.open.append(mask[a] & mask[b])
        self.flows = [self._swirl(2, axes), self._swirl(1, axes)]
        peak = max(max(np.abs(f).max() for f in flow) for flow in self.flows)
        self.peak = max(peak, 1e-9)

    def _swirl(self, about, axes):
        """Face velocities of a pair of eddies turning about one axis."""
        p, q = [a for a in range(3) if a != about]
        shape = list(self.mask.shape)
        h = self.h
        # A corner is usable only if all four cells around it are inside.
        m = np.moveaxis(self.mask, (p, q, about), (0, 1, 2))
        ok = np.zeros((m.shape[0] + 1, m.shape[1] + 1, m.shape[2]), dtype=bool)
        ok[1:-1, 1:-1] = m[:-1, :-1] & m[1:, :-1] & m[:-1, 1:] & m[1:, 1:]
        cp = np.arange(shape[p] + 1) * h - shape[p] * h / 2.0
        cq = np.arange(shape[q] + 1) * h - shape[q] * h / 2.0
        gp, gq = np.meshgrid(cp, cq, indexing='ij')
        depth = axes[about][None, None, :]
        psi = np.cos(np.pi * gp) * np.cos(np.pi * gq)
        psi = psi[:, :, None] * (1.0 + 0.8 * np.sin(2.0 * np.pi * depth))
        psi = np.where(ok, psi, 0.0)
        up = (psi[1:-1, 1:] - psi[1:-1, :-1]) / h     # faces between p cells
        uq = -(psi[1:, 1:-1] - psi[:-1, 1:-1]) / h    # faces between q cells
        flow = [None, None, None]
        flow[p] = np.moveaxis(up, (0, 1, 2), (p, q, about))
        flow[q] = np.moveaxis(uq, (0, 1, 2), (p, q, about))
        size = list(self.mask.shape)
        size[about] -= 1
        flow[about] = np.zeros(size)
        return flow

    def at(self, step):
        """Fraction field after `step` frames. Earlier frames are kept."""
        step = max(int(step), 0)
        while len(self.frames) <= step:
            self.frames.append(self._advance(self.frames[-1], len(self.frames)))
        return self.frames[step]

    def _advance(self, c, step):
        turn = 0.5 + 0.5 * np.sin(step * 2.0 * np.pi / 90.0)
        scale = self.speed / self.peak
        flow = [(f * (1.0 - turn) + g * turn) * scale for f, g in zip(*self.flows)]
        h = self.h
        outflow = 6.0 * self.k / h ** 2 + sum(np.abs(f).max() for f in flow) * 2.0 / h
        subs = max(1, int(np.ceil(outflow / 0.9)))
        dt = 1.0 / subs
        c = c.astype(np.float64)
        for _ in range(subs):
            change = np.zeros_like(c)
            for axis in range(3):
                a, b = _pair(axis)
                u = flow[axis]
                flux = np.where(u > 0.0, u * c[a], u * c[b])
                flux -= self.k * (c[b] - c[a]) / h
                flux *= self.open[axis] * (dt / h)
                change[a] -= flux
                change[b] += flux
            c += change
        return c.astype(np.float32)
