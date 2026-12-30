# SPDX-License-Identifier: GPL-3.0-or-later
"""The page Theory Materials of the Structure tab: what is known about printed plastics, where it comes from, and the user's own tests."""
import bpy

from . import loads, theory
from .guide import CYAN

GREEN, VIOLET, PINK, AMBER = (0.10, 0.68, 0.60), (0.42, 0.44, 0.96), (0.92, 0.42, 0.68), (0.95, 0.55, 0.25)
KINDS = {'BEND': "Bend test", 'PULL': "Pull test", 'PRESS': "Press test", 'KNOWN': "Known value"}


def _range(what, row, metric, top):
    """The line of one property: a bar from its lowest to its highest value, and a dot for each of the user's results."""
    title = theory.NAMES[what]
    if row['low'] is None:
        return 'TEXT', f"{title}: no measurement was found for this way of printing. It is counted with what it takes when pulled, which is on the safe side."
    low, high = loads.say('stress', row['low'], metric), loads.say('stress', row['high'], metric)
    source = "your tests" if row['own'] else f"source {row['source']}" + (", your tests" if row['values'] else "")
    return 'RANGE', title, row['low'], row['high'], top, row['values'], low if low == high else f"{low.split()[0] if low.split()[-1] == high.split()[-1] else low} to {high}", source, row['own']


def ranges(key, way, done, metric, some=('PULL', 'BEND', 'PUSH', 'STIFF')):
    found = theory.ranges(key, way, done)
    strong = max(v for k, r in found.items() if k != 'STIFF' for v in (r['high'] or 0, *r['values']))
    return [_range(k, found[k], metric, 1.1 * (max(found[k]['high'], *found[k]['values'], 0) if k == 'STIFF' else strong)) for k in some]


def chips(key, way, page, prop='way'):
    return 'CHIPS', "How it is printed", [(name, k == way, 'PICK', (page, prop, k)) for k, (name, _about, _rows) in enumerate(theory.PLASTICS[key].ways)]


def piece(scene, load, metric, tone):
    """The panel for a selected piece that is made of a printed plastic."""
    key = load.material
    plastic = theory.PLASTICS[key]
    way = min(load.way, len(plastic.ways) - 1)
    rows = [chips(key, way, 'ONE'), ('TEXT', plastic.ways[way][1] + ".")]
    if loads.proved(scene, key, way):
        rows.append(('GOOD', "On your main list. It counts with the strength that 95% of prints like yours should reach."))
    else:
        rows.append(('SET', 'grade'))
    rows += ranges(key, way, loads.tests(scene), metric, ('PULL', 'STIFF'))
    rows.append(('ACT', [("Sources and My Tests", 'BOOK', 'VIEW', 'THEORY')]))
    return "Print", "積層", 'STATE', tone, rows


def _tells(test, metric):
    found = loads.found_in(test)
    return ", ".join(f"{theory.NAMES[k].lower()} {loads.say('stress', v, metric)}" for k, v in found.items())


def plans(scene, metric):
    draft, done = scene.flow_loads.draft, loads.tests(scene)
    key, u = draft.plastic, lambda us, si: ('SET', si if metric else us)
    plastic = theory.PLASTICS[key]
    way = min(draft.way, len(plastic.ways) - 1)
    enough, strong, stiff = theory.ready(key, way, done)
    main = loads.proved(scene, key, way)
    first = ("Plastic", "樹脂", 'STATE', CYAN, [
        ('CHIPS', "Which one", [(p.name, k == key, 'PICK', ('DRAFT', "plastic", k)) for k, p in theory.PLASTICS.items()]),
        chips(key, way, 'DRAFT'), ('TEXT', f"{plastic.about}. {plastic.ways[way][1]}."),
        ('ACT', [("Use for the Selected Pieces", 'CHECK', 'MADE_OF', (key, way))])])
    soft = f"{plastic.soft[0]} \u00b0C" if plastic.soft[0] == plastic.soft[1] else f"{plastic.soft[0]} to {plastic.soft[1]} \u00b0C"
    known = ("What is known", "強度", 'SPEED', GREEN, ranges(key, way, done, metric) + [
        ('FACT', "Softens at", f"{soft} ({plastic.soft[2]})"), ('FACT', "Weighs", f"{plastic.density / 1000:g} g/cm3 when solid"), ('FACT', "Poisson's ratio", plastic.nu_note),
        *([('TEXT', plastic.aside + ".")] if plastic.aside else []),
        ('WARN', plastic.lasts[1] + "." if plastic.lasts else "No study was found on how long it carries a load. Plastic under a lasting load goes on bending and can break later."),
        ('TEXT', "Between the layers and sideways it is counted with 58% of its strength when pulled (von Mises). There is no safety margin in these numbers, because no building code covers printed plastic.")])
    links = ("Sources", "出典", 'BOOK', VIOLET, [('ACT', [(f"{k + 1}  {title}", 'NEXT', 'URL', url)]) for k, (title, url) in enumerate(plastic.sources)])
    mine = [t for t in enumerate(scene.flow_loads.tests) if t[1].plastic == key and t[1].way == way]
    rows = [('TESTED', k, KINDS[t.kind], _tells(t, metric)) for k, t in mine]
    if not rows:
        rows.append(('TEXT', "None yet for this plastic and way of printing."))
    elif not enough:
        rows.append(('TEXT', "From three results of a kind on, they replace the published range. Before that they can only widen it."))
    waits = [r for r in _waiting(scene)]
    if waits:
        rows.append(('ACT', [(f"Get My {len(waits)} Saved Result{'s' * (len(waits) > 1)}", 'COPY', 'TEST_TAKE', "")]))
    if main:
        rows += [('GOOD', "On the main list of materials."), ('ACT', [("Back to Theory", 'BACK', 'PROVE', (key, way, False))])]
    elif enough:
        rows += [('GOOD', "Enough results for the main list. It will count with the strength that 95% of prints like yours should reach."),
                 ('ACT', [("Move to the Main List", 'CHECK', 'PROVE', (key, way, True))])]
    elif mine:
        rows.append(('FACT', "For the main list", f"{min(strong, 5)} of 5 strengths, {min(stiff, 3)} of 3 stiffnesses"))
    own = ("My results", "実験", 'CHECK', AMBER, rows)
    kind = draft.kind
    size = [u('wide_in', 'wide_mm'), u('thick_in', 'thick_mm')]
    fields = {'BEND': [u('long_in', 'long_mm'), *size, u('broke_lb', 'broke_kg'), u('load_lb', 'load_kg'), u('sag_in', 'sag_mm')],
              'PULL': [*size, u('broke_lb', 'broke_kg')], 'PRESS': [*size, u('broke_lb', 'broke_kg')], 'KNOWN': [('SET', 'what'), u('value_psi', 'value_mpa')]}[kind]
    told = _tells(draft, metric)
    add = ("Add a result", "追加", 'PLUS', PINK, [('SET', 'kind'), *fields, ('GOOD', f"That makes it {told}.") if told else ('TEXT', "Fill in the numbers to see what they mean."),
                                               ('ACT', [("Save Result", 'CHECK', 'TEST_ADD', "")])])
    return [first, own, known, links, add]


_seen = [None, []]


def _waiting(scene):
    """The page is drawn often, so the file is only read again when it or the scene's results changed."""
    import os
    try:
        mark = os.stat(loads._shelf_file()).st_mtime_ns
    except OSError:
        return []
    mark = mark, len(scene.flow_loads.tests), scene.name
    if _seen[0] != mark:
        _seen[:] = mark, loads.unused_tests(scene)
    return _seen[1]


def click(context, action, what, say):
    """Returns whether it was one of this page."""
    scene = context.scene
    if action == 'URL':
        bpy.ops.wm.url_open(url=what)
    elif action == 'MADE_OF':
        key, way = what
        some = [o for o in context.selected_objects if o.type == 'MESH' and o.flow_load.use in {'AUTO', 'BEAM', 'PLATE'}]
        for o in some:
            o.flow_load.material, o.flow_load.way = key, way
            o.color = (*theory.PLASTICS[key].color, 1)
        if some:
            bpy.ops.ed.undo_push(message="Change the Material")
        say(f"{len(some)} piece{'s are' if len(some) > 1 else ' is'} made of {theory.PLASTICS[key].name} now" if some else "Select a beam or a slab first", not some)
    elif action == 'TEST_ADD':
        draft = scene.flow_loads.draft
        if not loads.found_in(draft):
            say("Some numbers are still missing", True)
            return True
        row = loads._row(draft)
        row['way'] = min(row['way'], len(theory.PLASTICS[row['plastic']].ways) - 1)
        loads.add_test(scene, row)
        for name in ('broke', 'load', 'sag', 'value'):
            setattr(draft, name, 0.0)
        bpy.ops.ed.undo_push(message="Save a Test Result")
        say("Saved, in this scene and for your next ones")
    elif action == 'TEST_DROP':
        loads.drop_test(scene, what)
        bpy.ops.ed.undo_push(message="Remove a Test Result")
        say("Removed, also from your saved results")
    elif action == 'TEST_TAKE':
        count = loads.take_tests(scene)
        bpy.ops.ed.undo_push(message="Get Saved Results")
        say(f"{count} result{'s' * (count > 1)} added to this scene")
    elif action == 'PROVE':
        key, way, on = what
        loads.prove(scene, key, way, on)
        bpy.ops.ed.undo_push(message="Move a Material")
        say(f"{theory.PLASTICS[key].name} is on the main list now" if on else f"{theory.PLASTICS[key].name} is back in Theory")
    else:
        return False
    return True
