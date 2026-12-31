# SPDX-License-Identifier: GPL-3.0-or-later
"""What the pins of a board do over time.

A brain gets the seconds since the start and a way to read the volts on a pin, and answers with what
each pin does: {pin: (how, share)}. how is 'IN' for one that only listens, 'UP' for one with its pull-up
on and 'OUT' for one that drives, and share is the part of the time that it is high. Rules is the
simple brain with one rule for each pin. Other add-ons bring brains that run code: API.md tells how.
"""
import math

import bpy

MODES = (
    ('INPUT', "Input", "High-impedance input. Draws almost no current"),
    ('PULLUP', "Input, Pulled Up", "Input with the internal pull-up resistor, which holds it high. For a button to GND"),
    ('HIGH', "On", "Drives the pin to the logic voltage of the board"),
    ('LOW', "Off", "Drives the pin to GND"),
    ('BLINK', "Blink", "Toggles at a fixed interval"),
    ('PWM', "PWM", "Pulse-width modulation. The duty cycle sets brightness or speed"),
    ('FADE', "Fade", "Ramps the duty cycle up and down"),
    ('RULE', "Follow a Rule", "On while another pin is above or below a threshold voltage"),
    ('FOLLOW', "Follow a Pin", "PWM proportional to the voltage on another pin, such as a potentiometer or a sensor"),
)
DRIVES = {'HIGH', 'LOW', 'BLINK', 'PWM', 'FADE', 'RULE', 'FOLLOW'}
PULSES = {'PWM', 'FADE', 'FOLLOW'}


def makers():
    """{key: maker} of the add-ons that can run a board. They add themselves, in any order of loading."""
    table = getattr(bpy.types.WindowManager, 'flow_brains', None)
    if table is None:
        table = bpy.types.WindowManager.flow_brains = {}
    return table


def maker_of(obj):
    return makers().get(obj.flow_bench.brain) if obj.flow_bench.brain else None


def by_rules(obj):
    """Whether the pin rules say what a board does: no program runs it, or one that was made from them."""
    maker = maker_of(obj)
    return maker is None or hasattr(maker, 'follows') and maker.follows(obj)


def adopt(objs):
    """Give the boards of a ready-made circuit the program that does what their pin rules say, so that their code shows what they do."""
    for maker in makers().values():
        if hasattr(maker, 'adopt'):
            for obj in objs:
                if obj.flow_bench.kind == 'CONTROLLER':
                    maker.adopt(obj)
            return


def key_of(obj):
    """Changes whenever the program of a board does, so that live mode takes the new one."""
    maker = maker_of(obj)
    return (obj.flow_bench.brain, maker.key(obj)) if maker else None


def make(obj, board):
    """What runs a board now."""
    maker = maker_of(obj)
    if maker is None:
        return Rules(obj.flow_bench.pins, board.logic)
    try:
        return maker.make(obj, board)
    except Exception as err:       # code of another add-on must not stop the simulation
        return Broken(f"its program can't start: {err}")


def prepare(scene):
    """Let programs get ready, for a run that can't wait and see."""
    for obj in scene.objects:
        if obj.type == 'MESH' and obj.flow_bench.brain:
            maker = maker_of(obj)
            if hasattr(maker, 'prepare'):
                maker.prepare(obj)


def restart(scene):
    """Tell the add-ons that everything begins again."""
    for obj in scene.objects:
        if obj.type == 'MESH' and obj.flow_bench.brain:
            maker = maker_of(obj)
            if hasattr(maker, 'restart'):
                maker.restart(obj)


class Broken:
    """A board that does nothing, and says why."""

    def __init__(self, text):
        self.text = text

    def think(self, _clock, _read):
        return {}

    def findings(self):
        return [(True, self.text)]


class Rules:
    """rows: one object for each pin with the settings of FlowPin. logic: volts of the board."""

    def __init__(self, rows, logic):
        self.rows, self.logic = list(rows), logic
        self.linked = None      # labels of the pins with something plugged in, when somebody knows them

    def think(self, clock, read):
        return {row.name: self._one(row, clock, read) for row in self.rows if row.name}

    def _read(self, read, name):
        """The volts at a pin. With nothing plugged in, its pull-up holds it high."""
        if self.linked is not None and name not in self.linked and any(r.name == name and r.mode == 'PULLUP' for r in self.rows):
            return self.logic
        return read(name)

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
            volts = self._read(read, row.source)
            share = float(volts > row.volts if row.when == 'ABOVE' else volts < row.volts)
        elif mode == 'FOLLOW':
            share = self._read(read, row.source) / self.logic
        share = min(max(share, 0.0), 1.0)
        return 'OUT', 1.0 - share if row.flipped else share
