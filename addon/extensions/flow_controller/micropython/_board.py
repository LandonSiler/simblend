# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs a MicroPython program on simulated pins, in step with the simulation.

Time here is counted and not measured: it goes on when the program sleeps, and a little with every line and pin it
uses. When it reaches the moment that the simulation has got to, the program stands still until the next request.
A request is one line: the time in microseconds, then the volts of every pin ("n" for one with nothing plugged in), then
perhaps ">" and text that the user sent, two hexadecimal digits for each byte.
The answer is one line of JSON: "p" pins as [number, mode, share of the time high], "s" what was printed, "n" notes,
"e" [line, message] of an error, "w" when it looked for text and there was none, "h" when the program is over.
"""
import json
import os
import sys

LINE, CALL = 2, 5           # microseconds that a line of code and the use of a pin take, about as on an ESP32
MOST = 60000                # lines in one step, before the clock jumps ahead


class Stop(BaseException):
    """The simulation has closed the program."""


class Board:
    def __init__(self):
        self.now = self.until = self.since = 0
        self.volts, self.pins, self.said, self.notes = {}, {}, [], []
        self.order, self.caps, self.logic, self.chip = [], {}, 3.3, ""
        self.timers, self.wakes, self.error, self.lines = [], [], None, 0
        self.busy = False       # while a handler runs, no other one starts
        self.file, self.halted, self.first = "", False, True
        self.typed, self.hungry = "", False

    # ---- talking to the simulation

    def answer(self):
        span = max(self.now - self.since, 1)
        rows = [[n, p.how(), p.share(self.now, span)] for n, p in self.pins.items()]
        out = {'p': rows, 's': "".join(self.said), 'n': self.notes}
        if self.error:
            out['e'] = self.error
        if self.hungry:
            out['w'] = 1
        if self.halted and not self.timers and not any(p.wakes() for p in self.pins.values()):
            out['h'] = 1
        self.said, self.notes, self.hungry = [], [], False
        self.out.write(json.dumps(out) + "\n")
        self.out.flush()

    def wait(self):
        """Answer, then stand still until the simulation asks for more."""
        if not self.first:
            self.answer()
        self.first = False
        line = self.ask.readline()
        if not line:
            raise Stop
        line, _, typed = line.partition(">")
        self.typed += bytes.fromhex(typed.strip()).decode("utf-8", "replace")
        words = line.split()
        self.since, self.until = self.now, int(words[0])
        self.volts = {n: None if w == "n" else float(w) for n, w in zip(self.order, words[1:])}
        self.lines = 0
        for pin in list(self.pins.values()):
            pin.look()

    def pass_time(self, us):
        """Let time go by, with all that happens meanwhile."""
        end = self.now + max(int(us), 0)
        while True:
            due = min((t.due for t in self.timers), default=None) if not self.busy else None
            goal = end if due is None else min(end, max(due, self.now))
            while self.until < goal:        # the step ends before
                self.now = max(self.now, self.until)
                self.wait()
                self.handle()
            self.now = goal
            if due is not None and due <= goal:
                self.ring()
                end = max(end, self.now)
                continue
            if self.now >= end:
                break
        if self.now >= self.until:
            self.wait()
            self.handle()

    def ring(self):
        for timer in [t for t in self.timers if t.due <= self.now]:
            if timer.again:
                timer.due += timer.period
                if timer.due <= self.now:       # it can't keep up
                    timer.due = self.now + timer.period
            else:
                self.timers.remove(timer)
            self.call(timer.callback, timer)

    def handle(self):
        """Call the handlers of pins that changed."""
        while self.wakes and not self.busy:
            handler, pin = self.wakes.pop(0)
            self.call(handler, pin)

    def call(self, handler, what):
        if handler is None:
            return
        self.busy = True
        try:
            handler(what)
        finally:
            self.busy = False

    def trace(self, frame, event, _arg):
        if frame.f_code.co_filename != self.file:
            return None
        if event == 'line':
            self.lines += 1
            if self.lines > MOST:
                self.note("fast", "The program runs through more lines than fit into one step, so its clock jumps ahead. A lower "
                                  "Seconds per Second, or a sleep in the loop, helps")
                self.pass_time(max(self.until - self.now, 0) + 1)
            elif self.now + LINE >= self.until:
                self.pass_time(LINE)
            else:
                self.now += LINE
                if self.timers and not self.busy and min(t.due for t in self.timers) <= self.now:
                    self.ring()
        return self.trace

    told = set()

    def note(self, key, text):
        if key not in self.told:
            self.told.add(key)
            self.notes.append(text)

    # ---- pins

    def number(self, name):
        """The GPIO number of a pin by its number or its print."""
        if isinstance(name, int):
            n = name
        else:
            text = str(name).upper()
            n = self.names.get(text)
            if n is None and text.removeprefix("GPIO").removeprefix("IO").removeprefix("P").isdigit():
                n = int(text.removeprefix("GPIO").removeprefix("IO").removeprefix("P"))
        if n not in self.caps:
            raise ValueError(f"invalid pin: this board has no pin {name}")
        return n

    def write(self, text):
        self.said.append(text)
        if len(self.said) > 4000:
            self.said = ["".join(self.said)[-20000:]]
        return len(text)


board = Board()


class Out:
    encoding = "utf-8"

    def write(self, text):
        return board.write(text)

    def flush(self):
        pass

    def isatty(self):
        return False


class In:
    """What the user types. A program that wants to read waits for it, while time goes on."""

    encoding = "utf-8"

    def any(self):
        board.hungry |= not board.typed
        return len(board.typed)

    def _take(self, size):
        while len(board.typed) < size:
            board.hungry = True
            board.pass_time(max(board.until - board.now, 1))
        text, board.typed = board.typed[:size], board.typed[size:]
        return text

    def read(self, size=1):
        return self._take(size if size and size > 0 else max(len(board.typed), 1))

    def readline(self):
        while "\n" not in board.typed:
            board.hungry = True
            board.pass_time(max(board.until - board.now, 1))
        return self._take(board.typed.index("\n") + 1)

    def readinto(self, into):
        data = self.read(len(into)).encode()[:len(into)]
        into[:len(data)] = data
        return len(data)

    @property
    def buffer(self):
        return Bytes()

    def fileno(self):
        return 0


class Bytes(In):
    def read(self, size=1):
        return super().read(size).encode()

    def readline(self):
        return super().readline().encode()


def ask_for(prompt=""):
    """input()"""
    board.write(str(prompt))
    line = sys.stdin.readline().rstrip("\r\n")
    board.write(line + "\n")
    return line


def where(err, name):
    """[line, message] of an error in the program."""
    line, tb = 0, err.__traceback__
    while tb:
        if tb.tb_frame.f_code.co_filename == name:
            line = tb.tb_lineno
        tb = tb.tb_next
    if isinstance(err, SyntaxError) and err.filename == name:
        line = err.lineno or 0
        return [line, f"SyntaxError: {err.msg}"]
    return [line, f"{type(err).__name__}: {err}"]


def main():
    facts = json.loads(sys.argv[1])
    board.ask = os.fdopen(os.dup(0), "r", encoding="utf-8")
    board.out = os.fdopen(os.dup(1), "w", encoding="utf-8")
    sys.stdout = sys.stderr = Out()
    import builtins
    sys.stdin, builtins.input = In(), ask_for
    board.order = [row[0] for row in facts['pins']]
    board.caps = {n: caps for n, caps, _labels in facts['pins']}
    board.names = {label.upper(): n for n, _caps, labels in facts['pins'] for label in labels}
    board.logic, board.chip, board.led, board.hot = facts['logic'], facts['chip'], facts['led'], facts['pwm']
    board.file = facts['name']
    with open(facts['path'], encoding="utf-8") as file:
        code = file.read()
    import importlib.util
    import machine
    # Python has its own clock built in, so ours has to be put in its place by hand
    spec = importlib.util.spec_from_file_location("time", os.path.join(os.path.dirname(os.path.abspath(__file__)), "time.py"))
    own = sys.modules['time'] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(own)
    for name, module in (('umachine', machine), ('utime', own)):
        sys.modules[name] = module
    for name in ('json', 'random', 'os', 'sys', 're', 'struct', 'binascii', 'collections', 'errno', 'io', 'hashlib', 'heapq', 'socket'):
        try:
            sys.modules['u' + name] = __import__(name)
        except ImportError:
            pass
    import asyncio
    import gc
    sys.modules.pop('select', None)
    import poll
    sys.modules['select'] = sys.modules['uselect'] = poll
    sys.modules['uasyncio'] = asyncio
    gc.mem_free = lambda: 100000
    gc.mem_alloc = lambda: 50000
    sys.path = [p for p in sys.path if p]
    space = {'__name__': "__main__", '__file__': board.file}
    try:
        board.wait()
        try:
            compiled = compile(code, board.file, "exec")
            sys.settrace(board.trace)
            exec(compiled, space)
        except Stop:
            raise
        except machine.Reset as err:
            board.error = [0, str(err)]
        except SystemExit:
            pass
        except BaseException as err:
            board.error = where(err, board.file)
        sys.settrace(None)
        board.halted = True
        # Timers and pin handlers go on after the last line, as on a real board
        while True:
            try:
                sys.settrace(board.trace)
                board.pass_time(1000000)
            except Stop:
                raise
            except BaseException as err:
                if board.error is None:
                    board.error = where(err, board.file)
                board.timers.clear()
            finally:
                sys.settrace(None)
    except Stop:
        pass


if __name__ == "__main__":
    sys.modules['_board'] = sys.modules['__main__']
    main()
