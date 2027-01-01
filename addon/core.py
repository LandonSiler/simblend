# SPDX-License-Identifier: GPL-3.0-or-later
"""The compiled part of SimBlend. It does the heavy calculations of solver.py and reactor.py many times faster, and the lines of cables and pipes.

It is written in Rust (folder native), comes ready-made with SimBlend, and needs nothing of Blender or Python. So one
file fits every Blender on the same system. Where there is none, or where it doesn't work, the Python versions do the
same: every function here then returns None.
"""
import ctypes
import hashlib
import os
import platform
import shutil
import sys

import numpy as np

VERSION = 2         # as in native/src/lib.rs
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "native", "bin")
NAMES = {('win32', 'amd64'): "windows-x64.dll", ('linux', 'x86_64'): "linux-x64.so"}
MOST = 1 << 30      # bytes of working memory, far more than any scene takes

lib, why = None, "It has not been loaded yet"
wanted = True       # the setting
where = None        # the file that is loaded
_work = np.empty(1 << 18, np.uint8)
_plans = {}


def home():
    """A folder of the user for copies, so that Windows never locks a file of SimBlend itself: an update has to replace those."""
    base = os.environ.get('LOCALAPPDATA') if sys.platform == 'win32' else os.environ.get('XDG_CACHE_HOME') or os.path.expanduser("~/.cache")
    return os.path.join(base or os.path.expanduser("~"), "SimBlend", "core")


def _copy(path):
    """The copy to load. Its name says what is in it, so that several versions can be there at once."""
    with open(path, 'rb') as f:
        data = f.read()
    name = f"{hashlib.sha256(data).hexdigest()[:20]}-{os.path.basename(path)}"
    folder = home()
    target = os.path.join(folder, name)
    try:
        with open(target, 'rb') as f:
            if f.read() == data:
                return target
    except OSError:
        pass
    os.makedirs(folder, exist_ok=True)
    half = f"{target}.{os.getpid()}"
    with open(half, 'wb') as f:
        f.write(data)
    os.replace(half, target)
    for old in os.listdir(folder):          # of earlier versions, as far as no other Blender has them open
        if old != name:
            try:
                os.remove(os.path.join(folder, old))
            except OSError:
                pass
    return target


def load():
    """Get it ready. Returns whether it works."""
    global lib, why, where
    lib = where = None
    name = NAMES.get((sys.platform, platform.machine().lower()))
    if name is None:
        why = "There is none for this system"
        return False
    path = os.path.join(HERE, name)
    if not os.path.isfile(path):
        why = "Its file is missing"
        return False
    try:
        if sys.platform == 'win32':
            path = _copy(path)
        found = ctypes.CDLL(path)
        if found.sb_version() != VERSION:
            why = "It belongs to another version"
            return False
        i, d, u, p, z = ctypes.c_int32, ctypes.c_double, ctypes.c_uint8, ctypes.c_void_p, ctypes.c_size_t
        del u
        net = [i, i, i, p, i, p, p, d, d, p]
        found.sb_newton.argtypes = [*net, p, p, p, p, i, p, z]
        found.sb_facing.argtypes = [*net, p, p, p, p, p, i, p, z]
        found.sb_dense.argtypes = [i, i, p, p]
        found.sb_water.argtypes = [p, p, p, p, p, p, p, p, z]
        found.sb_frames.argtypes = [i, p, i, p, p, p, p, z]
        found.sb_project.argtypes = [i, p, i, p, p, p, p, z]
        found.sb_carry.argtypes = [i, p, p, i, p, p, p, z]
        found.sb_arrange.argtypes = [i, p, i, p, p, d, p, p, z]
        lib, where = found, path
        if not _works():
            lib, why = None, "Its results are wrong on this computer"
            return False
    except Exception as err:        # a virus scanner, a full disk, a strange system: Python can do it all
        lib, why = None, f"It could not be loaded: {err}"
        return False
    why = ""
    return True


def use(on):
    global wanted
    wanted = bool(on)


def text():
    """One line for the settings: whether it is at work, and if not, why."""
    if lib is None:
        return f"{why}, so Python does the calculations. That is slower, with the same results."
    return "The compiled part does the heavy calculations." if wanted else "Python does the calculations. That is slower, with the same results."


def _works():
    """Two resistors of 1 and 2 ohms at 3 volts."""
    rows = np.array([(0, 1, 1, 0, -3, np.inf, -np.inf, 1), (1, 0, 2, 0, 0, np.inf, -np.inf, 1)], float)
    head, q = np.zeros(2), np.ones(2)
    ok, _seep = newton(False, rows, None, 1.0, 1.0, np.array((1, 0), np.uint8), head, q)
    return ok and abs(head[1] - 2) < 1e-6 and abs(q - 1).max() < 1e-6


def _call(function, *args):
    """Call with working memory, and with more of it when it is not enough."""
    global _work
    while True:
        out = function(*args, _work.ctypes.data, len(_work))
        if out != -1 or len(_work) >= MOST:
            return out
        _work = np.empty(len(_work) * 4, np.uint8)


def _plan(key, size):
    plan = _plans.get(key)
    if plan is None or len(plan) < size:
        if len(_plans) > 60:
            _plans.clear()
        plan = _plans[key] = np.zeros(size, np.int32)
    return plan


def _network(function, kind, fluid, rows, pipes, density, viscosity, known, *more):
    n, m = len(known), len(rows)
    at, pipe = pipes if pipes is not None else (_none, _nothing)
    key, size = (kind, fluid, n, m), 64 + 12 * n + 12 * m
    while True:
        plan = _plan(key, size)
        out = _call(function, fluid, n, m, rows.ctypes.data, len(at), at.ctypes.data, pipe.ctypes.data, density, viscosity, known.ctypes.data,
                    *[x.ctypes.data for x in more], plan.ctypes.data, len(plan))
        if out != -1 or len(plan) > 1 << 26:
            return out
        size = len(plan) * 4


_none, _nothing = np.zeros(1, np.int32)[:0], np.zeros(1)[:0]


def newton(fluid, rows, pipes, density, viscosity, known, head, q):
    """Solves a network, as solver.Network._newton. Changes head and q. Returns (whether it settled, seep) or None."""
    if lib is None or not wanted:
        return None
    seep, old = np.empty(len(q)), (head.copy(), q.copy())
    out = _network(lib.sb_newton, 'N', fluid, rows, pipes, density, viscosity, known, head, q, seep)
    if out < 0:
        head[:], q[:] = old
        return None
    return bool(out), seep


def facing(fluid, rows, pipes, density, viscosity, known, head, q, skip):
    """The Thevenin resistance of every node, or None."""
    if lib is None or not wanted:
        return None
    out = np.empty(len(known))
    return out if _network(lib.sb_facing, 'F', fluid, rows, pipes, density, viscosity, known, head, q, skip, out) >= 0 else None


def water(w, total, guess, turns):
    """What is dissolved in some cells, as reactor.Water.solve, or .balance with turns = 0. Returns (pH, mol/L of every member) or None."""
    if lib is None or not wanted or not len(total):
        return None
    cells, ns, nf, np_ = len(total), len(w.z), len(w.first), len(w.plus)
    parts = (w.lnk, w.lnp, w.tied, w.base, w.grip, w.lnw[:, None], w.lng[:, None], w.now[:, None])
    each = np.concatenate(parts, axis=1)
    total = np.ascontiguousarray(total, float)
    ph = np.full(cells, 7.0) if guess is None else np.array(guess, float)
    out, sizes = np.empty((cells, ns)), np.array((cells, ns, nf, np_, turns), np.int32)
    if each.shape[1] != 3 * ns + 2 * np_ + 3 or total.shape != (cells, nf) or ph.shape != (cells,):
        return None
    if _call(lib.sb_water, *[x.ctypes.data for x in (sizes, w.which, w.own, each, total, ph, out)]) < 0:
        return None
    a = ns + np_
    w.tied, w.base, w.grip = each[:, a:a + ns], each[:, a + ns:a + 2 * ns], each[:, a + 2 * ns:a + 2 * ns + np_]
    w.lng, w.now = each[:, -2], each[:, -1]
    return ph, out


def frames(path, samples):
    """(centres, sides, ups) along a line, as look._frames, or None."""
    if lib is None or not wanted or len(path) < 2 or samples < 2:
        return None
    path, out = np.ascontiguousarray(path, float), np.empty((3, samples, 3))
    return out if _call(lib.sb_frames, len(path), path.ctypes.data, samples, *[x.ctypes.data for x in out]) == 1 else None


def project(path, points):
    """(distance along a line, distance to it) of many points, as geometry.projects, or None."""
    if lib is None or not wanted or len(path) < 2 or not len(points):
        return None
    path, points = np.ascontiguousarray(path, float), np.ascontiguousarray(points, float)
    spot, gap = np.empty(len(points)), np.empty(len(points))
    out = _call(lib.sb_project, len(path), path.ctypes.data, len(points), points.ctypes.data, spot.ctypes.data, gap.ctypes.data)
    return (spot, gap) if out == 1 else None


def carry(points, rest, now):
    """Points that moved along with a line, as anchor._carry, or None."""
    if lib is None or not wanted or len(rest) < 2 or len(rest) != len(now) or not len(points):
        return None
    points, rest, now = (np.ascontiguousarray(x, float) for x in (points, rest, now))
    out = np.empty(points.shape)
    return out if _call(lib.sb_carry, len(rest), rest.ctypes.data, now.ctypes.data, len(points), points.ctypes.data, out.ctypes.data) == 1 else None


def arrange(labels, sizes, room, gap):
    """[(try, side, x, y)] of labels, as tags._arranged, or None."""
    if lib is None or not wanted or not len(labels) or not len(sizes):
        return None
    labels, sizes, room = (np.ascontiguousarray(x, float) for x in (labels, sizes, room))
    out = np.empty((len(labels), 4))
    return out.tolist() if _call(lib.sb_arrange, len(labels), labels.ctypes.data, len(sizes), sizes.ctypes.data, room.ctypes.data, gap, out.ctypes.data) == 1 else None


def remove_copies():
    shutil.rmtree(home(), ignore_errors=True)
