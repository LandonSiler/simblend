# SPDX-License-Identifier: GPL-3.0-or-later
"""The circuit check: which parts get too much, which get too little, and what to do about it.

Works on the values of a run. A finding is one line of text that begins with the name of its
part. SERIOUS in front marks one that could break something.
"""
import math

import numpy as np

from . import brain, components
from .batteries import short

SERIOUS = "!! "
CABLE_SECONDS = 10.0        # a cable warms up slowly, so a short surge does not count
HOT = 2.0                   # heat in a cable, next to the most it is safe at, that harms it
LOW, HIGH, BREAK = 0.9, 1.1, 1.2        # share of the rated volts: too weak, too strong, harmful
DROP = 0.05                 # share of the volts that a cable may use up


_rows = {'key': None, 'rows': []}


def rows(net):
    """[(serious, part name, text)] of the stored warnings, the serious ones first."""
    names = [o.name for o in net.id_data.objects if o.type == 'MESH' and o.flow_part.role != 'NONE']
    key = (net.warnings, tuple(names))
    if _rows['key'] != key:
        _rows.update(key=key, rows=parse(net.warnings.split("\n"), names))
    return _rows['rows']


def parse(lines, names):
    """[(serious, part name, text)] of warnings, the serious ones first."""
    # A name can begin with another name, so the longest one that fits is meant.
    names, out = sorted(names, key=len, reverse=True), []
    for line in dict.fromkeys(filter(None, lines)):
        serious, line = line.startswith(SERIOUS), line.removeprefix(SERIOUS)
        name = next((n for n in names if line.startswith((n + " ", n + ":"))), "")
        out.append((serious, name, line[len(name) + 1:].strip() if name else line))
    return sorted(out, key=lambda row: not row[0])


def level(found, name):
    """0 for a part that is fine, 1 for a mild finding and 2 for a serious one."""
    return max((2 if serious else 1 for serious, part, _text in found if part == name), default=0)


class Look:
    """One electric part with its values over the run."""

    def __init__(self, sim, part, rows, columns):
        self.sim, self.part, self.s, self.name = sim, part, part.obj.flow_part, part.obj.name
        self.rows, self.columns, self.out = rows, columns, []
        self.expected = max(sim.net.frames, 1)
        self.motors = ()

    def get(self, key):
        return np.abs(self.rows[:, self.columns.index(key)])

    def add(self, serious, text, when=None):
        """when: the frames that it is true for, to name the first one."""
        if when is not None:
            first = int(np.argmax(when))
            if first:
                text = f"{self.sim.since(self.sim.first + first)} {text}"
        self.out.append((SERIOUS if serious else "") + f"{self.name} {text}")

    def peaks(self):
        """The most amps within the pulses of a board, for each frame, of something on the breadboard."""
        rows = self.pins()
        return np.maximum(self.get('flow'), rows[:, :, 2].max(1)) if rows.size else self.get('flow')

    def pins(self):
        """(frames, legs, 4) with volts, amps, peak amps and source ohms of the legs on the breadboard."""
        if not self.part.bench:
            return np.zeros((0, 0, 4))
        mine = [k for k, (part, _leg, _spots) in enumerate(self.sim.legs()) if part is self.part]
        rows = self.sim.record['ELECTRIC'].get('pins', ())
        return np.array(rows)[:, mine] if len(rows) == len(self.rows) and mine else np.zeros((0, 0, 4))

    def often(self, when):
        """Whether something lasts longer than a passing dip."""
        return when.sum() >= max(0.1 * min(self.expected, len(when)), 1)

    def smooth(self, values, seconds):
        """The highest average over that many seconds."""
        wide = int(np.clip(round(seconds / self.sim.step_seconds), 1, self.expected))
        total = np.concatenate(([0.0], np.cumsum(values)))
        if len(values) < wide:
            return total[-1] / wide
        return float((total[wide:] - total[:-wide]).max() / wide)


def _volts(look, rated, what="is made for", still=None):
    """Too many or too few volts for something with a rated voltage."""
    volts = look.get('across')
    top = volts.max()
    if top > HIGH * rated:
        look.add(top > BREAK * rated, f"gets {short(top)} V but {what} {short(rated)} V. "
                 "Lower the voltage before it, for example with Step Down", volts > HIGH * rated)
    weak = (volts < LOW * rated) & (volts > 0.02 * rated)
    if look.part.bench and look.sim.pulse_hertz():
        weak[:] = False         # PWM turns it down on purpose
    if still is not None:
        weak &= still
    if look.often(weak):
        look.add(False, f"gets only {short(volts[weak].min())} V of its {short(rated)} V, so it runs "
                 "weakly", weak)


def _cable(look):
    s, amps, limit = look.s, look.get('flow'), look.part.safe_amps
    top = float(amps.max())
    if s.rating:
        if top > s.rating:
            look.add(True, f"carries {short(top)} A, above its {short(s.rating)} A rating", amps > s.rating)
    elif not s.unrealistic:
        # The heat tells more than the average current, as that comes in pulses after a PWM switch.
        heat = look.smooth(np.maximum(amps ** 2, look.get('loss') / look.part.ohms) / limit ** 2, CABLE_SECONDS)
        if heat > 1:
            wide = 2 * math.sqrt(look.part.section / math.pi) * 1000 * heat ** (1 / 2.56) * 1.05
            look.add(heat > HOT, f"carries {short(top)} A. The ampacity of this gauge is about "
                     f"{short(limit)} A" + (", so its insulation could melt" if heat > HOT else "")
                     + f". Use a conductor of about {wide:.1f} mm diameter")
    lost = look.get('loss') / np.maximum(amps, 1e-9)
    whole = look.get('pot')
    weak = (lost > DROP * whole) & (amps > 1e-3) & (whole > 1)
    if look.often(weak):
        k = int(np.argmax(np.where(weak, lost / np.maximum(whole, 1e-9), 0)))
        look.add(False, f"has a voltage drop of {short(lost[k])} V out of {short(whole[k])} V. A thicker or shorter "
                 "wire reduces it", weak)


def _charge(look, volts):
    """What a battery of its technology makes of the power that it gets."""
    lim, s = look.part.limits, look.s
    volts = np.maximum(volts, look.get('push'))
    top = float(volts.max())
    signed, takes = look.rows[:, look.columns.index('watts')], lim.takes
    if not takes.again:
        into = np.where(signed < 0, look.get('flow'), 0.0)
        if into.max() > 1e-3 * lim.amps_out:
            look.add(True, f"gets charged with {short(into.max())} A, but it can't be recharged. "
                     f"{takes.danger}. Block the current with a diode, or use a rechargeable kind", into > 1e-3 * lim.amps_out)
        return
    full, harm = takes.full * s.volts, takes.harm * s.volts
    if top > 1.005 * full:
        look.add(top > harm, f"gets charged with {short(top)} V. {lim.label} at {short(s.volts)} V is full at {short(full)} V"
                 + (f". {takes.danger}" if top > harm else ", so this wears it out") + ". Lower the voltage before it",
                 volts > 1.005 * full)
        return
    wish = np.maximum(look.get('pot') - s.volts, 0) / lim.ohms
    fast = (wish > 1.5 * lim.amps_in) & (look.get('fill') < 0.999)
    if look.often(fast):
        look.add(False, f"would draw {short(wish.max())} A to charge at this voltage, but {lim.label} takes only "
                 f"{short(lim.amps_in)} A at this size. A real one gets hot. Charge it with a lower voltage", fast)
    if takes.trickle is not None:
        more = (look.get('fill') >= 0.999) & (wish > takes.trickle * lim.wh / s.volts)
        if look.often(more):
            look.add(False, f"is full but still gets charged. {lim.label} turns the rest into heat and wears out. Lower "
                     f"the voltage to about {short(s.volts + takes.trickle * lim.wh / s.volts * lim.ohms)} V, or switch it off", more)


def _source(look):
    s, amps = look.s, look.get('flow')
    limit = s.max_amps if look.part.role == 'GENERATOR' else look.part.limits.amps_out
    volts, out = look.get('across'), look.get('watts')
    if look.part.role == 'BATTERY':
        _charge(look, volts)
        empty = look.get('fill') < 1e-3
        if empty.any() and not empty[0]:
            look.add(False, "is empty", empty)
    signed = look.rows[:, look.columns.index('watts')]
    bent = (amps > 0.98 * limit) & (volts < LOW * s.volts) & (signed >= 0) & (out > 0)
    if look.often(bent):
        look.add(False, f"can't give more than {short(limit)} A, so its voltage falls to "
                 f"{short(volts[bent].min())} V. The load draws too much current, or there is a short circuit", bent)


def _resistor(look):
    limit, heat = look.part.rating.watts, look.smooth(look.get('watts'), 3.0)
    if heat > 0.8 * limit and not look.s.unrealistic:
        if heat > limit:
            look.add(True, f"dissipates {short(heat)} W. One this size is rated for about "
                     f"{short(limit)} W, so it burns out. Use one with a higher power rating")
        else:
            look.add(False, f"runs hot: it dissipates {short(heat)} W of its {short(limit)} W rating")


def _led(look):
    s, amps = look.s, look.peaks()
    top = float(amps.max())
    if top > 1.05 * s.led_amps:
        look.add(top > 1.5 * s.led_amps, f"carries {short(top)} A but is rated for {short(s.led_amps)} A. A "
                 "larger series resistor protects it", amps > 1.05 * s.led_amps)
    elif top < 0.1 * s.led_amps and look.get('pot' if not look.part.bench else 'across').max() > 0.5 and not look.sim.pulse_hertz():
        look.add(False, f"gets only {short(top)} A of its {short(s.led_amps)} A, so it is dim" if top > 1e-6 else "gets no current, so it stays dark")


def _capacitor(look):
    part, s = look.part, look.s
    volts = look.get('across') * (math.sqrt(2) if part.kinds[0] == 'AC' else 1)
    top = float(volts.max())
    if top > 1.001 * s.rated_volts:
        look.add(True, f"gets {short(top)} V, above its {short(s.rated_volts)} V rating, so it could burst",
                 volts > 1.001 * s.rated_volts)
    elif top > 0.95 * s.rated_volts:
        look.add(False, f"gets {short(top)} V, close to its {short(s.rated_volts)} V rating")
    if part.kinds[0] != 'AC' and s.capacitor_type != 'FILM':
        signed = look.rows[:, look.columns.index('across')]
        if signed.min() < -1:
            look.add(True, f"gets {short(-signed.min())} V of reverse voltage, which destroys a polarized capacitor",
                     signed < -1)
    ripple, limit = look.get('ripple'), s.ripple_volts
    loud = ripple > 1.02 * limit
    if limit and look.often(loud):      # it may be more while everything starts up
        look.add(False, f"has {short(np.median(ripple[loud]))} V of ripple, more than the {short(limit)} V that you "
                 "accept. More capacitance or a higher PWM frequency lowers it", loud)
    if part.through and part.kinds[0] != 'AC' and not part.bench:
        look.add(False, "sits in series, where it blocks DC once it is charged. Leave its Out side "
                 "free to smooth the voltage instead")


def _relay(look):
    s = look.s
    volts = look.get('coil') if 'coil' in look.columns else None
    if volts is None:
        return
    top = float(volts.max())
    if top > 1.1 * s.coil_volts:
        look.add(top > 1.5 * s.coil_volts, f"gets {short(top)} V on its {short(s.coil_volts)} V coil",
                 volts > 1.1 * s.coil_volts)
    elif 0.02 * s.coil_volts < top < 0.7 * s.coil_volts:
        look.add(False, f"gets only {short(top)} V on its {short(s.coil_volts)} V coil, so it never pulls in")


def _fuse(look):
    s, sim = look.s, look.sim
    # What a resistor or a coil lies before does not count, as that limits the current too.
    near = {p.obj.name: p for side in (0, 1) for p in sim.reach(look.name, side, {'CABLE', 'SWITCH', 'RELAY'})}
    thin = [(p.safe_amps, n) for n, p in near.items() if p.role == 'CABLE' and not p.obj.flow_part.unrealistic]
    if thin and min(thin)[0] < s.fuse_amps:
        amps, name = min(thin)
        look.add(False, f"blows at {short(s.fuse_amps)} A, but the ampacity of {name} is only {short(amps)} A, so it "
                 "protects that cable too late")


def _rated(look):
    amps, limit = look.get('flow'), look.s.rating
    if limit and amps.max() > limit:
        look.add(True, f"carries {short(amps.max())} A, above its {short(limit)} A rating", amps > limit)


def _supply(look):
    """A converter that has reached the most it can give."""
    s, watts = look.s, look.get('watts')
    limit, volts = look.part.rating.watts, s.ac_volts if look.part.role == 'INVERTER' else s.out_volts
    pot = look.get('pot')
    bent = (watts > 0.02 * limit) & (pot < LOW * volts) & (look.get('flow') > 0.98 * limit / volts)
    for part, speed in look.motors:     # one that starts takes many times its usual current
        if part in look.sim.reach(look.name, 1, look.sim.passing):
            bent &= speed > 0.9 * speed.max()
    if not look.part.charging and look.often(bent):
        look.add(False, f"can't give more than {short(limit)} W, so its output falls to "
                 f"{short(pot[bent].min())} V", bent)


def _part(look):
    part, s, role = look.part, look.s, look.part.role
    if part.off:
        return
    if role == 'CABLE':
        _cable(look)
    elif role in {'GENERATOR', 'BATTERY'}:
        _source(look)
    elif role in {'LOAD', 'PUMP', 'BUZZER'}:
        if s.running or role == 'BUZZER':
            _volts(look, s.volts)
    elif role == 'MOTOR':
        if s.running:       # while it starts, it always pulls the voltage down
            _volts(look, s.volts, still=look.get('speed') > 0.5)
    elif role in {'CONVERTER', 'INVERTER'}:
        _supply(look)
    elif role == 'SOLAR':
        _panel(look)
    elif role in ONE:
        ONE[role](look)
    if role in {'DIODE', 'RECTIFIER', 'INDUCTOR', 'RELAY', 'PWM'}:
        _rated(look)


def _panel(look):
    light = look.get('light')
    if light.max() < 0.005:
        look.add(False, "gets no light" + (". Turn it to a lamp, take away what shades it, or raise the strength of the lamp"
                                           if look.s.use_world else ", as its Sunlight is at 0%"))
    elif look.often(light > 1.5):
        look.add(False, f"gets {light.max() * 100:.0f}% of full sun but can use only 100%. The rest turns into heat"
                 + (". Raise Full Sun if your lamps are meant to be ordinary sunlight" if look.s.use_world else ""), light > 1.5)


def _sensor(look):
    kind, volts = components.SENSORS[look.s.sensor_type], look.get('across')
    if volts.max() > 1.02 * kind.high:
        look.add(True, f"gets {short(volts.max())} V, above the {short(kind.high)} V maximum of this type",
                 volts > 1.02 * kind.high)
    weak = (volts < 0.98 * kind.low) & (volts > 0.05)
    if look.often(weak):
        look.add(False, f"gets only {short(volts[weak].min())} V. It needs {short(kind.low)} V to work, so its "
                 "signal stays at 0 V", weak)


def _transistor(look):
    s, amps, base = look.s, look.get('flow'), look.get('coil')
    limit = s.rating or components.TRANSISTORS[s.transistor_type][1]
    if amps.max() > limit:
        look.add(True, f"carries {short(amps.max())} A, above the {short(limit)} A limit of this type", amps > limit)
    if s.transistor_type == 'NPN':
        most = float(look.rows[:, look.columns.index('store')].max())
        if most > 0.2:
            look.add(True, f"gets {short(most)} A into its base, which burns it out. Fit a base resistor of about "
                     "1,000 ohm")
    elif base.max() > 20:
        look.add(True, f"gets {short(base.max())} V on its gate, above the 20 V maximum gate voltage", base > 20)
    drop, heat = look.get('across'), look.get('loss')
    half = (heat > 1.0) & (drop > 1.0)
    if look.often(half):
        look.add(bool(heat.max() > 2.0), f"is only partly on (not saturated) and dissipates {short(heat.max())} W. "
                 "Give its base more, up to about " + ("5 V" if s.transistor_type == 'MOSFET' else
                                                      f"{short(1000 * amps.max() / components.GAIN)} mA"), half)


def _potentiometer(look):
    heat = look.smooth(look.get('loss'), 3.0)
    if heat > 0.5 and not look.s.unrealistic:
        look.add(heat > 1.0, f"dissipates {short(heat)} W, but a typical one is rated for 0.5 W. Use one with more "
                 "ohms")


def _milli(amps):
    return f"{short(amps * 1000)} mA" if amps < 1 else f"{short(amps)} A"


def _board(look):
    """A development board: what its pins give and get, and whether its rules can work."""
    part, board, rows = look.part, look.part.board, look.pins()
    if not rows.size:
        return
    legs = [leg for p, leg, _spots in look.sim.legs() if p is part]
    wired, total = {}, np.zeros(len(rows))
    for k, leg in enumerate(legs):
        pin = board.pins[leg]
        volts, amps, most = rows[:, k, :3].T
        wired[pin.label] = pin
        if pin.gpio is not None:
            gives = np.where(volts < board.hot, most, 0)
            total += np.where(amps < 0, gives, 0)
            top = float(gives.max())
            if top > board.usual * 1.05:
                look.add(top > board.most, f"pin {pin.label} carries {_milli(top)}. It should stay under {_milli(board.usual)}"
                         + (f", and {_milli(board.most)} can destroy it" if top > board.most else "")
                         + ". Add a series resistor, or switch the load with a MOSFET", gives > board.usual * 1.05)
            if volts.max() > board.hot:
                look.add(True, f"pin {pin.label} gets {short(volts.max())} V, above its absolute maximum of {short(board.hot)} V. "
                         "Lower it with a voltage divider (two resistors)", volts > board.hot)
            elif volts.min() < -0.5:
                look.add(True, f"pin {pin.label} gets {short(-volts.min())} V below GND, which destroys it", volts < -0.5)
            if 'S' in pin.caps:
                look.add(False, f"pin {pin.label} is a strapping pin, which is read while the board boots" + (
                    " or loads a program" if board.logic == 5 else "") + ", so another pin is a safer choice")
        elif pin.rail == 'V3':
            out = float(-amps.min())
            if out > board.regulator3:
                look.add(True, f"pin {pin.label} supplies {_milli(out)}, but its voltage regulator is limited to {_milli(board.regulator3)}")
        elif pin.rail == 'VIN':
            low, high, most_ = board.vin
            if volts.max() > most_:
                look.add(True, f"pin VIN gets {short(volts.max())} V, above its {short(most_)} V maximum", volts > most_)
            elif volts.max() > high:
                look.add(False, f"pin VIN gets {short(volts.max())} V. Above {short(high)} V its regulator runs hot", volts > high)
            elif not look.part.obj.flow_bench.usb and 1 < volts.max() < low:
                look.add(False, f"pin VIN gets only {short(volts.max())} V. It needs {short(low)} V or more for its regulator to hold 5 V")
    if total.max() > board.total:
        look.add(True, f"supplies {_milli(float(total.max()))} from all its pins together, above the {_milli(board.total)} total limit of its chip",
                 total > board.total)
    asleep = look.get('state') < 0.5
    if look.often(asleep):
        look.add(False, "gets too little power to run. Plug in USB, or feed its power pins", asleep)
    usb = look.get('flow')
    if part.obj.flow_bench.usb and look.often(usb > 0.98 * board.usb_amps):
        look.add(False, f"takes all of the {_milli(board.usb_amps)} that USB can give. Power motors and lamps from a "
                 "separate supply", usb > 0.98 * board.usb_amps)
    _rules(look, wired)


def _rules(look, wired):
    board = look.part.board
    pins = {p.label: p for p in board.pins}
    if look.part.obj.flow_bench.brain:
        if brain.maker_of(look.part.obj) is None:
            look.add(False, "has a program, but the extension that runs it is off. The rules of its pins count until then")
        else:
            for serious, text in getattr(look.part.brain, 'findings', list)():
                look.add(serious, text)
            for name, what in look.part.wrong.items():
                look.add(False, f"pin {name} is input only, but its program uses it as an output" if what == 'OUT' else
                         f"pin {name} has no internal pull-up, but its program enables one. Add an external 10,000 ohm resistor to its "
                         "logic supply")
            if not brain.by_rules(look.part.obj):
                return
    for rule in look.part.obj.flow_bench.pins:
        pin = pins.get(rule.name)
        if pin is None or rule.mode == 'INPUT':
            continue
        if 'F' in pin.caps:
            look.add(False, f"pin {rule.name} is wired to the flash memory, so it can't be used")
        elif rule.mode in brain.DRIVES and 'D' not in pin.caps:
            look.add(False, f"pin {rule.name} is input only, so it can't drive anything")
        elif rule.mode == 'PULLUP' and 'U' not in pin.caps:
            look.add(False, f"pin {rule.name} has no internal pull-up. Add an external 10,000 ohm resistor to its logic supply")
        elif rule.mode in brain.PULSES and 'P' not in pin.caps:
            look.add(False, f"pin {rule.name} does not support PWM, so it is only on or off")
        if rule.mode in {'RULE', 'FOLLOW'}:
            source = pins.get(rule.source)
            if source is None:
                look.add(False, f"pin {rule.name} needs another pin as its input")
            elif rule.source not in wired:
                look.add(False, f"pin {rule.name} reads pin {rule.source}, but nothing is connected there")
            elif rule.mode == 'FOLLOW' and 'A' not in source.caps:
                look.add(False, f"pin {rule.source} is a digital input. To follow a potentiometer, use an analog input")


ONE = {'MCU': _board, 'SENSOR': _sensor, 'TRANSISTOR': _transistor, 'POTENTIOMETER': _potentiometer, 'RESISTOR': _resistor,
       'LED': _led, 'CAPACITOR': _capacitor, 'RELAY': _relay, 'FUSE': _fuse}


def inspect(sim, tables, columns):
    """The findings about every part, from tables of (frames, parts, columns)."""
    out = []
    for d, table in tables.items():
        motors = [(p, np.abs(table[:, k, columns.index('speed')])) for k, p in enumerate(sim.parts[d].values())
                  if p.role == 'MOTOR']
        for k, part in enumerate(sim.parts[d].values()):
            look = Look(sim, part, table[:, k], columns)
            if d == 'ELECTRIC':
                look.motors = motors
                _part(look)
            elif part.role == 'PIPE':
                _pipe(look)
            out += look.out
    return out


def _pipe(look):
    s, psi, speed = look.s, look.get('pot') / 6894.757, look.get('speed') / 0.3048
    if s.rating and psi.max() > s.rating:
        look.add(True, f"reaches {short(psi.max())} psi, above its {short(s.rating)} psi rating, so it could "
                 "burst", psi > s.rating)
    if not s.unrealistic and speed.max() > 10.0:
        look.add(False, f"reaches {short(speed.max())} ft/s. Pipes usually stay under 10 ft/s")
