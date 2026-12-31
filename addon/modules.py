# SPDX-License-Identifier: GPL-3.0-or-later
"""Modules: circuits and pipe networks that are kept outside of the .blend file, to use them again in any project.

Each one is a text file with a circuit in the format of api.py, and what a person wrote about it. Beside it lies a small file
with the triangles of its picture, which is made again when it is missing.
"""
import datetime
import hashlib
import json
import os
import re

import bpy
import numpy as np
from mathutils import Vector

from . import api, bench, boards, brain, model, wiring

FORMAT = "flow_module"
SHIPPED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "modules")
KEEP = ("time_scale", "liquid", "density", "viscosity", "fluid_color")     # settings of the network that belong to a module
LARGEST = 40 << 20      # bytes of a file
TEXTS = {'name': 60, 'line': 120, 'about': 4000, 'notes': 4000, 'author': 80}
GAP = 0.6               # metres between what is there and what is added
_seen = {}              # {path: (time of change, what is in it)}


class ModuleError(ValueError):
    """Something about a module that the user has to hear."""


def folder():
    """Where the user's own modules are."""
    entry = bpy.context.preferences.addons.get(__package__)
    own = bpy.path.abspath(entry.preferences.modules) if entry and entry.preferences.modules else ""
    if own:
        os.makedirs(own, exist_ok=True)
        return own
    return bpy.utils.user_resource('DATAFILES', path="flow_modules", create=True)


def _path(key):
    kind, _colon, name = key.partition(":")
    if kind not in {'OWN', 'READY'} or name != os.path.basename(name) or not name.endswith(".json"):
        raise ModuleError(f"There is no module {key!r}")
    return os.path.join(SHIPPED if kind == 'READY' else folder(), name)


def _load(path):
    """What is in a file of a module, checked. Raises ModuleError."""
    try:
        when = os.stat(path)
        mark = when.st_mtime_ns, when.st_size
        if path in _seen and _seen[path][0] == mark:
            found = _seen[path][1]
            if isinstance(found, str):
                raise ModuleError(found)
            return found
        if when.st_size > LARGEST:
            raise ModuleError("The file is too large for a module")
        with open(path, encoding="utf-8-sig") as file:
            row = json.load(file)
        found = _checked(row, os.path.basename(path))
    except OSError as err:
        raise ModuleError(f"The file can't be read: {err}") from err
    except (ValueError, RecursionError) as err:
        found = str(err) if isinstance(err, ModuleError) else "This is no module, because it is not JSON"
        _seen[path] = mark, found
        raise ModuleError(found) from err
    _seen[path] = mark, found
    return found


def _checked(row, name):
    if not isinstance(row, dict):
        raise ModuleError("This is no module")
    if row.get('format') in api.FORMATS:       # a plain circuit from Save as JSON works too
        row = {'format': FORMAT, 'version': 1, 'name': os.path.splitext(name)[0], 'about': row.get('about', ""), 'circuit': row}
    if row.get('format') != FORMAT or not isinstance(row.get('circuit'), dict):
        raise ModuleError("This file holds no module")
    if not isinstance(row.get('version', 1), int) or row.get('version', 1) > 1:
        raise ModuleError("This module was made with a newer version of the add-on")
    out = {key: str(row.get(key) or "")[:most] for key, most in TEXTS.items()}
    out['name'] = out['name'].strip() or "Module"
    out['made'] = str(row.get('made') or "")[:10]
    out['circuit'] = row['circuit']
    out['ports'] = [(str(p['name'])[:60], str(p.get('end', ""))[:120], str(p.get('about', ""))[:300])
                    for p in row.get('ports') or () if isinstance(p, dict) and p.get('name')][:20]
    for key in ('parts', 'breadboard'):
        rows = out['circuit'].get(key, [])
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ModuleError("This module has a damaged list of parts")
    return out


def listed():
    """[(key, module)] of all of them, the user's own first."""
    out = []
    for kind, place in (('OWN', folder()), ('READY', SHIPPED)):
        try:
            names = sorted(n for n in os.listdir(place) if n.endswith(".json"))
        except OSError:
            continue
        rows = []
        for name in names:
            try:
                rows.append((f"{kind}:{name}", _load(os.path.join(place, name))))
            except ModuleError:
                continue
        out += sorted(rows, key=lambda r: (kind == 'OWN', r[1]['name'].lower())) if kind == 'OWN' else rows
    return out


def get(key):
    return _load(_path(key))


def broken():
    """How many files in the user's folder can't be used."""
    return sum(1 for p, (_mark, found) in _seen.items() if isinstance(found, str) and os.path.dirname(p) == folder().rstrip(os.sep) and os.path.exists(p))


# ---- what a module is made of

_kinds = {}         # {id of a circuit: (the circuit, its chapters)}, as the pages ask for them at every redraw


def kinds(module):
    """The chapters that it belongs to."""
    circuit = module['circuit']
    held = _kinds.get(id(circuit))
    if held is None or held[0] is not circuit:
        if len(_kinds) > 500:
            _kinds.clear()
        held = _kinds[id(circuit)] = circuit, _kinds_of(circuit)
    return held[1]


def _kinds_of(circuit):
    roles = {str(r.get('type', "")).upper() for r in circuit.get('parts', ())}
    out = set()
    if roles & (set(model.FLUID) | {'PUMP'}):
        out.add('FLUID')
    if any(str(r.get('kind', "")).upper() == 'CONTROLLER' or str(r.get('kind', "")).upper() in boards.BOARDS for r in circuit.get('breadboard', ())):
        out.add('BOARDS')
    if circuit.get('breadboard') or roles - set(model.FLUID) - {'PUMP'}:
        out.add('ELECTRIC')
    if any(r.get('contents') for r in circuit.get('parts', ())):
        out.add('CHEMISTRY')
    return out


def contents(module):
    """[(label, how many, page of the Parts Guide)] of its parts, the most telling first."""
    from . import NAMES, guide_text
    count = {}
    for row in module['circuit'].get('breadboard', ()):
        kind = str(row.get('kind', "")).upper()
        if kind in boards.BOARDS:
            row, kind = {**row, 'board': kind}, 'CONTROLLER'
        if kind not in bench.KINDS or kind == 'TERMINAL':
            continue
        board = str(row.get('board', 'UNO')).upper() if kind == 'CONTROLLER' else ""
        label = boards.BOARDS[board].label if board in boards.BOARDS else bench.KINDS[kind].label
        place = 0 if board else 3 if kind == 'BOARD' else 4 if kind == 'WIRE' else 2
        count.setdefault((place, label, guide_text.page_of(kind, board or 'UNO')), []).append(1)
    for row in module['circuit'].get('parts', ()):
        role = str(row.get('type', "")).upper()
        if role in NAMES:
            count.setdefault((4 if role in model.TUBES else 1, NAMES[role], role), []).append(1)
    return [(label, len(rows), page) for (_place, label, page), rows in sorted(count.items(), key=lambda r: (r[0][0], -len(r[1]), r[0][1]))]


def facts(module):
    """[(name, value)] that tell what it needs and how large it is."""
    circuit, out = module['circuit'], []
    roles = [(str(r.get('type', "")).upper(), r.get('settings') or {}) for r in circuit.get('parts', ())]
    supply = [f"{s['volts']:g} V {'AC' if s.get('power_type') == 'AC' else 'DC'}" for role, s in roles
              if role in {'GENERATOR', 'BATTERY'} and isinstance(s.get('volts'), (int, float))]
    for row in circuit.get('breadboard', ()):
        kind = str(row.get('kind', "")).upper()
        if (kind == 'CONTROLLER' or kind in boards.BOARDS) and row.get('usb', True):
            supply.append("5 V USB")
        elif kind in bench.KINDS and bench.KINDS[kind].role in {'BATTERY', 'GENERATOR'}:
            volts = (row.get('settings') or {}).get('volts', bench.KINDS[kind].settings.get('volts'))
            supply.append(f"{volts:g} V DC" if isinstance(volts, (int, float)) else "Battery")
        if isinstance(row.get('program'), dict):
            out.append(("Program", {'arduino': "Arduino C++", 'micropython': "MicroPython"}.get(row['program'].get('language'), "Yes")))
    if supply:
        out.insert(0, ("Supply", ", ".join(dict.fromkeys(supply))))
    number = sum(n for _label, n, page in contents(module) if page != 'BREADBOARD')
    out.append(("Parts", f"{number}, {len(circuit.get('connections', ()))} connections"))
    box = _bounds(circuit)
    if box is not None:
        size = box[1] - box[0]
        out.append(("Size in 3D", " x ".join(f"{v:.2g}" for v in size) + " m"))
    speed = (circuit.get('settings') or {}).get('time_scale')
    if isinstance(speed, (int, float)) and speed != 1:
        out.append(("Playback", f"{speed:g} seconds pass in each second"))
    return out


def text_of(module):
    """All words of a module, for the search."""
    return " ".join((*(module[k] for k in TEXTS), *(row[0] for row in contents(module)), *(" ".join(p) for p in module['ports']))).lower()


# ---- places and names

def _numbers(value, count=3):
    return isinstance(value, (list, tuple)) and len(value) == count and all(isinstance(v, (int, float)) for v in value)


def _bounds(circuit):
    """(low, high) corner of the parts of the network that say where they are, or None."""
    spots = []
    for row in circuit.get('parts', ()):
        if _numbers(row.get('location')):
            here = np.array(row['location'], float)
            size = np.array(row['size'], float) / 2 if _numbers(row.get('size')) else np.full(3, row['size'] / 2 if isinstance(row.get('size'), (int, float)) else 0.15)
            mesh = row.get('mesh')
            if isinstance(mesh, dict) and mesh.get('points'):
                own = np.array(mesh['points'], float)
                spots += [here + own.min(0), here + own.max(0)]
            else:
                spots += [here - size, here + size]
        for p in row.get('points') or ():
            if _numbers(p):
                spots.append(np.array(p, float))
    return (np.min(spots, 0), np.max(spots, 0)) if spots else None


def _moved(circuit, off, dy):
    """A copy that stands somewhere else. off: metres in the network. dy: rows of holes on the bench."""
    out = json.loads(json.dumps(circuit))
    for row in out.get('parts', ()):
        if _numbers(row.get('location')):
            row['location'] = [v + float(d) for v, d in zip(row['location'], off)]
        if row.get('points'):
            row['points'] = [[v + float(d) for v, d in zip(p, off)] for p in row['points']]
    for row in out.get('breadboard', ()):
        for key in ('at', 'to'):
            if _numbers(row.get(key), 2):
                row[key] = [row[key][0], row[key][1] + dy]
    return out


def _named(circuit, free):
    """Give every part a name that is not taken. free(name) tells. Changes the circuit, and returns {old name: new name}."""
    names, used = {}, set()
    for row in (*circuit.get('parts', ()), *circuit.get('breadboard', ())):
        old = row.get('name')
        if not isinstance(old, str):
            continue
        new, base, k = old, re.sub(r" \d+$", "", old)[:54], 2
        while new in used or not free(new):
            new, k = f"{base} {k}", k + 1
        used.add(new)
        names[old] = row['name'] = new
    longest = sorted(names, key=len, reverse=True)

    def end(text):
        if isinstance(text, (list, tuple)) and text:
            return [names.get(text[0], text[0]), *text[1:]]
        if isinstance(text, str):
            for old in longest:
                if text == old or text.startswith(old + "."):
                    return names[old] + text[len(old):]
        return text
    circuit['connections'] = [[end(e) for e in pair] if isinstance(pair, (list, tuple)) else pair for pair in circuit.get('connections', ())]
    for row in circuit.get('breadboard', ()):
        if 'watch' in row:
            row['watch'] = names.get(row['watch'], row['watch'])
    for row in circuit.get('parts', ()):
        for key in ('tank', 'second_tank', 'heats'):
            if key in row:
                row[key] = names.get(row[key], row[key])
    return names


def add(key, scene=None, at=None, undo=True):
    """Put a module into the scene as normal parts. at: where its middle goes on the ground, or None for a free place.
    Returns {name in the module: object}."""
    scene = scene or bpy.context.scene
    made = place(get(key)['circuit'], scene, at, undo)
    brain.adopt(made.values())
    return made


def place(circuit, scene, at=None, undo=True):
    box, off, dy = _bounds(circuit), np.zeros(3), 0
    there, here = model.network_parts(scene), bench.items(scene)
    rows = [r for r in circuit.get('breadboard', ()) if _numbers(r.get('at'), 2)]
    if here and rows:
        dy = min(o.flow_bench.y for o in here) - 30 - max(r['at'][1] for r in rows)
    boxes = [np.array([o.matrix_world @ Vector(v) for v in o.bound_box]) for o in there]
    boxes = [(b.min(0), b.max(0)) for b in boxes]
    if box is not None:
        low, high = box
        if rows:        # the 3D parts keep their place beside the breadboard
            off[1] = dy * bench.STEP
            while any((low + off - GAP / 2 < b).all() and (high + off + GAP / 2 > a).all() for a, b in boxes):
                dy -= 5
                off[1] = dy * bench.STEP
        elif at is not None:
            off = np.array((at[0], at[1], at[2] if len(at) > 2 else 0.0)) - np.array((*((low + high) / 2)[:2], min(low[2], 0.0)))
        elif there:
            off[0] = max(b[0] for _a, b in boxes) + GAP - low[0]
            off[1] = (min(a[1] for a, _b in boxes) + max(b[1] for _a, b in boxes) - low[1] - high[1]) / 2
    for more in range(9):       # large parts can reach further than their own hole
        spec = _moved(circuit, off + (0, -10 * more * bench.STEP if here and rows else 0, 0), int(dy) - 10 * more)
        if there or here:
            mine = spec.pop('settings', None) or {}     # what is there keeps its own
            if 'fluid_color' in mine and not any(o.flow_part.role in {'TANK', 'SUPPLY', 'PIPE'} for o in there):
                spec['settings'] = {'fluid_color': mine['fluid_color']}
        names = _named(spec, lambda n: n not in bpy.data.objects)
        try:
            made = api.build(spec, scene, undo=undo)
        except api.SpecError as err:
            if not (here and rows) or more == 8 or not any("does not fit there" in p for p in err.problems):
                raise
        else:
            return {old: made[new] for old, new in names.items() if new in made}


# ---- saving

def chosen(scene):
    """The selected objects that can go into a module."""
    layer = bpy.context.view_layer
    return {o for o in (*model.network_parts(scene), *bench.items(scene)) if o.name in layer.objects and o.select_get(view_layer=layer)}


def whole(scene):
    return {*model.network_parts(scene), *bench.items(scene)}


def grown(scene, objs):
    """The objects with what holds them together: breadboards, jumper wires, and cables or pipes between them."""
    out, found = set(objs), bench.items(scene)
    mine = [o for o in out if bench.is_bench(o)]
    if mine:
        table = wiring.Bench(scene)
        pins = [table.group((o, k)) for o in mine if o.flow_bench.kind not in {'WIRE', 'BOARD'} for k in range(len(bench.legs(o)))]
        out |= {o for o in found if o.flow_bench.kind == 'WIRE' and pins.count(table.group((o, 0))) > 1}
        while True:         # a wire that led to something else would hang loose
            ends = [table.layout.net(x, y) for o in out if bench.is_bench(o) and o.flow_bench.kind != 'BOARD' for x, y, *_rest in bench.legs(o)]
            loose = {o for o in out - set(objs) if bench.is_bench(o) and o.flow_bench.kind == 'WIRE'
                     and any(ends.count(table.layout.net(x, y)) < 2 for x, y, *_rest in bench.legs(o))}
            if not loose:
                break
            out -= loose
        for board in (o for o in found if o.flow_bench.kind == 'BOARD'):
            layout = bench.Layout([board])
            if any(layout.on_board(x, y) for o in out if bench.is_bench(o) and o.flow_bench.kind != 'BOARD' for x, y, *_rest in bench.legs(o)):
                out.add(board)
    near = {}
    try:
        for a, b, _i, _j in model.touching(scene):
            near.setdefault(a, set()).add(b)
            near.setdefault(b, set()).add(a)
    except ValueError:
        pass
    for obj in model.network_parts(scene):
        for link in obj.flow_part.links:
            if link.target:
                near.setdefault(obj, set()).add(link.target)
                near.setdefault(link.target, set()).add(obj)
    for obj in model.network_parts(scene):
        if obj.flow_part.role in model.TUBES and obj not in out and len(near.get(obj, set()) & out) > 1:
            out.add(obj)
    return out


def _slug(name):
    plain = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "module"
    place, k, out = folder(), 2, f"{plain}.json"
    while os.path.exists(os.path.join(place, out)):
        out, k = f"{plain}-{k}.json", k + 1
    return out


def _write(path, row):
    part = path + ".part"
    with open(part, "w", encoding="utf-8") as file:
        json.dump(row, file, indent=1, ensure_ascii=False)
    os.replace(part, path)


def _texts(told):
    out = {}
    for key, most in TEXTS.items():
        text = str(told.get(key) or "").strip()
        if len(text) > most:
            raise ModuleError(f"The {key} is longer than {most} letters")
        out[key] = text
    if not out['name']:
        raise ModuleError("Give the module a name first")
    return out


def save(told, scene=None, objs=None):
    """Keep parts of the scene as a module. told: name, line, about, notes, author. objs: which ones, or None for all. Returns its key."""
    scene, told = scene or bpy.context.scene, _texts(told)
    objs = whole(scene) if objs is None else grown(scene, objs)
    if not objs:
        raise ModuleError("There is nothing to save yet")
    circuit = api.read(scene, meshes=True, only=objs)
    circuit['settings'] = {'time_scale': scene.flow_net.time_scale, **{k: v for k, v in circuit.get('settings', {}).items() if k in KEEP}}
    if not (circuit.get('parts') or circuit.get('breadboard')):
        raise ModuleError("There is nothing to save yet")
    name = _slug(told['name'])
    path = os.path.join(folder(), name)
    try:
        _write(path, {'format': FORMAT, 'version': 1, **told, 'made': datetime.date.today().isoformat(), 'circuit': circuit})
        keep_shape(path, solid(objs))
    except OSError as err:
        raise ModuleError(f"It could not be saved: {err}") from err
    return f"OWN:{name}"


def rewrite(key, told):
    """Change what is written about one of the user's own modules."""
    if not key.startswith("OWN:"):
        raise ModuleError("Ready-made modules can't be changed. Add it to the scene and save it as your own")
    path, told = _path(key), _texts(told)
    _load(path)
    try:
        with open(path, encoding="utf-8-sig") as file:
            row = json.load(file)
        if row.get('format') in api.FORMATS:
            row = {'format': FORMAT, 'version': 1, 'circuit': row}
        shape = load_shape(path)
        _write(path, {**row, **told})
        if shape:
            keep_shape(path, shape)
    except OSError as err:
        raise ModuleError(f"It could not be saved: {err}") from err


def delete(key):
    if not key.startswith("OWN:"):
        raise ModuleError("Ready-made modules stay")
    path = _path(key)
    for name in (path, _beside(path)):
        if os.path.exists(name):
            os.remove(name)
    _seen.pop(path, None)


def take_in(source):
    """Copy a file that someone shared into the user's modules. Returns its key."""
    module = _load(source)
    problems = api.validate(_spare(module['circuit']))
    if problems:
        raise ModuleError("It does not fit this version of the add-on. " + problems[0])
    name = _slug(module['name'])
    row = {k: v for k, v in module.items() if k != 'ports'}
    row['ports'] = [dict(zip(('name', 'end', 'about'), p)) for p in module['ports']]
    _write(os.path.join(folder(), name), {'format': FORMAT, 'version': 1, **row})
    return f"OWN:{name}"


def give_out(key, target):
    """Write a module as one file to share."""
    with open(_path(key), encoding="utf-8-sig") as file:
        row = json.load(file)
    _write(target, row)


def _spare(circuit):
    """A copy with names that nothing in this file has."""
    out = json.loads(json.dumps(circuit))
    _named(out, lambda n: n not in bpy.data.objects)
    return out


# ---- the picture: triangles, normals, colors and edges of everything together

def _beside(path):
    return os.path.splitext(path)[0] + ".npz"


def _mark(path):
    """Tells whether a picture belongs to the file as it is now. Words about it don't matter."""
    circuit = _load(path)['circuit']
    if circuit.get('format') in api.FORMATS:        # the name of the format is not a change
        circuit = {**circuit, 'format': "flow_network"}
    text = json.dumps(circuit, sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def solid(objs):
    """The arrays that guide._picture draws, from objects of a scene as they are."""
    graph = bpy.context.evaluated_depsgraph_get()
    spots, normals, tones, edges = [], [], [], []
    for obj in objs:
        if obj.type != 'MESH':
            continue
        found = obj.evaluated_get(graph)
        mesh = found.to_mesh()
        try:
            count = len(mesh.loop_triangles)
            if not count:
                mesh.calc_loop_triangles()
                count = len(mesh.loop_triangles)
            if not count:
                continue
            to = np.array(obj.matrix_world)
            verts, tris = np.empty(len(mesh.vertices) * 3), np.empty(count * 3, int)
            mesh.vertices.foreach_get('co', verts)
            mesh.loop_triangles.foreach_get('vertices', tris)
            slots = np.empty(count, int)
            mesh.loop_triangles.foreach_get('material_index', slots)
            verts = verts.reshape(-1, 3) @ to[:3, :3].T + to[:3, 3]
            corners = verts[tris].reshape(-1, 3, 3)
            normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
            size = np.linalg.norm(normal, axis=1)
            good = size > 1e-14
            corners, normal, slots = corners[good], normal[good] / size[good, None], slots[good]
            paint = np.array([api.color_of(m) for m in mesh.materials] or [(0.6, 0.65, 0.7)], float) ** (1 / 2.2) * 0.86 + 0.14
            spots.append(corners.reshape(-1, 3))
            normals.append(np.repeat(normal, 3, 0))
            tones.append(np.repeat(paint[np.minimum(slots, len(paint) - 1)], 3, 0))
            edges.append(_edges(mesh, verts))
        finally:
            found.to_mesh_clear()
    if not spots:
        return None
    spots, edges = np.concatenate(spots), np.concatenate(edges)
    low, high = spots.min(0), spots.max(0)
    middle = (low + high) / 2
    r = np.linalg.norm(spots - middle, axis=1).max()
    return ((spots - middle) / r).astype('f'), np.concatenate(normals).astype('f'), np.concatenate(tones).astype('f'), ((edges - middle) / r * 1.002).astype('f')


def _edges(mesh, verts):
    """The ends of all edges where the surface turns sharply. Small ones, such as those of holes, are left out."""
    if len(mesh.polygons) > 3000:
        long = np.ptp(verts, axis=0).max() * 0.05
    else:
        long = 0.0
    faces = {}
    for poly in mesh.polygons:
        for pair in poly.edge_keys:
            faces.setdefault(pair, []).append(poly.normal)
    keep = [pair for pair, found in faces.items() if len(found) != 2 or found[0].dot(found[1]) < 0.75]
    out = verts[np.array(keep, int).reshape(-1, 2)] if keep else np.empty((0, 2, 3))
    if long:
        out = out[np.linalg.norm(out[:, 0] - out[:, 1], axis=1) > long]
    return out.reshape(-1, 3)


def keep_shape(path, shape):
    if shape is None:
        return
    spots, normals, tones, edges = shape
    with open(_beside(path), "wb") as file:
        np.savez_compressed(file, mark=np.array(_mark(path)), spots=(spots * 32000).astype('i2'), normals=(normals * 127).astype('i1'),
                            tones=(np.clip(tones, 0, 1) * 255).astype('u1'), edges=(np.clip(edges, -1.02, 1.02) * 32000).astype('i2'))


def load_shape(path):
    """The arrays of a picture, or None when there is none for the file as it is."""
    try:
        with np.load(_beside(path), allow_pickle=False) as file:
            if str(file['mark']) != _mark(path):
                return None
            return file['spots'].astype('f') / 32000, file['normals'].astype('f') / 127, file['tones'].astype('f') / 255, file['edges'].astype('f') / 32000
    except (OSError, ValueError, KeyError, EOFError):
        return None


def shape(key):
    return load_shape(_path(key))


def make_shape(key):
    """Build a module beside what is in the scene and take it away at once, to make the picture that is missing."""
    path, scene = _path(key), bpy.context.scene
    circuit = _spare(_load(path)['circuit'])
    circuit.pop('settings', None)
    for row in circuit.get('breadboard', ()):
        row.pop('program', None)
    before = {name: set(getattr(bpy.data, name)) for name in ('objects', 'meshes', 'materials')}
    try:
        place(circuit, scene, undo=False)
        keep_shape(path, solid([o for o in scene.objects if o not in before['objects']]))
    except api.SpecError as err:
        raise ModuleError(err.problems[0]) from err
    finally:
        for name, old in before.items():
            table = getattr(bpy.data, name)
            for item in [i for i in table if i not in old and (name == 'objects' or not i.users)]:
                table.remove(item)
        bpy.context.view_layer.update()
