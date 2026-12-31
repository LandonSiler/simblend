# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs a program beside Blender and keeps it in step with the simulation.

A program can't be turned back, but live mode goes back whenever the user does. So everything that a program was asked is
kept in a log. To get back to an earlier moment, the program starts over and hears the same again, which gives the same
result, because its clock only counts what the log says. After many minutes that would take too long, and the log would
fill the memory. Then the program can't go back any more, and simply goes on from where it is.
"""
import json
import os
import queue
import subprocess
import sys
import threading
import weakref

from .sketch import HIDE

PATIENCE = 4.0              # seconds of real time for one step, before a program counts as stuck
MOST_TEXT = 20000
MOST_ROWS, REPLAY = 60000, 20000     # how much a log keeps, and how much of it is heard again to go back
_running = weakref.WeakSet()    # the programs that have a process now
_stuck = {}                 # {key: text} of programs that never answered, so that they do not freeze Blender again


def python():
    """The Python that comes with Blender. sys.executable is Blender itself."""
    name = os.path.basename(sys.executable or "").lower()
    if name.startswith("python"):
        return sys.executable
    folder = os.path.join(sys.prefix, "bin")
    names = ["python.exe"] if sys.platform == "win32" else [f"python{sys.version_info[0]}.{sys.version_info[1]}", "python3", "python"]
    return next((p for p in (os.path.join(folder, n) for n in names) if os.path.isfile(p)), None)


class _Process:
    def __init__(self, command):
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        self.child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, **HIDE)
        self.rows = queue.Queue()
        self.place, self.us = 0, 0      # the row of the log that comes next, and the last time that the program was told
        threading.Thread(target=self._listen, args=(self.child.stdout, self.rows), daemon=True).start()
        self.end = weakref.finalize(self, _kill, self.child)

    @staticmethod
    def _listen(pipe, rows):
        try:
            for row in pipe:
                rows.put(row)
        except (OSError, ValueError):
            pass
        rows.put(None)

    def ask(self, lines):
        self.child.stdin.write("".join(f"{line}\n" for line in lines).encode())
        self.child.stdin.flush()

    def hear(self, seconds):
        row = self.rows.get(timeout=seconds)
        if row is None:
            raise EOFError
        return json.loads(row)

    def close(self):
        self.end()


def _kill(child):
    try:
        child.kill()
        child.wait(1)
    except (OSError, subprocess.TimeoutExpired):
        pass
    for pipe in (child.stdin, child.stdout):
        try:
            pipe.close()
        except OSError:
            pass


class Log:
    """[(what a program was asked, its answer)], and which of it is still there."""

    def __init__(self):
        self.rows, self.first, self.notes = [], 0, []       # notes: [(row, text)]
        self.whole = True           # whether a new process gets to the end of it by hearing all of it
        self.family = object()      # shared by logs that began as the same one

    def __len__(self):
        return self.first + len(self.rows)

    def add(self, line, answer):
        self.notes += [(len(self), text) for text in answer['n']]
        self.rows.append((line, answer))
        if len(self.rows) > MOST_ROWS:
            drop = MOST_ROWS // 3
            del self.rows[:drop]
            self.first, self.whole = self.first + drop, False
            self.notes = self.notes[-200:]

    def until(self, at):
        """A copy that ends sooner, for another way than last time. The old log stays for the states that need it."""
        new = Log()
        new.rows, new.first = self.rows[:max(at - self.first, 0)], min(self.first, at)
        new.notes, new.whole, new.family = [n for n in self.notes if n[0] < at], self.whole, self.family
        return new

    def far(self, at):
        return not self.whole or at > REPLAY


class Program:
    """A brain for a board, as SimBlend wants it. pins: {label: number of its GPIO}, order: the numbers that are told."""

    timed = True

    def __init__(self, key, command, pins, notes=()):
        self.key, self.command, self.pins, self.fixed = key, command, pins, list(notes)
        self.order = list(dict.fromkeys(pins.values()))
        self.label = {}
        for label, n in pins.items():
            self.label.setdefault(n, []).append(label)
        self.log = Log()        # shared by every state that is a part of it
        self.at = 0             # how much of the log has happened for this program
        self.shift = 0          # microseconds that the program is ahead, after it could not go back
        self.last, self.zero = None, None       # seconds of the simulation at the last step, and when the board started
        self.typed = []         # [(second, text)] that the user sends, in the order of their time
        self.over, self.hungry = None, False    # the second at which the program ended, and whether it waits for text
        self.does, self.process, self.trouble = {}, None, _stuck.get(key)

    rules = None        # the pin rules that this program was made from. They answer for the first moment, before it has begun

    # ---- what the simulation calls

    def think(self, clock, read):
        if self.zero is None:
            self.zero = clock
        if self.trouble or self.last is not None and clock <= self.last:
            if self.rules and clock <= self.zero and not self.trouble:
                self.rules.linked = self.linked
                return self.rules.think(clock, read)
            return self.does
        volts = {}
        for label, n in self.pins.items():
            value = self._volts(read, label)
            if value is not None:
                volts[n] = value
        asked = " ".join(f"{volts[n]:.4g}" if n in volts else "n" for n in self.order)
        text = "".join(text for when, text in self.typed if (-1.0 if self.last is None else self.last) < when <= clock)
        out = self._step(clock, f"{asked} >{text.encode().hex()}" if text else asked)
        self.last = clock
        if out is not None:
            self.hungry = 'w' in out
            if 'h' in out and self.over is None:
                self.over = clock
            self.does = self._read(out)
        return self.does

    linked = None       # labels of the pins with something plugged in, when the add-on knows them

    def _volts(self, read, label):
        return read(label) if self.linked is None or label in self.linked else None

    def _read(self, out):
        does = {}
        for n, how, share in out['p']:
            for label in self.label.get(n, ()):
                does[label] = how, share
        return does

    def _step(self, clock, volts):
        if len(self.log) > self.at >= self.log.first:
            line, out = self.log.rows[self.at - self.log.first]
            if line == f"{round((clock - self.zero) * 1e6) + self.shift} {volts}":      # nothing is new, so neither is the answer
                self.at += 1
                return out
        if len(self.log) > self.at:
            self.log = self.log.until(self.at)
        try:
            if self.process is None or self.process.place != self.at:
                self._catch_up(clock)
            us = round((clock - self.zero) * 1e6) + self.shift
            line = f"{us} {volts}"
            self.process.ask([line])
            out = self.process.hear(PATIENCE)
        except queue.Empty:
            self._fail("is stuck in a loop that never waits and never uses a pin. Add a delay or a sleep to it", True)
            return None
        except (EOFError, OSError, ValueError):
            code = self.process.child.poll() if self.process else None
            self._fail("crashed. That often comes from writing past the end of an array" + (f" (code {code})" if code else ""))
            return None
        self.log.add(line, out)
        self.at += 1
        self.process.place, self.process.us = self.at, us
        return out

    def _catch_up(self, clock):
        """Bring a process to where this program is."""
        if self.log.far(self.at):
            if self.process and self.process.child.poll() is None:      # it goes on, a little later than it thinks
                self.shift = self.process.us + 1000 - round((clock - self.zero) * 1e6)
                self.log = self.log.until(self.at)
                self.log.whole, self.process.place = False, self.at
                return
            self.log, self.at, self.zero, self.shift = Log(), 0, clock, 0
        self._drop()
        self.process = _Process(self.command)
        _running.add(self)
        lines = [row[0] for row in self.log.rows[:self.at]]
        for k in range(0, len(lines), 200):     # not all at once, or both sides wait for each other
            part = lines[k:k + 200]
            self.process.ask(part)
            for _line in part:
                self.process.hear(PATIENCE)
        self.process.place = self.at

    def _fail(self, text, keep=False):
        self.trouble = text
        if keep:
            _stuck[self.key] = text
        self._drop()

    def _drop(self):
        if self.process:
            self.process.close()
            self.process = None
        _running.discard(self)

    def off(self, clock):
        """Without power the program starts over."""
        if self.at or self.zero is not None:
            self._drop()
            self.log, self.at, self.last, self.zero, self.shift, self.does = Log(), 0, None, None, 0, {}
            self.over, self.hungry = None, False
            self.trouble = _stuck.get(self.key)

    def state(self):
        return self.key, self.log, self.at, self.last, self.zero, self.does, self.trouble, self.shift, self.over, self.hungry

    def adopt(self, state):
        if state[0] != self.key:        # a new program was loaded, so it starts now
            self.zero = state[3]
            return
        _key, log, at, self.last, self.zero, self.does, self.trouble, self.shift, self.over, self.hungry = state
        same = self.process is not None and self.log is log and self.process.place >= at      # it can be ahead, for the log knows the way
        far, own = log.far(at), self.log.family
        self.log, self.at = log, at
        if same or far and self.process and own is log.family:
            return
        self._drop()
        # The one of the simulation before this one is just as far, or at least the same program
        near = [p for p in _running if p is not self and p.key == self.key and p.process and p.log.family is log.family]
        found = next((p for p in near if p.log is log and p.process.place >= at), near[0] if far and near else None)
        if found:
            self.process, found.process = found.process, None
            _running.discard(found)
            _running.add(self)

    def findings(self):
        out = list(self.fixed)
        if self.trouble:
            out.append((True, f"its program {self.trouble}"))
        for at, text in self.log.notes:
            if at < self.at:
                out += [(False, f"says: {row}") for row in text.split("\n") if row]
        error = self.error()
        if error:
            out.append((True, f"its program stopped in line {error[0]}: {error[1]}" if error[0] else f"its program stopped: {error[1]}"))
        return list(dict.fromkeys(out))

    def error(self):
        at = self.at - self.log.first
        return self.log.rows[at - 1][1].get('e') if 0 < at <= len(self.log.rows) else None

    def said(self, clock=None):
        """What the program printed, up to a moment of the simulation."""
        out, size = [], 0
        until = None if clock is None or self.zero is None else (clock - self.zero) * 1e6 + 1 + self.shift
        rows = self.log.rows
        for k in range((self.at - self.log.first if clock is None else len(rows)) - 1, -1, -1):
            line, answer = rows[k]
            if answer['s'] and (until is None or int(line.partition(" ")[0]) <= until):
                out.append(answer['s'])
                size += len(answer['s'])
                if size > MOST_TEXT:
                    break
        text = "".join(reversed(out))[-MOST_TEXT:]
        try:        # a sketch prints bytes, and what is not plain English takes more than one
            return text if text.isascii() else text.encode("latin-1").decode()
        except UnicodeError:
            return text

    def close(self):
        self._drop()


class Waiting:
    """Stands in while a program is compiled or not allowed yet."""

    def __init__(self, text, serious=False):
        self.text, self.serious = text, serious

    def think(self, _clock, _read):
        return {}

    def findings(self):
        return [(self.serious, self.text)]


def forget(key):
    _stuck.pop(key, None)


def close_all():
    for program in list(_running):
        program.close()
