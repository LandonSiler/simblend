# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn simulation records into baked points, particles and readouts."""
import copy
import json
import math

import bpy
import numpy as np

from . import build, components, geometry, look, matter, reactor, signals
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


class Stored:
    """The values behind the colours of a calculated network, read back from its object."""

    def __init__(self, obj):
        self.obj, self.domain = obj, obj['flow_unit_type']
        self.chemicals = list(obj.get('flow_chemicals', ()))
        self.owner = _gather(obj, "flow_part", kind=np.int32).reshape(obj['flow_frames'], -1)
        self.shown = _gather(obj, "flow_size").reshape(self.owner.shape) > 0

    def grams(self, name):
        """g/L of one chemical at every point, or of the whole part where points do not keep it."""
        if f"chem_{name}" in self.obj.data.attributes:
            return _gather(self.obj, f"chem_{name}").reshape(self.owner.shape)
        mixture = table_of(self.obj)[1]
        return mixture[np.arange(len(self.owner))[:, None], self.owner, self.chemicals.index(name)]

    def bed(self):
        life = table_of(self.obj)[2]
        if life is None:
            return None
        count = self.owner.shape[1]
        return _bed(_gather(self.obj, "position", 3, field="vector").reshape(-1, count, 3)[0, :, 2], self.owner[0], life)

    def signals(self):
        kept = self.obj.get('flow_point_signals')
        return np.zeros(self.owner.shape, int) if kept is None else \
            np.broadcast_to(np.array(kept[:], int), self.owner.shape)

    def amount(self, mode):
        if mode == 'SIGNAL':
            mode = 'POTENTIAL'
        if mode == 'LOSS':
            return table_of(self.obj)[0][np.arange(len(self.owner))[:, None], self.owner,
                                         COLUMNS.index('loss')]
        key = {'POTENTIAL': "flow_potential", 'FLOW': "flow_rate"}[mode]
        return _gather(self.obj, key).reshape(self.owner.shape)

    def mixed(self):
        """Colours blended beforehand, where there are too many chemicals to keep each one."""
        if "flow_mix" not in self.obj.data.attributes:
            return None
        return _gather(self.obj, "flow_mix", 4, field="color")[:, :3].reshape(self.owner.shape + (3,))


def blend(grams, colors, top=0.0):
    """Mix colours by mass over plain water. top is the most that was there so far."""
    total = grams.sum(axis=-1)
    own = grams @ np.array([tuple(c) for c in colors]) / np.maximum(total, 1e-12)[..., None]
    strength = 1 - np.exp(-4 * total / max(float(total.max()), top, 1e-9))
    return WATER + (own - WATER) * strength[..., None], strength


def color_of(net, domain):
    return net.fluid_color if domain == 'FLUID' else net.electric_color


DEEP = {'NATURAL': '~R', 'PH': '~pH', 'WARMTH': '~C'}        # what the chemistry works out for the colors
SCALES = {'PH': ((0, (0.75, 0.01, 0.02)), (3, (0.95, 0.2, 0.01)), (5, (0.9, 0.7, 0.02)), (7, (0.05, 0.55, 0.06)), (9, (0.01, 0.35, 0.5)),
                 (11, (0.03, 0.08, 0.65)), (14, (0.25, 0.01, 0.45))),
          'WARMTH': ((0, (0.02, 0.1, 0.8)), (20, (0.02, 0.45, 0.6)), (45, (0.3, 0.65, 0.05)), (70, (0.95, 0.45, 0.01)), (100, (0.9, 0.02, 0.01)))}


def _scale(mode, x):
    rows = SCALES[mode]
    return np.stack([np.interp(x, [r[0] for r in rows], [r[1][k] for r in rows]) for k in range(3)], -1)


def _natural(values):
    """The color that the water has, with what lies on the bottom of tanks and a glow where it is hot."""
    color = np.stack([values.grams(k) for k in ('~R', '~G', '~B')], -1)
    bed = values.bed()
    if bed is not None:
        share, solid = bed
        color = color + (solid - color) * share[..., None]
    hot = np.clip((values.grams('~C') - 40) / 60, 0, 1)[..., None]
    return color + (np.array((1.0, 0.22, 0.03)) - color) * hot * 0.45


def _bed(place_z, owner, life):
    """(share, color) of the solids on the bottom at every point. Thin layers show thicker than they are."""
    n = life.shape[1]
    low, high = np.full(n, np.inf), np.full(n, -np.inf)
    np.minimum.at(low, owner, place_z)
    np.maximum.at(high, owner, place_z)
    rise = (place_z - low[owner]) / np.maximum(high - low, 1e-9)[owner]
    first = life.shape[2] - len(reactor.DEEP)
    heap = np.nan_to_num(np.maximum(life[:, :, first], 0))[:, owner]
    solid = np.nan_to_num(np.maximum(life[:, :, first + 1:first + 4], 0))[:, owner]
    return (rise <= np.minimum(0.04 + 1.2 * heap, 1.0)) * (1 - np.exp(-1500 * heap)), solid


def largest(values, net):
    """The largest value of what the colours show now, which gets the brightest colour."""
    mode = color_of(net, values.domain)
    if mode == 'MIXTURE':
        names = [n for n in values.chemicals if n in net.chemicals]
        return float(sum(values.grams(n) for n in names).max()) if names else 0.0
    if mode in DEEP:
        return 1.0
    if mode == 'CHEMICAL':
        name = net.color_chemical
        return float(values.grams(name).max()) if name in values.chemicals else 0.0
    # Empty places do not count, but they get the color that would be there.
    return float((values.amount(mode) * values.shown).max())


def tones(values, net, top):
    """(colours, values from 0 to 1, note) for every point."""
    mode, shape, note = color_of(net, values.domain), values.owner.shape, ""
    plain = np.broadcast_to(WATER, shape + (3,)), np.zeros(shape)
    if mode in DEEP:
        if '~C' not in values.chemicals:
            return *plain, "Nothing here uses the chemistry library yet, so the fluid shows as plain water"
        if mode == 'NATURAL':
            color = _natural(values)
            return color, np.clip(1 - color.mean(axis=-1), 0, 1), note
        now = values.grams(DEEP[mode])
        color, value = _scale(mode, now), np.clip(now / (14 if mode == 'PH' else 100), 0, 1)
    elif mode == 'MIXTURE':
        names = [n for n in values.chemicals if n in net.chemicals]
        mixed = values.mixed()
        if mixed is not None:
            color, value = mixed, plain[1]
        elif names:
            color, value = blend(np.stack([values.grams(n) for n in names], -1),
                                 [net.chemicals[n].color for n in names], top)
        else:
            color, value = plain
    elif mode == 'CHEMICAL':
        name = net.color_chemical
        if name in values.chemicals and name in net.chemicals:
            value = np.clip(values.grams(name) / max(top, 1e-12), 0, 1)
            tint = np.array(tuple(net.chemicals[name].color))
            color = WATER * 0.4 + (tint - WATER * 0.4) * value[..., None]
        else:
            note = f"No part holds {name or 'the chemical to color by'}, " \
                   "so the fluid shows as plain water"
            color, value = plain
    elif mode == 'SIGNAL':      # a color for each signal, dark where nothing is on
        volts = np.abs(values.amount('POTENTIAL'))
        value = volts / (volts + 0.4)
        color = signals.LIGHTS[values.signals() % len(signals.LIGHTS)] * (0.08 + 0.92 * value[..., None])
    else:
        value = np.clip(values.amount(mode) / max(top, 1e-12), 0, 1)
        color = ramp(values.domain, value)
    return color, value, note


def put(mesh, key, field, data):
    mesh.attributes[key].data.foreach_set(field, np.ascontiguousarray(data, np.float32).ravel())


def paint(obj, net):
    """Colour a network by what the user picked. Works on a finished result, so it is quick.

    Returns a note when there is nothing to show.
    """
    values = Stored(obj)
    color, value, note = tones(values, net, largest(values, net))
    put(obj.data, "flow_value", "value", value)
    put(obj.data, "flow_color", "color", rgba(color))
    obj.data.update()
    return note


# ---- where the points are, and what they show at each frame

def levels(sim, parts, rec):
    """Height of the surface in every tank and battery at each frame, in Blender units."""
    out = np.full((len(rec['level']), len(parts)), look.FULL)
    for k, part in enumerate(parts):
        if part.role == 'TANK':
            out[:, k] = rec['level'][:, k] / sim.unit
        elif part.role == 'BATTERY':
            low, high = part.shape.low[2], part.shape.high[2]
            out[:, k] = low + rec['level'][:, k] * (high - low)
    return out


class Points:
    """Points through all parts of one network. They stay in place while their values change."""

    def __init__(self, sim, domain):
        self.sim, self.domain = sim, domain
        self.parts = parts = list(sim.parts[domain].values())
        self.contents = []      # the same points for the looks: (part, points, jitter, spacing)
        self.chemicals = list(sim.mix.names) if domain == 'FLUID' else []
        fluid = domain == 'FLUID'
        rows = []       # position, part, radius, node, node, share, flow column, cell, gap
        branches, idle = len(sim.record[domain]['q'][0]), -1
        finer = {'LOW': 0.6, 'MEDIUM': 1.0, 'HIGH': 1.6}[sim.net.detail]

        def add(points, k, r, nodes, flow, cell, share=0.0, jitter=0.0, spacing=0.0, gap=0.0):
            n = len(points)
            self.contents.append((k, points, np.broadcast_to(jitter, points.shape), spacing or 2 * r))
            rows.append((points + jitter, *(np.broadcast_to(x, n) for x in (
                k, r, nodes[0], nodes[1], share, flow, cell, gap))))

        for k, part in enumerate(parts):
            if part.role in TUBES:
                total = float(geometry.path_lengths(part.path)[-1])
                r = 0.45 * part.mesh_radius
                stops = part.stops or [0.5]
                for seg, (b, na, nb, p, s) in enumerate(part.segments):
                    row = sim.pipe_cells[(part.obj.name, seg)] if fluid else None
                    n = int(np.clip((s - p) * total * finer / (1.6 * part.mesh_radius), 3, 60 * finer))
                    t = (np.arange(n) + 0.5) / n
                    cell = np.array(row)[(t * len(row)).astype(int)] if fluid else 0
                    add(geometry.along(part.path, (p + t * (s - p)) * total), k, r, (na, nb), b, cell, t)
                # Stretches past the last connection carry nothing.
                for p, s, node in ((0, stops[0], part.nodes[0]), (stops[-1], 1, part.nodes[-1])):
                    if (s - p) * total > 2 * part.mesh_radius:
                        n = int(np.clip((s - p) * total * finer / (1.6 * part.mesh_radius), 1,
                                        60 * finer))
                        t = (np.arange(n) + 0.5) / n
                        add(geometry.along(part.path, (p + t * (s - p)) * total), k, r * 0.6,
                            (node, node), idle, node)
                continue
            if part.role == 'MCU':      # nothing to see inside
                add(np.array(part.shape.centre, float)[None], k, 1e-6, (part.nodes[0],) * 2, branches + k, part.nodes[0], spacing=1e-6)
                continue
            store = part.role in {'TANK', 'BATTERY'}
            points, spacing = part.shape.fill_points(round((10 if store else 5) * finer),
                                                     part.role == 'TANK')
            jitter = np.random.default_rng(k).uniform(-0.25, 0.25, points.shape) * spacing
            node = part.nodes[0]
            add(points, k, spacing * (0.2 if store else 0.14), (node, node), branches + k, node,
                jitter=jitter, spacing=spacing, gap=spacing if store else 0.0)
        columns = [np.concatenate(x) for x in zip(*rows)]
        found = {} if fluid else signals.of(sim)
        self.signals = np.concatenate([signals.halves(parts[row[1][0]], row[0], found[parts[row[1][0]].obj.name])
                                       for row in rows]) if found else None
        self.place, self.owner, self.radius = columns[0], columns[1].astype(int), columns[2]
        self.nodes = columns[3].astype(int), columns[4].astype(int)
        self.share, self.flow, self.cell = columns[5], columns[6].astype(int), columns[7].astype(int)
        self.stored = np.nonzero(columns[8])[0]     # points that a falling level can uncover
        self.gap = columns[8][self.stored]

    def values(self, rec):
        return Values(self, rec)

    def few(self):
        """Some of the points of every part, enough for the colors of a picture."""
        out, pick = copy.copy(self), []
        starts = np.searchsorted(self.owner, np.arange(len(self.parts) + 1))
        for k, part in enumerate(self.parts):
            a, n = starts[k], starts[k + 1] - starts[k]
            if n:
                some = 8 * max(len(part.segments), 1) if part.role in TUBES else 24 if part.role == 'TANK' else 12
                z = self.place[a:a + n, 2]
                pick.append(a + np.unique(np.r_[np.linspace(0, n - 1, min(some, n)).astype(int), z.argmin(), z.argmax()]))
        pick = np.concatenate(pick) if pick else np.zeros(0, int)
        for key in ('place', 'owner', 'radius', 'share', 'flow', 'cell', 'signals'):
            rows = getattr(self, key)
            setattr(out, key, None if rows is None else rows[pick])
        out.nodes = tuple(x[pick] for x in self.nodes)
        gaps = np.zeros(len(self.owner))
        gaps[self.stored] = self.gap
        out.stored = np.nonzero(gaps[pick])[0]
        out.gap = gaps[pick][out.stored]
        return out


class Values:
    """What every point shows at each frame of a record."""

    def __init__(self, points, rec):
        self.points, self.rec, self.domain = points, rec, points.domain
        self.chemicals = points.chemicals
        frames = len(rec['q'])
        self.owner = np.broadcast_to(points.owner, (frames, len(points.owner)))
        self.shown = np.ones(self.owner.shape)
        level = levels(points.sim, points.parts, rec)
        at = points.stored
        self.shown[:, at] = np.clip((level[:, points.owner[at]] - points.place[at, 2]) / points.gap
                                    + 0.5, 0, 1)

    def bed(self):
        life = np.asarray(self.rec['life'], float)
        return _bed(self.points.place[:, 2], self.points.owner, life) if life.ndim == 3 and life.shape[2] else None

    def signals(self):
        return np.broadcast_to(self.points.signals, self.owner.shape)

    def amount(self, mode):
        if mode == 'SIGNAL':
            mode = 'POTENTIAL'
        points, rec, sim = self.points, self.rec, self.points.sim
        if mode == 'LOSS':
            return rec['table'][:, points.owner, COLUMNS.index('loss')]
        fluid = self.domain == 'FLUID'
        if mode == 'FLOW':
            flows = np.concatenate((np.abs(rec['q']), rec['table'][:, :, 1],
                                    np.zeros((len(rec['q']), 1))), axis=1)
            return flows[:, points.flow] / (GPM if fluid else 1.0)
        head, (a, b) = rec['head'], points.nodes
        pots = head[:, a] * (1 - points.share) + head[:, b] * points.share
        if fluid:
            pots = (pots - sim.weight * sim.unit * points.place[:, 2]) / PSI
        return pots

    def grams(self, name):
        k = self.chemicals.index(name)
        return self.rec['conc'][:, self.points.cell, k] * self.points.sim.mix.mass[k]

    def mixed(self):
        return None


def describe(sim, domain, parts):
    """What the numbers of a network belong to, kept with its object."""
    props = {'flow_unit_type': domain, 'flow_part_names': [p.obj.name for p in parts],
             'flow_part_roles': [p.role for p in parts], 'flow_columns': list(COLUMNS),
             'flow_seconds_per_frame': sim.step_seconds}
    if domain == 'ELECTRIC':
        found = signals.of(sim)
        props['flow_signals'] = [s for p in parts for s in found[p.obj.name]]
    if domain == 'FLUID' and sim.mix.names:
        props['flow_chemicals'] = list(sim.mix.names)
        if sim.engine:
            props['flow_readouts'] = ['|'.join(r) for r in sim.engine.readouts]
            props['flow_main'] = list(sim.engine.main)
    return props


def mixtures(sim, parts, conc):
    """g/L of each chemical in each part, at one frame."""
    return np.stack([conc[sim.cells_of(p)].mean(axis=0) for p in parts]) * sim.mix.mass


def bake(sim, domain, scene):
    """Create the points and particle objects of one network."""
    parts = list(sim.parts[domain].values())
    if not sim.shows(domain):
        return None, None
    net, rec = sim.net, sim.record[domain]
    frames, table, fluid = len(rec['q']), rec['table'], domain == 'FLUID'
    points = Points(sim, domain)
    now = points.values(rec)
    shown = now.shown
    attrs = [
        ("flow_value", 'FLOAT', np.zeros_like(shown)),
        ("flow_size", 'FLOAT', points.radius * shown),
        ("flow_color", 'BYTE_COLOR', rgba(np.zeros(shown.shape + (3,)))),
        ("flow_potential", 'FLOAT', now.amount('POTENTIAL')),
        ("flow_rate", 'FLOAT', now.amount('FLOW')), ("flow_part", 'INT', now.owner),
    ]
    if fluid:
        if sim.engine:
            some = [k for k, n in enumerate(sim.mix.names) if n in net.chemicals]
            mixed = blend(rec['conc'][:, points.cell][..., some] * sim.mix.mass[some], [net.chemicals[sim.mix.names[k]].color for k in some])[0]
            attrs.append(("flow_mix", 'BYTE_COLOR', rgba(mixed)))
        for name in sim.mix.names:
            if sim.engine and name not in {*sim.engine.main, net.color_chemical, '~pH', '~C', '~R', '~G', '~B'}:
                continue        # fifty substances per point would make huge files
            attrs.append((f"chem_{name}", 'FLOAT', now.grams(name)))
    label = "Fluid" if fluid else "Electric"
    props = {
        **describe(sim, domain, parts), 'flow_frames': frames, 'flow_frame_start': net.frame_start,
        'flow_table': table.astype(float).ravel().tolist(),
    }
    if not fluid:       # where the oscilloscope can start from
        props['flow_point_signals'] = [int(s) for s in points.signals]
        props['flow_states'] = np.concatenate(
            (rec['state'], rec['energy'][:, :, None]), axis=2).ravel().tolist()
        legs = sim.legs()
        if legs:        # the breadboard
            props['flow_pins'] = np.array(rec['pins']).ravel().tolist()
            props['flow_pin_legs'] = [f"{part.obj.name}\n{leg}" for part, leg, _spots in legs]
        if sim.minds:
            props['flow_minds'] = json.dumps(sim.minds)
    if fluid and sim.mix.names:
        props['flow_mixture'] = np.array([mixtures(sim, parts, c) for c in rec['conc']]).ravel().tolist()
        if sim.engine:
            props['flow_life'] = np.nan_to_num(rec['life'], nan=-1.0).ravel().tolist()
    field = build.playback_object(
        scene, f"{label} Network", np.broadcast_to(points.place, (frames,) + points.place.shape), attrs, 0,
        net.frame_start, 0.55, False,
        {**props, 'flow_kind': 'FIELD'})
    note = paint(field, net)
    if note:
        sim.notes.append(note)
    return field, look.bake(sim, domain, scene, points, field, Routes(sim, domain, parts))


def rgba(color):
    flat = np.ones(color.shape[:-1] + (4,), np.float32)
    flat[..., :3] = color
    return flat


# Next to nothing goes to ground through these, so their lead is left out.
HIDDEN = {'RELAY', 'TRANSISTOR', 'SWITCH', 'PUMP'}


class Routes:
    """The paths that something moves along."""

    def __init__(self, sim, domain, parts):
        net, routes = sim.net, []       # (path, branch, sign, radius, part)
        for k, part in enumerate(parts):
            if part.role in TUBES:
                for b, _na, _nb, p, s in part.segments:
                    routes.append((self.stretch(part, p, s), b, 1, part.mesh_radius, k))
            elif part.role not in {'TANK', 'MCU'}:
                size = 4 * part.shape.volume / part.shape.area
                for spot in part.spots:
                    path = np.array((spot['point'], part.shape.centre))
                    routes.append((path, spot['branch'], -spot['sign'], size * 0.2, k))
        for one, i, two, j in sim.joints[domain]:       # links that bridge a gap
            a, b = one.spots[i], two.spots[j]
            if np.linalg.norm(a['point'] - b['point']) > 1e-4:
                routes.append((np.array((a['point'], b['point'])), a['branch'], 1,
                               0.02 * net.touch_distance + 0.01, parts.index(one)))
        self.grounds, self.returns = [], []     # (path, size) and (route, [(branch, sign)]) of the leads to ground
        if domain == 'ELECTRIC' and net.show_ground:
            for k, part in enumerate(parts):
                if part.bench:
                    continue        # there the way back is a wire
                legs = [(spot['branch'], -spot['sign']) for spot in part.spots if spot['branch'] is not None]
                if legs and part.obj.name in sim.grounds and part.role not in HIDDEN and not part.off:
                    low, high = part.shape.low, part.shape.high
                    size = float(np.prod(np.maximum(high - low, 1e-6))) ** (1 / 3)
                    middle = np.array(part.shape.centre, float)
                    foot = np.array((*middle[:2], low[2]))
                    path = np.array((middle, foot, foot - (0, 0, 0.55 * size)))
                    self.grounds.append((path, size))
                    self.returns.append((len(routes), legs))
                    routes.append((path, legs[0][0], legs[0][1], 0.1 * size, k))
        self.paths = [r[0] for r in routes]
        self.branches = np.array([r[1] for r in routes], int)
        self.signs = np.array([r[2] for r in routes], float)
        self.radii, self.owners = [r[3] for r in routes], [r[4] for r in routes]
        self.lengths = np.array([geometry.path_lengths(p)[-1] for p in self.paths])
        # Speed counts in pipes, so there the flow is divided by the bore.
        areas = np.array([parts[k].hold if parts[k].role == 'PIPE' else 0 for k in self.owners])
        self.areas = np.where(areas > 0, areas, areas[areas > 0].mean()) if areas.any() else 1.0
        self.reach = np.linalg.norm(np.ptp(np.concatenate(self.paths), axis=0)) * 0.012 \
            if routes else 0.0

    def flows(self, q):
        """The flow along each route. A lead to ground carries what comes in and does not go out."""
        out = q[:, self.branches] * self.signs
        for r, legs in self.returns:
            out[:, r] = sum(q[:, b] * sign for b, sign in legs)
        return out

    def drive(self, q):
        """How hard the flow pushes along each route, at every frame."""
        return np.abs(self.flows(q)) / self.areas

    def follow(self, q, top):
        """(share of the strongest flow, distance moved in each frame) with their directions."""
        share = self.drive(q) / max(top, 1e-30)
        # Square root keeps slow stretches visibly moving.
        pace = np.where(share > 1e-5, np.sqrt(np.minimum(share, 1)), 0) \
            * np.sign(self.flows(q))
        return share, pace * self.reach

    @staticmethod
    def stretch(part, p, s):
        """The centre line between two shares of a tube's length."""
        t = geometry.path_lengths(part.path)
        ends = geometry.along(part.path, np.array((p, s)) * t[-1])
        inner = part.path[(t > p * t[-1]) & (t < s * t[-1])]
        return np.vstack((ends[:1], inner, ends[1:]))


# ---- readouts

_cache = {}
live = {}       # network objects that run live, by name, with what works them out


def _running(obj):
    return live.get(obj.name) if obj.get('flow_live') else None


def span(obj):
    """(first frame, number of frames) that a network has values for."""
    now = _running(obj)
    if now:
        return now.span()
    return obj.get('flow_frame_start', 1), obj.get('flow_frames', 0)


def table_of(obj):
    """(table, mixture, life) arrays of a network object, cached by mesh."""
    if obj.get('flow_live'):
        now = _running(obj)
        return now.tables(obj['flow_unit_type']) if now else (np.zeros((0, 0, 0)), None, None)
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


def _seen(part, row):
    """What a sensor in the fluid sees, in words."""
    s, share = part.flow_part, row['fill']
    if s.sensor_type == 'LEVEL':
        return [f"{share * 100:.0f}% full"]
    if s.sensor_type in components.CHEMICAL:
        value = share * components.CHEMICAL[s.sensor_type]
        return [{'PH': f"pH {value:.1f}", 'PROBE': f"{value * 1.8 + 32:.0f} F ({value:.0f} C)", 'SALT': f"{_num(value)} mS/cm"}[s.sensor_type]]
    if s.sensor_type in {'FLOW', 'PRESSURE'}:
        most, unit = (s.span_gpm, "gpm") if s.sensor_type == 'FLOW' else (s.span_psi, "psi")
        return [f"{_num(share * most)} {unit}" + (" or more" if share >= 0.9999 else "")]
    return []


def _electric_lines(role, row, mosfet=False):
    hertz = row.get('hertz', 0)
    volts, amps = f"{_num(row['pot'])} V", f"{_num(row['flow'])} A"
    if 'hertz' in row:      # results from before version 0.8.0 are all direct current
        volts += f" AC, {hertz:g} Hz" if hertz and role not in FROM_AC else " DC"
    if role in IN_LINE:
        return [f"{_num(row['across'])} V across" + (" (AC)" if hertz else ""),
                _scaled(row['flow'], "A"), *_extra(role, row, mosfet)]
    out = [volts, amps]
    if role in CONVERTS:
        kind = "AC" if role in FROM_AC and hertz else "DC"
        return [f"{volts} out", amps, f"from {_num(row['across'])} V {kind}",
                f"{_num(row['watts'])} W out, {_num(row['loss'])} W lost"]
    if role == 'MCU':
        return ["Running" if row['state'] else "Not enough power", _scaled(row['flow'], "A") + " in", f"{_num(row['pot'])} V logic"]
    if role == 'SENSOR':
        return [f"{volts} signal", f"{_num(row['across'])} V supply", _scaled(row['flow'], "A")]
    if role == 'POTENTIOMETER':
        return [f"{volts} out", f"{_num(row['across'])} V in", _scaled(row['flow'], "A")]
    if role == 'BUZZER':
        return [volts, _scaled(row['flow'], "A"), "Beeping" if row['fill'] else "Silent"]
    if role == 'CELL':
        return [f"{_num(row['pot'])} V", _scaled(row['flow'], "A") + (" given" if row['watts'] < 0 else ""), _scaled(abs(row['watts']), "W")]
    if role in {'GENERATOR', 'BATTERY', 'LOAD', 'PUMP', 'MOTOR', 'SOLAR'}:
        out.append(f"{_num(row['watts'])} W")
    if role == 'SOLAR' and 'light' in row:
        out.append(f"{row['light'] * 100:.{0 if row['light'] >= 0.0995 or not row['light'] else 1}f}% light")
    if role in {'CABLE', 'SWITCH', 'GENERATOR', 'BATTERY'}:
        out.append(f"{_num(row['loss'])} W lost")
    if role == 'BATTERY':
        out.append(f"{_num(row['store'])} Wh ({row['fill'] * 100:.0f}%)")
    if role == 'MOTOR':
        out.append(f"{row['fill'] * 100:.0f}% speed")
    return out


IN_LINE = {'RESISTOR', 'CAPACITOR', 'INDUCTOR', 'DIODE', 'LED', 'FUSE', 'RELAY', 'TRANSISTOR'}
CONVERTS = {'CONVERTER', 'INVERTER', 'RECTIFIER', 'PWM'}
FROM_AC = {'RECTIFIER', 'DIODE'}        # their hertz are on the In side


def _extra(role, row, mosfet=False):
    if role == 'CAPACITOR':
        ripple = [f"{_scaled(row['ripple'], 'V')} ripple"] if row.get('ripple', 0) > 5e-7 else []
        return ripple + [f"holds {_scaled(row['store'], 'J')} ({row['fill'] * 100:.0f}%)"]
    if role == 'INDUCTOR':
        return [f"holds {_scaled(row['store'], 'J')}"]
    if role == 'FUSE':
        return ["Blown" if row['state'] else "Whole"]
    if role == 'RELAY':
        return ["Coil on" if row['state'] else "Coil off"]
    if role == 'TRANSISTOR':
        return [f"{_num(row['coil'])} V on its {'gate' if mosfet else 'base'}", _scaled(row['loss'], "W")]
    if role == 'RESISTOR' and 'warmth' in row:
        return [_scaled(row['loss'], "W"), f"{_num(77 + 1.8 * row['warmth'])} F"]
    return [_scaled(row['loss'], "W")]


def row_of(obj, part_name, frame):
    """{column: value} of one part at a scene frame, or None."""
    names, (start, count) = list(obj['flow_part_names']), span(obj)
    table = table_of(obj)[0] if part_name in names and count else ()
    if not len(table):
        return None
    f = int(np.clip(frame - start, 0, len(table) - 1))
    return dict(zip(COLUMNS, table[f, names.index(part_name)]))


def rows_at(obj, frame):
    """{part name: {column: value}} of a whole network at a scene frame."""
    table, (start, count) = table_of(obj)[0], span(obj)
    if not len(table) or not count:
        return {}
    f = int(np.clip(frame - start, 0, len(table) - 1))
    return {name: dict(zip(COLUMNS, row)) for name, row in zip(obj['flow_part_names'], table[f])}


def pins_of(obj, frame, ohms=False):
    """{(part name, leg): (volts to ground, amps into the part, the most amps in a pulse)} at a scene frame.

    ohms: give the source resistance in place of all that. Results of older versions have none."""
    start, count = span(obj)
    now = _running(obj)
    if now:
        run = getattr(now, 'run', now)      # slow motion only follows whole parts
        if run.stale:       # an undo took its objects away
            return {}
        rows, first = run.records.get('ELECTRIC', {}).get('pins', ()), run.start + run.base
        if not len(rows) or run.sim is None:
            return {}
        legs = run.legs()
        row = rows[int(np.clip(frame - first, 0, len(rows) - 1))]
    elif 'flow_pins' in obj and not obj.get('flow_live'):
        legs = [(name, int(leg)) for name, _line, leg in (text.partition("\n") for text in obj['flow_pin_legs'])]
        key = obj.name, obj.get('flow_stamp', 0), len(obj['flow_pins'])
        if _pins.get('key') != key:
            _pins.update(key=key, rows=np.array(obj['flow_pins'][:]).reshape(count, len(legs), -1))
        row = _pins['rows'][int(np.clip(frame - start, 0, count - 1))]
    else:
        return {}
    if len(legs) != len(row):
        return {}
    if ohms:
        return {leg: float(r[3]) for leg, r in zip(legs, row) if len(r) > 3}
    return {leg: tuple(r[:3]) for leg, r in zip(legs, row)}


_pins = {}


def lines_for(obj, part_name, frame):
    """Readable values of one part in one network at a scene frame."""
    names = list(obj['flow_part_names'])
    if part_name not in names:
        return []
    k = names.index(part_name)
    start, count = span(obj)
    if not count:
        return []
    table, mixture, life = table_of(obj)
    if not len(table):
        return []
    f = int(np.clip(frame - start, 0, count - 1))
    row = dict(zip(COLUMNS, table[f, k]))
    role = obj['flow_part_roles'][k]
    if obj['flow_unit_type'] == 'ELECTRIC':
        now = _running(obj)
        said = now.lines(part_name, role) if hasattr(now, 'swing') else None
        part = bpy.data.objects.get(part_name)
        said = said or _electric_lines(role, row, bool(part) and part.flow_part.transistor_type == 'MOSFET')
        from . import shine
        if part and role in {'LED', 'LOAD'} and shine.shines(part):
            said = [*said, f"{_num(shine.lumens(part, row))} lm"]
        return _seen(part, row) + said if part and role == 'SENSOR' else said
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
            if _key == 'degrees' and value >= 0:
                out.append(f"{value * 1.8 + 32:.0f} F ({value:.0f} C)")
            elif value >= 0:
                out.append(f"{label} {_num(value)} {unit}".rstrip())
        if role == 'PIPE':
            amounts = dict(zip(obj['flow_chemicals'], mixture[f, k]))
            out += [f"{key} {_num(amounts[key] * 1000)} mg/L" for key in obj['flow_main']]
        if '~C' in obj['flow_chemicals']:
            rows = [(g, n) for n, g in zip(obj['flow_chemicals'], mixture[f, k]) if n[0] != '~' and g >= 5e-3 and n != 'O2']
            out += [f"{matter.title(n)} {_num(g)} g/L" for g, n in sorted(rows, reverse=True)[:4]]
    elif mixture is not None:
        for name, grams in zip(obj['flow_chemicals'], mixture[f, k]):
            if grams >= 5e-4:
                out.append(f"{name} {_num(grams)} g/L")
    return out


def charge_first(lines, show):
    """The lines of a battery or capacitor with its charge on top, or without it."""
    charge = [text for text in lines if text.endswith("%)")]
    return (charge if show else []) + [text for text in lines if text not in charge]


def charge_of(obj, part_name, frame):
    """(share that is full, 1 while it fills and -1 while it empties) of a battery or capacitor."""
    names, (start, count) = list(obj['flow_part_names']), span(obj)
    if part_name not in names or not count:
        return None
    k, table = names.index(part_name), table_of(obj)[0]
    if not len(table):
        return None
    now = _running(obj)
    f = 0 if hasattr(now, 'swing') else int(np.clip(frame - start, 0, count - 1))
    row = dict(zip(COLUMNS, table[f, k]))
    into = row['watts'] * (-1 if obj['flow_part_roles'][k] == 'BATTERY' else 1)
    return min(max(row['fill'], 0.0), 1.0), 0 if row['flow'] < 1e-6 or not into else 1 if into > 0 else -1


def export_rows(obj):
    """Header and rows of every part at every frame, for a CSV file."""
    table, mixture, life = table_of(obj)
    fluid = obj['flow_unit_type'] == 'FLUID'
    chems = list(obj.get('flow_chemicals', ()))
    shown = [k for k, n in enumerate(chems) if n[0] != '~']     # the rest are energy and colors
    chems = [chems[k] for k in shown]
    if fluid:
        head = ["psi", "gpm", "watts", "loss_watts", "fill_percent", "gallons", "ft_per_s"]
        scale = np.array((1 / PSI, 1 / GPM, 1, 1, 100, 1 / GALLON, 1 / 0.3048))
        table = table[:, :, :len(head)]
    else:
        # What is stored counts in watt-hours for batteries and in joules for the rest.
        head = ["volts", "amps", "watts", "loss_watts", "charge_percent", "stored_wh_or_j",
                "", "volts_across", "hertz", "state",
                "coil_volts", "ripple_volts", "degrees_c_above_room", "", "light_percent", "", "", "in_volts", "out_volts"][:table.shape[2]]
        scale = np.array((1, 1, 1, 1, 100, 1, 1, 1, 1, 1, 1, 1, 1, 1, 100, 1, 1, 1, 1))[:len(head)]
    use = [k for k, h in enumerate(head) if h]
    yield ["frame", "seconds", "part", "type", *(h for h in head if h),
           *(f"{c}_g_per_L" for c in chems),
           *((f"{k}_{u}" if u else k).replace(" ", "_").replace("/", "_per_")
             for k, _label, u in (t.split('|') for t in obj.get('flow_readouts', ())))]
    for f in range(len(table)):
        for k, name in enumerate(obj['flow_part_names']):
            row = [span(obj)[0] + f, round(f * obj['flow_seconds_per_frame'], 6),
                   name, obj['flow_part_roles'][k].title()]
            row += [f"{v:.6g}" for v in (table[f, k] * scale)[use]]
            if mixture is not None:
                row += [f"{v:.6g}" for v in mixture[f, k][shown]]
            if life is not None:
                row += [f"{v:.6g}" if v >= 0 else "" for v in life[f, k][:len(obj['flow_readouts'])]]
            yield row
