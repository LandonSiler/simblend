# SPDX-License-Identifier: GPL-3.0-or-later
"""select, for what the user types."""
import sys

from _board import board

POLLIN, POLLOUT, POLLERR, POLLHUP = 1, 4, 8, 16


class poll:
    def __init__(self):
        self.rows = {}

    def register(self, what, events=POLLIN | POLLOUT):
        self.rows[id(what)] = [what, events]

    modify = register

    def unregister(self, what):
        self.rows.pop(id(what), None)

    def _now(self):
        out = []
        for what, events in self.rows.values():
            ready = events & POLLOUT if what is not sys.stdin else 0
            if hasattr(what, 'any') and events & POLLIN and what.any():
                ready |= POLLIN
            if ready:
                out.append((what, ready))
        return out

    def poll(self, timeout=-1):
        end = None if timeout is None or timeout < 0 else board.now + int(timeout * 1000)
        while True:
            out = self._now()
            if out or end is not None and board.now >= end:
                board.pass_time(5)
                return out
            goal = max(board.until, board.now + 1)
            board.pass_time((goal if end is None else min(goal, end)) - board.now)

    def ipoll(self, timeout=-1, _flags=0):
        return iter(self.poll(timeout))


def select(reads, writes, errors, timeout=None):
    p = poll()
    for what in reads:
        p.register(what, POLLIN)
    for what in writes:
        p.register(what, POLLOUT)
    found = p.poll(-1 if timeout is None else timeout * 1000)
    return [w for w, how in found if how & POLLIN], [w for w, how in found if how & POLLOUT], []
