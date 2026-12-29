# SPDX-License-Identifier: GPL-3.0-or-later
"""The Sim node editor: one node per part, wires as connections.

The parts stay on their meshes (`obj.flow_part`), so files, the sidebar and the
calculation do not depend on the nodes. The tree is kept equal to them:

- `push` writes the wires into the parts right after the user edits the tree.
- `pull` adds, replaces and wires nodes after something changed outside the tree.

Meshes that touch connect on their own. The tree remembers which pairs touch, so that
removing such a wire can be stored as a cut and drawing it again takes the cut away.
"""
import json
import time

import bpy
import numpy as np
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, FloatVectorProperty, PointerProperty, StringProperty
from mathutils import Euler, Vector

from . import check, grow, model, power
from .pace import timed

TREE = 'FlowNodeTree'
COLORS = {'ELECTRIC': (1.0, 0.72, 0.18, 1.0), 'FLUID': (0.25, 0.6, 1.0, 1.0)}
ALTERNATING = (0.78, 0.42, 1.0, 1.0)      # wires with alternating current
TINTS = {'ELECTRIC': (0.33, 0.26, 0.12), 'FLUID': (0.13, 0.25, 0.37)}
MARKS = {1: (0.42, 0.33, 0.02), 2: (0.5, 0.06, 0.05)}      # nodes that the circuit check found
WIDTH, ROW = 200, 60
SOURCES = {'GENERATOR', 'SUPPLY', 'SOLAR'}
# These have a fixed In and Out side, so their wires always run from the left to the right.
DIRECTED = {'PUMP', 'DIODE', 'LED', 'RELAY', 'CONVERTER', 'INVERTER', 'RECTIFIER', 'PWM', 'SENSOR',
            'POTENTIOMETER', 'TRANSISTOR', 'CELL'}
EITHER = {'VALVE', 'SWITCH', 'RESISTOR', 'INDUCTOR', 'FUSE', 'CAPACITOR'}
# With nothing behind them, the other leg of these leads back to the source.
ENDS = model.RETURNS | {'LOAD', 'MOTOR', 'BUZZER'}
SLOW = 1.0          # seconds of measuring after which meshes are only checked on request

_state = {'busy': 0, 'survey': False, 'timer': False, 'node': None, 'object': None, 'slow': False,
          'wires': set()}


class quiet:
    """While active, edits to the tree or the parts do not trigger each other."""

    def __enter__(self):
        _state['busy'] += 1

    def __exit__(self, *_):
        _state['busy'] -= 1


# ---- tree, sockets and nodes

def scene_of(tree):
    return next((s for s in bpy.data.scenes
                 if hasattr(s, 'flow_net') and s.flow_net.tree == tree), None)


def allow_loops(tree):
    """Blender marks wires that close a loop as wrong, but a flow may well go around."""
    for link in tree.links:
        if not link.is_valid and link.from_socket.bl_idname == link.to_socket.bl_idname:
            link.is_valid = True


class FlowNodeTree(bpy.types.NodeTree):
    """Build and read a network of parts"""
    bl_idname = TREE
    bl_label = "Sim"
    bl_icon = 'MOD_FLUIDSIM'

    touching: StringProperty(default="[]")

    @classmethod
    def get_from_context(cls, context):
        tree = context.scene.flow_net.tree
        return tree, tree, tree

    def update(self):
        allow_loops(self)
        if not _state['busy'] and scene_of(self):
            push(self)
            schedule()


class FlowSocket:
    """Joins parts. The wire can go either way, the pressure or voltage decides"""

    def draw(self, _context, layout, node, text):
        kind = power_kind(node, self) if self.domain == 'ELECTRIC' else None
        if grounded(node) and self.is_output:
            text, kind = "To Neutral" if kind == 'AC' else "To Ground", None
        layout.label(text=f"{text} {kind}" if kind else text)

    def draw_color(self, _context, node):
        if self.domain == 'ELECTRIC' and power_kind(node, self) == 'AC':
            return ALTERNATING
        return COLORS[self.domain]

    @classmethod
    def draw_color_simple(cls):
        return COLORS[cls.domain]


class FlowSocketElectric(FlowSocket, bpy.types.NodeSocket):
    bl_idname = 'FlowSocketElectric'
    bl_label = "Electricity"
    domain = 'ELECTRIC'


class FlowSocketFluid(FlowSocket, bpy.types.NodeSocket):
    bl_idname = 'FlowSocketFluid'
    bl_label = "Fluid"
    domain = 'FLUID'


SOCKETS = {'ELECTRIC': 'FlowSocketElectric', 'FLUID': 'FlowSocketFluid'}


def _usable(self, obj):
    return obj.type == 'MESH' and obj.flow_part.role in {'NONE', self.role} \
        and 'flow_kind' not in obj and not any(
            n != self and getattr(n, 'part', None) == obj for n in self.id_data.nodes)


def _picked(self, _context):
    if _state['busy']:
        return
    with quiet():
        old, self.held, self.filled = self.held, self.part, self.part is not None
        if old and old != self.part:
            old.flow_part.role = 'NONE'
        if self.part:
            self.part.flow_part.role = self.role
            push(self.id_data)
    schedule(survey=True)


class FlowNode:
    role = ""
    part: PointerProperty(name="Mesh", type=bpy.types.Object, poll=_usable, update=_picked,
                          description="The mesh that this part is")
    held: PointerProperty(type=bpy.types.Object)
    filled: BoolProperty(description="Had a mesh, so without one the node is a leftover")

    @classmethod
    def poll(cls, tree):
        return tree.bl_idname == TREE

    def init(self, _context):
        self.width = WIDTH
        self.use_custom_color = True
        main = 'ELECTRIC' if self.role in model.ELECTRIC else 'FLUID'
        self.color = TINTS[main]
        kind = SOCKETS[main]
        name = "Power" if main == 'ELECTRIC' else "Fluid"
        both = self.role in model.TWO_SIDED
        entry = self.inputs.new(kind, "In" if both else name, identifier='IN',
                                use_multi_input=True)
        leave = self.outputs.new(kind, "Out" if both else name, identifier='OUT')
        entry.hide = self.role in SOURCES
        leave.hide = self.role == 'DRAIN'
        if self.role == 'PUMP':
            self.inputs.new(SOCKETS['ELECTRIC'], "Power", identifier='POWER',
                            use_multi_input=True)
        if self.role in model.COILED:
            self.inputs.new(kind, "Coil" if self.role == 'RELAY' else "Base", identifier='COIL', use_multi_input=True)

    def copy(self, _original):
        # Two nodes can't be the same mesh, so a copy waits for its own.
        with quiet():
            self.part = self.held = None
            self.filled = False

    def free(self):
        if not _state['busy'] and self.part:
            with quiet():
                self.part.flow_part.role = 'NONE'
            schedule()

    def draw_label(self):
        return self.part.name if self.part else self.bl_label

    def draw_buttons(self, context, layout):
        draw_node(self, context, layout)


def grounded(node):
    """Whether the free Out side of a node stands for the way back to the source."""
    return getattr(node, 'role', None) in ENDS and not node.outputs[0].is_linked


NODES = {}
draw_node = None        # set by the add-on, which knows the settings of every part


def make_nodes(roles):
    for role, label, text in roles:
        if role != 'NONE':
            NODES[role] = type(f"FlowNode{role.title()}", (FlowNode, bpy.types.Node), {
                '__doc__': text, 'bl_idname': f"FlowNode{role.title()}", 'bl_label': label,
                'role': role})
    return tuple(NODES.values())


def part_nodes(tree):
    """Nodes that stand for a mesh, by object."""
    return {n.part: n for n in tree.nodes if getattr(n, 'part', None)}


def chosen(context):
    """The mesh of the active node in the node editor, or else the active mesh."""
    space, tree = context.space_data, context.scene.flow_net.tree
    if space and space.type == 'NODE_EDITOR' and space.tree_type == TREE and tree:
        return getattr(tree.nodes.active, "part", None)
    return context.view_layer.objects.active


# ---- direct or alternating current

_power = {'time': 0.0, 'tree': None, 'kinds': None}


def _power_of(tree):
    """The kinds of current in a tree, worked out from its wires. Kept for a moment, as every
    socket asks while the editor draws."""
    now = time.perf_counter()
    if _power['tree'] != tree.name or now - _power['time'] > 0.1:
        parts = {n.name: (n.role, n.part.flow_part) for n in tree.nodes
                 if getattr(n, 'part', None) and 'ELECTRIC' in model.domains(n.part)}
        joints = [(a.node.name, _side(a), b.node.name, _side(b)) for _link, a, b in _wires(tree)
                  if a.bl_idname == b.bl_idname == SOCKETS['ELECTRIC']
                  and a.node.name in parts and b.node.name in parts]
        _power.update(tree=tree.name, time=now, kinds=power.Kinds(parts, joints))
    return _power['kinds']


def _side(socket):
    return power.SIDES.get(socket.identifier, 0) \
        if socket.node.role in model.TWO_SIDED and socket.identifier != 'POWER' else 0


def power_kind(node, socket):
    """'AC', 'DC' or None for an electric socket."""
    if not getattr(node, 'part', None):
        return None
    return _power_of(node.id_data).kind(node.name, _side(socket))


def power_notes(node):
    """[(serious, text)] of what is wrong with the kind of current that reaches a node."""
    found = _power_of(node.id_data)
    return [(name in found.off, text) for name, text in found.notes if name == node.name]


def mark(scene):
    """Color the nodes that the circuit check found something about."""
    tree = scene.flow_net.tree
    if tree is None:
        return
    from . import bench_nodes
    with quiet():
        bench_nodes.mark(scene, tree)
    rows = check.rows(scene.flow_net)
    ours = [tuple(round(x, 3) for x in c) for c in (*TINTS.values(), *MARKS.values())]
    with quiet():
        for obj, node in part_nodes(tree).items():
            want = MARKS.get(check.level(rows, obj.name),
                             TINTS['ELECTRIC' if node.role in model.ELECTRIC else 'FLUID'])
            now = tuple(round(x, 3) for x in node.color)
            if now in ours and now != tuple(round(x, 3) for x in want):     # else a color of the user's
                node.color = want


# ---- wires

def _source(socket, seen=0):
    """The part's socket behind any reroute dots on the way to an input."""
    while socket.node.bl_idname == 'NodeReroute' and seen < 100:
        behind = socket.node.inputs[0].links
        if not behind:
            return None
        socket, seen = behind[0].from_socket, seen + 1
    return socket


def _wires(tree):
    """[(link, output socket, input socket)] between two part nodes."""
    out = []
    for link in tree.links:
        if link.to_node.bl_idname == 'NodeReroute':
            continue
        start = _source(link.from_socket)
        if start and hasattr(start.node, 'part') and hasattr(link.to_node, 'part'):
            out.append((link, start, link.to_socket))
    return out


def _fits(start, end):
    return start.node != end.node and start.bl_idname == end.bl_idname


def _end(socket):
    """Which side of a two-sided part a wire is on."""
    return socket.identifier if socket.node.role in model.TWO_SIDED \
        and socket.identifier in power.SIDES else 'AUTO'


def find_link(a, b):
    """(owner, index) of the stored link between two parts, whoever holds it."""
    for one, two in ((a, b), (b, a)):
        for k, item in enumerate(one.flow_part.links):
            if item.target == two:
                return one, k
    return None, -1


def _remove(a, b, name):
    for one, two in ((a, b), (b, a)):
        rows = getattr(one.flow_part, name)
        for k in reversed(range(len(rows))):
            if rows[k].target == two:
                rows.remove(k)


def uncut(a, b):
    _remove(a, b, "cuts")


def _touches(net, a, b):
    return all(model.connect_mode(o, net) in {'TOUCH', 'BOTH'} for o in (a, b))


def _touching(tree):
    """{pair of node names: {node name: side}} of meshes that were found touching."""
    return {frozenset((a, b)): {a: i, b: j} for a, b, i, j in json.loads(tree.touching)}


def push(tree):
    """Store the wires in the parts."""
    scene = scene_of(tree)
    net, wired, sockets = scene.flow_net, {}, {}
    for link, start, end in _wires(tree):
        if _fits(start, end) and not link.is_muted and start.node.part and end.node.part:
            pair = frozenset((start.node.name, end.node.name))
            wired[pair] = {start.node.name: _end(start), end.node.name: _end(end)}
            sockets.setdefault(pair, []).extend((start, end))
    touching = _touching(tree)
    held = {n.name: n.part for n in tree.nodes if getattr(n, 'part', None)}
    # Once one wire of a valve or pump is moved by hand, all of its wires name their side.
    moved = {n for pair, ends in wired.items() for n in pair
             if ends[n] != touching.get(pair, {}).get(n, ends[n])}
    with quiet():
        for pair, ends in wired.items():
            one, two = sorted(pair)
            a, b = held[one], held[two]
            near = touching.get(pair) if _touches(net, a, b) else None
            _remove(a, b, "cuts")
            owner, k = find_link(a, b)
            if owner is None:
                if near == ends and not moved & pair:
                    continue
                owner = a
                owner.flow_part.links.add().target = b
                k = len(a.flow_part.links) - 1
            item = owner.flow_part.links[k]
            mine, other = (one, two) if owner == a else (two, one)
            if (item.end, item.target_end) != (ends[mine], ends[other]):
                item.end, item.target_end = ends[mine], ends[other]
            for socket in sockets[pair]:
                if socket.identifier == 'POWER' and not socket.node.part.flow_part.powered:
                    socket.node.part.flow_part.powered = True
            for obj in (a, b):      # a drawn wire counts, whatever was chosen before
                if model.connect_mode(obj, net) == 'TOUCH':
                    obj.flow_part.connect = 'BOTH'
        known = set(held)
        stored = {frozenset((n, m)) for n, a in held.items() for item in a.flow_part.links
                  for m, b in held.items() if item.target == b and a != b}
        for pair in (stored | set(touching)) - set(wired):
            if not pair <= known or len(pair) < 2:
                continue
            a, b = (held[n] for n in pair)
            _remove(a, b, "links")
            if pair in touching and _touches(net, a, b) and not any(
                    c.target == b for c in a.flow_part.cuts):
                a.flow_part.cuts.add().target = b


def survey(scene):
    """Find out which parts touch, and on which side."""
    tree = scene.flow_net.tree
    began = time.perf_counter()
    names = {obj: node.name for obj, node in part_nodes(tree).items()}
    rows = [(names[a], names[b], i, j) for a, b, i, j in model.touching(scene)
            if a in names and b in names]
    # A valve works both ways, so its In is simply the side that the flow comes from.
    want = {frozenset((a, b)): {a: i, b: j} for a, b, i, j in rows}
    for node in tree.nodes:     # with one side in use, that is where the current comes in
        if getattr(node, 'part', None) and node.role in model.RETURNS:
            mine = [ends for pair, ends in want.items() if node.name in pair]
            if mine and all(ends[node.name] == 'OUT' for ends in mine):
                for ends in mine:
                    ends[node.name] = 'IN'
    head = _heads(tree, want)
    for node in tree.nodes:
        if getattr(node, 'part', None) and node.role in EITHER:
            sides = {'IN': [], 'OUT': []}
            for pair, ends in want.items():
                if node.name in pair:
                    other = next(n for n in pair if n != node.name)
                    if ends[node.name] in sides:        # AUTO where only power joins
                        sides[ends[node.name]].append(head[other])
            if all(sides.values()) and sum(sides['IN']) / len(sides['IN']) \
                    < sum(sides['OUT']) / len(sides['OUT']):
                for pair, ends in want.items():
                    if node.name in pair:
                        ends[node.name] = {'IN': 'OUT', 'OUT': 'IN'}[ends[node.name]]
    rows = [(a, b, *(want[frozenset((a, b))][n] for n in (a, b))) for a, b, _i, _j in rows]
    _state['slow'] = time.perf_counter() - began > SLOW
    tree.touching = json.dumps(sorted(rows))


def pull(scene, measure=False):
    """Make the tree show the parts and connections of the scene."""
    tree, net = scene.flow_net.tree, scene.flow_net
    with quiet():
        parts = model.network_parts(scene)
        have, new = {}, []
        for node in list(tree.nodes):
            obj = getattr(node, 'part', None)
            if not obj:
                if getattr(node, 'filled', False):
                    tree.nodes.remove(node)
                continue
            if obj not in parts or obj in have:
                tree.nodes.remove(node)
            elif node.role != obj.flow_part.role:
                have[obj] = _swap(tree, node, obj)
            else:
                have[obj] = node
        for obj in parts:
            if obj not in have:
                have[obj] = _add(tree, obj)
                new.append(have[obj])
        if measure or new:
            survey(scene)
        want = {}
        for pair, sides in _touching(tree).items():
            nodes = [tree.nodes.get(n) for n in pair]
            if all(n and n.part for n in nodes):
                a, b = (n.part for n in nodes)
                cut = any(c.target == y for x, y in ((a, b), (b, a)) for c in x.flow_part.cuts)
                if _touches(net, a, b) and not cut:
                    want[pair] = sides
        for obj, node in have.items():
            if model.connect_mode(obj, net) == 'TOUCH':
                continue
            for item in obj.flow_part.links:
                other = have.get(item.target)
                if other and other != node and model.connect_mode(item.target, net) != 'TOUCH' \
                        and set(model.domains(obj)) & set(model.domains(item.target)):
                    pair = frozenset((node.name, other.name))
                    near = want.get(pair, {})
                    want[pair] = {
                        n.name: near.get(n.name, 'AUTO') if end == 'AUTO' else end
                        for n, end in ((node, item.end), (other, item.target_end))}
        _rewire(tree, want)
        if new:
            place(tree, new, everything=len(new) == len(have))
        from . import bench_nodes
        bench_nodes.sync(scene, tree)


def _rewire(tree, want):
    done, turned = set(), []
    flows = _flows(tree, want)
    backwards = {(two, one) for one, two in flows}
    for link, start, end in _wires(tree):
        if not (start.node.part and end.node.part):
            continue
        pair = frozenset((start.node.name, end.node.name))
        ends = want.get(pair)
        right = ends is not None and pair not in done and all(
            ends[s.node.name] in {'AUTO', _end(s)} or _end(s) == 'AUTO' for s in (start, end))
        if right and (start.node.name, end.node.name) in backwards and link.from_node == start.node \
                and start.bl_idname == SOCKETS['ELECTRIC'] \
                and not link.is_muted and _end(start) == _end(end) == 'AUTO':
            tree.links.remove(link)     # between two cables either way means the same, so it follows the current
            turned.append((end.node, start.node))
        elif right or link.is_muted:
            done.add(pair)
        else:
            tree.links.remove(link)
    for one, two in flows:
        pair = frozenset((one, two))
        if pair in done:
            continue
        ends, one, two = want[pair], tree.nodes[one], tree.nodes[two]
        if ends[one.name] in {'IN', 'COIL'} or ends[two.name] == 'OUT' or \
                (one.role == 'DRAIN' and two.role != 'DRAIN') or \
                (two.role in SOURCES and one.role not in SOURCES):
            one, two = two, one
        shared = set(model.domains(one.part)) & set(model.domains(two.part))
        domain = 'FLUID' if 'FLUID' in shared else 'ELECTRIC'
        electric = domain == 'ELECTRIC'
        if electric and one.role == 'PUMP':
            one, two = two, one
        leave = one.outputs['Out'] if 'Out' in one.outputs else one.outputs[0]
        entry = next(s for s in two.inputs
                     if s.identifier == ('POWER' if electric and two.role == 'PUMP' else 'COIL'
                                         if ends[two.name] == 'COIL' else 'IN'))
        leave.hide = entry.hide = False
        tree.links.new(entry, leave)
    for one, two in turned:
        after = [end.node.location.x for _link, start, end in _wires(tree) if start.node == two]
        if two.location.x < one.location.x + WIDTH or min(after, default=1e9) < two.location.x + WIDTH:
            # Right behind the other one, a row lower. The rest makes room where it has to.
            x, y = one.location
            short = x + 2 * (WIDTH + ROW) - min(after, default=1e9)
            for node in tree.nodes if short > 1 else ():
                if node != two and node.location.x > x + WIDTH / 2:
                    node.location.x += short
            two.location = x + WIDTH + ROW, y - _height(two) - 60


def _swap(tree, node, obj):
    """The part became another type, so its node does too."""
    fresh = _add(tree, obj)
    fresh.location, fresh.parent = node.location, node.parent
    tree.nodes.remove(node)
    return fresh


def _add(tree, obj):
    node = tree.nodes.new(NODES[obj.flow_part.role].bl_idname)
    node.part = node.held = obj
    node.filled = True
    node.select = False
    return node


# ---- arrangement

def _heads(tree, want):
    """A rough pressure or voltage for every node, only to tell where the flow comes from."""
    held = {n.name: n for n in tree.nodes if getattr(n, 'part', None)}
    fixed = {}
    for name, node in held.items():
        fixed[name] = {'SUPPLY': 1000.0, 'DRAIN': -1000.0, 'GENERATOR': 1000.0, 'BATTERY': 100.0,
                       'LOAD': -1000.0, 'PUMP': 0.0, 'SOLAR': 1000.0, 'MOTOR': -1000.0, 'BUZZER': -1000.0}.get(node.role)
        if node.role == 'TANK':
            fixed[name] = node.part.matrix_world.translation.z
        if node.role in model.RETURNS and sum(name in pair for pair in want) == 1:
            fixed[name] = -1000.0       # it leads back to the source
    # Every other one is the average of its neighbours, so no part of a way has only an end.
    index = {n: k for k, n in enumerate(held)}
    a, b = np.eye(len(held)) * 1e-9, np.zeros(len(held))
    for pair, ends in want.items():
        for one, two in (tuple(pair), tuple(pair)[::-1]):
            if fixed[one] is None:
                push_ = {'OUT': 1000.0, 'IN': -1000.0, 'COIL': -1000.0}.get(ends[two]) \
                    if held[two].role in DIRECTED else None
                a[index[one], index[one]] += 1
                if push_ is None:
                    a[index[one], index[two]] -= 1
                else:
                    b[index[one]] += push_
    for name, value in fixed.items():
        if value is not None:
            a[index[name]], b[index[name]] = 0, value
            a[index[name], index[name]] = 1
    return dict(zip(held, np.linalg.solve(a, b).tolist())) if held else {}


def _far(tree, want):
    """How many wires away from a source each node is."""
    near = {}
    for pair in want:
        one, two = pair
        near.setdefault(one, []).append(two)
        near.setdefault(two, []).append(one)
    row = [n for n in near if tree.nodes[n].role in SOURCES] or \
        [n for n in near if tree.nodes[n].role in {'BATTERY', 'TANK'}]
    far = dict.fromkeys(row, 0)
    for name in row:        # grows on the way
        for other in near[name]:
            if other not in far:
                far[other] = far[name] + 1
                row.append(other)
    return far


def _flows(tree, want):
    """[(from, to)] for every connection, the way the flow most likely goes."""
    head, far, out = _heads(tree, want), _far(tree, want), []
    for pair, ends in want.items():
        one, two = sorted(pair, key=lambda n: (-round(head[n], 3), far.get(n, 0), n))
        for name in pair:
            other = next(n for n in pair if n != name)
            if tree.nodes[name].role in DIRECTED and ends[name] != 'AUTO':
                one, two = (name, other) if ends[name] == 'OUT' else (other, name)
                break
        out.append((one, two))
    return out


def _ranks(tree, want):
    """The column of each node: one more than the last node that feeds it."""
    after = {n.name: [] for n in tree.nodes if getattr(n, 'part', None)}
    entered = set()
    for one, two in sorted(_flows(tree, want)):
        if _domain(tree.nodes[one]) == _domain(tree.nodes[two]):    # each kind on its own
            after[one].append(two)
            entered.add(two)
    head = _heads(tree, want)
    done, order, onward = set(), [], []

    def visit(name, trail):
        done.add(name)
        for other in after[name]:
            if other not in trail:      # a wire that closes a loop does not count
                onward.append((name, other))
                if other not in done:
                    visit(other, trail | {other})
        order.append(name)

    # Loops have no beginning, so they start at the highest tank.
    for name in sorted(after, key=lambda n: (n in entered, tree.nodes[n].role != 'TANK', -head[n], n)):
        if name not in done:
            visit(name, {name})
    rank, place_ = dict.fromkeys(after, 0), {n: k for k, n in enumerate(reversed(order))}
    for one, two in sorted(onward, key=lambda e: place_[e[0]]):
        if place_[one] < place_[two]:
            rank[two] = max(rank[two], rank[one] + 1)
    return rank


def _domain(node):
    return 'ELECTRIC' if node.role in model.ELECTRIC else 'FLUID'


def place(tree, nodes, everything=False):
    """Give nodes a spot: all of them in columns, or new ones next to their neighbours."""
    if not everything:
        old, todo = [n for n in tree.nodes if n not in nodes and getattr(n, 'part', None)], list(nodes)
        while todo:
            feeds = {n.name: [link.from_node for link in tree.links if link.to_node == n] for n in todo}
            near = {n.name: feeds[n.name] or [link.to_node for link in tree.links if link.from_node == n]
                    for n in todo}
            # One after the other along the wires. What only hangs on the side comes last.
            node = min(todo, key=lambda n: (not any(m in old for m in near[n.name]), n.role == 'CAPACITOR'))
            todo.remove(node)
            by = [n for n in near[node.name] if n in old]
            left = max((n.location.x for n in by or old), default=0)
            low = min((n.location.y for n in by or old), default=0)
            node.location = (left + WIDTH + ROW, low)
            while any(abs(n.location.x - node.location.x) < WIDTH
                      and abs(n.location.y - node.location.y) < _height(n) for n in old):
                node.location.y -= 40
            old.append(node)
        return
    want = {}
    for _link, start, end in _wires(tree):
        if start.node.part and end.node.part:
            want[frozenset((start.node.name, end.node.name))] = {
                start.node.name: 'OUT', end.node.name: 'IN'}
    rank = _ranks(tree, want)
    top = 0.0
    for domain in ('FLUID', 'ELECTRIC'):
        columns = {}
        for node in nodes:
            if getattr(node, 'part', None) and _domain(node) == domain:
                columns.setdefault(rank[node.name], []).append(node)
        spot, deepest = {}, top
        for column in sorted(columns):
            def beside(n):
                near = [spot[m] for pair in want if n.name in pair for m in pair if m in spot]
                return -sum(near) / len(near) if near else 0
            y = top
            for node in sorted(columns[column], key=lambda n: (beside(n), n.name)):
                node.location = (column * (WIDTH + ROW), y)
                spot[node.name] = y
                y -= _height(node) + 40
            deepest = min(deepest, y)
        top = deepest - 60 if columns else top


def _height(node):
    return {'BATTERY': 260, 'TANK': 270, 'PUMP': 290, 'CABLE': 230, 'GENERATOR': 260, 'RELAY': 270, 'TRANSISTOR': 270,
            'INVERTER': 280, 'MOTOR': 260}.get(node.role, 220)


# ---- keeping both sides equal

def ensure(scene):
    """Give the scene a tree, filled with the parts it already has."""
    net = scene.flow_net
    if net.tree is None:
        with quiet():
            net.tree = bpy.data.node_groups.new(f"{scene.name} Sim", TREE)
        pull(scene, measure=True)
    return net.tree


def schedule(survey=False):
    """Bring the tree up to date once Blender is done with the current action."""
    _state['survey'] |= survey
    if not _state['timer'] and not bpy.app.background:
        _state['timer'] = True
        bpy.app.timers.register(_refresh, first_interval=0.05)


@timed("Network update")
def _refresh():
    _state['timer'] = False
    measure, _state['survey'] = _state['survey'], False
    if bpy.context.mode != 'OBJECT':
        _state['survey'] = measure
        return None     # the change of mode brings us back
    try:
        refresh(bpy.context.scene, measure)
    except ValueError:
        pass            # a mesh without faces; the Sim page explains it
    return None


def refresh(scene, measure=False):
    tree = scene.flow_net.tree
    if tree is None:
        return
    with quiet():
        for link, start, end in _wires(tree):
            if not _fits(start, end):
                tree.links.remove(link)
    from . import mend
    if mend.mend(scene):
        measure = True
    from . import bench_nodes
    with quiet():
        bench_nodes.apply(scene, tree)
    pull(scene, measure)
    mend.remember(scene)
    mark(scene)
    allow_loops(tree)
    _follow(scene)
    redraw()


def redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in {'NODE_EDITOR', 'VIEW_3D'}:
                area.tag_redraw()


def _object(node):
    return getattr(node, 'part', None) or getattr(node, 'thing', None)


def _follow(scene):
    """Select the node of the active mesh, or the mesh of the active node."""
    tree, layer = scene.flow_net.tree, bpy.context.view_layer
    obj, node = layer.objects.active, tree.nodes.active
    if node and node.name != _state['node'] and _object(node):
        part = _object(node)
        if part != obj and part.name in layer.objects and part.visible_get():
            for other in bpy.context.selected_objects:
                other.select_set(False)
            part.select_set(True)
            layer.objects.active = obj = part
    elif obj and obj.name != _state['object']:
        mine = next((n for n in tree.nodes if _object(n) == obj), None) if obj else None
        if mine and mine != node:
            for other in tree.nodes:
                other.select = other == mine
            tree.nodes.active = node = mine
    _state['node'] = node.name if node else None
    _state['object'] = obj.name if obj else None


def _things(scene):
    """Whether something came to the breadboard or left it."""
    from . import bench_nodes
    return set(bench_nodes.bench_nodes(scene.flow_net.tree)) != set(bench_nodes.shown(scene))


@persistent
@timed("Network on change")
def _on_change(scene, depsgraph):
    if _state['busy'] or _state['timer'] or scene.flow_net.tree is None:
        return
    moved = not _state['slow'] and any(
        (u.is_updated_transform or u.is_updated_geometry) and isinstance(u.id, bpy.types.Object)
        and u.id.original.type == 'MESH' and u.id.original.flow_part.role != 'NONE' and not u.id.original.flow_bench.kind
        for u in depsgraph.updates)
    bench_moved = any(isinstance(u.id, bpy.types.Object) and u.id.original.type == 'MESH' and u.id.original.flow_bench.kind
                      for u in depsgraph.updates)
    active = bpy.context.view_layer.objects.active
    shown = {n.part for n in scene.flow_net.tree.nodes if getattr(n, 'part', None)}
    if moved or bench_moved or _things(scene) or shown != set(model.network_parts(scene)) \
            or (active.name if active else None) != _state['object']:
        schedule(survey=moved)


@persistent
def _on_load(*_):
    _state.update(survey=False, timer=False, node=None, object=None, slow=False)


@timed("Network")
def _on_draw():
    """Runs when a node editor draws, which is also when a node was just selected."""
    context = bpy.context
    if context.space_data.tree_type != TREE:
        return
    tree = context.scene.flow_net.tree
    if tree is None:
        if not _state['timer']:
            bpy.app.timers.register(_open, first_interval=0.01)
        return
    node = tree.nodes.active
    if (node.name if node else None) != _state['node'] and not _state['timer']:
        schedule()
    if not tree.nodes:
        _hint(context)
    _draw_grounds(context, tree)


def _draw_grounds(context, tree):
    """A ground symbol wherever a leg leads back to the source, as in a circuit diagram."""
    import gpu
    from gpu_extras.batch import batch_for_shader
    from . import scenery
    view, scale = context.region.view2d, context.preferences.system.ui_scale
    points = {'DC': [], 'AC': []}
    for node in tree.nodes:
        if not getattr(node, 'part', None) or node.role not in ENDS | {'GENERATOR', 'SOLAR', 'BATTERY'}:
            continue
        if node.role in ENDS and not grounded(node) or node.role == 'BATTERY' and node.inputs[0].is_linked:
            continue
        left, right, low, high = _rect(node, scale)
        edge, way = (right, 1) if node.role in ENDS else (left, -1)
        y = (low + high) / 2 if node.hide else high - 34 * scale
        x = edge + 16 * way * scale
        lines = [(edge + (5 * scale if way > 0 else 0), y), (x, y), (x, y), (x, y - 14 * scale)]
        for k, wide in enumerate((8, 5, 2)):
            lines += [(x - wide * scale, y - (14 + 4 * k) * scale), (x + wide * scale, y - (14 + 4 * k) * scale)]
        points[power_kind(node, node.outputs[0]) or 'DC'] += lines
    shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
    shader.bind()
    shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
    zoom = view.view_to_region(1000, 0, clip=False)[0] - view.view_to_region(0, 0, clip=False)[0]
    shader.uniform_float("lineWidth", min(max(2.2 * scale * zoom / 1000, 1.0), 6.0))
    gpu.state.blend_set('ALPHA')
    for kind, spots in points.items():
        if spots:
            color = ALTERNATING if kind == 'AC' else COLORS['ELECTRIC']
            shader.uniform_float("color", [0.5 * v for v in color[:3]] + [1.0] if scenery.wanted() else color)      # darker on white
            batch_for_shader(shader, 'LINES', {"pos": [
                (*view.view_to_region(*p, clip=False), 0.0) for p in spots]}).draw(shader)
    gpu.state.blend_set('NONE')


def _open():
    if bpy.context.scene.flow_net.tree is None:
        ensure(bpy.context.scene)
        redraw()
    return None


def _hint(context):
    import blf
    from . import scenery
    tone = (0.10, 0.22, 0.34) if scenery.wanted() else (0.85, 0.85, 0.85)
    size = 14 * context.preferences.system.ui_scale
    blf.size(0, size)
    lines = ("This network is empty.",
             "Press Shift+A here to add a part, or select a mesh and choose Add > Selected Meshes.",
             "Add > Examples builds a ready-made network.")
    for k, line in enumerate(lines):
        width = blf.dimensions(0, line)[0]
        blf.color(0, *tone, 1.0 if k == 0 else 0.8)
        blf.position(0, max((context.region.width - width) / 2, 10),
                     context.region.height / 2 - k * size * 1.8, 0)
        blf.draw(0, line)


# ---- operators

class InTree:
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return context.mode == 'OBJECT' and space and space.type == 'NODE_EDITOR' \
            and space.tree_type == TREE


def _spot(context, event):
    region = context.region
    return Vector(region.view2d.region_to_view(event.mouse_region_x, event.mouse_region_y)) \
        / context.preferences.system.ui_scale


class FLOW_OT_node_add(InTree, bpy.types.Operator):
    bl_idname = "flow_sim.node_add"
    bl_label = "Add Part"
    role: StringProperty(options={'SKIP_SAVE'})
    location: FloatVectorProperty(size=2, options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def description(cls, _context, props):
        return NODES[props.role].__doc__ if props.role in NODES else ""

    def invoke(self, context, event):
        self.location = _spot(context, event)
        return self.execute(context)

    def execute(self, context):
        if self.role not in NODES:
            return {'CANCELLED'}
        tree = ensure(context.scene)
        for node in tree.nodes:
            node.select = False
        node = tree.nodes.new(NODES[self.role].bl_idname)
        node.location = self.location
        node.select = True
        tree.nodes.active = node
        return {'FINISHED'}


class FLOW_OT_node_fill(bpy.types.Operator):
    bl_idname = "flow_sim.node_fill"
    bl_label = "Make Mesh"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        node = context.scene.flow_net.tree.nodes.active
        if auto_mesh(context) and getattr(node, 'part', 0) is None:
            try:
                obj = give_mesh(context, node)
                context.view_layer.update()
                if len(model.network_parts(context.scene)) == 1:
                    show_all(context, [obj], tree=False)       # easy to miss otherwise
            except ValueError as err:
                self.report({'WARNING'}, f"No mesh was made: {err}")
            refresh(context.scene, True)
        return {'FINISHED'}


class FLOW_OT_place(bpy.types.Macro):
    """Add this part: move it with the mouse and click to put it down"""
    bl_idname = "flow_sim.place"
    bl_label = "Add Part"
    bl_options = {'UNDO'}

    poll = InTree.poll


class FLOW_OT_node_selected(InTree, bpy.types.Operator):
    bl_idname = "flow_sim.node_selected"
    bl_label = "Selected Meshes"
    bl_description = "Add every mesh that is selected in the 3D view as this type of part"
    role: StringProperty()

    def execute(self, context):
        meshes = [o for o in context.selected_objects if o.type == 'MESH'
                  and o.flow_part.role == 'NONE' and 'flow_kind' not in o]
        if not meshes:
            self.report({'ERROR'}, "Select meshes in the 3D view that are not parts yet")
            return {'CANCELLED'}
        ensure(context.scene)
        with quiet():
            for obj in meshes:
                obj.flow_part.role = self.role
        refresh(context.scene, True)
        return {'FINISHED'}


class FLOW_OT_node_mesh(bpy.types.Operator):
    bl_idname = "flow_sim.node_mesh"
    bl_label = "Give Mesh"
    bl_options = {'REGISTER', 'UNDO'}
    node: StringProperty()
    source: EnumProperty(items=(('SELECTED', "Use Selected", ""), ('NEW', "Simple Model", "")))

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and context.scene.flow_net.tree is not None

    @classmethod
    def description(cls, _context, props):
        return "Use the active mesh of the 3D view for this part" if props.source == 'SELECTED' \
            else "Make its simple model. Wire a pipe or cable first, and it runs between its neighbours"

    def execute(self, context):
        node = context.scene.flow_net.tree.nodes.get(self.node)
        if node is None or not hasattr(node, 'part'):
            return {'CANCELLED'}
        if self.source == 'NEW':
            give_mesh(context, node)
        else:
            obj = context.view_layer.objects.active
            if obj is None or not obj.select_get() or not _usable(node, obj):
                self.report({'ERROR'}, "Select a mesh in the 3D view that is not a part yet")
                return {'CANCELLED'}
            node.part = obj
        refresh(context.scene, True)
        return {'FINISHED'}


def _neighbours(node):
    """[(mesh, side of it)] for the nodes that are wired to this one."""
    near = []
    for _link, start, end in _wires(node.id_data):
        for one, two in ((start, end), (end, start)):
            if one.node == node and two.node.part and two.node.part not in [n[0] for n in near]:
                near.append((two.node.part, two.identifier))
    return near


def give_mesh(context, node):
    """Make a plain mesh for a node, placed to suit its wires."""
    near = _neighbours(node)
    obj = grow.make(context, node.bl_label, node.role, near)
    node.part = obj
    if near:
        # The new shape may cross other parts on its way. Only the wires count.
        context.view_layer.update()
        for a, b, _i, _j in model.touching(context.scene):
            other = b if a == obj else a
            if obj in (a, b) and other not in [n[0] for n in near]:
                obj.flow_part.cuts.add().target = other
    return obj


# ---- dragging a wire into empty space

def _rect(node, scale):
    """The corners of a node as drawn: left, right, bottom, top."""
    spot = node.location_absolute * scale
    if node.hide:       # drawn around the middle of its header
        spot.y += node.dimensions.y / 2 - 10 * scale
    return spot.x, spot.x + node.dimensions.x, spot.y - node.dimensions.y, spot.y


def _socket_at(tree, spot, scale):
    """The socket that a drag began on. Blender does not tell, so it follows from the place."""
    best, best_away = None, 40 * scale
    for node in tree.nodes:
        if not hasattr(node, 'part') and not hasattr(node, 'thing'):
            continue
        left, right, low, high = _rect(node, scale)
        if not low - 10 * scale < spot[1] < high + 10 * scale:
            continue
        for sockets, edge in ((node.outputs, right), (node.inputs, left)):
            shown = [s for s in sockets if not s.hide]
            away = abs(spot[0] - edge)
            if not shown or away >= best_away:
                continue
            pick = shown[0]
            if hasattr(node, 'thing'):      # one row for each leg: outputs at the top, inputs at the bottom
                row = (high - 32 * scale - spot[1]) / (22 * scale) if sockets == node.outputs else \
                    len(shown) - 1 - (spot[1] - low - 8 * scale) / (22 * scale)
                pick = shown[int(np.clip(round(row), 0, len(shown) - 1))]
            elif len(shown) > 1:      # In, with Power in the row below it
                line = (low + high) / 2 if node.hide else low + 26 * scale
                pick = shown[0] if spot[1] > line else shown[1]
            best, best_away = pick, away
    return best


def _wired(tree):
    return {(l.from_node.name, l.from_socket.identifier, l.to_node.name, l.to_socket.identifier)
            for l in tree.links}


class FLOW_OT_drag_begin(bpy.types.Operator):
    bl_idname = "flow_sim.drag_begin"
    bl_label = "Note Wires"
    bl_options = {'INTERNAL'}

    def execute(self, context):
        tree = context.scene.flow_net.tree
        _state['wires'] = _wired(tree) if tree else set()
        return {'FINISHED'}


class FLOW_OT_drag_end(bpy.types.Operator):
    bl_idname = "flow_sim.drag_end"
    bl_label = "Add Part at Wire"
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        tree, region = context.scene.flow_net.tree, context.region
        x, y = event.mouse_region_x, event.mouse_region_y
        if tree is None or _wired(tree) != _state['wires'] \
                or not (0 < x < region.width and 0 < y < region.height):
            return {'FINISHED'}
        scale = context.preferences.system.ui_scale
        start = region.view2d.region_to_view(event.mouse_prev_press_x - region.x,
                                             event.mouse_prev_press_y - region.y)
        socket, drop, gap = _socket_at(tree, start, scale), _spot(context, event), 15 * scale
        for node in tree.nodes:
            left, right, low, high = _rect(node, scale)
            if left - gap < drop.x * scale < right + gap \
                    and low - gap < drop.y * scale < high + gap:
                return {'FINISHED'}
        if socket:
            offer(context, socket, drop)
        return {'FINISHED'}


class FLOW_OT_drag(bpy.types.Macro):
    """Draw a wire. Let go in empty space to add the part that comes next"""
    bl_idname = "flow_sim.drag"
    bl_label = "Drag Wire"
    bl_options = {'UNDO'}

    poll = InTree.poll


def offer(context, socket, drop):
    """Add the part that fits, or ask when several do."""
    node, side = socket.node, socket.identifier
    from . import bench_nodes
    bench = hasattr(node, 'thing')
    roles = bench_nodes.GOES if bench else grow.choices(node.role, side)
    if bench:
        side = f"{'OUT' if socket.is_output else 'IN'} {side}"
    settings = {'node': node.name, 'side': side, 'location': drop}
    if len(roles) == 1:
        bpy.ops.flow_sim.extend('EXEC_DEFAULT', role=roles[0], **settings)
        return

    def draw(menu, _context):
        col = menu.layout.column()
        col.operator_context = 'EXEC_DEFAULT'
        for role in roles:
            op = col.operator("flow_sim.extend", text=NODES[role].bl_label, icon=grow.ICONS[role])
            op.role = role
            for key, value in settings.items():
                setattr(op, key, value)
    title = f"{node.draw_label()} {socket.name} Goes To" if bench else f"{node.bl_label} Goes To" if side == 'OUT' else f"{node.bl_label} Comes From"
    context.window_manager.popup_menu(draw, title=title)


class FLOW_OT_extend(InTree, bpy.types.Operator):
    bl_idname = "flow_sim.extend"
    bl_label = "Add Next Part"
    node: StringProperty(options={'HIDDEN'})
    side: StringProperty(default='OUT', options={'HIDDEN'})
    role: StringProperty(options={'HIDDEN'})
    location: FloatVectorProperty(size=2, options={'HIDDEN'})

    @classmethod
    def description(cls, _context, props):
        return NODES[props.role].__doc__ if props.role in NODES else ""

    def execute(self, context):
        tree = context.scene.flow_net.tree
        source = tree.nodes.get(self.node) if tree else None
        bench = getattr(source, 'thing', None)
        if source is None or self.role not in NODES or not hasattr(source, 'part') and not bench:
            return {'CANCELLED'}
        for node in tree.nodes:
            node.select = False
        node = tree.nodes.new(NODES[self.role].bl_idname)
        node.select = True
        tree.nodes.active = node
        x, y = self.location
        if bench:       # from a pin on the breadboard to a new part in 3D
            way, _space, leg = self.side.partition(" ")
            if way == 'OUT':
                start, node.location = source.outputs[int(leg)], (x, y + 90)
                want = 'COIL' if self.role in model.COILED else 'POWER' if self.role == 'PUMP' else 'IN'
                end = next(s for s in node.inputs if s.identifier == want)
            else:
                start, end = next(s for s in node.outputs if s.identifier == 'OUT'), source.inputs[int(leg)]
                node.location = x - WIDTH, y + 35
        elif self.side == 'OUT':
            start = next(s for s in source.outputs if s.identifier == 'OUT')
            end = next(s for s in node.inputs
                       if s.bl_idname == start.bl_idname and s.identifier in {'IN', 'POWER'})
            node.location = (x, y + 90)     # its lower left socket near the pointer
        else:
            start = next(s for s in node.outputs if s.identifier == 'OUT')
            end = next(s for s in source.inputs if s.identifier == self.side)
            node.location = (x - WIDTH, y + 35)
        tree.links.new(start, end)
        if auto_mesh(context):
            try:
                if not bench and source.part is None:
                    give_mesh(context, source)
                    context.view_layer.update()
                give_mesh(context, node)
            except ValueError as err:
                self.report({'WARNING'}, f"No mesh was made: {err}")
        refresh(context.scene, True)
        return {'FINISHED'}


def auto_mesh(context):
    prefs = context.preferences.addons.get(__package__)
    return prefs is None or prefs.preferences.auto_mesh


class FLOW_OT_arrange(InTree, bpy.types.Operator):
    bl_idname = "flow_sim.arrange"
    bl_label = "Arrange"
    bl_description = "Check which meshes touch, then line up all nodes from left to right"

    def execute(self, context):
        try:
            refresh(context.scene, True)
        except ValueError as err:
            self.report({'WARNING'}, str(err))
        tree = ensure(context.scene)
        place(tree, list(tree.nodes), everything=True)
        show_all(context)
        return {'FINISHED'}


def show_all(context, made=(), tree=True, wait=0.1):
    """Fit the tree in every Sim editor on screen, and new objects in the Sim tab's 3D view."""
    names = [obj.name for obj in made]

    def fit():
        for window in bpy.context.window_manager.windows:
            for area in window.screen.areas:
                region = next(r for r in area.regions if r.type == 'WINDOW')
                space = area.spaces.active
                with bpy.context.temp_override(window=window, area=area, region=region):
                    if area.type == 'NODE_EDITOR' and space.tree_type == TREE and tree:
                        bpy.ops.node.view_all()
                    elif area.type == 'VIEW_3D' and names:
                        _look_at(space.region_3d, area, region,
                                 [bpy.data.objects[n] for n in names if n in bpy.data.objects])
    if context.window and not bpy.app.background:
        bpy.app.timers.register(fit, first_interval=wait)


def _look_at(view, area, region, objs):
    """Turn a 3D view to these objects, seen from the front and a little above."""
    if not objs or view.view_perspective == 'CAMERA':
        return
    spots = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    low, high = (Vector(f(p[k] for p in spots) for k in range(3)) for f in (min, max))
    view.view_rotation = Euler((1.25, 0.0, 0.35)).to_quaternion()
    view.view_location = (low + high) / 2
    flat = [view.view_rotation.inverted() @ (p - view.view_location) for p in spots]
    wide, tall = (max(abs(p[k]) for p in flat) for k in range(2))
    # The sidebar and toolbar lie over the view, so leave room for them.
    left, right = (sum(r.width for r in area.regions if r.type == kind and r.width > 1) for kind in ('TOOLS', 'UI'))
    shape = max(region.width - left - right, 100) / max(region.height, 1)
    view.view_distance = max(3.2 * max(wide / shape * 1.3, tall * 1.1) * max(shape, 1) ** 0.5,
                             8 * (high - low).length if len(objs) == 1 else 0)
    seen = 1.44 * view.view_distance / max(region.width, region.height)     # width of a pixel out there
    view.view_location += view.view_rotation @ Vector(((right - left) / 2 * seen, 0, 0))


OPERATORS = (FLOW_OT_node_add, FLOW_OT_node_fill, FLOW_OT_place, FLOW_OT_node_selected, FLOW_OT_node_mesh,
             FLOW_OT_arrange, FLOW_OT_extend, FLOW_OT_drag_begin, FLOW_OT_drag_end, FLOW_OT_drag)
_handle = None
_keys = []


def start():
    global _handle
    for step in ("FLOW_SIM_OT_drag_begin", "NODE_OT_link", "FLOW_SIM_OT_drag_end"):
        FLOW_OT_drag.define(step)
    FLOW_OT_place.define("FLOW_SIM_OT_node_add")
    move = FLOW_OT_place.define("TRANSFORM_OT_translate").properties
    move.view2d_edge_pan = move.remove_on_cancel = True
    for step in ("NODE_OT_attach", "FLOW_SIM_OT_node_fill"):
        FLOW_OT_place.define(step)
    bpy.app.handlers.depsgraph_update_post.append(_on_change)
    bpy.app.handlers.load_post.append(_on_load)
    if not bpy.app.background:
        _handle = bpy.types.SpaceNodeEditor.draw_handler_add(_on_draw, (), 'WINDOW', 'POST_PIXEL')
    keys = bpy.context.window_manager.keyconfigs.addon
    if keys:        # not there without a window
        table = keys.keymaps.new(name="Node Editor", space_type='NODE_EDITOR')
        _keys.append((table, table.keymap_items.new(FLOW_OT_drag.bl_idname, 'LEFTMOUSE',
                                                    'CLICK_DRAG', head=True)))


def stop():
    global _handle
    for table, item in _keys:
        table.keymap_items.remove(item)
    _keys.clear()
    for handlers, func in ((bpy.app.handlers.depsgraph_update_post, _on_change),
                           (bpy.app.handlers.load_post, _on_load)):
        if func in handlers:
            handlers.remove(func)
    for func in (_refresh, _open):
        if bpy.app.timers.is_registered(func):
            bpy.app.timers.unregister(func)
    _state['timer'] = False
    if _handle:
        bpy.types.SpaceNodeEditor.draw_handler_remove(_handle, 'WINDOW')
        _handle = None
