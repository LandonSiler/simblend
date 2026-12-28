# SPDX-License-Identifier: GPL-3.0-or-later
"""The clock of a simulated board. It counts simulated time, and does not follow the clock on the wall."""
from _board import board

_WRAP = 1 << 30


def sleep(seconds):
    board.pass_time(seconds * 1e6)


def sleep_ms(ms):
    board.pass_time(ms * 1e3)


def sleep_us(us):
    board.pass_time(us)


def ticks_us():
    board.pass_time(1)
    return int(board.now) % _WRAP


def ticks_ms():
    board.pass_time(1)
    return int(board.now // 1000) % _WRAP


def ticks_cpu():
    return ticks_us()


def ticks_add(ticks, delta):
    return (ticks + delta) % _WRAP


def ticks_diff(a, b):
    return ((a - b + _WRAP // 2) % _WRAP) - _WRAP // 2


def time():
    board.pass_time(1)
    return int(board.now // 1000000)


def time_ns():
    return int(board.now) * 1000


def monotonic():
    return board.now / 1e6


perf_counter = monotonic


def gmtime(seconds=None):
    """Counts from the first of January 2000, as a board without a set clock does."""
    s = int(board.now // 1000000 if seconds is None else seconds)
    days, rest = divmod(s, 86400)
    year, month, ahead = 2000, 1, days
    while True:
        leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        if ahead < 365 + leap:
            break
        ahead, year = ahead - 365 - leap, year + 1
    lengths = [31, 28 + leap, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    day = ahead
    while day >= lengths[month - 1]:
        day, month = day - lengths[month - 1], month + 1
    return year, month, day + 1, rest // 3600, rest // 60 % 60, rest % 60, (days + 5) % 7, ahead + 1


localtime = gmtime


def mktime(t):
    days = sum(365 + (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) for y in range(2000, t[0]))
    leap = t[0] % 4 == 0 and (t[0] % 100 != 0 or t[0] % 400 == 0)
    days += sum([31, 28 + leap, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][:t[1] - 1]) + t[2] - 1
    return days * 86400 + t[3] * 3600 + t[4] * 60 + t[5]
