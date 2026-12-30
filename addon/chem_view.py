# SPDX-License-Identifier: GPL-3.0-or-later
"""The Chemistry tab: webs of hexagons from chemical to reaction to chemical, the periodic table, and a glass to try mixtures in."""
import math
import sys
import time

import bpy

from . import added, bonds, chem_pages, chem_part, chem_web, chemistry, config_pages, elements, guide, holo, matter, reactor, views
from .canvas import Canvas, margins, stencil
from .canvas import step as step_of
from .forms import Form, scroll_bar
from .guide import CYAN, ICE, INK, SOFT, WARM, WHITE, _mix, _smooth
from .holo import ROOT3
from .pace import timed, touch

EDITOR = 'FlowChemistryTree'
RAIL, SHELF = 214, 124
GREEN, VIOLET = (0.1, 0.68, 0.5), (0.55, 0.4, 0.95)
TONES = {'NEUTRAL': (0.2, 0.67, 0.93), 'GAS': (0.35, 0.75, 0.8), 'SOLID': (0.95, 0.68, 0.1), 'DISSOLVE': (0.25, 0.55, 0.95), 'REDOX': (0.92, 0.4, 0.55),
         'METAL': (0.8, 0.5, 0.25), 'DECAY': (0.6, 0.65, 0.72), 'LIFE': GREEN, 'CELL': VIOLET}
GROUPS = ('ALL', "Chemicals"), ('ACID', "Acids"), ('BASE', "Bases"), ('SALT', "Salts"), ('METAL', "Metals"), ('GAS', "Gases"), \
    ('SOLID', "Minerals and Solids"), ('OTHER', "Fuels, Dyes, Others"), ('ALIVE', "Small Life"), ('KINDS', "Reactions"), ('NATURE', "Cycles of Nature"), ('TABLE', "Periodic Table"), ('MINE', "My Reactions"), ('PART', "Selected Part")
CLASSES_OF = 'ACID', 'BASE', 'SALT', 'METAL', 'GAS', 'SOLID', 'OTHER', 'ALIVE'      # the kinds of chemicals
GROUP_TEXT = {
    'ACID': "Acids give away H\u207a. That makes water sour, eats metals and lime, and is undone by a base.",
    'BASE': "Bases take up H\u207a, or bring OH\u207b that does. They feel slippery, and undo acids.",
    'SALT': "Salts are what an acid and a base leave behind: ions with plus and minus. In water they come apart and conduct.",
    'METAL': "Metals hold their outer electrons loosely. They conduct, and give electrons away to acids and to the ions of nobler metals.",
    'GAS': "Gases dissolve in water a little, more when it is cold, and bubble out when there is too much of them.",
    'SOLID': "Solids that hardly dissolve. They settle on the ground, and many of them are what rock, rust and scale are made of.",
    'OTHER': "Fuels of life, things that bleach or disinfect, and dyes that show the pH.",
    'ALIVE': "Living things and what they are made to do. They are not used up, they make slow reactions fast."}
KIND_TEXT = {
    'NEUTRAL': "An acid gives H\u207a to a base. Water and a salt are left, and it gets warm.", 'GAS': "One of the products leaves the water as bubbles.",
    'SOLID': "Two ions hold on to each other more than to water, and fall out as a solid.", 'DISSOLVE': "A solid goes into the water, mostly with the help of an acid.",
    'REDOX': "Electrons move from one partner to the other.", 'METAL': "A metal gives its electrons to the ions of a nobler one, or to oxygen.",
    'DECAY': "One chemical breaks up into simpler ones.", 'LIFE': "Cells and enzymes do what would take years without them.",
    'CELL': "A current forces what would never happen by itself."}
DOSES = 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200

GROUP_TONES = {'ACID': (0.96, 0.45, 0.42), 'BASE': (0.42, 0.45, 0.96), 'SALT': (0.16, 0.68, 0.92), 'METAL': (0.62, 0.52, 0.42), 'GAS': (0.30, 0.74, 0.76), 'SOLID': (0.90, 0.64, 0.16),
               'OTHER': (0.72, 0.42, 0.90), 'ALIVE': GREEN}

now = views.Own({'web': None, 'view': None, 'aim': None, 'start': None, 'framed': None, 'middle': (0, 0), 'lit': None, 'hub': None, 'drag': None,
       'side': 0.0, 'rail': 0.0, 'rail_most': 0.0, 'page': None, 'group': 'TABLE', 'open': None, 'unfold': {'ALL': 0.0, 'KINDS': 0.0}, 'back': [], 'pick': None, 'scroll': 0.0, 'goal': 0.0, 'most': 0.0, 'opened': 0.0, 'clock': 0.0, 'tick': 0.0, 'note': ("", False, 0.0), 'mark': None, 'narrow': False}, fresh={'pick', 'drag', 'note'})
glass = {}              # {chemical: grams in each liter} that the user puts together
_ease, _canvas, _tests, _made, _last = views.Own({}, None), {}, {}, {}, {}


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


def sub_of(key):
    """The finer kind of a chemical within its group, or an empty text."""
    group = group_of(key)
    if group == 'ACID':
        return "Strong" if key in {'HCl', 'H2SO4', 'HNO3'} else "Weak"
    if group == 'BASE':
        return "Strong" if key in {'NaOH', 'KOH', 'Ca(OH)2', 'CaO'} else "Weak"
    if group in {'SALT', 'SOLID'}:
        for name, parts in SUBS:
            if any(p in key for p in parts):
                return name if group == 'SALT' or name in {"Carbonates", "Sulfates", "Phosphates"} else {"Halides": "Halides"}.get(name, "Others")
        if group == 'SOLID':
            return "Hydroxides" if 'OH' in key and 'Si' not in key else "Silicates" if 'Si' in key else "Others"
        return "Others"
    if group == 'OTHER':
        return "Dyes and indicators" if key in matter.INDICATORS or key == 'Starch' else "Oxidizers" if key in {'NH2Cl', 'H2O2', 'I2', 'KMnO4', 'NaClO'} else "Fuels and food"
    return ""


SUBS = (("Carbonates", ("CO3",)), ("Phosphates", ("PO4",)), ("Sulfates", ("SO4",)), ("Nitrates and nitrites", ("NO3", "NO2")), ("From living things", ("CH3COO", "C6H5O7", "C3H5O3")),
        ("Halides", ("Cl", "Br", "I")))


def bands():
    """What the page of a group lists, in order: [(title, a line on it, color, [chemicals or numbers of reactions])]. No title while one is enough."""
    rows, group = _found(), now['group']
    text = getattr(bpy.context.window_manager, 'flow_chem_search', "").strip()
    if group == 'NATURE':
        names = list(dict.fromkeys(row[0] for row in matter.nature.REACTIONS))
        return [(n, "", GREEN, [k for k in rows if matter.CYCLES[links()[k][0][0]] == n]) for n in names if any(matter.CYCLES[links()[k][0][0]] == n for k in rows)]
    if group == 'KINDS' or group.startswith('K:'):
        kinds = [k for k in matter.KINDS if group in ('KINDS', 'K:' + k)]
        found = [(matter.KINDS[k], KIND_TEXT[k], TONES[k], [n for n in rows if links()[n][0][1] == k]) for k in kinds]
        return [b for b in found if b[3]]
    if text:
        return [("", "", CYAN, rows)]
    if group == 'ALL':
        return [(dict(GROUPS)[g], GROUP_TEXT[g], GROUP_TONES[g], [k for k in rows if group_of(k) == g]) for g in CLASSES_OF]
    parts = {n: [k for k in rows if sub_of(k) == n] for n in sorted({sub_of(k) for k in rows})}
    names = sorted(parts, key=lambda n: (n == "Others", n if group in {'ACID', 'BASE'} else -len(parts[n])))
    return [(n, "", GROUP_TONES.get(group, CYAN), parts[n]) for n in names] if len(names) > 1 else [("", "", CYAN, rows)]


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
    return {'H2O': "Most reactions here happen in it. Its oxygen pulls harder on the shared electrons than its hydrogen does, so it surrounds ions and takes salts apart.",
            'Yeast': "Living cells. They split peroxide at once, and turn sugar into alcohol and CO2. Too much heat kills them.",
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


def _solid(key):
    return key in matter.CHEMICALS and matter.CHEMICALS[key][2] == matter.S


def _entries():
    """The menu: [(group, title, icon, color, how many, the group that it lies in)]."""
    names, out = dict(GROUPS), [('PART', "Selected Part", 'TARGET', GREEN, None, None), ('TABLE', "Periodic Table", 'TABLE', CYAN, len(elements.TABLE), None), ('ATOM', "Atom Viewer", 'ATOM', CYAN, None, None)]
    if 'counts' not in _made:
        _made['counts'] = {g: sum(group_of(k) == g for k in everything()) for g in CLASSES_OF}, {k: sum(one[1] == k for one, *_ in links()) for k in matter.KINDS}
    held, kinds = _made['counts']
    out.append(('ALL', names['ALL'], 'CHEMICAL', CYAN, len(everything()), None))
    out += [(g, names[g], None, GROUP_TONES[g], held[g], 'ALL') for g in CLASSES_OF]
    out.append(('KINDS', names['KINDS'], 'LINKS', CYAN, len(links()), None))
    out += [('K:' + k, matter.KINDS[k], None, TONES[k], kinds[k], 'KINDS') for k in matter.KINDS if kinds[k]]
    return [*out, ('NATURE', names['NATURE'], 'CYCLE', GREEN, len(matter.CYCLES), None),
            ('MINE', names['MINE'], 'PLUS', WARM, len(bpy.context.scene.flow_net.reactions), None)]


def _place():
    """The entry of the menu that the open page belongs to."""
    page = now['page']
    if page is None:
        return now['group']
    if isinstance(page, int):
        return 'NATURE' if now['group'] == 'NATURE' else 'K:' + links()[page][0][1]
    if isinstance(page, tuple) and page[0] in {'ATOM', 'ELEMENT'}:
        return 'ATOM'
    key = page[1] if isinstance(page, tuple) else page
    return group_of(key) if key != 'H2O' else 'ALL'


def _rail(pen, x0, y0, x1, y1, ui):
    """The menu, from the elements up to nature. Chemicals and Reactions open and fold."""
    pen.fan([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (1, 1, 1, 0.75), low=(1, 1, 1, 0.35))
    pen.line([(x1, y0), (x1, y1)], (*CYAN, 0.35))
    top = guide.heading(pen, x0 + 22 * ui, x1 - 22 * ui, y0, y1, "CHEMISTRY", "\u5316\u5b66\u53cd\u5fdc", ui)
    y0 = added.strip(pen, x0, y0, x1, ui, 'CHEMISTRY', _lit)
    rows, chosen = _entries(), None if added.page(EDITOR) else _place()
    much = {k: _smooth(v) for k, v in now['unfold'].items()}
    lines = sum(0.82 * much[row[5]] if row[5] else 1.0 for row in rows)
    tall = min(max((top - y0 - 14 * ui) / max(lines, 1), 24 * ui), 38 * ui)
    now['side'], ceiling = x1, top
    top += added.reel(pen, now, x1, y0, top, tall * lines, ui)
    a, c, high, stem = x0 + 14 * ui, x1 - 14 * ui, top, ceiling
    for key, title, icon, color, count, inside in rows:
        child, share = inside is not None, much[inside] if inside else 1.0
        if share < 0.01:
            continue
        each = tall * (0.82 if child else 1.0) * share
        gap = min(5 * ui, tall * 0.14)
        left, low, lit = a + (20 * ui if child else 0), high - each + gap * share, _lit(('GROUP', key))
        on = key == chosen or not child and key in much and not much[key] and any(r[0] == chosen and r[5] == key for r in rows)
        if low < y0 - 1:
            break
        if high > ceiling + 1:
            high -= each
            continue
        pen.fade = share ** 2
        k = max(lit * 0.6, 1.0 if on else 0.0)
        if k > 0.01:
            pen.fan([(left, low), (c - 8 * ui, low), (c, (low + high) / 2), (c - 8 * ui, high), (left, high)], (*color, 0.26 * k), low=(*color, 0.1 * k))
        middle = (low + high) / 2 - 4 * ui
        if child:
            pen.line([(a + 9 * ui, stem), (a + 9 * ui, middle + 4 * ui), (left - 2 * ui, middle + 4 * ui)], (*CYAN, 0.45))
            stem = middle + 4 * ui
        else:
            stem = low
        pen.box(left, low, left + (3 + 2 * k) * ui, high, (*color, 0.55 + 0.45 * k))
        x, size = left + (12 + 3 * lit) * ui, (11 if child else 11.5) * ui
        if icon:
            pen.icon(icon, x, middle - 2.5 * ui, 13 * ui, (*_mix(INK, color, 0.45), 0.7 + 0.3 * k))
            x += 21 * ui
        folds = key in much
        end = c - (30 if folds else 12) * ui
        if count is not None:
            text = str(count)
            end -= pen.wide(text, 9.5 * ui)
            pen.text(end, middle + 0.5 * ui, text, 9.5 * ui, (*_mix(SOFT, color, 0.5), 1))
        pen.text(x, middle, pen.fit(title, size, end - x - 6 * ui, 0, on or not child), size, (*_mix(SOFT, INK, 0.45 + 0.55 * k), 1), on or not child)
        pen.fade = 1.0
        if share > 0.5:
            pen.spot(left, low, c, high, 'GROUP', key)
        if folds:
            glow, turn, r = _lit(('FOLD', key)), math.radians(-90 * much[key]), 4.5 * ui
            px, py = c - 17 * ui, middle + 4 * ui
            if glow > 0.02:
                pen.circle(px, py, 10 * ui, (*CYAN, 0.22 * glow), 20)
            pen.line([(px + r * (u * math.cos(turn) - v * math.sin(turn)), py + r * (u * math.sin(turn) + v * math.cos(turn))) for u, v in ((-0.5, 1), (0.6, 0), (-0.5, -1))],
                     (*_mix(CYAN, INK, 0.3 + 0.4 * glow), 1))
            pen.spot(c - 30 * ui, low, c, high, 'FOLD', key)
        high -= each


def _found():
    """Chemicals and reactions that fit the chosen group and the search."""
    text = getattr(bpy.context.window_manager, 'flow_chem_search', "").lower().split()
    if now['group'] in {'KINDS', 'NATURE'} or now['group'].startswith('K:'):
        rows, only = [], now['group'] == 'NATURE'
        order = {row[1]: k for k, row in enumerate(matter.nature.REACTIONS)}
        for k, (one, left, right) in sorted(enumerate(links()), key=lambda r: order.get(r[1][0][0], -1) if only else r[0]):
            if only and one[0] not in matter.CYCLES or now['group'].startswith('K:') and one[1] != now['group'][2:]:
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
    if now['narrow'] and not any(b[2] == 'BACK' for b in buttons):      # there is no room for the menu at the left
        buttons = (("Selected", 'TARGET', 'GROUP', 'PART', GREEN), ("Elements", 'TABLE', 'GROUP', 'TABLE', CYAN), ("Chemicals", 'CHEMICAL', 'GROUP', 'ALL', CYAN),
                   ("Reactions", 'LINKS', 'GROUP', 'KINDS', CYAN))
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
        x = _button(pen, x, y1 - 29 * ui - 12 * small, text, icon, action, what, small, tone, what == now['group'] if action == 'GROUP' else k == len(buttons) - 1 and action != 'BACK') + 10 * small
    return bar


def _plus(pen, x, y, key, ui):
    lit, on = _lit(('POUR', key)), key in glass
    tone = GREEN if on else CYAN
    pen.box(x, y, x + 18 * ui, y + 18 * ui, (*_mix(WHITE, tone, 1.0 if on else 0.15 + 0.7 * lit), 1), 9 * ui, (*tone, 0.9))
    pen.icon('CHECK' if on else 'PLUS', x + 5 * ui, y + 5 * ui, 8 * ui, (*(WHITE if on or lit > 0.5 else tone), 1))
    pen.spot(x - 3 * ui, y - 3 * ui, x + 21 * ui, y + 21 * ui, 'POUR', key)


def _known_facts(key):
    """[(what, value)] for the pane beside a web."""
    if key == 'H2O':
        return [("Everyday state", "Liquid"), ("Weight of a mole", "18.02 g"), ("Freezes and boils", "0 \u00b0C and 100 \u00b0C at 1 atm"), ("pH when pure", "7 at 25 \u00b0C"), ("Reactions", "")]
    if key not in matter.CHEMICALS:
        return []
    made, used = around(key)
    rows = [("As it is sold or found", matter.CHEMICALS[key][2].capitalize())] + ([("Weight of a mole", f"{_molar(key):.4g} g")] if key not in matter.LOOSE else [])
    for text in _facts(key)[2:]:
        rows.append(("In water", text))
    return rows + [("Reactions", f"{len(made)} make it, {len(used)} use it")]


def _facts(key):
    """Short facts on a chemical."""
    out = []
    if key in matter.CHEMICALS:
        out += [matter.CHEMICALS[key][2], f"{_molar(key):.4g} g/mol" if key not in matter.LOOSE and chemistry.atoms(key) else ""]
        for solid in matter.CHEMICALS[key][1]:
            if solid in matter.SOLIDS:
                k = matter.SOLIDS[solid][2]
                out.append(f"{k['g']:g} g/L dissolves" if isinstance(k, dict) else "Stays solid in water" if k is not None or solid in matter.SOLID_COLOR else "Reacts with water")
                break
        if key in matter.GASES:
            out.append(f"{matter.GASES[key][2] * _molar(key):.2g} g/L dissolves at 1 atm")
    return out


def _node(under, pen, number, x, y, wide, tall, ui):
    """A reaction as a pane, with its sign in a hexagon."""
    one = links()[number][0]
    tone, lit = TONES[one[1]], _lit(('REACTION', number))
    r = tall * 0.44
    hx = x + r * 0.9 + 6 * ui
    holo.panel(under, x + r * 0.9, y + 2 * ui, x + wide, y + tall - 2 * ui, tone, ui, lit, 9, sweep=(now['clock'] * 0.8) % 1.6 if lit > 0.4 else None, fill=0.10)
    holo.cell(under, hx, y + tall / 2, r, tone, lit, now['clock'], 0.45, deep=False)
    size = r * 0.95
    pen.shape(holo.SIGNS[one[1]], hx - size / 2, y + tall / 2 - size / 2, size, (*_mix(tone, INK, 0.35), 1))
    left, room = hx + r + 8 * ui, x + wide - hx - r - 20 * ui
    pen.text(left, y + tall - 18 * ui, pen.fit((matter.KINDS[one[1]]).upper(), 8.5 * ui, room, 0, True), 8.5 * ui, (*_mix(tone, INK, 0.35), 1), True)
    size = 11 * ui
    pen.text(left, y + tall - 34 * ui, pen.fit(line_of(one[0]), size, room, 0, True), size, (*INK, 1), True)
    if tall > 50 * ui:
        pen.text(left, y + tall - 50 * ui, pen.fit(one[3], 9.5 * ui, room), 9.5 * ui, (*SOFT, 1))
    pen.spot(x, y, x + wide, y + tall, 'REACTION', number)


def _look(key):
    """How a chemical shows as a small body: 'SOLID', 'GAS', 'LIFE' or 'LIQUID'."""
    group = group_of(key)
    return 'LIFE' if group == 'ALIVE' else 'GAS' if group == 'GAS' else 'SOLID' if _solid(key) else 'LIQUID'


def _hex(under, over, kind, what, x, y, r, tone, ui, lit=0.0, solid=1.0, count=0, action=None, own=None, more=0):
    """One hexagon of the web, of a list or of the table, with as much text as fits. Keeps where it is for the next page to start from."""
    _last[(kind, what)] = x, y, r
    lit, solid, turn = step_of(lit), step_of(solid), round((x + y) * 0.0011 % 1.0, 2)
    key = None if lit > 0.05 else (kind, what, r, tone, ui, lit, solid, count, action, own, more, turn)      # light runs down a lit one all the time
    stencil((under, over), ('HEX', *key) if key else None, x, y,
            lambda low, high, x, y: _hexagon(low, high, kind, what, x, y, r, tone, ui, lit, solid, count, action, own, more, turn))


def _hexagon(under, over, kind, what, x, y, r, tone, ui, lit, solid, count, action, own, more, turn):
    beat = now['clock']
    if kind == 'REACTION':
        one = links()[what][0]
        tone = TONES[one[1]]
        holo.cell(under, x, y, r, tone, lit, beat, 0.42, solid, turn=turn)
        size, high = r * 0.62, y + (0.0 if r > 30 * ui else -0.31 * r)
        over.shape(holo.SIGNS[one[1]], x - size / 2, high, size, (*_mix(tone, INK, 0.4), solid))
        if r > 30 * ui:
            holo.words(over, x, y - r * 0.2, matter.KINDS[one[1]], min(r * 0.17, 12 * ui), r * 1.45, (*_mix(tone, INK, 0.6), solid), True)
    elif kind == 'ELEMENT':
        one = elements.FIND[what]
        tone = elements.KINDS[one.kind][1]
        held = len(elements.holding(what))
        holo.cell(under, x, y, r, tone, lit, beat, 0.34 if held else 0.13, solid, turn=turn)
        size = r * (0.62 if r > 30 * ui else 0.8)
        big = what + (_low_number(count) if count > 1 else "")
        over.text(x - over.wide(big, size, 0, True) / 2, y - size * 0.34, big, size, (*_mix(tone, INK, 0.72), solid), True)
        if r > 30 * ui:
            small = r * 0.19
            text = str(one.number)
            over.text(x - over.wide(text, small) / 2, y + r * 0.52, text, small, (*_mix(tone, INK, 0.45), solid))
            holo.words(over, x, y - r * 0.44, one.name, r * 0.175, r * 1.4, (*_mix(tone, INK, 0.6), solid), lines=1)
        if held and action == 'ELEMENT':
            holo.glow_dot(under, x, y - r * 0.76, r * 0.22, tone, 0.8 * solid)
            over.circle(x, y - r * 0.76, r * 0.055, (*_mix(tone, WHITE, 0.2), solid), 8)
    else:
        holo.cell(under, x, y, r, tone, lit, beat, 0.10, solid, turn=turn)
        big = r > 34 * ui
        if big:                 # its elements, at the corners of the ring
            for k, e, _n in chem_pages.ring(what):
                px, py = chem_pages.corner(x, y, r * 0.86, k)
                shade = elements.KINDS[e.kind][1]
                holo.glow_dot(under, px, py, r * 0.13, shade, 0.7 * solid)
                over.circle(px, py, r * 0.045, (*_mix(shade, INK, 0.1), solid), 10)
        holo.orb(over, x, y + r * (0.45 if big else 0.36), r * (0.22 if big else 0.25), _mix(WHITE, paint_of(what), solid), _look(what), tone)
        top = (f"{count:g} " if count and count != 1 else "") + matter.pretty(what)
        size = min(r * 0.29, 21 * ui)
        size = min(size, size * r * 1.56 / max(over.wide(top, size, 0, True), 1))
        name = name_of(what)
        if name == matter.pretty(what):
            top = ""
        if top:
            over.text(x - over.wide(top, size, 0, True) / 2, y - r * (0.10 if big else 0.28), top, size, (*INK, solid), True)
        if big:
            small = min(r * 0.168, 12.5 * ui)
            holo.words(over, x, y - r * (0.31 if top else 0.08), name, small, r * 1.42, (*_mix(SOFT, INK, 0.25), solid), not top)
        elif not top:
            holo.words(over, x, y - r * 0.2, name, r * 0.2, r * 1.5, (*INK, solid), True, lines=1)
        if more > 0 and r > 24 * ui:       # how many reactions wait in it, as marks along its lower edge
            for k in range(min(more, 8)):
                over.circle(x + (k - (min(more, 8) - 1) / 2) * r * 0.11, y - r * (0.72 if big else 0.62), r * 0.032, (*_mix(tone, INK, 0.15), 0.9 * solid), 6)
    if action:
        wide = r * 0.84
        over.spot(x - wide, y - r * 0.8, x + wide, y + r * 0.8, action, what if own is None else own)


def _low_number(n):
    return "".join(chr(0x2080 + int(c)) for c in str(n))


def _hint(pen, x0, x1, y0, ui, idle):
    """The line at the foot of a page that says what the mouse is on. Returns its height."""
    tall = 58 * ui
    edge = 28 * ui
    kind, what = _under() or (None, None)
    tone, small, title, line = CYAN, "", "", idle
    if kind == 'REACTION':
        one = links()[what][0]
        tone, small, title, line = TONES[one[1]], matter.KINDS[one[1]], line_of(one[0]), f"{one[3]}. {nice(one[4])}"
    elif kind == 'CHEM':
        made, used = around(what)
        name = name_of(what)
        title = name if name == matter.pretty(what) else f"{matter.pretty(what)}   {name}"
        small, line = f"Made by {len(made)}, takes part in {len(used)}", nice(text_of(what))
    elif kind == 'ELEMENT':
        one = elements.FIND[what]
        tone, small, title, line = elements.KINDS[one.kind][1], f"Element {one.number}", one.name, one.text
    k = _ease.get('hint', 0.0)
    a, b, c, d = x0 + edge, y0 + 12 * ui, x1 - edge, y0 + tall - 2 * ui
    holo.panel(pen, a, b, c, d, tone, ui, 0.35 * k, 9, deep=False, fill=0.05)
    if title:
        end = pen.text(a + 16 * ui, d - 18 * ui, pen.fit(title, 12.5 * ui, (c - a) * 0.7, 0, True), 12.5 * ui, (*INK, 1), True)
        pen.text(end + 14 * ui, d - 17.5 * ui, pen.fit(small.upper(), 8 * ui, c - end - 30 * ui), 8 * ui, (*_mix(tone, INK, 0.3), 1), True, apart=1 * ui)
        pen.text(a + 16 * ui, b + 9 * ui, pen.fit(line, 10.5 * ui, c - a - 32 * ui), 10.5 * ui, (*_mix(INK, SOFT, 0.4), 1))
    else:
        pen.icon('TARGET', a + 15 * ui, (b + d) / 2 - 6 * ui, 12 * ui, (*tone, 1))
        pen.text(a + 36 * ui, (b + d) / 2 - 4 * ui, pen.fit(line, 11 * ui, c - a - 52 * ui), 11 * ui, (*SOFT, 1))
    return tall


def _under():
    """(kind, what) of the hexagon below the mouse, or None."""
    pick = now['pick']
    if not pick:
        return None
    if pick[0] == 'CELL':
        cell = now['web'].cells.get(pick[1]) if now['web'] else None
        return (cell.kind, cell.what) if cell else None
    return pick if pick[0] in {'CHEM', 'REACTION', 'ELEMENT'} else ('CHEM', pick[1]) if pick[0] == 'POUR' else None


def _still():
    return bpy.context.window_manager.flow_guide_still


def _beat():
    """What the pulses in the beams go by, or None while everything should stay still."""
    return None if _still() else now['clock']


def _comb(under, mid, over, room, ui):
    """All chemicals of a group as a honeycomb. The one below the mouse lights up its links to the others."""
    x0, y0, x1, bar = room
    groups, edge = bands(), 28 * ui
    wide = x1 - x0 - 2 * edge
    head = lambda band: (34 if band[0] else 0) * ui
    best = None
    for r in (78, 72, 66, 60, 56, 52):          # as large as fits without scrolling
        r *= ui
        count = max(int(wide / (ROOT3 * r) - 0.5), 1)
        tall = sum(head(b) + (math.ceil(len(b[3]) / count) * 1.5 + 0.5) * r for b in groups) + 14 * ui * max(len(groups) - 1, 0)
        best = r, count, tall
        if tall + 2 * edge <= bar - y0:
            break
    r, count, tall = best
    now['most'] = max(tall + 2 * edge - (bar - y0), 0.0)
    most = max((len(b[3]) for b in groups), default=0)
    left = x0 + edge + (max((wide - (min(count, max(most, 1)) + 0.5) * ROOT3 * r) / 2, 0) if len(groups) < 2 else 0)
    age, places_ = now['clock'] - now['opened'], {}
    y = bar - edge + now['scroll'] + (8 * ui if groups and groups[0][0] else 0)
    for band in groups:
        if band[0] and y0 - 40 * ui < y < bar + 40 * ui:
            _band(under, over, x0 + edge, x1 - edge, y, band, ui)
        y -= head(band)
        for k, key in enumerate(band[3]):
            j = k // count
            places_[key] = left + (k % count + 0.5 + 0.5 * (j % 2)) * ROOT3 * r, y - r - j * 1.5 * r
        y -= (math.ceil(len(band[3]) / count) * 1.5 + 0.5) * r + 14 * ui
    hub, hot = _hub('CHEM')
    kin = {}
    if hub in places_:
        for number, one, a, b in sum(around(hub), []):
            for other in (*a, *b):
                kin.setdefault(other, TONES[one[1]])
        for other, tone in kin.items():
            if other in places_:
                holo.beam(mid, holo.bow(places_[hub], places_[other], r * 0.8), tone, ui, 0.5 * hot, _beat(), True, 0.85 * hot)
    for key, (x, y) in places_.items():
        if y - r > bar or y + r < y0:
            continue
        far = math.hypot(x - (x0 + x1) / 2, y - (y0 + bar) / 2) / max(x1 - x0, 1)
        come = _smooth((age - 0.5 * far) / 0.35)
        if come <= 0:
            continue
        under.fade = over.fade = come
        lit = max(_lit(('CHEM', key)), 0.8 * _lit(('POUR', key)))
        solid = 1.0 if key == hub or key in kin else 1 - 0.55 * hot
        _hex(under, over, 'CHEM', key, x, y, r * (0.7 + 0.3 * come) * 0.955, kin.get(key, GROUP_TONES.get(group_of(key), CYAN)), ui, max(lit, 0.55 * hot if key in kin else 0), solid, action='CHEM')
        if lit > 0.05 or key in glass:
            _plus(over, x - 9 * ui, y - r * 0.93, key, ui)
    under.fade = over.fade = 1.0
    if not places_:
        over.text(x0 + edge, (y0 + bar) / 2, "Nothing found. Try another word", 13 * ui, (*SOFT, 1))


def _band(under, over, x0, x1, y, band, ui):
    """The heading of a part of a list, with a line on what it is about."""
    title, line, tone, rows = band
    holo.cell(under, x0 + 8 * ui, y - 10 * ui, 8 * ui, tone, 0.0, 0.0, 0.5, deep=False)
    end = over.text(x0 + 24 * ui, y - 14 * ui, title, 13 * ui, (*INK, 1), True)
    end = over.text(end + 9 * ui, y - 13.5 * ui, str(len(rows)), 10 * ui, (*_mix(tone, INK, 0.2), 1), True)
    if line and x1 - end > 160 * ui:
        end = over.text(end + 16 * ui, y - 13.5 * ui, over.fit(line, 10.5 * ui, x1 - end - 60 * ui), 10.5 * ui, (*SOFT, 1))
    if x1 - end > 40 * ui:
        under.line([(end + 14 * ui, y - 10 * ui), (x1, y - 10 * ui)], (*tone, 0.35))


def _hub(kind):
    """(what the light goes out from in a list, how strong it is)."""
    found = _under()
    if found and found[0] == kind:
        now['hub'] = found
    hub = now['hub']
    if not hub or hub[0] != kind:
        return None, 0.0
    return hub[1], max(_lit(hub), _lit(('POUR', hub[1])))


def _home(under, mid, over, items, room, ui):
    x0, y0, x1, y1 = room
    names = dict(GROUPS)
    if now['group'] == 'TABLE':
        bar = _top(items, room, ui, "Periodic Table", "All 118 elements. The ones with a bright dot are in chemicals of the library", [])
        foot = _hint(items, x0, x1, y0, ui, "Everything is made of these. Point at one to see what it joins with, click it to look into its atom")
        _table(under, mid, over, items, (x0, y0 + foot, x1, bar), ui)
        return x0, y0 + foot, x1, bar
    lists = now['group'] in {'KINDS', 'NATURE'} or now['group'].startswith('K:')
    kind = now['group'][2:]
    line = KIND_TEXT[kind] if kind in KIND_TEXT and now['group'].startswith('K:') else GROUP_TEXT.get(now['group']) or (
        "How elements move around through water, rock, air and life" if now['group'] == 'NATURE' else "What chemicals do to each other. Click one to see how it works, and to try it" if lists else
        "Made of the elements and sorted by what they do. Click one to see its ring. The plus puts it into the glass")
    bar = _top(items, room, ui, names.get(now['group']) or matter.KINDS[kind], line, [])
    foot = _hint(items, x0, x1, y0, ui, "Point at a chemical to light up everything that it reacts with or turns into" if not lists else "Point at a reaction to read about it")
    y0 += foot
    if not lists:
        _comb(under, mid, over, (x0, y0, x1, bar), ui)
        scroll_bar(now, items, x1, y0, bar, ui)
        return x0, y0, x1, bar
    groups = bands()
    edge, gap, least, tall = 28 * ui, 16 * ui, 340 * ui, 66 * ui
    count = max(int((x1 - x0 - 2 * edge + gap) / (least + gap)), 1)
    each = (x1 - x0 - 2 * edge - gap * (count - 1)) / count
    y, k = bar - edge + 8 * ui + now['scroll'], 0
    first = y
    for band in groups:
        if y0 - 40 * ui < y < bar + 40 * ui:
            _band(under, over, x0 + edge, x1 - edge, y, band, ui)
        y -= 32 * ui
        for n, key in enumerate(band[3]):
            x, low = x0 + edge + (n % count) * (each + gap), y - tall - (n // count) * (tall + gap)
            if low > bar or low + tall < y0:
                continue
            come = _smooth((now['clock'] - now['opened'] - 0.012 * k) / 0.3)
            k += 1
            under.fade = over.fade = come
            _node(under, over, key, x, low - (1 - come) * 14 * ui, each, tall, ui)
        under.fade = over.fade = 1.0
        y -= math.ceil(len(band[3]) / count) * (tall + gap) + 12 * ui
    now['most'] = max(first - y + edge - (bar - y0), 0.0)
    if not groups:
        over.text(x0 + edge, (y0 + bar) / 2, "Nothing found. Try another word", 13 * ui, (*SOFT, 1))
    scroll_bar(now, items, x1, y0, bar, ui)
    return x0, y0, x1, bar


def _changed():
    bpy.ops.ed.undo_push(message="Change the Chemistry")
    redraw()


form = Form('CHEMISTRY', _ease, config_pages.own, _changed, say, explain=config_pages.explained)


def _mine(body, front, items, room, region, ui):
    """The reactions that the user wrote."""
    x0, y0, x1, y1 = room
    bar = _top(items, room, ui, "My Reactions", now['note'][0] if now['clock'] - now['note'][2] < 8 and now['note'][0] else "Reactions of your own, for this scene", [])
    edge, gap, high = 28 * ui, 18 * ui, bar - 18 * ui
    plans = config_pages.reactions()
    count = max(min(int((x1 - x0 - 2 * edge) / (330 * ui)), 3, len(plans)), 1)
    each = min((x1 - x0 - 2 * edge - gap * (count - 1)) / count, 460 * ui)
    rows = form.panels(front, plans, 'NET', each, ui, region, (y0, high))
    tall = guide.columns(body, front, rows, x0 + edge, each, gap, count, y0, high, now['clock'] - now['opened'], now['scroll'], ui)
    now['most'] = max(tall + 30 * ui - (high - y0), 0.0)
    scroll_bar(now, items, x1, y0, high, ui)
    return x0, y0, x1, bar


def _table(under, mid, over, items, room, ui):
    """The periodic table in hexagons, with a readout in the gap at its top."""
    x0, y0, x1, y1 = room
    edge = 24 * ui
    r = min((x1 - x0 - 2 * edge) / (18.5 * ROOT3), (y1 - y0 - 1.4 * edge) / 14.3)
    now['most'] = 0.0
    wide = ROOT3 * r
    left, top = (x0 + x1) / 2 - 18.5 * wide / 2, (y0 + y1) / 2 + 14.3 * r / 2
    at = lambda column, row: (left + (column - 0.5 + 0.5 * ((row - 1) % 2)) * wide, top - r - (row - 1) * 1.5 * r - (0.8 * r if row > 7 else 0))
    age = now['clock'] - now['opened']
    text = getattr(bpy.context.window_manager, 'flow_chem_search', "").lower().split()
    hub, hot = _hub('ELEMENT')
    kin = {e.symbol for key in elements.holding(hub) for e, _n in elements.inside(key)} - {hub} if hub else set()
    spots = {e.symbol: at(e.column, e.row) for e in elements.TABLE}
    if hub:
        for other in kin:
            holo.beam(mid, holo.bow(spots[hub], spots[other], r * 0.8), elements.KINDS[elements.FIND[other].kind][1], ui, 0.5 * hot, _beat(), True, 0.85 * hot)
    for e in elements.TABLE:
        x, y = spots[e.symbol]
        come = _smooth((age - 0.03 * e.column - 0.02 * e.row) / 0.35)
        if come <= 0:
            continue
        under.fade = over.fade = come
        fits = all(w in f"{e.number} {e.symbol} {e.name} {elements.KINDS[e.kind][0]} {e.text}".lower() for w in text)
        solid = (1.0 if e.symbol == hub or e.symbol in kin or not hub else 1 - 0.5 * hot) * (1.0 if fits else 0.25)
        _hex(under, over, 'ELEMENT', e.symbol, x, y, r * 0.95 * (0.7 + 0.3 * come), CYAN, ui, max(_lit(('ELEMENT', e.symbol)), 0.5 * hot if e.symbol in kin else 0.0), solid, action='ELEMENT')
    under.fade = over.fade = _smooth((age - 0.35) / 0.3)
    # Where the two rows below belong
    for row, name in ((6, "57 to 71"), (7, "89 to 103")):
        x, y = at(3, row)
        tone = elements.KINDS['LANTHANIDE' if row == 6 else 'ACTINIDE'][1]
        under.line(holo.hexagon(x, y, r * 0.86), (*tone, 0.5), True)
        size = r * 0.2
        holo.words(over, x, y - size * 0.35, name, size, r * 1.6, (*_mix(tone, INK, 0.4), 1), lines=1)
    # The readout
    a, c = at(3, 2)[0] - wide * 0.45, at(12, 1)[0] + wide * 0.4
    d, b = top - r * 0.1, at(4, 4)[1] + r * 1.3
    if d - b > 74 * ui:
        items.fade = under.fade
        _reads(items, items, hub if hot > 0.02 else None, a, b, c, d, ui)
        items.fade = 1.0
    under.fade = over.fade = 1.0


def _reads(under, over, symbol, x0, y0, x1, y1, ui):
    """What the table says about the element below the mouse, or else what its colors mean."""
    tall = y1 - y0
    s = min(max(tall / (190 * ui), 0.62), 1.35) * ui
    e = elements.FIND.get(symbol)
    tone = elements.KINDS[e.kind][1] if e else CYAN
    holo.panel(under, x0, y0, x1, y1, tone, s, 0.3 if e else 0.0, 14)
    holo.scale(under, x0 + 20 * s, y1 - 4 * s, x0 + (x1 - x0) * 0.6, tone, s, 0.35)
    if e is None:
        over.text(x0 + 22 * s, y1 - 32 * s, "KINDS OF ELEMENTS", 11 * s, (*INK, 1), True, apart=1.4 * s)
        rows = list(elements.KINDS.items())
        each, step = (x1 - x0 - 44 * s) / 2, (tall - 58 * s) / 5
        for k, (key, (name, color)) in enumerate(rows):
            x, y = x0 + 22 * s + (k // 5) * each, y1 - 46 * s - (k % 5 + 0.5) * step
            holo.cell(under, x + 9 * s, y, 9 * s, color, 0.0, 0.0, 0.45, deep=False)
            over.text(x + 26 * s, y - 4 * s, over.fit(name, 11 * s, each - 60 * s), 11 * s, (*_mix(INK, SOFT, 0.2), 1))
        return
    q = min(tall * 0.36, (x1 - x0) * 0.16)
    cx, cy = x0 + q + 24 * s, (y0 + y1) / 2 - 2 * s
    holo.shells(under, over, cx, cy, q, e.shells, tone, 0.0 if _still() else now['clock'], s)
    over.text(cx - over.wide(e.symbol, q * 0.42, 0, True) / 2, cy - q * 0.15, e.symbol, q * 0.42, (*INK, 1), True)
    left, room = cx + q + 24 * s, x1 - cx - q - 42 * s
    over.text(left, y1 - 36 * s, over.fit(e.name, 19 * s, room, 0, True), 19 * s, (*INK, 1), True)
    over.text(left, y1 - 52 * s, over.fit(f"{elements.KINDS[e.kind][0].upper()}   NUMBER {e.number}", 8.5 * s, room, 0, True), 8.5 * s, (*_mix(tone, INK, 0.35), 1), True)
    held, now_ = elements.holding(symbol), elements.state(e)
    x = left
    for label, value in (("Weight", elements.weight(e)), ("In a room", (now_ or "not known").capitalize()), ("In the library", f"{len(held)} chemicals" if len(held) != 1 else "1 chemical")):
        x = holo.readout(over, x, y1 - 84 * s, label, value, tone, s, 12) + 24 * s
    y = y1 - 100 * s
    for line in over.wrap(e.text, 10.5 * s, room)[:max(int((y - y0 - 6 * s) / (15 * s)), 0)]:
        y -= 15 * s
        over.text(left, y, line, 10.5 * s, (*_mix(INK, SOFT, 0.35), 1))


# ---- the web of one chemical, or of one element

def _weave(kind, what):
    """A new web, or the one of now if the hexagon lies in it."""
    web = chem_web.Web(kind, what, around, now['clock'])
    if kind == 'ELEMENT':
        web.open((0, 0), now['clock'], elements.holding(what))
    else:
        web.open((0, 0), now['clock'])
    old = _last.get((kind, what))
    now.update(web=web, start=old, aim=None)
    return web


def _frame(room, ui):
    """Set where the view should go: all of the web while that stays readable, or else what was opened last."""
    x0, y0, x1, y1 = room
    web = now['web']
    fit = lambda box: min((x1 - x0) / (box[2] - box[0]), (y1 - y0) / (box[3] - box[1]))
    whole, last = web.box(), web.opened[-1] if web.opened else None
    least = 44 * ui
    if fit(whole) < least and len(web.opened) > 1:
        whole = web.box(last)
    size = min(max(fit(whole), 31 * ui), 76 * ui)
    cx, cy = (whole[0] + whole[2]) / 2, (whole[1] + whole[3]) / 2
    if fit(whole) < size:       # more than fits, so the opened one stays in the middle
        cx, cy = chem_web.spot(last or (0, 0))
    now['aim'] = cx, cy, size
    if now['view'] is None or now['start']:
        old = now['start']
        if old and x0 < old[0] < x1 and y0 < old[1] < y1:       # it glides from where it was
            now['view'] = [((x0 + x1) / 2 - old[0]) / old[2], ((y0 + y1) / 2 - old[1]) / old[2], old[2]]
        else:
            now['view'] = [cx, cy, size * 0.8]
        now['start'] = None
    now['framed'] = web.version, id(web), round(x1 - x0), round(y1 - y0)


def _webpage(under, mid, over, items, page, room, ui):
    """The web: hexagons for chemicals and reactions, and beams between them. At the left what the opened one is."""
    x0, y0, x1, y1 = room
    element = page[1] if isinstance(page, tuple) else None
    if element:
        e = elements.FIND[element]
        tone, title, line = elements.KINDS[e.kind][1], f"{e.symbol}   {e.name}", f"Element {e.number}   {elements.weight(e)} g/mol   {elements.KINDS[e.kind][0]}"
        buttons = [("Back", 'BACK', 'BACK', "", CYAN), ("Periodic Table", 'BOOK', 'GROUP', 'TABLE', CYAN), ("Look into the Atom", 'ATOM', 'ELEMENT', element, tone)]
    else:
        tone, poured = CYAN, page in glass
        title, line = f"{matter.pretty(page)}   {name_of(page)}" if name_of(page) != page else page, "   ".join(t for t in _facts(page) if t)
        buttons = [("Back", 'BACK', 'BACK', "", CYAN), ("In the Glass" if poured else "Put in the Glass", 'CHECK' if poured else 'PLUS', 'POUR', page, GREEN if poured else CYAN),
                   ("What It Is Made Of", 'ATOM', 'CHEM', page, CYAN)]
    bar = _top(items, room, ui, title, line, buttons, tone)
    want = _want(page)
    web = now['web']
    if web is None or not any((web.cells[at].kind, web.cells[at].what) == want for at in web.opened if at in web.cells):
        web = _weave(*want)
    alone = len(web.cells) == 1
    foot = _hint(items, x0, x1, y0, ui, ("Click a chemical to see what it does" if element else "Click a chemical to open it outward, a reaction to try it") + ". Drag to move, and zoom with the wheel" if not alone else
                 "No chemical of the library holds it" if element else "A dye. It only shows the pH" if page in matter.INDICATORS else "The library has no reaction with it")
    low, side = y0 + foot, 0
    if x1 - x0 > 820 * ui and bar - low > 250 * ui:
        side = 268 * ui
        _side(items, page, x0 + 28 * ui, low + 8 * ui, x0 + 28 * ui + side, bar - 20 * ui, tone, ui)
        side += 28 * ui
    box = x0, low, x1, bar         # the web goes on behind the pane
    inner = x0 + side + 22 * ui, low + 12 * ui, x1 - 22 * ui, bar - 14 * ui
    if now.get('framed') != (web.version, id(web), round(inner[2] - inner[0]), round(inner[3] - inner[1])):
        _frame(inner, ui)
    vx, vy, size = now['view']
    mx, my = (inner[0] + inner[2]) / 2, (inner[1] + inner[3]) / 2
    now['middle'] = mx, my
    clock, where = now['clock'], {}
    if alone and element:
        q = min(inner[2] - inner[0], inner[3] - inner[1]) * 0.40
        holo.dial(under, mx, my, q * 1.08, tone, 0.0 if _still() else clock, ui)
        holo.shells(under, over, mx, my, q, elements.FIND[element].shells, tone, 0.0 if _still() else clock, ui * 1.4, _smooth((clock - now['opened']) / 0.8))
        over.text(mx - over.wide(element, q * 0.36, 0, True) / 2, my - q * 0.13, element, q * 0.36, (*INK, 1), True)
        return box

    def place(at):
        """Where a hexagon is on the screen, on its way out of the one that it hangs on."""
        if at not in where:
            cell = web.cells[at]
            x, y = chem_web.spot(at)
            x, y = mx + (x - vx) * size, my + (y - vy) * size
            come = 1.0
            if cell.source is not None and cell.source in web.cells:
                sx, sy, _k = place(cell.source)
                come = _smooth((clock - cell.born - 0.12 - 0.018 * cell.order - (0.1 if cell.kind == 'CHEM' and cell.number is not None else 0)) / 0.45)
                x, y = sx + (x - sx) * come, sy + (y - sy) * come
            where[at] = x, y, come
        return where[at]
    chosen = now['pick'][1] if now['pick'] and now['pick'][0] == 'CELL' else None
    if chosen in web.cells:
        now['lit'] = chosen
    lit_at = now['lit'] if now['lit'] in web.cells else None
    hot = _lit(('CELL', lit_at)) if lit_at is not None else 0.0
    chain = web.chain(lit_at) if hot > 0 else set()
    same = web.cells[lit_at].what if hot > 0 and web.cells[lit_at].kind == 'CHEM' else None
    beat = _beat()
    opened = set(web.opened)
    for at, cell in web.cells.items():
        if cell.source is None or cell.source not in web.cells:
            continue
        x, y, come = place(at)
        sx, sy, _k = place(cell.source)
        color = TONES[links()[cell.number][0][1]] if cell.number is not None else tone
        on = hot if at in chain and cell.source in chain else 0.0
        fade = come * (1.0 if on or not chain else 1 - 0.45 * hot)
        far = cell.kind == 'REACTION' or cell.number is None
        points = holo.bent((sx, sy), (x, y), size * 0.86) if far else [(sx, sy), (x, y)]
        if far:
            holo.beam(under, points, color, ui, max(on, 0.15), beat if on > 0.2 or len(web.cells) < 60 else None, cell.way > 0, fade)
    for at, cell in web.cells.items():
        x, y, come = place(at)
        if come <= 0.01 or not (box[0] - size < x < box[2] + size and box[1] - size < y < box[3] + size):
            continue
        color = TONES[links()[cell.number][0][1]] if cell.number is not None else tone if cell.source is None or cell.kind == 'ELEMENT' else GROUP_TONES.get(group_of(cell.what), CYAN)
        own = _lit(('CELL', at))
        lit = max(own, 0.55 * hot if at in chain else 0.0, 0.8 * hot if same and cell.what == same else 0.0, 0.35 if at in opened else 0.0)
        solid = 1.0 if at in chain or at in opened or not chain or cell.what == same else 1 - 0.45 * hot
        mid.fade = over.fade = come
        scale_ = 0.95 * (0.6 + 0.4 * come)
        if at in opened:
            holo.dial(mid, x, y, size * 1.24, tone, 0.0 if beat is None else clock, ui, 0.9)
        _hex(mid, over, cell.kind, cell.what, x, y, size * scale_, color, ui, lit, solid, action='CELL', own=at, more=0 if at in opened else cell.more)
        if cell.number is not None and cell.kind == 'CHEM' and come > 0.9:
            sx, sy, _k = place(cell.source)
            a, b = ((sx, sy), (x, y)) if cell.way > 0 else ((x, y), (sx, sy))
            holo.chevron(over, a, b, size * 0.13, (*_mix(color, INK, 0.15), 0.95 * solid))
    mid.fade = over.fade = 1.0
    return box


def _side(pen, page, x0, y0, x1, y1, tone, ui, parts=True):
    """The pane beside the web, on what was opened."""
    age, beat = now['clock'] - now['opened'], 0.0 if _still() else now['clock']
    come = _smooth(age / 0.35)
    pen.fade = come
    x0, x1 = x0 - (1 - come) * 24 * ui, x1 - (1 - come) * 24 * ui
    floor, tall = y0, y1 - y0
    q = min(62 * ui, tall * (0.13 if parts or tall > 320 * ui else 0.09))
    room = x1 - x0 - 40 * ui
    if isinstance(page, tuple):
        e = elements.FIND[page[1]]
        text, facts, parts = e.text, elements.facts(e)[3:], []
    else:
        text, facts, parts = nice(text_of(page)), _known_facts(page)[:None if parts else -1], elements.inside(page) if parts else []
    size, step = 11.5 * ui, 16.5 * ui
    lines, r = pen.wrap(text, size, room), min(31 * ui, room / (max(len(parts), 1) * ROOT3 + 0.2))
    needs = 26 * ui + 2.24 * q + 14 * ui + (2 * r + 60 * ui if parts else 0) + 14 * ui + step * len(lines) + 32 * ui * len(facts) + 22 * ui
    y0 = max(floor, y1 - needs)
    pen.spot(x0, y0, x1, y1, 'PANE')
    holo.panel(pen, x0, y0, x1, y1, tone, ui, 0.0, 14, sweep=age / 0.9 if age < 0.9 else None)
    holo.scale(pen, x0 + 22 * ui, y1 - 4 * ui, x1 - 70 * ui, tone, ui, 0.35)
    left = x0 + 20 * ui
    cx, cy = (x0 + x1) / 2, y1 - 26 * ui - q * 1.12
    holo.dial(pen, cx, cy, q, tone, beat, ui)
    if isinstance(page, tuple):
        holo.shells(pen, pen, cx, cy, q * 0.86, e.shells, tone, beat, ui, _smooth(age / 0.7))
        pen.text(cx - pen.wide(e.symbol, q * 0.4, 0, True) / 2, cy - q * 0.14, e.symbol, q * 0.4, (*INK, 1), True)
    else:
        holo.orb(pen, cx, cy, q * 0.5, paint_of(page), _look(page), tone)
    y = cy - q * 1.12 - 14 * ui
    if parts and y - y0 > 150 * ui:
        pen.text(left, y - 8 * ui, "MADE OF", 8.5 * ui, (*_mix(tone, INK, 0.3), 1), True, apart=1.2 * ui)
        y -= 20 * ui + r
        x = cx - (len(parts) - 1) * ROOT3 * r / 2
        for e, n in parts:
            _hex(pen, pen, 'ELEMENT', e.symbol, x, y, r * 0.94, tone, ui, _lit(('ELEMENT', e.symbol)), count=n, action='ELEMENT')
            x += ROOT3 * r
        y -= r + 16 * ui
        share = [(e, n * e.weight) for e, n in parts]
        total, x = sum(w for _e, w in share), left
        for e, w in share:          # how much of the weight each one is
            wide = room * w / total
            pen.box(x, y, x + max(wide - 1.5 * ui, 1), y + 5 * ui, (*elements.KINDS[e.kind][1], 0.85), low=(*_mix(elements.KINDS[e.kind][1], WHITE, 0.35), 0.85))
            text_ = f"{e.symbol} {100 * w / total:.0f}%"
            if pen.wide(text_, 8 * ui) < wide - 5 * ui:
                pen.text(x, y - 11 * ui, text_, 8 * ui, (*SOFT, 1))
            x += wide
        y -= 24 * ui
    if y - y0 > 40 * ui:
        pen.line([(left, y), (x1 - 20 * ui, y)], (*tone, 0.4))
    y -= 6 * ui
    for line in lines:
        if y - step < y0 + 12 * ui:
            break
        y -= step
        pen.text(left, y, line, size, (*_mix(INK, SOFT, 0.3), 1))
    y -= 8 * ui
    for label, value in facts:
        if y - 32 * ui < y0 + 8 * ui:
            break
        y -= 32 * ui
        holo.readout(pen, left, y, label, value, tone, ui, 12, room)
    pen.fade = 1.0


def _reaction(under, over, body, front, items, number, room, ui):
    x0, y0, x1, y1 = room
    one, left, right = links()[number]
    tone, cell = TONES[one[1]], one[2] == 'CELL'
    bar = _top(items, room, ui, matter.KINDS[one[1]], one[3], [("Back", 'BACK', 'BACK', "", CYAN), ("Put in the Glass", 'PLUS', 'FILL', number, CYAN),
                                                           ("Try It in a New Tank", 'CHEMICAL', 'TRY', number, WARM)] if not cell else
               [("Back", 'BACK', 'BACK', "", CYAN), ("Build It with Electrodes", 'VOLTS', 'TRY', number, WARM)], tone)
    edge, age = 28 * ui, now['clock'] - now['opened']
    # The equation as hexagons: what goes in, the reaction with its rings, and what comes out
    r = 60 * ui
    apart = 2.55
    units = (len(left) + len(right) - 2) * apart + 2 * 3.9 + 2 * ROOT3 / 2 + 0.2
    r = min(r, (x1 - x0 - 2 * edge) / units)
    tall = 2.6 * r
    y, beat = bar - 20 * ui - tall / 2 + now['scroll'], _beat()
    x = (x0 + x1) / 2 - units * r / 2 + ROOT3 / 2 * r + 0.1 * r
    middle = x + ((len(left) - 1) * apart + 3.9) * r
    for side, way in ((left, 1), (right, -1)):
        if way < 0:
            x = middle + 3.9 * r
        ends = [x + k * apart * r for k in range(len(side))]
        come = _smooth((age - (0.05 if way > 0 else 0.4)) / 0.4)
        near = ends[-1] if way > 0 else ends[0]
        glide = lambda px: middle + (px - middle) * (0.75 + 0.25 * come)
        under.fade = over.fade = come
        points = [(glide(near) + way * r * 0.85, y), (middle - way * r * 1.25, y)]
        holo.beam(under, points if way > 0 else points[::-1], tone, ui, 0.8, beat)
        hx = (glide(near) + middle) / 2 - (0.12 * r)
        for k in range(3):
            holo.chevron(over, (hx + k * 0.22 * r - r, y), (hx + k * 0.22 * r + r, y), r * 0.13, (*_mix(tone, INK, 0.1), 0.35 + 0.3 * k))
        for k, ((name, n), px) in enumerate(zip(side.items(), ends)):
            _hex(under, over, 'CHEM', name, glide(px), y, r, GROUP_TONES.get(group_of(name), CYAN), ui, _lit(('CHEM', name)), count=n, action='CHEM')
            if k:
                over.text(glide(px) - apart * r / 2 - over.wide("+", r * 0.4) / 2, y - r * 0.13, "+", r * 0.4, (*SOFT, 1), True)
    under.fade = over.fade = _smooth(age / 0.3)
    holo.dial(under, middle, y, r * 1.22, tone, beat or 0.0, ui)
    _hex(under, over, 'REACTION', number, middle, y, r, tone, ui, 0.35)
    under.fade = over.fade = 1.0
    y -= tall / 2
    blocks, high = [], y - 16 * ui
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
                low = y - 6 * ui - (k + 1) * 54 * ui
                _node(body, front, other, x - 4 * ui, low, right_ - x + 4 * ui, 48 * ui, ui)
        blocks.append(("What the products lead to", "連鎖", 'LINKS', VIOLET, 35 * ui + 54 * ui * len(after) + 22 * ui, leads))
    long = guide.columns(body, front, blocks, x0 + edge, each, gap, min(count, len(blocks)), y0, high, age, 0.0, ui)
    now['most'] = max(20 * ui + tall + 16 * ui + long + edge - (bar - y0), 0.0)
    scroll_bar(now, items, x1, y0, bar, ui)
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


@timed("Chemistry")
@views.here
def draw():
    context = bpy.context
    if context.space_data.tree_type != EDITOR:
        return
    if not bpy.app.timers.is_registered(_animate):
        now['tick'] = time.perf_counter()
        bpy.app.timers.register(_animate, first_interval=0.02)
    ui, region = context.preferences.system.ui_scale, context.region
    x0, y0, x1, y1 = margins(context)
    back, under, mid, over, items, body, front = (Canvas(ui) for _ in range(7))
    guide.backdrop(back, 0, 0, region.width, region.height, now['clock'])
    rail = RAIL * ui if x1 - x0 > 760 * ui else 0
    now['narrow'], now['side'] = not rail, 0.0
    if rail:
        _rail(items, x0, y0, x0 + rail, y1, ui)
    if added.page(EDITOR):
        added.paint(back, (x0 + rail, y0, x1, y1), ui, region, bool(rail))
        items.draw(1.4)
        _canvas[region.as_pointer()] = items
        return
    low = y0 + SHELF * ui if glass and y1 - y0 > 330 * ui else y0
    room, page = (x0 + rail, low, x1, y1), now['page']
    mine, part = (page is None and now['group'] == k for k in ('MINE', 'PART'))
    if part:
        box = chem_part.draw(sys.modules[__name__], under, over, body, front, items, room, region, ui)
    elif mine:
        box = _mine(body, front, items, room, region, ui)
    elif page is None:
        box = _home(under, mid, over, items, room, ui)
    elif isinstance(page, tuple) and page[0] in {'RING', 'ATOM'}:
        box = (chem_pages.draw_ring if page[0] == 'RING' else chem_pages.draw_atom)(sys.modules[__name__], under, mid, over, items, page[1], room, ui)
    elif isinstance(page, int):
        box = _reaction(under, over, body, front, items, page, room, ui)
    else:
        box = _webpage(under, mid, over, items, page, room, ui)
    over.cut(box)
    if low > y0:
        _shelf(items, x0 + rail, x1, y0, ui)
    back.draw(1.0)
    under.draw(1.4, clip=box)
    mid.draw(1.4, clip=box)
    over.draw(1.4, clip=box)
    if mine or part or isinstance(page, int):
        body.draw(1.2, clip=box)
        front.draw(1.4, clip=box)
    items.draw(1.4)
    front.cut(box)
    over.spots = over.spots + front.spots + items.spots
    _canvas[region.as_pointer()] = over


# ---- movement

def step(seconds):
    """Move everything on by that many seconds. Returns how many pictures a second that takes, fewer while only light runs along the beams."""
    now['clock'] += seconds
    busy, near = False, 1 - math.exp(-seconds * 11)
    if now['pick']:
        _ease.setdefault(now['pick'], 0.0)
    for what, value in list(_ease.items()):
        stays = what[0] == 'AT'
        goal = form.goal(what) if stays else 1.0 if what == now['pick'] else 0.0
        value += (goal - value) * near
        if abs(goal - value) < 0.004:
            value = goal
        else:
            busy = True
        _ease[what] = value
        if not value and not goal and not stays:
            del _ease[what]
    now['goal'] = min(max(now['goal'], 0.0), now['most'])
    move = now['goal'] - now['scroll']
    now['scroll'] = now['goal'] if abs(move) < 0.5 else now['scroll'] + move * (1 - math.exp(-seconds * 16))
    for key in now['unfold']:
        apart = float(now['open'] == key) - now['unfold'][key]
        if apart:
            now['unfold'][key] += min(max(apart, -seconds * 4.5), seconds * 4.5)
            busy = True
    if now['aim'] and now['view']:
        size, near = now['view'][2], 1 - math.exp(-seconds * 7)
        for k, goal in enumerate(now['aim']):
            apart = goal - now['view'][k]
            if abs(apart) * (size if k < 2 else 1) > 0.4:
                now['view'][k] += apart * near
                busy = True
            else:
                now['view'][k] = goal
    still = bpy.context.window_manager.flow_guide_still
    fizzes = bool(glass) and sum(test(glass)['gases'].values()) > 0.02
    if busy or abs(move) >= 0.5 or now['clock'] - now['opened'] < 1.2 or now['drag']:
        return 30
    noted = now['clock'] - now['note'][2] < 8 and bool(now['note'][0])
    return 15 if noted or not still and (now['page'] is not None or fizzes or _under() is not None) else 0


@timed("Chemistry timer")
def _animate():
    found = places()
    if not found:
        return None
    busy = max(views.each(found, _step_on))
    return 1 / busy if busy else 0.25


def _step_on(area):
    at = time.perf_counter()
    busy = step(min(at - now['tick'], 0.1))
    now['tick'] = at
    mark = None
    if now['page'] is None and now['group'] in {'MINE', 'PART'}:
        mark = chem_part.mark() if now['group'] == 'PART' else config_pages.digest(config_pages.reactions())
    if busy or mark != now['mark']:
        now['mark'] = mark
        area.tag_redraw()
    return busy


# ---- what the buttons do

def go(page=None, back=True):
    """Open a chemical, a reaction by its number, or with None the list."""
    added.close()
    if back and page is not None and now['page'] != page:
        now['back'].append((now['page'], now['web'], len(now['web'].opened) if now['web'] else 0))
        del now['back'][:-30]
    now.update(page=page, scroll=0.0, goal=0.0, pick=None, drag=None, opened=now['clock'])
    place = _place()
    if place in CLASSES_OF or place.startswith('K:'):       # the menu opens where the page belongs
        now['open'] = 'KINDS' if place.startswith('K:') else 'ALL'
    redraw()


def _return():
    """One step back, with the web as it was."""
    page, web, steps = now['back'].pop() if now['back'] else (None, None, 0)
    while web and len(web.opened) > max(steps, 1):
        web.close()
    go(page, False)
    now.update(web=web, framed=None, start=None)


def _open(at):
    """A click on a hexagon of the web. A chemical opens outward from its place."""
    web = now['web']
    cell = web.cells.get(at) if web else None
    if cell is None:
        return
    if cell.kind == 'REACTION':
        go(cell.what)
    elif cell.kind == 'CHEM' and at not in web.opened:
        go(cell.what)
        if web.root[0] == 'CHEM' and len(web.cells) < chem_web.FULL:
            web.open(at, now['clock'])
        else:
            _weave('CHEM', cell.what)
    elif (cell.kind, cell.what) != _want(now['page']):
        go(cell.what)
        now['framed'] = None


def web_open():
    """Whether the page is a web that can be dragged and zoomed."""
    page = now['page']
    return isinstance(page, str) or isinstance(page, tuple) and page[0] == 'ELEMENT'


def _want(page):
    return page if isinstance(page, tuple) else ('CHEM', page)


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
        if form.click(action, what):
            pass
        elif action == 'DO':
            space, _dot, name = what[2].partition(".")
            getattr(getattr(bpy.ops, space), name)('INVOKE_DEFAULT', True, **dict(what[3]))
        elif action in {'ADDED', 'ADDED_DO'}:
            added.click(context, action, what, say)
        elif action == 'SELECT':
            form.leave()
            chem_part.select(context, what)
            now.update(goal=0.0, opened=now['clock'])
        elif action == 'CHEM':
            go(('RING', what))
        elif action == 'WEB':
            go(what)
        elif action == 'CELL':
            _open(what)
        elif action == 'ELEMENT':
            go(('ATOM', what))
        elif action == 'REACTION':
            go(what)
        elif action == 'BOND':
            chem_pages.atom.update({'with': None if chem_pages.atom['with'] == what else what, 'since': now['clock']})
        elif action == 'FOLD':
            now['open'] = None if now['open'] == what else what
        elif action == 'GROUP' and what == 'ATOM':
            now['back'].clear()
            go(('ATOM', chem_pages.atom['of'] or 'O'), False)
        elif action == 'GROUP':
            form.leave()
            if what in now['unfold']:           # a second click folds it
                now['open'] = None if now['open'] == what and now['group'] == what and now['page'] is None else what
            elif what in {'TABLE', 'NATURE'}:
                now['open'] = None
            now['group'] = what
            now['back'].clear()
            go()
        elif action == 'BACK':
            _return()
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
    views.enter(area)
    if area.spaces.active.tree_type != EDITOR:
        guide.turn(area, EDITOR)
        now['opened'] = now['clock']
    else:
        added.close()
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
        element = elements.find(self.page) if self.page else None
        found = matter.find(self.page) if self.page else None
        if self.page in {config_pages.PART, '@MINE'}:
            if not show(context):
                return {'CANCELLED'}
            click(context, 'GROUP', self.page[1:])
            return {'FINISHED'}
        page = ('RING', found) if found else ('ATOM', element.symbol) if element else None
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
        touch()
        cls = FLOW_OT_chemistry_watch
        if time.perf_counter() - cls.seen < 0.5:
            return {'PASS_THROUGH'}
        self.area, self.region = context.area, context.region
        views.enter(self.area)
        self.view = views.key()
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
        views.back(self.view)
        now['pick'] = now['drag'] = None

    def _move(self, spot, pick, event):
        """Drag the web, and zoom it around the mouse. Returns whether the event was for that."""
        kind, drag = event.type, now['drag']
        if kind in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE'}:
            ui = bpy.context.preferences.system.ui_scale
            x, y, size = now['aim']
            new = min(max(size * (1.15 if kind == 'WHEELUPMOUSE' else 1 / 1.15), 18 * ui), 130 * ui)
            dx, dy = (a - b for a, b in zip(spot, now['middle']))
            now['aim'] = x + dx / size - dx / new, y + dy / size - dy / new, new
            return True
        if kind in {'LEFTMOUSE', 'MIDDLEMOUSE'}:
            if event.value == 'PRESS' and (kind == 'MIDDLEMOUSE' or not pick):
                now['drag'] = spot
                return True
            if event.value == 'RELEASE' and drag:
                now['drag'] = None
                return True
        if drag and kind in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            dx, dy = (spot[0] - drag[0]) / now['view'][2], (spot[1] - drag[1]) / now['view'][2]
            now['view'][0] -= dx
            now['view'][1] -= dy
            now['aim'] = now['aim'][0] - dx, now['aim'][1] - dy, now['aim'][2]
            now['drag'] = spot
            self.area.tag_redraw()
            return True
        return False

    def modal(self, context, event):
        views.back(self.view)
        spot = self._over(context, event)
        if spot is None:
            self.cancel(context)
            return {'FINISHED', 'PASS_THROUGH'}
        FLOW_OT_chemistry_watch.seen = time.perf_counter()
        done = added.mouse(self, context, event, spot)
        if done:
            now['pick'] = None
            return done
        pen = _canvas.get(self.region.as_pointer())
        found = pen.hit(*spot) if pen else None
        pick = (found[4], found[5]) if found else None
        if pick != now['pick']:
            now['pick'] = pick
            self.area.tag_redraw()
        kind = event.type
        if kind in {'WHEELUPMOUSE', 'WHEELDOWNMOUSE'} and added.roll(now, spot, 90 * context.preferences.system.ui_scale * (1 if kind == 'WHEELDOWNMOUSE' else -1)):
            self.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if web_open() and now['view'] and now['aim'] and self._move(spot, pick, event):
            return {'RUNNING_MODAL'}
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
    text = getattr(bpy.context.window_manager, 'flow_chem_search', "").strip()
    if text and now['group'] in {'TABLE', 'PART', 'MINE', *CLASSES_OF} and not (now['group'] == 'TABLE' and any(text.lower() in (e.symbol.lower(), str(e.number)) or e.name.lower().startswith(text.lower()) for e in elements.TABLE)):
        now['group'] = 'ALL'
    go()


CLASSES = (FlowChemistryTree, FLOW_OT_chemistry, FLOW_OT_chemistry_watch)
_handles, _keys = [], []


def start():
    bpy.types.WindowManager.flow_chem_search = bpy.props.StringProperty(
        name="Search", description="Find chemicals, reactions or elements by a name, a formula or any word on their page", update=_search, options={'SKIP_SAVE', 'TEXTEDIT_UPDATE'})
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
    now.update(page=None, pick=None, web=None, view=None, aim=None, start=None, framed=None, lit=None, hub=None, drag=None)
    now['back'].clear()
    chem_pages.atom.update({'of': None, 'with': None})
    for store in (bonds._made, _canvas, _ease, _tests, _made, _last, glass, elements._made, holo._combs):
        store.clear()
    del bpy.types.WindowManager.flow_chem_search
