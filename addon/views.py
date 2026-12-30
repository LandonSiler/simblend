# SPDX-License-Identifier: GPL-3.0-or-later
"""Every open view of a tab has its own page, place and selection. What is simulated is shared.

A module keeps what belongs to a view in an Own, which works like a dict and always means the view that is at work: the one that is
being drawn, or else the one that the mouse used last. A new view begins as a copy of that one, as when an editor is split.
"""
import copy
import functools
from contextlib import contextmanager

import bpy

_all = []                       # every Own
_state = {'key': 0, 'claimed': False}


class Own:
    """fresh: what a new view does not copy but begins with, or None for all of it."""

    def __init__(self, first, fresh=()):
        self.first, self.fresh, self.d = copy.deepcopy(first), fresh, first
        self.kept = {0: first}
        _all.append(self)

    def _enter(self, key):
        d = self.kept.get(key)
        if d is None:
            d = copy.deepcopy(self.first) if self.fresh is None else \
                {k: _twin(self.first.get(k) if k in self.fresh else v) for k, v in self.d.items()}
            self.kept[key] = d
        self.d = d

    def all(self, **values):
        """Change something in every view."""
        for d in self.kept.values():
            d.update(values)

    def __getitem__(self, key):
        return self.d[key]

    def __setitem__(self, key, value):
        self.d[key] = value

    def __delitem__(self, key):
        del self.d[key]

    def __contains__(self, key):
        return key in self.d

    def __iter__(self):
        return iter(self.d)

    def __len__(self):
        return len(self.d)

    def __getattr__(self, name):        # get, items, update, pop, setdefault and so on
        if name.startswith('__') or 'd' not in self.__dict__:
            raise AttributeError(name)
        return getattr(self.__dict__['d'], name)

    def clear(self):
        for d in self.kept.values():
            d.clear()


def _twin(value):
    if isinstance(value, (int, float, str, tuple, type(None))):
        return value
    try:
        return copy.deepcopy(value)
    except Exception:                   # what can't be copied
        return None


def _go(key):
    if key == _state['key']:
        return
    if not _state['claimed']:           # the first view takes what was there before it
        _state.update(claimed=True, key=key)
        for one in _all:
            one.kept[key] = one.kept.pop(0)
        return
    if _all and key not in _all[0].kept:
        there = {s.as_pointer() for screen in bpy.data.screens for a in screen.areas for s in a.spaces} | {key, _state['key']}
        for one in _all:
            for old in [k for k in one.kept if k not in there]:
                del one.kept[old]
    for one in _all:
        one._enter(key)
    _state['key'] = key


def key():
    return _state['key']


def _key_of(area):
    return area.spaces.active.as_pointer() if area is not None and area.type == 'NODE_EDITOR' else None


def enter(area):
    """From now on it is about the view in this area."""
    found = _key_of(area)
    if found:
        _go(found)


def back(key):
    """From now on it is about the view with this key again, if it is still there. Its area may be gone."""
    if _all and key in _all[0].kept:
        _go(key)


@contextmanager
def at(area):
    """For a moment it is about the view in this area."""
    before = _state['key']
    first = not _state['claimed']
    enter(area)
    if first:
        before = _state['key']
    try:
        yield
    finally:
        _go(before)


def each(places, func):
    """What func(area) gives for the view of every area."""
    out = []
    for _window, area in places:
        with at(area):
            out.append(func(area))
    return out


def here(func):
    """Marks a drawing of a view."""
    @functools.wraps(func)
    def run(*args, **more):
        with at(bpy.context.area):
            return func(*args, **more)
    return run


def reset():
    """Forget all views but the present one. The add-on stops, or another file opens."""
    for one in _all:
        one.kept = {0: one.d}
    _state.update(key=0, claimed=False)
