# SPDX-License-Identifier: GPL-3.0-or-later
"""What other add-ons, scripts and AI helpers use to build, run and check networks and breadboards.

Everything goes in and out as plain Python values that fit into JSON. An add-on gets this module with

    api = getattr(bpy.types.WindowManager, 'flow_api', None)

and needs no import. API.md describes the format and shows examples.
"""
import difflib
import math

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import anchor, bench, bench_make, boards, brain, canvas, check, components, display, examples, field, fix, grow, leads, live, \
    model, models, nodes, signals, wiring
from .model import GALLON, GPM, PSI

VERSION = 1                 # goes up only when something that worked before stops working
FORMAT = "simblend"
FORMATS = FORMAT, "flow_network"      # the second is from before the add-on got its name, and is read just the same
NET = ("time_scale", "frame_start", "frames", "live", "live_accuracy", "liquid", "density", "viscosity", "fluid_color", "touch_distance",
       "contact_ohms", "connect", "chem_library")
MOST_FACES = 20000          # of a mesh in a description. A finer one comes back as the simple model of its kind
MOST_STEPS = 20000          # of one simulate(), so that a typing mistake does not run for an hour
HIDDEN = {"axis", "watch"}
AT_TANKS = {'CELL': {'tank': "watch", 'second_tank': "watch_other"}, 'LOAD': {'heats': "heats"}, 'RESISTOR': {'heats': "heats"}}      # by name
SIDES = {'IN', 'OUT', 'COIL', 'BASE', 'GATE', 'POWER', 'AUTO'}


class SpecError(ValueError):
    """Something in a description is wrong. problems lists all of it, each with the place where it stands."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


# ---- what there is

def _fields(role, kind=None):
    """The settings of a role, or of one kind of thing on the breadboard."""
    from . import FIELDS, SPANS
    keys = [k for k in FIELDS.get(role, ()) if k not in {"watch", "watch_other", "heats"}]
    if role == 'PUMP':
        keys += ["volts", "watts", "watts_set"]
    if role == 'SENSOR' and kind:
        sort = bench.KINDS[kind].settings['sensor_type']
        keys = [k for k in keys if k in {components.SENSORS[sort].key, SPANS.get(sort)}]
    elif kind:
        keys = [k for k in keys if k not in HIDDEN]
    return keys


def _prop(group, key):
    return group.bl_rna.properties[key]


def _describe(prop, value=None):
    out = {'type': {'FLOAT': "number", 'INT': "integer", 'BOOLEAN': "boolean", 'ENUM': "string", 'STRING': "string"}.get(prop.type, "string"),
           'label': prop.name}
    if prop.description:
        out['about'] = prop.description
    if prop.type in {'FLOAT', 'INT'}:
        out['default'] = _round(prop.default if value is None else value)
        for key, val in (('min', prop.hard_min), ('max', prop.hard_max)):
            if abs(val) < 1e9:
                out[key] = _round(val)
    elif prop.type == 'BOOLEAN':
        out['default'] = bool(prop.default if value is None else value)
    elif prop.type == 'ENUM':
        out['options'] = {item.identifier: item.description or item.name for item in prop.enum_items}
        out['default'] = value or prop.default
    return out


def _round(x):
    if isinstance(x, float):
        return float(f"{x:.6g}") if math.isfinite(x) else None
    return x


def describe(only=None):
    """All parts, boards and settings, with their limits. only: 'index' for one line about each, 'network', 'breadboard',
    'boards', 'settings', 'pin_rules', 'programs', or the name of one kind of part."""
    from . import NAMES, ROLES
    part, texts = bpy.types.Object.bl_rna.properties['flow_part'].fixed_type, {row[0]: row[2] for row in ROLES}
    net = bpy.types.Scene.bl_rna.properties['flow_net'].fixed_type
    pin = next(p for p in bench_make.FlowBench.bl_rna.properties if p.identifier == 'pins').fixed_type

    def network(role):
        row = {'label': NAMES[role], 'about': texts[role], 'carries': "electricity" if role in model.ELECTRIC else "fluid",
               'settings': {k: _describe(part.properties[k]) for k in _fields(role)}}
        if role in model.TUBES:
            row['shape'] = "a tube along points, or between the two things that it connects"
        else:
            key = models.usual(role)
            row['shape'] = "a model with a size, a location and a rotation"
            row['models'] = [k for k, v in models.MODELS.items() if v[1] == role]
            row['size'] = [_round(grow.SIZES.get(role, grow.SIZE) * k) for k in models.MODELS[key][2]]
        row['sides'] = _sides(role)
        if role in {'TANK', 'SUPPLY'}:
            row['contents'] = "{chemical: grams in each liter}, such as {\"NaCl\": 5}"
        for key, prop in AT_TANKS.get(role, {}).items():
            row[key] = f"name of a tank. {part.properties[prop].description or 'The one that it stands in'}"
        return row

    def plug(kind):
        info = bench.KINDS[kind]
        row = {'label': info.label, 'about': info.text, 'settings': {
            k: _describe(part.properties[k], info.settings.get(k)) for k in _fields(info.role, kind)}}
        if kind == 'CONTROLLER':
            row['settings'] = {'usb': _describe(bench_make.FlowBench.bl_rna.properties['usb'])}
            row['board'] = list(boards.BOARDS)
        else:
            row['legs'] = wiring.leg_names(kind)
        if info.role == 'SENSOR' and info.settings['sensor_type'] in components.WATCHERS:
            row['watch'] = "name of the tank in the network that it looks at" if leads.SUITS[kind] == ('TANK',) else "name of the pipe in the network that it looks at"
        return row

    def board(key):
        b = boards.BOARDS[key]
        words = {'D': "output", 'I': "input only", 'A': "analog in", 'P': "PWM", 'U': "pull-up", 'S': "used at start, better avoid", 'F': "taken by memory"}
        return {'label': b.label, 'chip': b.chip, 'logic_volts': b.logic, 'max_amps_per_pin': b.usual, 'pins': {
            p.label: [words[c] for c in p.caps if c in words] if p.gpio is not None or p.caps else [{'V5': "5 V", 'V3': "3.3 V", 'GND': "ground", 'VIN': "battery in"}.get(p.rail, "no use")]
            for p in b.pins}}

    roles = [r for r in NAMES if r not in {'NONE', 'MCU'}]
    kinds = [k for k in bench.KINDS if k not in {'WIRE', 'TERMINAL'}]
    if only and only.upper() in roles + kinds + list(boards.BOARDS):
        key = only.upper()
        return {**({'network': {key: network(key)}} if key in roles else {}), **({'breadboard': {key: plug(key)}} if key in kinds else {}),
                **({'boards': {key: board(key)}} if key in boards.BOARDS else {})}
    if only == 'index':
        return {'format': FORMAT, 'version': VERSION, 'network': {r: f"{NAMES[r]}. {texts[r]}" for r in roles},
                'breadboard': {k: {'about': f"{bench.KINDS[k].label}. {bench.KINDS[k].text}", 'legs': wiring.leg_names(k)} for k in kinds
                               if k not in {'CONTROLLER', 'BOARD'}},
                'boards': {k: f"{b.label}. {b.text}" for k, b in boards.BOARDS.items()},
                'programs': [name for maker in brain.makers().values() for name in getattr(maker, 'languages', ())]}
    out = {'format': FORMAT, 'version': VERSION,
           'network': lambda: {r: network(r) for r in roles}, 'breadboard': lambda: {k: plug(k) for k in kinds},
           'boards': lambda: {k: board(k) for k in boards.BOARDS},
           'settings': lambda: {k: _describe(net.properties[k]) for k in NET},
           'pin_rules': lambda: {k: _describe(pin.properties[k]) for k in ("mode", "duty", "seconds", "source", "when", "volts", "flipped")},
           'programs': lambda: {name: maker.text for maker in brain.makers().values() for name in getattr(maker, 'languages', ())}}
    return {k: v() if callable(v) else v for k, v in out.items() if only in (None, k) or not callable(v)}


def _sides(role):
    if role == 'PUMP':
        return ["IN", "OUT", "POWER"]
    if role in model.COILED:
        return ["IN", "OUT", "COIL"]
    return ["IN", "OUT"] if role in model.TWO_SIDED else []


# ---- reading a description

class _Plan:
    """A description that was read and is ready to be built. problems tells what is wrong with it."""

    def __init__(self, scene, spec, clear):
        self.scene, self.problems, self.watches, self.baths = scene, [], [], []
        self.free = {o.name for o in (*model.parts_in(scene), *bench.items(scene))} if clear else set()
        self.parts, self.plugs, self.links, self.net = [], [], [], {}
        # What a connection can name: {name: ('network', role) or ('bench', kind, board)}
        self.known = {} if clear else {o.name: _what(o) for o in model.parts_in(scene) if o.flow_bench.kind not in {'WIRE', 'TERMINAL'}}
        if not isinstance(spec, dict):
            self.problems.append("The description has to be an object with \"parts\", \"breadboard\" and \"connections\"")
            return
        if spec.get('format', FORMAT) not in FORMATS:
            self.say("format", f"is {spec['format']!r}, but this reads {FORMAT!r}")
        if not isinstance(spec.get('version', VERSION), int) or spec.get('version', VERSION) > VERSION:
            self.say("version", f"is {spec['version']!r}. This add-on reads up to {VERSION}, so update it")
        self._unknown("", spec, {'format', 'version', 'about', 'settings', 'parts', 'breadboard', 'connections'})
        group = scene.flow_net
        for key, value in self._dict("settings", spec.get('settings')).items():
            if key in NET:
                self.net[key] = self._value(f"settings.{key}", _prop(group, key), value)
            else:
                self.say(f"settings.{key}", _unlike(key, NET))
        for k, row in enumerate(self._list("parts", spec.get('parts'))):
            self._part(f"parts[{k}]", row)
        for k, row in enumerate(self._list("breadboard", spec.get('breadboard'))):
            self._plug(f"breadboard[{k}]", row)
        for where, row, plug in self.watches:
            self._watch(where, row, plug)
        for where, name in self.baths:
            if self.known.get(name, ('', ''))[:2] != ('network', 'TANK'):
                self.say(where, f"{name!r} is no tank in the network")
        for k, row in enumerate(self._list("connections", spec.get('connections'))):
            self._link(f"connections[{k}]", row)

    def say(self, where, text):
        self.problems.append(f"{where}: {text}" if where else text)

    def _unknown(self, where, row, allowed):
        for key in row:
            if key not in allowed:
                self.say(f"{where}.{key}".lstrip('.'), _unlike(key, allowed))

    def _dict(self, where, value):
        if value is None:
            return {}
        if not isinstance(value, dict):
            self.say(where, "has to be an object with names and values")
            return {}
        return value

    def _list(self, where, value):
        if value is None:
            return []
        if not isinstance(value, (list, tuple)):
            self.say(where, "has to be a list")
            return []
        return value

    def _numbers(self, where, value, count, least=None):
        if not isinstance(value, (list, tuple)) or len(value) != count or not all(_number(v) for v in value):
            self.say(where, f"has to be a list of {count} numbers")
            return None
        if least is not None and min(value) <= least:
            self.say(where, f"has to be above {least:g}")
            return None
        return [float(v) for v in value]

    def _value(self, where, prop, value):
        """The value that Blender takes, or None after a complaint."""
        kind = prop.type
        if kind == 'BOOLEAN':
            if isinstance(value, bool):
                return value
            self.say(where, "has to be true or false")
        elif kind in {'FLOAT', 'INT'}:
            if not _number(value) or kind == 'INT' and value != int(value):
                self.say(where, "has to be a whole number" if kind == 'INT' else "has to be a number")
            elif not prop.hard_min * (1 - 1e-6 * (prop.hard_min > 0)) <= value <= prop.hard_max:
                self.say(where, f"is {value:g}, but has to be from {prop.hard_min:g} to {prop.hard_max:g}")
            else:
                return int(value) if kind == 'INT' else float(value)
        elif kind == 'ENUM':
            names = [item.identifier for item in prop.enum_items]
            if isinstance(value, str) and value.upper() in names:
                return value.upper()
            self.say(where, _unlike(value, names, "Choose one of"))
        elif isinstance(value, str):
            return value
        else:
            self.say(where, "has to be text")
        return None

    def _name(self, where, row, usual):
        name = row.get('name')
        if name is None:
            name, k = usual, 2
            while name in self.known:
                name, k = f"{usual} {k}", k + 1
        elif not isinstance(name, str) or not name.strip() or len(name) > 60:
            self.say(f"{where}.name", "has to be text of 1 to 60 letters")
            return None
        elif name in self.known or name in bpy.data.objects and name not in self.free:
            self.say(f"{where}.name", f"{name!r} is taken already")
            return None
        return name

    def _settings(self, where, row, role, kind=None):
        out = {}
        group = bpy.types.Object.bl_rna.properties['flow_part'].fixed_type
        allowed = _fields(role, kind)
        if role == 'SOLAR':
            allowed.append("max_watts")
        for key, value in self._dict(f"{where}.settings", row.get('settings')).items():
            if key in allowed:
                got = self._value(f"{where}.settings.{key}", group.properties[key], value)
                if got is not None:
                    out[key] = got
            else:
                self.say(f"{where}.settings.{key}", _unlike(key, allowed))
        return out

    def _part(self, where, row):
        from . import NAMES
        if not isinstance(row, dict):
            return self.say(where, "has to be an object with a type")
        roles = [r for r in NAMES if r not in {'NONE', 'MCU'}]
        role = str(row.get('type', '')).upper()
        if role not in roles:
            return self.say(f"{where}.type", _unlike(row.get('type'), roles, "Choose one of"))
        self._unknown(where, row, {'name', 'type', 'about', 'settings', 'location', 'rotation', 'size', 'model', 'points', 'radius', 'contents', 'mesh', *AT_TANKS.get(role, ())})
        name = self._name(where, row, NAMES[role])
        item = {'name': name, 'role': role, 'settings': self._settings(where, row, role)}
        for key, count, least in (('location', 3, None), ('rotation', 3, None)):
            if row.get(key) is not None:
                item[key] = self._numbers(f"{where}.{key}", row[key], count, least)
        if role in model.TUBES:
            for key in ('location', 'rotation', 'size', 'model', 'mesh'):
                if key in row:
                    self.say(f"{where}.{key}", "a tube has points and a radius instead, or just two connections")
            if row.get('points') is not None:
                rows = self._list(f"{where}.points", row['points'])
                item['points'] = [self._numbers(f"{where}.points[{k}]", p, 3) for k, p in enumerate(rows)]
                if len(rows) < 2 or None not in item['points'] and any(math.dist(a, b) < 1e-4 for a, b in zip(item['points'], item['points'][1:])):
                    self.say(f"{where}.points", "needs two or more points that are apart")
            if row.get('radius') is not None:
                item['radius'] = row['radius'] if _number(row['radius']) and row['radius'] > 0 else self.say(f"{where}.radius", "has to be above 0")
        else:
            for key in ('points', 'radius'):
                if key in row:
                    self.say(f"{where}.{key}", "only cables and pipes have that")
            if row.get('size') is not None:
                size = row['size']
                item['size'] = [size * k for k in models.MODELS[models.usual(role)][2]] if _number(size) and size > 0 else \
                    self._numbers(f"{where}.size", size, 3, 0)
            if row.get('model') is not None:
                looks = [k for k, v in models.MODELS.items() if v[1] == role]
                item['model'] = str(row['model']).upper()
                if item['model'] not in looks:
                    self.say(f"{where}.model", _unlike(row['model'], looks, "Choose one of"))
            if row.get('mesh') is not None:
                item['mesh'] = self._mesh(f"{where}.mesh", row['mesh'])
                for key in ('size', 'model'):
                    if key in row:
                        self.say(f"{where}.{key}", "a part with a mesh of its own has that already")
        if row.get('contents') is not None:
            if role not in {'TANK', 'SUPPLY'}:
                self.say(f"{where}.contents", "only tanks and supplies have that")
            item['contents'] = self._dict(f"{where}.contents", row['contents'])
            for key, grams in item['contents'].items():
                if not _number(grams) or grams < 0:
                    self.say(f"{where}.contents.{key}", "has to be grams in each liter, 0 or more")
        for key in AT_TANKS.get(role, ()):
            if row.get(key) is not None:
                item[key] = row[key]
                self.baths.append((f"{where}.{key}", row[key]))
        self.parts.append(item)
        if name:
            self.known[name] = 'network', role

    def _mesh(self, where, row):
        """A mesh as {"points": [[x, y, z]], "faces": [[k, k, k]], "colors": [[r, g, b]], "paint": [color of each face]}."""
        row = self._dict(where, row)
        self._unknown(where, row, {'points', 'faces', 'colors', 'paint'})
        points, faces = self._list(f"{where}.points", row.get('points')), self._list(f"{where}.faces", row.get('faces'))
        colors, paint = self._list(f"{where}.colors", row.get('colors')), self._list(f"{where}.paint", row.get('paint'))
        whole = lambda v, most: isinstance(v, int) and not isinstance(v, bool) and 0 <= v < most
        if not faces or len(faces) > MOST_FACES or len(points) > 4 * MOST_FACES:
            return self.say(where, f"needs points and 1 to {MOST_FACES} faces")
        for name, rows in (("points", points), ("colors", colors)):
            if not all(isinstance(p, (list, tuple)) and len(p) == 3 and all(_number(v) and abs(v) < 1e6 for v in p) for p in rows):
                return self.say(f"{where}.{name}", "each has to be a list of 3 numbers")
        if not all(isinstance(f, (list, tuple)) and len(f) > 2 and len(set(map(str, f))) == len(f) and all(whole(v, len(points)) for v in f) for f in faces):
            return self.say(f"{where}.faces", "each has to list 3 or more points, by their numbers from 0")
        if paint and (len(paint) != len(faces) or not all(whole(v, len(colors)) for v in paint)):
            return self.say(f"{where}.paint", "has to give the number of a color for each face")
        return {'points': points, 'faces': faces, 'colors': colors, 'paint': paint}

    def _plug(self, where, row):
        if not isinstance(row, dict):
            return self.say(where, "has to be an object with a kind")
        kind, board = str(row.get('kind', '')).upper(), str(row.get('board', 'UNO')).upper()
        if kind in boards.BOARDS:       # {"kind": "UNO"} is short for a controller with that board
            kind, board = 'CONTROLLER', kind
        kinds = [k for k in bench.KINDS if k != 'TERMINAL']
        if kind not in kinds:
            return self.say(f"{where}.kind", _unlike(row.get('kind'), [*kinds, *boards.BOARDS], "Choose one of"))
        info = bench.KINDS[kind]
        if kind == 'CONTROLLER' and board not in boards.BOARDS:
            return self.say(f"{where}.board", _unlike(row.get('board'), list(boards.BOARDS), "Choose one of"))
        more = {'board', 'pins', 'program', 'usb'} if kind == 'CONTROLLER' else {'color'} if kind == 'WIRE' else set()
        watches = info.role == 'SENSOR' and info.settings['sensor_type'] in components.WATCHERS
        self._unknown(where, row, {'name', 'kind', 'about', 'settings', 'at', 'to', 'turn', *more, *(['watch'] if watches else [])})
        label = boards.BOARDS[board].label if kind == 'CONTROLLER' else info.label
        name = None if kind == 'WIRE' else self._name(where, row, label)
        item = {'name': name, 'kind': kind, 'board': board, 'where': where}
        if kind == 'CONTROLLER':
            both = {**self._dict(f"{where}.settings", row.get('settings')), **({'usb': row['usb']} if 'usb' in row else {})}
            self._unknown(f"{where}.settings", both, {'usb'})
            item['settings'], item['usb'] = {}, both.get('usb', True)
            if not isinstance(item['usb'], bool):
                self.say(f"{where}.usb", "has to be true or false")
            item['pins'] = self._pins(f"{where}.pins", row.get('pins'), board)
            if row.get('program') is not None:
                item['program'] = self._program(f"{where}.program", row['program'], board)
        else:
            item['settings'] = self._settings(where, row, info.role, kind) if kind not in {'WIRE', 'BOARD'} else {}
        for key in ('at', 'to'):
            if row.get(key) is not None:
                item[key] = self._numbers(f"{where}.{key}", row[key], 2)
                if item[key] and any(v != int(v) for v in item[key]):
                    self.say(f"{where}.{key}", "has to be whole steps between holes")
        if 'to' in item and not info.reach:
            self.say(f"{where}.to", f"{info.label} has fixed legs, so only \"at\" counts")
        if kind == 'WIRE':
            if None in (item.get('at'), item.get('to')):
                self.say(where, "a wire needs \"at\" and \"to\". A connection makes its own wire, so it is rarely needed")
            tint = str(row.get('color', 'RED')).upper()
            item['tint'] = tint if tint in bench_make.WIRES else self.say(f"{where}.color", _unlike(tint, list(bench_make.WIRES), "Choose one of"))
        turn = row.get('turn', 0)
        item['turn'] = turn if turn in (0, 1, 2, 3) else self.say(f"{where}.turn", "counts quarter turns, 0 to 3")
        self.plugs.append(item)
        if row.get('watch') is not None:
            self.watches.append((f"{where}.watch", item, row['watch']))
        if name and kind != 'BOARD':
            self.known[name] = 'bench', kind, board

    def _pins(self, where, rows, board):
        out, group = {}, bench_make.FlowPin.bl_rna.properties
        for label, rule in self._dict(where, rows).items():
            k = boards.find(board, str(label))
            pin = boards.BOARDS[board].pins[k] if k is not None else None
            if pin is None or pin.gpio is None:
                self.say(f"{where}.{label}", _unlike(str(label), [p.label for p in boards.BOARDS[board].pins if p.gpio is not None]))
                continue
            rule = {'mode': rule} if isinstance(rule, str) else self._dict(f"{where}.{label}", rule)
            self._unknown(f"{where}.{label}", rule, {'mode', 'duty', 'seconds', 'source', 'when', 'volts', 'flipped'})
            now = {}
            for key, value in rule.items():
                if key == 'source':
                    s = boards.find(board, str(value))
                    if s is None:
                        self.say(f"{where}.{label}.source", f"the board has no pin {value!r}")
                    else:
                        now[key] = boards.BOARDS[board].pins[s].label
                elif key in group:
                    now[key] = self._value(f"{where}.{label}.{key}", group[key], value)
            out[pin.label] = now
        return out

    def _program(self, where, row, board):
        languages = {name: (key, maker) for key, maker in brain.makers().items() for name in getattr(maker, 'languages', ())}
        if not isinstance(row, dict) or not isinstance(row.get('code'), str):
            return self.say(where, "needs a language and the code")
        if row.get('language') not in languages:
            return self.say(f"{where}.language", (_unlike(row.get('language'), list(languages), "Choose one of") if languages
                            else "nothing that runs programs is on, so use \"pins\" for simple rules, or turn on SimBlend Controller in the Sim Config tab"))
        key, maker = languages[row['language']]
        for text in maker.problems(row, board):
            self.say(where, text)
        return key, row

    def _watch(self, where, item, name):
        kind = self.known.get(name, ('', ''))
        good = {'TANK'} if leads.SUITS[item['kind']] == ('TANK',) else {'PIPE'} if item['kind'] == 'FLOW' else {'PIPE', 'TANK'}
        if kind[0] != 'network' or kind[1] not in good:
            self.say(where, f"{name!r} is no {' or '.join(sorted(g.lower() for g in good))} in the network")
        item['watch'] = name

    def end(self, where, text):
        """(name, leg or side) of one end of a connection."""
        if isinstance(text, (list, tuple)) and len(text) in (1, 2) and all(isinstance(t, (str, int)) for t in text):
            name, spot = str(text[0]), str(text[1]) if len(text) == 2 else None
        elif isinstance(text, str):
            name, spot = text, None
            if name not in self.known:      # names and legs can both have dots in them
                cuts = [k for k, c in enumerate(text) if c == '.' and text[:k] in self.known]
                if cuts:
                    name, spot = text[:cuts[-1]], text[cuts[-1] + 1:]
        else:
            return self.say(where, "has to be text such as \"Uno.13\"")
        what = self.known.get(name)
        if what is None:
            return self.say(where, _unlike(text, list(self.known)))
        if what[0] == 'bench':
            names = wiring.leg_names(*what[1:])
            if spot is None:
                if len(names) == 1:
                    return name, names[0]
                return self.say(where, f"{name} needs a leg: " + ", ".join(f"{name}.{n}" for n in names[:12]))
            leg = next((n for n in names if n.upper() == spot.upper()), None)
            if leg is None and what[1] == 'CONTROLLER':
                k = boards.find(what[2], spot)
                leg = names[k] if k is not None else None
            if leg is None:
                return self.say(where, f"{name} has no leg {spot!r}. It has " + ", ".join(names))
            return name, leg
        side = (spot or 'AUTO').upper()
        side = 'COIL' if side in {'BASE', 'GATE'} else side
        if side != 'AUTO' and side not in _sides(what[1]):
            if side in {'IN', 'OUT'} and not _sides(what[1]):
                side = 'AUTO'       # harmless, as such a part is the same all over
            else:
                return self.say(where, f"{name} has no side {spot!r}. It has " + (", ".join(_sides(what[1])) or "none, so leave it out"))
        return name, side

    def _link(self, where, row):
        if not isinstance(row, (list, tuple)) or len(row) != 2:
            return self.say(where, "has to be a list of two ends, such as [\"Uno.13\", \"R1.1\"]")
        a, b = self.end(f"{where}[0]", row[0]), self.end(f"{where}[1]", row[1])
        if a is None or b is None:
            return None
        if a[0] == b[0] and self.known[a[0]][0] == 'network':
            return self.say(where, "both ends are the same part")
        kinds = self.known[a[0]], self.known[b[0]]
        for (name, _spot), kind in zip((a, b), kinds):
            other = kinds[0] if kind is kinds[1] else kinds[1]
            if kind[0] == 'network' and other[0] == 'bench' and kind[1] not in model.ELECTRIC | {'PUMP'}:
                return self.say(where, f"{name} carries fluid, and a breadboard can't reach that. Use a relay with a pump, or a LEVEL, FLOW "
                                       "or PRESSURE sensor with \"watch\"")
        if kinds[0][0] == kinds[1][0] == 'network':
            fits = _carries(kinds[0][1], a[1]) & _carries(kinds[1][1], b[1])
            if not fits:
                return self.say(where, f"{a[0]} and {b[0]} do not carry the same thing")
            self.links.append((a, b, 'FLUID' if 'FLUID' in fits else 'ELECTRIC'))
        else:
            self.links.append((a, b, 'BENCH'))
        return None


def _carries(role, side):
    if role == 'PUMP':
        return {'ELECTRIC'} if side == 'POWER' else {'FLUID', 'ELECTRIC'} if side == 'AUTO' else {'FLUID'}
    return {'ELECTRIC'} if role in model.ELECTRIC else {'FLUID'}


def _what(obj):
    b = obj.flow_bench
    return ('bench', b.kind, b.board) if b.kind else ('network', obj.flow_part.role)


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _unlike(key, names, start="There are"):
    names = [str(n) for n in names]
    close = difflib.get_close_matches(str(key or '').upper(), [n.upper() for n in names], 3, 0.6)
    close = [n for n in names if n.upper() in close]
    if close:
        return f"{key!r} is not known. Did you mean {' or '.join(close)}?"
    if not names:
        return f"{key!r} is not known"
    return f"{key!r} is not known. {start} " + ", ".join(names[:60]) + (" and more" if len(names) > 60 else "")


def validate(spec, scene=None, clear=False):
    """The list of what is wrong with a description. Empty when it can be built. Changes nothing."""
    return _Plan(scene or bpy.context.scene, spec, clear).problems


# ---- building

class _Undo:
    """Remembers the scene, to go back when something fails halfway."""

    def __init__(self, scene, clear):
        self.scene, self.old = scene, set(scene.objects)
        self.net = {k: getattr(scene.flow_net, k) for k in NET}
        self.bench = {o: (o.flow_bench.x, o.flow_bench.y, o.flow_bench.x2, o.flow_bench.y2) for o in bench.items(scene)}
        self.links = {o: [[(i.target, i.end, i.target_end) for i in getattr(o.flow_part, key)] for key in ("links", "cuts")]
                      for o in model.parts_in(scene)}
        self.powered = {o: o.flow_part.powered for o in model.parts_in(scene)}
        self.away = {}
        if clear:       # taken out of the scene for now, and deleted once all went well
            for obj in {*model.parts_in(scene), *bench.items(scene)}:
                self.away[obj] = list(obj.users_collection), obj.name
                for group in self.away[obj][0]:
                    group.objects.unlink(obj)
                obj.name = "~" + obj.name[:50]

    def keep(self):
        _delete(self.away)

    def back(self):
        _delete([o for o in self.scene.objects if o not in self.old])
        for obj, (groups, name) in self.away.items():
            for group in groups:
                group.objects.link(obj)
            obj.name = name
        for key, value in self.net.items():
            setattr(self.scene.flow_net, key, value)
        for obj, place in self.bench.items():
            for key, value in zip(("x", "y", "x2", "y2"), place):
                if getattr(obj.flow_bench, key) != value:
                    setattr(obj.flow_bench, key, value)
        for obj, lists in self.links.items():
            obj.flow_part.powered = self.powered[obj]
            for key, rows in zip(("links", "cuts"), lists):
                now = getattr(obj.flow_part, key)
                if [(i.target, i.end, i.target_end) for i in now] != rows:
                    now.clear()
                    for target, one, two in rows:
                        item = now.add()
                        item.target, item.end, item.target_end = target, one, two


def _delete(objs):
    for obj in list(objs):
        mesh = obj.data
        bpy.data.objects.remove(obj)
        if isinstance(mesh, bpy.types.Mesh) and mesh.users == 0:
            bpy.data.meshes.remove(mesh)


def build(spec, scene=None, clear=False, undo=True):
    """Make everything in a description. Adds to the scene, or takes the place of all that is there with clear.

    Either all of it is built, or nothing changes and SpecError tells why. Returns {name in the description: object}.
    """
    scene = scene or bpy.context.scene
    if bpy.context.mode != 'OBJECT':
        raise SpecError(["Leave Edit Mode first"])
    plan = _Plan(scene, spec, clear)
    if plan.problems:
        raise SpecError(plan.problems)
    before, empty = _Undo(scene, clear), clear or not bench.items(scene)
    try:
        made = _make(scene, plan)
    except Exception as err:
        before.back()
        nodes.schedule(survey=True)
        if isinstance(err, SpecError):
            raise
        raise SpecError([str(err) or type(err).__name__]) from err
    before.keep()
    if empty:
        from . import bench_view
        bench_view.now.all(zoom=0.0)        # so that the breadboard shows all of it
    _done("Build Network", undo)
    return made


def _done(text, undo=True):
    bpy.context.view_layer.update()
    nodes.schedule(survey=True)
    if undo and not bpy.app.background and bpy.context.window_manager.windows:
        with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
            bpy.ops.ed.undo_push(message=text)


def _make(scene, plan):
    context, made = bpy.context, {}
    for key, value in plan.net.items():
        setattr(scene.flow_net, key, value)
    old = {o.name: o for o in model.parts_in(scene)}
    _solids(context, scene, plan, made)
    context.view_layer.update()
    if plan.plugs or any(kind == 'BENCH' for *_ends, kind in plan.links):
        table = wiring.Bench(scene)
        rows = sorted(plan.plugs, key=lambda i: (i['kind'] != 'BOARD', 'at' not in i, i['kind'] != 'CONTROLLER', i['kind'] == 'WIRE'))
        for item in rows:
            made_ = _put(table, item)
            if item['name']:
                made[item['name']] = made_
    _tubes(context, scene, plan, made)
    for item in plan.plugs:
        if item.get('watch'):
            made[item['name']].flow_part.watch = made.get(item['watch']) or old[item['watch']]
    for item in plan.parts:
        for key, prop in AT_TANKS.get(item['role'], {}).items():
            if item.get(key):
                setattr(made[item['name']].flow_part, prop, made.get(item[key]) or old[item[key]])
    for a, b, kind in plan.links:
        if kind == 'BENCH':
            _plug_in(table, *((made.get(name) or old[name], spot) for name, spot in (a, b)))
    context.view_layer.update()
    _apart(scene, plan, made, old)
    anchor.capture(scene)
    return made


def _settle(obj, settings):
    for key, value in settings.items():
        setattr(obj.flow_part, key, value)


def _solids(context, scene, plan, made):
    """Everything of the network with a body of its own."""
    todo = [i for i in plan.parts if i['role'] not in model.TUBES]
    spots = _row(context, scene, plan, [i for i in todo if not i.get('location')])
    home = Vector(scene.cursor.location)
    for item in todo:
        role = item['role']
        look = item.get('model') or models.usual(role)
        size = item.get('size') or [grow.SIZES.get(role, grow.SIZE) * k for k in models.MODELS[look][2]]
        spot = item.get('location')
        if spot is None:
            spot = Vector(spots[item['name']]) + Vector((0, 0, size[2] / 2))
        turn = [math.radians(v) for v in item.get('rotation') or (0, 0, 0)]
        obj = _own(context, item, spot, turn) if item.get('mesh') else examples.model(context, item['name'], look, Vector(spot) - home, size, turn)
        _own_name(obj, item['name'])
        _settle(obj, item['settings'])
        for name, grams in item.get('contents', {}).items():
            row = obj.flow_part.contents.add()
            row.name, row.grams = name, grams
        made[item['name']] = obj


def _own(context, item, spot, turn):
    """A part with a mesh that came along. Its location is the origin of the mesh."""
    row, mesh = item['mesh'], bpy.data.meshes.new(item['name'])
    mesh.from_pydata(row['points'], [], row['faces'])
    for color in row['colors'] if row['paint'] else ():
        mesh.materials.append(_material(color))
    if row['paint']:
        mesh.polygons.foreach_set('material_index', row['paint'])
    mesh.validate()
    mesh.update()
    obj = examples.add(context, item['name'], mesh, item['role'], {})
    obj.location, obj.rotation_euler = spot, turn
    return obj


def _material(color):
    title = "Flow Color " + "".join(f"{round(255 * min(max(v, 0), 1)):02x}" for v in color)
    found = bpy.data.materials.get(title)
    if found is None:
        found = bpy.data.materials.new(title)
        found.diffuse_color = (*(min(max(float(v), 0), 1) for v in color), 1)
        if bpy.app.version < (5, 0, 0):
            found.use_nodes = True
        shader = next((n for n in found.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None) if found.node_tree else None
        if shader:
            shader.inputs['Base Color'].default_value = found.diffuse_color
    return found


def color_of(found):
    """The plain color of a material."""
    if found is None:
        return 0.8, 0.8, 0.8
    shader = next((n for n in found.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None) if found.node_tree else None
    socket = shader.inputs['Base Color'] if shader else None
    return tuple(socket.default_value[:3] if socket and not socket.is_linked else found.diffuse_color[:3])


def _own_name(obj, name):
    if obj.name != name:
        raise SpecError([f"The name {name!r} is taken already"])


def _row(context, scene, plan, items):
    """Places for parts without one: along the way that things flow, from left to right."""
    names = [i['name'] for i in plan.parts]
    near = {n: [] for n in names}
    for (a, _x), (b, _y), kind in plan.links:
        if kind != 'BENCH' and a in near and b in near:
            near[a].append(b)
    rank = dict.fromkeys(names, 0)
    for _round_ in names:
        for a, rows in near.items():
            for b in rows:
                if rank[b] <= rank[a] < len(names):
                    rank[b] = rank[a] + 1
        if max(rank.values(), default=0) >= len(names):
            break
    order = sorted({min(rank[i['name']], len(names)) for i in items})
    wide = max([max(i.get('size') or [grow.SIZES.get(i['role'], grow.SIZE) * k for k in models.MODELS[models.usual(i['role'])][2]]) for i in items], default=1.0)
    boxes = grow._boxes(context, ())
    left = max([float(high[0]) for _low, high in boxes] + [scene.cursor.location.x - wide]) + wide
    rows, out = {}, {}
    for item in items:
        column = order.index(min(rank[item['name']], len(names)))
        lane = 0 if item['role'] in model.FLUID else 1
        place = rows[column, lane] = rows.get((column, lane), -1) + 1
        out[item['name']] = left + column * wide * 1.6, scene.cursor.location.y + (place * wide * 1.6 if lane == 0 else -(place + 1) * wide * 1.6), scene.cursor.location.z
    return out


def _put(table, item):
    """One thing on the breadboard."""
    kind, where = item['kind'], item['where']
    if 'at' in item:
        from .bench_view import ghost
        x, y = (int(v) for v in item['at'])
        reach = bench.KINDS[kind].reach
        x2, y2 = (int(v) for v in item.get('to') or (x + reach, y))
        if not table.room.fits(ghost(kind, x, y, x2, y2, item['turn'], item['board'])):
            raise SpecError([f"{where}.at: {item['name'] or 'the wire'} does not fit there. Leave \"at\" out to have a place chosen"])
        obj = table.add(kind, x, y, x2, y2, turn=item['turn'], board=item['board'], name=item['name'],
                        **({'tint': item['tint']} if 'tint' in item else {}))
    else:
        try:
            obj = table.place(kind, item['board'], item['name'])
        except wiring.NoRoom as err:
            raise SpecError([f"{where}: {err}"]) from err
    if item['name']:
        _own_name(obj, item['name'])
    _settle(obj, item['settings'])
    if kind == 'CONTROLLER':
        obj.flow_bench.usb = item['usb']
        _rules(obj, item['pins'])
        if item.get('program'):
            key, row = item['program']
            brain.makers()[key].write(obj, row)
            obj.flow_bench.brain = key
    return obj


def _rules(obj, pins):
    for label, rule in pins.items():
        row = bench_make.rule(obj, label, True)
        for key, value in rule.items():
            setattr(row, key, value)


def _plug_in(table, one, two):
    (a, x), (b, y) = one, two
    if not bench.is_bench(a):
        (a, x), (b, y) = (b, y), (a, x)
    pin = a, wiring.leg(a, x)
    if bench.is_bench(b):
        return table.join(pin, (b, wiring.leg(b, y)))
    return table.lead(pin, b, y)


def _faces(role, side, first, kind):
    """The side of a part that a tube leaves by."""
    if role == 'PUMP' and kind == 'ELECTRIC':
        return 'POWER'
    return side if side != 'AUTO' else 'OUT' if first else 'IN'


def _tubes(context, scene, plan, made):
    """Cables and pipes, along their points or from part to part. Connections without one get one."""
    tubes = {i['name']: i for i in plan.parts if i['role'] in model.TUBES}
    kinds = dict(plan.known)
    find = lambda name: made.get(name) or scene.objects[name]
    ends = {name: [] for name in tubes}
    for a, b, kind in plan.links:
        if kind == 'BENCH':
            continue
        for one, two, first in ((a, b, False), (b, a, True)):
            if one[0] in tubes:
                ends[one[0]].append((two, first, kind))
    for item in tubes.values():
        if item.get('points'):
            home = np.array(scene.cursor.location)
            usual = grow.ACROSS['ELECTRIC' if item['role'] == 'CABLE' else 'FLUID']
            obj = examples.tube(context, item['name'], item['role'], [np.array(p) - home for p in item['points']], item.get('radius') or usual)
            made[item['name']] = obj
    todo = [i for i in tubes.values() if i['name'] not in made]
    while todo:
        ready = lambda name: name not in tubes or name in made
        item = max(todo, key=lambda i: sum(ready(two[0]) for two, *_rest in ends[i['name']]))
        todo.remove(item)
        near = [(find(two[0]), _faces(kinds[two[0]][1], two[1], not first, kind)) for two, first, kind in ends[item['name']] if ready(two[0])]
        # The one that it comes from is the start
        obj = grow.make(context, item['name'], item['role'], near[:2])
        obj.flow_part.role = item['role']
        context.view_layer.update()
        made[item['name']] = obj
    for name, item in tubes.items():
        _own_name(made[name], name)
        _settle(made[name], item['settings'])
    context.view_layer.update()
    for a, b, kind in plan.links:
        if kind == 'BENCH':
            continue
        if kind == 'ELECTRIC':
            for name, _side in (a, b):
                if kinds[name][1] == 'PUMP':
                    find(name).flow_part.powered = True
        if kinds[a[0]][1] in model.TUBES or kinds[b[0]][1] in model.TUBES:
            _tie(find(a[0]), a[1], find(b[0]), b[1], kind)
            continue
        name, n, title = f"{a[0]} to {b[0]}"[:58], 2, f"{a[0]} to {b[0]}"[:55]
        while name in bpy.data.objects:
            name, n = f"{title} {n}", n + 1
        role = 'CABLE' if kind == 'ELECTRIC' else 'PIPE'
        ends_ = [(find(a[0]), _faces(kinds[a[0]][1], a[1], True, kind)), (find(b[0]), _faces(kinds[b[0]][1], b[1], False, kind))]
        obj = grow.make(context, name, role, ends_)
        obj.flow_part.role = role
        made[name] = obj
        context.view_layer.update()
        for part, side in ends_:
            _tie(part, side if part.flow_part.role in model.TWO_SIDED else 'AUTO', obj, 'AUTO', kind)


def _tie(a, one, b, two, kind):
    """Join two parts of the network, by the sides that are meant."""
    sides = []
    for obj, side in ((a, one), (b, two)):
        role = obj.flow_part.role
        if role == 'PUMP' and kind == 'ELECTRIC' or role not in model.TWO_SIDED:
            side = 'AUTO'
        sides.append(side)
    for k, (obj, first) in enumerate(((a, True), (b, False))):
        if sides[k] == 'AUTO' and obj.flow_part.role in model.TWO_SIDED and not (obj.flow_part.role == 'PUMP' and kind == 'ELECTRIC'):
            sides[k] = 'OUT' if first else 'IN'
    nodes._remove(a, b, "cuts")
    nodes._remove(a, b, "links")
    item = a.flow_part.links.add()
    item.target, item.end, item.target_end = b, *sides


def _apart(scene, plan, made, old):
    """Parts that touch by accident, because of where they stand, do not connect."""
    fresh = {o for o in made.values() if not o.flow_bench.kind}
    if not fresh:
        return
    for a, b, _i, _j in model.touching(scene):
        if (a in fresh or b in fresh) and nodes.find_link(a, b)[0] is None and not any(c.target == b for c in a.flow_part.cuts):
            a.flow_part.cuts.add().target = b


# ---- changing what is there

def _find(scene, name):
    obj = scene.objects.get(name)
    if obj is None or obj.type != 'MESH' or not (obj.flow_part.role != 'NONE' or obj.flow_bench.kind):
        names = [o.name for o in {*model.parts_in(scene), *bench.items(scene)}]
        raise SpecError([_unlike(name, sorted(names))])
    return obj


def change(name, scene=None, undo=True, **what):
    """Change a part that is there. what: "settings", and for a board also "pins", "program" and "usb", as in a description."""
    scene = scene or bpy.context.scene
    obj = _find(scene, name)
    plan = _Plan(scene, {}, False)
    role, b = obj.flow_part.role, obj.flow_bench
    plan._unknown(name, what, {'settings', 'contents', *(('pins', 'program', 'usb') if b.kind == 'CONTROLLER' else ()), *(('location', 'rotation') if not b.kind else ()),
                               *(('watch',) if role == 'SENSOR' else ()), *(AT_TANKS.get(role, ()) if not b.kind else ())})
    settings = plan._settings(name, what, role, b.kind or None) if b.kind != 'CONTROLLER' else {}
    pins = plan._pins(f"{name}.pins", what.get('pins'), b.board)
    program = plan._program(f"{name}.program", what['program'], b.board) if what.get('program') is not None else None
    places = {k: plan._numbers(f"{name}.{k}", what[k], 3) for k in ('location', 'rotation') if k in what}
    if 'watch' in what and not leads.reads(obj.flow_part.sensor_type, _find(scene, what['watch'])):
        plan.say(f"{name}.watch", f"{what['watch']} is not something that it can read")
    tanks = {prop: what[key] for key, prop in AT_TANKS.get(role, {}).items() if key in what and not b.kind}
    for prop, tank in tanks.items():
        if tank and not leads.reads('LEVEL', _find(scene, tank)):
            plan.say(name, f"{tank} is no tank")
    if not isinstance(what.get('usb', True), bool):
        plan.say(f"{name}.usb", "has to be true or false")
    if plan.problems:
        raise SpecError(plan.problems)
    _settle(obj, settings)
    if 'watch' in what:
        obj.flow_part.watch = _find(scene, what['watch'])
    for prop, tank in tanks.items():
        setattr(obj.flow_part, prop, _find(scene, tank) if tank else None)
    if 'contents' in what:
        obj.flow_part.contents.clear()
        for key, grams in what['contents'].items():
            row = obj.flow_part.contents.add()
            row.name, row.grams = key, grams
    if 'location' in places:
        port = obj.data.get('flow_port')
        middle = obj.matrix_world.to_3x3() @ Vector(port) if port else Vector()
        obj.location = Vector(places['location']) - middle
    if 'rotation' in places:
        obj.rotation_euler = [math.radians(v) for v in places['rotation']]
    if 'usb' in what:
        b.usb = what['usb']
    _rules(obj, pins)
    if pins and not program and b.brain:
        brain.adopt([obj])
    if program:
        brain.makers()[program[0]].write(obj, program[1])
        b.brain = program[0]
    elif 'program' in what:
        b.brain = ''
    _done(f"Change {name}", undo)


def remove(names, scene=None, undo=True):
    """Delete parts, by their names, with the jumper wires that then lead nowhere."""
    scene = scene or bpy.context.scene
    objs = [_find(scene, n) for n in ([names] if isinstance(names, str) else names)]
    plugs = [o for o in objs if bench.is_bench(o)]
    if plugs:
        wiring.Bench(scene).remove(plugs)
    _delete([o for o in objs if o not in plugs])
    _done("Delete Parts", undo)


def connect(a, b, scene=None, undo=True):
    """Join two ends, such as "Uno.13" and "R1.1", or "Uno.7" and "Pump Relay.COIL"."""
    build({'connections': [[a, b]]}, scene, undo=undo)


def disconnect(a, b, scene=None, undo=True):
    """Undo a connection. Between parts of the network, the cable or pipe itself stays."""
    scene = scene or bpy.context.scene
    plan = _Plan(scene, {}, False)
    ends = [plan.end("a", a), plan.end("b", b)]
    if plan.problems:
        raise SpecError(plan.problems)
    (one, x), (two, y) = ((scene.objects[name], spot) for name, spot in ends)
    if not bench.is_bench(one):
        (one, x), (two, y) = (two, y), (one, x)
    if bench.is_bench(one):
        table, pin = wiring.Bench(scene), (one, wiring.leg(one, x))
        if bench.is_bench(two):
            found = table.part(pin, (two, wiring.leg(two, y)))
        else:
            wires = [o for o, _k in table.groups().get(table.group(pin), ()) if o.flow_bench.kind == 'TERMINAL' and leads.goes_to(o) == two]
            found = bool(wires)
            table.remove(wires)
        if not found:
            raise SpecError([f"No wire joins {a} and {b}"])
    else:
        nodes._remove(one, two, "links")
        nodes._remove(one, two, "cuts")
        one.flow_part.cuts.add().target = two
    _done("Disconnect", undo)


# ---- writing a description

def read(scene=None, layout=True, meshes=False, only=None):
    """The scene as a description that build() takes. Without layout it leaves out places and jumper wires, for less to read.

    meshes: parts with a mesh of their own bring it along, or else they come back as simple models. only: the objects to read."""
    scene = scene or bpy.context.scene
    net, parts, plugs, links = scene.flow_net, [], [], []
    for obj in model.network_parts(scene):
        if only is not None and obj not in only:
            continue
        role = obj.flow_part.role
        row = {'name': obj.name, 'type': role}
        settings = _changed(obj.flow_part, _fields(role), {})
        if settings:
            row['settings'] = settings
        if obj.flow_part.contents:
            row['contents'] = {c.name: _round(c.grams) for c in obj.flow_part.contents}
        for key, prop in AT_TANKS.get(role, {}).items():
            tank = getattr(obj.flow_part, prop)
            if tank and (only is None or tank in only):
                row[key] = tank.name
        if layout:
            _shape(obj, row, meshes)
        parts.append(row)
    names = {r['name'] for r in parts}
    try:
        joints = _joints(scene)
    except ValueError:      # nothing connects yet
        joints = []
    links += joints
    order = {'BOARD': 0, 'CONTROLLER': 1, 'WIRE': 3}
    for obj in sorted(bench.items(scene), key=lambda o: (order.get(o.flow_bench.kind, 2), o.name)):
        b = obj.flow_bench
        if only is not None and obj not in only:
            continue
        if b.kind == 'TERMINAL' or b.kind in {'WIRE', 'BOARD'} and not layout:
            continue
        row = {'name': obj.name, 'kind': b.kind}
        if b.kind == 'WIRE':
            row = {'kind': 'WIRE', 'color': b.tint}
        info = bench.KINDS[b.kind]
        if layout:
            row['at'] = [b.x, b.y]
            if info.reach:
                row['to'] = [b.x2, b.y2]
            if b.turn % 4:
                row['turn'] = b.turn % 4
        if b.kind == 'CONTROLLER':
            row['board'] = b.board
            if not b.usb:
                row['usb'] = False
            pins = {p.name: _pin_rule(p) for p in b.pins if p.mode != 'INPUT'}
            if pins:
                row['pins'] = pins
            maker = brain.maker_of(obj)
            if maker:
                row['program'] = maker.read(obj)
        elif b.kind not in {'WIRE', 'BOARD'}:
            settings = _changed(obj.flow_part, _fields(info.role, b.kind), info.settings)
            if settings:
                row['settings'] = settings
            if obj.flow_part.watch and obj.flow_part.watch.name in names:
                row['watch'] = obj.flow_part.watch.name
        plugs.append(row)
    from . import bench_nodes
    kept = None if only is None else {o.name for o in only}
    if kept is not None:
        links = [pair for pair in links if all(end in kept or end.rpartition('.')[0] in kept for end in pair)]
    for (a, k), (b, m) in bench_nodes.links_of(scene, only):
        one = scene.objects[a]
        two = scene.objects[b]
        end = f"{b}.{m if m != 'AUTO' else ''}".rstrip('.') if isinstance(m, str) else f"{b}.{_leg(two, m)}"
        links.append([f"{a}.{_leg(one, k)}", end])
    out = {'format': FORMAT, 'version': VERSION, 'settings': _changed(net, NET, {}), 'parts': parts, 'breadboard': plugs, 'connections': links}
    return {k: v for k, v in out.items() if v or k in {'format', 'version'}}


def _leg(obj, k):
    return wiring.leg_names(obj.flow_bench.kind, obj.flow_bench.board)[k]


def _changed(group, keys, usual):
    """The settings that are not what a new part has."""
    out = {}
    for key in keys:
        prop, value = _prop(group, key), getattr(group, key)
        if key == "panel_watts":
            if group.max_watts:
                out["max_watts"] = _round(group.max_watts)
            continue
        plain = usual.get(key, prop.default)
        same = abs(value - plain) <= 1e-6 * max(abs(plain), 1e-6) if prop.type == 'FLOAT' else value == plain
        if not same:
            out[key] = _round(value)
    return out


def _pin_rule(row):
    keys = {'PWM': ("duty",), 'BLINK': ("seconds", "duty"), 'FADE': ("seconds", "duty"), 'RULE': ("source", "when", "volts"), 'FOLLOW': ("source",)}.get(row.mode, ())
    return {'mode': row.mode, **{k: _round(getattr(row, k)) for k in keys}, **({'flipped': True} if row.flipped else {})}


def _own_mesh(obj):
    """The mesh of a part that is not one of the simple models, or None."""
    look = obj.data.get('flow_model')
    if look in models.MODELS and not obj.modifiers and obj.data.get('flow_points', len(obj.data.vertices)) == len(obj.data.vertices):
        return None
    solid = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = solid.to_mesh()
    try:
        if not 0 < len(mesh.polygons) <= MOST_FACES:
            return None
        size = np.array(obj.matrix_world.to_scale())
        spots = np.empty(len(mesh.vertices) * 3)
        mesh.vertices.foreach_get('co', spots)
        slots = [color_of(m) for m in mesh.materials] or [(0.8, 0.8, 0.8)]
        paint = [min(p.material_index, len(slots) - 1) for p in mesh.polygons]
        return {'points': [[_round(float(v)) for v in p] for p in spots.reshape(-1, 3) * size], 'faces': [list(p.vertices) for p in mesh.polygons],
                'colors': [[_round(float(v)) for v in c] for c in slots], 'paint': paint}
    finally:
        solid.to_mesh_clear()


def _shape(obj, row, meshes=False):
    """Where a part is, and how large. The mesh of another shape comes back as the simple model of its kind."""
    from . import geometry
    role = obj.flow_part.role
    if role in model.TUBES:
        try:
            shape = geometry.shape_of(obj, bpy.context.evaluated_depsgraph_get())
            path, across = geometry.tube(shape)
        except ValueError:
            return
        row['points'] = [[_round(float(v)) for v in p] for p in _simpler(np.array(path), across / 8)]
        row['radius'] = _round(float(across) / 2)
        return
    own = _own_mesh(obj) if meshes else None
    port = obj.data.get('flow_port')
    low, high = (np.array([f(c[k] for c in obj.bound_box) for k in range(3)]) for f in (min, max))
    centre = obj.matrix_world @ Vector(port if port else (low + high) / 2)
    row['location'] = [_round(round(v, 5)) for v in (obj.matrix_world.translation if own else centre)]
    if own:
        row['mesh'] = own
    else:
        row['size'] = [_round(float(v)) for v in (high - low) * np.array(obj.matrix_world.to_scale())]
    turn = [math.degrees(v) for v in obj.matrix_world.to_euler()]
    if any(abs(v) > 0.01 for v in turn):
        row['rotation'] = [_round(round(v, 3)) for v in turn]
    look = obj.data.get('flow_model')
    if not own and look in models.MODELS and look != models.usual(role):
        row['model'] = look


def _simpler(path, off):
    """Fewer points along the same way."""
    if len(path) < 3:
        return path
    a, b = path[0], path[-1]
    way = b - a
    along = np.clip((path - a) @ way / max(float(way @ way), 1e-12), 0, 1)[:, None]
    far = np.linalg.norm(path - (a + along * way), axis=1)
    k = int(far.argmax())
    if far[k] <= off:
        return np.array((a, b))
    return np.concatenate((_simpler(path[:k + 1], off)[:-1], _simpler(path[k:], off)))


def _joints(scene):
    """[[one end, other end]] of what connects in the network, by touch or by a link."""
    seen, out = set(), []
    sim = model.Simulation(bpy.context)
    for d, rows in sim.joints.items():
        for a, i, b, j in rows:
            if a.bench or b.bench:
                continue
            ends = []
            for part, k in ((a, i), (b, j)):
                role, side = part.role, part.spots[k].get('side')
                word = 'POWER' if role == 'PUMP' and d == 'ELECTRIC' else ('IN', 'OUT', 'COIL')[side] \
                    if role in model.TWO_SIDED and side in (0, 1, 2) else ''
                ends.append(f"{part.obj.name}.{word}".rstrip('.'))
            # What gives comes first
            if ends[0].endswith('.IN') or ends[1].endswith('.OUT'):
                ends.reverse()
            if tuple(ends) not in seen:
                seen.add(tuple(ends))
                out.append(ends)
    return out


# ---- running it

def simulate(seconds=10.0, scene=None, series=(), points=50):
    """Run the scene in memory, apart from what the timeline shows.

    seconds counts simulated time. series names parts whose values over time come back too, as up to so many points.
    Returns {"seconds", "step", "parts": {name: {what: {"min", "max", "last"}}}, "pins", "findings", "programs", "series"}.
    """
    scene = scene or bpy.context.scene
    if not _number(seconds) or seconds <= 0:
        raise SpecError(["seconds has to be above 0"])
    for name in series:
        _find(scene, name)
    sim, frames = _run(scene, float(seconds))
    return _summary(sim, frames, series, points)


def redraw():
    """Draw the editors of SimBlend again."""
    from . import bench_view
    nodes.redraw()
    bench_view.redraw()


def _run(scene, seconds):
    brain.prepare(scene)
    try:
        sim = model.Simulation(bpy.context)
    except ValueError as err:
        raise SpecError([str(err)]) from err
    sim.begin(*live.ACCURACY[scene.flow_net.live_accuracy][:2])
    frames = max(math.ceil(seconds / sim.step_seconds - 1e-9), 2)
    if frames * sim.steps > MOST_STEPS:       # then in larger steps
        frames = MOST_STEPS // sim.steps
        sim.dt = seconds / frames / sim.steps
        sim.step_seconds = seconds / frames
        sim.notes.append(f"This is a long time, so each step was {sim.dt:.3g} s. Fast changes in between are left out")
    setup = live.Setup(scene)
    for f in range(frames):
        old = setup.pose(scene.flow_net.frame_start + f) if setup.keyed else ()
        try:
            sim.step(f)
        finally:
            live._put_back(old)
    return sim, frames


ELECTRIC = (('volts', 'across', 1.0), ('amps', 'flow', 1.0), ('watts', 'watts', 1.0), ('watts_lost', 'loss', 1.0))
FLUID = (('psi', 'pot', 1 / PSI), ('gpm', 'flow', 1 / GPM))
MORE = {'BATTERY': (('charge', 'fill', 100.0),), 'TANK': (('full', 'fill', 100.0), ('gallons', 'store', 1 / GALLON)), 'PIPE': (('feet_per_second', 'speed', 1 / 0.3048),),
        'MOTOR': (('speed', 'speed', 100.0),), 'RELAY': (('coil_volts', 'coil', 1.0), ('on', 'state', 1.0)), 'FUSE': (('blown', 'state', 1.0),), 'MCU': (('running', 'state', 1.0),),
        'TRANSISTOR': (('base_volts', 'coil', 1.0),), 'CAPACITOR': (('ripple_volts', 'ripple', 1.0),),
        **{role: (('volts_out', 'pot', 1.0),) for role in ('CONVERTER', 'INVERTER', 'RECTIFIER', 'PWM', 'SENSOR', 'POTENTIOMETER')}}


def _summary(sim, frames, series, points):
    out = {'seconds': _round(frames * sim.step_seconds), 'step': _round(sim.dt), 'parts': {}, 'pins': {}, 'findings': _findings(sim)}
    when = np.unique(np.linspace(0, frames - 1, min(max(int(points), 2), frames)).round().astype(int))
    if series:
        out['series'] = {'seconds': [_round(float(k * sim.step_seconds + sim.dt)) for k in when]}
    for d, parts in sim.parts.items():
        table = np.array(sim.record[d]['table'])
        if not len(table):
            continue
        for k, (name, part) in enumerate(parts.items()):
            if part.obj.flow_bench.kind in {'WIRE', 'TERMINAL'}:
                continue
            rows = {}
            for word, column, scale in ((*ELECTRIC, *MORE.get(part.role, ())) if d == 'ELECTRIC' else (*FLUID, *MORE.get(part.role, ()))):
                rows[word] = table[:, k, model.COLUMNS.index(column)] * scale
            if part.role == 'SENSOR':
                kind = part.obj.flow_part.sensor_type
                if kind in components.WATCHERS and name in sim.sees:
                    rows['reads_percent'] = table[:, k, model.COLUMNS.index('fill')] * 100
            if d == 'FLUID' and part.role in {'TANK', 'SUPPLY'} and sim.engine and sim.record[d]['life']:
                life = np.array([row[k] for row in sim.record[d]['life']], float)
                for n, (word, _label, unit) in enumerate(sim.engine.readouts):
                    if not np.isnan(life[:, n]).all():
                        rows[{'degrees': "celsius", 'conduct': "ms_per_cm", 'fizz': "gas_liters_per_minute", 'cloud': "solids_afloat_g_per_liter",
                              'settled': "solids_settled_g"}.get(word, word)] = np.nan_to_num(life[:, n])
            place = out['parts'].setdefault(name, {})
            place.update({w: {'min': _round(float(v.min())), 'max': _round(float(v.max())), 'last': _round(float(v[-1]))} for w, v in rows.items()})
            if d == 'FLUID' and sim.mix.names and part.role != 'PUMP':
                last = display.mixtures(sim, [part], np.asarray(sim.record[d]['conc'][-1]))[0]
                place['grams_per_liter'] = {n: _round(float(g)) for n, g in zip(sim.mix.names, last) if n[0] != '~' and g >= 1e-4}
                if getattr(part, 'still', None) and sim.reacts:
                    place['grams_settled'] = {n: _round(v * sim.engine.mass[sim.engine.at[n]]) for n, v in part.still.items() if n in sim.engine.at and v * sim.engine.mass[sim.engine.at[n]] > 1e-3}
            if name in series:
                out['series'].setdefault(name, {}).update({w: [_round(float(v[k_])) for k_ in when] for w, v in rows.items()})
    legs, pins = sim.legs(), np.array(sim.record['ELECTRIC']['pins'])
    for k, (part, leg, _spots) in enumerate(legs):
        if part.role != 'MCU' or not len(pins):
            continue
        volts, amps = pins[:, k, 0], pins[:, k, 1]
        out['pins'].setdefault(part.obj.name, {})[_leg(part.obj, leg)] = {
            'volts': {'min': _round(float(volts.min())), 'max': _round(float(volts.max())), 'last': _round(float(volts[-1]))},
            'amps_out': _round(float(-amps[-1]))}
    said = {name: part.brain.said() for name, part in sim.parts['ELECTRIC'].items() if hasattr(getattr(part, 'brain', None), 'said')}
    if said:
        out['serial'] = said
    for part in sim.parts['ELECTRIC'].values():
        if hasattr(getattr(part, 'brain', None), 'close'):
            part.brain.close()
    return out


def _findings(sim):
    lines = [*sim.notes, *sim.late_notes()]
    names = [o.name for o in model.parts_in(sim.scene)]
    return [{'serious': serious, 'part': name, 'text': text} for serious, name, text in check.parse(lines, names)]


_fixes = {}         # {number: Fix} that the last examine() found


def examine(seconds=None, scene=None, fixes=True):
    """Run the circuit check. Returns its findings. With fixes, each one has those that were tried and work, for repair()."""
    scene = scene or bpy.context.scene
    net = scene.flow_net
    seconds = seconds or min(net.frames, 240) * net.time_scale / (scene.render.fps / scene.render.fps_base)
    sim, _frames = _run(scene, seconds)
    found, tried = _findings(sim), {}
    _fixes.clear()
    if fixes and found:
        rows = [(f['serious'], f['part'], f['text']) for f in found]
        for _step in fix.testing(bpy.context, rows, tried):
            pass
        for row in found:
            row['fixes'] = []
            for idea in tried.get((row['part'], row['text']), ((), 0))[0]:
                _fixes[len(_fixes) + 1] = idea
                row['fixes'].append({'number': len(_fixes), 'does': idea.label})
    return found


def repair(number, undo=True):
    """Carry out a fix that examine() offered, by its number."""
    idea = _fixes.get(number)
    if idea is None:
        raise SpecError([f"There is no fix {number}. Run examine() again"])
    try:
        fix.apply(bpy.context, idea)
    except (ValueError, KeyError, StopIteration) as err:
        raise SpecError([f"The network has changed since then: {err}"]) from err
    _fixes.clear()
    _done(idea.label, undo)


# ---- the scene as it is

def look(names=None, find="", start=0, near=None, scene=None):
    """What stands where in the scene, any object and not only parts. Without names an overview: place, size, turn and what it is for SimBlend.
    names: their corners in the world, origin, materials, modifiers and parent. near: also what touches, overlaps or stands closer than this many
    meters to what, with the gap in mm. In meters and degrees. It changes nothing."""
    from . import sight
    scene = scene or bpy.context.scene
    wrong = sight.missing(scene, names or ())
    if wrong:
        raise SpecError(wrong)
    return sight.look(names, find, start, near, scene)


# ---- structures

def structure(scene=None):
    """How hard the beams, columns, slabs and walls of the scene work, in SI units. use: the share of the allowed strength, 1 is the limit."""
    from . import loads
    return loads.result(scene or bpy.context.scene)


def fasten(first, second, what='NAIL', count=None, scene=None):
    """Join two pieces of the structure that touch. what: a kind (NAIL, SCREW, LAG or BOLT) for the fewest that hold, a size such as 'NAIL:16d' with a count,
    or None to take the fasteners out, so that the joint counts as one piece again. Returns what the joint carries, as in structure()['joints']."""
    from . import fasten as rules, joints, loads
    scene = scene or bpy.context.scene
    pair = tuple(sorted(getattr(o, 'name', o) for o in (first, second)))
    missing = [f"{n}: is not in the scene" for n in pair if n not in scene.objects]
    if missing or pair[0] == pair[1]:
        raise SpecError(missing or ["second: has to be another piece"])
    if what is None:
        joints.drop(scene, pair)
        return None
    if what not in rules.KINDS and what not in rules.SIZES:
        raise SpecError([f"what: has to be one of {', '.join((*rules.KINDS, *rules.SIZES))}"])
    if count is not None and (not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= 400):
        raise SpecError(["count: has to be a whole number from 1 to 400"])
    b = joints.now_solved(scene)
    joint = joints.contact(b, pair) if b else None
    if joint is None:
        raise SpecError(["These two don't touch, or one of them is not part of the structure"])
    if joint.cannot():
        raise SpecError([joint.cannot()])
    if what in rules.KINDS and count is None:
        _done, left = joints.fit(scene, [joint], b, what)
        if left:
            raise SpecError([left[0]])
    else:
        way = rules.begin(joint, what, b.least(joint)) if what in rules.KINDS else rules.Way(what, count or 4)
        if way is None:
            raise SpecError([f"{rules.KINDS[what][0]} can't join these two"])
        way.count = count or way.count
        joints.put(scene, pair, way)
    return next((row for row in loads.result(scene).get('joints', []) if tuple(sorted(row['pieces'])) == pair), None)


def pieces(scene=None):
    """What the structure is made of: {'stamp', 'pieces': [{name, kind, plate, material, label, group, density, size, volume, kg, section, hollow}]} in SI units.
    It takes the last result and solves nothing, so a page can ask for it each time that it is drawn. stamp changes with the structure."""
    from . import loads
    return loads.takeoff(scene or bpy.context.scene)


# ---- chemistry

def chemistry(find=""):
    """What the library knows, or only what has these words in it: {'chemicals': [...], 'reactions': [...]}."""
    from . import chem_view as view, matter
    words = find.lower().split()
    same = {matter.find(find)} - {None} if find else set()
    chemicals = [{'formula': key, 'name': view.name_of(key), 'usual_state': matter.CHEMICALS[key][2] if key in matter.CHEMICALS else "", 'about': view.text_of(key)}
                 for key in view.everything() if key in same or all(w in f"{key} {view.name_of(key)} {view.text_of(key)}".lower() for w in words)]
    reactions = [{'equation': one[0], 'kind': matter.KINDS[one[1]], 'when': one[3], 'about': one[4], 'cycle': matter.CYCLES.get(one[0], ""), 'example': view.recipe(k)}
                 for k, (one, left, right) in enumerate(view.links())
                 if same & (set(left) | set(right)) or not same and all(w in " ".join((*one[:1], *one[3:], *map(view.name_of, (*left, *right)), matter.CYCLES.get(one[0], ""))).lower() for w in words)]
    return {'chemicals': chemicals, 'reactions': reactions}


def mix(contents, seconds=None, celsius=20.0):
    """Try a mixture in one liter of water without changing the scene. contents: {chemical: grams}. seconds: None waits as long as it needs."""
    from . import chem_view as view, matter, reactor
    wrong = [f"contents.{k}: has to be grams, 0 or more" for k, g in contents.items() if not isinstance(g, (int, float)) or isinstance(g, bool) or not 0 <= g < 1e5]
    if wrong or not contents:
        raise SpecError(wrong or ["contents: is empty"])
    grams = {matter.find(k) or k: float(g) for k, g in contents.items()}
    found = view.test(grams) if seconds is None and celsius == 20.0 else reactor.sample(grams, seconds, celsius)
    known = view.known(grams)
    return {'known': known, 'result': [text for text, _tone in view.words(found, grams)] if known else ["Unknown. There is no known reaction between these, so they stay as they are"],
            'ph_before': _round(found['ph_before']), 'ph': _round(found['ph']), 'celsius': _round(found['celsius']), 'warmest': _round(found['warmest']), 'coldest': _round(found['coldest']),
            'gases_liters': {k: _round(v) for k, v in found['gases'].items()}, 'solids_formed_g': {k: _round(v) for k, v in found['solids'].items()},
            'solids_used_g': {k: _round(v) for k, v in found['gone'].items()}, 'seconds': found['seconds'],
            'reactions': [view.links()[k][0][0] for k in view.ran(found, grams)], 'not_in_the_library': found['unknown']}


# ---- modules

def modules(find=""):
    """All saved and ready-made modules, or those with these words in them. add_module takes their key or name."""
    from . import modules as library
    words = find.lower().split()
    return [{'key': key, 'name': m['name'], 'line': m['line'], 'about': m['about'], 'notes': m['notes'], 'ports': [list(p) for p in m['ports']],
             'own': key.startswith("OWN:"), 'kinds': sorted(library.kinds(m)), 'contains': {label: count for label, count, _page in library.contents(m)}}
            for key, m in library.listed() if all(w in library.text_of(m) for w in words)]


def add_module(name, scene=None, at=None, undo=True):
    """Add a module as normal parts. name: its key or name. at: where on the ground, or None for a free place. Returns {name: object}."""
    from . import modules as library
    rows = library.listed()
    key = next((k for k, m in rows if name in (k, m['name'])), None)
    if key is None:
        raise SpecError(["modules: " + _unlike(name, [m['name'] for _k, m in rows])])
    try:
        made = library.place(library.get(key)['circuit'], scene or bpy.context.scene, at, undo)
        return {obj.name: obj for obj in made.values()}
    except library.ModuleError as err:
        raise SpecError([str(err)]) from err


def save_module(name, line="", about="", notes="", author="", names=None, scene=None):
    """Keep parts of the scene as a module of the user. names: which parts, or None for all. Returns its key."""
    from . import modules as library
    scene = scene or bpy.context.scene
    objs = None if names is None else [_find(scene, n) for n in names]
    try:
        return library.save({'name': name, 'line': line, 'about': about, 'notes': notes, 'author': author}, scene, objs)
    except library.ModuleError as err:
        raise SpecError([str(err)]) from err


def settings(key):
    """The settings of an extension, or None while it is off or has none."""
    from . import extend
    return extend.settings(key)


def folder(key, name=""):
    """A folder in which an extension can keep files. Updates leave it alone."""
    from . import extend
    return extend.folder(key, name)


def extensions():
    """The extensions: name, version and whether each is on. Turning one on is up to the user."""
    from . import extend
    return [{'id': r['id'], 'name': r['name'], 'version': r['version'], 'line': r['line'], 'on': extend.state(r) in {'ON', 'SEPARATE'}} for r in extend.rows()]


def show_extension(key):
    """Open the page of an extension in a node editor."""
    from . import extend_view
    return extend_view.show(bpy.context, key)


def add_page(key, tab, name, title, rows, line="", icon='PUZZLE', buttons=None, click=None, own=None):
    """Add a page to a tab. key: the id of the extension. tab: NETWORK, BREADBOARD, OSCILLOSCOPE, PARTS_GUIDE, CHEMISTRY, STRUCTURE or MODULES.
    rows(context) gives its lines, buttons(context) [(text, icon, what, strong)] at its top. click(context, what) does what a button or a line asks for,
    and can return a text to show, or (text, True) for a problem. own(name) gives settings that belong to something else than the extension.
    Returns the name for show_page()."""
    from . import added
    return added.add_page(key, tab, name, title, rows, line, icon, buttons, click, own)


def add_panel(key, tab, place, rows, click=None, own=None):
    """Add panels to a page of a tab: STRUCTURE with EDIT (the selected piece) or SETUP, or CHEMISTRY with PART (the selected part)."""
    from . import added
    added.add_panel(key, tab, place, rows, click, own)


def remove_pages(key):
    """Take out all pages and panels of an extension. SimBlend does that by itself when an extension is turned off."""
    from . import added
    added.drop(key)


def show_page(name):
    """Open an added page in its tab."""
    from . import added
    return added.show(bpy.context, name)


def refresh():
    """Draw the added pages again, after something that they show has changed."""
    from . import added
    added.redraw()


def start():
    import sys
    bpy.types.WindowManager.flow_api = sys.modules[__name__]
    brain.makers()


def stop():
    if hasattr(bpy.types.WindowManager, 'flow_api'):
        del bpy.types.WindowManager.flow_api
