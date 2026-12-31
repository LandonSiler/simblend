# SPDX-License-Identifier: GPL-3.0-or-later
"""The menu of a click on a pin, a lead or a hole of the breadboard: adds parts there, wired up where the bench allows it."""
import math

import bpy
from bpy.props import EnumProperty, IntProperty, StringProperty

from . import bench, bench_make, boards, brain, wiring
from .canvas import ICONS

# key, label, text, what the pin must be able to do
READY = (
    ('LED', "LED with Series Resistor", "An LED from here to ground, with the resistor that limits its current", 'OUT'),
    ('BUTTON', "Push Button to Ground", "A button between this pin and ground. The internal pull-up resistor holds the pin high until you press it", 'PULL'),
    ('POT', "Potentiometer", "A potentiometer across the supply, with its wiper on this pin", 'ANALOG'),
    ('TEMPERATURE', "Temperature Sensor", "A TMP36 with its output on this pin, supplied from the board", 'ANALOG'),
    ('LIGHT', "Light Sensor", "A photoresistor module with its output on this pin, supplied from the board", 'ANALOG'),
    ('MOISTURE', "Soil Moisture Sensor", "A capacitive soil sensor with its output on this pin, supplied from the board", 'ANALOG'),
    ('MOTION', "Motion Sensor", "A PIR sensor with its output on this pin, supplied from the board", 'IN'),
    ('MOSFET', "MOSFET with Pull-Down", "A MOSFET with its gate on this pin, its source on ground and a 10k ohm pull-down resistor. "
                                        "Connect the load to its drain", 'OUT'),
    ('RAIL', "Connect to Power Rail", "A jumper wire to the matching rail of the breadboard", 'RAIL'),
)
COLUMNS = (("Basic", ('RESISTOR', 'CAPACITOR', 'INDUCTOR', 'DIODE', 'FUSE', 'POT', 'NPN', 'MOSFET', 'BUTTON', 'RELAY')),
           ("Loads", ('LED', 'LAMP', 'BUZZER', 'MOTOR')),
           ("Power", ('SUPPLY', 'BLOCK9V', 'FOURAA', 'LIPO')),
           ("Sensors", ('TEMPERATURE', 'LIGHT', 'DISTANCE', 'MOTION', 'MOISTURE', 'LEVEL', 'FLOW', 'PRESSURE', 'PH', 'PROBE', 'SALT')))
VALUES = (100.0, 150.0, 220.0, 330.0, 470.0, 680.0, 1000.0, 2200.0, 4700.0, 10000.0)
SOURCES = {'SUPPLY', 'BLOCK9V', 'FOURAA', 'LIPO'}


def _label(pin):
    return bench.legs(pin[0])[pin[1]][3].partition('.')[0]


def sources(table, five=False):
    """(supply pin or None, ground pin or None, volts) that parts on the bench can use. A board comes first.

    five: something that needs 5 V, which a 3.3 V board passes on from USB."""
    for obj in table.found:
        b = obj.flow_bench
        if b.kind == 'CONTROLLER':
            board = boards.BOARDS[b.board]
            rails = {}
            for k, p in enumerate(board.pins):
                if p.rail:
                    rails.setdefault(p.rail, k)
            plus = rails.get('V5' if board.logic > 4 else 'V3')
            if five:
                plus = rails.get('V5', rails.get('VIN', plus))
            if 'GND' in rails:
                return (obj, plus) if plus is not None else None, (obj, rails['GND']), board.logic
    for obj in table.found:
        if obj.flow_bench.kind in SOURCES:
            return (obj, 0), (obj, 1), obj.flow_part.volts
    return None, None, 5.0


def abilities(table, pin):
    """What a pin can do: OUT, IN, PULL, ANALOG, RAIL, GROUND. A strip can do what the pin of a board on it can."""
    if pin is None:
        return set()
    out = set()
    for obj, k in table.groups().get(table.group(pin), [pin]):
        b, label = obj.flow_bench, bench.legs(obj)[k][3].partition('.')[0]
        if b.kind == 'CONTROLLER':
            p = boards.BOARDS[b.board].pins[k]
            if p.gpio is not None and 'F' not in p.caps:
                out |= {'IN'} | ({'OUT'} if 'D' in p.caps and 'I' not in p.caps else set()) | ({'ANALOG'} if 'A' in p.caps else set()) | ({'PULL'} if boards.can(p, 'U') else set())
            elif p.rail:
                out |= {'GROUND', 'RAIL'} if p.rail == 'GND' else {'OUT', 'RAIL'}
        elif b.kind in SOURCES:
            out |= {'OUT', 'RAIL'} if label == '+' else {'GROUND', 'RAIL'}
    if 'GROUND' in out:
        out -= {'OUT', 'IN', 'PULL', 'ANALOG'}
    return out


def ready(table, pin):
    """The rows of READY that fit a pin."""
    can, (plus, ground, _volts) = abilities(table, pin), sources(table)
    on_rail = pin is not None and any(net[1:2] == ('RAIL',) and table.root(net) == table.group(pin) for net in table.pins)
    out = []
    for row in READY:
        key, need = row[0], row[3]
        if need not in can or key == 'RAIL' and on_rail:
            continue
        if key != 'RAIL' and (ground is None or need in {'IN', 'ANALOG'} and key != 'BUTTON' and plus is None):
            continue
        out.append(row)
    return out


def _leg_for(kind, can):
    """The lead of a new part that goes to the place."""
    labels = [leg.label for leg in bench.KINDS[kind].legs]
    if 'GROUND' in can and '-' in labels:
        return labels.index('-')
    for want in (('Out',) if can & {'ANALOG', 'IN'} else ()) + ('G', 'B', 'Coil'):
        if want in labels:
            return labels.index(want)
    return 0


def _put_there(table, kind, leg, holes):
    """Plug a part in so that one of its leads sits in one of these holes, and the others in empty strips. Returns it or None."""
    from .bench_view import ghost, loose
    if loose(kind) or not holes:
        return None
    info, best = bench.KINDS[kind], None
    for hx, hy in holes:
        tries = []
        if info.reach:
            tries = [(dx, dy) for dx in range(-9, 10) for dy in range(-9, 10) if 2 < math.hypot(dx, dy) < 9]
            tries = [(ghost(kind, hx, hy, hx + dx, hy + dy) if leg == 0 else ghost(kind, hx + dx, hy + dy, hx, hy),
                      abs(math.hypot(dx, dy) - info.reach) + (0.6 * abs(dy) if dx else 0)) for dx, dy in tries]
        else:
            for turn in range(4):
                spot = ghost(kind, 0, 0, turn=turn)
                x, y = bench.legs_of(kind, spot)[leg][:2]
                tries.append((ghost(kind, hx - x, hy - y, turn=turn), 0.5 * turn))
        for place, cost in tries:
            legs = bench.legs_of(kind, place)
            nets = [table.layout.net(*row[:2]) for row in legs]
            side = legs[leg][2]
            if any(net[0] == '' or net[1] == 'RAIL' or net in table.pins for net, row in zip(nets, legs) if row[2] != side) or not table.room.fits(place):
                continue
            cost += 5 * _covers(table, kind, place)
            if best is None or cost < best[0]:
                best = cost, place
    if best is None:
        return None
    p = best[1]
    return table.add(kind, p.x, p.y, p.x2, p.y2, turn=p.turn)


def _covers(table, kind, place):
    """How many parts a new one would lie on."""
    from .bench_view import _around
    x0, y0, x1, y1 = _around(place)
    return sum(a < x1 and x0 < c and b < y1 and y0 < d for a, b, c, d in
               (_around(o.flow_bench) for o in table.found if o.flow_bench.kind not in {'BOARD', 'WIRE', 'TERMINAL'}))


def attach(table, pin, hole, kind, leg=None):
    """Add a part with one lead at a pin, or at a hole of an empty strip. Returns it."""
    leg = _leg_for(kind, abilities(table, pin)) if leg is None else leg
    net = table.layout.net(*(hole or table.spot(pin)))
    holes = [h for h in table.layout.holes(net) if table.room.empty(*h)] if table.layout.boards and net[0] else []
    at = hole or table.spot(pin)
    made = _put_there(table, kind, leg, sorted((h for h in holes if table.layout.on_board(*h)), key=lambda h: math.dist(h, at)))
    if made is None:
        made = table.place(kind)
        if pin is None:         # an empty strip has no lead to join yet
            here = min((h for h in holes), key=lambda h: math.dist(h, at), default=None)
            if here is None:
                raise wiring.NoRoom("This strip has no empty hole left")
            start = table.hole_for((made, leg), here)
            table.add('WIRE', *start, *here, tint=table.tint(table.group((made, leg))))
        else:
            table.join((made, leg), pin)
    return made


def wire_up(table, pin, key):
    """Add one of READY at a pin. Returns the new part."""
    plus, ground, volts = sources(table, key == 'MOTION')
    if key == 'RAIL':
        table.rail(next((p for p in table.groups().get(table.group(pin), ()) if p[0].flow_part.role in {'MCU', 'GENERATOR', 'BATTERY'}), pin))
        return pin[0]
    if key == 'LED':
        label = _label(pin)
        volts = 3.3 if label.startswith('3V') else 5.0 if label == '5V' else pin[0].flow_part.volts if pin[0].flow_bench.kind in SOURCES else volts
        first = attach(table, pin, None, 'RESISTOR', 0)
        first.flow_part.resistance = next((v for v in VALUES if v >= (volts - 2.0) / 0.0125), VALUES[-1])
        made = attach(table, (first, 1), None, 'LED', 0)
        table.join((made, 1), ground)
        return made
    made = attach(table, pin, None, key, {'BUTTON': 0, 'MOSFET': 0}.get(key, 1))
    if key == 'BUTTON':
        table.join((made, 2), ground)
    elif key == 'MOSFET':
        table.join((made, 2), ground)
        down = attach(table, (made, 0), None, 'RESISTOR', 0)
        down.flow_part.resistance = 10000.0
        table.join((down, 1), ground)
    else:
        table.join((made, 0), plus)
        table.join((made, 2), ground)
    return made


def rules(table, pin, key):
    """Give the pins of a board that meet a new part a rule, where they have none and no program runs."""
    want = {'BUTTON': 'PULLUP', 'LED': 'HIGH'}.get(key)
    for obj, k in table.groups().get(table.group(pin), ()):
        if want and obj.flow_bench.kind == 'CONTROLLER' and brain.by_rules(obj):
            p = boards.BOARDS[obj.flow_bench.board].pins[k]
            if p.gpio is None or not boards.can(p, 'U' if want == 'PULLUP' else 'D'):
                continue
            rule = bench_make.rule(obj, p.label)
            if rule is None or rule.mode == 'INPUT':
                bench_make.rule(obj, p.label, True).mode = want


def of(table, name, leg, x, y):
    """(pin or None, hole or None) of what was clicked."""
    obj = table.scene.objects.get(name) if name else None
    if obj:
        return (obj, leg), None
    found = table.pins.get(table.layout.net(x, y))
    pin = min(found, key=lambda p: math.dist(table.spot(p), (x, y))) if found else None
    return pin, (x, y)


def open_menu(context, spot, obj=None, k=0):
    """Ask what to add at a place. obj, k: the lead that was clicked."""
    from . import bench_view, guide_text, pin_label
    table = wiring.Bench(context.scene)
    pin, _hole = of(table, obj.name if obj else "", k, *spot)
    coded = obj and obj.flow_bench.kind == 'CONTROLLER' and boards.BOARDS[obj.flow_bench.board].pins[k].gpio is not None
    where = table.layout.name(*spot)
    title = f"{obj.name}, {pin_label.lead_name(obj, k)}" if obj else f"Hole {where}" if where[:1].isdigit() else pin_label.rail_name(where) or "Hole"
    first = []
    if coded:
        first.append(("Open Program" if brain.maker_of(obj) else "Set Pin Rule", 'TUNE', 'RULE', ''))
    first.append(("Wire to a 3D Part", 'LINKS', 'LEAD', 'TERMINAL'))
    rows = [("This Pin" if coded else "Here", first)]
    wired = [(name, 'PLUS', 'READY', key) for key, name, *_row in ready(table, pin)]
    if wired:
        rows.append(("Add and Wire Up", wired))
    rows += [(head, [(bench.KINDS[kind].label, guide_text.page_of(kind), 'PART', kind) for kind in kinds]) for head, kinds in COLUMNS]
    bench_view.now.update(pick=None, note="", menu=dict(
        title=title, rows=rows, at=bench_view.now['mouse'] or (0, 0), place=(obj.name if obj else "", k, int(spot[0]), int(spot[1]))))
    bench_view.redraw()


def told(do, key):
    """What a row of the menu does."""
    if do == 'READY':
        return next(row[2] for row in READY if row[0] == key)
    if do == 'RULE':
        return "Choose what this pin does"
    return bench.KINDS[key].text


def _flow(rows, most):
    """Sections in columns of at most so many rows. A section stays in one piece where a column can hold it."""
    columns, free = [[]], most
    for head, items in rows:
        if free < (len(items) if len(items) < most else 3) + 1 and columns[-1]:
            columns.append([])
            free = most
        left = [(head, None), *((item[0], item) for item in items)]
        while left:
            if free < 1:
                columns.append([])
                free = most
            take = int(min(free, len(left)))
            columns[-1] += left[:take]
            left, free = left[take:], free - take
        free -= 0.5
        columns[-1].append(None)        # a gap
    return [c[:-1] if c and c[-1] is None else c for c in columns if c]


def draw(pen, room, ui, picked, menu=None, tell=told, hint="Click a part to add it here. Esc closes the menu"):
    """The menu as a white card, near the place that was clicked."""
    from . import guide_text
    from .bench_view import CYAN, ICE, INK, SOFT, WHITE, now
    menu = menu or now['menu']
    for scale in (1.0, 0.92, 0.84, 0.76, 0.68, 0.6, 0.5):
        s = ui * scale
        line, pad, size = 22 * s, 16 * s, 11.5 * s
        columns = _flow(menu['rows'], max((room[3] - room[1] - 16 * ui - 78 * s) / line, 4))
        wides = [max(pen.wide(row[0], size, 0, row[1] is None) + (0 if row[1] is None else 24 * s) for row in c if row) + 14 * s for c in columns]
        wide = max(sum(wides) + 14 * s * (len(columns) - 1) + 2 * pad, pen.wide(menu['title'], 13 * s, 0, True) + 2 * pad)
        if wide <= room[2] - room[0] - 16 * ui:
            break
    deep = max(sum(0.5 if row is None else 1 for row in c) for c in columns) * line
    tall = deep + 78 * s
    x = min(max(menu['at'][0] + 12 * ui, room[0] + 8 * ui), room[2] - wide - 8 * ui)
    y = min(max(menu['at'][1] - tall / 2, room[1] + 8 * ui), room[3] - tall - 8 * ui)
    for k in range(3):
        off = (2 + 3 * k) * ui
        pen.box(x - off + 2 * ui, y - off - 3 * ui, x + wide + off + 2 * ui, y + tall + off - 3 * ui, (0.1, 0.25, 0.4, 0.06), 12 * s)
    pen.box(x, y, x + wide, y + tall, (*WHITE, 0.99), 10 * s, (*CYAN, 0.9), (*ICE, 0.99))
    pen.spot(x, y, x + wide, y + tall, 'NOTHING')
    pen.text(x + pad, y + tall - 26 * s, menu['title'], 13 * s, (*INK, 1), True)
    pen.line([(x + pad, y + tall - 36 * s), (x + wide - pad, y + tall - 36 * s)], (*CYAN, 0.5))
    left, said = x + pad, ""
    for column, broad in zip(columns, wides):
        top = y + tall - 42 * s
        for row in column:
            if row is None:
                top -= line / 2
                continue
            top -= line
            text, item = row
            if item is None:
                pen.text(left, top + 7 * s, text, 10.5 * s, (*CYAN, 1), True)
                continue
            _name, icon, do, key = item
            lit = picked == ('ADD', (do, key), None)
            if lit:
                pen.box(left - 6 * s, top + 1 * s, left + broad - 4 * s, top + line - 1 * s, (*CYAN, 0.16), 6 * s, (*CYAN, 0.6))
                said = tell(do, key)
            pen.shape(guide_text.SYMBOLS.get(icon) or ICONS.get(icon, ()), left, top + 5 * s, 12 * s, (*(CYAN if lit else SOFT), 1))
            pen.text(left + 20 * s, top + 7 * s, text, size, (*INK, 1))
            pen.spot(left - 6 * s, top, left + broad - 4 * s, top + line, 'ADD', (do, key))
        left += broad + 14 * s
    pen.line([(x + pad, y + 30 * s), (x + wide - pad, y + 30 * s)], (*SOFT, 0.25))
    pen.text(x + pad, y + 12 * s, pen.fit(said or hint, 10.5 * s, wide - 2 * pad), 10.5 * s, (*SOFT, 1))


def choose(what):
    """A row of the menu was clicked."""
    from .bench_view import now
    menu, (do, key) = now['menu'], what
    now.update(menu=None, pick=None)
    name, leg, x, y = menu['place']
    bpy.ops.flow_sim.pin_add('INVOKE_DEFAULT', name=name, leg=leg, x=x, y=y, do=do, what=key)


class FLOW_OT_pin_add(bpy.types.Operator):
    bl_idname = "flow_sim.pin_add"
    bl_label = "Add at Pin"
    bl_description = "Add this part here"
    bl_options = {'INTERNAL'}
    name: StringProperty()
    leg: IntProperty()
    x: IntProperty()
    y: IntProperty()
    do: EnumProperty(items=[(key, key, "") for key in ('PART', 'READY', 'RULE', 'LEAD')])
    what: StringProperty()

    def invoke(self, context, _event):
        return self.execute(context)

    def execute(self, context):
        from . import bench_view as view
        table = wiring.Bench(context.scene)
        pin, hole = of(table, self.name, self.leg, self.x, self.y)
        if self.do == 'RULE':
            if pin is None:
                return {'CANCELLED'}
            view.open_rule(context, *pin)
            return {'FINISHED'}
        try:
            if self.do == 'READY':
                made = wire_up(table, pin, self.what)
                rules(table, pin, self.what)
            elif self.do == 'LEAD':
                here = table.hole_for(pin, table.spot(pin), False) if pin else hole
                made = table.add('TERMINAL', *here, tint=table.tint(table.group(pin)) if pin else None)
            else:
                made = attach(table, pin, hole if pin is None else None, self.what)
        except (wiring.NoRoom, ValueError) as err:
            view.now['note'] = str(err)
            view.redraw()
            context.view_layer.update()
            view.after(context, "Add at Pin")
            return {'FINISHED'}
        view.select(context, made)
        view.wake(context)
        view.after(context, f"Add {made.name}")
        if self.do == 'LEAD':
            view.choose_part(context, made)
        return {'FINISHED'}


CLASSES = (FLOW_OT_pin_add,)
