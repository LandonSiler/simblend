# SPDX-License-Identifier: GPL-3.0-or-later
"""What the pins of a board do over time.

A brain gets the seconds since the start and a way to read the volts on a pin, and answers with what
each pin does: {pin: (how, share)}. how is 'IN' for one that only listens, 'UP' for one with its pull-up
on and 'OUT' for one that drives, and share is the part of the time that it is high. Rules is the
simple brain with one rule for each pin. One that runs real code can take its place.
"""
import math

MODES = (
    ('INPUT', "Input", "Only listens. Takes next to no current"),
    ('PULLUP', "Input, Pulled Up", "Listens, and rests at high through a weak resistor inside. For a button that leads to GND"),
    ('HIGH', "On", "Gives the full volts of the board"),
    ('LOW', "Off", "Connects to GND"),
    ('BLINK', "Blink", "On and off, again and again"),
    ('PWM', "PWM", "Fast pulses. The share of the time that it is on sets how bright or how fast"),
    ('FADE', "Fade", "Swells up and down with PWM"),
    ('RULE', "Follow a Rule", "On while another pin is above or below some volts"),
    ('FOLLOW', "Follow a Pin", "PWM that grows with the volts on another pin, as with a knob or a sensor"),
)
DRIVES = {'HIGH', 'LOW', 'BLINK', 'PWM', 'FADE', 'RULE', 'FOLLOW'}
PULSES = {'PWM', 'FADE', 'FOLLOW'}


class Rules:
    """rows: one object for each pin with the settings of FlowPin. logic: volts of the board."""

    def __init__(self, rows, logic):
        self.rows, self.logic = list(rows), logic

    def think(self, clock, read):
        return {row.name: self._one(row, clock, read) for row in self.rows if row.name}

    def _one(self, row, clock, read):
        mode, share = row.mode, 0.0
        if mode == 'INPUT':
            return 'IN', 0.0
        if mode == 'PULLUP':
            return 'UP', 0.0
        if mode == 'HIGH':
            share = 1.0
        elif mode == 'BLINK':
            share = float((clock + 1e-9) % max(row.seconds, 1e-3) < row.duty / 100 * row.seconds)
        elif mode == 'PWM':
            share = row.duty / 100
        elif mode == 'FADE':
            share = row.duty / 100 * (0.5 - 0.5 * math.cos(2 * math.pi * clock / max(row.seconds, 1e-3)))
        elif mode == 'RULE':
            volts = read(row.source)
            share = float(volts > row.volts if row.when == 'ABOVE' else volts < row.volts)
        elif mode == 'FOLLOW':
            share = read(row.source) / self.logic
        share = min(max(share, 0.0), 1.0)
        return 'OUT', 1.0 - share if row.flipped else share
