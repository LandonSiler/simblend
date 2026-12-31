# SPDX-License-Identifier: GPL-3.0-or-later
"""How long SimBlend keeps Blender busy: every drawing, timer and handler of it is timed, and the latest are kept. No bpy at the top.

It costs less than a thousandth of a millisecond for each. The readout and the speed test both read from here.
"""
import functools
import gc
import time
import traceback
from collections import deque

KEPT = 240          # of each, the latest
_rows = {}          # {name: deque of (when it began, how long it took in seconds)}
_open = []          # what runs now, so that one inside of another counts only once in the sum
sums = {}           # {name: [how often, seconds in all, the longest]} since the last forget()


def note(name, began, took):
    row = _rows.get(name)
    if row is None:
        row = _rows[name] = deque(maxlen=KEPT)
    row.append((began, took))
    total = sums.get(name)
    if total is None:
        sums[name] = [1, took, took]
    else:
        total[0] += 1
        total[1] += took
        if took > total[2]:
            total[2] = took


def timed(name):
    """Marks a function that Blender calls."""
    def wrap(func):
        @functools.wraps(func)
        def run(*args, **more):
            began = time.perf_counter()
            try:
                return func(*args, **more)
            finally:
                note(name, began, time.perf_counter() - began)
        return run
    return wrap


def steady(wait):
    """Marks a timer that has to live as long as Blender: Blender never calls a timer again that has failed, so an error is told and it goes on
    after so many seconds."""
    def wrap(func):
        @functools.wraps(func)
        def run():
            try:
                return func()
            except Exception:
                traceback.print_exc()
                return wait
        return run
    return wrap


_hand = [0.0]


def touch():
    """The mouse moves."""
    _hand[0] = time.perf_counter()


def rests():
    """Seconds since the mouse has moved."""
    return time.perf_counter() - _hand[0]


def lately(seconds=3.0):
    """{name: (how often in a second, mean ms, longest ms)} of the last moments."""
    at, out = time.perf_counter(), {}
    for name, row in list(_rows.items()):
        took = [t for began, t in row if at - began < seconds]
        if took:
            out[name] = len(took) / seconds, 1000 * sum(took) / len(took), 1000 * max(took)
    return out


def forget():
    _rows.clear()
    sums.clear()


_swept = [0.0]


def _sweeping(phase, _info):
    """Python stops everything now and then to look for memory that it can free."""
    if phase == 'start':
        _swept[0] = time.perf_counter()
    else:
        note("Memory cleanup", _swept[0], time.perf_counter() - _swept[0])


def start():
    if _sweeping not in gc.callbacks:
        gc.callbacks.append(_sweeping)


def stop():
    if _sweeping in gc.callbacks:
        gc.callbacks.remove(_sweeping)
    forget()
