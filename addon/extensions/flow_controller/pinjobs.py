# SPDX-License-Identifier: GPL-3.0-or-later
"""Writes the program that does what the pin rules of a board say, so that the code beside a ready-made circuit is the code that runs.

Only names of real pins and numbers get into it, never text of the user or of a file, so such a program may run without a question.
"""
JOBS = {'HIGH', 'LOW', 'BLINK', 'PWM', 'FADE', 'RULE', 'FOLLOW'}


def _num(v):
    return f"{v:.4g}" if v % 1 else f"{v:.0f}"


def _real(v):
    text = f"{v:.4g}"
    return text if "." in text or "e" in text else text + ".0"


def _rows(core, obj):
    """[(rule, its pin, the pin that it reads)] of the rules that a program can follow, in the order of the pins."""
    key, out = obj.flow_bench.board, []
    find = lambda label: core.boards.pin_of(key, label) if label else None
    for rule in obj.flow_bench.pins:
        pin = find(rule.name)
        if pin is None or pin.gpio is None or rule.mode in JOBS and 'D' not in pin.caps:
            continue
        reads = find(rule.source) if rule.mode in {'RULE', 'FOLLOW'} else None
        if rule.mode in {'RULE', 'FOLLOW'} and (reads is None or reads.gpio is None):
            continue
        out.append((rule, pin, reads))
    return sorted(out, key=lambda row: row[1].gpio)


def has_jobs(core, obj):
    """Whether a program can do what the rules say. Rules that an animation changes stay rules."""
    moving = obj.animation_data
    if moving and (moving.action or moving.drivers or moving.nla_tracks):
        return False
    return any(rule.mode in JOBS for rule, _pin, _reads in _rows(core, obj))


def write(core, obj, language, avr):
    """The program in 'ARDUINO' or 'MICROPYTHON', or None when no pin has a job."""
    if not has_jobs(core, obj):
        return None
    return (_arduino if language == 'ARDUINO' else _python)(core, obj, _rows(core, obj), avr)


def _told(rule, name, reads):
    """What a pin does, in words."""
    seconds, volts, duty = _num(rule.seconds), _num(round(rule.volts, 3)), _num(round(rule.duty, 1))
    text = {'HIGH': "is on", 'LOW': "is off", 'BLINK': f"goes on and off, once every {seconds} s", 'PWM': f"gives pulses and is on {duty}% of the time",
            'FADE': f"swells up and down, once every {seconds} s", 'RULE': f"is on while {reads} is {'above' if rule.when == 'ABOVE' else 'below'} {volts} V",
            'FOLLOW': f"follows the voltage on {reads}: more volts, longer pulses"}[rule.mode]
    return f"Pin {name} {text}" + (", and the other way around" if rule.flipped and rule.mode not in {'HIGH', 'LOW'} else "")


def _measures(core, obj, pin):
    """Whether a pin that is read can measure volts. One with its pull-up on is a button, which is only high or low."""
    return 'A' in pin.caps and 'F' not in pin.caps and not any(r.name == pin.label and r.mode == 'PULLUP' for r in obj.flow_bench.pins)


def _alone(rows):
    """The one pin that blinks while no other pin needs a look, so the program can simply wait."""
    busy = [rule for rule, _pin, _reads in rows if rule.mode in {'BLINK', 'FADE', 'RULE', 'FOLLOW'}]
    return busy[0] if len(busy) == 1 and busy[0].mode == 'BLINK' and 0 < busy[0].duty < 100 else None


def _arduino(core, obj, rows, avr):
    logic, most = core.boards.BOARDS[obj.flow_bench.board].logic, 1023 if avr or core.boards.BOARDS[obj.flow_bench.board].chip == "ESP8266" else 4095
    name = lambda pin: pin.label.partition(".")[0] if pin.label.startswith("A") else str(pin.gpio)
    notes, setup, loop, read, alone = [], [], [], set(), _alone(rows)
    for rule, pin, reads in rows:
        at = name(pin)
        if rule.mode not in JOBS:
            setup.append(f"pinMode({at}, {'INPUT_PULLUP' if rule.mode == 'PULLUP' else 'INPUT'});")
            continue
        notes.append(_told(rule, at, name(reads) if reads else None))
        setup.append(f"pinMode({at}, OUTPUT);")
        on, off = ("LOW", "HIGH") if rule.flipped else ("HIGH", "LOW")
        turned = "255 - " if rule.flipped else ""
        if rule.mode in {'HIGH', 'LOW'}:
            setup.append(f"digitalWrite({at}, {on if rule.mode == 'HIGH' else off});")
        elif rule.mode == 'PWM':
            share = 100 - rule.duty if rule.flipped else rule.duty
            setup.append(f"analogWrite({at}, {round(share * 2.55)});  // of 255")
        elif rule.mode == 'BLINK':
            whole = max(round(rule.seconds * 1000), 2)
            first = min(max(round(whole * rule.duty / 100), 0), whole)
            if rule is alone:
                loop += [f"digitalWrite({at}, {on});", f"delay({first});", f"digitalWrite({at}, {off});", f"delay({whole - first});"]
            else:
                loop.append(f"digitalWrite({at}, millis() % {whole} < {first} ? {on} : {off});")
        elif rule.mode == 'FADE':
            loop += [f"float wave{at} = 0.5 - 0.5 * cos(2 * PI * millis() / {_real(rule.seconds * 1000)});  // from 0 to 1 and back",
                     f"analogWrite({at}, {turned}{_num(round(rule.duty * 2.55))} * wave{at});"]
        else:
            source = name(reads)
            if source not in read:
                read.add(source)
                if _measures(core, obj, reads):
                    loop.append(f"float volts{source} = analogRead({source}) * {_real(logic)} / {most};")
                else:
                    loop.append(f"bool high{source} = digitalRead({source}) == HIGH;")
            measures = _measures(core, obj, reads)
            if rule.mode == 'RULE':
                test = f"volts{source} {'>' if rule.when == 'ABOVE' else '<'} {_real(round(rule.volts, 3))}" if measures else f"{'' if rule.when == 'ABOVE' else '!'}high{source}"
                loop.append(f"digitalWrite({at}, {test} ? {on} : {off});")
            else:
                loop.append(f"analogWrite({at}, {turned}{f'volts{source} / {_real(logic)} * 255' if measures else f'(high{source} ? 255 : 0)'});" + ("" if turned else "  // 0 to 255"))
    body = lambda lines: "".join(f"  {line}\n" for line in lines) or "  // Everything is set up already\n"
    return "".join(f"// {note}\n" for note in notes) + f"\nvoid setup() {{\n{body(setup)}}}\n\nvoid loop() {{\n{body(loop)}}}\n"


def _python(core, obj, rows, avr):
    logic, alone = core.boards.BOARDS[obj.flow_bench.board].logic, _alone(rows)
    name = lambda pin: f'"{pin.label}"' if pin.label.startswith("A") else str(pin.gpio)
    var = lambda pin: "pin_" + (pin.label.partition(".")[0].lower() if pin.label.startswith("A") else str(pin.gpio))
    notes, setup, loop, made, uses = [], [], [], set(), {'Pin'}

    def input_(pin):
        if pin.label in made:
            return
        made.add(pin.label)
        if _measures(core, obj, pin):
            uses.add('ADC')
            setup.append(f"{var(pin)} = ADC(Pin({name(pin)}))")
        else:
            pulled = any(r.name == pin.label and r.mode == 'PULLUP' for r in obj.flow_bench.pins)
            setup.append(f"{var(pin)} = Pin({name(pin)}, Pin.IN{', Pin.PULL_UP' if pulled else ''})")

    for rule, pin, reads in rows:
        if rule.mode not in JOBS:
            input_(pin)
            continue
        if reads:
            input_(reads)
        v = var(pin)
        notes.append(_told(rule, name(pin).strip('"'), name(reads).strip('"') if reads else None))
        on, off = (0, 1) if rule.flipped else (1, 0)
        turned = "1 - " if rule.flipped else ""
        if rule.mode in {'PWM', 'FADE', 'FOLLOW'}:
            uses.add('PWM')
            setup.append(f"{v} = PWM(Pin({name(pin)}), freq=1000)")
        else:
            setup.append(f"{v} = Pin({name(pin)}, Pin.OUT)")
        if rule.mode in {'HIGH', 'LOW'}:
            setup.append(f"{v}.value({on if rule.mode == 'HIGH' else off})")
        elif rule.mode == 'PWM':
            setup.append(f"{v}.duty_u16({round((100 - rule.duty if rule.flipped else rule.duty) * 655.35)})  # of 65535")
        elif rule.mode == 'BLINK':
            whole = max(round(rule.seconds * 1000), 2)
            first = min(max(round(whole * rule.duty / 100), 0), whole)
            if rule is alone:
                loop += [f"{v}.value({on})", f"time.sleep_ms({first})", f"{v}.value({off})", f"time.sleep_ms({whole - first})"]
            else:
                loop.append(f"{v}.value({on} if time.ticks_ms() % {whole} < {first} else {off})")
        elif rule.mode == 'FADE':
            uses.add('math')
            loop += [f"wave = 0.5 - 0.5 * math.cos(2 * math.pi * time.ticks_ms() / {_real(rule.seconds * 1000)})  # from 0 to 1 and back",
                     f"{v}.duty_u16(int(65535 * ({turned}{_num(rule.duty / 100)} * wave)))"]
        else:
            r, measures = var(reads), _measures(core, obj, reads)
            if rule.mode == 'RULE':
                test = f"{r}.read_u16() * {_real(logic)} / 65535 {'>' if rule.when == 'ABOVE' else '<'} {_real(round(rule.volts, 3))}" if measures else f"{r}.value() == {int(rule.when == 'ABOVE')}"
                loop.append(f"{v}.value({on} if {test} else {off})")
            else:
                share = f"{r}.read_u16()" if measures else f"65535 * {r}.value()"
                loop.append(f"{v}.duty_u16({'65535 - ' if rule.flipped else ''}{share})")
    if not alone:
        loop.append("time.sleep_ms(10)" if loop else "time.sleep(1)")
    lines = [*(f"# {note}" for note in notes), f"from machine import {', '.join(sorted(uses - {'math'}))}", *(["import math"] if 'math' in uses else []), "import time", "", *setup, "",
             "while True:", *(f"    {line}" for line in loop)]
    return "\n".join(lines) + "\n"
