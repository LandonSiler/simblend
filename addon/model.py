# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn a scene of parts into networks, run them over time, keep the records."""
import math

import bpy
import numpy as np
from mathutils import Vector

from . import chemistry, geometry
from .solver import GRAVITY, Network, mix_step

PSI = 6894.757
GPM = 6.30902e-5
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

    def spot(self, point):
        self.spots.append(dict(point=np.array(point), node=None, branch=None, sign=1))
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


def connect_mode(obj, net):
    own = obj.flow_part.connect
    return net.connect if own == 'SCENE' else own


def find_joints(objs, shapes, net):
    """Pairs of parts that connect: (a, b, point on a, point on b)."""
    links = set()
    for obj in objs:
        if connect_mode(obj, net) in {'LINKS', 'BOTH'}:
            for item in obj.flow_part.links:
                if item.target in objs and item.target != obj:
                    links.add(frozenset((obj.name, item.target.name)))
    touch = {o.name for o in objs if connect_mode(o, net) in {'TOUCH', 'BOTH'}}
    joints = []
    for i, a in enumerate(objs):
        for b in objs[i + 1:]:
            if not set(domains(a)) & set(domains(b)):
                continue
            linked = frozenset((a.name, b.name)) in links
            if not linked and not (a.name in touch and b.name in touch):
                continue
            sa, sb = shapes[a.name], shapes[b.name]
            spots = geometry.contacts(sa, sb, net.touch_distance)
            for p in spots:
                joints.append((a, b, p, p))
            if linked and not spots:
                mid = geometry.nearest_spot(sa, sb)
                ends = [np.array(s.tree.find_nearest(mid.tolist())[0]) for s in (sa, sb)]
                joints.append((a, b, *ends))
    return joints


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
        for a, b, pa, pb in find_joints(objs, shapes, net):
            for d in set(domains(a)) & set(domains(b)):
                one, two = self.parts[d][a.name], self.parts[d][b.name]
                self.joints[d].append((one, one.spot(pa), two, two.spot(pb)))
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
            part.length = s.length or float(geometry.path_lengths(part.path)[-1]) * u
            part.dia = (s.diameter or dia * u * 1000) / 1000
            part.section = math.pi * part.dia ** 2 / 4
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
            points = np.array([p['point'] for p in part.spots]).reshape(-1, 3)
            if part.role == 'PUMP':
                way = part.obj.matrix_world.to_3x3() @ Vector(AXES[s.axis])
                way = np.array(way.normalized())
            elif len(points) > 1:
                way = np.linalg.svd(points - points.mean(axis=0))[2][0]
            else:
                way = np.array((1.0, 0, 0))
            mid = shape.centre if part.role == 'PUMP' or len(points) < 2 else points.mean(axis=0)
            for spot in part.spots:
                spot['side'] = int((spot['point'] - mid) @ way > 0)
            if part.domain == 'FLUID' or part.role == 'SWITCH':
                if {p['side'] for p in part.spots} != {0, 1}:
                    self.notes.append(f"{part.obj.name} needs a connection on both sides"
                                      + (" of its flow direction" if part.role == 'PUMP' else ""))
        elif part.role == 'TANK':
            volume, low, high, _ = shape.cavity()
            part.capacity = s.capacity * GALLON if s.capacity else volume * u ** 3
            if part.capacity <= 0:
                raise ValueError(f"{part.obj.name} has no volume. Set its Capacity")
            part.low, part.high = low[2] * u, high[2] * u
            part.footprint = part.capacity / max(part.high - part.low, 1e-9)
            part.volume = part.capacity * s.fill / 100
        elif part.role == 'BATTERY':
            part.energy = s.battery_wh * 3600 * s.fill / 100
        if part.role == 'VALVE':
            part.dia = s.diameter / 1000

    def _chemistry(self):
        rules, names = [], []
        for part in self.parts['FLUID'].values():
            if part.role in {'TANK', 'SUPPLY'}:
                for item in part.obj.flow_part.contents:
                    name = item.name.strip()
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
                z = float(np.clip(spot['point'][2] * self.unit, part.low, part.high))
                level = self._surface(part)
                spare = max(level - z, 0) * part.footprint / dt / len(part.spots)
                if level < z:
                    offset += into * self.weight * (z - level)
                if into > 0:
                    least = max(least, -spare)
                else:
                    most = min(most, spare)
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
                        rho = (s.resistivity * 1e-8 if s.metal == 'CUSTOM'
                               else RESISTIVITY[s.metal])
                        ohms = s.ohms if s.ohms else rho * part.length / part.section
                        b = network.branch(part.nodes[k], part.nodes[k + 1], a=ohms * share)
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
                    room = s.battery_wh * 3600 - part.energy
                    part.main = network.branch(
                        ground, here, a=s.inner_ohms, offset=-s.volts,
                        most=min(s.max_amps, part.energy / s.volts / dt),
                        least=-min(s.max_amps, room / s.volts / dt))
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
            whole = part.section * part.length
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

    def _carry(self, q, before, dt):
        if not self.mix.names:
            return
        after = self.volume.copy()
        inflow = np.zeros_like(self.conc)
        old = self.volume.copy()
        for part in self.parts['FLUID'].values():
            node = part.nodes[0]
            if part.role == 'TANK':
                old[node], after[node] = before[part.obj.name], part.volume
            elif part.role == 'SUPPLY':
                inflow[node] = max(q[part.main], 0) * self._contents(part)
        links = (self.links[:, 0], self.links[:, 1], q[self.links[:, 2]])
        self.conc = mix_step(old, after, self.conc, links, inflow, dt)
        self.conc = self.mix.react(self.conc, dt)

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
        self.record = {d: dict(head=[], q=[], table=[], level=[], conc=[]) for d in self.parts}
        unsettled = 0
        for part in self.parts['FLUID'].values():
            part.speed = 0.0
        try:
            for f in range(frames):
                if keyed:
                    scene.frame_set(net.frame_start + f)
                for step in range(steps):
                    for d in ('ELECTRIC', 'FLUID'):
                        if not self.parts[d]:
                            continue
                        network = self._build(d, dt)
                        if d == 'FLUID' and f == step == 0:
                            self.node_count = len(network.fixed)
                            self._cells()
                        network.q = flows[d]
                        head, q = network.solve()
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
        if unsettled:
            self.notes.append(f"{unsettled} of {frames * steps * 2} steps did not fully settle, "
                              "so treat those numbers with care")
        self._check_ratings()

    def _advance(self, domain, head, q, dt):
        if domain == 'ELECTRIC':
            for part in self.parts[domain].values():
                s = part.obj.flow_part
                if part.role == 'BATTERY':
                    part.energy = float(np.clip(part.energy - q[part.main] * s.volts * dt, 0,
                                                s.battery_wh * 3600))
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
                    fill = level = store / s.battery_wh
            else:
                z = float(part.shape.centre[2]) * self.unit
                if role == 'PIPE':
                    speed = through / part.section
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
