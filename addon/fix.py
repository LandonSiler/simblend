# SPDX-License-Identifier: GPL-3.0-or-later
"""Suggested fixes for what the circuit check finds.

Every idea is first tried on a copy of the network that only exists in memory. It is offered
when that hidden run shows the problem gone and nothing new wrong. The scene is not touched
before the user picks one.
"""
import math
import re
import time

import bpy
import numpy as np
from bpy.props import IntProperty, StringProperty
from mathutils import Matrix

from . import anchor, batteries, bench, bench_make, check, components, geometry, grow, model, nodes, power, stepdown
from .batteries import short
from .pace import steady, timed

E12 = (1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2, 10.0)
E24 = tuple(sorted((*E12[:-1], 1.1, 1.3, 1.6, 2.0, 2.4, 3.0, 3.6, 4.3, 5.1, 6.2, 7.5, 9.1, 10.0)))
WATTS = (0.25, 0.5, 1, 2, 3, 5, 10, 25, 50, 100, 200, 500, 1000, 2000, 5000, 10000)
TESTS = 48          # frames of a hidden run, unless the problem shows up later
MOST = 3            # fixes offered for one finding
SPARE = 0.012       # seconds of testing at a time


# ---- a network that only exists in memory

class Settings:
    """The settings of a part, with some of them changed."""

    def __init__(self, owner, base, changed):
        self.__dict__.update(id_data=owner, _base=base, _changed=changed)

    def __getattr__(self, key):
        if key in self._changed:
            return self._changed[key]
        if self._base is not None:
            return getattr(self._base, key)
        prop = bpy.types.Object.bl_rna.properties['flow_part'].fixed_type.properties[key]
        return () if prop.type == 'COLLECTION' else None if prop.type == 'POINTER' else prop.default


class Stand:
    """Takes the place of an object in a hidden run."""

    def __init__(self, name, like, changed, fresh=False):
        self.name, self.like = name, like
        self.flow_part = Settings(self, None if fresh else like.flow_part, changed)

    def __getattr__(self, key):
        return getattr(self.like, key)


class Fix:
    """Something to change, and how to say it.

    settings: {part name: {setting: value}}
    widen: {name of a cable or pipe: how many times thicker}
    insert: [(role, name, settings, part name, side)] of parts that go in front of a side of another. A sixth entry
        that is True turns the part around, so that its In side faces that other part
    """

    def __init__(self, label, settings=None, widen=None, insert=None):
        self.label, self.settings, self.widen, self.insert = label, settings or {}, widen or {}, insert or []

    def change(self, sim):
        """Change the settings of a Simulation before it measures its parts."""
        for parts in sim.parts.values():
            for name, changed in self.settings.items():
                if name in parts:
                    parts[name].obj = Stand(name, parts[name].obj, changed)
            for name, times in self.widen.items():
                if name in parts:
                    parts[name].wider = times
                    wide = parts[name].obj.flow_part.diameter
                    if wide:
                        parts[name].obj = Stand(name, parts[name].obj, dict(diameter=wide * times))

    def rewire(self, sim):
        """Put the new parts between a side and all that is connected there, one after the other."""
        for role, name, settings, where, side, *turned in self.insert:
            far, close = ('OUT', 'IN') if any(turned) else ('IN', 'OUT')
            target = sim.parts['ELECTRIC'][where]
            obj = Stand(name, target.obj, {'role': role, 'unrealistic': True, **settings}, fresh=True)
            new = model.Part(obj, 'ELECTRIC', target.shape)
            joints, leg = [], 0
            for one, i, two, j in sim.joints['ELECTRIC']:
                if one is target and one.spots[i].get('side', 0) == side:
                    leg = one.spots[i].get('leg', 0)
                    one, i = new, new.spot(one.spots[i]['point'], far)
                elif two is target and two.spots[j].get('side', 0) == side:
                    leg = two.spots[j].get('leg', 0)
                    two, j = new, new.spot(two.spots[j]['point'], far)
                joints.append((one, i, two, j))
            spot = target.spot(target.shape.centre, 'AUTO')
            target.spots[spot].update(side=side, leg=leg)
            joints.append((new, new.spot(target.shape.centre, close), target, spot))
            sim.joints['ELECTRIC'] = joints
            sim.parts['ELECTRIC'][name] = new
            sim._measure(new)


def clean(text):
    """A finding without its numbers, to compare two runs."""
    text = re.sub(r"^from frame \d+ ", "", text)
    return re.sub(r"[\d.,]+", "#", text).split("#")[0].strip() or text


class Trial:
    """One hidden run and what the circuit check finds in it."""

    def __init__(self, context, frames, fix=None):
        self.sim = sim = model.Simulation(context, fix)
        self.frames, self.table = frames, None
        sim.begin(1, 1)

    def work(self):
        """Yields after every frame."""
        for f in range(self.frames):
            yield from self.sim.stepping(f)
            yield
        sim = self.sim
        for rec in sim.record.values():
            rec['table'] = np.array(rec['table'])
        names = [n for parts in sim.parts.values() for n in parts]
        self.rows = check.parse(sim.notes + sim.late_notes(), names)
        self.keys = {(name, clean(text)): serious for serious, name, text in self.rows}

    def column(self, name, key):
        for d, parts in self.sim.parts.items():
            if name in parts and len(self.sim.record[d]['table']):
                return self.sim.record[d]['table'][:, list(parts).index(name), model.COLUMNS.index(key)]
        return np.zeros(1)


# ---- ideas

def _step(value, steps, up=True):
    """The next value that parts are sold in."""
    ten = 10 ** math.floor(math.log10(max(value, 1e-12)))
    found = [k * ten for k in steps if k * ten >= value * 0.999]
    return round(min(found, default=10 * ten), 12)


def _watts(heat):
    return next((w for w in WATTS if w >= 1.5 * heat), 2 * heat)


def _supply(sim, name, side=0):
    """The highest volts that a source gives to a side of a part."""
    group, best = sim.kinds.group(name, side), 0.0
    for other, part in sim.parts['ELECTRIC'].items():
        s = part.obj.flow_part
        if part.role == 'MCU':
            volts = {'V5': 5.0, 'V3': 3.3, 'GND': 0.0, 'VIN': 0.0, None: part.board.logic}
            best = max([best, *(volts[pin.rail] for k, pin in enumerate(part.board.pins)
                                if sim.kinds.group(other, bench.PIN + k) == group)])
            continue
        for out in power.makes(part.role, s):
            if sim.kinds.group(other, out) == group:
                best = max(best, {'CONVERTER': s.out_volts, 'INVERTER': s.ac_volts,
                                  'SOLAR': s.panel_volts}.get(part.role, s.volts))
    return best


def _sources(sim, name, side=0):
    group = sim.kinds.group(name, side)
    return [(n, p) for n, p in sim.parts['ELECTRIC'].items() if p.role in {'GENERATOR', 'CONVERTER'}
            and sim.kinds.group(n, 1 if p.role == 'CONVERTER' else 0) == group]


def _title(name, taken):
    out, k = name, 1
    while out in taken or out in bpy.data.objects:
        k += 1
        out = f"{name} {k}"
    return out


def _resistor(sim, name, side, ohms, amps, steps=E12):
    ohms = _step(ohms, steps)
    watts = _watts(ohms * amps ** 2)
    new = _title("Resistor", sim.parts['ELECTRIC'])
    return Fix(f"Add a {short(ohms)} ohm, {short(watts)} W resistor",
               insert=[('RESISTOR', new, dict(resistance=ohms, max_watts=watts), name, side)])


def _converter(sim, name, side, volts, amps=0.0):
    new, watts = _title("DC Converter", sim.parts['ELECTRIC']), _step(2 * volts * amps, (1.0, 1.5, 2.0, 3.0, 5.0, 7.5, 10.0))
    return Fix(f"Add a {short(volts)} V{f', {short(watts)} W' if amps else ''} DC converter",
               insert=[('CONVERTER', new, dict(out_volts=volts, max_watts=watts if amps else 0.0), name, side)])


def _charger(sim, name, volts, amps):
    """A converter in front of a battery that gives no more than it may take."""
    watts = float(f"{volts * amps:.2g}")
    return Fix(f"Add a charger: {short(volts)} V, {short(watts)} W DC converter", insert=[(
        'CONVERTER', _title("Charger", sim.parts['ELECTRIC']), dict(out_volts=volts, max_watts=watts), name, 0)])


def rated(role, s):
    """(volts, amps) that a part is made for, or None."""
    if role in {'LOAD', 'MOTOR', 'BUZZER', 'PUMP'}:
        return s.volts, stepdown.amps_at([(role, s)], s.volts)
    if role == 'SENSOR':
        kind = components.SENSORS[s.sensor_type]
        return 5.0, kind.amps
    if role == 'RELAY':
        return s.coil_volts, s.coil_watts / s.coil_volts
    return None


def ideas(trial, name, text):
    """Fixes that could help with one finding, the most fitting first."""
    sim = trial.sim
    for d, parts in sim.parts.items():
        if name in parts and (d == 'FLUID') == (parts[name].role in model.FLUID):
            part = parts[name]
            break
    else:
        return []
    role, s, out = part.role, part.obj.flow_part, []
    if part.bench:
        found = _on_bench(trial, name, part, text) if role == 'MCU' else _ideas(trial, name, part, text)
        return [f for f in found if not f.widen and all(row[0] in bench.PLUGS for row in f.insert)]
    return _ideas(trial, name, part, text)


def _on_bench(trial, name, part, text):
    """A pin of a board that gives too much."""
    found = re.search(r"pin (\S+) carries", text)
    leg = next((k for k, p in enumerate(part.board.pins) if found and p.label == found.group(1)), None)
    if leg is None:
        return []
    amps = 0.75 * part.board.usual
    return [_resistor(trial.sim, name, bench.PIN + leg, part.board.logic / amps - bench.PIN_OHMS, amps)]


def _ideas(trial, name, part, text):
    sim, role, s, out = trial.sim, part.role, part.obj.flow_part, []
    direct = part.kinds[0] != 'AC'
    if role in model.TUBES:
        return _wider(trial, name, part)
    if "gets AC" in text:
        new = _title("Rectifier", sim.parts['ELECTRIC'])
        volts = _supply(sim, name)
        first = 'RECTIFIER', new, dict(smoothing=1e4 if volts < 60 else 2000.0), name, 0
        out.append(Fix("Add a rectifier", insert=[first]))
        need = rated(role, s)
        if role == 'LED':
            left = math.sqrt(2) * volts - 1.4 - components.LEDS[s.led_color][1] * s.led_count
            then = _resistor(sim, name, 0, left / s.led_amps, s.led_amps) if left > 0 else None
        else:
            then = _converter(sim, name, 0, s.volts) if role == 'BATTERY' else \
                _converter(sim, name, 0, *need) if need else None
        if then:
            out.append(Fix(then.label.replace("Add a", "Add a rectifier and a"),
                           insert=[first, *then.insert]))
    elif "gets DC" in text:
        new = _title("Inverter", sim.parts['ELECTRIC'])
        out.append(Fix("Add an inverter", insert=[(
            'INVERTER', new, dict(ac_volts=s.volts), name, 0)]))
    elif role == 'LED':
        volts = components.LEDS[s.led_color][1] * s.led_count
        near = [(n, p) for n, p in sim.parts['ELECTRIC'].items() if p.role == 'RESISTOR' and p.through
                and p in sim.reach(name, 0, model.WIRES)]
        have = sum(p.obj.flow_part.resistance for _n, p in near)
        left = _supply(sim, name) - volts
        if left > 0:
            need = left / s.led_amps
            if near:        # another value for the resistor that is there
                n, p = near[0]
                ohms = _step(max(need - have + p.obj.flow_part.resistance, 1.0), E12)
                out.append(Fix(f"Change {n} to {short(ohms)} ohm", {
                    n: dict(resistance=ohms, max_watts=max(p.obj.flow_part.max_watts,
                                                           _watts(ohms * s.led_amps ** 2)))}))
            if need > have:
                out.append(_resistor(sim, name, 0, need - have, s.led_amps))
    elif role == 'RESISTOR':
        heat = _watts(float(np.abs(trial.column(name, 'loss')).max()))
        out.append(Fix(f"Use one rated for {short(heat)} W", {name: dict(max_watts=heat)}))
    elif role == 'CAPACITOR':
        if "ripple" in text:
            most = float(np.median(np.abs(trial.column(name, 'ripple'))))
            more = _step(s.microfarads * most / max(s.ripple_volts, 1e-9) * 1.1, (1.0, 1.5, 2.2, 3.3, 4.7, 6.8, 10.0))
            out.append(Fix(f"Use one of {short(more)} uF", {name: dict(microfarads=more, unrealistic=True)}))
            for n, p in sim.parts['ELECTRIC'].items():
                if p.role == 'PWM':
                    khz = _step(p.obj.flow_part.khz * most / max(s.ripple_volts, 1e-9), (1.0, 2.0, 5.0, 10.0))
                    out.append(Fix(f"Run {n} at {short(khz)} kHz", {n: dict(khz=khz)}))
        elif "rating" in text:
            top = float(np.abs(trial.column(name, 'across')).max()) * (1 if direct else math.sqrt(2))
            volts = next((v for v in (6.3, 10, 16, 25, 35, 50, 63, 100, 160, 200, 250, 400, 450, 630, 1000)
                          if v > 1.2 * top), 1.5 * top)
            out.append(Fix(f"Use one rated for {short(volts)} V", {name: dict(rated_volts=volts, unrealistic=True)}))
    elif role == 'FUSE':
        if "too late" in text:
            thin = [p.safe_amps for side in (0, 1) for p in sim.reach(name, side, {'CABLE', 'SWITCH', 'RELAY'})
                    if p.role == 'CABLE']
            amps = max((a for a in (1, 2, 3, 5, 7.5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100)
                        if a <= min(thin, default=0)), default=0)
            if amps:
                out.append(Fix(f"Use a {short(amps)} A fuse", {name: dict(fuse_amps=amps)}))
        elif "blew" in text:
            top = float(np.abs(trial.column(name, 'flow')).max())
            amps = next((a for a in (1, 2, 3, 5, 7.5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100, 200)
                         if a > 1.2 * top), 1.5 * top)
            out.append(Fix(f"Use a {short(amps)} A fuse", {name: dict(fuse_amps=amps)}))
    elif role == 'TRANSISTOR':
        if "into its base" in text:
            out.append(_resistor(sim, name, 2, 1000.0, 0.02))
        if "partly on" in text or "into its base" in text:
            out.append(Fix("Use a MOSFET", {name: dict(transistor_type='MOSFET')}))
        if "above the" in text:
            top = float(np.abs(trial.column(name, 'flow')).max())
            if s.transistor_type == 'NPN':
                out.append(Fix("Use a MOSFET", {name: dict(transistor_type='MOSFET')}))
            out.append(Fix(f"Use one rated for {short(1.5 * top)} A", {name: dict(rating=1.5 * top)}))
    elif role == 'POTENTIOMETER':
        ohms = _step(s.resistance * float(trial.column(name, 'loss').max()) / 0.4, (1.0, 2.0, 5.0, 10.0))
        out.append(Fix(f"Use one of {short(ohms)} ohm", {name: dict(resistance=ohms)}))
    elif role in {'GENERATOR', 'BATTERY'} and "can't give" in text:
        amps = _wanted_amps(trial, name)
        if role == 'GENERATOR':
            more = _step(max(1.2 * amps, 1.2 * s.max_amps), (1.0, 1.5, 2.0, 3.0, 5.0, 7.5, 10.0))
            out.append(Fix(f"Raise its current limit to {short(more)} A", {name: dict(max_amps=more)}))
    elif role == 'BATTERY' and "can't be recharged" in text:
        out.append(Fix("Add a diode to block reverse current", insert=[
            ('DIODE', _title("Diode", sim.parts['ELECTRIC']), dict(diode_type='SCHOTTKY'), name, 0, True)]))
        for key in ('NIMH', 'LFP'):
            if batteries.TECHNOLOGIES[key][1] * part.shape.bulk() > 0:
                out.append(Fix(f"Use a rechargeable one ({batteries.TECHNOLOGIES[key][0]})", {name: dict(technology=key)}))
    elif role == 'BATTERY' and ("gets charged with" in text or "to charge at" in text or "is full but" in text):
        lim = part.limits
        volts = lim.gentle
        if "to charge at" in text or "is full but" in text:
            most = lim.amps_in if "to charge" in text else lim.takes.trickle * lim.wh / s.volts
            volts = round(min(volts, s.volts + 1.2 * most * lim.ohms), 3)
        for n, p in _sources(sim, name):
            if p.role == 'CONVERTER':
                out.append(Fix(f"Set {n} to {short(volts)} V", {n: dict(out_volts=volts)}))
        out.append(_charger(sim, name, volts, lim.amps_in))
        for n, p in _sources(sim, name):
            if p.role == 'GENERATOR':
                out.append(Fix(f"Set {n} to {short(volts)} V", {n: dict(volts=volts)}))
    elif role in {'CONVERTER', 'INVERTER'}:
        more = 1.5 * max(part.rating.watts, _wanted_amps(trial, name) * (s.ac_volts if role == 'INVERTER' else
                                                                         s.out_volts))
        out.append(Fix(f"Use one rated for {short(_step(more, (1.0, 1.5, 2.0, 3.0, 5.0, 7.5, 10.0)))} W", {
            name: dict(max_watts=_step(more, (1.0, 1.5, 2.0, 3.0, 5.0, 7.5, 10.0)), unrealistic=True)}))
    elif role in {'DIODE', 'RECTIFIER', 'INDUCTOR', 'PWM'} or role == 'RELAY' and "rating" in text:
        top = _step(1.25 * float(np.abs(trial.column(name, 'flow')).max()), (1.0, 1.5, 2.0, 3.0, 5.0, 7.5, 10.0))
        out.append(Fix(f"Use one rated for {short(top)} A", {name: dict(rating=top)}))
    if not out and rated(role, s):
        out = _volts(trial, name, part, *rated(role, s))
    return out


def _wanted_amps(trial, name):
    """What everything behind a source would draw at its rated volts."""
    sim = trial.sim
    side = 1 if sim.parts['ELECTRIC'][name].role in model.LINKED else 0
    found = [(p.role, p.obj.flow_part) for p in sim.reach(name, side, model.PASSING)
             if p.role in {'LOAD', 'MOTOR', 'LED', 'SENSOR', 'BUZZER', 'PUMP'}]
    s = sim.parts['ELECTRIC'][name].obj.flow_part
    return stepdown.amps_at(found, {'CONVERTER': s.out_volts, 'INVERTER': s.ac_volts}.get(
        sim.parts['ELECTRIC'][name].role, s.volts))


def _volts(trial, name, part, volts, amps):
    """Something that gets too many or too few volts."""
    sim, out, side = trial.sim, [], 2 if part.role == 'RELAY' else 0
    have = np.abs(trial.column(name, 'coil' if part.role == 'RELAY' else 'across'))
    source, direct = max(_supply(sim, name, side), float(have.max())), part.kinds[side] != 'AC'
    if have.max() > check.HIGH * volts:
        if part.role not in {'SENSOR', 'MOTOR'}:        # these change what they draw all the time
            out.append(_resistor(sim, name, side, (source - volts) / amps, amps, E24))
    else:
        near = {p.obj.name: p for p in sim.reach(name, side, model.WIRES) if p.role == 'CABLE'}
        lost = sum(float(np.median(trial.column(n, 'loss')) / max(np.median(np.abs(trial.column(n, 'flow'))), 1e-9))
                   for n in near)
        if lost > 0.03 * volts:
            times = max(math.sqrt(lost / (0.02 * volts)), 1.2)
            out.append(Fix(f"Make its wires {times:.1f} times thicker", widen=dict.fromkeys(near, times)))
        for n, p in sim.parts['ELECTRIC'].items():
            if p.role == 'GENERATOR' and p in sim.reach(name, side, model.WIRES | {'RESISTOR'}):
                s, need = p.obj.flow_part, _wanted_amps(trial, n)
                if 1.05 * need > s.max_amps:
                    more = _step(1.2 * need, (1.0, 1.5, 2.0, 3.0, 5.0, 7.5, 10.0))
                    out.append(Fix(f"Let {n} give {short(more)} A", {n: dict(max_amps=more)}))
    if direct:
        out.append(_converter(sim, name, side, volts, amps))
    for n, p in _sources(sim, name, side):
        key = 'out_volts' if p.role == 'CONVERTER' else 'volts'
        if abs(getattr(p.obj.flow_part, key) - volts) > 0.02 * volts:
            out.append(Fix(f"Set {n} to {short(volts)} V", {n: {key: volts}}))
    return out


def _wider(trial, name, part):
    amps, times = float(np.abs(trial.column(name, 'flow')).max()), 1.0
    if part.role == 'CABLE':
        s = part.obj.flow_part
        if s.rating:
            return [Fix(f"Use one rated for {short(1.25 * amps)} A", {name: dict(rating=1.25 * amps)})] \
                if amps > s.rating else []
        lost = np.abs(trial.column(name, 'loss')) / np.maximum(np.abs(trial.column(name, 'flow')), 1e-9)
        whole = np.maximum(np.abs(trial.column(name, 'pot')), 1e-9)
        times = max((amps / part.safe_amps) ** (1 / 1.28), math.sqrt(float((lost / whole).max()) / check.DROP))
        what = "Make the wire"
    else:
        times, what = math.sqrt(float(trial.column(name, 'speed').max()) / 0.3048 / 10.0), "Make the pipe"
    times *= 1.1
    if times <= 1.1:
        return []
    return [Fix(f"{what} {short(2000 * times * math.sqrt(part.section / math.pi))} mm wide"
                if part.role == 'CABLE' else f"{what} {times:.1f} times wider", widen={name: times})]


# ---- trying them

_now = {'key': None, 'found': {}, 'work': None, 'done': False}


def _key(context):
    net = context.scene.flow_net
    from . import live
    return context.scene.name, tuple(check.rows(net)), live.Setup(context.scene).numbers


def testing(context, rows, found):
    """Go through the findings, and yield between small bits of work. Puts (fixes that work, how many were tried) into found."""
    net = context.scene.flow_net
    frames = min(net.frames, TESTS)
    base = Trial(context, frames)
    yield from base.work()
    missing = [r for r in rows if r[1] and (r[1], clean(r[2])) not in base.keys]
    if missing and frames < net.frames:     # it only shows up later
        frames = min(net.frames, 1000)
        base = Trial(context, frames)
        yield from base.work()
    for _serious, name, text in rows:
        key, good, tried = (name, clean(text)), [], 0
        if not name:
            continue
        if key in base.keys:
            for fix in ideas(base, name, text):
                tried += 1
                trial = Trial(context, frames, fix)
                try:
                    yield from trial.work()
                except (ValueError, ArithmeticError, np.linalg.LinAlgError):
                    continue
                left = {k: s for k, s in trial.keys.items() if k[0] == name or k not in base.keys
                        or s and not base.keys[k]}
                others = {k for k in left if k[0] != name or k not in base.keys}
                if key not in trial.keys and not others:
                    good.append(fix)
                    if len(good) == MOST:
                        break
        found[name, text] = good, tried


def work(context, seconds=SPARE):
    """Go on testing for a moment. Returns whether there is more to do."""
    net = context.scene.flow_net
    rows = check.rows(net)
    if not rows or not net.suggest or not net.summary:
        return False
    key = _key(context)
    if key != _now['key']:
        found = {}
        _now.update(key=key, found=found, work=testing(context, rows, found), done=False)
    if _now['done']:
        return False
    end = time.perf_counter() + seconds
    try:
        while time.perf_counter() < end:
            next(_now['work'])
        return True
    except StopIteration:
        pass
    except (ValueError, ArithmeticError, np.linalg.LinAlgError):
        pass
    _now['done'] = True
    nodes.redraw()
    return False


def finish(context):
    """Test everything at once."""
    while work(context, 10.0):
        pass
    return _now['found']


def offers(name, text):
    """([fixes that passed], number tried, whether testing still goes on) for a finding."""
    good, tried = _now['found'].get((name, text), ((), 0))
    known = (name, text) in _now['found']
    return good, tried, not known and not _now['done']


def forget():
    _now.update(key=None, found={}, work=None, done=False)


# ---- doing it

def apply(context, fix):
    """Change the scene. Returns the new part, if there is one."""
    for name, changed in fix.settings.items():
        for key, value in changed.items():
            setattr(bpy.data.objects[name].flow_part, key, value)
    for name, times in fix.widen.items():
        anchor.thicken(bpy.data.objects[name], times)
    made = None
    for role, name, settings, where, side, *turned in fix.insert:
        if bench.is_bench(bpy.data.objects[where]):
            made = plug_before(context, bpy.data.objects[where], side, role, name, settings, any(turned))
            continue
        made = put_before(context, bpy.data.objects[where], side, role, name, settings, any(turned))
    context.view_layer.update()
    anchor.capture(context.scene)
    return made


def plug_before(context, target, side, role, name, settings, turned=False):
    """Put a part in line with a leg on the breadboard: what led there moves to an empty strip, and the part bridges the gap."""
    scene = context.scene
    found = bench.items(scene)
    layout, used = bench.Layout(found), bench.taken(found)
    x, y = next((x, y) for x, y, at, _label in bench.legs(target) if at == side)
    # A wire is the easiest to move, else the leg of the target itself
    wires = [(o, k) for o, k, _x, _y, _s in bench.nets(found)[layout.net(x, y)] if o.flow_bench.kind == 'WIRE' and o != target]
    own = target.flow_bench

    def strip(obj, end, busy, place):
        b = obj.flow_bench
        bodies = [bench.middle(o) for o in found if o != obj and o.flow_bench.kind not in {'WIRE', 'BOARD'}]
        return bench.free_strip(layout, busy, *place, bodies=bodies, far_end=(b.x2, b.y2) if end == 0 else (b.x, b.y))

    if bench.KINDS[own.kind].reach:
        moves, spot = (target, 0 if (own.x, own.y) == (x, y) else 1), (x, y)
        spare = {place: row for place, row in used.items() if place != (x, y)}
        # Only when others feed the strip, otherwise the wire moves
        room = strip(*moves, spare if len(wires) != 1 else used, spot)
    else:
        moves = room = None
    if len(wires) == 1 or moves is None:
        if not wires:
            raise ValueError("there is no wire at this lead")
        wire, end = wires[0]
        w = wire.flow_bench
        moves, spot = (wire, end), ((w.x, w.y) if end == 0 else (w.x2, w.y2))
        room = strip(*moves, used, spot)
        if room is None:        # a pin beside the breadboard: the far end of the wire moves
            moves, spot = (wire, 1 - end), ((w.x2, w.y2) if end == 0 else (w.x, w.y))
            room = strip(*moves, used, spot)
    if room is None:
        raise ValueError("there is no empty strip near it")
    old, fresh = room
    obj, end = moves
    if end == 0:
        obj.flow_bench.x, obj.flow_bench.y = fresh
    else:
        obj.flow_bench.x2, obj.flow_bench.y2 = fresh
    # What feeds the target comes first
    before, after = (fresh, old) if obj != target else (old, fresh)
    if turned:
        before, after = after, before
    return bench_make.add(scene, bench.PLUGS[role], *before, *after, name=name, **settings)


def put_before(context, target, side, role, name, settings, turned=False):
    """Place a part in front of a side of another one, and wire it up. Turned, its In side faces that one."""
    far, close = ('OUT', 'IN') if turned else ('IN', 'OUT')
    net, end = context.scene.flow_net, ('IN', 'OUT', 'COIL')[side]
    tree = nodes.ensure(context.scene)
    nodes.pull(context.scene, True)
    node, near = nodes.part_nodes(tree)[target], []
    two = target.flow_part.role in model.TWO_SIDED
    for _link, start, stop in nodes._wires(tree):
        for one, other in ((start, stop), (stop, start)):
            if one.node == node and other.node.part and one.bl_idname == nodes.SOCKETS['ELECTRIC'] \
                    and (not two or one.identifier == end):
                near.append((other.node.part, other.identifier))
    if not near:
        raise ValueError(f"{target.name} is not connected any more")
    with nodes.quiet():
        for obj, _side in near:
            nodes._remove(target, obj, "links")
            nodes._remove(target, obj, "cuts")
            target.flow_part.cuts.add().target = obj
        lead = next((n for n in near if n[0].flow_part.role == 'CABLE'), None)
        made, pairs = {}, []
        if lead:
            size = _make_room(context, lead[0], target)
            part = grow.make(context, name, role, [(lead[0], 'OUT')], size)
        else:
            part = grow.make(context, name, role, [])
        part.flow_part.role = role
        if turned:
            part.matrix_world = part.matrix_world @ Matrix.Rotation(math.pi, 4, 'Z')
        for key, value in settings.items():
            setattr(part.flow_part, key, value)
        context.view_layer.update()
        wire = grow.make(context, f"{name} Cable", 'CABLE', [(part, close), (target, end if two else 'IN')])
        wire.flow_part.role = 'CABLE'
        context.view_layer.update()
        made.update(part=part, wire=wire)
        pairs += [(obj, part, other) for obj, other in near]
        pairs += [(part, wire, close), (target, wire, end if two else 'IN')]
        stepdown._settle(context, net, made, pairs, part if turned else None)
    return part


def _make_room(context, cable, target):
    """Take the end of a cable back from a part. Returns how large the part in between can be."""
    depsgraph = context.evaluated_depsgraph_get()
    shape, other = geometry.shape_of(cable, depsgraph), geometry.shape_of(target, depsgraph)
    path, wide = geometry.tube(shape)
    total = float(geometry.path_lengths(path)[-1])
    end = 0 if other.tree.find_nearest(path[0].tolist())[3] < other.tree.find_nearest(path[-1].tolist())[3] else 1
    usual = grow.SIZE * (wide / 2) / grow.ACROSS['ELECTRIC']
    size = min(usual, 0.45 * total / 1.4)
    left = total - 1.4 * size - wide
    spot = geometry.along(path, np.array([left if end else total - left]))[0]
    anchor.move_end(cable, end, spot)
    context.view_layer.update()
    return size / usual


def _line_up(tree, target, old):
    """Put new nodes where the one behind them was, and move the rest to the right."""
    held = nodes.part_nodes(tree)
    row, seen, near = [], {held[target]}, [held[target]]
    while near:         # back from the target, through new nodes only
        node = near.pop(0)
        for _link, start, end in nodes._wires(tree):
            if end.node == node and start.node.part not in old and start.node not in seen:
                seen.add(start.node)
                row.insert(0, start.node)
                near.append(start.node)
    x, y = held[target].location
    step = nodes.WIDTH + nodes.ROW
    with nodes.quiet():
        for node in tree.nodes:
            if node not in row and node.location.x >= x - 1:
                node.location.x += step * len(row)
        for k, node in enumerate(row):
            node.location = (x + step * k, y)


class FLOW_OT_fix(bpy.types.Operator):
    bl_idname = "flow_sim.fix"
    bl_label = "Fix"
    bl_options = {'REGISTER', 'UNDO'}
    name: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    text: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    index: IntProperty(options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def description(cls, _context, props):
        good = offers(props.name, props.text)[0]
        what = good[props.index].label if props.index < len(good) else "Fix this"
        where = f" in front of {props.name}" if what.startswith("Add") else ""
        return f"{what}{where}. This was tried in a hidden run first, where the problem went away and no new one " \
               "came up. Undo takes it back"

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def execute(self, context):
        good = offers(self.name, self.text)[0]
        if self.index >= len(good):
            self.report({'ERROR'}, "The network has changed, so this fix is out of date")
            return {'CANCELLED'}
        fix = good[self.index]
        old = set(nodes.part_nodes(nodes.ensure(context.scene)))
        try:
            made = apply(context, fix)
        except (ValueError, KeyError) as err:
            self.report({'ERROR'}, f"Could not do this: {err}")
            return {'CANCELLED'}
        nodes.refresh(context.scene, True)
        for where in {row[3] for row in fix.insert if not bench.is_bench(bpy.data.objects[row[3]])}:
            _line_up(context.scene.flow_net.tree, bpy.data.objects[where], old)
        if made:
            for other in context.selected_objects:
                other.select_set(False)
            made.select_set(True)
            context.view_layer.objects.active = made
        forget()
        net = context.scene.flow_net
        if not net.live and net.electric_field:
            from . import run
            run(context)
        self.report({'INFO'}, fix.label)
        return {'FINISHED'}


def draw(layout, name, text):
    """The buttons under a finding."""
    good, tried, busy = offers(name, text)
    col = layout.column(align=True)
    for k, fix in enumerate(good):
        op = col.operator("flow_sim.fix", text=fix.label, icon='TOOL_SETTINGS')
        op.name, op.text, op.index = name, text, k
    if good:
        return
    row = col.row()
    row.enabled = False
    row.scale_y = 0.8
    if busy:
        row.label(text="Testing fixes...", icon='SORTTIME')
    elif tried:
        row.label(text=f"No fix passed the test ({tried} tried)", icon='X')


@timed("Circuit check")
@steady(2.0)
def tick():
    """Tests while Blender has nothing else to do. Live mode calls this by itself."""
    from . import live
    scene = bpy.context.scene
    if scene is None or live.wanted(scene) or not live.stored(scene.flow_net) or bpy.context.mode != 'OBJECT' \
            or bpy.app.is_job_running('RENDER') or live._playing() or live._held():
        return 0.5
    return 0.0 if work(bpy.context) else 0.5


def start():
    if not bpy.app.background:
        bpy.app.timers.register(tick, first_interval=1.0, persistent=True)


def stop():
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
    forget()
