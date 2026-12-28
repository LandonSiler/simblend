# SPDX-License-Identifier: GPL-3.0-or-later
"""The parts on the breadboard as nodes in the Network, next to the parts in 3D.

Both editors show the same simulation. A node stands for something with obj.flow_bench, its sockets are the legs, and
its links are what strips and jumper wires join. The bench stays the truth: sync draws it, and apply turns what the user
drew or deleted since then into jumper wires and leads.
"""
import json

import bpy
from bpy.props import PointerProperty

from . import bench, boards, check, leads, model, nodes, wiring

FRAME = "Breadboard"
SKIN = (0.16, 0.3, 0.32)
STATE = "flow_bench_links"      # on the tree: what was drawn last
GOES = ('LOAD', 'LED', 'MOTOR', 'BUZZER', 'PUMP', 'RELAY', 'TRANSISTOR', 'RESISTOR', 'CABLE')     # what a pin can lead to in 3D


class FlowNodeBench(bpy.types.Node):
    """A part on the breadboard"""
    bl_idname = "FlowNodeBench"
    bl_label = "Breadboard Part"
    bl_icon = 'MESH_GRID'
    role = ""
    thing: PointerProperty(type=bpy.types.Object)

    @classmethod
    def poll(cls, tree):
        return tree.bl_idname == nodes.TREE

    def init(self, _context):
        self.width, self.use_custom_color, self.color = nodes.WIDTH, True, SKIN

    def copy(self, _original):
        self.thing = None

    def draw_label(self):
        return self.thing.name if self.thing else self.bl_label

    def draw_buttons(self, context, layout):
        draw_node(self, context, layout)


draw_node = None        # set by the add-on


def bench_nodes(tree):
    return {n.thing: n for n in tree.nodes if getattr(n, 'thing', None)}


def shown(scene):
    """What gets a node: all but breadboards, jumper wires and leads, which are links here."""
    return [o for o in bench.parts(scene) if o.flow_bench.kind not in {'WIRE', 'TERMINAL', 'BOARD'}]


def _hub(pins):
    """The pin that the links of a group start from: what feeds it, or else a pin that drives or tells."""
    def rank(pin):
        obj, k = pin
        role, side = obj.flow_part.role, bench.legs(obj)[k][2]
        return ({'MCU': 0, 'GENERATOR': 1, 'BATTERY': 1}.get(role, 2 if side == bench.OUT else 3), obj.name, k)
    # An input of a board is where a sensor leads to, so there the sensor comes first.
    source = next((p for p in sorted(pins, key=rank) if p[0].flow_part.role == 'SENSOR' and bench.legs(p[0])[p[1]][2] == bench.OUT), None)
    return source or min(pins, key=rank)


def links_of(scene, only=None):
    """[((name, leg), (name, leg or side))] of the bench as it is. Sides of parts in the Network are words."""
    out = []
    for pins in wiring.Bench(scene).groups().values():
        real = [p for p in pins if p[0].flow_bench.kind != 'TERMINAL' and (only is None or p[0] in only)]
        if not real:
            continue
        hub, seen = _hub(real), set()
        for obj, k in real:
            if obj == hub[0]:
                continue
            twin = obj.name, bench.legs(obj)[k][2]      # both feet of a button are one
            if obj.flow_bench.kind == 'BUTTON' and twin in seen:
                continue
            seen.add(twin)
            out.append(((hub[0].name, hub[1]), (obj.name, k)))
        for obj, _k in pins:
            target = leads.goes_to(obj)
            if target and (only is None or target in only):
                side = leads.end_of(target, obj.flow_bench.out_side)
                out.append(((hub[0].name, hub[1]), (target.name, 'IN' if side == 'AUTO' else side)))
    return sorted(set(out), key=str)


# ---- from the bench to the nodes

def _sockets(node):
    """One socket on each side for every leg, so that a link can go either way."""
    b = node.thing.flow_bench
    want = f"{b.kind} {b.board if b.kind == 'CONTROLLER' else ''}"
    if node.get('flow_legs') == want:
        return
    node.inputs.clear()
    node.outputs.clear()
    kind = nodes.SOCKETS['ELECTRIC']
    for k, name in enumerate(wiring.leg_names(b.kind, b.board)):
        node.inputs.new(kind, name, identifier=str(k), use_multi_input=True)
        node.outputs.new(kind, name, identifier=str(k))
    node['flow_legs'] = want


def _target(tree, name, held):
    obj = bpy.data.objects.get(name)
    return held.get(obj) if obj else None


def sync(scene, tree):
    """Make the nodes and links show the bench."""
    things, have = shown(scene), {}
    for node in list(tree.nodes):
        if isinstance(node, FlowNodeBench) and (node.thing not in things or node.thing in have):
            tree.nodes.remove(node)
        elif isinstance(node, FlowNodeBench):
            have[node.thing] = node
    frame = tree.nodes.get(FRAME)
    if not things:
        if frame:
            tree.nodes.remove(frame)
        tree[STATE] = "[[], []]"
        return
    if frame is None:
        frame = tree.nodes.new('NodeFrame')
        frame.name, frame.label, frame.use_custom_color, frame.color = FRAME, FRAME, True, (0.1, 0.2, 0.22)
        frame.label_size = 24
        frame.select = False
    fresh = []
    for obj in things:
        if obj not in have:
            node = have[obj] = tree.nodes.new(FlowNodeBench.bl_idname)
            node.thing, node.parent, node.select = obj, frame, False
            fresh.append(node)
        _sockets(have[obj])
    parts, want = nodes.part_nodes(tree), links_of(scene)
    ends, order = {}, _ranks([o.name for o in have], want)
    for start, end in want:
        # All links go the same way round, because Blender puts an error mark on links that go in a circle.
        if not isinstance(end[1], str) and (order[end[0]], end[0]) < (order[start[0]], start[0]):
            start, end = end, start
        one = have[bpy.data.objects[start[0]]].outputs[start[1]]
        if isinstance(end[1], str):
            node = _target(tree, end[0], parts)
            two = node and _entry(node, end[1])
        else:
            two = have[bpy.data.objects[end[0]]].inputs[end[1]]
        if two:
            ends[one.as_pointer(), two.as_pointer()] = one, two
    for link in list(tree.links):
        if not (isinstance(link.from_node, FlowNodeBench) or isinstance(link.to_node, FlowNodeBench)):
            continue
        if ends.pop((link.from_socket.as_pointer(), link.to_socket.as_pointer()), None) is None:
            tree.links.remove(link)
    for one, two in ends.values():
        one.hide = two.hide = False
        tree.links.new(two, one)
    for obj, node in have.items():
        node['flow_thing'] = obj.name
        _show(node, obj)
    if fresh:
        _place(tree, fresh, have, want, len(fresh) == len(have))
    tree[STATE] = json.dumps([_drawn(tree), sorted(o.name for o in have)])


def _entry(node, side):
    if side == 'OUT':       # a link has to end in an input
        return next((s for s in node.inputs if s.identifier == 'IN'), None)
    want = 'POWER' if node.role == 'PUMP' else side
    return next((s for s in node.inputs if s.identifier == want), None)


def _show(node, obj):
    """Hide the sockets that nobody needs."""
    legs, big = bench.legs(obj), obj.flow_bench.kind == 'CONTROLLER'
    ruled = {p.name for p in obj.flow_bench.pins if p.mode != 'INPUT'} if big else ()
    for k, (_x, _y, side, _label) in enumerate(legs):
        one, two = node.inputs[k], node.outputs[k]
        used = one.is_linked or two.is_linked
        pin = boards.BOARDS[obj.flow_bench.board].pins[k] if big else None
        keep = pin.label in ruled or pin.label in {'5V', '3V3', 'GND'} if big else True
        left = not big and side in {bench.IN, bench.COIL} and obj.flow_part.role not in {'GENERATOR', 'BATTERY'}
        for socket, mine in ((one, left), (two, not left)):
            hide = not socket.is_linked and (used or not keep or not mine)
            if socket.hide != hide:
                socket.hide = hide


def _tall(node):
    return 70 + 23 * sum(not s.hide for s in (*node.inputs, *node.outputs)) + 40


def _ranks(names, want):
    """How many links each part is away from a board or supply."""
    first = [n for n in names if bpy.data.objects[n].flow_part.role in {'MCU', 'GENERATOR', 'BATTERY'}]
    rank = dict.fromkeys(first or names[:1], 0)
    todo = list(rank)
    for name in todo:
        for a, b in want:
            for one, two in ((a, b), (b, a)):
                # Nearly everything hangs on ground, which tells nothing about the order
                if one[0] == name and two[0] in names and two[0] not in rank and not _is_ground(a):
                    rank[two[0]] = rank[name] + 1
                    todo.append(two[0])
    return {name: rank.get(name, 1) for name in names}


def _place(tree, fresh, have, want, everything):
    """Boards and supplies first, then along the links. Above the Network, so that both have room."""
    step = nodes.WIDTH + nodes.ROW
    names = {o.name: n for o, n in have.items()}
    if not everything:
        old = [n for n in have.values() if n not in fresh]
        for node in fresh:
            near = [names[a[0]] for a, b in want if b[0] == node.thing.name and a[0] in names and names[a[0]] in old]
            x, y = (near[0].location if near else (max(n.location.x for n in old) - step, max(n.location.y for n in old)))
            x += step
            while any(abs(n.location.x - x) < nodes.WIDTH and y - _tall(node) < n.location.y and n.location.y - _tall(n) < y for n in old):
                y -= 40
            node.location = x, y
            old.append(node)
        return
    columns = {}
    for name, k in _ranks(list(names), want).items():
        columns.setdefault(k, []).append(names[name])
    parts = [n for n in tree.nodes if getattr(n, 'part', None)]
    top = max((n.location.y for n in parts), default=0.0) + 120
    left = min((n.location.x for n in parts), default=0.0)
    high = max(sum(_tall(n) + 40 for n in column) for column in columns.values())
    for k, column in sorted(columns.items()):
        y = top + high
        for node in column:
            node.location = left + k * step, y
            y -= _tall(node) + 40


def _is_ground(pin):
    obj = bpy.data.objects.get(pin[0])
    return obj and isinstance(pin[1], int) and bench.legs(obj)[pin[1]][3].partition('.')[0] in wiring.GROUND


# ---- from the nodes to the bench

def _drawn(tree):
    """The links of bench nodes as [name, leg, name, leg or side]."""
    out = []
    for link in tree.links:
        ends = []
        for node, socket in ((link.from_node, link.from_socket), (link.to_node, link.to_socket)):
            thing = getattr(node, 'thing', None)
            part = getattr(node, 'part', None)
            ends.append([thing.name, int(socket.identifier)] if thing else [part.name, socket.identifier] if part else None)
        if None not in ends and (getattr(link.from_node, 'thing', None) or getattr(link.to_node, 'thing', None)):
            out.append([*ends[0], *ends[1]])
    return sorted(out, key=str)


def apply(scene, tree):
    """Bring what the user drew, cut or deleted among the nodes to the bench. Returns whether something changed."""
    drawn, names = json.loads(tree.get(STATE, "[[], []]"))
    if not names:
        return False
    objects, now = scene.objects, _drawn(tree)
    held = {n.thing.name for n in tree.nodes if getattr(n, 'thing', None)}
    # A node whose part is gone was not deleted by the user. A new part can have the same name already.
    gone = {n.get('flow_thing') for n in tree.nodes if isinstance(n, FlowNodeBench) and n.thing is None}
    lost = [objects[n] for n in names if n not in held and n not in gone and n in objects and bench.is_bench(objects[n])]
    table, done = wiring.Bench(scene), bool(lost)
    if lost:
        table.remove(lost)
    for row in (r for r in drawn if r not in now and r[0] not in gone and r[2] not in gone):
        a, b = _pins(objects, row)
        if None in (a, b):
            continue
        if isinstance(b[1], str) or isinstance(a[1], str):
            pin, (target, _side) = (a, b) if isinstance(b[1], str) else (b, a)
            table.remove([o for o, _k in table.groups().get(table.group(pin), ())
                          if o.flow_bench.kind == 'TERMINAL' and leads.goes_to(o) == target])
        elif not table.part(a, b):
            table.look()        # they share a strip, so the link comes back
        done = True
    for row in (r for r in now if r not in drawn):
        a, b = _pins(objects, row)
        if None in (a, b):
            continue
        try:
            if isinstance(b[1], str) or isinstance(a[1], str):
                pin, (target, side) = (a, b) if isinstance(b[1], str) else (b, a)
                if leads.fits(target) or target.flow_part.role == 'PUMP':
                    if target.flow_part.role == 'PUMP':
                        target.flow_part.powered = True
                    table.lead(pin, target, side)
            else:
                table.join(a, b)
        except ValueError as err:
            print("Breadboard:", err)
        done = True
    return done


def _pins(objects, row):
    out = []
    for name, leg in (row[:2], row[2:]):
        obj = objects.get(name)
        out.append((obj, leg) if obj and (isinstance(leg, str) or bench.is_bench(obj)) else None)
    return out


def mark(scene, tree):
    """Color what the circuit check found something about."""
    rows = check.rows(scene.flow_net)
    ours = [tuple(round(x, 3) for x in c) for c in (SKIN, *nodes.MARKS.values())]
    for obj, node in bench_nodes(tree).items():
        want = nodes.MARKS.get(check.level(rows, obj.name), SKIN)
        now = tuple(round(x, 3) for x in node.color)
        if now in ours and now != tuple(round(x, 3) for x in want):
            node.color = want


CLASSES = (FlowNodeBench,)
