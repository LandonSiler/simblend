# SPDX-License-Identifier: GPL-3.0-or-later
"""The page of the Chemistry tab about the part that is selected in the scene: what is dissolved in it right now, its pH, what reacts, and its settings."""
import math

import bpy
import numpy as np

from . import added, chemistry, clock, config_pages, display, elements, guide, holo, matter, model, packs, reactor
from .forms import scroll_bar
from .guide import CYAN, INK, SOFT, WARM, WHITE, _mix, _smooth

HOLDS = {'TANK', 'SUPPLY', 'PIPE'}
GREEN, VIOLET, AMBER = (0.1, 0.68, 0.5), (0.55, 0.4, 0.95), (0.95, 0.62, 0.1)
AIR = {'O2', 'N2'}
NAMES = {'H+': "makes it acidic", 'OH-': "hydroxide, makes it basic", 'CO2': "carbon dioxide", 'HCO3-': "bicarbonate", 'CO32-': "carbonate", 'H3PO4': "phosphoric acid",
         'H2PO4-': "phosphate", 'HPO42-': "phosphate", 'PO43-': "phosphate", 'HSO4-': "bisulfate", 'SO42-': "sulfate", 'NH4+': "ammonium", 'NH3': "ammonia",
         'CH3COOH': "acetic acid", 'CH3COO-': "acetate", 'C6H8O7': "citric acid", 'C6H7O7-': "citrate", 'C6H6O72-': "citrate", 'C6H5O73-': "citrate", 'HClO': "hypochlorous acid",
         'ClO-': "hypochlorite", 'MnO4-': "permanganate", 'S2O32-': "thiosulfate", 'S4O62-': "tetrathionate", 'Ba2+': "barium", 'Pb2+': "lead", 'HNO2': "nitrous acid",
         'NO2-': "nitrite", 'H2S': "hydrogen sulfide", 'HS-': "sulfide", 'H2SO3': "sulfur dioxide in water", 'HSO3-': "bisulfite", 'SO32-': "sulfite", 'H4SiO4': "silica in water",
         'H3SiO4-': "silicate", 'C3H6O3': "lactic acid", 'C3H5O3-': "lactate"}
SCALE = ((0, (0.90, 0.20, 0.28)), (3, (0.97, 0.45, 0.22)), (5, (0.95, 0.76, 0.22)), (7, (0.18, 0.74, 0.50)), (9, (0.14, 0.64, 0.84)), (11, (0.32, 0.42, 0.94)), (14, (0.52, 0.28, 0.80)))
_kept = {}


def tone_of(ph):
    return tuple(float(np.interp(ph, [r[0] for r in SCALE], [r[1][k] for r in SCALE])) for k in range(3))


def says(ph):
    return "Strongly acidic" if ph < 3 else "Acidic" if ph < 6 else "About neutral" if ph <= 8 else "Basic" if ph <= 11 else "Strongly basic"


# ---- what is known about a part

def vessel(obj):
    """What holds the fluid that a part has to do with: itself, or the tank that it works in. None if there is none."""
    if obj is None:
        return None
    part = obj.flow_part
    if part.role in HOLDS:
        return obj
    other = part.watch if part.role in {'CELL', 'SENSOR'} else part.heats if part.role in {'LOAD', 'RESISTOR'} else None
    return other if other and other.flow_part.role in HOLDS else None


def others(scene):
    """Everything in the scene that holds fluid, tanks first."""
    found = [o for o in model.parts_in(scene) if o.flow_part.role in HOLDS]
    return sorted(found, key=lambda o: (o.flow_part.role == 'PIPE', o.name))


def _start(obj):
    """What a tank or supply begins with, before anything has run: (grams in each liter, pH, temperature)."""
    part = obj.flow_part
    key = 'START', obj.name, part.celsius, tuple((c.name, c.grams) for c in part.contents)
    if key not in _kept:
        grams, celsius, ph = reactor.begins({c.name.strip(): c.grams for c in part.contents if c.name.strip() and c.grams > 0}, part.celsius)
        _keep(key, (grams, ph, celsius))
    return _kept[key]


def _keep(key, value):
    if len(_kept) > 60:
        _kept.clear()
    _kept[key] = value


def read(obj):
    """What is in a part at the frame that shows: grams (of each family, solid or chemical in a liter), ph, celsius, ran (whether that is a result), and more."""
    scene = bpy.context.scene
    net, frame = scene.flow_net, clock.frame(scene)
    out = {'grams': {}, 'ph': None, 'celsius': None, 'ran': False, 'life': {}, 'color': None, 'fill': None, 'gallons': None, 'known': net.chem_library}
    field = net.fluid_field
    if field and obj.name in list(field.get('flow_part_names', ())):
        table, mixture, life = display.table_of(field)
        start, count = display.span(field)
        if count and len(table):
            k, f = list(field['flow_part_names']).index(obj.name), int(np.clip(frame - start, 0, len(table) - 1))
            row = dict(zip(display.COLUMNS, table[f, k]))
            out['ran'] = True
            if obj.flow_part.role != 'SUPPLY':
                out['gallons'] = float(row['store']) / display.GALLON
            if obj.flow_part.role == 'TANK':
                out['fill'] = float(row['fill'])
            names = list(field.get('flow_chemicals', ()))
            if mixture is not None:
                grams = dict(zip(names, mixture[f, k].tolist()))
                out['known'] = '~pH' in grams
                if '~pH' in grams:
                    out.update(ph=grams['~pH'], celsius=grams['~C'], color=(grams['~R'], grams['~G'], grams['~B']))
                out['grams'] = {n: g for n, g in grams.items() if n[0] != '~' and g > 0}
            if life is not None:
                out['life'] = {text.split('|')[0]: float(v) for text, v in zip(field['flow_readouts'], life[f, k]) if v >= 0}
                if out['ph'] is None:
                    out['ph'] = out['life'].get('ph')
            if out['known'] and out['life'].get('settled'):
                run = display._running(field)
                sim = getattr(run, 'sim', None)
                part = sim.parts['FLUID'].get(obj.name) if sim else None
                heap = sorted(((n * reactor.weigh(k_), k_) for k_, n in getattr(part, 'still', {}).items() if k_ in matter.SOLIDS and n > 0), reverse=True)
                out['heap'] = [k_ for _g, k_ in heap[:3]]
            if mixture is not None:
                return out
    if obj.flow_part.role in {'TANK', 'SUPPLY'} and net.chem_library and (obj.flow_part.contents or not out['ran']):
        grams, ph, celsius = _start(obj)
        out.update(grams=grams, ph=ph, celsius=celsius, known=True)
    elif obj.flow_part.role in {'TANK', 'SUPPLY'} and not out['grams']:
        out['grams'] = {c.name: c.grams for c in obj.flow_part.contents if c.name.strip()}
    if obj.flow_part.role == 'TANK' and out['fill'] is None:
        out['fill'] = obj.flow_part.fill / 100
    return out


def species(found):
    """What is dissolved, most first: [(ion or molecule, mol in a liter, grams in a liter)]. The families are shared out by the pH."""
    grams = found['grams']
    if not found['known'] or found['ph'] is None:
        return [(k, None, g) for k, g in sorted(grams.items(), key=lambda r: -r[1]) if g >= 1e-4]
    key = 'SPECIES', round(found['ph'], 2), round(found['celsius'], 1), tuple(sorted((k, float(f"{g:.3g}")) for k, g in grams.items()))
    if key not in _kept:
        families = [k for k in grams if k in matter.FAMILIES]
        rows, plain = [], (10.0 ** -found['ph'], 10.0 ** (found['ph'] - 14))
        if families:
            water = reactor.Water(families)
            water.setup(np.array([found['celsius']]))
            total = np.array([[grams[k] / reactor.weigh(k) for k in families]])
            ph, c = water.solve(total, np.array([found['ph']]))
            plain = tuple(float(v[0]) for v in water.plain(ph))
            rows = [(label, float(n)) for label, n in zip(water.labels, c[0])]
        rows += list(zip(('H+', 'OH-'), plain))
        rows = [(k, n, n * chemistry_mass(k)) for k, n in rows if n >= 1e-6]
        rows += [(k, g / reactor.weigh(k), g) for k, g in grams.items() if k not in matter.FAMILIES and k not in matter.SOLIDS and g > 1e-5]
        _keep(key, sorted(rows, key=lambda r: -r[1]))
    return _kept[key]


def chemistry_mass(label):
    """g/mol of an ion or molecule."""
    return sum(chemistry.ATOMS[k] * n for k, n in matter.bare(label)[0].items())


def _has(name, found):
    """Whether a chemical, or what it turns into in water, is here."""
    grams = found['grams']
    parts = matter.CHEMICALS[name][1] if name in matter.CHEMICALS else {name: 1}
    return all(grams.get(k, 0) > 1e-9 or k in matter.SOLIDS and k in found.get('heap', ()) for k in parts)


def ingredients(obj, found):
    """The chemicals that were put into this part, or that flowed here from another one."""
    own = [matter.find(c.name.strip()) for c in obj.flow_part.contents if c.grams > 0]
    out = list(dict.fromkeys(k for k in own if k))
    if found['ran'] and found['known']:
        for other in others(bpy.context.scene):
            for c in other.flow_part.contents:
                key = matter.find(c.name.strip())
                if key and c.grams > 0 and key not in out and _has(key, found):
                    out.append(key)
    return out


def reactions(here):
    """Numbers of the reactions of the library that these chemicals can do with each other, those that need most of them first."""
    from . import chem_view as view
    have, rows = set(here) | {'H2O'} | AIR, []
    for k, (one, left, _right) in enumerate(view.links()):
        needs = (set(left) | set(view._helpers(one))) - {'H2O'}
        if one[2] != 'CELL' and needs - AIR and needs <= have:
            rows.append((-len(needs - AIR), k))
    return [k for _n, k in sorted(rows)]


# ---- the page

def mark():
    """Changes when the page has to be drawn again."""
    obj, scene = config_pages.selected(), bpy.context.scene
    holds = vessel(obj)
    if holds is None:
        return obj.name if obj else None, len(others(scene))
    found = read(holds)
    amounts = tuple(f"{v:.3g}" for v in (*found['grams'].values(), *found['life'].values(), found['ph'] or 0, found['celsius'] or 0, found['fill'] or 0, found['gallons'] or 0))
    return obj.name, holds.name, amounts, tuple(config_pages.digest(_settings(obj, holds)))


def _amount(grams):
    return f"{grams:.3g} g/L" if grams >= 0.0995 else f"{grams * 1000:.3g} mg/L" if grams >= 1e-4 else f"{grams * 1e6:.2g} µg/L"


def _moles(n):
    return f"{n:.3g} mol/L" if n >= 0.0995 else f"{n * 1000:.3g} mmol/L" if n >= 1e-4 else f"{n * 1e6:.2g} µmol/L"


def _shade(color):
    return tuple(1.055 * min(max(float(v), 0.0), 1.0) ** (1 / 2.4) - 0.055 if v > 0.0031308 else 12.92 * max(float(v), 0.0) for v in color)


def draw(view, under, over, body, front, items, room, region, ui):
    """The whole page. Gives back where it may draw."""
    x0, y0, x1, y1 = room
    now, scene = view.now, bpy.context.scene
    obj = config_pages.selected()
    holds = vessel(obj)
    if holds is None:
        return _nothing(view, body, front, items, obj, room, region, ui)
    kind = config_pages._kind(obj)
    found = read(holds)
    if holds != obj:
        line = f"{kind} in {holds.name}, whose water is shown here"
    elif found['ran']:
        line = f"{kind}. What is in it at this moment"
    else:
        line = f"{kind}. This is how it starts. Turn on Live or press Calculate to see it change"
    page = ("", "", 'flow_sim.extensions', (('page', config_pages.PART),), "")
    bar = view._top(items, room, ui, obj.name, line, [("All Its Settings", 'TUNE', 'DO', page, CYAN)])
    edge, gap, high = 28 * ui, 18 * ui, bar - 18 * ui
    top = high + now['scroll']
    age = now['clock'] - now['opened']
    tall = _hero(under, over, holds, found, x0 + edge, top, x1 - edge, age, now['clock'], ui, high - y0 < 420 * ui)
    y = top - tall - gap
    rows = species(found)
    here = ingredients(holds, found)
    count = max(min(int((x1 - x0 - 2 * edge + gap) / (310 * ui)), 3), 1)
    each = (x1 - x0 - 2 * edge - gap * (count - 1)) / count
    blocks = [_composition(view, front, rows, found, each, ui), *view.form.panels(front, _settings(obj, holds), 'NET', each, ui, region, (y0, high))]
    after = next((k for k, one in enumerate(blocks) if one[0] == "Conditions"), 0) + 1         # what goes in stays near the top
    blocks.insert(after, _reacting(view, body, front, holds, here, found, each, ui))
    long = guide.columns(body, front, blocks, x0 + edge, each, gap, min(count, len(blocks)), y0, y, age, 0.0, ui)
    now['most'] = max(tall + gap + long + edge - (high - y0), 0.0)
    scroll_bar(now, items, x1, y0, high, ui)
    return x0, y0, x1, bar


def _nothing(view, body, front, items, obj, room, region, ui):
    x0, y0, x1, y1 = room
    now, scene = view.now, bpy.context.scene
    bar = view._top(items, room, ui, obj.name if obj else "Selected Part", "It holds no fluid, so there is no chemistry in it" if obj else "Click a tank, a supply or a pipe in the 3D view", [])
    found = others(scene)
    lines = [('CHIPS', "In this scene", [(o.name, False, 'SELECT', o.name) for o in found])] if found else [('TEXT', "Nothing in this scene holds fluid yet.")]
    lines += [('TEXT', "Choose one to see what is dissolved in it, its pH and temperature, what reacts, and to change what goes in.")]
    plans = [("Tanks, supplies and pipes" if found else "Start with a tank", "選択", 'TARGET', GREEN, lines)]
    if not found:
        plans[0][4].append(('ACT', [("Pick Chemicals", 'CHEMICAL', 'GROUP', 'ALL'), ("Pick a Reaction", 'LINKS', 'GROUP', 'KINDS')]))
    edge, high = 28 * ui, bar - 18 * ui
    each = min(x1 - x0 - 2 * edge, 620 * ui)
    tall = guide.columns(body, front, view.form.panels(front, plans, 'NET', each, ui, region, (y0, high)), x0 + edge, each, 0, 1, y0, high, now['clock'] - now['opened'], now['scroll'], ui)
    now['most'] = max(tall + 30 * ui - (high - y0), 0.0)
    scroll_bar(now, items, x1, y0, high, ui)
    return x0, y0, x1, bar


def _facts(obj, found):
    life, out = found['life'], []
    if found['celsius'] is not None:
        out.append(("Temperature", f"{found['celsius'] * 1.8 + 32:.0f} °F ({found['celsius']:.0f} °C)"))
    if found['gallons'] is not None:
        out.append(("Holds", f"{display._num(found['gallons'])} gal" + (f" ({found['fill']:.0%})" if found['fill'] is not None else "")))
    if 'conduct' in life:
        out.append(("Conducts", f"{display._num(life['conduct'])} mS/cm"))
    if life.get('gas_psi', 0) > 0.005:
        out.append(("Gas presses with", f"{display._num(life['gas_psi'])} psi"))
    if life.get('fizz', 0) > 0:
        out.append(("Gas made", f"{display._num(life['fizz'])} L/min"))
    if life.get('cloud', 0) > 0:
        out.append(("Solids afloat", _amount(life['cloud'])))
    if life.get('settled', 0) > 0:
        out.append(("On the bottom", f"{display._num(life['settled'])} g" + (f" {matter.pretty(found['heap'][0])}" if found.get('heap') else "")))
    return out


def _hero(under, over, obj, found, x0, top, x1, age, clock, ui, low=False):
    """The vessel as a hexagon that is as full as it is, the pH on its scale, and the other values. Returns its height."""
    ph = found['ph']
    tone = tone_of(ph) if ph is not None else CYAN
    facts, pad, r = _facts(obj, found), (15 if low else 22) * ui, (45 if low else 54) * ui
    left = x0 + pad + 2 * r + 26 * ui
    wide = x1 - left - pad
    count = max(int(wide / (128 * ui)), 1)
    lines = math.ceil(len(facts) / count)
    tall = max(2 * r + 2 * pad, (86 if low else 100) * ui + lines * 38 * ui)
    y0 = top - tall
    come = _smooth(age / 0.4)
    under.fade = over.fade = come
    holo.panel(under, x0, y0, x1, top, tone, ui, 0.18, 14, sweep=age / 0.8 if age < 0.8 else None)
    cx, cy = x0 + pad + r, top - tall / 2
    holo.cell(under, cx, cy, r, tone, 0.3, clock, 0.06)
    fill, ring = min(max(found['fill'] if found['fill'] is not None else 1.0, 0.0), 1.0) * come, holo.hexagon(cx, cy, r * 0.86)
    paint = _shade(found['color']) if found['color'] else (0.62, 0.85, 0.96)
    if fill > 0.004:
        level, pool = cy - r * 0.86 + 2 * r * 0.86 * fill, []
        for m in range(6):
            (ax, ay), (bx, by) = ring[m - 1], ring[m]
            if (ay <= level) != (by <= level):
                pool.append((ax + (bx - ax) * (level - ay) / (by - ay), level))
            if by <= level:
                pool.append((bx, by))
        if len(pool) > 2:
            under.fan(pool, (*_mix(paint, WHITE, 0.15), 0.85), low=(*_mix(paint, tone, 0.35), 0.75))
    text = f"{ph:.1f}" if ph is not None else f"{fill:.0%}"
    over.text(cx - over.wide(text, 25 * ui, 0, True) / 2, cy - 6 * ui, text, 25 * ui, (*INK, 1), True)
    small = "pH" if ph is not None else "FULL"
    over.text(cx - over.wide(small, 9 * ui, 0, True) / 2, cy - 21 * ui, small, 9 * ui, (*_mix(tone, INK, 0.5), 1), True)
    y = top - pad - 12 * ui
    if ph is not None:
        over.text(left, y, says(ph), 15 * ui, (*INK, 1), True)
        bar, n = y - 25 * ui, 42
        for k in range(n):
            a, b = left + wide * k / n, left + wide * (k + 1) / n
            under.box(a, bar, b, bar + 8 * ui, (*tone_of(14 * (k + 0.5) / n), 1))
        for value in range(0, 15, 2 if wide > 220 * ui else 7):
            px, word = left + wide * value / 14, str(value)
            under.line([(px, bar - 3 * ui), (px, bar)], (*SOFT, 0.7))
            over.text(min(max(px - over.wide(word, 8.5 * ui) / 2, left), left + wide - over.wide(word, 8.5 * ui)), bar - 14 * ui, word, 8.5 * ui, (*SOFT, 1))
        px = left + wide * min(max(ph, 0), 14) / 14
        holo.glow_dot(under, px, bar + 4 * ui, 15 * ui, tone, 0.55)
        over.circle(px, bar + 4 * ui, 7.5 * ui, (*WHITE, 1), 22)
        over.circle(px, bar + 4 * ui, 5 * ui, (*_mix(tone, INK, 0.1), 1), 20)
        y = bar - 48 * ui
    else:
        over.text(left, y, "What is in it", 15 * ui, (*INK, 1), True)
        y -= 40 * ui
    each = wide / count
    for k, (label, value) in enumerate(facts):
        holo.readout(over, left + (k % count) * each, y - (k // count) * 38 * ui, label, value, tone, ui, 12, each - 10 * ui)
    under.fade = over.fade = 1.0
    return tall


def _link(label):
    """The page that tells more about an ion or molecule: (action, what), or None."""
    bare, charge = matter.bare(label) if label in matter.ONES else ({}, 0)
    if label in {'H+', 'OH-'}:
        return ('ELEMENT', 'H') if label == 'H+' else None
    if charge and len(bare) == 1 and elements.find(next(iter(bare))):
        return 'ELEMENT', next(iter(bare))
    key = matter.find(label)
    return ('CHEM', key) if key else None


def _composition(view, front, rows, found, wide, ui):
    """The panel with what is dissolved, as blocks of guide.columns()."""
    inner, step = wide - 32 * ui, 39 * ui
    air = [r for r in rows if r[0] in AIR]
    rows = [r for r in rows if r[0] not in AIR]
    more, rows = len(rows) - 12, rows[:12]
    most = max((r[1] if r[1] is not None else r[2] for r in rows), default=1) or 1
    notes = []
    if not found['grams'] or all(k in AIR | {'Carbonate'} for k in found['grams']) and len(rows) < 6:
        notes.append("Clean water, with nothing but a little air in it." if found['known'] else "No chemicals.")
    if more > 0:
        notes.append(f"And {more} more with less than these.")
    if air:
        notes.append("Air in the water: " + ", ".join(f"{_amount(g)} {'oxygen' if k == 'O2' else 'nitrogen'}" for k, _n, g in air) + ".")
    if found.get('heap'):
        notes.append("Lies on the bottom: " + ", ".join(view._low(k) for k in found['heap']) + ".")
    lines = [line for note in notes for line in (*front.wrap(note, 10.5 * ui, inner), None)]
    height = 35 * ui + len(rows) * step + sum(6 if one is None else 15 for one in lines) * ui + 14 * ui

    def fill(x, y, right):
        for label, n, grams in rows:
            link, charge = _link(label), matter.ONES.get(label, 1 if label == 'H+' else -1 if label == 'OH-' else 0)
            tone = WARM if label == 'H+' else (0.40, 0.45, 0.96) if label == 'OH-' else (0.94, 0.48, 0.42) if charge > 0 else (0.16, 0.62, 0.92) if charge < 0 else GREEN
            lit = view._lit(link) if link else 0.0
            low = y - step + 5 * ui
            if lit > 0.01:
                front.box(x - 7 * ui, low - 1 * ui, right + 7 * ui, y + 1 * ui, (*tone, 0.10 * lit), 8 * ui)
            hx, hy, r = x + 14 * ui, low + 18 * ui, 14 * ui
            ring = holo.hexagon(hx, hy, r)
            front.fan(ring, (*_mix(tone, WHITE, 0.72 - 0.2 * lit), 1), low=(*_mix(tone, WHITE, 0.45), 1))
            front.line(ring, (*tone, 0.95), True)
            sign = "+" * min(charge, 3) if charge > 0 else "\u2212" * min(-charge, 3)
            if sign:
                front.text(hx - front.wide(sign, 10 * ui, 0, True) / 2, hy - 3.5 * ui, sign, 10 * ui, (*_mix(tone, INK, 0.55), 1), True)
            else:
                front.circle(hx, hy, 3 * ui, (*_mix(tone, INK, 0.3), 1), 14)
            amount = _amount(grams)
            at, end = x + 37 * ui, right - front.wide(amount, 11.5 * ui, 0, True)
            stop = front.text(at, y - 14 * ui, matter.pretty(label), 12 * ui, (*INK, 1), True) + 8 * ui
            told = NAMES.get(label) or (view._low(label) if label in view.IONS or matter.find(label) else "")
            front.text(stop, y - 14 * ui, front.fit(told, 10 * ui, max(end - stop - 8 * ui, 0)), 10 * ui, (*SOFT, 1))
            front.text(end, y - 14 * ui, amount, 11.5 * ui, (*INK, 1), True)
            text = _moles(n) if n is not None else ""
            front.text(right - front.wide(text, 9 * ui), y - 28 * ui, text, 9 * ui, (*SOFT, 1))
            b, line = right - 74 * ui, y - 25 * ui
            share = min((n if n is not None else grams) / most, 1)
            front.box(at, line - 2 * ui, b, line + 2 * ui, (*SOFT, 0.16), 2 * ui)
            front.box(at, line - 2 * ui, max(at + (b - at) * share, at + 4 * ui), line + 2 * ui, (*tone, 0.95), 2 * ui)
            if link:
                front.spot(x - 7 * ui, low, right + 7 * ui, y, *link)
            y -= step
        for one in lines:
            y -= (6 if one is None else 15) * ui
            if one:
                front.text(x, y + 3 * ui, one, 10.5 * ui, (*_mix(INK, SOFT, 0.4), 1))
    return "Dissolved in it" if found['known'] else "What is in it", "成分", 'CHEMICAL', CYAN, height, fill


def _own_reactions(here, found):
    """The reactions that the user wrote and that find their chemicals here."""
    out, have = [], set(here) | set(found['grams']) | {'H2O'}
    for item in bpy.context.scene.flow_net.reactions:
        if item.use:
            try:
                left = chemistry.parse(item.equation)[0]
            except ValueError:
                continue
            if all(k in have or matter.find(k) in have for k in left):
                out.append(item.equation)
    return out


def _reacting(view, body, front, obj, here, found, wide, ui):
    numbers = reactions(here) if found['known'] else []
    own = _own_reactions(here, found)
    inner, each = wide - 32 * ui, 66 * ui
    notes = []
    if here:
        notes.append("It holds, or came from: " + ", ".join(f"{view._low(k)} ({matter.pretty(k)})" if k not in matter.LOOSE else view._low(k) for k in here) + ".")
    if not numbers and not own:
        if len(here) > 1:
            told = view.glance({k: 1.0 for k in here}) or ("Working out what they do",)
            notes.append(told[0] + (". They stay as they are." if told[0].startswith("Unknown") else "."))
        elif here:
            notes.append("Nothing else is in the water for it to react with.")
        else:
            notes.append("Nothing in it that could react." if found['known'] else "The chemistry library is off, or an extension works out the chemistry here.")
    if len(numbers) > 5:
        notes.append(f"{len(numbers) - 5} more are possible.")
    notes += [f"Your own: {view.nice(text)}" for text in own]
    lines = [line for note in notes for line in (*front.wrap(note, 10.5 * ui, inner), None)]
    numbers = numbers[:5]
    height = 35 * ui + sum(6 if one is None else 15 for one in lines) * ui + len(numbers) * (each + 6 * ui) + 16 * ui

    def fill(x, y, right):
        for one in lines:
            y -= (6 if one is None else 15) * ui
            if one:
                front.text(x, y + 3 * ui, one, 10.5 * ui, (*_mix(INK, SOFT, 0.4), 1))
        for k in numbers:
            y -= each + 6 * ui
            view._node(body, front, k, x - 4 * ui, y, right - x + 4 * ui, each, ui)
    return "What reacts here", "反応", 'LINKS', VIOLET, height, fill


def _settings(obj, holds):
    """The panels with the settings that chemistry depends on."""
    part, net, key = holds.flow_part, bpy.context.scene.flow_net, f"{config_pages.PART}:{holds.name}"
    out, sets = [], lambda *names: config_pages._sets(key, *names)
    if obj != holds:
        mine = f"{config_pages.PART}:{obj.name}"
        names = {'CELL': ("anode", "cathode", "watch", "watch_other", "plate_cm2", "gap_cm"), 'SENSOR': ("sensor_type", "watch")}.get(obj.flow_part.role, ("heats",))
        out.append((obj.name, "部品", 'TUNE', GREEN, config_pages._sets(mine, *names)))
    if part.role in {'TANK', 'SUPPLY'}:
        rows = [('ROW', f"CONTENT:{k}:{holds.name}", (("name", 6), ("grams", 4)), ('flow_sim.edit_list', {'kind': 'CONTENT', 'index': k, 'owner': holds.name})) for k in range(len(part.contents))]
        out.append(("What goes in" if part.role == 'TANK' else "What it supplies", "薬品", 'PLUS', VIOLET, [
            ('TEXT', "A formula or a name, and how many grams are in each liter" + (" at the start." if part.role == 'TANK' else ".")), *rows,
            config_pages._do("Add One", 'flow_sim.edit_list', kind='CONTENT', index=-1, owner=holds.name), ('ACT', [("Pick From the Chemicals", 'CHEMICAL', 'GROUP', 'ALL')])]))
        out.append(("Conditions", "条件", 'HEAT', AMBER, [*sets("celsius"), ('SET', "fill", key, "Fill (%)"), *sets("stirred", "insulated", "sealed", "gas_psi")] if part.role == 'TANK' else sets("celsius")))
    if part.role == 'TANK':
        rows = [('ROW', f"SOURCE:{k}:{holds.name}", (("chemical", 5), ("amount", 4), ("kind", 3)), ('flow_sim.edit_list', {'kind': 'SOURCE', 'index': k, 'owner': holds.name})) for k in range(len(part.sources))]
        more = []
        if holds == obj and (packs.behaviors() or part.behavior):
            found = packs.behaviors().get(part.behavior)
            more = [config_pages._do(f"Extension: {found[1] if found else part.behavior or 'Plain Tank'}", 'wm.call_menu', name="FLOW_MT_behavior")]
        out.append(("Added over time", "出入", 'CYCLE', VIOLET, [('TEXT', "What is added each hour. Below 0 takes it away."), *rows,
                                                              config_pages._do("Add One", 'flow_sim.edit_list', kind='SOURCE', index=-1, owner=holds.name), *more]))
    if not net.chem_library:
        out.insert(0, ("The library is off", "停止", 'WARNING', WARM, [('WARN', "Only your own reactions run, without pH, solids, gases and heat."), *config_pages._sets('NET', "chem_library")]))
    rest = [o for o in others(bpy.context.scene) if o != holds]
    if rest:
        lines = [('TEXT', "A pipe has no chemicals of its own. It carries what flows in from these.")] if part.role == 'PIPE' else []
        out.append(("Look at another one", "選択", 'TARGET', GREEN, [*lines, ('CHIPS', "In this scene", [(o.name, False, 'SELECT', o.name) for o in rest[:24]])]))
    return out + added.panels('CHEMISTRY', 'PART')


def select(context, name):
    """Make a part of the scene the selected one."""
    obj = context.scene.objects.get(name)
    if obj is None or context.mode != 'OBJECT':
        raise RuntimeError("Leave Edit Mode first" if obj else f"{name} is gone")
    if not obj.visible_get():
        raise RuntimeError(f"{name} is hidden")
    for other in context.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj
