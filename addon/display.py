# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn simulation records into baked points, particles and readouts."""
import math

import bpy
import numpy as np

from . import build, geometry, look
from .model import COLUMNS, GALLON, GPM, PSI, TUBES

RAMPS = {
    'ELECTRIC': np.array(((0.02, 0.05, 0.45), (0.05, 0.45, 1.0), (1.0, 0.85, 0.25))),
    'FLUID': np.array(((0.01, 0.06, 0.45), (0.0, 0.5, 0.75), (0.45, 1.0, 0.55))),
}
WATER = np.array((0.02, 0.16, 0.75))


def ramp(domain, value):
    v = np.clip(value, 0, 1) * 2
    k = np.minimum(v.astype(int), 1)
    t = (v - k)[..., None]
    c = RAMPS[domain]
    return c[k] * (1 - t) + c[k + 1] * t


def _gather(obj, key, width=1, kind=np.float32, field="value"):
    data = np.empty(len(obj.data.vertices) * width, kind)
    obj.data.attributes[key].data.foreach_get(field, data)
    return data.reshape(-1, width) if width > 1 else data


def _grams(obj, name, owner):
    """g/L of one chemical at every point, or of the whole part where points do not keep it."""
    if f"chem_{name}" in obj.data.attributes:
        return _gather(obj, f"chem_{name}").reshape(owner.shape)
    mixture = table_of(obj)[1]
    return mixture[np.arange(len(owner))[:, None], owner, list(obj['flow_chemicals']).index(name)]


def _mixture(obj, owner, chemicals):
    """Blend the chemicals' colours by mass over plain water."""
    names = [n for n in obj.get('flow_chemicals', ()) if n in chemicals]
    if "flow_mix" in obj.data.attributes:       # too many chemicals to keep each one
        color = _gather(obj, "flow_mix", 4, field="color")[:, :3].reshape(owner.shape + (3,))
        return color, np.zeros(owner.shape)
    if not names:
        return np.broadcast_to(WATER, owner.shape + (3,)), np.zeros(owner.shape)
    return blend(np.stack([_grams(obj, n, owner) for n in names], -1),
                 [chemicals[n].color for n in names])


def blend(grams, colors):
    total = grams.sum(axis=-1)
    own = grams @ np.array([tuple(c) for c in colors]) / np.maximum(total, 1e-12)[..., None]
    strength = 1 - np.exp(-4 * total / max(float(total.max()), 1e-9))
    return WATER + (own - WATER) * strength[..., None], strength


def paint(obj, net):
    """Colour a network by what the user picked. Works on a finished result, so it is quick.

    Returns a note when there is nothing to show.
    """
    fluid = obj['flow_unit_type'] == 'FLUID'
    mode = net.fluid_color if fluid else net.electric_color
    owner = _gather(obj, "flow_part", kind=np.int32).reshape(obj['flow_frames'], -1)
    shown, note = _gather(obj, "flow_size").reshape(owner.shape) > 0, ""
    if mode == 'MIXTURE':
        color, value = _mixture(obj, owner, net.chemicals)
    elif mode == 'CHEMICAL':
        name = net.color_chemical
        if name in obj.get('flow_chemicals', ()) and name in net.chemicals:
            value = _norm(_grams(obj, name, owner), floor=True)
            tint = np.array(tuple(net.chemicals[name].color))
            color = WATER * 0.4 + (tint - WATER * 0.4) * value[..., None]
        else:
            note = f"No part holds {name or 'the chemical to color by'}, " \
                   "so the fluid shows as plain water"
            color, value = np.broadcast_to(WATER, owner.shape + (3,)), np.zeros(owner.shape)
    else:
        if mode == 'LOSS':
            source = table_of(obj)[0][np.arange(len(owner))[:, None], owner, COLUMNS.index('loss')]
        else:
            source = _gather(obj, {'POTENTIAL': "flow_potential", 'FLOW': "flow_rate"}[mode])
        source = source.reshape(owner.shape)
        # Empty places do not count, but they get the color that would be there.
        value = np.clip(source / max(float((source * shown).max()), 1e-12), 0, 1)
        color = ramp(obj['flow_unit_type'], value)
    for key, field, data in (("flow_value", "value", value), ("flow_color", "color", _rgba(color))):
        obj.data.attributes[key].data.foreach_set(
            field, np.ascontiguousarray(data, np.float32).ravel())
    obj.data.update()
    return note


def _norm(x, floor=False):
    lo = 0.0 if floor else float(x.min())
    return (x - lo) / max(float(x.max()) - lo, 1e-12)


def bake(sim, domain, scene):
    """Create the points and particle objects of one network."""
    parts = list(sim.parts[domain].values())
    if not parts or not sim.joints[domain]:
        return None, None
    net, rec, u = sim.net, sim.record[domain], sim.unit
    frames = len(rec['q'])
    head, q, table = rec['head'], rec['q'], rec['table']
    fluid = domain == 'FLUID'
    pos, owner, radius, pots, flows, cells, shown = [], [], [], [], [], [], []
    contents = []       # the same points for the looks: (part, points, jitter, spacing)

    def add(points, k, r, pot, flow, cell, show=None, jitter=0.0, spacing=0.0):
        n = len(points)
        contents.append((k, points, np.broadcast_to(jitter, points.shape), spacing or 2 * r))
        points = points + jitter
        pos.append(points)
        owner.append(np.full(n, k))
        radius.append(np.full(n, r))
        pots.append(np.broadcast_to(pot, (frames, n)))
        flows.append(np.broadcast_to(flow, (frames, n)))
        cells.append(np.broadcast_to(cell, n))
        shown.append(np.ones((frames, n)) if show is None else show)

    for k, part in enumerate(parts):
        if part.role in TUBES:
            total = float(geometry.path_lengths(part.path)[-1])
            r = 0.45 * part.mesh_radius
            stops = part.stops or [0.5]
            for seg, (b, na, nb, p, s) in enumerate(part.segments):
                row = sim.pipe_cells[(part.obj.name, seg)] if fluid else None
                n = int(np.clip((s - p) * total / (1.6 * part.mesh_radius), 3, 60))
                t = (np.arange(n) + 0.5) / n
                cell = np.array(row)[(t * len(row)).astype(int)] if fluid else 0
                add(geometry.along(part.path, (p + t * (s - p)) * total), k, r,
                    head[:, [na]] * (1 - t) + head[:, [nb]] * t, np.abs(q[:, [b]]), cell)
            # Stretches past the last connection carry nothing.
            for p, s, node in ((0, stops[0], part.nodes[0]), (stops[-1], 1, part.nodes[-1])):
                if (s - p) * total > 2 * part.mesh_radius:
                    n = int(np.clip((s - p) * total / (1.6 * part.mesh_radius), 1, 60))
                    t = (np.arange(n) + 0.5) / n
                    add(geometry.along(part.path, (p + t * (s - p)) * total), k, r * 0.6,
                        head[:, [node]], np.zeros((frames, 1)), node)
            continue
        store = part.role in {'TANK', 'BATTERY'}
        points, spacing = part.shape.fill_points(10 if store else 5, part.role == 'TANK')
        jitter = np.random.default_rng(k).uniform(-0.25, 0.25, points.shape) * spacing
        height = points[:, 2] + jitter[:, 2]
        show = None
        if part.role == 'TANK':
            level = rec['level'][:, k] / u
            show = np.clip((level[:, None] - height) / spacing + 0.5, 0, 1)
        elif part.role == 'BATTERY':
            low, high = part.shape.low[2], part.shape.high[2]
            level = low + rec['level'][:, k] * (high - low)
            show = np.clip((level[:, None] - height) / spacing + 0.5, 0, 1)
        node = part.nodes[0]
        add(points, k, spacing * (0.2 if store else 0.14), head[:, [node]],
            table[:, [k], 1], node, show, jitter, spacing)

    pos, owner, radius = np.concatenate(pos), np.concatenate(owner), np.concatenate(radius)
    pots, flows = np.concatenate(pots, axis=1), np.concatenate(flows, axis=1)
    cells, shown = np.concatenate(cells), np.concatenate(shown, axis=1)
    if fluid:
        pots = pots - sim.weight * u * pos[:, 2]
    unit_pot, unit_flow = (PSI, GPM) if fluid else (1.0, 1.0)
    attrs = [
        ("flow_value", 'FLOAT', np.zeros_like(shown)), ("flow_size", 'FLOAT', radius * shown),
        ("flow_color", 'BYTE_COLOR', _rgba(np.zeros(shown.shape + (3,)))),
        ("flow_potential", 'FLOAT', pots / unit_pot), ("flow_rate", 'FLOAT', flows / unit_flow),
        ("flow_part", 'INT', np.tile(owner, frames)),
    ]
    if fluid:
        if sim.engine:
            colors = [net.chemicals[n].color for n in sim.mix.names]
            mixed = blend(rec['conc'][:, cells] * sim.mix.mass, colors)[0]
            attrs.append(("flow_mix", 'BYTE_COLOR', _rgba(mixed)))
        for i, name in enumerate(sim.mix.names):
            if sim.engine and name not in {*sim.engine.main, net.color_chemical}:
                continue        # fifty substances per point would make huge files
            attrs.append((f"chem_{name}", 'FLOAT',
                          rec['conc'][:, cells, i] * sim.mix.mass[i]))
    label = "Fluid" if fluid else "Electric"
    names = [p.obj.name for p in parts]
    props = {
        'flow_unit_type': domain, 'flow_frames': frames, 'flow_frame_start': net.frame_start,
        'flow_part_names': names, 'flow_part_roles': [p.role for p in parts],
        'flow_columns': list(COLUMNS), 'flow_seconds_per_frame': sim.step_seconds,
        'flow_table': table.astype(float).ravel().tolist(),
    }
    if not fluid:       # where the oscilloscope can start from
        props['flow_states'] = np.concatenate(
            (rec['state'], np.array(sim.energy)[:, :, None]), axis=2).ravel().tolist()
    if fluid and sim.mix.names:
        props['flow_chemicals'] = list(sim.mix.names)
        amount = np.stack([(rec['conc'][:, sim.cells_of(p)]).mean(axis=1) * sim.mix.mass
                           for p in parts], axis=1)
        props['flow_mixture'] = amount.astype(float).ravel().tolist()
        if sim.engine:
            props['flow_readouts'] = ['|'.join(r) for r in sim.engine.readouts]
            props['flow_main'] = list(sim.engine.main)
            props['flow_life'] = np.nan_to_num(rec['life'], nan=-1.0).ravel().tolist()
    field = build.playback_object(
        scene, f"{label} Network", np.broadcast_to(pos, (frames,) + pos.shape), attrs, 0,
        net.frame_start, 0.55, False,
        {**props, 'flow_kind': 'FIELD'})
    note = paint(field, net)
    if note:
        sim.notes.append(note)
    routes = Routes(sim, domain, parts)
    return field, look.bake(sim, domain, scene, parts, field, contents, routes)


def _rgba(color):
    flat = np.ones(color.shape[:-1] + (4,), np.float32)
    flat[..., :3] = color
    return flat


class Routes:
    """The paths that something moves along, and how far it has come at every frame."""

    def __init__(self, sim, domain, parts):
        net, q = sim.net, sim.record[domain]['q']
        routes = []         # (path, branch, sign, radius, part)
        for k, part in enumerate(parts):
            if part.role in TUBES:
                for b, _na, _nb, p, s in part.segments:
                    routes.append((self.stretch(part, p, s), b, 1, part.mesh_radius, k))
            elif part.role != 'TANK':
                size = 4 * part.shape.volume / part.shape.area
                for spot in part.spots:
                    path = np.array((spot['point'], part.shape.centre))
                    routes.append((path, spot['branch'], -spot['sign'], size * 0.2, k))
        for one, i, two, j in sim.joints[domain]:       # links that bridge a gap
            a, b = one.spots[i], two.spots[j]
            if np.linalg.norm(a['point'] - b['point']) > 1e-4:
                routes.append((np.array((a['point'], b['point'])), a['branch'], 1,
                               0.02 * net.touch_distance + 0.01, parts.index(one)))
        self.paths = [r[0] for r in routes]
        self.radii, self.owners = [r[3] for r in routes], [r[4] for r in routes]
        self.lengths = np.array([geometry.path_lengths(p)[-1] for p in self.paths])
        if not routes:          # tanks that touch directly
            self.share = self.pace = self.ride = np.zeros((len(q), 0))
            return
        flow = np.stack([q[:, r[1]] * r[2] for r in routes], axis=1)
        areas = np.array([parts[k].hold if parts[k].role == 'PIPE' else 0 for k in self.owners])
        drive = np.abs(flow)
        if domain == 'FLUID' and areas.any():
            drive = drive / np.where(areas > 0, areas, areas[areas > 0].mean())
        self.share = drive / max(float(drive.max()), 1e-30)
        # Square root keeps slow stretches visibly moving.
        self.pace = np.where(self.share > 1e-5, np.sqrt(self.share), 0) * np.sign(flow)
        reach = np.linalg.norm(np.ptp(np.concatenate(self.paths), axis=0)) * 0.012
        self.ride = np.concatenate((np.zeros((1, len(routes))),
                                    np.cumsum(self.pace * reach, axis=0)[:-1]))

    @staticmethod
    def stretch(part, p, s):
        """The centre line between two shares of a tube's length."""
        t = geometry.path_lengths(part.path)
        ends = geometry.along(part.path, np.array((p, s)) * t[-1])
        inner = part.path[(t > p * t[-1]) & (t < s * t[-1])]
        return np.vstack((ends[:1], inner, ends[1:]))


# ---- readouts

_cache = {}


def table_of(obj):
    """(table, mixture, life) arrays of a network object, cached by mesh."""
    key = (obj.name, obj.data.name, len(obj['flow_table']))
    stamp = obj.get('flow_stamp', 0)
    if _cache.get(key, (None,))[0] != stamp:
        frames, parts = obj['flow_frames'], len(obj['flow_part_names'])
        table = np.array(obj['flow_table'][:]).reshape(frames, parts, -1)
        mixture = None
        if 'flow_mixture' in obj:
            mixture = np.array(obj['flow_mixture'][:]).reshape(frames, parts, -1)
        life = None
        if 'flow_life' in obj:
            life = np.array(obj['flow_life'][:]).reshape(frames, parts, -1)
        _cache.pop(key, None)
        if len(_cache) > 3:
            _cache.clear()
        _cache[key] = (stamp, table, mixture, life)
    return _cache[key][1:]


def _num(x):
    if abs(x) < 5e-4:
        return "0"
    return f"{x:,.0f}" if abs(x) >= 1000 else f"{x:.3g}"


def _scaled(x, unit):
    """A value with a prefix that keeps it short."""
    for size, prefix in ((1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "u")):
        if abs(x) >= size * 0.9995:
            return f"{x / size:.3g} {prefix}{unit}"
    return f"0 {unit}"


def _electric_lines(role, row):
    hertz = row.get('hertz', 0)
    volts, amps = f"{_num(row['pot'])} V", f"{_num(row['flow'])} A"
    if 'hertz' in row:      # results from before version 0.8.0 are all direct current
        volts += f" AC, {hertz:g} Hz" if hertz and role not in FROM_AC else " DC"
    if role in IN_LINE:
        return [f"{_num(row['across'])} V across" + (" (AC)" if hertz else ""),
                _scaled(row['flow'], "A"), *_extra(role, row)]
    out = [volts, amps]
    if role in CONVERTS:
        kind = "AC" if role in FROM_AC and hertz else "DC"
        return [f"{volts} out", amps, f"from {_num(row['across'])} V {kind}",
                f"{_num(row['watts'])} W out, {_num(row['loss'])} W lost"]
    if role in {'GENERATOR', 'BATTERY', 'LOAD', 'PUMP', 'MOTOR', 'SOLAR'}:
        out.append(f"{_num(row['watts'])} W")
    if role in {'CABLE', 'SWITCH', 'GENERATOR', 'BATTERY'}:
        out.append(f"{_num(row['loss'])} W lost")
    if role == 'BATTERY':
        out.append(f"{_num(row['store'])} Wh ({row['fill'] * 100:.0f}%)")
    if role == 'MOTOR':
        out.append(f"{row['fill'] * 100:.0f}% speed")
    return out


IN_LINE = {'RESISTOR', 'CAPACITOR', 'INDUCTOR', 'DIODE', 'LED', 'FUSE', 'RELAY'}
CONVERTS = {'CONVERTER', 'INVERTER', 'RECTIFIER'}
FROM_AC = {'RECTIFIER', 'DIODE'}        # their hertz are on the In side


def _extra(role, row):
    if role == 'CAPACITOR':
        return [f"holds {_scaled(row['store'], 'J')} ({row['fill'] * 100:.0f}%)"]
    if role == 'INDUCTOR':
        return [f"holds {_scaled(row['store'], 'J')}"]
    if role == 'FUSE':
        return ["Blown" if row['state'] else "Whole"]
    if role == 'RELAY':
        return ["Coil on" if row['state'] else "Coil off"]
    return [_scaled(row['loss'], "W")]


def lines_for(obj, part_name, frame):
    """Readable values of one part in one network at a scene frame."""
    names = list(obj['flow_part_names'])
    if part_name not in names:
        return []
    k = names.index(part_name)
    table, mixture, life = table_of(obj)
    f = int(np.clip(frame - obj['flow_frame_start'], 0, obj['flow_frames'] - 1))
    row = dict(zip(COLUMNS, table[f, k]))
    role = obj['flow_part_roles'][k]
    if obj['flow_unit_type'] == 'ELECTRIC':
        out = _electric_lines(role, row)
        return out
    out = [f"{_num(row['pot'] / PSI)} psi", f"{_num(row['flow'] / GPM)} gpm"]
    if role == 'PIPE':
        out.append(f"{_num(row['speed'] / 0.3048)} ft/s")
        out.append(f"holds {_num(row['store'] / GALLON)} gal")
    if role == 'TANK':
        out.append(f"{_num(row['store'] / GALLON)} gal ({row['fill'] * 100:.0f}%)")
    if role == 'PUMP':
        out.append(f"{_num(row['watts'])} W into the fluid")
    if life is not None:
        for text, value in zip(obj['flow_readouts'], life[f, k]):
            _key, label, unit = text.split('|')
            if value >= 0:
                out.append(f"{label} {_num(value)} {unit}".rstrip())
        if role == 'PIPE':
            amounts = dict(zip(obj['flow_chemicals'], mixture[f, k]))
            out += [f"{key} {_num(amounts[key] * 1000)} mg/L" for key in obj['flow_main']]
    elif mixture is not None:
        for name, grams in zip(obj['flow_chemicals'], mixture[f, k]):
            if grams >= 5e-4:
                out.append(f"{name} {_num(grams)} g/L")
    return out


def export_rows(obj):
    """Header and rows of every part at every frame, for a CSV file."""
    table, mixture, life = table_of(obj)
    fluid = obj['flow_unit_type'] == 'FLUID'
    chems = list(obj.get('flow_chemicals', ()))
    if fluid:
        head = ["psi", "gpm", "watts", "loss_watts", "fill_percent", "gallons", "ft_per_s"]
        scale = np.array((1 / PSI, 1 / GPM, 1, 1, 100, 1 / GALLON, 1 / 0.3048))
        table = table[:, :, :len(head)]
    else:
        # What is stored counts in watt-hours for batteries and in joules for the rest.
        head = ["volts", "amps", "watts", "loss_watts", "charge_percent", "stored_wh_or_j",
                "", "volts_across", "hertz", "state"][:table.shape[2]]
        scale = np.array((1, 1, 1, 1, 100, 1, 1, 1, 1, 1))[:len(head)]
    use = [k for k, h in enumerate(head) if h]
    yield ["frame", "seconds", "part", "type", *(h for h in head if h),
           *(f"{c}_g_per_L" for c in chems),
           *((f"{k}_{u}" if u else k).replace(" ", "_").replace("/", "_per_")
             for k, _label, u in (t.split('|') for t in obj.get('flow_readouts', ())))]
    for f in range(len(table)):
        for k, name in enumerate(obj['flow_part_names']):
            row = [obj['flow_frame_start'] + f, round(f * obj['flow_seconds_per_frame'], 6),
                   name, obj['flow_part_roles'][k].title()]
            row += [f"{v:.6g}" for v in (table[f, k] * scale)[use]]
            if mixture is not None:
                row += [f"{v:.6g}" for v in mixture[f, k]]
            if life is not None:
                row += [f"{v:.6g}" if v >= 0 else "" for v in life[f, k]]
            yield row
