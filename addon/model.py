# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn a scene of parts into networks, run them over time, keep the records."""
import math

import bpy
import numpy as np
from mathutils import Vector

from . import batteries, bench, check, chemistry, components, geometry, leads, matter, packs, power, reactor, sun
from .solver import GRAVITY, Network, islands, mix_step, together

PSI = 6894.757
GPM = 6.30902e-5
GALLON = 3.785411784e-3

ELECTRIC = {'GENERATOR', 'BATTERY', 'CABLE', 'SWITCH', 'LOAD', 'RESISTOR', 'CAPACITOR', 'INDUCTOR',
            'DIODE', 'LED', 'FUSE', 'RELAY', 'MOTOR', 'SOLAR', 'CONVERTER', 'INVERTER', 'RECTIFIER', 'PWM',
            'SENSOR', 'POTENTIOMETER', 'TRANSISTOR', 'BUZZER', 'MCU', 'CELL'}
FLUID = {'SUPPLY', 'TANK', 'PIPE', 'PUMP', 'VALVE', 'DRAIN'}
TUBES = {'CABLE', 'PIPE'}
AXIAL = {'PUMP', 'RESISTOR', 'CAPACITOR', 'INDUCTOR', 'DIODE', 'LED', 'FUSE', 'RELAY', 'CONVERTER',
         'INVERTER', 'RECTIFIER', 'PWM', 'SENSOR', 'POTENTIOMETER', 'TRANSISTOR', 'CELL'}      # their In and Out follow the Direction setting
TWO_SIDED = AXIAL | {'VALVE', 'SWITCH'}
RETURNS = {'RESISTOR', 'CAPACITOR', 'INDUCTOR', 'LED', 'CELL'}     # with a free Out side, they lead back
LOOSE = RETURNS | {'TRANSISTOR', 'SENSOR', 'POTENTIOMETER'}   # work with nothing on their Out side
COILED = {'RELAY', 'TRANSISTOR'}     # have a third side that steers them
LINKED = {'CONVERTER', 'INVERTER', 'RECTIFIER', 'PWM'}      # take power on one side, give it on the other
RATED = {'RESISTOR', 'CAPACITOR', 'SOLAR', 'CONVERTER', 'INVERTER', 'MOTOR'}
AXES = {'+X': (1, 0, 0), '-X': (-1, 0, 0), '+Y': (0, 1, 0),
        '-Y': (0, -1, 0), '+Z': (0, 0, 1), '-Z': (0, 0, -1)}
RESISTIVITY = {'COPPER': 1.7241e-8, 'ALUMINIUM': 2.8264e-8, 'GOLD': 2.44e-8, 'SILVER': 1.59e-8,
               'IRON': 9.7e-8, 'STEEL': 1.43e-7}       # ohm m at 20 C. Wire of copper has the IACS standard, wire of aluminium 61% of that
ROUGHNESS = {'PLASTIC': 1.5e-6, 'COPPER': 1.5e-6, 'STEEL': 4.5e-5, 'IRON': 2.6e-4,
             'CONCRETE': 1e-3}
LIQUIDS = {'WATER': (998.0, 1.0e-3), 'SEAWATER': (1025.0, 1.07e-3), 'GLYCOL': (1070.0, 5.0e-3),
           'OIL': (870.0, 0.05), 'HONEY': (1420.0, 10.0)}
COLUMNS = ('pot', 'flow', 'watts', 'loss', 'fill', 'store', 'speed', 'across', 'hertz', 'state', 'coil', 'ripple',
           'warmth', 'push', 'light', 'azimuth', 'elevation', 'entry', 'exit')
HALF = 1 - math.sqrt(0.5)       # share of a step that each half of it is solved over
PUSH_EVERY = 10     # frames between two looks at where a charging battery ends up
STATE = ('charge', 'amps', 'turn', 'heat', 'blown', 'pulled', 'want', 'limit', 'load', 'supply')
KEPT = STATE + ('energy', 'volume', 'speed', 'alive', 'seen', 'aim', 'chop', 'now')      # carried from one frame to the next


def brews(obj):
    """Whether a tank has something in it that makes it worth watching on its own."""
    s = obj.flow_part
    return s.role == 'TANK' and bool(len(s.contents) or len(s.sources) or warm_or_shut(obj))


def warm_or_shut(obj):
    s = obj.flow_part
    return s.role in {'TANK', 'SUPPLY'} and (abs(s.celsius - reactor.ROOM) > 0.01 or s.sealed)


class Part:
    """One mesh in one network. A powered pump appears in both networks."""

    def __init__(self, obj, domain, shape):
        self.obj, self.domain, self.shape = obj, domain, shape
        self.role = obj.flow_part.role
        self.pushed = None      # the frame of that
        self.light = None       # (frame, sun.Light) of a panel that uses the lamps of the scene
        self.front = 0.0, 0.0, 1.0      # where a panel looks
        self.push = 0.0         # volts that a charging battery climbs to once it is full
        self.bench = False      # on a breadboard, where every part has its own way back
        self.returns = False    # whether it has a leg for that
        self.chop = None        # ohms that stand for a transistor that pulses, or None
        self.spots = []         # places where other parts connect
        self.carried = False    # a motor behind a PWM switch
        self.nodes = []
        self.segments = []      # tubes: (branch, node a, node b, start, end)
        self.laid = None        # what a cable or another plain part adds to a network, and what that depends on
        self.through, self.splits, self.search = False, False, None
        self.supply, self.sign, self.smooth = 0.0, 1.0, 0.0
        self.coil, self.share, self.held = None, 0.0, None      # of a PWM switch, and in its pulses
        self.kinds = [None]     # 'AC', 'DC' or None for each electric side
        self.hertz, self.off = 0.0, False
        # What a component remembers from one step to the next
        self.charge = self.amps = self.turn = self.heat = 0.0
        self.humming, self.hummers = None, []       # the rectifier whose bare humps feed it, and the other way round
        self.top = 0.0          # the most that one of the first three has been, slowly forgotten
        self.blown = self.pulled = False
        self.want, self.limit, self.load = 0.0, math.inf, 1e9
        self.wider = 1.0        # times thicker than its mesh, only in a draft
        self.back = 0           # node that the current goes back through
        self.main = None        # branch that carries what the part makes or uses

    def spot(self, point, end='AUTO'):
        self.spots.append(dict(point=np.array(point), node=None, branch=None, sign=1, end=end))
        return len(self.spots) - 1


def parts_in(scene):
    return [o for o in scene.objects if o.type == 'MESH' and o.flow_part.role != 'NONE']


def network_parts(scene):
    """The parts that connect by touching, without those on the breadboard."""
    return [o for o in parts_in(scene) if not o.flow_bench.kind]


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


def valve_loss(share):
    """The loss coefficient K of a gate valve that is open by this share, from measured values as in the handbooks."""
    share = min(max(share, 1e-3), 1.0)
    if share < 0.125:       # a slit, whose loss goes on growing as measured between 1/4 and 1/8
        return 98.0 * (0.125 / share) ** 2.5
    return math.exp(np.interp(share, (0.125, 0.25, 0.5, 0.75, 1.0), np.log((98.0, 17.0, 2.1, 0.26, 0.15))))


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
    for pair in ties(objs):     # an end that is tied to a part counts, even where the walls just miss
        if pair <= touch and pair not in cuts:
            links.setdefault(pair, dict.fromkeys(pair, 'AUTO'))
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


def ties(objs):
    """Pairs of names of the tubes and the parts that their ends follow."""
    if not objs or not bpy.context.scene.flow_net.follow:
        return set()
    names = {o.name for o in objs}
    return {frozenset((o.name, tie.part.name)) for o in objs if o.flow_part.role in TUBES
            for tie in (o.flow_part.tie_a, o.flow_part.tie_b) if tie.part and tie.part.name in names - {o.name}}


def sides_of(role, points, centre, turn, axis, half=0.0):
    """0 (In), 1 (Out) or 2 (a relay's coil) for every contact of a two-sided part, by where it is."""
    points = np.array(points).reshape(-1, 3)
    if role in AXIAL:
        way = np.array((turn @ Vector(AXES[axis])).normalized())
    elif len(points) > 1:
        way = np.linalg.svd(points - points.mean(axis=0))[2][0]
        way = way * np.sign(way[np.argmax(np.abs(way))])
    else:
        way = np.array((1.0, 0, 0))
    middle = centre if role in AXIAL or len(points) < 2 else points.mean(axis=0)
    along = (points - middle) @ way
    sides = (along > 0).astype(int)
    if role in COILED and len(along):      # its coil is in the middle
        sides[np.abs(along) < 0.3 * half] = power.COIL
    if role in RETURNS and len(sides) and sides.all():
        sides[:] = 0                        # with one side in use, that is the In side
    return sides


def half_length(shape, turn, axis):
    way = np.array((turn @ Vector(AXES[axis])).normalized())
    return float(np.abs((shape.verts - shape.centre) @ way).max())


def touching(scene):
    """[(object, object, end, end)] for every pair of parts whose meshes touch."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    objs = [o for o in network_parts(scene) if o.data.polygons]
    shapes = {o: geometry.shape_of(o, depsgraph) for o in objs}
    reach, pairs, points = scene.flow_net.touch_distance, [], {o: [] for o in objs}
    held = ties(objs)
    for i, a in enumerate(objs):
        for b in objs[i + 1:]:
            if set(domains(a)) & set(domains(b)):
                spots = geometry.contacts(shapes[a], shapes[b], reach)
                if not spots and frozenset((a.name, b.name)) in held:
                    spots = [geometry.nearest_spot(shapes[a], shapes[b])]
                for spot in spots:
                    pairs.append((a, b, len(points[a]), len(points[b])))
                    points[a].append(spot)
                    points[b].append(spot)
    ends = {}
    for obj in objs:
        role = obj.flow_part.role
        ends[obj] = ['AUTO'] * len(points[obj])
        if role in TWO_SIDED and points[obj]:
            turn, axis = obj.matrix_world.to_3x3(), obj.flow_part.axis
            ends[obj] = [('IN', 'OUT', 'COIL')[k] for k in sides_of(
                role, points[obj], shapes[obj].centre, turn, axis,
                half_length(shapes[obj], turn, axis))]
        if role == 'PUMP':      # its power can come in anywhere
            for a, b, i, j in pairs:
                if obj in (a, b) and (b if obj == a else a).flow_part.role in ELECTRIC:
                    ends[obj][i if obj == a else j] = 'AUTO'
    return list({(a, b): (a, b, ends[a][i], ends[b][j]) for a, b, i, j in pairs}.values())


def _whole(work):
    """Run something that pauses to its end, and give what it returns."""
    while True:
        try:
            next(work)
        except StopIteration as end:
            return end.value


class Circuit:
    """Electric parts that lead to each other."""

    def __init__(self):
        self.parts, self.joints, self.ties = [], [], []
        self.joined = None      # what the joints add to a network, and what that depends on
        self.within = None      # (first node, first branch, all nodes, all branches) in the network of all circuits


class Simulation:
    count = 0

    def __init__(self, context, draft=None):
        """draft: a fix.Fix to try out. The scene itself stays as it is."""
        Simulation.count += 1
        self.serial = Simulation.count
        self.scene = scene = context.scene
        self.net = net = scene.flow_net
        self.notes = []
        self.conc = None        # mixture of every cell, once the first step has made them
        self.number = None      # the frame that is worked out, while it is
        self.instant = None     # seconds into a cycle, while the oscilloscope traces waves
        self.phase = None       # seconds into the pulses of PWM switches, while those are looked at
        self.pulses = []        # (share of the time, network, potentials, flows) of each pulse part
        self.warm = {}          # what steers the transistors in each part of a pulse
        self.hard = frozenset()     # the rectifiers that needed the slower, surer search
        self.only = None        # the circuit that is worked on, while that is one alone
        self._circuits = None
        self.calm = frozenset()     # the parts without pulses, while others have some
        self.unit = scene.unit_settings.scale_length or 1.0
        if net.liquid == 'CUSTOM':
            self.rho, self.mu = net.density, net.viscosity
        else:
            self.rho, self.mu = LIQUIDS[net.liquid]
        self.weight = self.rho * GRAVITY
        objs = parts_in(scene)
        if len(objs) < 2 and not any(o.flow_bench.kind == 'CONTROLLER' or brews(o) for o in objs):      # a board runs by itself too
            raise ValueError("Give at least two meshes a part type first")
        depsgraph = context.evaluated_depsgraph_get()
        shapes = {o.name: geometry.shape_of(o, depsgraph) for o in objs}
        self.parts = {d: {o.name: Part(o, d, shapes[o.name]) for o in objs if d in domains(o)}
                      for d in ('ELECTRIC', 'FLUID')}
        self.joints = {'ELECTRIC': [], 'FLUID': []}
        self.ties = []
        for a, b, pa, pb, ea, eb in find_joints([o for o in objs if not o.flow_bench.kind], shapes, net):
            for d in set(domains(a)) & set(domains(b)):
                one, two = self.parts[d][a.name], self.parts[d][b.name]
                self.joints[d].append((one, one.spot(pa, ea), two, two.spot(pb, eb)))
        found = bench.items(scene)
        if found:
            bench.wire_up(self, found)
        alone = any(p.role == 'MCU' for p in self.parts['ELECTRIC'].values())
        if not any(self.joints.values()) and not alone and not any(brews(o) for o in objs):
            raise ValueError("No parts connect. Move them until they touch, or link them")
        if draft:
            draft.change(self)
        self.watchers = [o for o in objs if o.flow_part.role == 'SENSOR' and o.flow_part.sensor_type in components.WATCHERS]
        self.sees = {}          # what each of those sees: {name: (share of its range, value)}
        for d in self.parts:
            for part in self.parts[d].values():
                if not part.spots and part.role != 'MCU' and not brews(part.obj):
                    self.notes.append(f"{part.obj.name} is not connected to anything")
                self._measure(part)
        if draft:
            draft.rewire(self)
        self._look()
        for obj in self.watchers:
            if leads.watched(self, obj) is None:
                self.notes.append(f"{obj.name} has nothing to watch. " + ("Choose a tank" if leads.SUITS[obj.flow_part.sensor_type] == ('TANK',)
                                                                         else "Choose a pipe") + " in its settings")
        self._kinds()
        self.heaters = self._find_heaters()
        self.electrodes = [reactor.Cell(p, self._baths(p)) for p in self.parts['ELECTRIC'].values() if p.role == 'CELL']
        for part in self.parts['ELECTRIC'].values():
            part.cell = next((c for c in self.electrodes if c.part is part), None)
        self._chemistry()

    def _kinds(self):
        """Tell direct from alternating current, and note the parts that get the wrong one."""
        electric = self.parts['ELECTRIC']
        self.kinds = found = power.Kinds(
            {n: (p.role, p.obj.flow_part) for n, p in electric.items()},
            [(a.obj.name, a.spots[i].get('side', 0), b.obj.name, b.spots[j].get('side', 0))
             for a, i, b, j in self.joints['ELECTRIC']])
        self.notes += [(check.SERIOUS if name in found.off else "") + f"{name} {text}"
                       for name, text in found.notes]
        for name, part in electric.items():
            part.kinds = [found.kind(name, side) for side in range(3)]
            part.hertz = found.hertz(name) or found.hertz(name, power.OUT)
            part.off = name in found.off
            part.splits = name in found.splits
        for part in electric.values():
            if part.role == 'PWM':
                part.coil = self._coil(part)
            elif part.role == 'MOTOR':      # whether a diode keeps its current going between pulses
                part.carried = not part.bench and any(p.role == 'PWM' for p in self.reach(part.obj.name, power.IN, PASSING))
        # Whatever holds up the output of a rectifier between two peaks
        for name, part in electric.items():
            if part.splits:
                s, group = part.obj.flow_part, found.group(name, power.OUT)
                part.smooth = s.smoothing * 1e-6 if part.role == 'RECTIFIER' else 0.0
                for other, p in electric.items():
                    if found.group(other) == group and not p.off:
                        if p.role == 'BATTERY':
                            part.smooth = math.inf
                        elif p.role == 'CAPACITOR' and not p.through:
                            part.smooth += p.rating.farads
                # Without that, what is hot by its current gets more than the average tells
                for other, p in electric.items() if not part.smooth else ():
                    if p.role in {'RESISTOR', 'LOAD'} and not p.through and not p.off and found.group(other) == group:
                        p.humming = part
                        part.hummers.append(p)
            if part.role in {'CONVERTER', 'INVERTER'}:
                part.floor = self._floor(part, found, electric)
                # A battery takes whatever comes, so then a shortage is nothing special.
                group = found.group(name, power.OUT)
                part.charging = any(p.role == 'BATTERY' and found.group(n) == group
                                    for n, p in electric.items())

    def _look(self, head=None, q=None):
        if self.watchers:
            leads.look(self, head, q)

    @property
    def pulsed(self):
        """Whether a board gives pulses now, which any transistor may follow."""
        return any(p.role == 'MCU' and bench.pulses(p) for p in self._electric())

    def _sensed(self, s):
        return self.sees.get(s.id_data.name, (0.0,))[0]

    @property
    def passing(self):
        return PASSING

    def reach(self, name, side, through):
        """The electric parts that a side leads to, passing on only through some roles."""
        near = {}
        for a, i, b, j in self.joints['ELECTRIC']:
            one = a.obj.name, a.spots[i].get('side', 0)
            two = b.obj.name, b.spots[j].get('side', 0)
            near.setdefault(one, []).append(two)
            near.setdefault(two, []).append(one)
        parts, seen, todo = self.parts['ELECTRIC'], set(), [(name, side)]
        while todo:
            spot = todo.pop()
            if spot in seen:
                continue
            seen.add(spot)
            todo += near.get(spot, ())
            part = parts[spot[0]]
            if part.role in through and part.role in TWO_SIDED and spot[1] < 2:
                todo.append((spot[0], 1 - spot[1]))
        return [parts[n] for n in dict.fromkeys(n for n, _side in seen) if n != name]

    def _coil(self, part):
        """Henries that keep the current of a PWM switch going between its pulses, or None.

        A motor's own winding does so too. Behind a capacitor a coil makes no difference.
        """
        near = self.reach(part.obj.name, power.OUT, PASSING)
        if any(p.role == 'BATTERY' or p.role == 'CAPACITOR' and not p.through for p in near):
            return None
        if any(p.role == 'MOTOR' for p in near):
            return math.inf
        coils = [p.obj.flow_part.millihenries / 1000 for p in near if p.role == 'INDUCTOR']
        return 1 / sum(1 / h for h in coils) if coils else None

    @staticmethod
    def _floor(part, found, electric):
        """Input volts that a converter won't pull its source below."""
        s = part.obj.flow_part
        if s.min_volts:
            return s.min_volts
        near, panels = [0.0], []
        group = found.group(part.obj.name)
        for name, p in electric.items():
            t = p.obj.flow_part
            if p.role == 'SOLAR' and found.group(name) == group:
                panels.append(t.panel_volts)
            elif p.role in {'GENERATOR', 'BATTERY'} and found.group(name) == group:
                near.append(t.volts)
            elif p.role == 'CONVERTER' and found.group(name, power.OUT) == group:
                near.append(t.out_volts)
            elif p.splits and found.group(name, power.OUT) == group:
                full = p.role == 'RECTIFIER' and t.rectifier_type == 'FULL'
                near += [(1.0 if full else 0.5) * (o.obj.flow_part.volts if o.role == 'GENERATOR'
                                                   else o.obj.flow_part.ac_volts)
                         for n, o in electric.items()
                         if o.role == 'GENERATOR' and found.group(n) == found.group(name)
                         or o.role == 'INVERTER' and found.group(n, power.OUT) == found.group(name)]
        # A panel gives the most just at its best voltage, so stay there.
        return 0.8 * max(near) if max(near) else 0.98 * min(panels, default=0.0)

    # ---- fixed facts about each part

    def _measure(self, part):
        s, u, shape = part.obj.flow_part, self.unit, part.shape
        for spot in part.spots if part.bench else ():
            spot['side'] = spot['end']
        if part.bench and part.role == 'CABLE':
            bench.measure_wire(part, u)
        elif part.role in TUBES:
            part.path, dia = geometry.tube(shape)
            part.mesh_radius = dia / 2
            hold, flow, conduct = (x * u * part.wider for x in geometry.bore(shape))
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
                if not part.bench and min(t, 1 - t) * total < 1.5 * dia:     # what meets the last bit of a tube meets its end
                    t = round(t)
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
        elif part.bench and part.role in TWO_SIDED:
            part.through = True
        elif part.role in TWO_SIDED:
            sides = sides_of(part.role, [p['point'] for p in part.spots], shape.centre,
                             part.obj.matrix_world.to_3x3(), s.axis,
                             half_length(shape, part.obj.matrix_world.to_3x3(), s.axis))
            for spot, side in zip(part.spots, sides):
                spot['side'] = int(side) if spot['end'] == 'AUTO' else power.SIDES[spot['end']]
            sides = {p['side'] for p in part.spots}
            if part.role in RETURNS and sides == {1}:     # one side in use is the In side
                for spot in part.spots:
                    spot['side'] = 0
            part.through = sides >= {0, 1}
            if (part.domain == 'FLUID' or part.role != 'PUMP') and part.role not in LOOSE:
                if not part.through:
                    self.notes.append(f"{part.obj.name} needs a connection on both sides"
                                      + (" of its flow direction" if part.role == 'PUMP' else ""))
            if part.role == 'TRANSISTOR' and 2 not in sides:
                self.notes.append(f"{part.obj.name} has nothing on its {'gate' if part.obj.flow_part.transistor_type == 'MOSFET' else 'base'}, so it never conducts")
            if part.role == 'RELAY' and 2 not in sides:
                self.notes.append(f"{part.obj.name} has nothing on its coil, so it never switches")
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
        if part.role in RATED:
            part.rating = components.Rating(s, part.role, shape, u)
            if part.role == 'SOLAR':
                part.front = components.front(shape)
            self.notes += part.rating.notes
            part.charge = s.start_volts if part.role == 'CAPACITOR' else 0.0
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
            self._engine_mix()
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
        if self.net.chem_library and (any(map(matter.find, names)) or any(k in matter.ONES for k in names) or self.electrodes
                                      or self.heaters or any(warm_or_shut(p.obj) for p in users)
                                      or any(o.flow_part.sensor_type in components.CHEMICAL for o in self.watchers)):
            self.engine = reactor.Reactor(self, users, rules)
            self._engine_mix()
            return
        self.mix = chemistry.Mix(names, rules)

    def _engine_mix(self):
        self.mix = chemistry.Mix(self.engine.names, [])
        self.mix.mass = np.array(self.engine.mass, float)

    @property
    def reacts(self):
        """The engine of the chemistry library, or None."""
        return self.engine if getattr(self.engine, 'core', False) else None

    def shows(self, domain):
        """Whether there is something to see of a network. A lone vessel counts."""
        return bool(self.parts[domain]) and (bool(self.joints[domain]) or domain == 'FLUID' and any(
            brews(p.obj) for p in self.parts[domain].values()))

    def _bath(self, part, chosen):
        """The tank that a part sits in: the chosen one, the one around it, or None."""
        tanks = {n: p for n, p in self.parts['FLUID'].items() if p.role == 'TANK'}
        if chosen:
            return tanks.get(chosen.name)
        x = np.array(part.shape.centre, float)
        inside = [p for p in tanks.values() if np.all(x > p.shape.low) and np.all(x < p.shape.high)]
        return min(inside, key=lambda p: p.capacity, default=None)

    def _find_heaters(self):
        """[(part that gives off heat, tank)]."""
        rows = [(p, self._bath(p, p.obj.flow_part.heats)) for p in self.parts['ELECTRIC'].values()
                if p.role in {'LOAD', 'RESISTOR'} and not p.bench]
        return [(p, tank) for p, tank in rows if tank]

    def _baths(self, part):
        """The tanks of the two electrodes. With one, both are in there."""
        s = part.obj.flow_part
        one = self._bath(part, s.watch)
        if one is None:
            near = [p for p in self.parts['FLUID'].values() if p.role == 'TANK']
            one = min(near, key=lambda p: float(np.linalg.norm(p.shape.centre - part.shape.centre)), default=None)
        if one is None:
            self.notes.append(f"{part.obj.name} needs a tank to stand in. Choose one in its settings")
        two = self.parts['FLUID'].get(s.watch_other.name) if s.watch_other else None
        return one, two if two is not None and two.role == 'TANK' else one

    def _gas(self, part):
        """Pa above the room's pressure on top of a tank, and how much that rises for each m3 of water."""
        reacts, s = self.reacts, part.obj.flow_part
        if not reacts or not s.sealed or self.conc is None:
            return s.gas_psi * PSI, 0.0
        now = reacts.pressure(part)
        return now - reactor.ATM, now / max(part.capacity - part.volume, 0.002 * part.capacity)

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

    def _join(self, network, circuit):
        """Connect the electric parts that touch. Nothing of it changes from one network to the next unless nodes come or go."""
        ohms, first = self.net.contact_ohms, network.count()
        if circuit.joined is None:
            circuit.joined = [spot for one, i, two, j in circuit.joints for spot in (one.spots[i], two.spots[j])], None, None
        spots, key, flat = circuit.joined
        now = [ohms, first, *[spot['node'] for spot in spots]]
        if key != now:
            flat = [x for a, b in zip(now[2::2], now[3::2]) for x in network.row(a, b, a=ohms)]
            for k, spot in enumerate(spots):
                spot['branch'], spot['sign'] = first + k // 2, -1 if k % 2 else 1
            circuit.joined = spots, now, flat
        network.flat += flat

    @property
    def circuits(self):
        """The electric parts in groups that have nothing to do with each other, apart from the ground."""
        parts, joints = self.parts['ELECTRIC'], self.joints['ELECTRIC']
        key = id(joints), len(joints), len(parts), len(self.ties)
        if self._circuits is None or self._circuits[0] != key:
            up = {name: name for name in parts}

            def root(name):
                while up[name] != name:
                    up[name] = name = up[up[name]]
                return name
            for one, _i, two, _j in joints:
                up[root(two.obj.name)] = root(one.obj.name)
            for part in parts.values():
                for other in part.hummers:
                    up[root(other.obj.name)] = root(part.obj.name)
            found = {}
            for name, part in parts.items():
                found.setdefault(root(name), Circuit()).parts.append(part)
            for joint in joints:
                found[root(joint[0].obj.name)].joints.append(joint)
            for tie in self.ties:
                found[root(tie[0].obj.name)].ties.append(tie)
            self._circuits = key, [*found.values()]
        return self._circuits[1]

    def _electric(self):
        """The electric parts that are worked on: those of one circuit, or all of them."""
        return self.parts['ELECTRIC'].values() if self.only is None else self.only.parts

    def _build(self, domain, dt):
        """The network of a domain, or only that of the circuit that is worked on."""
        self.domain = domain
        only = self.only if domain == 'ELECTRIC' else None
        network = Network(domain, self.rho, self.mu, only and only.within)
        ground = network.node(0.0)
        if domain == 'FLUID':
            self._lay(network, domain, ground, self.parts[domain].values(), dt)
            for one, i, two, j in self.joints[domain]:
                self._joint_branch(network, one, i, two, j, dt)
            return network
        self.grounds = set()        # the parts with a leg that leads back to the source
        for circuit in (self.circuits if only is None else (only,)):
            circuit.within = network.size(), network.count()
            self._lay(network, domain, ground, circuit.parts, dt)
            bench.tie(network, ground, circuit.ties)
            self._join(network, circuit)
        if only is None:
            for circuit in self.circuits:
                circuit.within = *circuit.within, network.size(), network.count()
        else:
            only.within = network.within
        if self.instant is None:
            for part in self._electric():
                if 'AC' in part.kinds:
                    for k, node in enumerate(part.nodes):
                        if part.kinds[0 if part.role in TUBES else k] == 'AC':
                            network.alternating.add(node)
        return network

    def _lay(self, network, domain, ground, parts, dt):
        """Add the nodes and branches of some parts to a network."""
        last = None
        for part in parts:
            if domain == 'ELECTRIC':
                self._ground(network, last)
                last = None
            role = part.role
            if role == 'CABLE':         # most of what there is, and always the same as long as what comes before it is
                key, laid = (network.size(), network.count(), part.ohms, part.stops), part.laid
                if laid is None or laid[0] != key:
                    first, many = key[0], len(part.stops or [0.5])
                    nodes, steps = [*range(first, first + many)], [*zip(part.stops, part.stops[1:])]
                    flat = [x for k, (p, q) in enumerate(steps) for x in network.row(first + k, first + k + 1, a=part.ohms * (q - p))]
                    laid = part.laid = key, nodes, [(key[1] + k, first + k, first + k + 1, p, q) for k, (p, q) in enumerate(steps)], flat, [None] * many
                    for spot in part.spots:
                        spot['node'] = nodes[spot['stop']]
                _key, part.nodes, part.segments, flat, free = laid
                part.main = None
                network.flat += flat
                network.fixed += free
                continue
            if domain == 'ELECTRIC':
                # Many others stay the same too, all through a frame
                key = None
                if role in PLAIN or part.off or role == 'MCU':
                    key = self.lit, self.number, network.size(), network.count(), self.instant is None, self.phase is None, \
                        bench.stand(part, self.phase) if role == 'MCU' else part.blown
                    if part.laid and part.laid[0] == key:
                        network.flat += part.laid[1]
                        network.fixed += part.laid[2]
                        if part.laid[3]:
                            self.grounds.add(part.obj.name)
                        continue
                last = part, network.count(), len(network.fixed), key
            s = part.obj.flow_part
            part.segments, part.main = [], None
            if role in TUBES:
                part.nodes = [network.node() for _ in (part.stops or [0.5])]
                for k, (p, q) in enumerate(zip(part.stops, part.stops[1:])):
                    share = q - p
                    b = network.branch(
                        part.nodes[k], part.nodes[k + 1],
                        b=s.fittings * share * self.rho / 2 / part.section ** 2,
                        pipe=(part.length * share, part.dia, ROUGHNESS[s.pipe_wall]))
                    part.segments.append((b, part.nodes[k], part.nodes[k + 1], p, q))
                for spot in part.spots:
                    spot['node'] = part.nodes[spot['stop']]
                continue
            two = role in TWO_SIDED and (domain == 'FLUID' or role != 'PUMP')
            sides = 3 if role in COILED else 2 if two and (part.through or role not in RETURNS) \
                else 1
            part.nodes = [network.node() for _ in range(sides)]
            if part.returns:
                part.back = network.node()
            for spot in part.spots if role != 'MCU' else ():
                spot['node'] = part.back if spot.get('side') == bench.BACK else part.nodes[spot['side'] if sides > 1 else 0]
            here, back = part.nodes[0], part.back
            z = float(part.shape.centre[2]) * self.unit * self.weight
            if domain == 'ELECTRIC':
                if role == 'MCU':
                    bench.build(network, part, self.phase)
                elif part.off:
                    part.main = [network.branch(n, back, a=1e9) for n in part.nodes][0]
                elif role == 'GENERATOR':
                    self._source(network, part, here, s.volts, s.max_amps if s.running else 0.0,
                                 s.inner_ohms, s.power_type == 'AC', s.wave_shape)
                elif role == 'BATTERY':
                    lim = part.limits
                    room = lim.room(part.energy)
                    left = part.energy / lim.drain(lim.amps_out)
                    part.main = network.branch(
                        back, here, a=lim.ohms, offset=-s.volts,
                        most=min(lim.amps_out, left / s.volts / dt),
                        least=-min(lim.amps_in, room / s.volts / dt))
                    network.branch(here, back, a=BLEED)     # so its volts are certain when it takes no more
                elif role == 'SWITCH':
                    part.main = network.branch(here, part.nodes[1],
                                               a=1e-4 if s.closed else 1e9)
                elif role in COMPONENTS:
                    COMPONENTS[role](self, network, part, s, back, dt)
                else:           # a load, or the motor of a pump
                    on = s.running
                    watts = self.pump_watts(part) if role == 'PUMP' else s.watts
                    part.main = network.branch(here, back,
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
                k = valve_loss(open_)
                shut = 0.0 if open_ < 1e-3 else np.inf
                part.main = network.branch(here, part.nodes[1], a=1e2, most=shut, least=-shut,
                                           b=k * self.rho / 2 / (math.pi * size ** 2 / 4) ** 2)
            elif role == 'TANK':
                gas, stiff = self._gas(part)
                stored = network.node(self.weight * self._surface(part) + gas)
                rim = network.node(self.weight * part.high + gas)
                part.main = network.branch(here, stored, a=dt * (self.weight / part.footprint + stiff))
                part.spill = network.branch(here, rim, a=1e3, least=0)
        if domain == 'ELECTRIC':
            self._ground(network, last)

    def _ground(self, network, last):
        """Note whether the part that was just built has a branch to ground."""
        if last is None:
            return
        part, first, nodes, key = last
        leads = network.leads_to(0, first)
        if leads:
            self.grounds.add(part.obj.name)
        if key:
            part.laid = key, network.since(first), network.fixed[nodes:], leads

    # ---- electric components

    def _source(self, network, part, here, volts, most, ohms, swings, shape='SINE'):
        """A voltage behind a resistance. Alternating ones are given as RMS values."""
        ground, least = part.back, 0.0
        if swings and self.instant is not None:
            volts *= components.wave(shape, self.instant * part.hertz)
            most *= math.sqrt(2)
            least = -most
        part.main = network.branch(ground, here, a=ohms, offset=-volts, most=most, least=least)

    def _swings(self, part, side=0):
        """Whether a side is worked out as a complex RMS value, not step by step."""
        return part.kinds[side] == 'AC' and self.instant is None

    def _resistor(self, network, part, s, ground, _dt):
        part.main = network.branch(part.nodes[0], part.nodes[1] if part.through else ground,
                                   a=s.resistance)

    def _capacitor(self, network, part, s, ground, dt):
        ends, c = (part.nodes[0], part.nodes[1] if part.through else ground), part.rating.farads
        if self._swings(part):
            part.main = network.branch(*ends, a=ESR, z=1 / (2j * math.pi * part.hertz * c))
        else:       # implicit, so any step length stays stable
            part.main = network.branch(*ends, a=ESR + dt / c, offset=part.charge)

    def _inductor(self, network, part, s, ground, dt):
        ends, h = (part.nodes[0], part.nodes[1] if part.through else ground), s.millihenries / 1000
        if self._swings(part):
            part.main = network.branch(*ends, a=s.coil_ohms, z=2j * math.pi * part.hertz * h)
        else:
            part.main = network.branch(*ends, a=s.coil_ohms + h / dt, offset=-h / dt * part.amps)

    def _diode(self, network, part, s, ground, dt):
        if part.splits:
            self._rectifier(network, part, s, ground, dt)
        else:
            part.main = network.branch(part.nodes[0], part.nodes[1], a=DIODE_OHMS, least=0,
                                       offset=components.diode_drop(s))

    def _led(self, network, part, s, ground, _dt):
        volts = components.LEDS[s.led_color][1] * s.led_count
        part.main = network.branch(part.nodes[0], part.nodes[1] if part.through else ground,
                                   a=0.1 * volts / s.led_amps, offset=0.9 * volts, least=0)

    def _fuse(self, network, part, s, _ground, _dt):
        part.main = network.branch(part.nodes[0], part.nodes[1],
                                   a=1e9 if part.blown else 0.1 / s.fuse_amps)

    def _relay(self, network, part, s, ground, _dt):
        closed = part.pulled != (s.relay_rest == 'CLOSED')
        part.main = network.branch(part.nodes[0], part.nodes[1], a=1e-3 if closed else 1e9)
        part.coil = network.branch(part.nodes[2], ground, a=s.coil_volts ** 2 / s.coil_watts)

    def _motor(self, network, part, s, ground, dt):
        """Copper resistance plus a voltage that grows with speed. turn is 1 at full load."""
        here, share = part.nodes[0], s.efficiency / 100
        full = part.rating.watts / share / s.volts      # amps at full load
        part.ohms, part.full = (1 - share) * s.volts / full, full
        if not s.running:
            part.main = network.branch(here, ground, a=1e9)
        elif self.phase is not None and part.carried:        # the winding keeps the current going
            part.main = network.branch(here, ground, a=1e6, offset=-1e6 * part.held)
        elif self.instant is not None or self.phase is not None:      # the speed hardly changes within a few cycles
            back = share * s.volts * part.turn
            if s.motor_type == 'AC':        # its own voltage swings along with the supply
                part.main = network.branch(here, ground, a=part.load)
            else:
                part.main = network.branch(here, ground, a=part.ohms, offset=back)
        else:
            step = dt / s.spin_up
            slow = 1 + step * s.motor_load / 100
            part.main = network.branch(here, ground, offset=share * s.volts * part.turn / slow,
                                       a=part.ohms + share * s.volts * step / full / slow)

    def _sunlight(self, part):
        """The sun.Light on a panel at the frame that is worked out now."""
        if not part.obj.flow_part.use_world:
            return sun.Light(part.obj.flow_part.sunlight / 100, part.front, ())
        if part.light is None or part.light[0] != self.lit:
            part.light = self.lit, sun.light(self.scene, getattr(part.obj, 'like', part.obj), self.lit)
        return part.light[1]

    def _light(self, part):
        """Its share of full sun, and the two angles that it comes from."""
        if part.role != 'SOLAR':
            return 0.0, 0.0, 0.0
        found = self._sunlight(part)
        x, y, z = found.way
        return found.share, math.atan2(y, x), math.asin(max(min(z, 1.0), -1.0))

    def _solar(self, network, part, s, ground, _dt):
        full, light = part.rating.watts / s.panel_volts, min(self._sunlight(part).share, 1.0)
        part.main = network.branch(ground, part.nodes[0], offset=-components.OPEN * s.panel_volts,
                                   a=(components.OPEN - 1) * s.panel_volts / full,
                                   most=full * light, least=0)

    def _converter(self, network, part, s, ground, _dt):
        part.intake = network.branch(part.nodes[0], ground, a=1e-6, offset=part.floor,
                                     most=part.want if s.running else 0.0, least=0)
        network.branch(part.nodes[0], ground, a=BLEED)
        swings = part.role == 'INVERTER'
        volts = s.ac_volts if swings else s.out_volts
        most = min(part.rating.watts / volts, part.limit) if s.running else 0.0
        self._source(network, part, part.nodes[1], volts, most, 1e-3 * volts ** 2 / part.rating.watts,
                     swings, s.wave_shape)

    @staticmethod
    def _bridge(part, s):
        """(voltage lost in the diodes, whether both halves of each cycle are used)."""
        both = part.role == 'RECTIFIER' and s.rectifier_type == 'FULL'
        return components.diode_drop(s) * (2 if both else 1), both

    def _rectifier(self, network, part, s, ground, dt):
        here, there = part.nodes[:2]
        drop, both = self._bridge(part, s)
        part.second = part.intake = None
        if not part.splits:         # direct current just passes through
            part.main = network.branch(here, there, a=DIODE_OHMS, offset=drop, least=0)
            return
        network.branch(there, ground, a=BLEED)
        if self.phase is not None and part.held is not None:    # its capacitor holds the voltage
            part.intake = network.branch(here, ground, a=part.load)
            part.main = network.branch(ground, there, a=ESR, offset=-part.held, least=0)
            part.second = network.branch(ground, there, a=1e9)
        elif self.instant is None:
            # Averages: the peak voltage sags until the next peak comes, but not below the
            # average of the bare humps.
            part.intake = network.branch(here, ground, a=part.load)
            peak, humps = math.sqrt(2) * part.supply, 2 if both else 1
            mean = max(peak * humps / math.pi - drop * humps / 2, 0)
            part.main = network.branch(ground, there, a=DIODE_OHMS, offset=-mean, least=0)
            if part.smooth:
                part.second = network.branch(
                    ground, there, a=DIODE_OHMS + 1 / (2 * humps * part.hertz * part.smooth),
                    offset=-max(peak - drop, 0), least=0)
        else:
            part.main = network.branch(here, there, a=DIODE_OHMS, offset=drop, least=0,
                                       gain=part.sign if both else 1.0)
            if part.role == 'RECTIFIER' and s.smoothing:
                part.second = network.branch(there, ground, a=ESR + dt / (s.smoothing * 1e-6),
                                             offset=part.charge)

    def _pwm(self, network, part, s, ground, _dt):
        """A switch that is on for a share of the time, and a diode that keeps a coil's current going."""
        here, there = part.nodes[:2]
        share = part.share = min(max(s.duty / 100, 0.0), 1.0) if s.running else 0.0
        drop = components.diode_drop(s)
        network.branch(there, ground, a=BLEED)
        if self.phase is not None:
            on = share >= 1 or (self.phase * s.khz * 1000 + share / 2) % 1.0 < share - 1e-9
            part.main = network.branch(here, there, a=PWM_OHMS if on else 1e9)
            part.second = network.branch(ground, there, a=DIODE_OHMS, offset=drop, least=0)
            part.intake = network.branch(here, ground, a=1e9)
        elif part.coil is None or not 0 < share < 1:
            # Current only flows during the pulses, as if through more resistance.
            more = 1e9 if share == 0 else 0.0 if share == 1 else part.load
            part.main = network.branch(here, there, a=PWM_OHMS + more)
            part.second = network.branch(ground, there, a=DIODE_OHMS, offset=drop, least=0)
            part.intake = network.branch(here, ground, a=1e9)
        else:
            # The coil's current goes on, so this side sees the average voltage of the pulses.
            volts, least = part.supply, 2 * part.coil * s.khz * 1000 * part.amps
            mean, slope = max(share * volts - (1 - share) * drop, 0.0), 0.0
            if least < share * (1 - share) * volts:     # unless it dies out before the next pulse
                # The voltage is then higher, and falls as more current flows.
                more = 1 + least / (share ** 2 * max(volts, 1e-9))
                if volts / more > mean:
                    mean, slope = volts / more, 2 * part.coil * s.khz * 1000 / (share * more) ** 2
                    part.share = mean / max(volts, 1e-9)
            part.main = network.branch(ground, there, a=PWM_OHMS + slope, least=0,
                                       offset=-mean - slope * part.amps)
            part.second = network.branch(here, there, a=1e9)
            part.intake = network.branch(here, ground, a=part.load)

    def _sensor(self, network, part, s, ground, _dt):
        """Draws a little power and holds its Out side at the volts that stand for its reading."""
        here, there = part.nodes[0], part.nodes[1] if len(part.nodes) > 1 else ground
        kind = components.SENSORS[s.sensor_type]
        volts = components.signal(s, self._sensed(s), part.supply) if part.supply >= kind.low else 0.0
        part.intake = network.branch(here, ground, a=(kind.low + kind.high) / 2 / kind.amps)
        network.branch(there, ground, a=1e5 if len(part.nodes) > 1 else 1e9)
        part.main = network.branch(here, there, a=components.SIGNAL_OHMS if volts and there != ground else 1e9,
                                   offset=max(part.supply - volts, 0.0), least=0)

    def _potentiometer(self, network, part, s, ground, _dt):
        here, there = part.nodes[0], part.nodes[1] if len(part.nodes) > 1 else ground
        share = min(max(s.position / 100, 0.0), 1.0)
        part.main = network.branch(here, there, a=max(s.resistance * (1 - share), 1.0))
        part.second = network.branch(there, ground, a=max(s.resistance * share, 1.0))

    def _transistor(self, network, part, s, ground, _dt):
        """A small current or voltage on the base sets how much may pass."""
        here, there, base = part.nodes[0], part.nodes[1] if part.through else ground, part.nodes[2]
        back = there if part.bench else ground
        if part.chop is not None and self.phase is None and self.instant is None:      # pulses, as an average
            part.coil = network.branch(base, back, a=1e7) if s.transistor_type == 'MOSFET' else \
                network.branch(base, back, a=20.0, offset=0.65, least=0)
            part.main = network.branch(here, there, a=part.chop)
        elif s.transistor_type == 'MOSFET':
            part.coil = network.branch(base, back, a=1e7)
            part.main = network.branch(here, there, a=components.channel_ohms(part.want))
        else:       # want is the current into the base
            part.coil = network.branch(base, back, a=20.0, offset=0.65, least=0)
            most = components.GAIN * part.want
            part.main = network.branch(here, there, a=0.3 if most > 1e-9 else 1e9, offset=0.05 if most > 1e-9
                                       else 0.0, most=most if most > 1e-9 else math.inf, least=0)

    def _buzzer(self, network, part, s, ground, _dt):
        part.main = network.branch(part.nodes[0], ground, a=s.volts ** 2 / s.watts, least=0)

    @staticmethod
    def _repulse(part, i, on):
        """Match the resistance that stands for a PWM switch to its pulses. Returns the change."""
        share, old = part.share, part.load
        if on <= 1e-9 or i <= 0:
            return 0.0
        rest = (old + PWM_OHMS) * i / (on - i) if on > i * (1 + 1e-9) else old / 2
        part.load = min(max(rest * (1 - share) / share, 1e-6), 1e8)
        return abs(part.load - old) / max(part.load, old)

    def _pulse(self, network, head, q, dt):
        """Solve the pulses of PWM switches around the averages that were just found.

        Capacitors and coils hardly change within a pulse, so each part of it is a network of
        its own. Together they tell the true heat and the current that the averages stand for. Pauses after each of them.
        """
        parts = [p for p in self._electric() if not p.off]
        chops = [p for p in parts if p.role == 'PWM' and 0 < p.share < 1]
        minds = [p for p in parts if p.role == 'MCU']
        pins = {p: bench.pulses(p) for p in minds}
        if not chops and not any(pins.values()):
            return []
        steered = [p for p in parts if p.role == 'TRANSISTOR'] if any(pins.values()) else []
        wants = [(p, p.want) for p in steered] + [(p, p.want, p.supply) for p in minds]
        keep = [(p, p.charge, p.amps, p.share) for p in parts]
        for p in parts:
            self._hold(p, head, q, dt)
        out, edges = [], sorted({0.0, 1.0, *(p.share for p in chops), *(x for found in pins.values() for x in found.values())})
        duties = {p: p.share for p in chops}
        try:
            for start, stop in zip(edges, edges[1:]):
                middle = (start + stop) / 2
                self.phase = 0.0
                for p, found in pins.items():
                    p.high = {label: middle < share for label, share in found.items()}
                for p in steered:
                    p.want = self.warm.get((p.obj.name, len(out)), p.want)
                for _turn in range(20 if steered else 1):
                    net = self._build('ELECTRIC', 1e-9)
                    for p in chops:         # all of them begin their pulses together
                        net.change(p.main, a=PWM_OHMS if middle < duties[p] else 1e9)
                    near = net.solve()
                    if max((self._relink(net, p, *near, False) for p in steered), default=0) < 1e-3:
                        break
                    yield
                for p in steered:
                    self.warm[p.obj.name, len(out)] = p.want
                net.pin_rows = {p: p.pin_rows for p in minds}
                out.append((stop - start, net, *near))
        finally:
            self.phase = None
            for p, want, *supply in wants:
                p.want = want
                if supply:
                    p.supply, p.high = supply[0], None
            for p, charge, amps, share in keep:     # every build numbers its branches alike
                p.charge, p.amps, p.share = charge, amps, share
        return out

    def _hold(self, part, head, q, dt):
        """Move a part to the end of a step of dt, and keep there what a pulse is too short to change."""
        if part.role == 'CAPACITOR' and not self._swings(part):
            part.charge += float(q[part.main]) * dt / part.rating.farads
        elif part.role == 'INDUCTOR' and not self._swings(part):
            part.amps = float(q[part.main])
        elif part.role == 'MOTOR':
            part.held = float(q[part.main])
        elif part.splits and part.role == 'RECTIFIER' and part.smooth:
            part.held = float(head[part.nodes[1]])

    def _hum(self, part):
        """How much hotter the humps of a bare rectifier make a resistance than their average would: the form factor, squared."""
        one = part.humming
        if one is None or self.instant is not None:
            return 1.0
        drop, both = self._bridge(one, one.obj.flow_part)
        peak = math.sqrt(2) * one.supply
        if peak <= drop * 1.001:
            return 1.0
        early = math.asin(drop / peak)      # from here to pi - early the diodes conduct
        long, high = math.pi - 2 * early, 2 * math.cos(early)
        mean = peak * high - drop * long
        square = peak ** 2 * (long + math.sin(2 * early)) / 2 - 2 * peak * drop * high + drop ** 2 * long
        return square * math.pi * (1 if both else 2) / mean ** 2

    def _power(self, network, head, q, node, branch):
        """Real power that a branch carries at a node, positive along the branch."""
        if node in network.alternating:
            return float((network.wave_head[node] * np.conj(network.wave_q[branch])).real)
        return float(head[node] * q[branch])

    def _given(self, network, part, head, q):
        """Watts and amps on the Out side of a converter, inverter or rectifier."""
        node = part.nodes[1]
        if part.back:
            head = head - head[part.back]
        if part.role == 'PWM':
            amps = float(q[part.main] + q[part.second])
            return float(head[node] * amps), amps
        amps = q[part.main] + (q[part.second] if part.role not in {'CONVERTER', 'INVERTER'}
                               and part.second is not None else 0.0)
        if part.role == 'INVERTER':
            return abs(self._power(network, head, q, node, part.main)), abs(amps)
        return float(head[node] * amps), float(amps)

    def _relink(self, network, part, head, q, hold):
        """Match what a converting part takes in to what it gives. Returns the relative change."""
        if part.role == 'MCU':
            return bench.relink(part, head, q)
        s, volts = part.obj.flow_part, float(head[part.nodes[0]] - head[part.back])
        if part.role in {'SENSOR', 'TRANSISTOR'}:
            key, now = ('supply', volts) if part.role == 'SENSOR' else \
                ('want', float(head[part.nodes[2]] - head[part.nodes[1] if part.bench else 0])
                 if s.transistor_type == 'MOSFET' else max(float(q[part.coil]), 0.0))
            old = getattr(part, key)
            change = abs(now - old) / max(abs(now), abs(old), 1e-3 if key == 'supply' or s.transistor_type == 'MOSFET'
                                          else 1e-6)
            # A transistor that steers itself would swing around the answer.
            setattr(part, key, now if change > 0.5 or key == 'supply' else (now + old) / 2)
            return change
        watts, amps = self._given(network, part, head, q)
        watts = max(watts, 0.0)
        if part.role in {'CONVERTER', 'INVERTER'}:
            taken = watts / (s.efficiency / 100)
            if not hold:
                old, part.want = part.want, taken / max(volts, part.floor, 1e-3)
                return abs(part.want - old) / max(part.want, old, 1e-6)
            short_ = q[part.intake] < part.want * (1 - 1e-4)
            if not short_ and part.limit == math.inf:
                return 0.0
            there = max(volts * q[part.intake], 0.0)
            now = max(amps, 1e-9)
            if short_ or taken < there:
                old = min(part.limit, now)
                part.limit = max(now * math.sqrt(there / max(taken, 1e-9)), 1e-9)
                return abs(part.limit - old) / max(part.limit, old, 1e-6)
            return 0.0
        if part.role == 'PWM':
            part.amps = max(amps, 0.0)
            taken = watts + (1 - part.share) * components.diode_drop(s) * part.amps + PWM_OHMS * amps ** 2
        else:
            taken = watts + self._bridge(part, s)[0] * max(amps, 0)
            for p in part.hummers:
                taken += (self._hum(p) - 1) * abs(float(q[p.main]) * float(head[p.nodes[0]] - head[p.back]))
        old, supply = part.load, part.supply
        if part.search is None:
            part.supply = volts
            part.load = 1e9 if volts < 0.01 else min(volts ** 2 / max(taken, 1e-9), 1e9)
            return abs(1 / part.load - 1 / old) / max(1 / part.load, 1 / old, 1e-6) \
                + abs(volts - supply) / max(volts, supply, 0.1)
        # Close in on the input volts at which the source gives just what the output takes.
        find = part.search
        find['draw'] = not find['draw']
        if find['draw']:        # first see what the output takes at these volts
            part.load = min(max(supply, 1e-3) ** 2 / max(taken, 1e-9), 1e9)
            return 1.0
        off = volts - supply
        find['low' if off > 0 else 'high'] = supply
        low, high = find['low'], find['high']
        if abs(off) < 1e-3 * max(volts, 0.1) or high is not None and high - low < 1e-6 * high:
            return 0.0
        find['step'] *= 4
        part.supply = supply + find['step'] if high is None else \
            max(supply - find['step'], low) if low == 0.0 and supply - find['step'] > 0 \
            else (low + high) / 2
        return 1.0

    def _links(self):
        return [p for p in self._electric() if not p.off and
                (p.role in {'CONVERTER', 'INVERTER', 'SENSOR', 'MCU'} or p.role == 'TRANSISTOR' and p.chop is None or p.splits or p.role == 'PWM' and p.coil is not None
                 and p.obj.flow_part.running and 0 < p.obj.flow_part.duty < 100)]

    def _settling_links(self, q, dt):
        """Solve the electric network until every converting part takes what it gives. Pauses between the solutions."""
        links, ok, self.pulses = self._links(), True, []
        seeks = [p for p in links if p.role in {'PWM', 'RECTIFIER', 'DIODE'}]
        chops = [p for p in self._electric() if p.role == 'PWM' and not p.off]
        minds = [p for p in links if p.role == 'MCU' and bench.pulses(p)]
        if not minds:
            for part in self._electric():
                part.chop = None
        for part in chops:
            if part.coil is None and part.load >= 1e8:
                part.load = 1.0         # a first guess
        for part in links:
            if part.role in {'CONVERTER', 'INVERTER'}:
                part.limit = math.inf
        for part in links:
            part.search = None
        for hold in (False, True):
            for turn in range(100):
                if turn == (4 if any(p.obj.name in self.hard for p in seeks) else 15):    # plain steps may swing around the answer
                    for part in seeks:
                        if part.search is None:
                            part.search = dict(low=0.0, high=None, draw=False,
                                               step=1e-4 * max(part.supply, 0.1))
                    self.hard = self.hard | {p.obj.name for p in seeks}
                network = self._build('ELECTRIC', dt)
                network.q = q
                head, q = network.solve()
                change = max((self._relink(network, p, head, q, hold and p not in seeks)
                              for p in links), default=0)
                if change < 1e-2 and (chops or minds):
                    yield
                    change = max(change, (yield from self._match(network, head, q, dt, chops, minds)))
                if change < 1e-4:
                    break
                yield
            else:
                ok = change < 0.02
            if not any(q[p.intake] < p.want * (1 - 2e-3) for p in links
                       if p.role in {'CONVERTER', 'INVERTER'}):
                break
        for part in links:
            if part.role in {'CONVERTER', 'INVERTER'} and part.limit < 1e29 and not part.charging:
                first, steps = self.starved.get(part.obj.name, (self.clock, 0))
                self.starved[part.obj.name] = first, steps + 1
        network.ok = network.ok and ok
        return head, q, network

    def _match(self, network, head, q, dt, chops, minds=()):
        """Compare the averages with the pulses that they stand for. Returns the largest change."""
        self.pulses = yield from self._pulse(network, head, q, dt)
        change = 0.0
        for part in chops:
            if part.coil is None and 0 < part.share < 1:
                on = max(float(now[part.main]) for _share, _net, _head, now in self.pulses)
                change = max(change, self._repulse(part, float(q[part.main]), on))
        parts = self._electric()
        if not minds or not any(p.role in LASTING for p in parts):
            return change       # then only the pulses themselves count
        for part in minds:
            change = max(change, bench.seek(part, head, q, self.pulses))
        for part in parts:
            if part.role == 'TRANSISTOR' and not part.off:
                change = max(change, self._chop(part, abs(float(q[part.main]))))
        return change if change > 2e-3 else 0.0

    def _chop(self, part, now):
        """The resistance that lets a transistor carry what its pulses carry on average. Returns the change."""
        flows = [abs(float(q[part.main])) for _share, _net, _head, q in self.pulses]
        top, mean = max(flows), sum(row[0] * i for row, i in zip(self.pulses, flows))
        if top - min(flows) < 1e-3 * top or top < 1e-9:
            old, part.chop = part.chop, None
            return float(old is not None)
        if part.chop is None:
            part.chop = 10.0
            return 1.0
        old, share = part.chop, mean / top
        around = old * now / (top - now) if top > now * (1 + 1e-9) else old / 2
        part.chop = min(max(around * (1 - share) / share, 1e-4), 1e8)
        return abs(part.chop - old) / max(part.chop, old)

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
        if self.reacts:
            self.conc[:] = self.reacts.plain()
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
        return int(np.clip(np.ceil(dt / shortest), 1, self.chem_steps))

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
        if self.engine and not self.reacts:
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
                if self.engine and not self.reacts:
                    now[name] = self.engine.advance(part, now[name], dt / parts)
            if self.reacts:
                self.engine.run(self.conc, now, dt / parts)
            else:
                self.conc = self.mix.react(self.conc, dt / parts)
        for part in vessels:
            part.volume = now[part.obj.name]

    # ---- time

    def begin(self, steps=None, chem_steps=None):
        """Get ready for step(), which works out one frame."""
        net, scene = self.net, self.scene
        self.steps, self.chem_steps = steps or net.substeps, chem_steps or net.chem_steps
        self.dt = net.time_scale / (scene.render.fps / scene.render.fps_base) / self.steps
        self.step_seconds = self.dt * self.steps
        self.flows = {'ELECTRIC': None, 'FLUID': None}
        self.record = {d: dict(head=[], q=[], table=[], level=[], conc=[], life=[], state=[],
                               energy=[], pins=[]) for d in self.parts}
        self.starved, self.kept = {}, None
        self.lit = self.next = self.number = net.frame_start      # the frame whose sunlight counts, and the one that is worked out
        self.first = net.frame_start        # the frame that the records begin with
        self.unsettled, self.clock = 0, 0.0
        self.pace, self.reached, self.mean = {}, None, None
        self.past = 0       # frames of earlier rounds, when playback loops and the simulation goes on
        for part in self.parts['FLUID'].values():
            part.speed = 0.0

    minds = reached = mean = None
    stands = None       # the frame that the scene stands still at, while only the simulation goes on

    def step(self, f):
        """Work out frame f, counted from 0, and move on to the state that the next one starts with."""
        _whole(self.stepping(f))

    def stepping(self, f):
        """The same with pauses, so that a window can be drawn in between. Until it has come to its end, what the parts hold is between two frames."""
        self.lit = self.net.frame_start + f if self.stands is None else self.stands
        self.number = self.net.frame_start + f
        self.next = self.lit + (self.stands is None)
        self.minds = self.minds or {}
        for step in range(self.steps):
            self.clock = ((self.past + f) * self.steps + step) * self.dt
            for d in ('ELECTRIC', 'FLUID'):
                if not self.parts[d]:
                    continue
                if d == 'ELECTRIC':
                    for part in self.parts[d].values():
                        if part.role == 'MCU':
                            if not part.seen:       # it has just been switched on, so look around first
                                bench.decide(part, self.clock)
                                head, _q, _net = yield from self._apart(self._settling_links, self.flows[d], self.dt)
                                bench.remember(part, head)
                            bench.decide(part, self.clock)
                            if step == 0:
                                self.minds.setdefault(part.obj.name, []).append(bench.mind(part))
                head, q, network = yield from (self._apart(self._along, self.flows[d], self.dt) if d == 'ELECTRIC' else self._settle(d, self.flows[d], self.dt))
                yield
                if d == 'FLUID' and self.conc is None:
                    self.node_count = len(network.fixed)
                    self._cells()
                    if self.kept:
                        self._refill(self.kept)
                self.unsettled += not network.ok
                self.flows[d] = q
                if step == 0:
                    self._save(d, network, head, q, self.dt)
                self._advance(d, network, head, q, self.dt)
                if d == 'FLUID':
                    self._look(head, q)

    def run(self, progress=lambda f: None):
        net, scene = self.net, self.scene
        keyed = any(o.animation_data and (o.animation_data.action or o.animation_data.drivers)
                    for o in parts_in(scene))
        odd = sun.needs_reading(scene)      # they only tell where they are when the timeline gets there
        keyed |= bool(odd)
        home = scene.frame_current
        self.begin()
        try:
            for f in range(net.frames):
                if keyed:
                    scene.frame_set(net.frame_start + f)
                    if odd:
                        sun.look_again()
                self.step(f)
                progress((f + 1) / net.frames)
        finally:
            if keyed:
                scene.frame_set(home)
        for rec in self.record.values():
            for key in rec:
                rec[key] = np.array(rec[key])
        if self.unsettled > 0.01 * net.frames * self.steps:
            self.notes.append(f"{self.unsettled} of {net.frames * self.steps * 2} steps did not fully "
                              "settle, so treat those numbers with care")
        self.notes += self.late_notes()

    def late_notes(self):
        """Warnings that follow from the whole run so far."""
        notes = self.engine.alerts() if self.engine else []
        for name, (when, steps) in self.starved.items():
            if steps < 0.1 * self.steps * self.net.frames:
                continue        # a passing dip, such as when everything starts up
            notes.append(f"{name} gets too little power from its In side {self.since(self._frame(when))}, "
                         "so its output sags")
        return notes + self._check_ratings()

    # ---- the state between two frames

    def state(self):
        """Everything that carries over to the next frame, by the names of the parts."""
        out = {}
        for d, parts in self.parts.items():
            for name, part in parts.items():
                keep = {key: getattr(part, key) for key in KEPT if hasattr(part, key)}
                if d == 'FLUID' and self.conc is not None and part.role != 'SUPPLY':
                    keep['conc'] = self.conc[self.cells_of(part)]
                    keep['still'] = dict(getattr(part, 'still', None) or {})
                if hasattr(getattr(part, 'brain', None), 'state'):
                    keep['brain'] = part.brain.state()
                out[d, name] = part.role, keep
        return dict(parts=out, sim=self.serial, flows=dict(self.flows), chemicals=list(self.mix.names),
                    starved=dict(self.starved), hard=self.hard, lit=self.next, sees=dict(self.sees),
                    seen=dict(getattr(self.engine, 'seen', None) or {}))

    def adopt(self, state, fresh=()):
        """Go on from a state. Parts that are new, or named in fresh, keep their own start."""
        self.starved, self.hard, self.lit = dict(state['starved']), state['hard'], state['lit']
        self.next = self.lit
        for part in self.parts['ELECTRIC'].values():
            if part.role != 'CABLE':
                part.laid = None        # the same frame may come again with other settings
        if hasattr(self.engine, 'seen'):
            self.engine.seen = dict(state['seen'])
        self.kept = {**state, 'fresh': set(fresh)}
        for (d, name), (role, keep) in state['parts'].items():
            part = self.parts[d].get(name)
            if part is None or part.role != role or name in fresh:
                continue
            for key in KEPT:
                if key in keep and hasattr(part, key):
                    setattr(part, key, keep[key])
            if keep.get('brain') is not None and hasattr(part.brain, 'adopt'):
                part.brain.adopt(keep['brain'])
            if role == 'TANK':
                part.volume = min(part.volume, part.capacity)
            elif role == 'BATTERY':
                part.energy = min(part.energy, part.limits.wh * 3600)
        if state['sim'] == self.serial:     # otherwise the wiring may differ
            self.flows = dict(state['flows'])
        self.sees.update({name: row for name, row in state['sees'].items() if name in self.sees})
        self._look()
        if self.conc is not None:
            self._refill(self.kept)

    def _refill(self, state):
        """Put the chemicals of a state back into the tanks and pipes."""
        self.kept = None
        have = {name: k for k, name in enumerate(state['chemicals'])}
        pairs = [(k, have[n]) for k, n in enumerate(self.mix.names) if n in have]
        if not pairs:
            return
        new, old = (list(x) for x in zip(*pairs))
        for (d, name), (role, keep) in state['parts'].items():
            part = self.parts[d].get(name)
            if 'conc' not in keep or part is None or part.role != role or name in state['fresh']:
                continue
            cells, rows = self.cells_of(part), keep['conc']
            if len(rows) != len(cells):     # a pipe that was cut into other pieces
                rows = rows[np.linspace(0, len(rows) - 1, len(cells)).round().astype(int)]
            self.conc[np.ix_(cells, new)] = rows[:, old]
            if hasattr(part, 'still'):
                part.still = {**part.still, **keep['still']}

    def _settle(self, domain, q, dt):
        """Solve one network, repeating while the vessels' outflow limits shift."""
        if domain == 'ELECTRIC':
            return (yield from self._settling_links(q, dt))
        self._set_limits(q, dt, 1.0)
        for turn in range(30):
            network = self._build(domain, dt)
            network.q = q
            head, q = network.solve()
            if self._set_limits(q, dt, 0.6 if turn else 0.9) < 2e-3:
                break
            yield
        else:
            network.ok = False
        return head, q, network

    def _apart(self, follow, q, dt):
        """Work out each circuit by itself, with time steps as long as it can take, and put the results together.

        follow: what works out one. Together, a single restless circuit would make all of them go through its steps again."""
        if len(self.circuits) < 2:
            self.calm = frozenset()
            return (yield from follow(q, dt))
        if self.circuits[0].within is None:
            self._build('ELECTRIC', dt)     # tells where each of them has its numbers
        found, grounds, reached, means = [], set(), {}, []
        try:
            for circuit in self.circuits:
                self.only, self.reached, self.mean = circuit, None, None
                head, now, network = yield from follow(q, dt)
                found.append((network, head, now, self.pulses))
                grounds |= self.grounds
                reached.update(self.reached or {})
                means.append(self.mean)
                yield
        finally:
            self.only = self.reached = self.mean = None
        self.grounds = grounds
        network, head, q = together([row[:3] for row in found])
        if any(means):
            self.reached = reached
            self.mean = tuple(sum(one[k] if one else row[2] ** (k + 1) for one, row in zip(means, found)) for k in (0, 1))
        self.pulses, self.calm = [], frozenset()
        if any(row[3] for row in found):
            self.calm = frozenset(p for c, row in zip(self.circuits, found) if not row[3] for p in c.parts)
            self._overlay(found)
        return head, q, network

    def _overlay(self, found):
        """The pulses of several circuits, each with edges of its own, as one list for all of them."""
        ends = []
        for _net, _head, _q, pulses in found:
            ends.append(np.cumsum([row[0] for row in pulses]))
        edges = np.unique(np.concatenate(([0.0, 1.0], *ends)).round(12))
        for start, stop in zip(edges, edges[1:]):
            middle, rows, pins = (start + stop) / 2, [], {}
            for (net, head, q, pulses), own in zip(found, ends):
                if pulses:
                    _share, net, head, q = pulses[min(int(np.searchsorted(own, middle)), len(pulses) - 1)]
                    pins.update(net.pin_rows)
                rows.append((net, head, q))
            net, head, q = together(rows)
            net.pin_rows = pins
            self.pulses.append((float(stop - start), net, head, q))

    def _lasting(self):
        """What carries over from one moment to the next: (part, name of its value)."""
        key = {'CAPACITOR': 'charge', 'INDUCTOR': 'amps', 'MOTOR': 'turn'}
        return [(p, key[p.role]) for p in self._electric()
                if p.role in key and not p.off and not (p.role != 'MOTOR' and self._swings(p)) and not (p.role == 'MOTOR' and not p.obj.flow_part.running)]

    def _ends(self, lasting, q, dt):
        """Those values at the end of a step that was just solved."""
        out = []
        for part, key in lasting:
            amps, now = float(q[part.main]), getattr(part, key)
            if key == 'charge':
                now += amps * dt / part.rating.farads
            elif key == 'amps':
                now = amps
            else:
                s = part.obj.flow_part
                step = dt / s.spin_up
                now = max((now + step * amps / part.full) / (1 + step * s.motor_load / 100), 0.0)
            out.append(now)
        return np.array(out)

    def _along(self, q, dt):
        """The electric network from one moment to the next.

        Where capacitors, coils or motors are on their way to somewhere else, the step is split as finely as that takes
        (method of Alexander, 1977: second order, and it never swings on its own). At rest it is one plain step.
        """
        self.reached = self.mean = None
        head, now, network = yield from self._settle('ELECTRIC', q, dt)
        lasting = self._lasting()
        if not lasting:
            return head, now, network
        first = np.array([getattr(p, key) for p, key in lasting], float)
        goal = self._ends(lasting, now, dt)
        for (part, _key), a, b in zip(lasting, first, goal):
            part.top = max(part.top * 0.998, abs(a), abs(b))
        size = np.array([max(p.top, 1e-6) for p, _key in lasting])
        if (np.abs(goal - first) / size).max() < 2e-3:
            return head, now, network

        def put(values):
            for (part, key), value in zip(lasting, values):
                setattr(part, key, max(float(value), 0.0) if key == 'turn' else float(value))

        counted, gone, x, flow = dict(self.starved), 0.0, first, now
        plain, square = 0.0, 0.0        # sums of the flows and of their squares, over time
        h, least, ok = min(self.pace.get(self.only, 1.0), 1.0), 1 / 64, network.ok
        while gone < 1 - 1e-9:
            h = min(h, 1 - gone)
            put(x)
            head, one, network = yield from self._settle('ELECTRIC', flow, HALF * h * dt)
            yield
            there = self._ends(lasting, one, HALF * h * dt)
            put(x + (1 - HALF) / HALF * (there - x))
            head, two, network = yield from self._settle('ELECTRIC', one, HALF * h * dt)
            yield
            end = self._ends(lasting, two, HALF * h * dt)
            off = (np.abs(end - x - (there - x) / HALF) / size).max()
            if off > 0.02:
                if h > least:
                    h = max(h / (4 if off > 0.3 else 2), least)
                    continue
                put(x)          # faster than can be followed, so go straight to where it ends up
                head, two, network = yield from self._settle('ELECTRIC', flow, h * dt)
                one, end = two, self._ends(lasting, two, h * dt)
            gone, x, flow, ok = gone + h, end, two, ok and network.ok
            plain = plain + h * ((1 - HALF) * one + HALF * two)
            square = square + h * ((1 - HALF) * one ** 2 + HALF * two ** 2)
            self.pace[self.only] = h
            if off < 0.005:
                h *= 2
        self.starved = counted
        network.ok = ok
        put(first)
        self.reached, self.mean = {p: v for (p, _key), v in zip(lasting, x)}, (plain, square)
        return head, two, network

    @staticmethod
    def _battery_flow(part, amps):
        """Watts out of the store (below 0 while charging) and watts wasted in it."""
        lim = part.limits
        watts = amps * lim.volts
        if amps < 0:
            return watts, -watts * (1 - lim.efficiency)
        return watts, watts * (lim.drain(amps) - 1)

    def _advance(self, domain, network, head, q, dt):
        if domain == 'ELECTRIC':
            for part in self._electric():
                s = part.obj.flow_part
                if part.role == 'BATTERY':
                    out, wasted = self._battery_flow(part, q[part.main] if self.mean is None else self.mean[0][part.main])
                    part.energy = float(np.clip(part.energy - (out + wasted) * dt, 0,
                                                part.limits.wh * 3600))
                elif part.role == 'PUMP':
                    pump = self.parts['FLUID'][part.obj.name]
                    share = head[part.nodes[0]] / s.volts if s.running else 0
                    pump.speed = float(np.clip(share, 0, 1))
                    if pump.speed < 0.02:
                        pump.speed = 0.0
                elif (part.role in COMPONENTS or part.role == 'MCU') and not part.off:
                    self._remember(part, s, network, head, q, dt)
            self._warm(network, head, q)
            self.reached = self.mean = None
            return
        before = {}
        for name, part in self.parts[domain].items():
            if part.role == 'TANK':
                before[name] = part.volume
                # Over days, what seeps back over the rim would fill a tank.
                part.volume = float(np.clip(part.volume + (q[part.main] + network.seep[part.spill]) * dt, 0, part.capacity))
        self._carry(q, before, dt)

    def _warm(self, network, head, q):
        """Tell the chemistry what heaters and electrodes do until the next step."""
        reacts = self.reacts
        if not reacts:
            return
        if self.only is None or self.only is self.circuits[0]:
            reacts.watts = {}
        for part, tank in self.heaters:
            if self.only is not None and part not in self.only.parts:
                continue
            watts = 0.0
            if not part.off and part.main is not None:
                across = head[part.nodes[0]] - (head[part.nodes[1]] if part.through else head[part.back])
                watts = float(across * q[part.main]) * self._hum(part)
                if part.nodes[0] in network.alternating:
                    row = network.wave_head[part.nodes[0]] - (network.wave_head[part.nodes[1]] if part.through else 0)
                    watts = float((row * np.conj(network.wave_q[part.main])).real)
            reacts.watts[tank.obj.name] = reacts.watts.get(tank.obj.name, 0.0) + max(watts, 0.0)
        for cell in self.electrodes:
            part = cell.part
            if self.only is not None and part not in self.only.parts:
                continue
            on = not part.off and part.main is not None and cell.tanks[0] is not None
            cell.amps = float(q[part.main] - q[part.second]) if on else 0.0
            cell.volts = float(head[part.nodes[0]] - (head[part.nodes[1]] if part.through else head[part.back])) if on else 0.0
            if on:
                cell.judge(reacts)

    def _cell(self, network, part, s, ground, _dt):
        """Electrodes let current through above the volts that their reaction needs, and give it below their own."""
        ends, cell = (part.nodes[0], part.nodes[1] if part.through else ground), part.cell
        if cell is None or cell.tanks[0] is None or not self.reacts or min(t.volume for t in cell.tanks) < 5e-5:
            part.main, part.second = (network.branch(*ends, a=1e9) for _ in range(2))
            return
        if self.conc is not None and (cell.runs is None or self.instant is None and self.phase is None) and cell.stamp != self.clock:
            cell.stamp = self.clock
            cell.look(self.reacts)
        part.main = network.branch(*ends, a=cell.ohms, offset=cell.forward, least=0)
        part.second = network.branch(*ends[::-1], a=cell.ohms, offset=-cell.back, least=0)

    def _remember(self, part, s, network, head, q, dt):
        """Carry a component's own state on to the next step."""
        role, amps = part.role, float(q[part.main])
        if self.reached and part in self.reached:
            setattr(part, {'CAPACITOR': 'charge', 'INDUCTOR': 'amps', 'MOTOR': 'turn'}[role], float(self.reached[part]))
        elif role == 'CAPACITOR' and not self._swings(part):
            part.charge += amps * dt / part.rating.farads
        elif role == 'INDUCTOR' and not self._swings(part):
            part.amps = amps
        elif role in {'SENSOR', 'TRANSISTOR'}:
            if self.instant is not None or self.phase is not None and (part.bench or self.pulsed):       # else they were matched while solving
                self._relink(network, part, head, q, False)
        elif self.instant is not None or self.phase is not None:
            if self.phase is None and part.splits and role == 'RECTIFIER' and s.smoothing:
                part.charge += float(q[part.second]) * dt / (s.smoothing * 1e-6)
        elif role == 'FUSE' and not part.blown:
            goal = sum(share * float(now[part.main]) ** 2 for share, _n, _h, now in self.pulses if part not in self.calm) \
                or (amps ** 2 if self.mean is None else float(self.mean[1][part.main]))     # pulses heat more than their average
            goal /= s.fuse_amps ** 2
            part.heat = goal + (part.heat - goal) * math.exp(
                -dt / components.FUSES[s.fuse_speed][1])
            if part.heat >= components.MELT:
                part.blown = True
                self.notes.append(f"{check.SERIOUS}{part.obj.name} blew {self._moment()}, "
                                  f"with {batteries.short(abs(amps))} A through it")
        elif role == 'MCU':
            bench.remember(part, head)
        elif role == 'RELAY':
            volts = (head[part.nodes[2]] - head[part.back]) / s.coil_volts
            part.pulled = bool(volts > (components.DROP if part.pulled else components.PULL))
        elif role == 'RESISTOR':
            # Its temperature goes toward what gets rid of the heat that comes in.
            pulses = [abs(at[part.nodes[0]] - at[part.nodes[1] if part.through else part.back]) * abs(now[part.main]) * share
                      for share, _n, at, now in self.pulses if part not in self.calm]
            watts = sum(pulses) if pulses else abs(self._watts_across(network, part, head, q))
            goal = components.warmth(watts / part.rating.watts)
            part.heat = goal + (part.heat - goal) * math.exp(-dt / components.WARMING)
        elif role == 'MOTOR':
            step = dt / s.spin_up
            push = amps / part.full if s.running else 0.0
            part.turn = max((part.turn + step * push) / (1 + step * s.motor_load / 100), 0.0)

    def _watts_across(self, network, part, head, q):
        """Watts that a part with two ends turns into heat."""
        if part.nodes[0] in network.alternating:
            return part.obj.flow_part.resistance * float(q[part.main]) ** 2
        there = part.nodes[1] if part.through else part.back
        return float((head[part.nodes[0]] - head[there]) * q[part.main]) * self._hum(part)

    def _moment(self, clock=None):
        """'at frame 40', or the time where the timeline stands still."""
        clock = self.clock if clock is None else clock
        return f"at frame {self._frame(clock)}" if self.stands is None else f"{clock:.3g} s into the run"

    def since(self, frame):
        """'from frame 40', or from when on where the timeline stands still."""
        if self.stands is None:
            return f"from frame {frame}"
        return f"from {(frame - self.net.frame_start) * self.step_seconds:.3g} s on"

    def _frame(self, clock=None):
        clock = self.clock if clock is None else clock
        return self.net.frame_start + int(clock / self.step_seconds + 1e-6) - self.past

    def _component_row(self, part, network, head, q):
        """(volts, amps, watts, watts lost, share, store) of a component."""
        s, role, b = part.obj.flow_part, part.role, part.main
        volts, amps = head[part.nodes[0]], abs(q[b])
        if part.through:
            if part.nodes[0] in network.alternating and part.nodes[1] in network.alternating:
                volts = abs(network.wave_head[part.nodes[0]] - network.wave_head[part.nodes[1]])
            else:
                volts = head[part.nodes[0]] - head[part.nodes[1]]
        watts = self._power(network, head, q, part.nodes[0], b)
        if role == 'CAPACITOR':
            store = part.rating.farads * volts ** 2 / 2
            return volts, amps, 0.0 if part.kinds[0] == 'AC' else float(volts * q[b]), amps ** 2 * ESR, min(abs(volts) / s.rated_volts, 1.0), store
        if role == 'INDUCTOR':
            return volts, amps, 0.0, amps ** 2 * s.coil_ohms, 0.0, \
                s.millihenries / 1000 * amps ** 2 / 2
        if role == 'MOTOR':
            return volts, amps, watts, amps ** 2 * part.ohms, part.turn, 0.0
        if role == 'SENSOR':
            volts, amps = head[part.nodes[0]], abs(q[part.intake]) + amps
            return volts, amps, volts * amps, volts * amps, components.reading(s, self._sensed(s)), 0.0
        if role == 'POTENTIOMETER':
            volts, below = head[part.nodes[0]], abs(q[part.second])
            there = head[part.nodes[1]] if len(part.nodes) > 1 else 0.0
            return volts, amps, volts * amps, (volts - there) * amps + there * below, s.position / 100, 0.0
        if role == 'CELL':          # below 0 while it gives power
            amps = float(q[b] - q[part.second])
            return volts, abs(amps), volts * amps, amps ** 2 * (part.cell.ohms if part.cell else 0.0), 0.0, 0.0
        if role == 'BUZZER':
            loud = min(max(volts / s.volts, 0.0), 1.0)
            return volts, amps, watts, watts, loud if loud > 0.5 else 0.0, 0.0
        if role == 'SOLAR':
            return volts, amps, watts * (-1 if watts < 0 else 1), 0.0, min(self._sunlight(part).share, 1.0), 0.0
        if role in LINKED and (role != 'RECTIFIER' or part.splits) or part.splits:
            volts = head[part.nodes[0]]
            if part.intake is None or self.instant is not None and role == 'RECTIFIER':     # at one moment
                amps = q[b] - (q[part.second] if part.second is not None else 0.0)
                watts = head[part.nodes[1]] * amps
                return volts, abs(amps), max(watts, 0.0), max((abs(volts) - head[part.nodes[1]]) * abs(q[b]), 0.0), 0.0, 0.0
            watts, amps = self._given(network, part, head, q)
            taken = self._power(network, head, q, part.nodes[0], part.intake)
            if role == 'PWM':
                taken += self._power(network, head, q, part.nodes[0], part.main) if part.coil is None \
                    or self.phase is not None else 0.0
            return volts, abs(amps), max(watts, 0.0), max(taken - watts, 0.0), 0.0, 0.0
        lost = volts * amps * (self._hum(part) if role == 'RESISTOR' else 1.0)
        if role == 'TRANSISTOR':    # with the current into its base as what it holds
            return volts, amps, lost, lost, 0.0, abs(q[part.coil])
        return volts, amps, lost, lost, 0.0, 0.0

    @staticmethod
    def _way(part, q):
        """1 where the current or liquid goes along a tube as it was drawn, -1 against that, 0 where nothing moves."""
        most = max((q[x[0]] for x in part.segments), key=abs, default=0.0)
        return float(np.sign(most)) if abs(most) > (1e-7 if part.role == 'CABLE' else 1e-9) else 0.0

    def _row(self, domain, part, network, head, q, loss):
        """The values of a part, in the order of COLUMNS, and its level."""
        s, role = part.obj.flow_part, part.role
        joined = sum(abs(q[p['branch']]) for p in part.spots if p['branch'] is not None)
        amount = abs(q[part.main]) if part.main is not None else 0.0
        across = state = coil = 0.0
        warmth = part.heat if role == 'RESISTOR' else 0.0
        whole = head
        if part.back:
            head = head - head[part.back]
        through = max((abs(q[x[0]]) for x in part.segments), default=0.0) \
            if role in TUBES else amount if len(part.nodes) > 1 or part.bench else (joined + amount) / 2
        pot = max(head[n] for n in part.nodes)
        entry = leave = pot
        if domain == 'ELECTRIC' and role not in TUBES and len(part.nodes) > 1:
            entry, leave = whole[part.nodes[0]], whole[part.nodes[1]]
        fill = store = speed = watts = level = 0.0
        lost = sum(loss[x[0]] for x in part.segments)
        if domain == 'ELECTRIC':
            across = pot
            if part.off:
                pass
            elif role == 'CABLE':
                state = self._way(part, q)
            elif role == 'MCU':
                board = part.rails[part.board.rail]
                pot = across = head[board]
                through = abs(q[part.usb]) + (abs(q[part.regulator]) if part.regulator is not None else 0.0)
                watts, state = head[part.rails['V5']] * through, part.alive
            elif role in COMPONENTS:
                across, through, watts, lost, fill, store = \
                    self._component_row(part, network, head, q)
                speed = part.turn
                state = float({'FUSE': part.blown, 'RELAY': part.pulled, 'TRANSISTOR': through > 1e-6}.get(role, 0))
                if role in COILED:
                    coil = head[part.nodes[2]]
                if len(part.nodes) > 1 and (role in LINKED | {'SENSOR', 'POTENTIOMETER'} or part.splits):
                    pot = head[part.nodes[1]]
            elif role in {'GENERATOR', 'BATTERY'}:
                watts = pot * q[part.main]
                lost = q[part.main] ** 2 * s.inner_ohms
            elif role in {'LOAD', 'PUMP'}:
                watts = pot * q[part.main] * self._hum(part)
            elif role == 'SWITCH':
                lost = loss[part.main]
            if part.kinds[0] == 'AC' and role in {'GENERATOR', 'LOAD', 'PUMP'} and not part.off:
                watts = self._power(network, head, q, part.nodes[0], part.main)
            if role == 'BATTERY':
                store = part.energy / 3600
                fill = level = store / part.limits.wh
                # Includes the voltage that collapses at the current limit.
                lost = 0.0 if part.off else q[part.main] * (s.volts - pot) \
                    + self._battery_flow(part, q[part.main])[1]
        else:
            z = float(part.shape.centre[2]) * self.unit
            if role == 'PIPE':
                speed = through / part.hold
                store, fill = part.hold * part.length, 1.0
                state = self._way(part, q)
                z = min((float(p['point'][2]) for p in part.spots),
                        default=float(part.shape.centre[2])) * self.unit
            elif role == 'PUMP':
                watts = q[part.main] * (head[part.nodes[1]] - head[part.nodes[0]])
            elif role == 'TANK':
                z = part.low
                store, fill = part.volume, part.volume / part.capacity
                level = self._surface(part)
                pot = self.weight * level + self._gas(part)[0]
            elif role in {'VALVE', 'DRAIN'}:
                lost = loss[part.main]
            pot -= self.weight * z
        return (pot, through, watts, lost, fill, store, speed, across, part.hertz, state, coil, 0.0,
                warmth, part.push, *self._light(part), entry, leave), level

    def pulse_hertz(self):
        """The slowest pulses that there are now, or 0."""
        parts = self.parts['ELECTRIC'].values()
        return min((beat[0] for beat in map(bench.beat, parts) if beat), default=0.0)

    def _ripples(self, head, q):
        """{capacitor or rectifier: volts from the lowest to the highest point of its ripple}."""
        parts, out, beats = self.parts['ELECTRIC'], {}, []
        chops = [p for p in parts.values() if p.role == 'PWM' and not p.off and 0 < p.share < 1]
        if self.pulses:         # pulses of another circuit in the scene don't count
            net = self.pulses[0][1]
            island = islands(net.i, net.j, np.array([f is not None for f in net.fixed]))
            for p in parts.values():
                beat = bench.beat(p)
                if beat:
                    nodes = [p.pin_rows[label][0] for label in bench.pulses(p) if label in p.pin_rows] if p.role == 'MCU' else p.nodes
                    beats.append((beat[0], {int(island[n]) for n in nodes}))
        for name, part in parts.items():
            if part.off:
                continue
            if part.role == 'CAPACITOR' and not part.through and part.kinds[0] != 'AC' and self.pulses:
                hertz = min((rate for rate, where in beats if int(island[part.nodes[0]]) in where), default=0.0)
                if not hertz:
                    continue
                moved = sum(share * abs(float(now[part.main])) for share, _n, _h, now in self.pulses) / 2
                bank, swing = part.rating.farads, 0.0
                for p in self.reach(name, power.IN, WIRES):
                    if p.role == 'CAPACITOR' and not p.through:
                        bank += p.rating.farads
                    elif p.role == 'INDUCTOR' and p.through:     # its current goes up and down in a triangle
                        swing += sum(share * abs(float(at[p.nodes[0]] - at[p.nodes[1]] - p.obj.flow_part.coil_ohms
                                                       * now[p.main]))
                                     for share, _n, at, now in self.pulses) / 2 \
                            / (hertz * p.obj.flow_part.millihenries / 1000)
                out[name] = moved / (hertz * part.rating.farads) + swing / (8 * hertz * bank)
            if part.splits and 0 < part.smooth < math.inf:
                volts = float(head[part.nodes[1]])
                amps = abs(self._given(None, part, head, q)[1])
                gap = 1 / (part.hertz * (2 if self._bridge(part, part.obj.flow_part)[1] else 1))
                peak, sag = max(math.sqrt(2) * part.supply, volts, 1e-6), 0.0
                for _ in range(20):     # it sags until the next peak has come close enough
                    early = math.acos(1 - min(sag / peak, 1)) / (2 * math.pi * part.hertz)
                    sag = amps * (gap - early) / part.smooth
                out[name] = max(out.get(name, 0.0), sag)
                group = self.kinds.group(name, power.OUT)
                for other, p in parts.items():
                    if p.role == 'CAPACITOR' and not p.through and self.kinds.group(other) == group \
                            and p in self.reach(name, power.OUT, WIRES):
                        out[other] = out.get(other, 0.0) + sag
        return out

    def _pushes(self, q, dt):
        """Find the volts that a battery ends up at when it goes on charging.

        A big one holds the voltage down until it is full, so a supply that is too strong would not show before.
        """
        parts = self.parts['ELECTRIC'].values()
        for part in parts:
            if part.role != 'BATTERY':
                continue
            if part.off or q[part.main] > -1e-6 * part.limits.amps_out:
                part.push = 0.0
            elif not part.push or self.number % PUSH_EVERY == 0 and part.pushed != self.number:
                part.pushed = self.number
                keep = [(p, p.charge, p.amps, p.share) for p in parts]
                if len(self.circuits) > 1:
                    self.only, grounds = next(c for c in self.circuits if part in c.parts), self.grounds
                try:
                    net = self._build('ELECTRIC', dt)
                finally:
                    if self.only is not None:
                        self.only, self.grounds = None, grounds
                net.change(part.main, most=0.0, least=0.0)
                net.q = np.array(q)
                net.q[part.main] = 0.0
                head = net.solve()[0]
                if not net.ok:
                    net.q = None
                    head = net.solve()[0]
                part.push = max(float(head[part.nodes[0]] - (head[part.back] if part.back else 0.0)), 1e-9)
                for p, charge, amps, share in keep:
                    p.charge, p.amps, p.share = charge, amps, share

    def _save(self, domain, network, head, q, dt):
        rec, parts = self.record[domain], list(self.parts[domain].values())
        if domain == 'ELECTRIC':
            self._pushes(q, dt)
        loss = q * network.friction(q)
        rows, levels = zip(*(self._row(domain, p, network, head, q, loss) for p in parts))
        if domain == 'ELECTRIC':
            if self.pulses:         # the average of true values, as heat follows the pulses
                plain, rows, self.phase = rows, 0.0, 0.0
                for share, net, at, now in self.pulses:
                    heat = now * net.friction(now)
                    rows = rows + share * np.array([self._row(domain, p, net, at, now, heat)[0] for p in parts])
                self.phase = None
                mean = sum(row[0] * row[3] for row in self.pulses)
                for k, part in enumerate(parts) if self.calm else ():
                    if part in self.calm:
                        rows[k] = plain[k]
                for k, part in enumerate(parts):       # between the pulses only rounding is left, which has no direction
                    if part.role in TUBES and part not in self.calm:
                        rows[k, COLUMNS.index('state')] = self._way(part, mean)
                if any(p.role == 'MCU' for p in parts):         # the flow that shows follows them too
                    head, q = (sum(row[0] * row[k] for row in self.pulses) for k in (2, 3))
            rec['pins'].append(self._pins(head, q, network))
            ripples = self._ripples(head, q)
            if ripples:
                rows = np.array(rows)
                for k, part in enumerate(parts):
                    rows[k, COLUMNS.index('ripple')] = ripples.get(part.obj.name, 0.0)
        rec['head'].append(head.copy())
        rec['q'].append(q.copy())
        rec['table'].append(rows)
        rec['level'].append(levels)
        if domain == 'ELECTRIC':
            rec['state'].append([[float(min(getattr(p, key), 1e30)) for key in STATE]
                                 for p in self.parts[domain].values()])
            rec['energy'].append([getattr(p, 'energy', 0.0) for p in self.parts[domain].values()])
        if domain == 'FLUID' and self.engine:
            rec['life'].append(self.engine.report(self.parts[domain].values()))
        if domain == 'FLUID':
            rec['conc'].append(self.conc.copy())

    def _pins(self, head, q, network):
        """(volts to ground, amps into the part, the most amps within a pulse, source resistance) of every leg on the breadboard."""
        rows = []
        if self.legs():
            ohms = network.facing(head, q, [p.main for p in self.parts['ELECTRIC'].values() if p.role == 'CAPACITOR' and p.main is not None])
        for part, leg, spots in self.legs():
            spots = [k for k in spots if part.spots[k].get('branch') is not None] or spots[:1]
            if part.spots[spots[0]].get('branch') is None:
                rows.append((0.0, 0.0, 0.0, np.inf))
                continue

            def into(flow, part=part, spots=spots):
                return -sum(part.spots[k]['sign'] * float(flow[part.spots[k]['branch']]) for k in spots)
            most = max((abs(into(row[3])) for row in self.pulses), default=abs(into(q)))
            node = part.spots[spots[0]]['node']
            rows.append((float(head[node]), into(q), most, ohms[node]))
        return np.array(rows).reshape(-1, 4)

    def legs(self):
        """[(part, number of the leg, its spots)] of what is plugged in on the breadboard and connected."""
        out = []
        for part in self.parts['ELECTRIC'].values():
            if part.bench:
                found = {}
                for k, spot in enumerate(part.spots):
                    if 'leg' in spot:
                        found.setdefault(spot['leg'], []).append(k)
                out += [(part, leg, spots) for leg, spots in sorted(found.items())]
        return out

    def cells_of(self, part):
        """Transport cells that belong to a fluid part."""
        rows = [c for k in range(len(part.segments)) for c in self.pipe_cells[(part.obj.name, k)]]
        return rows or list(part.nodes)

    def _check_ratings(self):
        tables = {d: np.array(self.record[d]['table']) for d in self.parts}
        return check.inspect(self, {d: t for d, t in tables.items() if len(t)}, COLUMNS)


ESR = 1e-3              # ohms inside a capacitor
BLEED = 1e6             # ohms that empty a side that nothing feeds, as in real converters
DIODE_OHMS = 0.01       # on top of the fixed drop
PWM_OHMS = 5e-3         # of the transistor in a PWM switch while it is on
WIRES = {'CABLE', 'SWITCH', 'FUSE', 'RELAY'}
PASSING = WIRES | {'RESISTOR'}
PLAIN = {'RESISTOR', 'LOAD', 'LED', 'SWITCH', 'FUSE', 'POTENTIOMETER', 'BUZZER', 'SOLAR'}      # their place in a network depends on nothing that is worked out, but for a blown fuse
LASTING = {'CAPACITOR', 'INDUCTOR', 'MOTOR', 'RELAY', 'BATTERY'}      # what has a memory needs true averages
COMPONENTS = {
    'RESISTOR': Simulation._resistor, 'CAPACITOR': Simulation._capacitor,
    'INDUCTOR': Simulation._inductor, 'DIODE': Simulation._diode, 'LED': Simulation._led,
    'FUSE': Simulation._fuse, 'RELAY': Simulation._relay, 'MOTOR': Simulation._motor,
    'SOLAR': Simulation._solar, 'CONVERTER': Simulation._converter,
    'INVERTER': Simulation._converter, 'RECTIFIER': Simulation._rectifier,
    'PWM': Simulation._pwm, 'SENSOR': Simulation._sensor, 'POTENTIOMETER': Simulation._potentiometer, 'CELL': Simulation._cell,
    'TRANSISTOR': Simulation._transistor, 'BUZZER': Simulation._buzzer}
