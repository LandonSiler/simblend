# SPDX-License-Identifier: GPL-3.0-or-later
"""The pins of a simulated board, with the names that MicroPython gives them."""
from _board import CALL, board

PWRON_RESET, HARD_RESET, WDT_RESET, DEEPSLEEP_RESET, SOFT_RESET = 1, 2, 3, 4, 5


class Reset(BaseException):
    pass


class _State:
    """What one pin does, whoever set it."""

    def __init__(self, n):
        self.n, self.mode, self.level, self.pull, self.duty = n, 'IN', 0, None, None
        self.high, self.at, self.turns = 0.0, board.now, 0
        self.read, self.handler, self.trigger, self.owner = 0, None, 0, None
        self.look()

    def how(self):
        if self.duty is not None or self.mode == 'OUT':
            return 'OUT'
        if self.mode == 'OPEN':
            return 'UP' if self.level and self.pull == 1 else 'IN' if self.level else 'OUT'
        return 'UP' if self.pull == 1 else 'IN'

    def now(self):
        return self.duty if self.duty is not None else float(self.level)

    def share(self, now, span):
        """Its level, or the share of the time that it was high where it changed more than once."""
        self.count(now)
        out = self.now() if self.turns < 2 else self.high / span
        self.high, self.turns = 0.0, 0
        return round(min(max(out, 0.0), 1.0), 5)

    def count(self, now):
        self.high += self.now() * (now - max(self.at, board.since))
        self.at = now

    def set(self, level=None, duty=None):
        self.count(board.now)
        old = self.now()
        if level is not None:
            self.level = int(bool(level))
        self.duty = duty
        if self.now() != old and (self.duty is None or old in (0.0, 1.0) and duty in (0.0, 1.0)):
            self.turns += 1

    def wakes(self):
        return self.handler is not None

    def look(self):
        """Read the pin. Between low and high it stays what it was, like a real input."""
        volts, old = board.volts.get(self.n), self.read
        if volts is None:
            self.read = int(self.pull == 1)
        elif volts > 0.6 * board.logic:
            self.read = 1
        elif volts < 0.3 * board.logic:
            self.read = 0
        if self.handler and self.read != old and self.trigger & (2 if self.read else 1):
            board.wakes.append((self.handler, self.owner))


def _state(name):
    n = board.number(name.n if isinstance(name, Pin) else name)
    if 'F' in board.caps[n]:
        raise ValueError(f"pin {name} belongs to the memory chip")
    if n not in board.pins:
        board.pins[n] = _State(n)
    return board.pins[n]


class Pin:
    IN, OUT, OPEN_DRAIN = 1, 3, 7
    PULL_UP, PULL_DOWN = 1, 2
    IRQ_FALLING, IRQ_RISING = 1, 2
    IRQ_LOW_LEVEL, IRQ_HIGH_LEVEL = 4, 5
    DRIVE_0, DRIVE_1, DRIVE_2, DRIVE_3 = 0, 1, 2, 3

    def __init__(self, id, mode=-1, pull=-1, *, value=None, drive=None, hold=None, alt=-1):
        self._pin = _state(id)
        self.n = self._pin.n
        self._pin.owner = self
        self.init(mode, pull, value=value)

    def init(self, mode=-1, pull=-1, *, value=None, drive=None, hold=None, alt=-1):
        p = self._pin
        if mode not in (-1, None):
            if mode != self.IN and 'D' not in board.caps[p.n]:
                raise ValueError(f"pin {p.n} can only be an input")
            p.count(board.now)
            p.mode, p.duty = {self.IN: 'IN', self.OUT: 'OUT', self.OPEN_DRAIN: 'OPEN'}[mode], None
        if pull != -1:
            p.pull = pull
        if value is not None:
            p.set(value)
        p.look()
        board.pass_time(CALL)

    def value(self, x=None):
        p = self._pin
        if x is None:
            board.pass_time(CALL)
            return p.level if p.mode == 'OUT' else p.read
        p.set(x)
        board.pass_time(CALL)
        return None

    __call__ = value

    def on(self):
        self.value(1)

    high = on

    def off(self):
        self.value(0)

    low = off

    def toggle(self):
        self.value(not self._pin.level)

    def irq(self, handler=None, trigger=3, *, priority=1, wake=None, hard=False):
        self._pin.handler, self._pin.trigger = handler, trigger
        return self

    def __repr__(self):
        return f"Pin({self.n})"


class Signal:
    def __init__(self, pin, *more, invert=False, **options):
        self._pin, self._turned = pin if isinstance(pin, Pin) else Pin(pin, *more, **options), invert

    def value(self, x=None):
        if x is None:
            return self._pin.value() ^ self._turned
        self._pin.value(bool(x) ^ self._turned)
        return None

    __call__ = value

    def on(self):
        self.value(1)

    def off(self):
        self.value(0)


class ADC:
    ATTN_0DB, ATTN_2_5DB, ATTN_6DB, ATTN_11DB = 0, 1, 2, 3
    WIDTH_9BIT, WIDTH_10BIT, WIDTH_11BIT, WIDTH_12BIT = 9, 10, 11, 12

    def __init__(self, pin, *, atten=3, sample_ns=None):
        if board.chip.startswith("ESP8266") and pin == 0:
            pin = "A0"
        self._pin, self._bits, self._atten = _state(pin), 10 if board.chip.startswith(("ESP8266", "ATmega")) else 12, atten
        if 'A' not in board.caps[self._pin.n]:
            raise ValueError(f"pin {self._pin.n} can't measure volts")

    def _share(self):
        full = {0: 0.95, 1: 1.25, 2: 1.75}.get(self._atten, board.logic) if board.chip.startswith("ESP32") else board.logic
        volts = board.volts.get(self._pin.n) or 0.0
        board.pass_time(100)
        return min(max(volts / full, 0.0), 1.0), volts

    def read(self):
        return round(self._share()[0] * (2 ** self._bits - 1))

    def read_u16(self):
        return round(self._share()[0] * 65535)

    def read_uv(self):
        return round(self._share()[1] * 1e6)

    def atten(self, value):
        self._atten = value

    def width(self, value):
        self._bits = value if value >= 9 else 9 + value

    init = lambda self, **options: None


class PWM:
    def __init__(self, dest, freq=None, duty=None, *, duty_u16=None, duty_ns=None, invert=False):
        self._pin, self._freq = _state(dest), freq or 5000
        if 'D' not in board.caps[self._pin.n]:
            raise ValueError(f"pin {self._pin.n} can only be an input")
        self._share = 0.5 if duty is None and duty_u16 is None and duty_ns is None else 0.0
        self.init(freq, duty, duty_u16=duty_u16, duty_ns=duty_ns)

    def init(self, freq=None, duty=None, *, duty_u16=None, duty_ns=None):
        if freq is not None:
            self._freq = freq
        if duty is not None:
            self._share = duty / 1023
        if duty_u16 is not None:
            self._share = duty_u16 / 65535
        if duty_ns is not None:
            self._share = duty_ns * self._freq / 1e9
        self._pin.set(duty=min(max(self._share, 0.0), 1.0))
        board.pass_time(CALL)

    def freq(self, value=None):
        if value is None:
            return self._freq
        self._freq = value
        return None

    def duty(self, value=None):
        return round(self._share * 1023) if value is None else self.init(duty=value)

    def duty_u16(self, value=None):
        return round(self._share * 65535) if value is None else self.init(duty_u16=value)

    def duty_ns(self, value=None):
        return round(self._share / self._freq * 1e9) if value is None else self.init(duty_ns=value)

    def deinit(self):
        self._pin.set(0)


class Timer:
    ONE_SHOT, PERIODIC = 0, 1

    def __init__(self, id=-1, **options):
        self.period, self.again, self.callback, self.due = 0, True, None, 0
        if options:
            self.init(**options)

    def init(self, *, mode=1, period=-1, freq=None, callback=None, tick_hz=1000, hard=False):
        self.deinit()
        self.period = max(int(1e6 / freq) if freq else int(period * 1e6 / tick_hz), 50)
        self.again, self.callback, self.due = mode == self.PERIODIC, callback, board.now + self.period
        board.timers.append(self)

    def deinit(self):
        if self in board.timers:
            board.timers.remove(self)


class WDT:
    def __init__(self, id=0, timeout=5000):
        pass

    def feed(self):
        pass


class RTC:
    def __init__(self, id=0):
        pass

    def datetime(self, value=None):
        import time
        t = time.localtime()
        return (t[0], t[1], t[2], t[6], t[3], t[4], t[5], 0) if value is None else None


def _missing(name):
    class Missing:
        def __init__(self, *_args, **_options):
            raise NotImplementedError(f"machine.{name} is not simulated. Only pins, ADC, PWM and timers are")
    Missing.__name__ = name
    return Missing


I2C, SoftI2C, SPI, SoftSPI, UART, TouchPad, DAC, I2S, SDCard = map(_missing, (
    "I2C", "SoftI2C", "SPI", "SoftSPI", "UART", "TouchPad", "DAC", "I2S", "SDCard"))


def freq(value=None):
    return {'E': 160000000, 'A': 16000000}.get(board.chip[:1], 16000000) if value is None else None


def reset():
    raise Reset("The program asked for a reset, which stops it here")


soft_reset = reset


def reset_cause():
    return PWRON_RESET


def unique_id():
    return b"\x00flow\x01"


def idle():
    board.pass_time(1000)


def lightsleep(ms=0):
    board.pass_time(ms * 1000)


def deepsleep(ms=0):
    raise Reset("The program went into deep sleep, which stops it here")


def disable_irq():
    old, board.busy = board.busy, True
    return old


def enable_irq(state=False):
    board.busy = state
    board.handle()


def time_pulse_us(pin, level, timeout=1000000):
    board.pass_time(timeout)
    return -2
