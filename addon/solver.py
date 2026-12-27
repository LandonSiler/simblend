# SPDX-License-Identifier: GPL-3.0-or-later
"""Grid solver. Pure numpy, no bpy, so it can be tested on its own.

The goal is movement that looks convincing, not physical accuracy. Positions
are in cell units: cell (i, j, k) has its centre at (i, j, k). Every grid has
at least one layer of empty cells around the medium.
"""
import numpy as np

BLOCKED = 1e-4          # cells with a lower medium factor carry nothing
TRANSIT = {'ELECTRICITY': 40.0, 'FLUID': 80.0}   # frames to cross at rate 1
CHEMICAL_FRAMES = 120.0


def _lo(a, ax):
    return a[tuple(slice(None, -1) if i == ax else slice(None) for i in range(3))]


def _hi(a, ax):
    return a[tuple(slice(1, None) if i == ax else slice(None) for i in range(3))]


def neighbour_mean(a, mask):
    total = np.zeros(a.shape)
    count = np.zeros(a.shape)
    for ax in range(3):
        total_lo, total_hi = _lo(total, ax), _hi(total, ax)
        count_lo, count_hi = _lo(count, ax), _hi(count, ax)
        total_lo += _hi(a * mask, ax)
        count_lo += _hi(mask, ax)
        total_hi += _lo(a * mask, ax)
        count_hi += _lo(mask, ax)
    return total / np.maximum(count, 1), count


def uneven_medium(mask, variation, rng):
    """Smooth random multiplier around 1, for patchy mediums."""
    if variation <= 0:
        return np.ones(mask.shape)
    noise = rng.standard_normal(mask.shape)
    full = np.ones(mask.shape, bool)
    for _ in range(4):
        noise = 0.4 * noise + 0.6 * neighbour_mean(noise, full)[0]
    noise = (noise - noise[mask].mean()) / (noise[mask].std() + 1e-9)
    return np.exp(np.clip(noise, -2.5, 2.5) * variation)


def face_factors(k):
    """Harmonic mean of the medium factor across each pair of cells."""
    out = []
    for ax in range(3):
        a, b = _lo(k, ax), _hi(k, ax)
        out.append(np.where((a > 0) & (b > 0), 2 * a * b / np.maximum(a + b, 1e-30), 0.0))
    return out


def divergence(p, faces):
    out = np.zeros(p.shape)
    for ax in range(3):
        flux = faces[ax] * (_lo(p, ax) - _hi(p, ax))
        lo, hi = _lo(out, ax), _hi(out, ax)
        lo += flux
        hi -= flux
    return out


def solve_potential(faces, mask, fixed, values, tol=1e-6, max_iter=1500):
    """Steady potential with fixed values at the terminals (Jacobi-scaled CG)."""
    free = mask & ~fixed
    diag = np.zeros(mask.shape)
    for ax in range(3):
        lo, hi = _lo(diag, ax), _hi(diag, ax)
        lo += faces[ax]
        hi += faces[ax]
    inv = np.where(free & (diag > 0), 1.0 / np.maximum(diag, 1e-30), 0.0)
    x = np.where(fixed, values, 0.0)
    r = -divergence(x, faces) * free
    z = inv * r
    p = z.copy()
    rz = float((r * z).sum())
    stop = rz * tol * tol
    for _ in range(max_iter):
        if rz <= stop or rz < 1e-28:
            break
        ap = divergence(p, faces) * free
        alpha = rz / max(float((p * ap).sum()), 1e-300)
        x += alpha * p
        r -= alpha * ap
        z = inv * r
        new = float((r * z).sum())
        p = z + (new / rz) * p
        rz = new
    return x


def cell_flux(p, faces):
    out = np.zeros(p.shape + (3,))
    for ax in range(3):
        flux = 0.5 * faces[ax] * (_lo(p, ax) - _hi(p, ax))
        lo, hi = _lo(out[..., ax], ax), _hi(out[..., ax], ax)
        lo += flux
        hi += flux
    return out


class Sampler:
    """Trilinear lookup that ignores cells outside the medium."""

    def __init__(self, field, mask):
        self.dims = np.array(mask.shape)
        self.field = field.reshape(mask.size, -1)
        self.mask = mask.ravel().astype(float)

    def __call__(self, pos):
        base = np.clip(np.floor(pos).astype(int), 0, self.dims - 2)
        frac = np.clip(pos - base, 0, 1)
        total = np.zeros((len(pos), self.field.shape[1]))
        weight = np.zeros(len(pos))
        for corner in range(8):
            off = np.array([corner >> 2 & 1, corner >> 1 & 1, corner & 1])
            idx = base + off
            flat = (idx[:, 0] * self.dims[1] + idx[:, 1]) * self.dims[2] + idx[:, 2]
            w = np.prod(np.where(off, frac, 1 - frac), axis=1) * self.mask[flat]
            total += self.field[flat] * w[:, None]
            weight += w
        return total / np.maximum(weight, 1e-9)[:, None]


def lookup(grid, pos):
    idx = np.clip(np.rint(pos).astype(int), 0, np.array(grid.shape) - 1)
    return grid[idx[:, 0], idx[:, 1], idx[:, 2]]


def move_inside(pos, step, is_open):
    """Move, sliding along walls instead of leaving the medium."""
    new = pos + step
    bad = ~lookup(is_open, new)
    if bad.any():
        slid = pos[bad]
        for ax in range(3):
            trial = slid.copy()
            trial[:, ax] += step[bad, ax]
            ok = lookup(is_open, trial)
            slid[ok] = trial[ok]
        new[bad] = slid
    return new


def tuck_in(pos, is_open):
    """Pull points off the outer half of surface cells, which may poke out."""
    near = np.rint(pos)
    off = pos - near
    side = np.sign(off)
    edge = np.zeros(len(pos), bool)
    for corner in range(1, 8):
        step = np.array([corner >> 2 & 1, corner >> 1 & 1, corner & 1])
        edge |= ~lookup(is_open, near + side * step)
    off[edge] *= 0.3
    return near + off


def arrival_times(velocity, is_open, source, cells, limit):
    """Frames until something released at a source reaches each cell."""
    vmax = np.linalg.norm(velocity[is_open], axis=1).max(initial=0)
    times = np.full(len(cells), np.inf)
    times[lookup(source, cells)] = 0
    if vmax <= 0:
        return times
    sample = Sampler(velocity, is_open)
    dt = 0.6 / vmax
    alive = np.nonzero(np.isinf(times) & lookup(is_open, cells))[0]
    pos = cells[alive].astype(float)
    stuck = np.zeros(len(cells), bool)
    t = 0.0
    while len(alive) and t < limit:
        half = sample(pos - 0.5 * dt * sample(pos))
        new = move_inside(pos, -dt * half, is_open)
        t += dt
        hit = lookup(source, new)
        times[alive[hit]] = t
        still = np.abs(new - pos).max(axis=1) < 1e-3 * dt * vmax
        stuck[alive[still]] = True
        keep = ~hit & ~still
        alive, pos = alive[keep], new[keep]
    # Cells whose path stalled in a corner take the time of their neighbours.
    grid = np.full(is_open.shape, np.inf)
    index = tuple(cells.T)
    grid[index] = times
    todo = np.zeros(is_open.shape, bool)
    speed = np.linalg.norm(velocity, axis=-1)
    todo[index] = stuck
    todo &= speed > 0
    for _ in range(30):
        known = np.isfinite(grid) & is_open
        mean, count = neighbour_mean(np.where(known, grid, 0), known)
        fill = todo & ~known & (count > 0)
        if not fill.any():
            break
        grid[fill] = mean[fill] + 0.5 / speed[fill]
    known = np.isfinite(grid) & is_open
    mean, count = neighbour_mean(np.where(known, grid, 0), known)
    grid = np.where(known & (count > 0) & ~source, 0.5 * grid + 0.5 * mean, grid)
    return grid[index]


def smoothstep(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def _spawn_points(rng, count, spawn_cells, spawn_weight, is_open):
    pick = rng.choice(len(spawn_cells), size=count, p=spawn_weight)
    pos = spawn_cells[pick] + rng.uniform(-0.45, 0.45, (count, 3))
    return pos


def simulate(kind, mask, medium, source, sink, *, frames=120, rate=1.0, decay=0.0,
             pulse=24.0, carriers=500, seed=0, progress=None):
    """Run the simulation.

    mask    bool grid of cells inside the medium
    medium  multiplier grid (1 is normal, 0 blocks)
    source  grid of source strengths (0 where there is no source)
    sink    bool grid
    Returns a dict of arrays; velocities are in cells per frame.
    """
    rng = np.random.default_rng(seed)
    progress = progress or (lambda f: None)
    is_open = mask & (medium > BLOCKED)
    source = np.where(is_open, source, 0.0)
    is_source = source > 0
    is_sink = sink & is_open & ~is_source
    if not is_source.any():
        raise ValueError("Every source sits in a blocked part of the medium")
    strength = source / source.max()
    k = np.where(is_open, medium, 0.0)
    faces = face_factors(k)
    cells = np.argwhere(mask)
    index = tuple(cells.T)
    span = float(np.ptp(cells, axis=0).max() + 1)
    n = len(cells)
    value = np.zeros((frames, n), np.float32)
    velocity = np.zeros((frames, n, 3), np.float32)

    if kind == 'CHEMICAL':
        diffusion = rate * span * span / (4 * CHEMICAL_FRAMES)
        kmax = max(f.max() for f in faces)
        steps = int(np.ceil(diffusion * kmax * 6 / 0.9))
        steps = max(1, min(steps, 400))
        coef = min(diffusion / steps, 0.9 / (6 * kmax))
        fade = np.exp(-decay / steps)
        fixed = is_source | is_sink
        held = np.where(is_source, strength, 0.0)
        c = held.copy()
        for f in range(frames):
            if f:
                for _ in range(steps):
                    c -= coef * divergence(c, faces)
                    c *= fade
                    c[fixed] = held[fixed]
            value[f] = c[index]
            flux = cell_flux(c, faces)[index] * diffusion
            v = flux / np.maximum(c[index], 0.02)[:, None]
            size = np.linalg.norm(v, axis=1, keepdims=True)
            velocity[f] = v * np.minimum(1, 1.0 / np.maximum(size, 1e-9))
            progress(0.8 * (f + 1) / frames)
        # The steady field is the limit the spreading tends to.
        potential = solve_potential(faces, is_open, fixed, held) if decay == 0 else c.copy()
        flow = None
    else:
        fixed = is_source | is_sink
        potential = solve_potential(faces, is_open, fixed, np.where(is_source, strength, 0.0))
        flux = cell_flux(potential, faces)
        size = np.linalg.norm(flux, axis=-1)
        typical = np.percentile(size[is_open], 95)
        if typical < 1e-9:
            raise ValueError("Nothing can flow: no open path from a source to a sink")
        rel = size / typical
        base = rate * span / TRANSIT[kind]
        # Square root evens out the speed so slow areas still visibly move.
        speed = np.where(rel > 1e-4, np.clip(np.sqrt(rel), 0.12, 1.3), 0) * base
        flow = flux / np.maximum(size, 1e-30)[..., None] * speed[..., None]
        times = arrival_times(flow, is_open, is_source, cells, frames * 1.1)
        steady = flow[index]
        for f in range(frames):
            since = f - times
            if kind == 'FLUID':
                gate = smoothstep((since + 3) / 6)
                value[f] = gate
            else:
                gate = smoothstep((since + 1.5) / 3)
                phase = np.where(np.isfinite(since), np.maximum(since, 0), 0) / pulse % 1.0
                value[f] = gate * (0.2 + 0.8 * np.exp(-4 * phase))
            velocity[f] = steady * gate[:, None]
        progress(0.8)

    result = {
        'cells': cells,
        'value': np.clip(value, 0, 1),
        'velocity': velocity,
        'potential': np.clip(potential[index], 0, 1).astype(np.float32),
        'medium': medium[index].astype(np.float32),
    }
    result.update(_run_carriers(kind, rng, is_open, is_source, is_sink, strength, flow,
                                frames, carriers, rate, span, decay, progress))
    return result


def _run_carriers(kind, rng, is_open, is_source, is_sink, strength, flow,
                  frames, count, rate, span, decay, progress):
    pos_out = np.zeros((frames, count, 3), np.float32)
    vel_out = np.zeros((frames, count, 3), np.float32)
    alive_out = np.zeros((frames, count), np.float32)
    if count == 0:
        return {'carrier_pos': pos_out, 'carrier_vel': vel_out, 'carrier_alive': alive_out}

    spawn = is_source.copy()
    if flow is not None:
        moving = np.linalg.norm(flow, axis=-1) > 0
        if (spawn & moving).any():
            spawn &= moving
    spawn_cells = np.argwhere(spawn)
    weight = strength[spawn]
    if flow is not None:
        weight = weight * np.linalg.norm(flow[spawn], axis=1) + 1e-9
    weight = weight / weight.sum()

    pos = _spawn_points(rng, count, spawn_cells, weight, is_open)
    if flow is None:
        start = rng.uniform(0, 0.6 * frames, count)
        tau = 6.0
        drift_std = np.sqrt(rate * span * span / (4 * CHEMICAL_FRAMES) / tau)
        life = np.full(count, np.inf)
    else:
        sample = Sampler(flow, is_open)
        transit = TRANSIT[kind] / rate
        start = rng.uniform(0, min(transit * 1.5, frames * 0.8), count)
        tau = 3.0
        drift_std = 0.0
        # Anything trapped in a dead end is recycled.
        life = rng.uniform(4, 6, count) * transit
    wander = np.zeros((count, 3))
    for f in range(frames):
        on = start <= f
        age = f - start
        vel = np.zeros((count, 3))
        if flow is None:
            a = np.exp(-1 / tau)
            wander = a * wander + np.sqrt(1 - a * a) * drift_std * rng.standard_normal((count, 3))
            vel[on] = wander[on]
        elif on.any():
            vel[on] = sample(pos[on])
            amount = 0.22 if kind == 'ELECTRICITY' else 0.08
            wander = 0.6 * wander + 0.8 * amount * rng.standard_normal((count, 3))
        shown = pos
        if flow is not None:
            trial = pos + wander
            shown = np.where(lookup(is_open, trial)[:, None], trial, pos)
        pos_out[f] = tuck_in(shown, is_open)
        vel_out[f] = vel
        alive_out[f] = np.where(on, np.clip((age + 1) / 4, 0, 1), 0)
        sub = max(1, int(np.ceil(np.abs(vel).max() / 0.5)))
        for _ in range(sub):
            if flow is not None and on.any():
                vel[on] = sample(pos[on])
            pos = np.where(on[:, None], move_inside(pos, vel / sub, is_open), pos)
        gone = on & (lookup(is_sink, pos) | (age > life))
        if decay > 0 and flow is None:
            gone |= on & (rng.random(count) < 1 - np.exp(-decay))
        if gone.any():
            pos[gone] = _spawn_points(rng, int(gone.sum()), spawn_cells, weight, is_open)
            start[gone] = f + 1
            wander[gone] = 0
        progress(0.8 + 0.2 * (f + 1) / frames)
    return {'carrier_pos': pos_out, 'carrier_vel': vel_out, 'carrier_alive': alive_out}
