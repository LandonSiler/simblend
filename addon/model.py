# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn a scene of parts into networks, run them over time, keep the records."""
import math

import bpy
import numpy as np
from mathutils import Vector

from . import batteries, chemistry, geometry, packs
from .solver import GRAVITY, Network, mix_step

PSI = 6894.757
GPM = 6.30902e-5
SAFE_SPEED = 3.05     # m/s, 10 ft/s, a common upper design limit for water pipes
GALLON = 3.785411784e-3

ELECTRIC = {'GENERATOR', 'BATTERY', 'CABLE', 'SWITCH', 'LOAD'}
FLUID = {'SUPPLY', 'TANK', 'PIPE', 'PUMP', 'VALVE', 'DRAIN'}
TUBES = {'CABLE', 'PIPE'}
TWO_SIDED = {'PUMP', 'VALVE', 'SWITCH'}
AXES = {'+X': (1, 0, 0), '-X': (-1, 0, 0), '+Y': (0, 1, 0),
        '-Y': (0, -1, 0), '+Z': (0, 0, 1), '-Z': (0, 0, -1)}
RESISTIVITY = {'COPPER': 1.68e-8, 'ALUMINIUM': 2.65e-8, 'GOLD': 2.44e-8, 'SILVER': 1.59e-8,
               'IRON': 9.7e-8, 'STEEL': 1.43e-7}
ROUGHNESS = {'PLASTIC': 1.5e-6, 'COPPER': 1.5e-6, 'STEEL': 4.5e-5, 'IRON': 2.6e-4,
             'CONCRETE': 1e-3}
LIQUIDS = {'WATER': (998.0, 1.0e-3), 'SEAWATER': (1025.0, 1.07e-3), 'GLYCOL': (1070.0, 5.0e-3),
           'OIL': (870.0, 0.05), 'HONEY': (1420.0, 10.0)}
COLUMNS = ('pot', 'flow', 'watts', 'loss', 'fill', 'store', 'speed')


class Part:
    """One mesh in one network. A powered pump appears in both networks."""

    def __init__(self, obj, domain, shape):
        self.obj, self.domain, self.shape = obj, domain, shape
        self.role = obj.flow_part.role
        self.spots = []         # places where other parts connect
        self.nodes = []
        self.segments = []      # tubes: (branch, node a, node b, start, end)
        self.main = None        # branch that carries what the part makes or uses

    def spot(self, point, end='AUTO'):
        self.spots.append(dict(point=np.array(point), node=None, branch=None, sign=1, end=end))
        return len(self.spots) - 1


def parts_in(scene):
    return [o for o in scene.objects if o.type == 'MESH' and o.flow_part.role != 'NONE']


def domains(obj):
    role = obj.flow_part.role
    if role in ELECTRIC:
        return ('ELECTRIC',)
    if role == 'PUMP' and obj.flow_part.powered:
        return ('ELECTRIC', 'FLUID')
    return ('FLUID',) if role in FLUID else ()


def safe_amps(section, rho):
    """Steady current a cable of this section (m2) carries without overheating.

    Fitted to the usual building-wire tables for copper at 75 C: 25 A at 3.31 mm2 (12 AWG)
    and 230 A at 107 mm2 (4/0 AWG). Other metals follow from equal heat.
    """
    return 11.6 * (section * 1e6) ** 0.64 * math.sqrt(RESISTIVITY['COPPER'] / rho)


def connect_mode(obj, net):
    own = obj.flow_part.connect
    return net.connect if own == 'SCENE' else own


def find_joints(objs, shapes, net):
    """Pairs of parts that connect: (a, b, point on a, point on b, end of a, end of b).

    The ends are IN or OUT where a link says which side of a pump, valve or switch it
    joins, and AUTO where the place of the contact decides.
    """
    links, cuts = {}, set()
    for obj in objs:
        if connect_mode(obj, net) in {'LINKS', 'BOTH'}:
            for item in obj.flow_part.links:
                if item.target in objs and item.target != obj:
                    links[frozenset((obj.name, item.target.name))] = {
                        obj.name: item.end, item.target.name: item.target_end}
        cuts |= {frozenset((obj.name, c.target.name)) for c in obj.flow_part.cuts if c.target}
    touch = {o.name for o in objs if connect_mode(o, net) in {'TOUCH', 'BOTH'}}
    joints = []
    for i, a in enumerate(objs):
        for b in objs[i + 1:]:
            if not set(domains(a)) & set(domains(b)):
                continue
            pair = frozenset((a.name, b.name))
            linked = pair in links
            if not linked and (pair in cuts or not (a.name in touch and b.name in touch)):
                continue
            sides = [links[pair][o.name] if linked else 'AUTO' for o in (a, b)]
            sa, sb = shapes[a.name], shapes[b.name]
            spots = geometry.contacts(sa, sb, net.touch_distance)
            for p in spots:
                joints.append((a, b, p, p, *sides))
            if linked and not spots:
                mid = geometry.nearest_spot(sa, sb)
                ends = [np.array(s.tree.find_nearest(mid.tolist())[0]) for s in (sa, sb)]
                joints.append((a, b, *ends, *sides))
    return joints


def sides_of(role, points, centre, turn, axis):
    """0 or 1 for every contact of a two-sided part, by where it is."""
    points = np.array(points).reshape(-1, 3)
    if role == 'PUMP':
        way = np.array((turn @ Vector(AXES[axis])).normalized())
    elif len(points) > 1:
        way = np.linalg.svd(points - points.mean(axis=0))[2][0]
        way = way * np.sign(way[np.argmax(np.abs(way))])
    else:
        way = np.array((1.0, 0, 0))
    middle = centre if role == 'PUMP' or len(points) < 2 else points.mean(axis=0)
    return ((points - middle) @ way > 0).astype(int)


def touching(scene):
    """[(object, object, end, end)] for every pair of parts whose meshes touch."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    objs = [o for o in parts_in(scene) if o.data.polygons]
    shapes = {o: geometry.Shape(o, depsgraph) for o in objs}
    reach, pairs, points = scene.flow_net.touch_distance, [], {o: [] for o in objs}
    for i, a in enumerate(objs):
        for b in objs[i + 1:]:
            if set(domains(a)) & set(domains(b)):
                for spot in geometry.contacts(shapes[a], shapes[b], reach):
                    pairs.append((a, b, len(points[a]), len(points[b])))
                    points[a].append(spot)
                    points[b].append(spot)
    ends = {}
    for obj in objs:
        role = obj.flow_part.role
        ends[obj] = ['AUTO'] * len(points[obj])
        if role in TWO_SIDED and points[obj]:
            ends[obj] = [('IN', 'OUT')[k] for k in sides_of(
                role, points[obj], shapes[obj].centre, obj.matrix_world.to_3x3(),
                obj.flow_part.axis)]
        if role == 'PUMP':      # its power can come in anywhere
            for a, b, i, j in pairs:
                if obj in (a, b) and (b if obj == a else a).flow_part.role in ELECTRIC:
                    ends[obj][i if obj == a else j] = 'AUTO'
    return list({(a, b): (a, b, ends[a][i], ends[b][j]) for a, b, i, j in pairs}.values())


class Simulation:
    def __init__(self, context):
        self.scene = scene = context.scene
        self.net = net = scene.flow_net
        self.notes = []
        self.unit = scene.unit_settings.scale_length or 1.0
        if net.liquid == 'CUSTOM':
            self.rho, self.mu = net.density, net.viscosity
        else:
            self.rho, self.mu = LIQUIDS[net.liquid]
        self.weight = self.rho * GRAVITY
        objs = parts_in(scene)
        if len(objs) < 2:
            raise ValueError("Give at least two meshes a part type first")
        depsgraph = context.evaluated_depsgraph_get()
        shapes = {o.name: geometry.Shape(o, depsgraph) for o in objs}
        self.parts = {d: {o.name: Part(o, d, shapes[o.name]) for o in objs if d in domains(o)}
                      for d in ('ELECTRIC', 'FLUID')}
        self.joints = {'ELECTRIC': [], 'FLUID': []}
        for a, b, pa, pb, ea, eb in find_joints(objs, shapes, net):
            for d in set(domains(a)) & set(domains(b)):
                one, two = self.parts[d][a.name], self.parts[d][b.name]
                self.joints[d].append((one, one.spot(pa, ea), two, two.spot(pb, eb)))
        if not any(self.joints.values()):
            raise ValueError("No parts connect. Move them until they touch, or link them")
        for d in self.parts:
            for part in self.parts[d].values():
                if not part.spots:
                    self.notes.append(f"{part.obj.name} is not connected to anything")
                self._measure(part)
        self._chemistry()

    # ---- fixed facts about each part

    def _measure(self, part):
        s, u, shape = part.obj.flow_part, self.unit, part.shape
        if part.role in TUBES:
            part.path, dia = geometry.tube(shape)
            part.mesh_radius = dia / 2
            hold, flow, conduct = (x * u for x in geometry.bore(shape, part.path, dia))
            length = float(geometry.path_lengths(part.path)[-1]) * u
            part.length = self._within(s, "Length", s.length, length, "m", least=True)
            wide = self._within(s, "Width", s.diameter / 1000, hold, "mm", 1000)
            # A chosen width is a round, even bore. Otherwise the mesh decides.
            part.dia = wide if s.diameter else conduct if part.role == 'CABLE' else flow
            part.section = math.pi * part.dia ** 2 / 4
            part.hold = math.pi * wide ** 2 / 4
            if part.role == 'CABLE':
                rho = (s.resistivity * 1e-8 if s.metal == 'CUSTOM' else RESISTIVITY[s.metal])
                part.ohms = self._within(s, "Resistance", s.ohms, rho * part.length / part.section,
                                         "ohm", least=True)
                part.safe_amps = safe_amps(part.section, rho)
            total = float(geometry.path_lengths(part.path)[-1])
            stops = []
            for spot in part.spots:
                t = geometry.project(part.path, spot['point']) / total
                near = next((k for k, x in enumerate(stops) if abs(x - t) < 0.01), None)
                if near is None:
                    stops.append(t)
                    near = len(stops) - 1
                spot['stop'] = near
            order = np.argsort(stops)
            rank = {int(k): i for i, k in enumerate(order)}
            part.stops = [stops[k] for k in order]
            for spot in part.spots:
                spot['stop'] = rank[spot['stop']]
        elif part.role in TWO_SIDED:
            sides = sides_of(part.role, [p['point'] for p in part.spots], shape.centre,
                             part.obj.matrix_world.to_3x3(), s.axis)
            for spot, side in zip(part.spots, sides):
                spot['side'] = int(side) if spot['end'] == 'AUTO' else int(spot['end'] == 'OUT')
            if part.domain == 'FLUID' or part.role == 'SWITCH':
                if {p['side'] for p in part.spots} != {0, 1}:
                    self.notes.append(f"{part.obj.name} needs a connection on both sides"
                                      + (" of its flow direction" if part.role == 'PUMP' else ""))
        elif part.role == 'TANK':
            volume, low, high = shape.room()
            part.capacity = self._tank_size(s, volume * u ** 3)
            part.mesh_volume = part.capacity
            pack = packs.pack_of(part.obj)
            if pack:
                part.capacity *= pack.open_share(part.obj)
            elif s.behavior:
                self.notes.append(f"{part.obj.name} needs an extension that is not installed "
                                  f"({s.behavior.split('.')[0]}), so it acts as a plain tank")
            if part.capacity <= 0:
                raise ValueError(f"{part.obj.name} can't hold fluid, because it has no volume. "
                                 "Turn on Unrealistic Amounts and set its Capacity")
            part.low, part.high = low * u, high * u
            part.footprint = part.capacity / max(part.high - part.low, 1e-9)
            part.footprint_mesh = volume * u ** 2 / max(high - low, 1e-9)
            part.volume = part.start_volume = part.capacity * s.fill / 100
        elif part.role == 'BATTERY':
            part.limits = batteries.Limits(s, shape.bulk() * u ** 3 * 1000)
            self.notes += part.limits.notes
            part.energy = part.limits.wh * 3600 * s.fill / 100
        if part.role == 'VALVE':
            part.dia = s.diameter / 1000

    def _within(self, s, what, wanted, own, unit, scale=1, least=False):
        """A chosen size, held to the mesh's own unless unrealistic amounts are allowed."""
        if not wanted:
            return own
        over = wanted < own * 0.98 if least else wanted > own * 1.02
        if over and not s.unrealistic:
            self.notes.append(f"{s.id_data.name}: {what} {batteries.short(wanted * scale)} {unit} does not match "
                              f"the mesh, so {batteries.short(own * scale)} {unit} is used. "
                              "Unrealistic Amounts lifts this")
            return own
        return wanted

    def _tank_size(self, s, most):
        """Capacity in m3: the mesh's own, unless a smaller or an unrealistic one is set."""
        wanted = s.capacity * GALLON
        if not wanted:
            return most
        if wanted > most * 1.001 and not s.unrealistic:
            self.notes.append(f"{s.id_data.name}: {batteries.short(s.capacity)} gal does not fit in the mesh, so "
                              f"{batteries.short(most / GALLON)} gal is used. Unrealistic Amounts lifts this")
            return most
        return wanted

    def _chemistry(self):
        self.engine = None
        users = [p for p in self.parts['FLUID'].values() if p.role in {'TANK', 'SUPPLY'}]
        for pack in packs.packs().values():
            engine = pack.engine(self, users)
            if engine and self.engine:
                self.notes.append(f"Only one pack can run the chemistry, so {pack.name} is off")
            elif engine:
                self.engine = engine
        if self.engine:
            self.mix = chemistry.Mix(self.engine.names, [])
            self.mix.mass = np.array(self.engine.mass, float)
            return
        rules, names = [], []
        for part in self.parts['FLUID'].values():
            if part.role in {'TANK', 'SUPPLY'}:
                for item in part.obj.flow_part.contents:
                    name = item.name.strip()
                    if name and name not in names:
                        names.append(name)
                for item in part.obj.flow_part.sources if part.role == 'TANK' else ():
                    name = item.chemical.strip()
                    if name and name not in names:
                        names.append(name)
        if names:
            for item in self.net.reactions:
                if item.use:
                    left, right, note = chemistry.parse(item.equation)
                    rules.append((left, right, item.rate, item.instant))
                    if note:
                        self.notes.append(note)
            # Leave out reactions that nothing in this scene can start.
            reach, active = set(names), []
            while True:
                more = [r for r in rules if r not in active
                        and all(k in reach or k == chemistry.SOLVENT for k in r[0])]
                if not more:
                    break
                active += more
                for r in more:
                    reach |= set(r[1])
            rules = active
        self.mix = chemistry.Mix(names, rules)

    def _contents(self, part):
        """Starting or supplied mixture, in mol/L."""
        if self.engine:
            return self.engine.starting(part)
        out = np.zeros(len(self.mix.names))
        for item in part.obj.flow_part.contents:
            name = item.name.strip()
            if name in self.mix.names:
                k = self.mix.names.index(name)
                out[k] += item.grams / self.mix.mass[k]
        return out

    # ---- networks, rebuilt every step because levels and settings change

    def _surface(self, part):
        return part.low + part.volume / part.footprint

    def _height(self, part, spot):
        return float(np.clip(spot['point'][2] * self.unit, part.low, part.high))

    def _set_limits(self, q, dt, blend):
        """Let out only the fluid above each joint, plus what flows in meanwhile.

        Returns the largest change, compared with the flow through the vessel.
        """
        change = 0.0
        for part in self.parts['FLUID'].values():
            if part.role != 'TANK':
                continue
            # sign is 1 where the branch leaves this part
            outs = [s['sign'] * q[s['branch']] if q is not None else 0.0 for s in part.spots]
            for k, spot in enumerate(part.spots):
                others = sum(x for i, x in enumerate(outs) if i != k)
                above = (part.volume - (self._height(part, spot) - part.low)
                         * part.footprint) / dt
                limit = max(above - others, 0.0)
                old = spot.get('limit')
                if old is None or q is None:
                    # Start open. Closed loops then settle at their full flow.
                    spot['limit'] = np.inf
                    change = np.inf
                    continue
                spot['limit'] = old + blend * (limit - old) if np.isfinite(old) else limit
                if min(limit, old) < outs[k] * 1.001 + 1e-9:       # only limits in use matter
                    change = max(change, min(abs(limit - old) / max(max(map(abs, outs)), 1e-7), 1e9))
        return change

    def _joint_branch(self, network, one, i, two, j, dt):
        """Join two parts, letting tanks only pour down to the height of the joint."""
        a, b = one.spots[i], two.spots[j]
        if self.domain == 'ELECTRIC':
            k = network.branch(a['node'], b['node'], a=self.net.contact_ohms)
        else:
            offset, most, least = 0.0, np.inf, -np.inf
            for part, spot, into in ((two, b, 1), (one, a, -1)):
                if part.role != 'TANK':
                    continue
                z = self._height(part, spot)
                level = self._surface(part)
                if level < z:
                    offset += into * self.weight * (z - level)
                if into > 0:
                    least = max(least, -spot['limit'])
                else:
                    most = min(most, spot['limit'])
            k = network.branch(a['node'], b['node'], a=1e3, offset=offset, most=most, least=least)
        a['branch'], a['sign'] = k, 1
        b['branch'], b['sign'] = k, -1

    def _build(self, domain, dt):
        self.domain = domain
        network = Network(domain, self.rho, self.mu)
        ground = network.node(0.0)
        for part in self.parts[domain].values():
            s, role = part.obj.flow_part, part.role
            part.segments, part.main = [], None
            if role in TUBES:
                part.nodes = [network.node() for _ in (part.stops or [0.5])]
                for k, (p, q) in enumerate(zip(part.stops, part.stops[1:])):
                    share = q - p
                    if role == 'CABLE':
                        b = network.branch(part.nodes[k], part.nodes[k + 1],
                                           a=part.ohms * share)
                    else:
                        b = network.branch(
                            part.nodes[k], part.nodes[k + 1],
                            b=s.fittings * share * self.rho / 2 / part.section ** 2,
                            pipe=(part.length * share, part.dia, ROUGHNESS[s.pipe_wall]))
                    part.segments.append((b, part.nodes[k], part.nodes[k + 1], p, q))
                for spot in part.spots:
                    spot['node'] = part.nodes[spot['stop']]
                continue
            sides = 2 if role in TWO_SIDED and domain == ('ELECTRIC' if role == 'SWITCH'
                                                          else 'FLUID') else 1
            part.nodes = [network.node() for _ in range(sides)]
            for spot in part.spots:
                spot['node'] = part.nodes[spot['side'] if sides == 2 else 0]
            here = part.nodes[0]
            z = float(part.shape.centre[2]) * self.unit * self.weight
            if domain == 'ELECTRIC':
                if role == 'GENERATOR':
                    part.main = network.branch(ground, here, a=s.inner_ohms, offset=-s.volts,
                                               most=s.max_amps if s.running else 0.0, least=0)
                elif role == 'BATTERY':
                    lim = part.limits
                    room = (lim.wh * 3600 - part.energy) / lim.efficiency
                    left = part.energy / lim.drain(lim.amps_out)
                    part.main = network.branch(
                        ground, here, a=lim.ohms, offset=-s.volts,
                        most=min(lim.amps_out, left / s.volts / dt),
                        least=-min(lim.amps_in, room / s.volts / dt))
                elif role == 'SWITCH':
                    part.main = network.branch(here, part.nodes[1],
                                               a=1e-4 if s.closed else 1e9)
                else:           # a load, or the motor of a pump
                    on = s.running
                    watts = self.pump_watts(part) if role == 'PUMP' else s.watts
                    part.main = network.branch(here, ground,
                                               a=s.volts ** 2 / watts if on else 1e9)
            elif role == 'SUPPLY':
                part.main = network.branch(ground, here, offset=-(s.psi * PSI + z), a=1e2,
                                           most=s.max_gpm * GPM, least=0)
            elif role == 'DRAIN':
                hole = math.pi * (s.opening / 1000) ** 2 / 4
                part.main = network.branch(here, ground, offset=z, least=0,
                                           b=self.rho / 2 / (0.62 * hole) ** 2)
            elif role == 'PUMP':
                speed = part.speed if s.powered else float(s.running)
                top = s.psi * PSI
                part.main = network.branch(here, part.nodes[1], offset=-top * speed ** 2,
                                           b=top / (s.max_gpm * GPM) ** 2, least=0)
            elif role == 'VALVE':
                size = part.dia or min((p.dia for j in self.joints['FLUID'] for p in (j[0], j[2])
                                        if part in (j[0], j[2]) and p.role == 'PIPE'),
                                       default=0.05)
                open_ = s.opened / 100
                k = 0.2 / max(open_, 1e-3) ** 2
                shut = 0.0 if open_ < 1e-3 else np.inf
                part.main = network.branch(here, part.nodes[1], a=1e2, most=shut, least=-shut,
                                           b=k * self.rho / 2 / (math.pi * size ** 2 / 4) ** 2)
            elif role == 'TANK':
                gas = s.gas_psi * PSI
                stored = network.node(self.weight * self._surface(part) + gas)
                rim = network.node(self.weight * part.high + gas)
                part.main = network.branch(here, stored, a=dt * self.weight / part.footprint)
                part.spill = network.branch(here, rim, a=1e3, least=0)
        for one, i, two, j in self.joints[domain]:
            self._joint_branch(network, one, i, two, j, dt)
        return network

    @staticmethod
    def pump_watts(part):
        """Power at the best point of the pump's curve, or the user's number."""
        s = part.obj.flow_part
        return s.watts if s.watts_set else 0.385 * s.psi * PSI * s.max_gpm * GPM / 0.65

    # ---- cells that carry the mixture

    def _cells(self):
        """Give each fluid node a cell and cut pipes into a row of cells."""
        volume, links = [0.0] * self.node_count, []
        self.pipe_cells = {}
        for part in self.parts['FLUID'].values():
            if part.role != 'PIPE':
                continue
            whole = part.hold * part.length
            if not part.segments:
                volume[part.nodes[0]] = whole
            for seg, (b, na, nb, p, q) in enumerate(part.segments):
                count = int(np.clip(round((q - p) * part.length / part.dia / 2), 2, 10))
                row = list(range(len(volume), len(volume) + count))
                volume += [whole * (q - p) / count] * count
                chain = [na, *row, nb]
                links += [(x, y, b) for x, y in zip(chain, chain[1:])]
                self.pipe_cells[(part.obj.name, seg)] = row
        for part in self.parts['FLUID'].values():
            if part.role in {'PUMP', 'VALVE'}:
                links.append((part.nodes[0], part.nodes[1], part.main))
        for one, i, two, j in self.joints['FLUID']:
            a, b = one.spots[i], two.spots[j]
            links.append((a['node'], b['node'], a['branch']))
        self.links = np.array(links, int).reshape(-1, 3)
        self.volume = np.array(volume)
        self.conc = np.zeros((len(volume), len(self.mix.names)))
        for part in self.parts['FLUID'].values():
            if part.role in {'TANK', 'SUPPLY'}:
                self.conc[part.nodes[0]] = self._contents(part)

    def _split(self, vessels, q, before, dt):
        """How many short steps the chemistry needs to keep up with the flow."""
        if not (self.engine or self.mix.rules):
            return 1
        shortest = dt
        for part in vessels:
            flow = sum(abs(q[s['branch']]) for s in part.spots) / 2
            if flow > 0:
                stay = max(before[part.obj.name], 0.02 * part.capacity) / flow
                shortest = min(shortest, 0.5 * stay)
        return int(np.clip(np.ceil(dt / shortest), 1, self.net.chem_steps))

    def _feed(self, part, volume, dt):
        """Apply the sources that the user configured on a tank."""
        rows = part.obj.flow_part.sources
        if not rows or volume <= 1e-6:
            return
        cell = self.conc[part.nodes[0]]
        for item in rows:
            name = item.chemical.strip()
            if self.engine:
                share = self.engine.one_gram(name)
            elif name in self.mix.names:
                share = np.zeros(len(cell))
                share[self.mix.names.index(name)] = 1 / self.mix.mass[self.mix.names.index(name)]
            else:
                continue
            if share is None:
                continue
            if item.kind == 'GRAMS':
                cell += share * item.amount * dt / 3600 / (volume * 1000)
            else:
                used = share > 0
                cell[used] *= math.exp(item.amount / 100 * dt / 3600)
        np.maximum(cell, 0, out=cell)

    def _carry(self, q, before, dt):
        """Move, mix and react. before holds each vessel's volume at the start."""
        if not self.mix.names:
            return
        vessels = [p for p in self.parts['FLUID'].values() if p.role == 'TANK']
        supplies = [p for p in self.parts['FLUID'].values() if p.role == 'SUPPLY']
        links = (self.links[:, 0], self.links[:, 1], q[self.links[:, 2]])
        inflow = np.zeros_like(self.conc)
        for part in supplies:
            inflow[part.nodes[0]] = max(q[part.main], 0) * self._contents(part)
        parts = self._split(vessels, q, before, dt)
        keep = None
        if self.engine:
            keep = np.zeros_like(self.conc)
            for part in vessels:
                keep[part.nodes[0]] = self.engine.kept(part)
        gain = {p.obj.name: (p.volume - before[p.obj.name]) / parts for p in vessels}
        now = dict(before)
        for _ in range(parts):
            old, new = self.volume.copy(), self.volume.copy()
            for part in vessels:
                name, node = part.obj.name, part.nodes[0]
                old[node] = now[name]
                now[name] = new[node] = max(now[name] + gain[name], 0.0)
            self.conc = mix_step(old, new, self.conc, links, inflow, dt / parts, keep)
            for part in vessels:
                name = part.obj.name
                self._feed(part, now[name], dt / parts)
                if self.engine:
                    now[name] = self.engine.advance(part, now[name], dt / parts)
            self.conc = self.mix.react(self.conc, dt / parts)
        for part in vessels:
            part.volume = now[part.obj.name]

    # ---- time

    def run(self, progress=lambda f: None):
        net, scene = self.net, self.scene
        frames, steps = net.frames, net.substeps
        dt = net.time_scale / (scene.render.fps / scene.render.fps_base) / steps
        self.step_seconds = dt * steps
        keyed = any(o.animation_data and (o.animation_data.action or o.animation_data.drivers)
                    for o in parts_in(scene))
        home = scene.frame_current
        flows = {'ELECTRIC': None, 'FLUID': None}
        self.record = {d: dict(head=[], q=[], table=[], level=[], conc=[], life=[]) for d in self.parts}
        unsettled = 0
        self.clock = 0.0
        for part in self.parts['FLUID'].values():
            part.speed = 0.0
        try:
            for f in range(frames):
                if keyed:
                    scene.frame_set(net.frame_start + f)
                for step in range(steps):
                    self.clock = (f * steps + step) * dt
                    for d in ('ELECTRIC', 'FLUID'):
                        if not self.parts[d]:
                            continue
                        head, q, network = self._settle(d, flows[d], dt)
                        if d == 'FLUID' and f == step == 0:
                            self.node_count = len(network.fixed)
                            self._cells()
                        unsettled += not network.ok
                        flows[d] = q
                        if step == 0:
                            self._save(d, network, head, q, dt)
                        self._advance(d, head, q, dt)
                progress((f + 1) / frames)
        finally:
            if keyed:
                scene.frame_set(home)
        for d, rec in self.record.items():
            for key in rec:
                rec[key] = np.array(rec[key])
        if unsettled > 0.01 * frames * steps:
            self.notes.append(f"{unsettled} of {frames * steps * 2} steps did not fully settle, "
                              "so treat those numbers with care")
        if self.engine:
            self.notes += self.engine.alerts()
        self._check_ratings()

    def _settle(self, domain, q, dt):
        """Solve one network, repeating while the vessels' outflow limits shift."""
        fluid = domain == 'FLUID'
        if fluid:
            self._set_limits(q, dt, 1.0)
        for turn in range(30 if fluid else 1):
            network = self._build(domain, dt)
            network.q = q
            head, q = network.solve()
            if not fluid or self._set_limits(q, dt, 0.6 if turn else 0.9) < 2e-3:
                break
        else:
            network.ok = False
        return head, q, network

    @staticmethod
    def _battery_flow(part, amps):
        """Watts out of the store (below 0 while charging) and watts wasted in it."""
        lim = part.limits
        watts = amps * lim.volts
        if amps < 0:
            return watts, -watts * (1 - lim.efficiency)
        return watts, watts * (lim.drain(amps) - 1)

    def _advance(self, domain, head, q, dt):
        if domain == 'ELECTRIC':
            for part in self.parts[domain].values():
                s = part.obj.flow_part
                if part.role == 'BATTERY':
                    out, wasted = self._battery_flow(part, q[part.main])
                    part.energy = float(np.clip(part.energy - (out + wasted) * dt, 0,
                                                part.limits.wh * 3600))
                elif part.role == 'PUMP':
                    pump = self.parts['FLUID'][part.obj.name]
                    share = head[part.nodes[0]] / s.volts if s.running else 0
                    pump.speed = float(np.clip(share, 0, 1))
                    if pump.speed < 0.02:
                        pump.speed = 0.0
            return
        before = {}
        for name, part in self.parts[domain].items():
            if part.role == 'TANK':
                before[name] = part.volume
                part.volume = float(np.clip(part.volume + q[part.main] * dt, 0, part.capacity))
        self._carry(q, before, dt)

    def _save(self, domain, network, head, q, dt):
        rec = self.record[domain]
        loss = q * network.friction(q)
        rows, levels = [], []
        for part in self.parts[domain].values():
            s, role = part.obj.flow_part, part.role
            joined = sum(abs(q[p['branch']]) for p in part.spots)
            amount = abs(q[part.main]) if part.main is not None else 0.0
            through = max((abs(q[x[0]]) for x in part.segments), default=0.0) \
                if role in TUBES else amount if len(part.nodes) == 2 else (joined + amount) / 2
            pot = max(head[n] for n in part.nodes)
            fill = store = speed = watts = level = 0.0
            lost = sum(loss[x[0]] for x in part.segments)
            if domain == 'ELECTRIC':
                if role in {'GENERATOR', 'BATTERY'}:
                    watts = pot * q[part.main]
                    lost = q[part.main] ** 2 * s.inner_ohms
                elif role in {'LOAD', 'PUMP'}:
                    watts = pot * q[part.main]
                elif role == 'SWITCH':
                    lost = loss[part.main]
                if role == 'BATTERY':
                    store = part.energy / 3600
                    fill = level = store / part.limits.wh
                    # Includes the voltage that collapses at the current limit.
                    lost = q[part.main] * (s.volts - pot) + self._battery_flow(part, q[part.main])[1]
            else:
                z = float(part.shape.centre[2]) * self.unit
                if role == 'PIPE':
                    speed = through / part.hold
                    store, fill = part.hold * part.length, 1.0
                    z = min((float(p['point'][2]) for p in part.spots),
                            default=float(part.shape.centre[2])) * self.unit
                elif role == 'PUMP':
                    watts = q[part.main] * (head[part.nodes[1]] - head[part.nodes[0]])
                elif role == 'TANK':
                    z = part.low
                    store, fill = part.volume, part.volume / part.capacity
                    level = self._surface(part)
                    pot = self.weight * level + s.gas_psi * PSI
                elif role in {'VALVE', 'DRAIN'}:
                    lost = loss[part.main]
                pot -= self.weight * z
            rows.append((pot, through, watts, lost, fill, store, speed))
            levels.append(level)
        rec['head'].append(head.copy())
        rec['q'].append(q.copy())
        rec['table'].append(rows)
        rec['level'].append(levels)
        if domain == 'FLUID' and self.engine:
            rec['life'].append(self.engine.report(self.parts[domain].values()))
        if domain == 'FLUID':
            rec['conc'].append(self.conc.copy())

    def cells_of(self, part):
        """Transport cells that belong to a fluid part."""
        rows = [c for k in range(len(part.segments)) for c in self.pipe_cells[(part.obj.name, k)]]
        return rows or list(part.nodes)

    def _check_ratings(self):
        for d, unit, scale, col in (('ELECTRIC', "A", 1.0, 1), ('FLUID', "psi", PSI, 0)):
            table = self.record[d]['table']
            for k, part in enumerate(self.parts[d].values()):
                limit = part.obj.flow_part.rating
                if part.role in TUBES and limit:
                    top = float(table[:, k, col].max()) / scale
                    if top > limit:
                        self.notes.append(f"{part.obj.name} reaches {top:.3g} {unit}, "
                                          f"above its {limit:.3g} {unit} rating")
                elif part.role == 'CABLE' and not part.obj.flow_part.unrealistic:
                    top = float(table[:, k, 1].max())
                    if top > part.safe_amps:
                        self.notes.append(f"{part.obj.name} reaches {top:.3g} A. A cable this thin "
                                          f"is safe to about {part.safe_amps:.3g} A")
                if part.role == 'PIPE' and not part.obj.flow_part.unrealistic:
                    top = float(table[:, k, 6].max())
                    if top > SAFE_SPEED:
                        self.notes.append(f"{part.obj.name} reaches {top / 0.3048:.3g} ft/s. Pipes "
                                          f"usually stay under {SAFE_SPEED / 0.3048:.0f} ft/s")
