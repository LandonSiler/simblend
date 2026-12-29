# SPDX-License-Identifier: GPL-3.0-or-later
"""The Chemistry tab: a map from chemical to reaction to chemical, a page for each, and a glass to try mixtures in."""
import math
import time

import bpy

from . import chemistry, guide, matter, reactor
from .canvas import Canvas, margins
from .extend_view import _scroll
from .guide import CYAN, ICE, INK, SOFT, WARM, WHITE, _mix, _panel, _smooth

EDITOR = 'FlowChemistryTree'
RAIL, SHELF = 196, 124
GREEN, VIOLET = (0.1, 0.68, 0.5), (0.55, 0.4, 0.95)
TONES = {'NEUTRAL': (0.2, 0.67, 0.93), 'GAS': (0.35, 0.75, 0.8), 'SOLID': (0.95, 0.68, 0.1), 'DISSOLVE': (0.25, 0.55, 0.95), 'REDOX': (0.92, 0.4, 0.55),
         'METAL': (0.8, 0.5, 0.25), 'DECAY': (0.6, 0.65, 0.72), 'LIFE': GREEN, 'CELL': VIOLET}
GROUPS = ('ALL', "All Chemicals"), ('ACID', "Acids"), ('BASE', "Bases"), ('SALT', "Salts"), ('METAL', "Metals"), ('GAS', "Gases"), \
    ('SOLID', "Minerals and Solids"), ('OTHER', "Fuels, Dyes, Others"), ('ALIVE', "Small Life"), ('KINDS', "All Reactions"), ('NATURE', "Cycles of Nature")
DOSES = 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200

now = {'page': None, 'group': 'ALL', 'back': [], 'pick': None, 'scroll': 0.0, 'goal': 0.0, 'most': 0.0, 'opened': 0.0, 'clock': 0.0, 'tick': 0.0, 'note': ("", False, 0.0)}
glass = {}              # {chemical: grams in each liter} that the user puts together
_ease, _canvas, _tests, _made = {}, {}, {}, {}


# ---- what the library knows, in the order that the pages need it

def links():
    """[(reaction, {chemical: count} on its left, on its right)], without water."""
    if 'links' not in _made:
        rows = []
        for one in matter.REACTIONS:
            left, right, _note = chemistry.parse(one[0], True)
            named = [{matter.find(k) or k: n for k, n in side.items()} for side in (left, right)]
            rows.append((one, *named))
        _made['links'] = rows
    return _made['links']


def group_of(name):
    if 'groups' not in _made:
        rows = {}
        for key, (_name, what, state, _h, text) in matter.CHEMICALS.items():
            whole = set(what)
            low = text.lower()
            if key in {*matter.nature.LOOSE, 'Yeast', 'Urease'}:
                rows[key] = 'ALIVE'
            elif whole & set(matter.METALS):
                rows[key] = 'METAL'
            elif key in matter.GASES and key != 'NH3':
                rows[key] = 'GAS'
            elif key in {'HCl', 'H2SO4', 'HNO3', 'H3PO4', 'CH3COOH', 'C6H8O7', 'C3H6O3', 'HNO2', 'H4SiO4'}:
                rows[key] = 'ACID'
            elif key in {'NH3', 'MgO', 'CaO'} or key.endswith("OH") and not key.endswith("5OH") or key in {'Ca(OH)2', 'Mg(OH)2', 'Na2CO3', 'NaHCO3', 'K2CO3', 'KHCO3'}:
                rows[key] = 'BASE'
            elif whole & set(matter.SOLIDS):
                rows[key] = 'SOLID'
            elif key in {'H2O2', 'NaClO', 'KMnO4', 'I2', 'C6H12O6', 'C2H5OH', 'CH4N2O', 'NH2Cl', 'Starch'} or 'indicator' in low:
                rows[key] = 'OTHER'
            else:
                rows[key] = 'SALT'
        _made['groups'] = rows
    return _made['groups'].get(name, 'OTHER')


def everything():
    """All chemicals but water, by their names."""
    if 'all' not in _made:
        _made['all'] = sorted([k for k in matter.CHEMICALS if k != 'H2O'] + [k for k in matter.LOOSE if k not in matter.CHEMICALS], key=lambda k: name_of(k).lower())
    return _made['all']


def name_of(key):
    return "Water" if key == 'H2O' else matter.CHEMICALS[key][0] if key in matter.CHEMICALS else key


def text_of(key):
    if key in matter.CHEMICALS:
        return matter.CHEMICALS[key][4]
    return {'Yeast': "Living cells. They split peroxide at once, and turn sugar into alcohol and CO2. Too much heat kills them.",
            'Urease': "An enzyme of soil life that splits urea.", 'Starch': "Turns deep blue with a trace of iodine.",
            'Phenolphthalein': "A dye that is clear below pH 8 and pink above it.", 'Bromothymol': "A dye that is yellow in acids, green at pH 7 and blue in bases.",
            'Methylorange': "A dye that is red below pH 3 and yellow above 4.4.", 'Universal': "A mix of dyes that runs from red over green to violet with the pH."}.get(key, "")


def paint_of(key):
    """The color of a chemical as the screen shows it."""
    c = matter.color(key)
    return tuple(1.055 * min(max(v, 0.0), 1.0) ** (1 / 2.4) - 0.055 if v > 0.0031308 else 12.92 * v for v in c)


def around(key):
    """(reactions that make a chemical, those that use it), each as [(number, reaction, the others on its left, on its right)]."""
    made, used = [], []
    for k, (one, left, right) in enumerate(links()):
        needs = {n: v for n, v in left.items() if n != 'H2O'}
        for name in _helpers(one):
            needs.setdefault(name, 0)
        gives = {n: v for n, v in right.items() if n != 'H2O'}
        if key in needs:
            used.append((k, one, [n for n in needs if n != key], list(gives)))
        elif key in gives:
            made.append((k, one, list(needs), [n for n in gives if n != key]))
    return made, used


def _helpers(one):
    """What has to be there without being used up, such as yeast."""
    ids = set(one[2].split())
    out = []
    for row in matter.CLOCKED:
        if row[0] in ids:
            out += [k for k in row[5] if k not in row[1] and (k in matter.LOOSE or k == 'MnO2')]
    return out


def recipe(number):
    """{chemical: grams per litre} that shows a reaction well, with none of them left over."""
    one, left, _right = links()[number]
    late = bool(set(one[2].split()) & matter.nature.LATE)
    needs = {k: n for k, n in left.items() if k != 'H2O'}
    if late and len(needs) + len(_helpers(one)) > 1:        # the air brings these
        needs = {k: n for k, n in needs.items() if k not in {'O2', 'N2'}}
    if late and 'NH3' in needs:      # ammonia as people have it in a tank, with something to hold the pH
        return {'NH4Cl': 0.05, 'NaHCO3': 0.3, **{k: 0.05 for k in needs if k != 'NH3'}, **{k: 0.1 for k in _helpers(one)}}
    if one[2] == 'nitrify_2':
        return {'NaNO2': 0.05, 'NaHCO3': 0.1, 'Nitrifiers': 0.1}
    if one[2] == 'mn_air':
        return {'MnSO4': 0.2, 'NaHCO3': 0.5, 'Microbes': 0.2}
    if one[2] == 'photosynthesis':
        return {'NaHCO3': 0.5, 'Algae': 0.1}
    dense = sum(n * _molar(k) for k, n in needs.items())
    moles = min(0.05, (2 if late else 30) / max(dense, 1))
    out = {k: float(f"{n * moles * _molar(k):.3g}") for k, n in needs.items()}
    for name in _helpers(one):
        out[name] = 0.2 if late else 1.0
    if any(k == 'I2' for k in out):
        out['I2'] = min(out['I2'], 0.3)
    return out


def _molar(name):
    return 100.0 if name in matter.LOOSE else chemistry.molar_mass(name)


def test(grams):
    """What a mixture does, kept for the next time that it is drawn."""
    key = tuple(sorted(grams.items()))
    if key not in _tests:
        if len(_tests) > 40:
            _tests.clear()
        _tests[key] = reactor.sample(dict(grams))
    return _tests[key]


def words(found, grams):
    """What came out of a test, in lines: [(text, color)]."""
    rows = []
    for gas, litres in sorted(found['gases'].items(), key=lambda r: -r[1]):
        if litres > 0.02:
            rows.append((f"{litres:.2g} L of {_low(gas)} bubbles out" + (". Toxic!" if gas in {'Cl2', 'NH3', 'H2S', 'SO2'} else ""), WARM if gas in {'Cl2', 'NH3', 'H2S', 'SO2'} else TONES['GAS']))
    for solid, amount in sorted(found['solids'].items(), key=lambda r: -r[1])[:3]:
        rows.append((f"{amount:.2g} g of solid {_low(solid)} forms", TONES['SOLID']))
    for solid, amount in sorted(found['gone'].items(), key=lambda r: -r[1])[:2]:
        rows.append((f"{amount:.2g} g of {_low(solid)} is used up", TONES['DISSOLVE']))
    swing = found['warmest'] - 20 if found['warmest'] - 20 > 20 - found['coldest'] else found['coldest'] - 20
    if abs(swing) >= 0.5:
        rows.append((f"Gets {abs(swing) * 1.8:.0f} F ({abs(swing):.1f} C) {'warmer' if swing > 0 else 'colder'}", WARM if swing > 0 else TONES['DISSOLVE']))
    for number in ran(found, grams)[:2]:
        rows.append((_what(number), TONES[links()[number][0][1]]))
    for family, moles in sorted(found['water'].items(), key=lambda r: -abs(r[1])) if found['seconds'] > 86400 else ():
        ion = matter.FAMILIES[family][-1 if family in {'Nitrite', 'Lactate', 'Acetate', 'Sulfate'} else 0][0]
        amount = abs(moles) * chemistry.molar_mass(ion) * 1000
        if amount >= 0.3 and family != 'K+' and len(rows) < 8:
            rows.append((f"{amount:,.{0 if amount > 10 else 1}f} mg of {_low(family)} {'appears' if moles > 0 else 'leaves the water' if family in {'Sulfide', 'Sulfite', 'CH4', 'Ammonia'} else 'is used up'}", GREEN if moles > 0 else TONES['DISSOLVE']))
    apart = max(abs(a - b) for a, b in zip(found['before'], found['after']))
    if apart > 0.08 and not found['solids']:
        rows.append(("Changes its color", VIOLET))
    return rows


IONS = {'NO3-': "nitrate", 'Cl-': "chloride", 'K+': "potassium", 'Na+': "sodium", 'Ca2+': "calcium", 'Mg2+': "magnesium", 'Fe2+': "iron(II)", 'Fe3+': "iron(III)", 'Mn2+': "manganese",
        'Cu2+': "copper", 'Zn2+': "zinc", 'I-': "iodide", 'Br-': "bromide", 'F-': "fluoride", 'S2O32-': "thiosulfate", 'Ag+': "silver", 'Al3+': "aluminum", 'NH2Cl': "chloramine"}


def _low(key):
    """A name for the middle of a sentence."""
    if key in IONS:
        return IONS[key]
    if key in matter.FAMILIES and key.isalpha() and key.istitle():
        return key.lower()
    found = matter.find(key)
    name = name_of(found) if found else matter.pretty(key)
    return name[0].lower() + name[1:] if found else name


def known(grams):
    """Whether the library knows anything that these do to each other. Dissolving, or what one does alone, does not count."""
    if len(grams) < 2 or set(grams) & set(matter.INDICATORS):
        return True
    found, alone = test(grams), [test({k: g}) for k, g in grams.items()]
    if ran(found, grams) or found['ran'] - set().union(*(t['ran'] for t in alone)):
        return True
    for what in ('solids', 'gases', 'gone'):
        if any(n > 0.03 + 1.2 * sum(t[what].get(k, 0.0) for t in alone) for k, n in found[what].items()):
            return True
    if waits(grams):
        return True
    acids, bases = (any(way * (t['ph'] - 7) > 1.2 for t in alone) for way in (-1, 1))
    return acids and bases


def waits(grams):
    """Numbers of the reactions that could happen between these, but are too slow, or lack something, to be seen."""
    have = set(grams) | {'H2O', 'O2', 'N2'}
    return [k for k, (one, left, _right) in enumerate(links()) if one[2] in matter.nature.LATE | {'feldspar'} and set(left) <= have and set(_helpers(one)) <= have
            and one[2] not in test(grams)['ran']]


_glances = {}           # {grams: (words, known)} for the settings of a tank, and None while it is still to be worked out


def glance(grams):
    """What a mixture does in two lines at most, for a panel. None until it is worked out, which happens between two drawings."""
    key = tuple(sorted(grams.items()))
    if key not in _glances:
        if len(_glances) > 60:
            _glances.clear()
        _glances[key] = None
        bpy.app.timers.register(lambda: _work_out(key), first_interval=0.3)
    return _glances[key]


def _work_out(key):
    if list(_glances)[-1:] != [key]:       # the user is still changing it
        _glances.pop(key, None)
        return
    grams = dict(key)
    _glances[key] = ([text for text, _tone in words(test(grams), grams)][:2] or ["They neutralize each other"]) if known(grams) else ["Unknown. No known reaction"]
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type in {'VIEW_3D', 'NODE_EDITOR', 'PROPERTIES'}:
                area.tag_redraw()


def nice(text):
    """A text with its formulas as people print them."""
    out = []
    for word in text.split(" "):
        bare = word.strip(".,:()")
        out.append(word.replace(bare, matter.pretty(bare)) if any(c.isdigit() for c in bare) and bare in matter.CHEMICALS else word)
    return " ".join(out)


def ran(found, grams):
    """Numbers of the reactions in the library that happened."""
    out = []
    for k, (one, left, _right) in enumerate(links()):
        needs = {n for n in left if n != 'H2O'}
        if one[2] == 'EQ':
            if needs <= set(grams):
                out.append(k)
        elif one[2] != 'CELL' and set(one[2].split()) & (found['ran'] | ({'chlorine_water'} if 'Cl2' in found['gases'] else set())) and (needs <= set(grams) or one[2] in matter.nature.LATE):
            out.append(k)
    return out


def _what(number):
    one = links()[number][0]
    return f"{matter.KINDS[one[1]]}: {line_of(one[0])}"


def line_of(equation):
    """An equation as people print it."""
    out = []
    for word in equation.split():
        out.append("\u2192" if word == '->' else word if word == '+' or word.isdigit() else matter.pretty(word))
    return " ".join(out)


# ---- drawing

def _lit(what):
    return _ease.get(what, 0.0)


def say(text, bad=False):
    now['note'] = text, bad, now['clock']
    redraw()


def places():
    return [(w, a) for w in bpy.context.window_manager.windows for a in w.screen.areas
            if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type == EDITOR]


def redraw():
    for _window, area in places():
        area.tag_redraw()


def _button(pen, x, y, text, icon, action, what, ui, color=CYAN, strong=False):
    return guide._button(pen, x, y, text, icon, action, what, ui, color, strong, _lit((action, what)))


def _flask(pen, x, y, size, color, ui, solid=False):
    """A flask with a chemical in its own color, or a heap of it."""
    a = size
    if solid:
        pen.fan([(x + 0.08 * a, y + 0.12 * a), (x + 0.92 * a, y + 0.12 * a), (x + 0.7 * a, y + 0.42 * a), (x + 0.52 * a, y + 0.6 * a), (x + 0.3 * a, y + 0.44 * a)], (*color, 1),
                low=(*_mix(color, INK, 0.18), 1))
        pen.line([(x + 0.02 * a, y + 0.1 * a), (x + 0.98 * a, y + 0.1 * a)], (*_mix(SOFT, INK, 0.3), 0.9))
        return
    pen.fan([(x + 0.13 * a, y + 0.08 * a), (x + 0.87 * a, y + 0.08 * a), (x + 0.68 * a, y + 0.44 * a), (x + 0.32 * a, y + 0.44 * a)], (*color, 1), low=(*_mix(color, INK, 0.14), 1))
    pen.line([(x + 0.38 * a, y + 0.96 * a), (x + 0.38 * a, y + 0.58 * a), (x + 0.07 * a, y + 0.05 * a), (x + 0.93 * a, y + 0.05 * a), (x + 0.62 * a, y + 0.58 * a), (x + 0.62 * a, y + 0.96 * a)],
             (*_mix(SOFT, INK, 0.3), 0.9))
    pen.line([(x + 0.32 * a, y + 0.96 * a), (x + 0.68 * a, y + 0.96 * a)], (*_mix(SOFT, INK, 0.3), 0.9))


def _solid(key):
    return key in matter.CHEMICALS and matter.CHEMICALS[key][2] == matter.S


def _chip(under, pen, key, x, y, wide, tall, ui, tone=CYAN, count=0):
    """A chemical as a small plate. Click it to go there."""
    lit = _lit(('CHEM', key))
    out = 2 * ui * lit
    for k in (3, 2, 1):
        s = k * 1.4 * ui
        under.fan(_panel(x - s, y - s - ui, x + wide + s, y + tall + s - ui, 7 * ui + s), (*_mix((0.35, 0.55, 0.7), tone, lit), 0.03 + 0.05 * lit))
    ring = _panel(x - out, y - out, x + wide + out, y + tall + out, 7 * ui)
    under.fan(ring, (1, 1, 1, 0.97), low=(*_mix(_mix(WHITE, ICE, 0.4), tone, 0.05 + 0.25 * lit), 0.97))
    under.line(ring, (*_mix(_mix(ICE, CYAN, 0.45), tone, 0.4 + 0.6 * lit), 0.9), True)
    size = min(tall - 10 * ui, 26 * ui)
    _flask(pen, x + 8 * ui, y + (tall - size) / 2, size, paint_of(key), ui, _solid(key))
    left, room = x + size + 16 * ui, wide - size - 24 * ui
    top = (f"{count:g} " if count and count != 1 else "") + matter.pretty(key)
    if tall > 32 * ui:
        pen.text(left, y + tall / 2 + 2 * ui, pen.fit(top, 12 * ui, room, 0, True), 12 * ui, (*INK, 1), True)
        pen.text(left, y + tall / 2 - 12 * ui, pen.fit(name_of(key), 9.5 * ui, room), 9.5 * ui, (*SOFT, 1))
    else:
        pen.text(left, y + tall / 2 - 4 * ui, pen.fit(top, 11.5 * ui, room, 0, True), 11.5 * ui, (*INK, 1), True)
    pen.spot(x, y, x + wide, y + tall, 'CHEM', key)


def _curve(pen, a, b, color, beat=None, ui=1.0):
    """A soft line from one plate to the next, with sparks that run along it."""
    mid = (a[0] + b[0]) / 2
    at = lambda t: tuple((1 - t) ** 3 * p + 3 * (1 - t) ** 2 * t * q + 3 * (1 - t) * t * t * r + t ** 3 * s for p, q, r, s in ((a[0], mid, mid, b[0]), (a[1], a[1], b[1], b[1])))
    pen.line([at(k / 18) for k in range(19)], color)
    if beat is not None:
        for k in range(2):
            x, y = at((beat + k / 2) % 1.0)
            pen.circle(x, y, 3 * ui, color, 12)


def _rail(pen, x0, y0, x1, y1, ui):
    pen.fan([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (1, 1, 1, 0.75), low=(1, 1, 1, 0.35))
    pen.line([(x1, y0), (x1, y1)], (*CYAN, 0.35))
    top = guide.heading(pen, x0 + 22 * ui, x1 - 22 * ui, y0, y1, "CHEMISTRY", "化学反応", ui)
    tall = min(max((top - y0 - 14 * ui) / len(GROUPS), 20 * ui), 38 * ui)
    a, c = x0 + 14 * ui, x1 - 14 * ui
    chosen = (now['group'] if now['group'] == 'NATURE' else 'KINDS') if isinstance(now['page'], int) else group_of(now['page']) if now['page'] else now['group']
    for n, (key, title) in enumerate(GROUPS):
        high = top - n * tall
        low, on, lit = high - tall + 5 * ui, key == chosen and (now['group'] == key or bool(now['page'])), _lit(('GROUP', key))
        if low < y0:
            break
        k = max(lit * 0.6, 1.0 if on else 0.0)
        if k > 0.01:
            pen.fan([(a, low), (c - 8 * ui, low), (c, (low + high) / 2), (c - 8 * ui, high), (a, high)], (*CYAN, 0.26 * k), low=(*CYAN, 0.1 * k))
        pen.box(a, low, a + (3 + 2 * k) * ui, high, (*CYAN, 0.55 + 0.45 * k))
        count = len(links()) if key == 'KINDS' else len(matter.CYCLES) if key == 'NATURE' else sum(key in ('ALL', group_of(c_)) for c_ in everything())
        middle = (low + high) / 2 - 4 * ui
        pen.text(a + (14 + 4 * lit) * ui, middle, pen.fit(title, 11.5 * ui, c - a - 54 * ui, 0, on), 11.5 * ui, (*_mix(SOFT, INK, 0.45 + 0.55 * k), 1), on)
        text = str(count)
        pen.text(c - 14 * ui - pen.wide(text, 10 * ui), middle, text, 10 * ui, (*_mix(SOFT, CYAN, 0.6), 1))
        pen.spot(a, low, c, high, 'GROUP', key)


def _found():
    """Chemicals and reactions that fit the chosen group and the search."""
    text = getattr(bpy.context.window_manager, 'flow_chem_search', "").lower().split()
    if now['group'] in {'KINDS', 'NATURE'}:
        rows, only = [], now['group'] == 'NATURE'
        order = {row[1]: k for k, row in enumerate(matter.nature.REACTIONS)}
        for k, (one, left, right) in sorted(enumerate(links()), key=lambda r: order.get(r[1][0][0], -1) if only else r[0]):
            if only and one[0] not in matter.CYCLES:
                continue
            hay = " ".join((matter.CYCLES.get(one[0], ""), one[0], one[3], one[4], matter.KINDS[one[1]], *(name_of(n) for n in (*left, *right)))).lower()
            if all(w in hay for w in text):
                rows.append(k)
        return rows
    return [k for k in everything() if (now['group'] in ('ALL', group_of(k)) or text) and all(w in f"{k} {name_of(k)} {text_of(k)}".lower() for w in text)]


def _top(pen, room, ui, title, line, buttons, color=CYAN):
    """The bar over a page. Returns where the rest starts."""
    x0, y0, x1, y1 = room
    edge, bar = 28 * ui, y1 - 58 * ui
    pen.fan([(x0, bar), (x1, bar), (x1, y1), (x0, y1)], (1, 1, 1, 0.9), low=(1, 1, 1, 0.82))
    pen.line([(x0 + edge, bar), (x1 - edge, bar)], (*color, 0.5))
    total = sum(pen.wide(t[0], 11.5 * ui, 0, True) + 50 * ui for t in buttons)
    small = min((x1 - x0 - 2 * edge) * 0.72 / max(total, 1), 1.0) * ui
    x = x1 - edge - total * small / ui + 10 * small
    room = x - x0 - edge - 20 * ui
    text, bad, at = now['note']
    if text and now['clock'] - at < 7:
        line = text
    if room > 60 * ui:
        pen.text(x0 + edge, y1 - 27 * ui, pen.fit(title, 16 * ui, room, 0, True), 16 * ui, (*INK, 1), True)
        pen.text(x0 + edge, y1 - 46 * ui, pen.fit(line, 10.5 * ui, room), 10.5 * ui, (*((WARM if bad else _mix(CYAN, INK, 0.4)) if line == text else SOFT), 1), line == text)
    for k, (text, icon, action, what, tone) in enumerate(buttons):
        x = _button(pen, x, y1 - 29 * ui - 12 * small, text, icon, action, what, small, tone, k == len(buttons) - 1 and action != 'BACK') + 10 * small
    return bar


def _home(under, over, items, room, ui):
    x0, y0, x1, y1 = room
    names = dict(GROUPS)
    rows = _found()
    lists = now['group'] in {'KINDS', 'NATURE'}
    line = "Click one to see what it does. The plus puts it into the glass" if not lists else "Click one to see how it works, and to try it"
    bar = _top(items, room, ui, names[now['group']], line, [])
    edge, gap, least, tall = 28 * ui, 14 * ui, (300 if lists else 190) * ui, (62 if lists else 54) * ui
    count = max(int((x1 - x0 - 2 * edge + gap) / (least + gap)), 1)
    each = (x1 - x0 - 2 * edge - gap * (count - 1)) / count
    now['most'] = max(math.ceil(len(rows) / count) * (tall + gap) - gap + 2 * edge - (bar - y0), 0.0)
    for k, key in enumerate(rows):
        x, y = x0 + edge + (k % count) * (each + gap), bar - edge + 6 * ui - tall - (k // count) * (tall + gap) + now['scroll']
        if y > bar or y + tall < y0:
            continue
        come = _smooth((now['clock'] - now['opened'] - 0.008 * k) / 0.3)
        under.fade = over.fade = come
        y -= (1 - come) * 14 * ui
        if lists:
            _node(under, over, key, x, y, each, tall, ui)
        else:
            _chip(under, over, key, x, y, each, tall, ui)
            _plus(over, x + each - 30 * ui, y + tall / 2 - 9 * ui, key, ui)
    under.fade = over.fade = 1.0
    if not rows:
        over.text(x0 + edge, (y0 + bar) / 2, "Nothing found. Try another word", 13 * ui, (*SOFT, 1))
    _scroll(items, x1, y0, bar, ui)
    return x0, y0, x1, bar


def _plus(pen, x, y, key, ui):
    lit, on = _lit(('POUR', key)), key in glass
    tone = GREEN if on else CYAN
    pen.box(x, y, x + 18 * ui, y + 18 * ui, (*_mix(WHITE, tone, 1.0 if on else 0.15 + 0.7 * lit), 1), 9 * ui, (*tone, 0.9))
    pen.icon('CHECK' if on else 'PLUS', x + 5 * ui, y + 5 * ui, 8 * ui, (*(WHITE if on or lit > 0.5 else tone), 1))
    pen.spot(x - 3 * ui, y - 3 * ui, x + 21 * ui, y + 21 * ui, 'POUR', key)


def _node(under, pen, number, x, y, wide, tall, ui):
    """A reaction as a plate."""
    one = links()[number][0]
    tone, lit = TONES[one[1]], _lit(('REACTION', number))
    out = 2 * ui * lit
    for k in (3, 2, 1):
        s = k * 1.4 * ui
        under.box(x - s, y - s - ui, x + wide + s, y + tall + s - ui, (*_mix((0.35, 0.55, 0.7), tone, lit), 0.03 + 0.05 * lit), 9 * ui + s)
    under.box(x - out, y - out, x + wide + out, y + tall + out, (*_mix(WHITE, tone, 0.1 + 0.12 * lit), 0.98), 9 * ui, (*tone, 0.55 + 0.45 * lit), low=(*_mix(WHITE, tone, 0.2 + 0.2 * lit), 0.98))
    under.box(x - out, y + 8 * ui, x - out + 4 * ui, y + tall - 8 * ui, (*tone, 1), 2 * ui)
    pen.text(x + 14 * ui, y + tall - 17 * ui, pen.fit((matter.CYCLES.get(one[0]) if now['group'] == 'NATURE' and now['page'] is None else matter.KINDS[one[1]]).upper(), 8.5 * ui, wide - 24 * ui, 0, True), 8.5 * ui, (*_mix(tone, INK, 0.35), 1), True)
    full = line_of(one[0])
    size = 11 * ui
    pen.text(x + 14 * ui, y + tall - 33 * ui, pen.fit(full, size, wide - 24 * ui), size, (*INK, 1), True)
    if tall > 50 * ui:
        pen.text(x + 14 * ui, y + tall - 49 * ui, pen.fit(one[3], 9.5 * ui, wide - 24 * ui), 9.5 * ui, (*SOFT, 1))
    pen.spot(x, y, x + wide, y + tall, 'REACTION', number)


def _facts(key):
    """Short facts on a chemical."""
    out = []
    if key in matter.CHEMICALS:
        out += [matter.CHEMICALS[key][2], f"{_molar(key):.4g} g/mol"]
        for solid in matter.CHEMICALS[key][1]:
            if solid in matter.SOLIDS:
                k = matter.SOLIDS[solid][2]
                out.append(f"{k['g']:g} g/L dissolves" if isinstance(k, dict) else "Stays solid in water" if k is not None or solid in matter.SOLID_COLOR else "Reacts with water")
                break
        if key in matter.GASES:
            out.append(f"{matter.GASES[key][2] * _molar(key):.2g} g/L dissolves at 1 atm")
    return [t for t in out if t]


def _map(under, over, items, key, room, ui):
    """The chemical in the middle, what makes it at the left, what it leads to at the right."""
    x0, y0, x1, y1 = room
    poured = key in glass
    bar = _top(items, room, ui, f"{matter.pretty(key)}   {name_of(key)}" if name_of(key) != key else key, "   ".join(_facts(key)),
               [("Back", 'BACK', 'BACK', "", CYAN), ("In the Glass" if poured else "Put in the Glass", 'CHECK' if poured else 'PLUS', 'POUR', key, GREEN if poured else CYAN)])
    edge = 28 * ui
    s = min(max((x1 - x0 - 2 * edge) / (1010 * ui), 0.62), 1.25) * ui
    made, used = around(key)
    middle = 190 * s
    sides = [(made, -1)] * bool(made) + [(used, 1)] * bool(used)
    inner = x1 - x0 - 2 * edge
    chip, node, gap = 132 * s, 196 * s, 34 * s
    arm = chip + node + 2 * gap
    if len(sides) == 2 or not sides:
        cx = (x0 + x1) / 2
    else:
        cx = x1 - edge - middle / 2 - max((inner - arm - middle) / 2, 0) if sides[0][1] < 0 else x0 + edge + middle / 2 + max((inner - arm - middle) / 2, 0)
    row = 33 * s
    heights = [sum(max(62 * s, row * max(len(r[2] if d < 0 else r[3]), len(r[3] if d < 0 else r[2]) and 1)) + 14 * s for r in rows) for rows, d in sides]
    about = over.wrap(nice(text_of(key)), 11 * ui, inner)
    top = bar - 22 * ui
    span = top - y0 - 16 * ui * len(about) - 26 * ui
    now['most'] = max(max(heights, default=0) + 40 * ui - span, 0.0)
    age = now['clock'] - now['opened']
    shift = now['scroll']
    y = top + shift
    for text in about:
        y -= 16 * ui
        over.text(x0 + edge, y, text, 11 * ui, (*_mix(INK, SOFT, 0.35), 1))
    y -= 14 * ui
    cy = y - max(min(span, max(heights, default=0)), 120 * s) / 2
    if now['most'] > 1:         # the center stays in sight
        cy = min(max(bar - (bar - y0) / 2, y - max(heights) + 60 * s), y - 60 * s)
    labels = {-1: "MADE BY", 1: "TAKES PART IN"}
    beat = 0.0 if bpy.context.window_manager.flow_guide_still else (now['clock'] * 0.35) % 1.0
    for (rows, d), high in zip(sides, heights):
        come = _smooth((age - 0.08) / 0.35)
        under.fade = over.fade = come
        at = y - max((max(heights) if now['most'] > 1 else min(span, max(heights))) - high, 0) / 2
        near = cx + d * (middle / 2 + gap) + d * (1 - come) * -20 * s
        nx = near if d > 0 else near - node
        cxs = near + d * (node + gap)
        cx0 = cxs if d > 0 else cxs - chip
        over.text(nx, at + 1 * s, labels[d], 9 * s, (*_mix(CYAN, INK, 0.25), 1), True, apart=1.4 * s)
        at -= 10 * s
        for number, one, left, right in rows:
            ends = right if d > 0 else left
            other = left if d > 0 else right
            block = max(62 * s, row * max(len(ends), 1))
            ny, tone = at - block / 2, TONES[one[1]]
            hot = max(_lit(('REACTION', number)), *(0.6 * _lit(('CHEM', n)) for n in ends), 0)
            line = (*_mix(_mix(ICE, tone, 0.6), tone, hot), 0.65 + 0.35 * hot)
            a, b = (cx + d * middle / 2, cy), (near, ny)
            _curve(under, *((a, b) if d > 0 else (b, a)), line, beat if hot > 0.2 else None, s)
            tall = 62 * s if other else 54 * s
            _node(under, over, number, nx, ny - tall / 2, node, tall, s)
            if other:           # what else it takes
                text = ("with " if d > 0 else "also gives ") + ", ".join(matter.pretty(n) for n in other)
                under.box(nx + 10 * s, ny - tall / 2 + 5 * s, nx + node - 8 * s, ny - tall / 2 + 20 * s, (*_mix(WHITE, tone, 0.13), 1))
                over.texts.pop()
                over.text(nx + 14 * s, ny - tall / 2 + 9 * s, over.fit(text, 9.5 * s, node - 24 * s), 9.5 * s, (*_mix(tone, INK, 0.55), 1))
            for k, name in enumerate(ends):
                py = ny + (len(ends) - 1) * row / 2 - k * row
                a, b = (near + d * node, ny), (cxs, py)
                _curve(under, *((a, b) if d > 0 else (b, a)), line, beat if hot > 0.2 else None, s)
                _chip(under, over, name, cx0, py - 14 * s, chip, 28 * s, s, tone)
            at -= block + 14 * s
    under.fade = over.fade = _smooth(age / 0.25)
    _middle(under, over, key, cx, cy, middle, s)
    if not sides:
        over.text(cx - middle / 2, cy - 70 * s, "The library has no reaction with it", 11 * s, (*SOFT, 1))
    under.fade = over.fade = 1.0
    _scroll(items, x1, y0, bar, ui)
    return x0, y0, x1, bar


def _middle(under, over, key, cx, cy, wide, s):
    tall, r = 96 * s, 30 * s
    x, y = cx - wide / 2, cy - tall / 2
    for k in range(6, 0, -1):
        o = k * 1.7 * s
        under.fan(_panel(x - o, y - o - 2 * s, x + wide + o, y + tall + o - 2 * s, 14 * s + o), (*CYAN, 0.03))
    ring = _panel(x, y, x + wide, y + tall, 14 * s)
    under.fan(ring, (1, 1, 1, 1), low=(*_mix(WHITE, CYAN, 0.16), 1))
    under.line(ring, (*CYAN, 1), True)
    turn = 0 if bpy.context.window_manager.flow_guide_still else now['clock'] * 25
    fx, fy = x + 14 * s + r, cy
    for start in (0, 180):
        under.line([(fx + r * math.cos(math.radians(start + turn + 4.3 * j)), fy + r * math.sin(math.radians(start + turn + 4.3 * j))) for j in range(31)], (*CYAN, 0.8))
    _flask(over, fx - 18 * s, fy - 18 * s, 36 * s, paint_of(key), s, _solid(key))
    left, room = fx + r + 10 * s, x + wide - fx - r - 20 * s
    over.text(left, cy + 4 * s, over.fit(matter.pretty(key), 17 * s, room, 0, True), 17 * s, (*INK, 1), True)
    for k, text in enumerate(over.wrap(name_of(key), 10 * s, room)[:2]):
        over.text(left, cy - (12 + 13 * k) * s, over.fit(text, 10 * s, room), 10 * s, (*SOFT, 1))


def _reaction(under, over, body, front, items, number, room, ui):
    x0, y0, x1, y1 = room
    one, left, right = links()[number]
    tone, cell = TONES[one[1]], one[2] == 'CELL'
    bar = _top(items, room, ui, matter.KINDS[one[1]], one[3], [("Back", 'BACK', 'BACK', "", CYAN), ("Put in the Glass", 'PLUS', 'FILL', number, CYAN),
                                                           ("Try It in a New Tank", 'CHEMICAL', 'TRY', number, WARM)] if not cell else
               [("Back", 'BACK', 'BACK', "", CYAN), ("Build It with Electrodes", 'VOLTS', 'TRY', number, WARM)], tone)
    edge, age = 28 * ui, now['clock'] - now['opened']
    chips = [(k, n) for k, n in left.items()] + [None] + [(k, n) for k, n in right.items()]
    wide, sign, tall = 150 * ui, 30 * ui, 56 * ui
    total = (len(chips) - 1) * wide + (len(chips) - 3) * sign + 60 * ui
    s = min((x1 - x0 - 2 * edge) / total, 1.25)
    wide, sign, tall = wide * s, sign * s, tall * s
    x, y = x0 + edge, bar - 30 * ui - tall + now['scroll']
    for k, one_ in enumerate(chips):
        come = _smooth((age - 0.06 * k) / 0.3)
        under.fade = over.fade = come
        if one_ is None:
            mid, a, b = y + tall / 2, x + 8 * ui * s, x + 52 * ui * s
            flow = 0.0 if bpy.context.window_manager.flow_guide_still else (now['clock'] * 0.6) % 1.0
            over.box(a, mid - 1.5 * ui * s, b, mid + 1.5 * ui * s, (*tone, 1))
            over.fan([(b, mid - 8 * ui * s), (b + 9 * ui * s, mid), (b, mid + 8 * ui * s)], (*tone, 1))
            over.circle(a + (b - a) * flow, mid, 4 * ui * s, (*tone, 1), 14)
            x += 70 * ui * s
            continue
        name, n = one_
        _chip(under, over, name, x, y, wide, tall, s * ui, tone, n)
        x += wide
        if k + 1 < len(chips) and chips[k + 1] is not None:
            over.text(x + sign / 2 - 5 * ui * s, y + tall / 2 - 6 * ui * s, "+", 17 * ui * s, (*SOFT, 1), True)
            x += sign
    under.fade = over.fade = 1.0
    blocks, high = [], y - 24 * ui
    count, gap = max(min(int((x1 - x0 - 2 * edge) / (330 * ui)), 3), 1), 18 * ui
    each = (x1 - x0 - 2 * edge - gap * (count - 1)) / count
    inner = each - 32 * ui

    def panel(title, jp, icon, color, rows):
        """rows: (text, color of its mark or None)."""
        lines = [(line, mark if k == 0 else None, mark is not None) for text, mark in rows for k, line in enumerate(front.wrap(text, 11 * ui, inner - (14 * ui if mark else 0)))]

        def fill(x, y, _right):
            for line, mark, indent in lines:
                y -= 16 * ui
                if mark:
                    front.circle(x + 4 * ui, y + 8 * ui, 3.5 * ui, (*mark, 1), 14)
                front.text(x + (14 * ui if indent else 0), y + 4 * ui, line, 11 * ui, (*_mix(INK, SOFT, 0.3), 1))
        blocks.append((title, jp, icon, color, 35 * ui + 16 * ui * len(lines) + 16 * ui, fill))
    panel("What happens, and why", "仕組み", 'BOOK', tone, [(nice(one[4]), None)] + ([(f"Part of the {matter.CYCLES[one[0]][0].lower() + matter.CYCLES[one[0]][1:]}", GREEN)] if one[0] in matter.CYCLES else []))
    helpers = _helpers(one)
    panel("How fast, and when", "条件", 'TUNE', CYAN, [(one[3], None)] + ([("Needs " + " and ".join(name_of(k).lower() for k in helpers) + (", which are" if len(helpers) > 1 or helpers[0] in matter.nature.LOOSE else ", which is") + " not used up", None)] if helpers else []))
    if cell:
        panel("With SimBlend", "実験", 'VOLTS', WARM, [("Current drives this one, so it needs electrodes in a tank and a supply. The amps of the circuit decide how fast it goes.", None),
                                                    ("The button builds all of it.", None)])
    else:
        grams = recipe(number)
        found = test(grams)
        rows = [("In a liter of water: " + ", ".join(f"{g:g} g {matter.pretty(k) if k in matter.CHEMICALS and k not in matter.LOOSE else _low(k)}" for k, g in grams.items()), None)]
        rows += [w for w in words(found, grams) if not w[0].startswith(matter.KINDS[one[1]])]
        if found['seconds'] > 86400:
            rows.insert(1, (f"After {found['seconds'] / 86400:.0f} days:", None))
        rows.append((f"pH goes from {found['ph_before']:.1f} to {found['ph']:.1f}", CYAN) if abs(found['ph'] - found['ph_before']) > 0.15 else (f"pH stays at {found['ph']:.1f}", CYAN))
        if found['gases'].get('Cl2'):
            rows.append(("Never do this for real. Chlorine harms the lungs.", WARM))
        panel("Worked out for one liter", "計算", 'CHEMICAL', WARM, rows)
    if set(one[2].split()) & matter.nature.LATE:
        panel("See it in a tank", "時間", 'PLAY', GREEN, [("It is slow, so raise Time Scale in the Network settings. At 86400, each second shows a day.", None)])
    after = [k for k, (_o, l, _r) in enumerate(links()) if k != number and any(n in l for n in right if n != 'H2O')][:6]
    if after:
        def leads(x, y, right_):
            for k, other in enumerate(after):
                low = y - 8 * ui - (k + 1) * 46 * ui
                _node(body, front, other, x, low, right_ - x, 40 * ui, ui)
        blocks.append(("What the products lead to", "連鎖", 'LINKS', VIOLET, 35 * ui + 46 * ui * len(after) + 20 * ui, leads))
    long = guide.columns(body, front, blocks, x0 + edge, each, gap, min(count, len(blocks)), y0, high, age, 0.0, ui)
    now['most'] = max(30 * ui + tall + 24 * ui + long + edge - (bar - y0), 0.0)
    _scroll(items, x1, y0, bar, ui)
    return x0, y0, x1, bar


def _shelf(pen, x0, x1, y0, ui):
    """The glass at the bottom, with what is in it and what comes out."""
    tall = SHELF * ui
    y1 = y0 + tall
    pen.fan([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (1, 1, 1, 0.97), low=(*_mix(WHITE, ICE, 0.6), 0.97))
    pen.line([(x0, y1), (x1, y1)], (*CYAN, 0.8))
    pen.fan([(x0, y1), (x0 + 110 * ui, y1), (x0 + 104 * ui, y1 + 4 * ui), (x0, y1 + 4 * ui)], (*CYAN, 1))
    found, edge = test(glass), 28 * ui
    # The glass itself: before at the left half, after at the right
    gx, gy, gw, gh = x0 + edge, y0 + 18 * ui, 62 * ui, 84 * ui
    to = lambda c: tuple(1.055 * min(max(v, 0.0), 1.0) ** (1 / 2.4) - 0.055 for v in c)
    before, after = to(found['before']), to(found['after'])
    pen.box(gx + 4 * ui, gy + 3 * ui, gx + gw / 2, gy + gh * 0.72, (*before, 1))
    pen.box(gx + gw / 2, gy + 3 * ui, gx + gw - 4 * ui, gy + gh * 0.72, (*after, 1))
    gas = sum(found['gases'].values())
    if gas > 0.02:
        still = bpy.context.window_manager.flow_guide_still
        for k in range(min(int(4 + gas * 3), 14)):
            up = ((0 if still else now['clock'] * (0.4 + 0.05 * (k % 5))) + k * 0.37) % 1.0
            pen.circle(gx + gw / 2 + (3 + (k * 7.3) % 23) * ui, gy + 6 * ui + up * gh * 0.6, (1.4 + k % 3 * 0.6) * ui, (1, 1, 1, 0.75), 10)
    pen.line([(gx, gy + gh), (gx + 3 * ui, gy), (gx + gw - 3 * ui, gy), (gx + gw, gy + gh)], (*_mix(SOFT, INK, 0.4), 1))
    pen.line([(gx + gw / 2, gy + 3 * ui), (gx + gw / 2, gy + gh * 0.72)], (1, 1, 1, 0.7))
    pen.text(gx, gy - 11 * ui, "before", 8 * ui, (*SOFT, 1))
    pen.text(gx + gw - pen.wide("after", 8 * ui), gy - 11 * ui, "after", 8 * ui, (*SOFT, 1))
    # What is in it
    left, room = gx + gw + 22 * ui, (x1 - gx - gw - 22 * ui - edge) * 0.46
    pen.text(left, y1 - 23 * ui, "IN ONE LITER OF WATER", 9 * ui, (*_mix(CYAN, INK, 0.25), 1), True, apart=1.2 * ui)
    x, y = left, y1 - 54 * ui
    for key, grams in list(glass.items()):
        text, amount = matter.pretty(key), f"{grams:g} g"
        long = pen.wide(text, 11 * ui, 0, True) + pen.wide(amount, 10.5 * ui) + 88 * ui
        if x > left and x + long > left + room:
            x, y = left, y - 28 * ui
        if y < y0:
            break
        pen.box(x, y, x + long, y + 23 * ui, (*WHITE, 1), 11.5 * ui, (*CYAN, 0.7))
        pen.circle(x + 12 * ui, y + 11.5 * ui, 5 * ui, (*paint_of(key), 1), 16)
        at = pen.text(x + 22 * ui, y + 7.5 * ui, text, 11 * ui, (*INK, 1), True) + 8 * ui
        pen.spot(x, y, at, y + 23 * ui, 'CHEM', key)
        for label, step in (("\u2212", -1), ("+", 1)):
            lit = _lit(('DOSE', (key, step)))
            if step > 0:
                at = pen.text(at + 4 * ui, y + 7.5 * ui, amount, 10.5 * ui, (*INK, 1)) + 4 * ui
            pen.box(at, y + 4 * ui, at + 15 * ui, y + 19 * ui, (*_mix(WHITE, CYAN, 0.18 + 0.7 * lit), 1), 7.5 * ui)
            pen.text(at + 4 * ui, y + 7.5 * ui, label, 11 * ui, (*INK, 1), True)
            pen.spot(at, y, at + 15 * ui, y + 23 * ui, 'DOSE', (key, step))
            at += 15 * ui
        lit = _lit(('DROP', key))
        pen.text(at + 6 * ui, y + 7.5 * ui, "\u00d7", 12 * ui, (*_mix(SOFT, WARM, lit), 1), True)
        pen.spot(at + 2 * ui, y, x + long, y + 23 * ui, 'DROP', key)
        x += long + 8 * ui
    # What comes out
    left += room + 24 * ui
    pen.line([(left - 13 * ui, y0 + 16 * ui), (left - 13 * ui, y1 - 16 * ui)], (*_mix(ICE, CYAN, 0.5), 0.8))
    pen.text(left, y1 - 23 * ui, "WHAT COMES OUT", 9 * ui, (*_mix(CYAN, INK, 0.25), 1), True, apart=1.2 * ui)
    rows = [w for w in words(found, glass) if not any(w[0].startswith(f"{k}: ") for k in matter.KINDS.values())]
    known_ = known(glass)
    if not known_:
        pen.text(left + 14 * ui, y1 - 45 * ui, "UNKNOWN", 15 * ui, (*INK, 1), True, apart=2 * ui)
        rows = [("", None), ("No known reaction. They stay in the water as they are", SOFT)]
    elif not rows and waits(glass):
        rows = [("They do react, but too slowly to see here", CYAN)]
    elif not rows:
        rows = [("They neutralize each other" if len(glass) > 1 else "Add another one to see what they do together", CYAN)]
    if found['seconds'] > 86400:
        rows.append((f"All of this after {found['seconds'] / 86400:.0f} days, with air", GREEN))
    rows.append((f"pH {found['ph']:.1f}, " + ("acidic" if found['ph'] < 5 else "basic" if found['ph'] > 9 else "about neutral"), CYAN))
    wide, y = x1 - edge - left, y1 - 41 * ui
    split = wide / 2 if len(rows) > 3 else wide
    for k, (text, tone) in enumerate(rows[:6]):
        px, py = left + (k // 3) * split, y - (k % 3) * 17 * ui - (0 if known_ else 3 * ui)
        if tone is None:
            continue
        pen.circle(px + 4 * ui, py + 4 * ui, 3.5 * ui, (*tone, 1), 14)
        pen.text(px + 14 * ui, py, pen.fit(text, 10.5 * ui, split - 22 * ui), 10.5 * ui, (*INK, 1))
    texts = [("Empty", 'WARNING', 'CLEAR', "", SOFT, False), ("Put in a New Tank", 'CHEMICAL', 'TANK', "", WARM, True)]
    if _chosen() is not None:
        texts.insert(1, (f"Put in {_chosen().name[:16]}", 'NEXT', 'INTO', "", CYAN, False))
    total = sum(pen.wide(t[0], 11.5 * ui, 0, True) + 48 * ui for t in texts)
    s = min(wide / max(total, 1), 1.0) * ui
    x = left
    for text, icon, action, what, tone, strong in texts:
        x = _button(pen, x, y0 + 12 * ui, text, icon, action, what, s, tone, strong) + 8 * s


def _chosen():
    """The selected tank or supply, or None."""
    obj = bpy.context.view_layer.objects.active
    return obj if obj and obj.type == 'MESH' and obj.select_get() and obj.flow_part.role in {'TANK', 'SUPPLY'} else None


def draw():
    context = bpy.context
    if context.space_data.tree_type != EDITOR:
        return
    if not bpy.app.timers.is_registered(_animate):
        now['tick'] = time.perf_counter()
        bpy.app.timers.register(_animate, first_interval=0.02)
    ui, region = context.preferences.system.ui_scale, context.region
    x0, y0, x1, y1 = margins(context)
    back, under, over, items, body, front = (Canvas(ui) for _ in range(6))
    guide.backdrop(back, 0, 0, region.width, region.height, now['clock'])
    rail = RAIL * ui if x1 - x0 > 760 * ui else 0
    if rail:
        _rail(items, x0, y0, x0 + rail, y1, ui)
    low = y0 + SHELF * ui if glass and y1 - y0 > 330 * ui else y0
    room, page = (x0 + rail, low, x1, y1), now['page']
    if page is None:
        box = _home(under, over, items, room, ui)
    elif isinstance(page, int):
        box = _reaction(under, over, body, front, items, page, room, ui)
    else:
        box = _map(under, over, items, page, room, ui)
    over.cut(box)
    if low > y0:
        _shelf(items, x0 + rail, x1, y0, ui)
    back.draw(1.0)
    under.draw(1.4, clip=box)
    over.draw(1.4, clip=box)
    if page is not None:
        body.draw(1.2, clip=box)
        front.draw(1.4, clip=box)
    items.draw(1.4)
    front.cut(box)
    over.spots = over.spots + front.spots + items.spots
    _canvas[region.as_pointer()] = over


# ---- movement

def step(seconds):
    """Move everything on by that many seconds. Returns whether anything still moves."""
    now['clock'] += seconds
    busy, near = False, 1 - math.exp(-seconds * 11)
    if now['pick']:
        _ease.setdefault(now['pick'], 0.0)
    for what, value in list(_ease.items()):
        goal = 1.0 if what == now['pick'] else 0.0
        value += (goal - value) * near
        if abs(goal - value) < 0.004:
            value = goal
        else:
            busy = True
        _ease[what] = value
        if not value and not goal:
            del _ease[what]
    now['goal'] = min(max(now['goal'], 0.0), now['most'])
    move = now['goal'] - now['scroll']
    now['scroll'] = now['goal'] if abs(move) < 0.5 else now['scroll'] + move * (1 - math.exp(-seconds * 16))
    still = bpy.context.window_manager.flow_guide_still
    fizzes = bool(glass) and sum(test(glass)['gases'].values()) > 0.02
    return busy or abs(move) >= 0.5 or now['clock'] - now['opened'] < 1.2 or now['clock'] - now['note'][2] < 8 and bool(now['note'][0]) or \
        not still and (now['page'] is not None or fizzes)


def _animate():
    if not places():
        return None
    at = time.perf_counter()
    busy = step(min(at - now['tick'], 0.1))
    now['tick'] = at
    if busy:
        redraw()
    return 1 / 30 if busy else 0.25


# ---- what the buttons do

def go(page=None, back=True):
    """Open a chemical, a reaction by its number, or with None the list."""
    if back and page is not None and now['page'] != page:
        now['back'].append(now['page'])
        del now['back'][:-30]
    now.update(page=page, scroll=0.0, goal=0.0, pick=None, opened=now['clock'])
    redraw()


def usual(key):
    """A sensible first amount."""
    if key in matter.INDICATORS:
        return 0.01
    if key in {'KMnO4', 'I2'}:
        return 0.2
    return 1 if key in matter.LOOSE else 5


def make_tank(context, grams, name="Mixture"):
    """A tank with a mixture, shown in its true color. Returns it."""
    from . import api
    scene = context.scene
    base, k = name, 1
    while name in bpy.data.objects:
        k += 1
        name = f"{base} {k}"
    old = {o.name for o in scene.objects}
    made = api.build({"parts": [{"name": name, "type": 'TANK', "contents": dict(grams), "settings": {"fill": 70}}]}, scene=scene)
    obj = made[name]
    if not old:
        obj.location.z = max(obj.location.z, 0)
    if not any(o.flow_part.role in {'TANK', 'SUPPLY', 'PIPE'} for o in scene.objects if o != obj) and not scene.flow_net.look.is_property_set("contents"):
        scene.flow_net.look.contents = 'LIQUID'        # shows color, clouds and bubbles best
    _show(context, obj)
    return obj


def _show(context, obj):
    for other in context.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj
    net = context.scene.flow_net
    if net.fluid_color != 'NATURAL':
        net.fluid_color = 'NATURAL'


def make_cell(context, number):
    """A tank with electrodes and a supply for a reaction that needs current."""
    from . import api
    one, left, _right = links()[number]
    salt = {k: 100.0 if k == 'NaCl' else 40.0 for k in left if k != 'H2O'} or {'Na2SO4': 40.0}
    volts = 9.0
    names, scene = [], context.scene
    for base in ("Electrolysis Tank", "Electrodes", "Supply"):
        name, k = base, 1
        while name in bpy.data.objects:
            k += 1
            name = f"{base} {k}"
        names.append(name)
    tank, cell, supply = names
    x, y, z = scene.cursor.location
    gap = 1.6
    metal = 'STEEL' if 'CuSO4' in left else 'CARBON'
    made = api.build({"parts": [{"name": tank, "type": 'TANK', "contents": salt, "location": [x, y, z + 0.5], "settings": {"fill": 80}},
                                {"name": cell, "type": 'CELL', "tank": tank, "settings": {"anode": 'CARBON', "cathode": metal}, "location": [x, y, z + 0.62]},
                                {"name": supply, "type": 'GENERATOR', "settings": {"volts": volts}, "location": [x + gap, y, z + 0.4]}],
                      "connections": [[supply, f"{cell}.IN"]]}, scene=scene)
    _show(context, made[tank])
    return made[tank]


def click(context, action, what):
    try:
        if action == 'CHEM':
            go(what)
        elif action == 'REACTION':
            go(what)
        elif action == 'GROUP':
            now['group'] = what
            now['back'].clear()
            go()
        elif action == 'BACK':
            go(now['back'].pop() if now['back'] else None, False)
        elif action == 'POUR':
            if what in glass:
                del glass[what]
            else:
                glass[what] = usual(what)
        elif action == 'DROP':
            glass.pop(what, None)
        elif action == 'DOSE':
            key, way = what
            rows = [d for d in DOSES if (d > glass[key] * 1.001 if way > 0 else d < glass[key] * 0.999)]
            if rows:
                glass[key] = rows[0] if way > 0 else rows[-1]
        elif action == 'CLEAR':
            glass.clear()
        elif action == 'FILL':
            glass.clear()
            glass.update(recipe(what))
        elif action == 'TRY':
            if links()[what][0][2] == 'CELL':
                say(f"{make_cell(context, what).name} is in the scene, with electrodes and a supply")
            else:
                say(f"{make_tank(context, recipe(what)).name} is in the scene. " + ("It runs already" if context.scene.flow_net.live else "Calculate or go live to see it"))
        elif action == 'TANK':
            say(f"{make_tank(context, glass).name} is in the scene. " + ("It runs already" if context.scene.flow_net.live else "Calculate or go live to see it"))
        elif action == 'INTO':
            from . import api
            obj = _chosen()
            if obj:
                rows = {c.name: c.grams for c in obj.flow_part.contents}
                for key, grams in glass.items():
                    rows[key] = rows.get(key, 0.0) + grams
                api.change(obj.name, contents=rows)
                _show(context, obj)
                say(f"{obj.name} starts with it now")
    except (ValueError, RuntimeError) as err:
        say(str(err).strip().split("\n")[0], True)
    redraw()


def show(context, page=None, area=None):
    area = area or (context.area if context.area and context.area.type == 'NODE_EDITOR' else next(
        (a for a in context.screen.areas if a.type == 'NODE_EDITOR' and a.spaces.active.tree_type in guide.own() | {guide.nodes.TREE}), None))
    if area is None:
        return False
    if area.spaces.active.tree_type != EDITOR:
        guide.turn(area, EDITOR)
        now['opened'] = now['clock']
    if page is not None:
        go(page)
    return True


class FlowChemistryTree(bpy.types.NodeTree):
    """Chemicals and what they do to each other"""
    bl_idname = EDITOR
    bl_label = "Chemistry"
    bl_icon = 'MOD_FLUIDSIM'


class FLOW_OT_chemistry(bpy.types.Operator):
    bl_idname = "flow_sim.chemistry"
    bl_label = "Chemistry"
    bl_description = "Explore which chemicals react, what comes out, and put mixtures into tanks"
    page: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        page = matter.find(self.page) if self.page else None
        return {'FINISHED'} if show(context, page) else {'CANCELLED'}


class FLOW_OT_chemistry_watch(bpy.types.Operator):
    """Follows the mouse over the chemistry, and ends when it leaves"""
    bl_idname = "flow_sim.chemistry_watch"
    bl_label = "Chemistry"
    bl_options = {'INTERNAL'}
    seen = -1.0

    @classmethod
    def poll(cls, context):
        space = context.space_data
        return space and space.type == 'NODE_EDITOR' and space.tree_type == EDITOR and context.region.type == 'WINDOW'

    def invoke(self, context, event):
        cls = FLOW_OT_chemistry_watch
        if time.perf_counter() - cls.seen < 0.5:
            return {'PASS_THROUGH'}
        self.area, self.region = context.area, context.region
        done = self.modal(context, event)
        if 'FINISHED' in done:
            return done
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL', *(done & {'PASS_THROUGH'})}

    def _over(self, context, event):
        area = next((a for a in context.screen.areas if a == self.area), None)
        if area is None or area.type != 'NODE_EDITOR' or area.spaces.active.tree_type != EDITOR:
            return None
        x, y = event.mouse_x - self.region.x, event.mouse_y - self.region.y
        if not (0 <= x < self.region.width and 0 <= y < self.region.height):
            return None
        for other in area.regions:
            if other.type != 'WINDOW' and other.width > 1 and other.height > 1 \
                    and 0 <= event.mouse_x - other.x < other.width and 0 <= event.mouse_y - other.y < other.height:
                return None
        return x, y

    def cancel(self, _context):
        FLOW_OT_chemistry_watch.seen = -1.0
        now['pick'] = None

    def modal(self, context, event):
        spot = self._over(context, event)
        if spot is None:
            self.cancel(context)
            return {'FINISHED', 'PASS_THROUGH'}
        FLOW_OT_chemistry_watch.seen = time.perf_counter()
        pen = _canvas.get(self.region.as_pointer())
        found = pen.hit(*spot) if pen else None
        pick = (found[4], found[5]) if found else None
        if pick != now['pick']:
            now['pick'] = pick
            self.area.tag_redraw()
        kind = event.type
        if kind in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE', 'TRACKPADPAN'}:
            move = 90 * context.preferences.system.ui_scale * (1 if kind == 'WHEELDOWNMOUSE' else -1)
            now['goal'] += event.mouse_y - event.mouse_prev_y if kind == 'TRACKPADPAN' else move
            return {'RUNNING_MODAL'}
        if kind == 'LEFTMOUSE':
            if event.value in {'PRESS', 'DOUBLE_CLICK'} and pick:
                with context.temp_override(area=self.area, region=self.region):
                    click(bpy.context, *pick)
                self.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if kind in {'ESC', 'BACK_SPACE', 'BUTTON4MOUSE'} and event.value == 'PRESS' and now['page'] is not None:
            click(context, 'BACK', "")
            return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}


def draw_header(layout, context):
    window = context.window_manager
    layout.prop(window, "flow_chem_search", text="", icon='VIEWZOOM')
    layout.prop(window, "flow_guide_still", text="", icon='PAUSE')
    full = layout.operator("screen.screen_full_area", text="Normal Size" if context.screen.show_fullscreen else "Fill Window",
                           icon='FULLSCREEN_EXIT' if context.screen.show_fullscreen else 'FULLSCREEN_ENTER')
    full.use_hide_panels = False


def _search(_self, _context):
    now['back'].clear()
    go()


CLASSES = (FlowChemistryTree, FLOW_OT_chemistry, FLOW_OT_chemistry_watch)
_handles, _keys = [], []


def start():
    bpy.types.WindowManager.flow_chem_search = bpy.props.StringProperty(
        name="Search", description="Find chemicals by a name, a formula or any word on their page", update=_search, options={'SKIP_SAVE', 'TEXTEDIT_UPDATE'})
    if not bpy.app.background:
        _handles.append(bpy.types.SpaceNodeEditor.draw_handler_add(draw, (), 'WINDOW', 'POST_PIXEL'))
    keys = bpy.context.window_manager.keyconfigs.addon
    if keys:
        table = keys.keymaps.new(name="Node Editor", space_type='NODE_EDITOR')
        for kind, value in (('MOUSEMOVE', 'ANY'), ('LEFTMOUSE', 'PRESS'), ('WHEELUPMOUSE', 'PRESS'), ('WHEELDOWNMOUSE', 'PRESS')):
            _keys.append((table, table.keymap_items.new(FLOW_OT_chemistry_watch.bl_idname, kind, value, head=True)))


def stop():
    FLOW_OT_chemistry_watch.seen = -1.0
    if bpy.app.timers.is_registered(_animate):
        bpy.app.timers.unregister(_animate)
    for _window, area in places():
        guide.leave(area)
    for table, item in _keys:
        table.keymap_items.remove(item)
    _keys.clear()
    for handle in _handles:
        bpy.types.SpaceNodeEditor.draw_handler_remove(handle, 'WINDOW')
    _handles.clear()
    now.update(page=None, pick=None)
    now['back'].clear()
    for store in (_canvas, _ease, _tests, _made, glass):
        store.clear()
    del bpy.types.WindowManager.flow_chem_search
